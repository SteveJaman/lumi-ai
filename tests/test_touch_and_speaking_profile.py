"""v1.2 touch policy (modules/avatar_touch.py) and speaking profile (VtubeStudio.compute_frame).

Touch: one reaction per avatar every LUMI_TOUCH_COOLDOWN_S (20 s), one gate per avatar shared
by her VTube Studio face and her web fallback face, and nothing while a reply plays.
Speaking profile: lip-sync and eye contact blend in over the idle sway and back out, smoothly;
LUMI_SPEAKING_PROFILE=0 goes back to the old switch.
"""
import queue
import types

import pytest

import modules.vtubeStudio as vs
from modules import avatar_touch as at
from modules import stage_motion as sm


def _signals(speaking=False):
    return types.SimpleNamespace(AI_speaking=speaking, last_message_time=0.0, history=[],
                                 terminate=False, sio_queue=queue.SimpleQueue(), tts_queue=queue.Queue())


def _vts(signals, persona="lumi"):
    return vs.VtubeStudio(signals, enabled=True, persona=persona)


# ---- touch policy ----
def test_rapid_taps_give_one_reaction(monkeypatch):
    monkeypatch.delenv("LUMI_TOUCH_COOLDOWN_S", raising=False)
    s = sm.StageMotion(_signals())
    got = [s.touch(zone, "poke", now=100.0 + i * 0.2) for i, zone in enumerate(["head", "body", "ear", "cheek"] * 5)]
    assert sum(r is not None for r in got) == 1
    assert s.touch("head", "poke", now=100.0 + at.TOUCH_COOLDOWN_S - 0.1) is None
    assert s.touch("head", "poke", now=100.0 + at.TOUCH_COOLDOWN_S + 0.1) is not None


def test_cooldown_comes_from_the_environment(monkeypatch):
    monkeypatch.setenv("LUMI_TOUCH_COOLDOWN_S", "5")
    gate = at.TouchGate()
    assert at.on_avatar_interact("head", "pat", 0.0, gate=gate) is not None
    assert at.on_avatar_interact("body", "poke", 4.0, gate=gate) is None
    assert gate.remaining(4.0) == pytest.approx(1.0)
    assert at.on_avatar_interact("body", "poke", 5.5, gate=gate) is not None


@pytest.mark.parametrize("raw, want", [("", 20.0), ("abc", 20.0), ("nan", 20.0), ("-3", 0.0),
                                       ("99999", at.MAX_TOUCH_COOLDOWN_S), ("7.5", 7.5)])
def test_cooldown_setting_is_clamped(monkeypatch, raw, want):
    monkeypatch.setenv("LUMI_TOUCH_COOLDOWN_S", raw)
    assert at.touch_cooldown_s() == want


def test_zero_goes_back_to_the_old_per_zone_rule(monkeypatch):
    monkeypatch.setenv("LUMI_TOUCH_COOLDOWN_S", "0")
    gate = at.TouchGate()
    assert at.on_avatar_interact("head", "pat", 0.0, gate=gate) is not None
    assert at.on_avatar_interact("body", "poke", 0.5, gate=gate) is not None     # another zone
    assert at.on_avatar_interact("head", "poke", 1.0, gate=gate) is None         # same zone within 2 s


def test_a_tap_during_a_reply_does_not_interrupt_it(monkeypatch):
    monkeypatch.delenv("LUMI_TOUCH_COOLDOWN_S", raising=False)
    signals = _signals(speaking=True)
    s = sm.StageMotion(signals)
    v = _vts(signals)
    for face in (s, v):
        assert face.touch("head", "pat", now=10.0) is None
    assert signals.AI_speaking is True and signals.tts_queue.empty()             # her line plays on
    assert s._emotion.tag is None and v._emotion.tag is None                     # no expression mid-line
    signals.AI_speaking = False                                                  # the reply ended
    assert s.touch("head", "pat", now=11.0) is not None                          # no cooldown was used


def test_each_avatar_has_one_gate_for_both_faces(monkeypatch):
    monkeypatch.delenv("LUMI_TOUCH_COOLDOWN_S", raising=False)
    signals = _signals()
    web_lumi, vts_lumi = sm.StageMotion(signals), _vts(signals)
    web_lux, vts_lux = sm.StageMotion(signals, persona="lux"), _vts(signals, persona="lux")
    assert web_lumi._gate is at.gate_for("lumi") and web_lux._gate is at.gate_for("lux")
    assert web_lumi.touch("head", "poke", now=50.0) is not None
    assert vts_lumi.touch("head", "poke", now=51.0) is None                      # Lumi's other face: same cooldown
    assert vts_lux.touch("head", "poke", now=51.0) is not None                   # Lux's cooldown is her own
    assert web_lux.touch("body", "poke", now=52.0) is None


def test_the_vts_face_plays_a_reaction_the_web_face_allowed():
    signals = _signals()
    v = _vts(signals)
    r = sm.StageMotion(signals).touch("head", "poke", now=60.0)
    v.apply_touch(r, now=60.0)
    assert v._emotion.tag == "surprised"
    v.apply_touch(None)                                                          # nothing to play


def test_controller_for_never_falls_back_to_lumis():
    signals = _signals()
    lumi = _vts(signals)
    lumi.API = object()
    assert vs.controller_for([lumi], "lumi") is lumi
    assert vs.controller_for([lumi], "lux") is None
    assert vs.pick([lumi], "lux") is lumi                                        # speech still falls back


