"""v1.0.1 item 8: playback-reference echo check, BARGE_IN_COMMIT_MS, clause-chunked TTS."""

import math
import random
import types

import constants
from modules import duplex


def _play_and_mic(echo_like, t0=1000.0):
    """Her playback every 23 ms, the mic every 32 ms for 1 s. echo_like: the mic follows her
    loudness 80 ms late; else it's someone else's speech rhythm."""
    level, guard = duplex.PlaybackLevel(), duplex.EchoGuard()
    rng = random.Random(3)
    def hers(t):
        return 2000 + 1800 * math.sin(2 * math.pi * 3.1 * t)
    t = t0
    while t < t0 + 1.0:
        level.note(hers(t), now=t)
        t += 0.023
    t = t0
    while t < t0 + 1.0:
        v = 0.6 * hers(t - 0.08) if echo_like else 1500 + 1400 * math.sin(2 * math.pi * 1.3 * t + 2) + rng.uniform(-300, 300)
        guard.note_mic(v, now=t)
        t += 0.032
    return level, guard, t0 + 1.0


def test_echo_follows_her_playback():
    level, guard, now = _play_and_mic(echo_like=True)
    assert guard.correlates(level, now) >= duplex.ECHO_CORR
    assert guard.is_user_voice(5000, 2000, level, now) is False       # loud, but it's her


def test_your_voice_doesnt():
    level, guard, now = _play_and_mic(echo_like=False)
    assert guard.correlates(level, now) < duplex.ECHO_CORR
    assert guard.is_user_voice(5000, 2000, level, now) is True


def test_no_reference_or_too_little_data_falls_back_to_loudness():
    g = duplex.EchoGuard()
    assert g.is_user_voice(5000, 2000) is True                         # no reference given
    assert g.correlates(duplex.PlaybackLevel(), 0.0) == 0.0            # nothing to compare


def test_commit_ms_default_env_and_constant(monkeypatch):
    monkeypatch.delenv("LUMI_BARGE_IN_COMMIT_MS", raising=False)
    assert constants.BARGE_IN_COMMIT_MS == 1200 and duplex.commit_ms() == 1200
    monkeypatch.setenv("LUMI_BARGE_IN_COMMIT_MS", "800")
    assert duplex.commit_ms() == 800
    b = duplex.BargeIn()
    b.arm("speaking")
    b.on_partial("hold the phone there")
    assert sum(b.on_chunk(True, 32) for _ in range(20)) == 0           # 640 ms
    assert sum(b.on_chunk(True, 32) for _ in range(6)) == 1            # 832 ms >= 800


def test_a_cough_never_commits():
    b = duplex.BargeIn()
    b.arm("speaking")
    assert sum(b.on_chunk(True, 32) for _ in range(10)) == 0           # 320 ms of noise
    assert b.resolve_final("Hm.") == "drop"


# ── clause-chunked TTS ──

def _stream():
    import modules.prompter as P
    pushed = []
    host = types.SimpleNamespace(signals=types.SimpleNamespace(history=[], speech_epoch=0),
                                 _push_to_tts=pushed.append)
    return P, P._SpokenStream(host), pushed


def test_first_clause_is_spoken_before_the_sentence_ends():
    P, s, pushed = _stream()
    for piece in ["Honestly, the best part of rainy ", "days is the sound, ", "and the smell"]:
        s.feed(piece)
    assert pushed == ["Honestly, the best part of rainy days is the sound,"]
    s.feed(" of wet pavement. Okay?")
    s.finish(False)
    assert pushed[1:] == ["and the smell of wet pavement.", "Okay?"]


def test_short_openers_wait_for_more_and_later_sentences_stay_whole():
    P, s, pushed = _stream()
    s.feed("Oh wow, that's cool. Then later, after all of that happened, we")
    assert pushed == ["Oh wow, that's cool."]


def test_clauses_can_be_turned_off(monkeypatch):
    monkeypatch.setenv("LUMI_TTS_CLAUSES", "0")
    P, s, pushed = _stream()
    s.feed("Honestly, the best part of rainy days is the sound, and")
    assert pushed == []
