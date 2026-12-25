"""Left + Right Alt chord (modules/voice_hotkey.py): timing, other keys, repeats, re-arm, toggle."""

import pytest
from types import SimpleNamespace

from modules import automation_stop
from modules import voice_hotkey as vh
from modules.voice_hotkey import ChordDetector, VoiceHotkey, LEFT_ALT, RIGHT_ALT


@pytest.fixture(autouse=True)
def _clear_halt_after_each_test():
    # Ctrl+Alt+M and double Esc call automation_stop.halt(), a process-wide flag. Clear it so a later test
    # file (e.g. the everyday tools) doesn't start halted.
    yield
    automation_stop.clear()


def fire(det, *presses):
    """Feed (key, time) presses in order; return how many fired."""
    return sum(1 for key, t in presses if det.press(key, t))


def test_both_alts_together_fire_once():
    det = ChordDetector()
    assert fire(det, (LEFT_ALT, 0.0), (RIGHT_ALT, 0.05)) == 1


def test_one_alt_alone_never_fires():
    det = ChordDetector()
    assert fire(det, (LEFT_ALT, 0.0)) == 0
    det.release(LEFT_ALT, 0.1)
    assert fire(det, (RIGHT_ALT, 0.2)) == 0


def test_presses_too_far_apart_do_not_fire():
    det = ChordDetector()
    assert fire(det, (LEFT_ALT, 0.0), (RIGHT_ALT, 0.5)) == 0


def test_window_edge_is_inclusive():
    det = ChordDetector()
    assert fire(det, (LEFT_ALT, 0.0), (RIGHT_ALT, vh.CHORD_WINDOW_S)) == 1


def test_other_key_while_alt_held_is_an_alt_combo():
    det = ChordDetector()
    # Alt+Shift+C style: a letter goes down while Alt is held, then the second Alt
    assert fire(det, (LEFT_ALT, 0.0), ("other", 0.02), (RIGHT_ALT, 0.04)) == 0


def test_alt_tab_never_fires():
    det = ChordDetector()
    assert fire(det, (LEFT_ALT, 0.0), ("tab", 0.01), (RIGHT_ALT, 0.03)) == 0


def test_holding_both_does_not_fire_again_on_repeat():
    det = ChordDetector()
    assert fire(det, (LEFT_ALT, 0.0), (RIGHT_ALT, 0.05)) == 1
    # auto-repeat of both keys while still held
    assert fire(det, (LEFT_ALT, 0.5), (RIGHT_ALT, 0.55), (LEFT_ALT, 0.6)) == 0


def test_rearms_after_both_are_released():
    det = ChordDetector()
    assert fire(det, (LEFT_ALT, 0.0), (RIGHT_ALT, 0.05)) == 1
    det.release(LEFT_ALT, 1.0)
    det.release(RIGHT_ALT, 1.01)
    assert fire(det, (RIGHT_ALT, 2.0), (LEFT_ALT, 2.04)) == 1


def test_other_key_held_during_chord_is_forgotten_after_release():
    det = ChordDetector()
    fire(det, (LEFT_ALT, 0.0), ("other", 0.01))       # dirty: an Alt combo
    det.release(LEFT_ALT, 0.2)
    assert fire(det, (LEFT_ALT, 1.0), (RIGHT_ALT, 1.03)) == 1


def test_order_of_alts_does_not_matter():
    det = ChordDetector()
    assert fire(det, (RIGHT_ALT, 0.0), (LEFT_ALT, 0.04)) == 1


def test_key_name_mapping_from_pynput_names():
    class K:
        def __init__(self, name):
            self.name = name

    h = VoiceHotkey(on_chord=lambda: None)
    assert h._name(K("alt_l")) == "alt_l"
    assert h._name(K("alt_r")) == "alt_r"
    assert h._name(K("alt_gr")) == "alt_r"           # AltGr counts as the right Alt
    assert h._name(K("shift")) == "other"
    assert h._name(object()) == "other"


def test_handle_press_runs_action_once_per_chord():
    calls = []
    h = VoiceHotkey(on_chord=lambda: calls.append(1))

    class K:
        def __init__(self, name):
            self.name = name

    h.handle_press(K("alt_l"))
    h.handle_press(K("alt_r"))
    h.handle_release(K("alt_l"))
    h.handle_release(K("alt_r"))
    assert calls == [1]


