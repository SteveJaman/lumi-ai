"""Live subtitles (modules/live_translate.py): phrase cutting, ghosts, model choice. No audio, GPU or Ollama."""
import os
import numpy as np
import pytest

from modules import live_translate as lt


def _seg():
    # the "speech probability" of a window is simply how loud the test audio is there
    return lt.Segmenter(lambda a: np.abs(a.reshape(-1, lt.WIN)).max(axis=1))


def _tone(seconds, level):
    return np.full(int(seconds * lt.RATE), level, dtype=np.float32)


def _feed(seg, audio):
    out = []
    for i in range(0, len(audio), lt.RATE // 5):
        out += seg.feed(audio[i:i + lt.RATE // 5])
    return out


def test_a_pause_ends_a_phrase():
    clips = _feed(_seg(), np.concatenate([_tone(1, 0), _tone(2, .9), _tone(1, 0), _tone(1.5, .9), _tone(1, 0)]))
    assert [round(len(c) / lt.RATE) for c in clips] == [2, 2]


def test_talking_without_a_pause_is_cut_and_nothing_is_lost():
    seg = _seg()
    clips = _feed(seg, _tone(16, .9))
    assert len(clips) >= 2 and max(len(c) for c in clips) <= (lt.MAX_S + .3) * lt.RATE
    assert sum(len(c) for c in clips) + len(seg.buf) == pytest.approx(16 * lt.RATE, abs=lt.WIN * 3)


def test_silence_and_a_click_make_no_phrase():
    seg = _seg()
    assert _feed(seg, np.concatenate([_tone(5, 0), _tone(.1, .9), _tone(1, 0)])) == []
    assert len(seg.buf) < lt.RATE * 2


def test_ghost_lines_are_dropped():
    assert lt.is_ghost("ご視聴ありがとうございました。") and lt.is_ghost("ああああああああああ") and lt.is_ghost("。")
    assert lt.is_ghost("こんにちは", 0.95)
    assert not lt.is_ghost("このボス強すぎない？")


def test_model_choice(monkeypatch):
    monkeypatch.delenv("LUMI_TRANSLATE_MODEL", raising=False)
    assert lt.pick_model(8000) == lt.MODELS[0]
    assert lt.pick_model(5000) == lt.pick_model(None) == lt.MODELS[1]
    monkeypatch.setenv("LUMI_TRANSLATE_MODEL", "mine")
    assert lt.pick_model(8000) == "mine"


def test_gaming_mode_refuses(monkeypatch):
    from modules import gaming_mode
    monkeypatch.setattr(gaming_mode, "is_enabled", lambda: True)
    with pytest.raises(ValueError):
        lt.Translator().start()


def test_a_line_streams_then_finishes(monkeypatch):
    sent = []
    t = lt.Translator(emit=lambda e, p: sent.append((e, p)))
    seg = type("S", (), {"text": "こんばんは", "no_speech_prob": 0.0})
    whisper = type("W", (), {"detect_language": lambda self, c: ("ja", 0.99, []), "transcribe": lambda self, *a, **k: ([seg], None)})()
    monkeypatch.setattr(lt, "translate", lambda text, ctx, model, grow: grow("Good") or "Good evening")
    ctx = lt.deque(maxlen=3)
    t._line(whisper, np.zeros(10), lt.time.time(), ctx)
    assert [p["en"] for _, p in sent] == ["", "Good", "Good evening"] and sent[-1][1]["done"]
    assert list(ctx) == [("こんばんは", "Good evening")]


def test_an_answer_that_is_not_english_is_redone_and_never_shown(monkeypatch):
    sent, answers = [], ["大家晚上好", "Good evening everyone"]
    t = lt.Translator(emit=lambda e, p: sent.append(p["en"]))
    seg = type("S", (), {"text": "みなさんこんばんは", "no_speech_prob": 0.0})
    whisper = type("W", (), {"detect_language": lambda self, c: ("ja", 0.99, []), "transcribe": lambda self, *a, **k: ([seg], None)})()

    def fake(text, ctx, model, grow):
        a = answers.pop(0)
        grow(a)
        return a
    monkeypatch.setattr(lt, "translate", fake)
    ctx = lt.deque([("x", "y")], maxlen=3)
    t._line(whisper, np.zeros(10), lt.time.time(), ctx)
    assert sent[-1] == "Good evening everyone" and not any(lt.not_english(s) for s in sent)
    assert list(ctx) == [("みなさんこんばんは", "Good evening everyone")]


def test_lines_reach_every_tab_on_this_pc_not_only_the_chat():
    """Subtitles open from Home, where the tab never joins the chat's "cards" room."""
    root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    read = lambda *p: open(os.path.join(root, *p), encoding="utf-8").read()
    rooms = []
    router = type("R", (), {"add_get": lambda *a: None, "add_post": lambda *a: None})()
    server = type("S", (), {"signals": None, "_emit_room_threadsafe": lambda self, room, e, p: rooms.append(room)})()
    old = lt._translator
    try:
        lt.register(router, server)
        lt._translator.emit("translate_line", {})
    finally:
        lt._translator = old
    assert rooms == ["host"]
    connect = read("modules", "socketIO.py").split("async def connect(sid, environ):")[1][:2500]
    assert connect.index("if is_local:") < connect.index('sio.enter_room(sid, "host")')
    assert '"host", "mic_state"' in read("modules", "audio_mixer.py")


def test_an_english_stream_is_shown_as_heard_and_one_phrase_changes_nothing(monkeypatch):
    sent, asked, langs = [], [], iter([("en", 0.99), ("ja", 0.95), ("en", 0.6), ("en", 0.95), ("en", 0.95), ("en", 0.95)])
    t = lt.Translator(emit=lambda e, p: sent.append(p))
    used = []

    class W:
        def detect_language(self, clip):
            return (*next(langs), [])

        def transcribe(self, clip, language=None, hotwords=None, **k):
            used.append((language, bool(hotwords)))
            return [type("S", (), {"text": "Okay, over there!", "no_speech_prob": 0.0})], None
    monkeypatch.setattr(lt, "translate", lambda text, ctx, model, grow: asked.append(text) or "A line.")
    for _ in range(6):
        t._line(W(), np.zeros(10), lt.time.time(), lt.deque(maxlen=3))
    assert used == [("ja", True)] * 5 + [("en", False)] and len(asked) == 5
    assert sent[-1]["en"] == "Okay, over there!" and sent[-1]["ja"] == "" and sent[-1]["done"]
    assert lt.is_ghost("Thank you for watching!", 0.0, "en") and not lt.is_ghost("Thank you, Miso, that helps.", 0.0, "en")


def test_off_and_on_again_waits_for_the_last_one_and_the_newest_wish_wins(monkeypatch):
    import threading
    from modules import gaming_mode
    monkeypatch.setattr(gaming_mode, "is_enabled", lambda: False)
    t, runs, going = lt.Translator(), [], threading.Event()

    def run(stop, q):
        runs.append(1)
        stop.wait(5)
        going.wait(5)                     # still letting go of the card
    monkeypatch.setattr(t, "_run", run)
    t.start()
    t.stop()
    again = threading.Thread(target=t.start)
    again.start()
    lt.time.sleep(0.1)
    assert len(runs) == 1
    going.set()
    again.join(5)
    assert t.state == "loading" and len(runs) == 2
    t.stop()
    going.clear()
    t._threads = [threading.Thread(target=lambda: going.wait(5))]
    t._threads[0].start()
    late = threading.Thread(target=t.start)
    late.start()
    lt.time.sleep(0.1)
    t.stop()                              # changed your mind while it waited
    going.set()
    late.join(5)
    assert t.state == "off" and len(runs) == 2
