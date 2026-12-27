"""Her face and the others notice who is talking: you, or her sister (vtubeStudio.compute_frame, mic_input)."""

import types

from modules import stage_motion as sm


def _run(sig, persona="lumi", seconds=6.0, start=100.0):
    face = sm.StageMotion(sig, persona)
    face.alone = lambda: False                      # both faces are on screen
    out, n = [], int(seconds * 30)
    for i in range(n):
        out.append(face.frame(now=start + i / 30))
    return face, out[n // 2:]


def _mean(frames, key):
    return sum(f[key] for f in frames) / len(frames)


def _sig(**kw):
    return types.SimpleNamespace(**{"AI_speaking": False, "last_message_time": 0.0, "history": [], **kw})


def test_while_you_talk_she_looks_at_you_and_stays_awake():
    sig = _sig(human_speaking=True)
    face, frames = _run(sig)
    assert face._attending == "listening" and abs(_mean(frames, "ParamEyeBallX")) < 0.15
    face._last_interaction_time = 0.0               # nothing for hours, and now you talk
    face.frame(now=106.1)
    assert face._last_interaction_time == 106.1


def test_while_her_sister_talks_each_turns_to_the_other_and_keeps_her_mouth_shut():
    _, lumi = _run(_sig(AI_speaking=True, speaking_as="shadow"), "lumi")
    _, lux = _run(_sig(AI_speaking=True, speaking_as="lumi"), "lux")
    assert _mean(lumi, "ParamEyeBallX") > 0.2 and _mean(lux, "ParamEyeBallX") < -0.2
    assert _mean(lumi, "ParamAngleX") > _mean(lux, "ParamAngleX") + 5
    assert max(f["ParamMouthOpenY"] for f in lumi) < 0.2


def test_her_own_line_wins_over_looking_around():
    face, _ = _run(_sig(AI_speaking=True, speaking_as="lumi", human_speaking=True))
    assert face._attending == "" and face._gaze_mode("idle", False, True) == "speaking"


def test_the_turn_is_eased_not_jumped():
    sig = _sig()
    face = sm.StageMotion(sig)
    face.alone = lambda: False
    a = [face.frame(now=50 + i / 30)["ParamAngleX"] for i in range(30)]
    sig.AI_speaking, sig.speaking_as = True, "shadow"
    b = [face.frame(now=51 + i / 30)["ParamAngleX"] for i in range(60)]
    steps = [abs(y - x) for x, y in zip([a[-1], *b], b)]
    assert max(steps) < 1.5


def test_the_mic_tells_everyone_you_are_talking():
    from modules import mic_input
    sig = _sig(human_speaking=False)
    m = types.SimpleNamespace(signals=sig, recorder=None, _wake_blocks=lambda: False, _hearing=lambda: True, _recording=True,
                              _wake_gate=lambda: None, _turnhold=lambda: types.SimpleNamespace(start=lambda t: False, end=lambda t: None),
                              _clock=lambda: 0.0, barge=types.SimpleNamespace(pending=False, on_partial=lambda *a: False),
                              echo=None, _recent_spoken=lambda: [], get_ready=None,
                              backchannel=types.SimpleNamespace(on_utterance_end=lambda: None, on_utterance_start=lambda *a: None))
    sig.AI_speaking = True                          # it may be her own voice coming back
    try:
        mic_input.MicInput._on_vad_start(m)
    except AttributeError:
        pass                                        # the rest of the method isn't what's tested here
    assert sig.human_speaking is False
    mic_input.MicInput._on_partial_update(m, "wait, actually")
    assert sig.human_speaking is True
    mic_input.MicInput._on_recording_stop(m)
    assert sig.human_speaking is False


def test_somebody_talking_in_the_voice_channel_counts_too(monkeypatch):
    import signals as S
    s = S.Signals()
    assert s.human_speaking is False
    s.human_speaking = True
    assert s.human_speaking is True
    s.human_speaking = False
    now = [1000.0]
    monkeypatch.setattr(S.time, "time", lambda: now[0])
    s.discord_voice_at = 1000.0
    assert s.human_speaking is True
    now[0] += 1.0                                            # let go of the key: no more frames come
    assert s.human_speaking is False


def test_a_friends_voice_frames_set_it_and_silence_does_not():
    import types
    import numpy as np
    import signals as S
    from modules import discordClient as dc
    sink = next(c for c in vars(dc).values() if isinstance(c, type) and "user_buffers" in getattr(c.__init__, "__code__", types.SimpleNamespace(co_names=())).co_names)
    s = S.Signals()
    x = sink(s, types.SimpleNamespace(call_soon_threadsafe=lambda *a: None))
    x._ensure_decryptor, x._voice_client = (lambda: None), None
    loud = [0.0]
    x.decoders = types.SimpleNamespace(decode=lambda ssrc, data: b"x")
    x._pcm_to_mono_float = lambda b: (b"\0\0" * 960, np.full(960, loud[0], np.float32))
    who, frame = types.SimpleNamespace(id=5), types.SimpleNamespace(opus=b"o", packet=None)
    x.write(who, frame)
    assert s.human_speaking is False
    loud[0] = 0.1
    x.write(who, frame)
    assert s.human_speaking is True
