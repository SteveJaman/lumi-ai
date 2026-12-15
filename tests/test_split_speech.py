"""Split speech: a pause in the middle of a thought makes two finals. The second
one is the rest of the same turn (no barge-in, she finishes her sentence and
yields), and a final that trails off holds her reply (no model call) until the
turn is over. Fake clock, no mic, speakers or models. Cases from a real log:
"...function properly." + 1.0 s "I'm trying to figure that out..." cut her off,
and "...for tomorrow?" + 0.6 s "And a Duluth area." (heard as "Lumi") did too."""

import queue
import struct
from types import SimpleNamespace

import pytest

from modules import duplex


def pcm(level, n=512):
    return struct.pack(f"<{n}h", *([level, -level] * (n // 2)))


class Clock:
    def __init__(self):
        self.t = 1000.0

    def __call__(self):
        return self.t


@pytest.fixture
def mic(monkeypatch, tmp_path):
    from modules import backchannel, mic_input
    monkeypatch.setattr(backchannel, "CACHE_ROOT", str(tmp_path))
    calls, yields, posted = [], [], []
    tts = SimpleNamespace(interrupt=lambda source: calls.append(source) or True,
                          yield_turn=lambda source: yields.append(source) or True,
                          playback_level=duplex.PlaybackLevel(), recent_spoken=[])
    s = SimpleNamespace(history=[], terminate=False, AI_thinking=False, AI_speaking=False,
                        tts_instance=tts, new_message=False)
    s.add_message = lambda role, text, **kw: posted.append(text)
    m = mic_input.MicInput(s, enabled=False)
    m.recorder = SimpleNamespace(post_speech_silence_duration=2.2)
    m.speculative = SimpleNamespace(on_final=lambda text: None)
    m.clock = Clock()
    m._clock = m.clock
    m.calls, m.yields, m.posted = calls, yields, posted
    return m


def say(mic, text, partials=(), chunks=0):
    """One utterance: VAD start, voice chunks, partials, stop, final. Returns
    whether the final was delivered (posted or held) rather than screened out."""
    mic._on_vad_start()
    for _ in range(chunks):
        mic._on_chunk(pcm(3000))
    for p in partials:
        mic._on_partial_update(p)
    mic._on_recording_stop()
    if mic._screen_transcript(text):
        return False
    mic._deliver(text)
    return True


def test_rest_of_a_thought_while_she_speaks_doesnt_interrupt(mic):
    say(mic, "But more of it that I'm trying to have both of you run at the same time.")
    assert mic.posted and mic.calls == []
    mic.signals.AI_speaking = True                     # she's answering the first part
    mic.clock.t += 1.0
    say(mic, "I'm trying to figure that out and eventually we get there.",
        partials=["I'm trying to figure that out"], chunks=60)
    assert mic.calls == []                              # no barge-in
    assert mic.yields == ["you're still talking"]       # she finishes her sentence, then yields
    assert mic.posted[-1] == "I'm trying to figure that out and eventually we get there."


def test_a_misheard_name_inside_the_window_doesnt_stop_her(mic):
    say(mic, "Well, Lux, can you search up some good restaurant for tomorrow?")
    mic.signals.AI_thinking = True                     # she's writing her reply
    mic.clock.t += 0.6
    mic._on_vad_start()
    mic._on_partial_update("End up to Lumi.")          # "Lumi" is an interrupt word outside the window
    assert mic.calls == []
    mic.signals.AI_thinking = False
    mic._on_recording_stop()
    assert mic._screen_transcript("And a Duluth area.") is False
    mic._deliver("And a Duluth area.")
    assert mic.calls == [] and mic.yields and mic.posted[-1] == "And a Duluth area."


def test_wait_inside_the_window_still_stops_her_at_once(mic):
    say(mic, "Tell me about the restaurants.")
    mic.signals.AI_speaking = True
    mic.clock.t += 1.0
    mic._on_vad_start()
    mic._on_partial_update("wait")
    assert mic.calls == ["mic"] or len(mic.calls) == 1


def test_after_the_window_the_normal_barge_in_rules_apply(mic):
    say(mic, "Tell me about the restaurants.")
    mic.signals.AI_speaking = True
    mic.clock.t += 3.0                                 # past CONTINUATION_S
    mic._on_vad_start()
    assert not mic.barge.continuation
    mic._on_partial_update("hey Lumi")                 # an ordinary interrupt word works again
    assert len(mic.calls) == 1


def test_yeah_inside_the_window_is_still_dropped(mic):
    say(mic, "So that's the plan for today.")
    mic.signals.AI_speaking = True
    mic.clock.t += 1.0
    assert say(mic, "Yeah.") is False
    assert mic.calls == [] and mic.yields == [] and mic.posted == ["So that's the plan for today."]


def test_a_trailing_off_final_holds_the_model_call(mic):
    say(mic, "So here's the plan, I'm going to integrate some...")
    assert mic.posted == [] and mic.signals.new_message is False      # no message, no chat_sync
    mic.clock.t += 1.4
    assert mic._release_held() is False
    mic.clock.t += 0.2                                  # past HOLD_REPLY_S
    assert mic._release_held() is True
    assert mic.posted == ["So here's the plan, I'm going to integrate some..."]
    assert mic.signals.new_message is True


def test_a_continuation_joins_the_held_turn_and_restarts_the_hold(mic):
    say(mic, "So here's the plan, I'm going to integrate some...")
    mic.clock.t += 1.0
    mic._on_vad_start()                                 # talking again while it's held
    mic.clock.t += 1.0                                  # past the first hold, but you're talking
    assert mic._release_held() is False
    mic._on_recording_stop()
    mic._screen_transcript("more features into you, and")
    mic._deliver("more features into you, and")        # trails off again: held 1.5 s from here
    assert mic.posted == []
    mic.clock.t += 1.4
    assert mic._release_held() is False
    mic.clock.t += 0.2
    assert mic._release_held() is True
    assert mic.posted == ["So here's the plan, I'm going to integrate some... more features into you, and"]


def test_a_finished_continuation_posts_the_joined_turn_at_once(mic):
    say(mic, "I'm going to integrate some...")           # Whisper writes the trailing "..."
    mic.clock.t += 1.0
    say(mic, "dual VTube Studio features.")
    assert mic.posted == ["I'm going to integrate some... dual VTube Studio features."]


def test_a_finished_sentence_is_not_held(mic):
    say(mic, "What time is my meeting tomorrow?")
    assert mic.posted == ["What time is my meeting tomorrow?"]


def test_timers_and_switches(monkeypatch):
    assert duplex.continuation_s() == 2.5 and duplex.hold_reply_s() == 1.5
    monkeypatch.setenv("LUMI_CONTINUATION_S", "4")
    monkeypatch.setenv("LUMI_HOLD_REPLY_S", "0")
    assert duplex.continuation_s() == 4.0 and duplex.hold_reply_s() == 0.0
    assert duplex.trails_off("I was going to say, um") and duplex.trails_off("integrate some...")
    assert not duplex.trails_off("That's all.")
    assert duplex.has_strong_interrupt("hold on a second") and not duplex.has_strong_interrupt("Lumi")


def test_hold_off_posts_at_once(mic, monkeypatch):
    monkeypatch.setenv("LUMI_HOLD_REPLY_S", "0")
    say(mic, "So I was thinking that")
    assert mic.posted == ["So I was thinking that"]


def test_yield_finishes_the_line_and_drops_the_rest(monkeypatch):
    from modules import tts as tts_mod
    t = tts_mod.TTS.__new__(tts_mod.TTS)
    t.signals = SimpleNamespace(AI_speaking=True, AI_thinking=True, speech_epoch=3,
                                tts_queue=queue.Queue(), history=[])
    t.signals.tts_queue.put("next sentence")
    t.audio_queue = queue.Queue()
    t.is_playing = True
    stopped = []
    t.stop = lambda: stopped.append(True)
    assert t.yield_turn("test") is True
    assert t.signals.speech_epoch == 4                  # queued lines go stale, the reply stops
    assert t.signals.tts_queue.empty()
    assert stopped == [] and t.is_playing is True       # the line playing now isn't cut
    assert t.signals.interrupt_pending is True


# ── v1.1.0 follow-up: finished sentences aren't held ──
@pytest.mark.parametrize("text", [
    "Well, Lux, what is the secret code number I gave you?",
    "Lux, for right now, remember the secret number I'm going to tell you, it's 437. Remember that.",
    "Lux, what is the special code I gave you?",
    "That's it!",
])
def test_a_finished_sentence_is_not_held(text):
    assert not duplex.trails_off(text)


@pytest.mark.parametrize("text", ["I was thinking that we could, um", "so we should play the...",
                                  "and then I went to the", "I want to talk about"])
def test_a_trailing_phrase_is_still_held(text):
    assert duplex.trails_off(text)