# ---- speaking profile ----
def _run(face, timeline, fps=60, start=1000.0):
    """Frames for [(speaking, seconds), ...]; returns [(t, speaking, sway amount, frame)]."""
    amounts = []
    real = face._sway.sample

    def sample(t, amount, micro=1.0):
        amounts.append(amount)
        return real(t, amount, micro=micro)
    face._sway.sample = sample
    face._session_start = start
    face._last_frame_t = start
    face._last_interaction_time = start + 1e6              # never drifts into "idle"
    out, now = [], start
    for speaking, seconds in timeline:
        for _ in range(int(seconds * fps)):
            now += 1.0 / fps
            frame = face.compute_frame(now, speaking)
            out.append((now, speaking, amounts[-1], frame))
    return out


def _faces():
    return [sm.StageMotion(_signals()), sm.StageMotion(_signals(), persona="lux")]


def test_profile_suppresses_then_restores_idle_sway(monkeypatch):
    monkeypatch.delenv("LUMI_SPEAKING_PROFILE", raising=False)
    for face in _faces():
        frames = _run(face, [(False, 1.0), (True, 2.0), (False, 4.0)])
        idle = frames[59][2]
        speaking = frames[60 + 119][2]
        back = frames[-1][2]
        assert speaking / idle == pytest.approx(1.0 - vs.SPEAK_SWAY_DAMP, abs=0.02)   # sway mostly gone
        assert back / idle == pytest.approx(1.0, abs=0.02)                            # and all back


def test_profile_blends_smoothly_over_frames(monkeypatch):
    monkeypatch.delenv("LUMI_SPEAKING_PROFILE", raising=False)
    for face in _faces():
        frames = _run(face, [(False, 0.5), (True, 1.5), (False, 2.5)])
        idle = frames[0][2]
        ratios = [a / idle for _, _, a, _ in frames]
        steps = [abs(b - a) for a, b in zip(ratios, ratios[1:])]
        assert max(steps) < 0.05                                   # no visible jump at either edge
        rise = [r for (_, sp, _, _), r in zip(frames, ratios) if sp]
        assert rise[0] > 0.95 and rise[14] < rise[0] and rise[-1] < 0.45   # eases in over ~quarter second


def test_kill_switch_goes_back_to_the_old_switch(monkeypatch):
    monkeypatch.setenv("LUMI_SPEAKING_PROFILE", "0")
    face = sm.StageMotion(_signals())
    frames = _run(face, [(False, 0.5), (True, 0.5)])
    idle, first_speaking = frames[29][2], frames[30][2]
    assert first_speaking / idle == pytest.approx(0.85, abs=0.01)      # the old instant 85%


def test_eye_contact_blends_in_and_saccades_and_blinks_stay(monkeypatch):
    monkeypatch.delenv("LUMI_SPEAKING_PROFILE", raising=False)
    face = sm.StageMotion(_signals())
    calls = {"gaze": 0, "blink": 0}

    def gaze(t, mode, lively=False):
        calls["gaze"] += 1
        return 0.8, 0.4

    def blink(t, rate=1.0, sleepy=False):
        calls["blink"] += 1
        return 1.0
    face._gaze.value = gaze
    face._blink.value = blink
    frames = _run(face, [(True, 2.0)])
    eye_x = frames[-1][3]["ParamEyeBallX"]
    assert eye_x == pytest.approx(0.8 * (1.0 - vs.SPEAK_EYE_CONTACT), abs=0.01)
    assert calls["gaze"] == len(frames) and calls["blink"] == len(frames)     # still layered on top


def test_follow_speech_is_per_avatar(monkeypatch):
    monkeypatch.delenv("LUMI_SPEAKING_PROFILE", raising=False)
    monkeypatch.setenv("LUMI_FOLLOW_SPEECH", "lux")
    assert vs.follow_speech("lux") and not vs.follow_speech("lumi")
    monkeypatch.setenv("LUMI_FOLLOW_SPEECH", "all")
    assert vs.follow_speech("lumi") and vs.follow_speech("lux")
    monkeypatch.setenv("LUMI_FOLLOW_SPEECH", "0")
    assert not vs.follow_speech("lux")
    monkeypatch.delenv("LUMI_FOLLOW_SPEECH")
    monkeypatch.setitem(__import__("constants").VTS_AVATARS, "lux",
                        {**__import__("constants").VTS_AVATARS["lux"], "follow_speech": True})
    assert vs.follow_speech("lux") and not vs.follow_speech("lumi")


def test_follow_speech_nods_with_her_words(monkeypatch):
    monkeypatch.delenv("LUMI_SPEAKING_PROFILE", raising=False)

    def head_y(follow):
        monkeypatch.setenv("LUMI_FOLLOW_SPEECH", "lux" if follow else "0")
        face = sm.StageMotion(_signals(), persona="lux")
        face._sway.sample = lambda t, amount, micro=1.0: (0.0, 0.0, 0.0)
        face._mouth.update = lambda dt, speaking: (0.9, 0.0) if speaking else (0.0, 0.0)
        return _run(face, [(True, 1.0)])[-1][3]["ParamAngleY"]
    assert head_y(True) - head_y(False) == pytest.approx(vs.FOLLOW_SPEECH_NOD * 0.6, abs=0.15)
