"""Lumi and Lux without turns: lines that overlap, one talking over the other, a model that stays ready (docs/natural-talk.md)."""
import os
import sys
import queue
import threading
import time
from types import SimpleNamespace

import pytest

import constants
from modules import director, duo, heard, resource_governor as rg, room_manager as rm, shadow, tts as tts_mod

RATE = 44100


class Clip:
    """A downloaded sentence."""
    def __init__(self, seconds, level=2000):
        self.data = int(level).to_bytes(2, "little", signed=True) * int(seconds * RATE)

    def iter_content(self, n):
        yield self.data

    def close(self):
        pass


def clip(seconds, level=2000):
    st = tts_mod.StreamingAudio(Clip(seconds, level), RATE)
    st.pump()
    return st


@pytest.fixture
def voice(monkeypatch):
    """Her real playback loop on a speaker that takes as long as a real one and writes down what it was given."""
    log, n = [], iter(range(99))

    class Stream:
        def __init__(self):
            self.id = next(n)

        def write(self, data):
            log.append((self.id, time.time(), int.from_bytes(data[:2], "little", signed=True)))
            time.sleep(len(data) / 2 / RATE)

        def stop_stream(self): pass
        def close(self): pass

    monkeypatch.setattr(tts_mod, "HAS_PYAUDIO", True)
    monkeypatch.setattr(tts_mod, "pyaudio", SimpleNamespace(PyAudio=lambda: SimpleNamespace(
        get_format_from_width=lambda w: 8, open=lambda **k: Stream(), terminate=lambda: None)), raising=False)
    monkeypatch.setattr(tts_mod, "OUTPUT_DEVICE_INDEX", [3])
    monkeypatch.setattr(constants, "TTS_PREBUFFER_MS", 20)
    monkeypatch.delenv("LUMI_OVERLAP", raising=False)
    s = SimpleNamespace(history=[], terminate=False, AI_speaking=False, AI_thinking=False, sio_queue=queue.Queue(),
                        tts_queue=queue.Queue(), speech_epoch=0)
    t = tts_mod.TTS(s, enabled=False, audio_mode="local")
    t.subtitles = SimpleNamespace(show=lambda *a: None, clear=lambda: None)
    t.log = log
    threading.Thread(target=t.audio_playback_loop, daemon=True).start()
    yield t
    s.terminate = True


def say(t, text, seconds, who="lumi", delivery=None, beat=None, cut_in=False, level=2000):
    part = delivery.add(text) if delivery is not None else 0
    t.audio_queue.put((shadow.voice_line(text, "", who, delivery, part, beat, cut_in), clip(seconds, level), 0))


def spans(t):
    out = {}
    for i, at, _ in t.log:
        out[i] = (out.get(i, (at,))[0], at)
    return out


def settle(t, lines, limit=5.0):
    end = time.time() + limit
    while time.time() < end and (len(spans(t)) < lines or t.is_playing or t._tails):
        time.sleep(0.02)


def test_she_comes_in_over_her_sisters_last_words(voice):
    say(voice, "I had the whole plan ready.", 0.8)
    say(voice, "No you did not.", 0.4, "shadow", beat=-0.3)
    settle(voice, 2)
    a, b = spans(voice)[0], spans(voice)[1]
    assert 0.1 < a[1] - b[0] < 0.45                          # both sound at once for a moment
    assert len([1 for i, *_ in voice.log if i == 0]) >= 34   # and nothing of the first line is lost


def test_a_beat_is_waited_from_the_end_of_the_line(voice):
    say(voice, "That was the plan.", 0.3)
    say(voice, "Sure it was.", 0.2, "shadow", beat=0.3)
    settle(voice, 2)
    a, b = spans(voice)[0], spans(voice)[1]
    assert 0.25 < b[0] - a[1] < 0.6


def test_one_sisters_own_sentences_never_overlap(voice):
    say(voice, "One sentence.", 0.4)
    say(voice, "And another.", 0.3, beat=-0.3)
    settle(voice, 2)
    assert spans(voice)[1][0] >= spans(voice)[0][1]