def test_action_error_is_printed_not_raised(capsys):
    def boom():
        raise RuntimeError("nope")

    h = VoiceHotkey(on_chord=boom)

    class K:
        def __init__(self, name):
            self.name = name

    h.handle_press(K("alt_l"))
    h.handle_press(K("alt_r"))            # must not raise into the key listener
    assert "action failed" in capsys.readouterr().out


@pytest.fixture
def fake_call(monkeypatch):
    """A stand-in call session and no agent run, so toggle_voice can be tested alone."""
    from modules import call_mode, voice_handoff

    class Session:
        def __init__(self):
            self.state = "idle"
            self.calls = []

        def start(self, by="host", source="web"):
            self.calls.append(("start", by, source))
            self.state = "active"

        def end(self, reason="hang_up"):
            self.calls.append(("end", reason))
            self.state = "ended"

    s = Session()
    monkeypatch.setattr(call_mode, "session", lambda: s)
    monkeypatch.setattr(voice_handoff, "agent_running", lambda: False)
    return s


def test_toggle_starts_when_idle_then_ends(fake_call):
    assert vh.toggle_voice() == "started"
    assert fake_call.calls == [("start", "hotkey", "hotkey")]
    assert vh.toggle_voice() == "ended"
    assert fake_call.calls[-1] == ("end", "hang_up")


def test_chord_during_agent_work_cancels_it(monkeypatch, fake_call):
    from modules import voice_handoff
    asked = []
    monkeypatch.setattr(voice_handoff, "agent_running", lambda: True)
    monkeypatch.setattr(voice_handoff, "request_cancel", lambda why: asked.append(why))
    assert vh.toggle_voice() == "cancelled"
    assert asked == ["the Alt keys"]
    assert fake_call.calls == []                     # the call itself is untouched


def test_call_mode_off_also_turns_it_off(monkeypatch):
    monkeypatch.setenv("LUMI_VOICE_HOTKEY", "1")
    monkeypatch.setenv("LUMI_CALL_MODE", "0")
    assert vh.enabled() is False


# ---------- handoff: which messages go to the agent, and cancelling it ----------

from modules import voice_handoff as vo


@pytest.mark.parametrize("text", [
    "go find me a cheap flight to Atlanta",
    "agent: check my email for the invoice",
    "Lumi, use your tools to look up the weather in Marietta",
    "open my Downloads folder",
    "play lofi on YouTube",
    "remind me to call mom at 5",
])
def test_clear_tool_requests_go_to_the_agent(text):
    assert vo.wants_agent(text) is True


@pytest.mark.parametrize("text", [
    "how are you doing today",
    "what is the capital of France?",
    "tell me a joke",
    "I watched a great video yesterday",
    "do you like cats",
    "can you explain how black holes work",
    "",
])
def test_chat_stays_in_chat(text):
    assert vo.wants_agent(text) is False


def test_agent_prefix_is_stripped():
    assert vo.strip_prefix("agent: check my inbox") == "check my inbox"
    assert vo.strip_prefix("Lumi, agent mode - find my tax form") == "find my tax form"


def test_cancel_only_counts_while_a_run_is_open():
    vo.end()
    assert vo.request_cancel("test") is False
    vo.begin()
    try:
        assert vo.request_cancel("the Alt keys") is True
        assert vo.cancel_requested() is True
        assert vo.cancelled_by() == "the Alt keys"
    finally:
        vo.end()
    assert vo.cancel_requested() is False and vo.agent_running() is False


@pytest.mark.parametrize("text", ["stop", "Stop that.", "cancel that", "lumi stop"])
def test_stop_phrases(text):
    assert vo.is_stop_phrase(text) is True


@pytest.mark.parametrize("text", ["stop the music", "don't stop now", "I can't stop laughing"])
def test_other_speech_is_not_a_stop(text):
    assert vo.is_stop_phrase(text) is False


# ---------- Ctrl+Alt keys ----------

class _Tts:
    def __init__(self, speaking=True):
        self.speaking, self.calls = speaking, []

    def interrupt(self, source="voice"):
        self.calls.append(source)
        return self.speaking


class _Mic:
    def __init__(self):
        self.toggles = 0

    def toggle_mic(self):
        self.toggles += 1


