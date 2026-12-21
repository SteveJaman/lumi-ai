import pytest

from modules import voice_session as vs


class Clock:
    def __init__(self):
        self.t = 100.0

    def __call__(self):
        return self.t


def mk():
    c = Clock()
    s = vs.VoiceSession(clock=c, wall=c)
    got = []
    s.subscribe(got.append)
    return s, c, got


BASE = dict(session_on=True, connected=True, muted=False, user_speaking=False,
            processing=False, assistant_speaking=False, interrupted_recently=False)


def d(**kw):
    return vs.derive_state({**BASE, **kw})


def test_reducer_each_state():
    assert d(session_on=False) == "inactive"
    assert d() == "listening"
    assert d(user_speaking=True) == "user_speaking"
    assert d(processing=True) == "processing"
    assert d(assistant_speaking=True) == "assistant_speaking"
    assert d(interrupted_recently=True) == "interrupted"
    assert d(muted=True) == "muted"
    assert d(connected=False) == "disconnected"
    assert d(mic_ready=False) == "connecting"


def test_reducer_priority_order():
    everything = dict(muted=True, interrupted_recently=True, assistant_speaking=True,
                      user_speaking=True, processing=True)
    assert d(connected=False, session_on=False, **everything) == "disconnected"
    assert d(session_on=False, **everything) == "inactive"
    assert d(**everything) == "muted"
    everything.pop("muted")
    assert d(**everything) == "interrupted"
    everything.pop("interrupted_recently")
    assert d(**everything) == "assistant_speaking"
    everything.pop("assistant_speaking")
    assert d(**everything) == "user_speaking"
    everything.pop("user_speaking")
    assert d(**everything) == "processing"


def test_level_clamp_and_threshold():
    s, c, got = mk()
    s.set_session(True)
    got.clear()
    s.set_mic_level(10 ** 9)
    assert s.mic_level == 1.0
    s.set_mic_level(-5)
    assert s.mic_level == 0.0
    got.clear()
    c.t += 1
    s.set_mic_level(0.5 * vs.LEVEL_FULL_SCALE)
    n = len(got)
    assert n == 1
    c.t += 1
    s.set_mic_level(0.505 * vs.LEVEL_FULL_SCALE)     # below 0.02
    assert len(got) == n
    c.t += 1
    s.set_mic_level(0.55 * vs.LEVEL_FULL_SCALE)
    assert len(got) == n + 1


def test_level_throttle():
    s, c, got = mk()
    s.set_session(True)
    got.clear()
    for i in range(200):
        c.t = 200.0 + i * 0.005          # 200 updates in one second
        s.set_mic_level((i % 2 + 1) * 0.3 * vs.LEVEL_FULL_SCALE)
    assert 1 <= len(got) <= 10


def test_state_changes_not_throttled():
    s, c, got = mk()
    s.set_session(True)
    got.clear()
    s.note_user_speaking(True)
    s.note_user_speaking(False)
    s.note_processing(True)
    assert [g["state"] for g in got] == ["user_speaking", "listening", "processing"]


def test_interrupt_hold():
    s, c, got = mk()
    s.set_session(True)
    s.note_assistant(True, "lumi")
    s.note_interrupt()
    assert s.state() == "interrupted"
    c.t += vs.INTERRUPT_HOLD_S - 0.1
    assert s.state() == "interrupted"
    s.note_assistant(False)
    c.t += 0.2
    assert s.state() == "listening"
    got.clear()
    s.tick()
    assert got and got[-1]["state"] == "listening"


def test_snapshot_keys_and_monotonic_seq():
    s, c, got = mk()
    s.set_session(True)
    snap = s.snapshot()
    assert set(snap) == {"v", "seq", "now", "state", "speaker", "mic_level",
                         "playback_level", "session_on", "muted"}
    assert snap["v"] == 1
    seqs = [g["seq"] for g in got]
    s.note_processing(True)
    s.note_processing(False)
    seqs = [g["seq"] for g in got]
    assert seqs == sorted(set(seqs))


def test_speaker_only_while_assistant_speaks():
    s, c, got = mk()
    s.set_session(True)
    assert s.snapshot()["speaker"] == ""
    s.note_assistant(True, "lux")
    assert s.snapshot()["speaker"] == "lux"
    assert got[-1]["speaker"] == "lux"
    s.note_assistant(False)
    assert s.snapshot()["speaker"] == ""
    assert got[-1]["speaker"] == ""


def test_session_off_resets_and_muted():
    s, c, got = mk()
    s.set_session(True)
    s.note_assistant(True, "lumi")
    s.set_muted(True)
    assert s.state() == "muted"
    s.set_session(False)
    assert s.state() == "inactive"
    assert s.snapshot()["playback_level"] == 0.0


def test_bad_subscriber_does_not_break():
    s, c, got = mk()
    s.subscribe(lambda snap: 1 / 0)
    s.set_session(True)
    assert got


def test_get_session_singleton():
    assert vs.get_session() is vs.get_session()


# ---- tick(signals) mapping ----
class _Sig:
    def __init__(self, **kw):
        self.mic_input = None
        self.call_active = False
        self.call_muted = False
        self.mic_muted = False
        self.AI_thinking = False
        self.AI_speaking = False
        self.__dict__.update(kw)


def _ticked(**kw):
    s = vs.VoiceSession()
    s.tick(_Sig(**kw))
    return s.state()


def test_tick_nothing_set_is_inactive():
    assert _ticked() == "inactive"


def test_tick_open_mic_alone_is_not_a_session():
    # The mic runs from boot; the bubble must not show for that alone.
    assert _ticked(mic_input=object()) == "inactive"


def test_tick_call_active_is_listening():
    assert _ticked(call_active=True) == "listening"


def test_tick_call_muted_is_muted():
    assert _ticked(call_active=True, call_muted=True) == "muted"
    assert _ticked(call_active=True, mic_muted=True) == "muted"


def test_tick_thinking_without_conversation_stays_inactive():
    # A typed chat message sets AI_thinking too; it must not open a voice session.
    assert _ticked(mic_input=object(), AI_thinking=True) == "inactive"
    assert _ticked(AI_thinking=True) == "inactive"


def _clocked():
    t = [1000.0]
    s = vs.VoiceSession(clock=lambda: t[0])
    return s, t


def test_recent_speech_keeps_the_session_live_then_it_idles():
    s, t = _clocked()
    s.note_user_speaking(True)
    s.note_user_speaking(False)
    s.tick(_Sig(mic_input=object()))
    assert s.state() == "listening"          # speech 0 s ago
    t[0] += vs.VOICE_IDLE_S - 1
    s.tick(_Sig(mic_input=object()))
    assert s.session_on is True              # still inside the idle window
    t[0] += 2
    s.tick(_Sig(mic_input=object()))
    assert s.session_on is False and s.state() == "inactive"


def test_assistant_speech_counts_as_activity():
    s, t = _clocked()
    s.note_assistant(True, "lumi")
    s.note_assistant(False)
    t[0] += 5
    s.tick(_Sig(mic_input=object()))
    assert s.session_on is True