def test_the_switch_brings_one_voice_at_a_time_back(voice, monkeypatch):
    monkeypatch.setenv("LUMI_OVERLAP", "0")
    say(voice, "One sentence.", 0.4)
    say(voice, "Mine now.", 0.3, "shadow", beat=-0.3, cut_in=True)
    settle(voice, 2)
    assert spans(voice)[1][0] >= spans(voice)[0][1]


def test_talking_over_her_mid_sentence(voice, monkeypatch):
    told = []
    monkeypatch.setattr(heard, "tell", lambda s, e: told.append(e))
    entry = {"role": "assistant", "content": "The best way to cross the river is to build a tiny raft out of old doors."}
    d = heard.Delivery(entry)
    say(voice, entry["content"], 3.0, delivery=d, level=9000)
    time.sleep(1.0)
    say(voice, "With what doors?", 0.4, "shadow", beat=0.0, cut_in=True)
    settle(voice, 2)
    a, b = spans(voice)[0], spans(voice)[1]
    assert 0.2 < a[1] - b[0] < 0.7 and a[1] - a[0] < 2.2      # she trails off instead of finishing
    assert [v for i, _, v in voice.log if i == 0][-1] < 3000  # getting quieter
    assert entry["content"].endswith("—") and entry["interrupted"] and told == [entry]
    assert 3 <= len(entry["content"].split()) < 12 and d.done()


def test_nobody_is_cut_off_before_she_has_said_anything(voice):
    entry = {"content": "... well, the thing about rivers is that they never stop."}
    d = heard.Delivery(entry)
    say(voice, entry["content"], 2.0, delivery=d)
    say(voice, "Rivers!", 0.3, "shadow", beat=0.0, cut_in=True)
    settle(voice, 2)
    a, b = spans(voice)[0], spans(voice)[1]
    assert b[0] - a[0] >= tts_mod.CUT_AFTER_S - 0.05 and len(entry["content"].split()) >= 3
    e = {"content": "... well now then"}
    d = heard.Delivery(e)
    m = shadow.voice_line(e["content"], "", "lumi", d, d.add(e["content"]))
    heard.cut_short(SimpleNamespace(), m, 0.0)
    assert e["content"] == "... well now then"


def test_you_stop_both_of_them(voice):
    say(voice, "I had the whole plan ready.", 2.0)
    say(voice, "No.", 2.0, "shadow", beat=0.0, cut_in=True)
    end = time.time() + 3
    while time.time() < end and len(spans(voice)) < 2:
        time.sleep(0.01)
    assert voice._tails
    voice.interrupt()
    time.sleep(0.1)
    n = len(voice.log)
    time.sleep(0.2)
    assert len(voice.log) == n and not voice._tails and not voice.is_playing


def test_a_line_without_a_voice_keeps_its_words():
    e = {"content": "The voice service said no to this one."}
    d = heard.Delivery(e)
    d.dropped(d.add(e["content"]))
    assert d.trim("—") is False and e["content"].startswith("The voice")
    room = SimpleNamespace(beat=lambda *a, **k: 0.1)          # and nobody waits for it for ever
    d2 = heard.Delivery({"content": "x"})
    d2.add("x")
    threading.Timer(0.15, d2.dropped, (0,)).start()
    t = time.time()
    assert duo._early(SimpleNamespace(), SimpleNamespace(speaker="lumi", want=1, kind="shot"), d2, 1, lambda: time.time() < t + 3, room)
    assert time.time() - t < 1


# ── when somebody speaks ──
def test_gaps_like_peoples():
    import random
    room, rng = rm.RoomState(), random.Random(3)
    usual = [room.beat("lumi", 0.6, rng=rng) for _ in range(400)]
    early = sum(b < 0 for b in usual) / 400
    assert 0.2 < early < 0.7 and max(usual) < 0.7 and min(usual) >= rm.BEAT_S[0]
    assert min(room.beat("lumi", 0.6, slow=True, rng=rng) for _ in range(100)) >= rm.SLOW_BEAT_S[0]


