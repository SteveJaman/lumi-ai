"""Wake word and voice gating (modules/wake_word.py, MicInput hooks): fake transcripts, fake engine
scores and synthetic audio. No mic, Whisper, openwakeword or Ollama."""
import struct
import sys
import time
import types
from types import SimpleNamespace

import pytest

from modules import wake_word as ww

CHUNK = 512


def pcm(level=1000, n=CHUNK):
    return struct.pack(f"<{n}h", *([level, -level] * (n // 2)))


class Clock:
    def __init__(self):
        self.t = 100.0

    def __call__(self):
        return self.t


@pytest.fixture
def on(monkeypatch):
    monkeypatch.setenv("LUMI_WAKE_WORD", "1")
    monkeypatch.setenv("LUMI_WAKE_WORD_ENGINE", "transcript")
    monkeypatch.delenv("LUMI_WAKE_ARM_S", raising=False)
    monkeypatch.delenv("LUMI_WAKE_WORD_MODEL", raising=False)
    monkeypatch.delenv("LUMI_WAKE_WORD_PHRASE", raising=False)


def gate(signals=None, **kw):
    clk = Clock()
    g = ww.WakeGate(signals or SimpleNamespace(AI_speaking=False, AI_thinking=False), clock=clk, **kw)
    return g, clk


# ── phrase matching ───────────────────────────────────────────
@pytest.mark.parametrize("text, persona, rest", [
    ("Hey Lumi, what's the time?", "lumi", "what's the time?"),
    ("hey lumi", "lumi", ""),
    ("Hi Lumi what's up", "lumi", "what's up"),
    ("hey loomy turn it down", "lumi", "turn it down"),
    ("Hey Lumie.", "lumi", ""),
    ("okay hey lumi play music", "lumi", "play music"),
    ("Hey Lux, roast him", "lux", "roast him"),
    ("hey lucks are you there", "lux", "are you there"),
])
def test_match_phrase_fuzzy_and_strips(text, persona, rest):
    m = ww.match_phrase(text)
    assert m is not None and m.persona == persona and m.rest == rest


@pytest.mark.parametrize("text", [
    "what's the time", "I told her hey lumi yesterday", "lumi is a nice name", "hey there", "hey look at that",
    "", "the weather is nice, hey", "hey lemon"])
def test_non_wake_speech_does_not_match(text):
    assert ww.match_phrase(text) is None


def test_custom_phrases_and_sensitivity(monkeypatch):
    assert ww.match_phrase("computer lights on", ["computer"]).rest == "lights on"
    assert ww.match_phrase("hey lumo", ["hey lumi"], 0.0) is None          # strict
    assert ww.match_phrase("hey lumo", ["hey lumi"], 1.0) is not None      # loose


# ── gate: transcript engine ───────────────────────────────────
def test_phrase_arms_and_state_goes_listening(on):
    g, clk = gate()
    assert g.state() == "waiting"
    ok, body, who = g.admit("Hey Lumi", now=clk())
    assert (ok, body) == (False, "")                  # a phrase alone only arms
    assert g.state() == "listening" and g.snapshot()["persona"] == "lumi"
    ok, body, _ = g.admit("what's the time", now=clk())
    assert ok and body == "what's the time"


def test_phrase_plus_request_delivers_the_stripped_request(on):
    g, clk = gate()
    ok, body, who = g.admit("Hey Lumi, what's the time", now=clk())
    assert ok and body == "what's the time" and who == "lumi"


def test_non_wake_speech_is_dropped(on):
    g, clk = gate()
    assert g.admit("so then he said we should go to the store", now=clk()) == (False, "", "")
    assert g.state() == "waiting"


def test_arm_window_expires_and_is_kept_alive(on, monkeypatch):
    monkeypatch.setenv("LUMI_WAKE_ARM_S", "5")
    sig = SimpleNamespace(AI_speaking=False, AI_thinking=False)
    g, clk = gate(sig)
    g.admit("hey lumi", now=clk())
    clk.t += 4.9
    assert g.state() == "listening"
    g.note_speech(clk())                               # you kept talking: window moves out
    clk.t += 4.9
    assert g.state() == "listening"
    sig.AI_thinking = True                             # she's answering: the window doesn't lapse
    assert g.state() == "listening"
    for _ in range(40):
        clk.t += 1
        assert g.state() == "listening"
    sig.AI_thinking = False
    clk.t += 5.1
    assert g.state() == "waiting"
    assert g.admit("and another thing", now=clk()) == (False, "", "")


def test_her_own_words_never_arm(on):
    g, clk = gate()
    recent = [(time.time(), "Well, hey Lumi is what you call me, right?")]
    assert g.admit("hey lumi", now=clk(), recent=recent)[0] is False
    assert g.state() == "waiting" and g.ignored_echo == 1


def test_user_phrase_over_her_with_nothing_matching_recent_arms(on):
    g, clk = gate()
    recent = [(time.time(), "I was explaining the weather.")]
    ok, body, _ = g.admit("hey lumi stop", now=clk(), speaking=True, recent=recent)
    assert ok and body == "stop"


# ── audio engine (fake scores) ────────────────────────────────
class FakeAudioEngine(ww.Engine):
    name, audio = "openwakeword", True

    def __init__(self, persona="lumi"):
        self.persona, self.fire = persona, False

    def feed(self, pcm_bytes):
        return (self.persona, 0.9) if self.fire else None


def audio_gate(sig=None, persona="lumi"):
    eng = FakeAudioEngine(persona)
    g, clk = gate(sig, engine_factory=lambda: (eng, ""))
    return g, clk, eng


def test_audio_hit_arms_without_the_words(on):
    g, clk, eng = audio_gate()
    assert g.on_audio(pcm()) is False and g.state() == "waiting"
    eng.fire = True
    assert g.on_audio(pcm()) is True and g.state() == "listening"
    eng.fire = False
    ok, body, _ = g.admit("what's the time", now=clk())
    assert ok and body == "what's the time"
    g2, clk2, _ = audio_gate()
    assert g2.admit("hey lumi what's the time", now=clk2())[0] is False     # words alone don't arm an audio engine


def test_audio_hit_in_her_echo_is_ignored_and_never_interrupts(on):
    sig = SimpleNamespace(AI_speaking=True, AI_thinking=False)
    g, clk, eng = audio_gate(sig)
    eng.fire = True
    assert g.on_audio(pcm(), user_voice=False, speaking=True) is False      # echo: ignored
    assert g.state() == "waiting" and g.ignored_echo == 1
    assert g.on_audio(pcm(), user_voice=True, speaking=True) is True        # clearly you: arms
    assert g.state() == "listening"


def test_openwakeword_threshold_follows_sensitivity(monkeypatch):
    seen = []
    model = SimpleNamespace(models={"hey_lumi": 1}, predict=lambda arr: {"hey_lumi": seen[-1]})
    monkeypatch.setenv("LUMI_WAKE_WORD_SENSITIVITY", "0.5")
    eng = ww.OpenWakeWordEngine(loader=lambda ref: model)
    assert eng.available() and abs(eng.threshold() - 0.5) < 1e-9
    seen.append(0.3)
    assert eng.feed(pcm(n=ww.FRAME_SAMPLES), now=1.0) is None
    seen.append(0.8)
    assert eng.feed(pcm(n=ww.FRAME_SAMPLES), now=2.0) == ("lumi", 0.8)
    monkeypatch.setenv("LUMI_WAKE_WORD_SENSITIVITY", "0.1")
    assert eng.threshold() > 0.8


# ── engines unavailable ───────────────────────────────────────
def _no_openwakeword(monkeypatch):
    monkeypatch.setitem(sys.modules, "openwakeword", None)
    monkeypatch.setitem(sys.modules, "openwakeword.model", None)


def test_explicit_openwakeword_missing_is_unavailable_with_an_error(on, monkeypatch):
    _no_openwakeword(monkeypatch)
    monkeypatch.setenv("LUMI_WAKE_WORD_ENGINE", "openwakeword")
    g, clk = gate()
    snap = g.snapshot()
    assert snap["state"] == "unavailable" and "not installed" in snap["error"]
    assert g.blocking() is True and g.admit("hey lumi hi", now=clk()) == (False, "", "")


def test_auto_falls_back_to_transcript_and_keeps_working(on, monkeypatch):
    _no_openwakeword(monkeypatch)
    monkeypatch.setenv("LUMI_WAKE_WORD_ENGINE", "auto")
    g, clk = gate()
    assert g.snapshot()["state"] == "waiting" and g.snapshot()["engine"] == "transcript"
    assert g.admit("Hey Lumi what's up", now=clk())[:2] == (True, "what's up")


def test_auto_with_a_custom_model_that_fails_says_why(on, monkeypatch, tmp_path):
    _no_openwakeword(monkeypatch)
    monkeypatch.setenv("LUMI_WAKE_WORD_ENGINE", "auto")
    monkeypatch.setenv("LUMI_WAKE_WORD_MODEL", str(tmp_path / "hey_lumi.onnx"))
    g, _ = gate()
    snap = g.snapshot()
    assert snap["engine"] == "transcript" and "not installed" in snap["error"]


def test_missing_model_file_is_named_without_its_path(on, monkeypatch, tmp_path):
    fake = types.ModuleType("openwakeword")
    fake_model = types.ModuleType("openwakeword.model")
    fake_model.Model = lambda **kw: None
    monkeypatch.setitem(sys.modules, "openwakeword", fake)
    monkeypatch.setitem(sys.modules, "openwakeword.model", fake_model)
    monkeypatch.setenv("LUMI_WAKE_WORD_MODEL", str(tmp_path / "nope.onnx"))
    eng = ww.OpenWakeWordEngine()
    assert not eng.available() and "nope.onnx" in eng.error and str(tmp_path) not in eng.error


# ── off ───────────────────────────────────────────────────────
def test_kill_switch_is_off_by_default_and_passes_everything(monkeypatch):
    monkeypatch.delenv("LUMI_WAKE_WORD", raising=False)
    assert ww.enabled() is False
    g, clk = gate()
    assert g.state() == "off" and g.blocking() is False
    assert g.admit("so then he said", now=clk()) == (True, "so then he said", "")
    assert g.on_audio(pcm()) is False
    assert ww.status(SimpleNamespace())["state"] == "off"


def test_status_snapshot_shape(on):
    g, clk = gate()
    snap = g.snapshot()
    assert set(snap) == {"enabled", "engine", "state", "persona", "error"} and snap["enabled"] is True


def test_publish_pushes_only_changes(on):
    g, clk = gate()
    seen = []
    g.add_listener(seen.append)
    g.publish()
    g.publish()
    g.arm("lumi", clk())
    clk.t += 60
    g.publish()
    assert [s["state"] for s in seen] == ["waiting", "listening", "waiting"]


# ── persona routing ───────────────────────────────────────────
@pytest.mark.parametrize("mode, requested, who", [
    ("duo", "lux", "lux"), ("shadow", "lux", "lux"), ("lumi", "lux", "lumi"), ("duo", "lumi", "lumi")])
def test_persona_resolution(monkeypatch, mode, requested, who):
    from modules import shadow
    monkeypatch.setattr(shadow, "mode", lambda: mode)
    assert ww.resolve_persona(requested) == who


def test_duo_message_carries_the_name_so_the_existing_routing_answers(monkeypatch):
    from modules import duo, shadow
    monkeypatch.setattr(shadow, "mode", lambda: "duo")
    assert ww.route_text("lux", "roast him") == "Lux, roast him"
    assert duo.named(ww.route_text("lux", "roast him")) == "shadow"
    assert duo.named(ww.route_text("lumi", "what's up")) == "lumi"
    assert ww.route_text("lux", "Lux you there") == "Lux you there"
    monkeypatch.setattr(shadow, "mode", lambda: "lumi")
    assert ww.route_text("lumi", "what's up") == "what's up"


# ── MicInput wiring ───────────────────────────────────────────
def _stub_modules():
    for name, attrs in (("keyboard", {"add_hotkey": lambda *a, **k: None}),
                        ("RealtimeSTT", {"AudioToTextRecorder": object}), ("pyaudio", {}), ("simpleaudio", {})):
        try:
            __import__(name)
        except Exception:
            sys.modules[name] = types.SimpleNamespace(**attrs)


def _mic(sig):
    _stub_modules()
    from modules.mic_input import MicInput
    mic = MicInput.__new__(MicInput)
    mic.signals, mic.is_listening = sig, True
    mic._last_interrupt_time, mic._interrupt_cooldown = 0.0, 1.0
    mic._recording, mic._last_partial, mic._stable_sent = False, "", ""
    from modules.backchannel import Backchannel
    from modules.speculative import SpeculativeTurn
    mic.backchannel, mic.speculative = Backchannel(sig), SpeculativeTurn(sig)
    from modules import duplex
    mic.barge, mic.echo = duplex.BargeIn(), duplex.EchoGuard()
    return mic


class FakeTts:
    def __init__(self):
        self.interrupts = []
        self.recent_spoken = []
        self.playback_level = None

    def interrupt(self, source=""):
        self.interrupts.append(source)


def _sig(speaking=False):
    s = SimpleNamespace(AI_speaking=speaking, AI_thinking=False, tts_instance=FakeTts(), terminate=False)
    s.speculative = []
    return s


def test_unarmed_speech_never_starts_a_barge_in(on, monkeypatch):
    sig = _sig(speaking=True)
    mic = _mic(sig)
    mic.wake = ww.attach(sig)
    mic._on_vad_start()                                   # background talk while she speaks
    assert mic._recording is False and mic.barge.pending is False and sig.tts_instance.interrupts == []
    mic._on_partial("so anyway we went to the store and bought some milk")
    assert mic.barge.pending is False


def test_wake_over_her_voice_arms_but_does_not_interrupt(on):
    sig = _sig(speaking=True)
    mic = _mic(sig)
    mic.wake = ww.attach(sig)
    eng = FakeAudioEngine()
    mic.wake.engine = eng
    eng.fire = True
    mic._on_chunk(pcm(6000))                              # loud: well over her echo
    # With her playback unknown the chunk counts as yours: it arms, and still never interrupts her.
    assert mic.wake.state() == "listening"
    assert sig.tts_instance.interrupts == []


def test_wake_in_her_echo_does_not_arm(on, monkeypatch):
    sig = _sig(speaking=True)
    mic = _mic(sig)
    mic.wake = ww.attach(sig)
    eng = FakeAudioEngine()
    mic.wake.engine = eng
    eng.fire = True
    monkeypatch.setattr(mic.echo, "is_user_voice", lambda *a, **k: False)
    mic._on_chunk(pcm(300))
    assert mic.wake.state() == "waiting" and sig.tts_instance.interrupts == []


def test_armed_speech_follows_the_normal_rules(on):
    sig = _sig(speaking=False)
    mic = _mic(sig)
    mic.wake = ww.attach(sig)
    mic.wake.arm("lumi")
    mic._on_vad_start()
    assert mic._recording is True


def test_gate_off_leaves_mic_hooks_alone(monkeypatch):
    monkeypatch.setenv("LUMI_WAKE_WORD", "0")
    sig = _sig(speaking=True)
    mic = _mic(sig)
    mic.wake = ww.attach(sig)
    assert mic._wake_gate() is None and mic._wake_blocks() is False
    mic._on_vad_start()
    assert mic._recording is True                          # the old path: recording starts, barge-in arms
    assert mic.barge.pending is True


# ── /api/status and the push ──────────────────────────────────
def test_status_block_for_socketio(on):
    from modules import socketIO
    sig = _sig()
    assert socketIO._wake_status(sig)["state"] == "waiting"      # on, mic not started yet
    sig.wake_gate = ww.WakeGate(sig)
    assert socketIO._wake_status(sig)["engine"] == "transcript"
    sig.wake_gate.arm("lux")
    assert socketIO._wake_status(sig)["persona"] == "lux"


def test_install_routes_pushes_state_changes_to_every_tab(on):
    pushed, routes = [], []
    sig = _sig()
    server = SimpleNamespace(signals=sig, _emit_all_threadsafe=lambda ev, p: pushed.append((ev, p)),
                             _current_user=lambda r: {"id": 1})
    mic_gate = ww.attach(sig)                                      # the mic made its gate first
    ww.install_routes(SimpleNamespace(add_get=lambda path, h: routes.append(path)), server)
    assert routes == ["/api/wake"]
    mic_gate.arm("lumi")
    assert pushed and pushed[-1][0] == "wake_state" and pushed[-1][1]["state"] == "listening"


def test_in_a_call_the_wake_word_does_not_gate(on):
    """Call mode (modules/call_mode.py) keeps the mic open: no "Hey Lumi" needed mid-call."""
    sig = _sig(speaking=False)
    mic = _mic(sig)
    mic.wake = ww.attach(sig)
    assert mic._wake_gate() is not None
    sig.call_active = True
    assert mic._wake_gate() is None
    sig.call_active = False
    assert mic._wake_gate() is not None


def test_unarmed_loud_talk_over_her_never_cuts_her_off(on):
    """A TV or another voice, loud and long, while she speaks and nobody said the wake word."""
    sig = _sig(speaking=True)
    mic = _mic(sig)
    mic.wake = ww.attach(sig)
    mic._recording = True
    fired = []
    mic._fire_barge_in = lambda why: fired.append(why)
    for _ in range(80):                                   # far past the 1.2 s commit time
        mic._on_chunk(pcm(8000))
    assert fired == [] and mic.barge.pending is False


def test_an_unarmed_final_does_not_interrupt_but_a_wake_final_can(on):
    sig = _sig(speaking=True)
    mic = _mic(sig)
    mic.wake = ww.attach(sig)
    assert mic._unarmed_speech("so anyway we bought some milk") is True
    assert mic._unarmed_speech("hey lumi stop for a second") is False
    mic.wake.arm("lumi")
    assert mic._unarmed_speech("so anyway we bought some milk") is False


def test_persona_of_matches_whole_words():
    assert ww.persona_of("hey lux") == "lux"
    assert ww.persona_of("hey flux") == "lumi"
    assert ww.persona_of("hey lumi") == "lumi"
