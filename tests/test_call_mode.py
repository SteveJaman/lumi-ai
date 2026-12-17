"""Call mode (modules/call_mode.py): the session state machine, the max length, hang-up flushing
speech, mute, the idle ring, the kill switch, and the web routes. No mic, speakers, models or
network: the mic is MicInput built without a recorder, TTS is a fake, time is a fake clock."""

import os
import struct
import time
from types import SimpleNamespace

import pytest

from modules import call_mode, duplex
from modules.call_mode import CallScheduler, CallSession


@pytest.fixture(autouse=True)
def call_on(monkeypatch):
    monkeypatch.setenv("LUMI_CALL_MODE", "1")
    monkeypatch.delenv("LUMI_CALL_MAX_MINUTES", raising=False)
    monkeypatch.delenv("LUMI_CALL_IDLE_TRIGGER", raising=False)
    monkeypatch.delenv("LUMI_CALL_IDLE_MIN", raising=False)
    call_mode.SESSION.reset_for_new()
    call_mode.SESSION.signals = None
    yield
    call_mode.SESSION.reset_for_new()
    call_mode.SESSION.signals = None


class Clock:
    def __init__(self, t=1000.0):
        self.t = t

    def __call__(self):
        return self.t

    def advance(self, s):
        self.t += s


class FakeTTS:
    def __init__(self):
        self.interrupts = []
        self.queue = ["a line", "another line"]
        self.recent_spoken = []

    def interrupt(self, source="voice"):
        self.interrupts.append(source)
        was = bool(self.queue)
        self.queue.clear()                      # TTS.interrupt -> stop() clears both queues
        return was


def make_signals(**kw):
    s = SimpleNamespace(history=[], terminate=False, AI_thinking=False, AI_speaking=False,
                        mic_ready=True, mic_muted=False, tts_instance=FakeTTS())
    for k, v in kw.items():
        setattr(s, k, v)
    return s


def make_mic(signals):
    from modules import backchannel, mic_input
    m = mic_input.MicInput(signals, enabled=False)
    m.recorder = SimpleNamespace(post_speech_silence_duration=2.2)
    m.enabled = True
    return m


@pytest.fixture
def rig(monkeypatch, tmp_path):
    from modules import backchannel
    monkeypatch.setattr(backchannel, "CACHE_ROOT", str(tmp_path))
    clock = Clock()
    sig = make_signals()
    mic = make_mic(sig)
    sess = CallSession(sig, clock=clock, wall=lambda: 5000.0 + (clock.t - 1000.0))
    events = []
    sess.add_listener(lambda e, p: events.append((e, p)))
    sess.clock, sess.mic, sess.sig, sess.events = clock, mic, sig, events
    return sess


# ── transitions and the timer ───────────────────────────────────
def test_start_and_end_transitions_and_timer(rig):
    assert rig.state == "idle"
    snap = rig.start("host", "web")
    assert snap["state"] == "active" and rig.sig.call_active is True
    rig.clock.advance(75)
    assert rig.snapshot()["elapsed_s"] == 75.0
    snap = rig.end("hang_up")
    assert snap["state"] == "ended" and snap["duration_s"] == 75.0 and snap["end_reason"] == "hang_up"
    rig.clock.advance(500)
    assert rig.snapshot()["elapsed_s"] == 75.0           # the timer stops at hang-up
    names = [e for e, _ in rig.events]
    assert names.count("call_ended") == 1 and "call_state" in names
    assert rig.sig.call_active is False
    # and a new call starts clean
    assert rig.start()["state"] == "active" and rig.snapshot()["elapsed_s"] == 0.0


def test_start_twice_and_end_when_idle_are_no_ops(rig):
    rig.start()
    started = rig.started_at
    rig.clock.advance(10)
    rig.start()
    assert rig.started_at == started
    rig.end()
    rig.end()
    assert [e for e, _ in rig.events].count("call_ended") == 1
    assert CallSession(make_signals()).end()["state"] == "idle"


