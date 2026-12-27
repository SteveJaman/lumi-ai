"""The guided microphone test (scripts/mic_guide.py), with a pretend microphone and speaker: nothing is recorded or played."""

import os
import queue
import sys
import time
import types
import wave

import numpy as np
import pytest

sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "scripts"))
import mic_guide  # noqa: E402
from modules import duplex  # noqa: E402


def test_words_are_counted_in_order():
    assert mic_guide.right("Call the dentist, please.", "call the dentist please") == 1.0
    assert mic_guide.right("Call the dentist", "") == 0.0
    assert mic_guide.right("not the green one", "the green one") == 0.75


@pytest.mark.parametrize("you_speak", [True, False])
def test_stop_over_her_voice(tmp_path, monkeypatch, you_speak):
    """The mic hears her clip, a little later and softer, and (or not) somebody else on top."""
    rate, secs = 44100, 5.0
    rng = np.random.default_rng(1)
    spec = np.fft.rfft(rng.normal(0, 1, int(rate * secs)))
    spec[int(4000 * secs):] = 0                                   # nothing a 16 kHz microphone couldn't hear
    her = np.fft.irfft(spec, int(rate * secs))
    her *= 5000 * (0.6 + 0.4 * np.sin(np.arange(len(her)) / rate * 11)) / her.std() * .5
    with wave.open(str(tmp_path / "her.wav"), "wb") as w:
        w.setnchannels(1), w.setsampwidth(2), w.setframerate(rate), w.writeframes(her.astype("<i2").tobytes())
    mic = types.SimpleNamespace(q=queue.Queue())
    late = np.concatenate([np.zeros(int(rate * .09)), her])       # out of the speaker and across the room
    room = np.interp(np.arange(0, len(her), rate / 16000), np.arange(len(late)), late) * .3
    played = [0]

    class Out:
        def write(self, chunk):
            n = len(chunk) // 2
            at = played[0]
            played[0] += n
            now[0] += n / rate                                    # a clock of its own: no waiting, no jitter
            m = room[int(at * 16000 / rate):int((at + n) * 16000 / rate)].copy()
            if you_speak and at / rate > 1.6:
                m = m + rng.normal(0, 2500, len(m))
            mic.q.put((now[0], m.astype("<i2").tobytes()))

        def stop_stream(self):
            pass
        close = stop_stream
    now = [1000.0]
    # A clock for these two modules only: on the shared one, a thread left over from another test would push it on by sleeping.
    clock = types.SimpleNamespace(time=lambda: now[0], sleep=lambda s: now.__setitem__(0, now[0] + s), monotonic=time.monotonic,
                                  perf_counter=time.perf_counter)
    monkeypatch.setattr(mic_guide, "time", clock)
    monkeypatch.setattr(duplex, "time", clock)
    mic.pa = types.SimpleNamespace(open=lambda **k: (played.__setitem__(0, 0), Out())[1])
    monkeypatch.setattr("builtins.input", lambda *a: "")
    small = types.SimpleNamespace(transcribe=lambda *a, **k: ([types.SimpleNamespace(text="stop")], None))
    res = {"stop": [], "her_alone": []}
    mic_guide.over_her(types.SimpleNamespace(her=str(tmp_path / "her.wav")), mic, res, lambda *a: None, small, np, duplex)
    if you_speak:
        assert all(s["after_s"] is not None for s in res["stop"]) and len(res["stop"]) == 3
    else:
        assert res["her_alone"] == [False, False] and all(s["after_s"] is None for s in res["stop"])