def test_nobody_is_talked_over_when_it_hurts(monkeypatch):
    monkeypatch.setattr(director.SCENE, "gentle", lambda: True)
    monkeypatch.setattr(duo.random, "random", lambda: 0.0)
    monkeypatch.setattr(duo, "_voice_on", lambda s: True)
    d = heard.Delivery({"content": "a long enough line to laugh over if it were funny, which it is not!"})
    d.add(d.entry["content"])
    assert duo._react(SimpleNamespace(), "shadow", d) is False


def test_a_short_last_sentence_is_not_cut(monkeypatch):
    monkeypatch.setattr(duo, "_overlaps", lambda s: True)
    d = heard.Delivery({"content": ""})
    d.add("Short one.")
    move = SimpleNamespace(cut_in=True)
    assert duo._cut_point(None, move, d) is None
    d = heard.Delivery({"content": ""})
    d.add(" ".join(["word"] * duo.CUT_WORDS))
    assert duo._cut_point(None, move, d) == 1
    monkeypatch.setattr(duo, "_overlaps", lambda s: False)      # one voice at a time: only between sentences
    assert duo._cut_point(None, move, d) is None


# ── hearing and being ready ──
def test_the_mic_keeps_up_next_to_a_busy_part_of_her():
    with open(os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "main.py"), encoding="utf-8") as f:
        text = f.read()
    assert text.index("_thread_timing.install()") < text.index("from signals import") and "setswitchinterval(" not in text
    was = sys.getswitchinterval()
    try:
        from modules import thread_timing
        assert thread_timing.install()                          # Windows' fine timer is on: 1 ms is 1 ms
        assert sys.getswitchinterval() == pytest.approx(0.001)  # under 1 ms every waiting thread spins on Windows
    finally:
        sys.setswitchinterval(was)


@pytest.fixture
def desk(monkeypatch):
    from modules import duet_agent, gaming_mode
    monkeypatch.setattr(gaming_mode, "is_enabled", lambda: False)
    monkeypatch.setattr(duet_agent, "working", lambda: False)
    monkeypatch.delenv("LUMI_STAY_READY", raising=False)
    sig = SimpleNamespace(AI_thinking=False, mic_input=SimpleNamespace(is_listening=True))
    models, did = [], []
    g = rg.Governor(sig, fullscreen=lambda: False, idle=lambda: 0, ps=lambda: models, unload=lambda n: True,
                    warm=lambda: None, free=lambda: 9.0, models=set, clock=lambda: 0.0)
    g.talk_model = lambda: "talk:12b"
    g.no_room_for = lambda n: False
    g._hold = lambda n: did.append(n)
    return SimpleNamespace(g=g, sig=sig, models=models, did=did)


def test_the_model_she_talks_with_stays_ready_while_the_mic_is_on(desk):
    assert desk.g.stay_ready() and desk.g._waking
    assert not desk.g.stay_ready()                            # one at a time


@pytest.mark.parametrize("why", ["muted", "no mic", "answering", "no room", "another model", "switched off", "game"])
def test_and_not_otherwise(desk, monkeypatch, why):
    if why == "muted":
        desk.sig.mic_input.is_listening = False
    elif why == "no mic":
        desk.sig.mic_input = None
    elif why == "answering":
        desk.sig.AI_thinking = True
    elif why == "no room":
        desk.g.no_room_for = lambda n: True
    elif why == "another model":
        desk.models.append({"name": "coder:9b", "size_vram": 6 * 2**30})
    elif why == "switched off":
        monkeypatch.setenv("LUMI_STAY_READY", "0")
    else:
        from modules import gaming_mode
        monkeypatch.setattr(gaming_mode, "is_enabled", lambda: True)
    assert desk.g.stay_ready() is False and desk.did == []