def test_max_minutes_auto_hangs_up_with_a_notice(rig, monkeypatch):
    monkeypatch.setenv("LUMI_CALL_MAX_MINUTES", "2")
    rig.start()
    rig.clock.advance(119)
    assert rig.tick() in (None, "pushed") and rig.state == "active"
    rig.clock.advance(2)
    assert rig.tick() == "max_length"
    assert rig.state == "ended" and rig.end_reason == "max_length"
    ended = [p for e, p in rig.events if e == "call_ended"][0]
    assert ended["reason"] == "max_length" and "time limit" in ended["message"]
    assert any("2 minute limit" in m["content"] for m in rig.sig.history)   # not silent: a chat notice


def test_default_max_is_sixty_minutes():
    assert call_mode.max_minutes() == 60.0


# ── mic: continuous listening, restore on hang-up ───────────────
def test_start_opens_the_mic_and_hang_up_restores_how_it_was(rig):
    rig.mic.is_listening = False                     # you had muted it with the hotkey
    rig.sig.mic_muted = True
    rig.start()
    assert rig.mic.is_listening is True and rig.sig.mic_muted is False
    rig.end()
    assert rig.mic.is_listening is False and rig.sig.mic_muted is True


def test_mic_unavailable_is_an_inline_error(monkeypatch):
    sig = make_signals()                             # no MicInput registered
    s = CallSession(sig)
    snap = s.start()
    assert snap["mic"] == "unavailable" and "Mic unavailable" in snap["error"]
    s.end()


def test_mic_loading_until_ready(rig):
    rig.sig.mic_ready = False
    assert rig.start()["mic"] == "loading"


# ── hang-up flushes speech ──────────────────────────────────────
def test_hang_up_flushes_tts_and_drops_a_held_turn(rig):
    rig.start()
    rig.mic.turns.hold("so I was saying and", 0.0)
    rig.end("hang_up")
    assert rig.sig.tts_instance.interrupts == ["call hang up"]
    assert rig.sig.tts_instance.queue == []
    assert rig.mic.turns.pending == ""


def test_spoken_hang_up_ends_the_call_and_is_not_a_chat_turn(rig):
    rig.start()
    call_mode.SESSION = rig                          # the module-level session is what MicInput asks
    try:
        assert rig.mic._screen_transcript("Hang up.") is True
    finally:
        call_mode.SESSION = CallSession()
    assert rig.state == "ended" and rig.end_reason == "voice"
    assert any(e == "call_ended" for e, _ in rig.events)


@pytest.mark.parametrize("text, hit", [
    ("hang up", True), ("Hang up!", True), ("ok, hang up now", True), ("Lumi, end the call", True),
    ("please hang up", True), ("end call", True),
    ("don't hang up on me yet", False), ("I had to hang up on my boss", False),
    ("hang on a second", False), ("", False)])
def test_hang_up_phrase_is_only_a_bare_request(text, hit):
    assert call_mode.is_hang_up_phrase(text) is hit


def test_hang_up_phrase_does_nothing_outside_a_call(rig):
    call_mode.SESSION = rig
    try:
        assert call_mode.hang_up_phrase("hang up") is False
    finally:
        call_mode.SESSION = CallSession()


# ── mute ────────────────────────────────────────────────────────
def test_mute_stops_mic_input_but_keeps_the_call(rig):
    rig.start()
    assert rig.mic._hearing() is True
    rig.set_muted(True)
    assert rig.state == "active" and rig.snapshot()["mic"] == "muted"
    assert rig.mic._hearing() is False                # chunks and VAD are ignored
    posted = []
    rig.sig.add_message = lambda *a, **k: posted.append(a)
    assert rig.mic._deliver("a sentence that was mid-flight") is False
    assert posted == []                               # nothing becomes a turn
    rig.set_muted(False)
    assert rig.mic._hearing() is True


def test_mute_resets_on_a_new_call_and_needs_an_active_call(rig):
    assert rig.set_muted(True)["muted"] is False
    rig.start()
    rig.set_muted(True)
    rig.end()
    rig.start()
    assert rig.snapshot()["muted"] is False and rig.sig.call_muted is False


