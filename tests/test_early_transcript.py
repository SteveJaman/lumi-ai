"""Your sentence is written out while she waits to see whether you're done (modules/mic_input.py)."""

import numpy as np

from modules import duplex, mic_input as M


class _Pipe:
    def __init__(self):
        self.sent, self.closed = [], False

    def send(self, m):
        self.sent.append(m)

    def recv(self):
        return "success", "words"


def test_it_starts_before_the_shortest_wait_is_over(monkeypatch):
    monkeypatch.delenv("LUMI_EARLY_TRANSCRIPT", raising=False)
    assert 0 < M.early_transcript_s() < duplex.end_of_turn_silence("are you there?")
    monkeypatch.setenv("LUMI_EARLY_TRANSCRIPT", "0")
    assert M.early_transcript_s() == 0


def test_a_clip_ends_in_silence_and_the_rest_of_the_pipe_is_untouched():
    pipe = _Pipe()
    q = M._QuietEnd(pipe)
    q.send((np.ones(1600, np.float32), "en"))
    audio, language = pipe.sent[0]
    assert language == "en" and audio.dtype == np.float32 and len(audio) == 1600 + int(16000 * M.QUIET_END_S)
    assert audio[:1600].all() and not audio[1600:].any()
    assert q.recv() == ("success", "words") and q.closed is False