def test_mute_and_stop_interrupts_her_and_toggles_the_mic():
    tts, mic = _Tts(speaking=True), _Mic()
    sig = SimpleNamespace(tts_instance=tts, mic_input=mic)
    assert vh.mute_and_stop(sig) == "stopped"
    assert tts.calls == ["Ctrl+Alt+M"] and mic.toggles == 1


def test_mute_and_stop_when_she_is_quiet_still_toggles_the_mic():
    tts, mic = _Tts(speaking=False), _Mic()
    sig = SimpleNamespace(tts_instance=tts, mic_input=mic)
    assert vh.mute_and_stop(sig) == "mic toggled"
    assert mic.toggles == 1


def test_mute_and_stop_without_a_voice_or_mic_does_not_raise():
    assert vh.mute_and_stop(SimpleNamespace()) == "mic toggled"


def test_swap_persona_turns_lux_on_then_off(monkeypatch):
    from modules import shadow
    state = {"on": False}
    monkeypatch.setattr(shadow, "active", lambda: state["on"])
    monkeypatch.setattr(shadow, "set_active", lambda on: state.update(on=on))
    assert vh.swap_persona() == "lux on"
    assert vh.swap_persona() == "lux off"


def test_ctrl_alt_keys_are_the_documented_combos(monkeypatch, tmp_path):
    pytest.importorskip("pynput")
    from modules import hotkey_config
    monkeypatch.setattr(hotkey_config, "PATH", str(tmp_path / "hotkeys.json"))
    # Push-to-talk's listener follows LUMI_PUSH_TO_TALK by default (Settings -> Hotkeys can change it).
    monkeypatch.setenv("LUMI_PUSH_TO_TALK", "1")
    specs, _ = vh.CtrlAltHotkeys.combos(None)
    from pynput.keyboard import Key, KeyCode
    keys = [sorted(str(k) for k in keys_) for keys_, _ in specs]
    assert keys == [sorted(str(k) for k in {Key.ctrl, Key.alt, KeyCode.from_char(c)}) for c in "msp"]


# ---------- push-to-talk (Ctrl+Alt+P) ----------

def test_push_to_talk_is_off_unless_switched_on(monkeypatch):
    monkeypatch.delenv("LUMI_PUSH_TO_TALK", raising=False)
    assert vh.push_to_talk_only() is False
    monkeypatch.setenv("LUMI_PUSH_TO_TALK", "1")
    assert vh.push_to_talk_only() is True


def test_ptt_open_while_held_and_for_the_grace_after_release():
    sig = SimpleNamespace()
    assert vh.ptt_open(sig, now=10.0) is False
    vh.ptt_press(sig)
    assert vh.ptt_open(sig, now=10.5) is True
    vh.ptt_release(sig, now=11.0)
    assert vh.ptt_open(sig, now=11.0 + vh.PTT_RELEASE_GRACE_S - 0.1) is True
    assert vh.ptt_open(sig, now=11.0 + vh.PTT_RELEASE_GRACE_S + 0.1) is False


def test_ptt_release_without_press_changes_nothing():
    sig = SimpleNamespace()
    vh.ptt_release(sig, now=5.0)
    assert not hasattr(sig, "ptt_until")


def test_mic_hears_nothing_outside_push_to_talk_when_switched_on(monkeypatch):
    from modules import audio_route
    from modules.mic_input import MicInput
    monkeypatch.setattr(audio_route, "pc_mic_paused", lambda s: False)
    mic = MicInput.__new__(MicInput)
    mic.is_listening = True
    mic.signals = SimpleNamespace(call_muted=False)
    monkeypatch.setenv("LUMI_PUSH_TO_TALK", "1")
    assert mic._hearing() is False                      # not held
    vh.ptt_press(mic.signals)
    assert mic._hearing() is True                       # held
    vh.ptt_release(mic.signals)
    assert mic._hearing() is True                       # grace after release
    monkeypatch.setenv("LUMI_PUSH_TO_TALK", "0")
    mic.signals.ptt_until = 0.0
    mic.signals.ptt_held = False
    assert mic._hearing() is True                       # mode off: open mic as before


def test_mute_still_wins_over_push_to_talk(monkeypatch):
    from modules import audio_route
    from modules.mic_input import MicInput
    monkeypatch.setattr(audio_route, "pc_mic_paused", lambda s: False)
    monkeypatch.setenv("LUMI_PUSH_TO_TALK", "1")
    mic = MicInput.__new__(MicInput)
    mic.is_listening = False
    mic.signals = SimpleNamespace(call_muted=False, ptt_held=True)
    assert mic._hearing() is False