# ── barge-in in a call ──────────────────────────────────────────
def pcm(level, n=512):
    return struct.pack(f"<{n}h", *([level, -level] * (n // 2)))


def test_barge_in_by_the_usual_duplex_rules_in_a_call(rig):
    calls = []
    rig.sig.tts_instance = SimpleNamespace(
        interrupt=lambda source: calls.append(source) or True, playback_level=duplex.PlaybackLevel(),
        recent_spoken=[])
    rig.start()
    rig.sig.AI_speaking = True
    rig.mic._on_vad_start()
    assert rig.mic.barge.pending and calls == []
    rig.mic._on_partial_update("could you also")
    for _ in range(45):                                # sustained speech: past the commit window
        rig.mic._on_chunk(pcm(3000))
    assert calls == ["mic"]
    assert rig.mic._screen_transcript("could you also check the weather") is False


def test_backchannel_over_her_is_dropped_in_a_call(rig):
    calls = []
    rig.sig.tts_instance = SimpleNamespace(
        interrupt=lambda source: calls.append(source) or True, playback_level=duplex.PlaybackLevel(),
        recent_spoken=[])
    rig.start()
    rig.sig.AI_speaking = True
    rig.mic._on_vad_start()
    for _ in range(20):
        rig.mic._on_chunk(pcm(3000))
    rig.mic._on_partial_update("yeah")
    assert rig.mic._screen_transcript("Yeah.") is True and calls == []


def test_continuation_window_holds_in_a_call(rig):
    calls = []
    rig.sig.tts_instance = SimpleNamespace(
        interrupt=lambda source: calls.append(source) or True, playback_level=duplex.PlaybackLevel(),
        recent_spoken=[], yield_turn=lambda why: True)
    rig.start()
    rig.mic._turnhold().final("so my plan is", rig.mic._clock())    # you just finished a (trailing) final
    rig.sig.AI_speaking = True
    rig.mic._on_vad_start()
    assert rig.mic.barge.continuation is True           # the 2.5 s window: only strong words stop her
    rig.mic._on_partial_update("and then")
    for _ in range(45):
        rig.mic._on_chunk(pcm(3000))
    assert calls == []


def test_push_to_talk_interrupt_flushes_speech_only_in_a_call(rig):
    assert rig.interrupt() is False
    rig.start()
    assert rig.interrupt() is True
    assert rig.sig.tts_instance.interrupts == ["call push-to-talk"]


# ── captions and who is speaking ────────────────────────────────
def test_captions_follow_the_chat_and_her_current_line(rig):
    rig.start()
    rig.on_history("add", 0, [{"role": "user", "content": "what's the weather like"}])
    rig.on_history("add", 1, [{"role": "assistant", "content": "Sunny, I think."}])
    rig.on_history("add", 2, [{"role": "assistant", "content": "hidden note", "hidden": True}])
    rig.on_history("add", 3, [{"role": "assistant", "content": "ok", "source": "command"}])
    snap = rig.snapshot()
    assert snap["caption_user"] == "what's the weather like" and snap["caption_her"] == "Sunny, I think."
    rig.sig.AI_speaking = True
    rig.sig.speaking_as = "shadow"
    rig.sig.tts_instance.recent_spoken.append((time.time(), "Rain tomorrow, though."))
    snap = rig.snapshot()
    assert snap["speaking"] is True and snap["persona"]["id"] == "lux" and snap["persona"]["name"] == "Lux"
    assert snap["caption_her"] == "Rain tomorrow, though."
    rig.sig.speaking_as = ""
    assert rig.snapshot()["persona"]["id"] == "lumi"


def test_tick_pushes_only_when_something_changed(rig):
    rig.start()
    rig.events.clear()
    assert rig.tick() == "pushed"
    assert rig.tick() is None
    rig.sig.AI_speaking = True
    assert rig.tick() == "pushed"


# ── incoming call and the idle trigger ──────────────────────────
def test_idle_trigger_is_off_by_default(rig):
    sch = CallScheduler(rig.sig, idle_fn=lambda: 99999.0, call=rig)
    assert sch.tick() is None and rig.state == "idle"


def test_idle_trigger_rings_once_and_never_opens_the_mic(rig, monkeypatch):
    monkeypatch.setenv("LUMI_CALL_IDLE_TRIGGER", "1")
    monkeypatch.setenv("LUMI_CALL_IDLE_MIN", "10")
    idle = {"s": 300.0}
    sch = CallScheduler(rig.sig, idle_fn=lambda: idle["s"], call=rig)
    assert sch.tick() is None and rig.state == "idle"           # only 5 min idle
    idle["s"] = 601.0
    assert sch.tick() == "ringing" and rig.state == "ringing"
    assert getattr(rig.sig, "call_active", False) is False      # ringing is not a call: the mic isn't touched
    assert rig.snapshot()["ring_reason"] == "idle"
    assert sch.tick() is None                                   # one ring per idle stretch
    rig.decline()
    assert sch.tick() is None and rig.state == "ended"
    idle["s"] = 0.0
    sch.tick()                                                  # you came back
    idle["s"] = 700.0
    assert sch.tick() == "ringing"


def test_ring_accept_opens_the_call_and_a_missed_ring_expires(rig):
    rig.ring()
    assert rig.state == "ringing"
    rig.clock.advance(31)
    assert rig.tick() == "missed" and rig.state == "ended" and rig.end_reason == "missed"
    rig.ring()
    assert rig.accept()["state"] == "active" and rig.sig.call_active is True


def test_idle_trigger_waits_while_she_is_busy_or_in_gaming_mode(rig, monkeypatch):
    monkeypatch.setenv("LUMI_CALL_IDLE_TRIGGER", "1")
    sch = CallScheduler(rig.sig, idle_fn=lambda: 99999.0, call=rig)
    rig.sig.AI_speaking = True
    assert sch.tick() is None
    rig.sig.AI_speaking = False
    from modules import gaming_mode
    monkeypatch.setattr(gaming_mode, "is_enabled", lambda: True)
    assert sch.tick() is None and rig.state == "idle"


def test_idle_trigger_does_not_ring_during_a_call(rig, monkeypatch):
    monkeypatch.setenv("LUMI_CALL_IDLE_TRIGGER", "1")
    sch = CallScheduler(rig.sig, idle_fn=lambda: 99999.0, call=rig)
    rig.start()
    assert sch.tick() in (None, "pushed") and rig.state == "active"


# ── kill switch ─────────────────────────────────────────────────
def test_kill_switch(rig, monkeypatch):
    monkeypatch.setenv("LUMI_CALL_MODE", "0")
    assert call_mode.enabled() is False
    assert "off" in call_mode.command("", rig.sig)
    sch = CallScheduler(rig.sig, idle_fn=lambda: 99999.0, call=rig)
    monkeypatch.setenv("LUMI_CALL_IDLE_TRIGGER", "1")
    assert sch.tick() is None and rig.state == "idle"
    call_mode.SESSION = rig
    try:
        rig.state = "active"
        assert call_mode.hang_up_phrase("hang up") is False
    finally:
        call_mode.SESSION = CallSession()


# ── adapter seam ────────────────────────────────────────────────
def test_local_adapter_is_the_only_adapter_and_follows_the_call(rig):
    assert isinstance(rig.adapter, call_mode.LocalAdapter) and rig.adapter.live is False
    rig.start()
    assert rig.adapter.live is True
    rig.end()
    assert rig.adapter.live is False
    rig.adapter.on_audio(lambda b: None)
    rig.adapter.send_audio(b"")


# ── !call ───────────────────────────────────────────────────────
def test_call_command(rig):
    call_mode.SESSION = rig
    try:
        assert "No call to end" in call_mode.command("end", rig.sig)
        assert "Call started" in call_mode.command("", rig.sig)
        assert rig.state == "active" and rig.source == "command"
        assert "already" in call_mode.command("", rig.sig)
        assert "Muted" in call_mode.command("mute", rig.sig) and rig.muted
        assert "Unmuted" in call_mode.command("unmute", rig.sig)
        assert "On a call" in call_mode.command("status", rig.sig)
        assert call_mode.command("end", rig.sig) == "Call ended." and rig.state == "ended"
        assert "!call" in call_mode.command("bogus", rig.sig)
    finally:
        call_mode.SESSION = CallSession()


# ── web: routes and socket events ───────────────────────────────
def test_routes_payloads_and_phone_rules(live_lumi):
    from tests.conftest import PUBLIC, LOCAL

    async def scenario(live):
        assert (await live.local.get("/api/call")).status == 401
        csrf = await live.register()
        h = {"Origin": LOCAL, "X-CSRF-Token": csrf}
        r = await live.local.get("/api/call")
        body = await r.json()
        assert r.status == 200 and body["state"] == "idle" and body["remote"] is False
        assert body["persona"]["id"] == "lumi" and body["max_minutes"] == 60.0

        assert (await live.local.post("/api/call", json={"action": "start"})).status == 403   # CSRF
        r = await live.local.post("/api/call", json={"action": "start"}, headers=h)
        body = await r.json()
        assert r.status == 200 and body["state"] == "active" and body["by"] == "host"
        for key in ("muted", "mic", "persona", "speaking", "caption_user", "caption_her", "started_at",
                    "elapsed_s", "end_reason", "error", "server_time"):
            assert key in body

        r = await live.local.post("/api/call", json={"action": "mute"}, headers=h)
        assert (await r.json())["muted"] is True
        assert (await live.local.post("/api/call", json={"action": "nope"}, headers=h)).status == 400

        # the phone (tunnel port) may read and drive it, with its own login + CSRF
        resp, rcsrf = await live.remote_login()
        assert resp.status == 200
        rh = {"Origin": PUBLIC, "X-CSRF-Token": rcsrf}
        r = await live.remote.get("/api/call", headers={"Origin": PUBLIC})
        assert r.status == 200 and (await r.json())["remote"] is True
        r = await live.remote.post("/api/call", json={"action": "end"}, headers=rh)
        body = await r.json()
        assert r.status == 200 and body["state"] == "ended" and body["end_reason"] == "hang_up"
        r = await live.remote.post("/api/call", json={"action": "start"}, headers=rh)
        assert r.status == 403 and "PC's mic" in (await r.json())["error"]     # host only by default
        os.environ["LUMI_CALL_REMOTE_START"] = "1"
        try:
            r = await live.remote.post("/api/call", json={"action": "start"}, headers=rh)
            body = await r.json()
            assert body["state"] == "active" and body["by"] == "remote" and body["source"] == "remote"
        finally:
            os.environ.pop("LUMI_CALL_REMOTE_START", None)
        await live.local.post("/api/call", json={"action": "end"}, headers=h)
    live_lumi(scenario)


def test_routes_are_404_when_the_kill_switch_is_off(live_lumi, monkeypatch):
    from tests.conftest import LOCAL

    async def scenario(live):
        csrf = await live.register()
        monkeypatch.setenv("LUMI_CALL_MODE", "0")
        assert (await live.local.get("/api/call")).status == 404
        r = await live.local.post("/api/call", json={"action": "start"},
                                  headers={"Origin": LOCAL, "X-CSRF-Token": csrf})
        assert r.status == 404
        assert call_mode.SESSION.state == "idle"
    live_lumi(scenario)


def test_socket_call_events_reach_the_call_room(live_lumi):
    import socketio
    from tests.conftest import LOCAL

    async def scenario(live):
        csrf = await live.register()
        cookies = {c.key: c.value for c in live.local.cookie_jar}
        got = []
        client = socketio.AsyncClient()

        @client.on("call_state")
        async def _s(data):
            got.append(("call_state", data))

        @client.on("call_ended")
        async def _e(data):
            got.append(("call_ended", data))

        cookie = "; ".join(f"{k}={v}" for k, v in cookies.items())
        await client.connect(live.local_url, headers={"Cookie": cookie, "Origin": LOCAL},
                             transports=["websocket"])
        await client.emit("call_join")
        await client.sleep(0.3)
        assert got and got[0][1]["state"] == "idle"
        await client.emit("call_start")
        await client.sleep(0.3)
        assert any(e == "call_state" and d["state"] == "active" for e, d in got)
        await client.emit("call_mute", {"muted": True})
        await client.sleep(0.3)
        assert call_mode.SESSION.muted is True
        await client.emit("call_end")
        await client.sleep(0.3)
        assert any(e == "call_ended" and d["reason"] == "hang_up" for e, d in got)
        await client.disconnect()
    live_lumi(scenario)