def test_named_keys_match_what_the_listener_reports():
    # Found live: the listener reports F8 as <119>, so a set built with Key.f8 never fired.
    pytest.importorskip("pynput")
    from pynput import keyboard
    from pynput.keyboard import Key
    canon = keyboard.Listener().canonical
    keys = vh.pynput_keys("<ctrl>+<alt>+<f8>")
    assert canon(Key.f8) in keys and Key.ctrl in keys and Key.alt in keys
    assert canon(Key.space) in vh.pynput_keys("<ctrl>+<shift>+<space>")


def _fake_listener(monkeypatch):
    """pynput's Listener without a real keyboard hook; returns the last one started."""
    from pynput import keyboard
    canon = keyboard.Listener().canonical
    last = {}

    class Fake:
        def __init__(self, on_press=None, on_release=None):
            self.on_press, self.on_release, self.canonical = on_press, on_release, canon
            last["it"] = self
        def start(self): pass
        def stop(self): pass
    monkeypatch.setattr(keyboard, "Listener", Fake)
    return last


@pytest.mark.parametrize("env,switch", [("0", True), ("1", False)])
def test_the_settings_switch_decides_push_to_talk(monkeypatch, env, switch):
    """The mic follows the switch in Settings -> Hotkeys, not only LUMI_PUSH_TO_TALK."""
    from modules import hotkey_config
    monkeypatch.setenv("LUMI_PUSH_TO_TALK", env)
    monkeypatch.setattr(vh, "_ptt_on", None)
    _fake_listener(monkeypatch)
    monkeypatch.setattr(vh, "pynput_keys", lambda combo: frozenset({combo}))
    b = {"bindings": hotkey_config.defaults(), "enabled": {"push_to_talk": switch}}
    assert vh.CtrlAltHotkeys(SimpleNamespace(), b).start()
    assert vh.push_to_talk_only() is switch


def test_letting_go_of_a_function_key_ends_the_hold(monkeypatch):
    from modules import hotkey_config
    from pynput.keyboard import Key
    monkeypatch.setattr(vh, "_ptt_on", None)
    b = {"bindings": {**hotkey_config.defaults(), "push_to_talk": "<ctrl>+<alt>+<f9>"},
         "enabled": {"push_to_talk": True}}
    keys = vh.pynput_keys("<ctrl>+<alt>+<f9>")
    monkeypatch.setattr(vh, "pynput_keys", lambda combo: keys if "f9" in combo else frozenset({combo}))
    last = _fake_listener(monkeypatch)
    sig = SimpleNamespace()
    assert vh.CtrlAltHotkeys(sig, b).start()
    for k in (Key.ctrl_l, Key.alt_l, Key.f9):
        last["it"].on_press(k)
    assert sig.ptt_held is True
    last["it"].on_release(Key.f9)
    assert sig.ptt_held is False


def _esc_listener(monkeypatch, automation=True):
    """The shipped on_press with pynput's own key mapping, where Esc arrives as a raw code and once never matched."""
    from pynput import keyboard
    last = _fake_listener(monkeypatch)
    sig = SimpleNamespace(automation_active=automation)
    assert vh.CtrlAltHotkeys(sig).start()
    monkeypatch.setattr(automation_stop, "_her_esc_at", float("-inf"))
    automation_stop.clear()
    return lambda: last["it"].on_press(keyboard.Key.esc)


def test_escape_twice_stops_her(monkeypatch):
    esc = _esc_listener(monkeypatch)
    before = automation_stop.halts()
    esc()
    assert automation_stop.halts() == before
    esc()
    assert automation_stop.halts() == before + 1


def test_escape_twice_means_nothing_when_she_is_not_working(monkeypatch):
    esc = _esc_listener(monkeypatch, automation=False)
    before = automation_stop.halts()
    esc(), esc()
    assert automation_stop.halts() == before


def test_her_own_escapes_do_not_stop_her(monkeypatch):
    esc = _esc_listener(monkeypatch)
    before = automation_stop.halts()
    for _ in range(2):
        automation_stop.note_her_esc()
        esc()
    assert automation_stop.halts() == before
