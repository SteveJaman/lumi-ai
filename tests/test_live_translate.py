"""Live subtitles (modules/live_translate.py): phrases, languages, modes, privacy. No sound card, models or Ollama."""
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
    assert [round(len(c) / lt.RATE) for c, _ in clips] == [2, 2]


def test_talking_without_a_pause_is_cut_and_nothing_is_lost():
    seg = _seg()
    clips = _feed(seg, _tone(16, .9))
    assert len(clips) >= 2 and max(len(c) for c, _ in clips) <= (lt.MAX_S + .3) * lt.RATE
    assert sum(len(c) for c, _ in clips) + len(seg.buf) == pytest.approx(16 * lt.RATE, abs=lt.WIN * 3)


def test_silence_and_a_click_make_no_phrase():
    seg = _seg()
    assert _feed(seg, np.concatenate([_tone(5, 0), _tone(.1, .9), _tone(1, 0)])) == []
    assert len(seg.buf) < lt.RATE * 2


def test_ghost_lines_are_dropped():
    assert lt.is_ghost("ご視聴ありがとうございました。") and lt.is_ghost("ああああああああああ") and lt.is_ghost("。")
    assert not lt.is_ghost("このボス強すぎない？")
    assert lt.is_ghost("Thank you for watching!", "en") and not lt.is_ghost("Thank you, Miso, that helps.", "en")


@pytest.fixture
def tr(monkeypatch, tmp_path):
    monkeypatch.setattr(lt, "STATE", str(tmp_path / "subtitles.json"))
    monkeypatch.setattr(lt, "KEEP_DIR", str(tmp_path / "kept"))
    monkeypatch.setattr(lt, "playing", lambda s=None: False)
    monkeypatch.setattr(lt.models, "HOME", str(tmp_path / "models"))      # no voice model unless a test gives one
    t = lt.Translator(emit=lambda e, p: t.sent.append((e, p)))
    t.sent = []
    t.set = lt._clean({"mode": "bilingual"})
    t.lang = lt.Language("ja")
    return t


def test_your_choices_are_kept_and_nonsense_is_not(tr):
    got = lt.save_settings({"mode": "auto", "understand": ["en", "vi", "xx"], "to": "vi", "source": "firefox.exe", "keep": True, "other": 1})
    assert lt.settings() == got and got["understand"] == ["en", "vi"] and got["to"] == "vi" and got["keep"] and "other" not in got
    bad = lt.save_settings({"mode": "loud", "to": "tlh", "source": "..\\evil.bat"})
    assert (bad["mode"], bad["to"], bad["source"]) == ("off", "en", "")
    assert lt.DEFAULTS["mode"] == "off" and not lt.DEFAULTS["keep"] and not lt.DEFAULTS["own_voice"]


def test_switched_off_nothing_starts(tr):
    tr.set = lt._clean({"mode": "off"})
    with pytest.raises(ValueError):
        tr.start()
    assert tr.state == "off" and not tr._threads


def test_one_foreign_word_changes_nothing_and_a_new_speaker_does():
    lang = lt.Language("ja")
    assert lang.heard("en", .95, 1.5) == "ja" and lang.heard("ja", .9, 3) == "ja" and lang.seconds == 0
    assert lang.heard("en", .5, 20) == "ja"                       # not sure enough, however long
    assert lang.heard("en", .95, 4) == "ja" and lang.heard("en", .95, 3) == "en"
    assert lang.heard("vi", .9, 4) == "en" and lang.heard("ko", .9, 4) == "en"      # two different guesses don't add up
    assert lt.Language().heard("vi", .9, 2) == "vi"               # the first one needs little


def test_the_language_check_runs_less_and_less_often():
    c = lt.Checks()
    second = np.zeros(lt.RATE, dtype=np.float32)
    gaps = []
    for _ in range(6):
        n = 0
        while not c.due():
            c.add(second)
            n += 1
        assert len(c.take()) <= 8 * lt.RATE
        c.result(True)
        gaps.append(n)
    assert gaps == [2, 8, 16, 30, 30, 30]
    c.soon()
    assert c.need == 4
    c.result(False)
    assert c.need == 4 and c.gap == 8


def test_silence_never_reaches_the_speech_model():
    asked = []
    seg = lt.Segmenter(lambda a: asked.append(1) or np.zeros(len(a) // lt.WIN))
    _feed(seg, _tone(30, 0))
    assert not asked and len(seg.buf) < lt.RATE


def _say(tr, monkeypatch, answers):
    said = []

    def fake(text, to, ctx, grow, threads, stop, card):
        said.append((text, to, list(ctx)))
        a = answers.pop(0)
        grow(a)
        return a
    monkeypatch.setattr(lt.models, "translate", fake)
    return said


def test_a_line_streams_then_finishes(tr, monkeypatch):
    said = _say(tr, monkeypatch, ["Good evening"])
    ctx = []
    tr._line(tr.new_row("ja", "こんばんは"), lt.time.time(), ctx)
    rows = [p for e, p in tr.sent if e == "translate_line"]
    assert [p["out"] for p in rows] == ["", "Good evening", "Good evening"] and rows[-1]["done"] and rows[-1]["to"] == "en"
    assert ctx == [("こんばんは", "Good evening")]
    tr._line(tr.new_row("ja", "こんばんは"), lt.time.time(), ctx)
    assert len(said) == 1 and tr.sent[-1][1]["out"] == "Good evening"          # said again: no second translation


def test_an_answer_in_the_wrong_language_is_redone_and_never_shown(tr, monkeypatch):
    said = _say(tr, monkeypatch, ["大家晚上好", "Good evening everyone"])
    ctx = [("x", "y")]
    tr._line(tr.new_row("ja", "みなさんこんばんは"), lt.time.time(), ctx)
    assert said[1][2] == [] and tr.sent[-1][1]["out"] == "Good evening everyone"
    assert not any(lt.wrong_script(p.get("out", ""), "en") for _, p in tr.sent)
    _say(tr, monkeypatch, ["A" * 400, "B" * 400])
    tr._line(tr.new_row("ja", "はい"), lt.time.time(), ctx)
    assert tr.sent[-1][1] | {"out": "", "unsure": True, "done": True} == tr.sent[-1][1]       # says it isn't sure instead of guessing


def test_the_lines_before_go_along_and_are_cut_in_halves(tr, monkeypatch):
    _say(tr, monkeypatch, ["Line."] * 9)
    ctx = []
    for n in range(9):
        tr._line(tr.new_row("ja", f"台詞{n}"), lt.time.time(), ctx)
        assert len(ctx) <= lt.CONTEXT_LINES
    assert ctx[-1][0] == "台詞8"
    asked = lt.models.ask("新しい", "en", ctx)
    assert [m["role"] for m in asked] == ["user", "assistant"] * len(ctx) + ["user"] and asked[-1]["content"].endswith("\n\n新しい")


class _Light:
    def __init__(self, *said):
        self.said = list(said)

    def hear(self, audio):
        return self.said.pop(0) if len(self.said) > 1 else self.said[0]


def _hearing(tr, light=None, which=None):
    tr._model = lambda name: {"light": light, "which": which}[name]
    said = lt.queue.Queue()
    h = lt.Hearing(tr, _seg(), said)
    return h, said


def _play(h, audio):
    for i in range(0, len(audio), lt.RATE // 5):
        h.feed(lt.time.time(), audio[i:i + lt.RATE // 5])


def test_a_line_is_written_while_it_is_said_and_stays_one_line(tr):
    h, said = _hearing(tr, _Light(("今日は", "ja", "speech"), ("今日はいい", "ja", "speech"), ("今日はいい天気", "ja", "speech")), type("W", (), {"tell": lambda s, a: ("ja", .99)})())
    _play(h, np.concatenate([_tone(1, 0), _tone(2, .9), _tone(1, 0)]))
    rows = [p for e, p in tr.sent if e == "translate_line"]
    assert len({p["id"] for p in rows}) == 1 and [p["text"] for p in rows][:2] == ["今日は", "今日はいい"]
    assert said.qsize() == 1 and said.get()[0]["text"] == "今日はいい天気"


def test_in_automatic_mode_a_language_you_know_gets_no_lines(tr):
    tr.set = lt._clean({"mode": "auto", "understand": ["en"]})
    tr.lang = lt.Language("en")
    h, said = _hearing(tr, _Light(("hello there", "en", "speech")), type("W", (), {"tell": lambda s, a: ("ja", .99)})())
    talk = np.concatenate([_tone(.4, 0), _tone(3, .9), _tone(.8, 0)])
    _play(h, talk)
    assert not tr.lines and tr.note == "waiting"
    h2, said = _hearing(tr, _Light(("こんにちは", "ja", "speech"), ("こんにちは", "ja", "speech")), type("W", (), {"tell": lambda s, a: ("ja", .99)})())
    for _ in range(5):
        _play(h2, talk)
    assert tr.lang.now == "ja" and said.qsize() >= 1 and tr.note == ""


def test_your_own_language_and_the_original_mode_are_not_translated(tr):
    assert tr.wants("ja") and not tr.wants("en")
    tr.set = lt._clean({"mode": "translated", "understand": ["en", "ja"], "to": "vi"})
    assert not tr.wants("ja") and not tr.wants("vi") and tr.wants("ko")
    tr.set = lt._clean({"mode": "original"})
    assert not tr.wants("ja")


def test_a_language_nobody_checked_is_said_so_not_guessed(tr):
    tr.lang = lt.Language("it")
    h, _ = _hearing(tr)
    _play(h, np.concatenate([_tone(1, .9), _tone(1, 0)]))
    assert tr.note == "other" and not tr.lines


def test_music_makes_no_line_and_takes_its_half_line_back(tr):
    h, said = _hearing(tr, _Light(("ラララ", "ja", "bgm"), ("。", "ja", "bgm")), type("W", (), {"tell": lambda s, a: ("ja", .3)})())
    _play(h, np.concatenate([_tone(1, .9), _tone(1, 0)]))
    assert not said.qsize() and not tr.lines and tr.sent[-1][1].get("gone") is True


def test_during_a_game_lines_come_whole_and_the_page_is_told(tr, monkeypatch):
    monkeypatch.setattr(lt, "playing", lambda s=None: True)
    h, said = _hearing(tr, _Light(("今日はいい天気", "ja", "speech")), type("W", (), {"tell": lambda s, a: ("ja", .99)})())
    _play(h, np.concatenate([_tone(2, .9), _tone(1, 0)]))
    rows = [p for e, p in tr.sent if e == "translate_line"]
    assert tr.pace == "light" and ("translate_state", "light") in [(e, p.get("pace")) for e, p in tr.sent]
    assert len(rows) == 2 and said.qsize() == 1


def test_far_behind_it_leaves_lines_in_their_language_and_says_so(tr, monkeypatch):
    _say(tr, monkeypatch, ["One."] * 9)
    said, stop = lt.queue.Queue(), lt.threading.Event()
    for n in range(6):
        said.put((tr.new_row("ja", f"台詞{n}"), lt.time.time()))
    t = lt.threading.Thread(target=tr._translate, args=(stop, said))
    t.start()
    for _ in range(100):
        if all(r["done"] for r in tr.lines):
            break
        lt.time.sleep(.02)
    stop.set()
    t.join(5)
    assert tr.pace == "behind" and [bool(r["out"]) for r in tr.lines] == [False] * 3 + [True] * 3


def test_nothing_is_kept_unless_you_ask(tr):
    row = tr.new_row("ja", "秘密")
    tr.finish(row, lt.time.time())
    assert lt.kept() == []
    tr.set = lt._clean({"mode": "bilingual", "keep": True})
    tr.finish(row, lt.time.time())
    assert len(lt.kept()) == 1 and "秘密" in open(os.path.join(lt.KEEP_DIR, lt.kept()[0]), encoding="utf-8").read()
    assert lt.forget_kept() == 1 and lt.kept() == []


def test_what_was_heard_reaches_no_chat_tool_or_memory():
    root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    code = open(os.path.join(root, "modules", "live_translate.py"), encoding="utf-8").read() + open(os.path.join(root, "modules", "subtitle_models.py"), encoding="utf-8").read()
    for word in ("history", "save_memory", "agent_tools", "prompter", "add_message"):
        assert word not in code


def test_nothing_is_downloaded_unasked_and_every_file_is_checked(monkeypatch, tmp_path):
    from modules import subtitle_models as m
    monkeypatch.setattr(m, "HOME", str(tmp_path))
    assert not m.has("light")
    with pytest.raises(m.NotSetUp):
        m.Light()
    assert all(len(sha) == 64 and "/resolve/" in base and len(base.rsplit("/", 1)[1]) == 40 for _, _, base, _, sha in m.FILES)

    class R:
        def __enter__(self): return self
        def __exit__(self, *a): return False
        def raise_for_status(self): pass
        def iter_content(self, n): return [b"not the model"]
    import requests
    monkeypatch.setattr(requests, "get", lambda *a, **k: R())
    with pytest.raises(RuntimeError):
        m._fetch("light", "tokens.txt", m._SENSE, 315894, "0" * 64, lambda n: None)
    assert os.listdir(tmp_path / "light") == []


def test_lumis_own_voice_is_left_out(tr, monkeypatch):
    from modules import app_audio
    opened = []

    class Cap:
        own_voice_left_out = False

        def read(self, wait):
            if len(opened) > 3:
                stop.set()
            opened.append(1)
            return _tone(.2, .9)

        def close(self):
            opened.append("closed")
    stop, heard = lt.threading.Event(), lt.queue.Queue()
    monkeypatch.setattr(app_audio, "open_source", lambda source, own: Cap())
    tr.signals = type("S", (), {"AI_speaking": True})
    tr._listen(stop, heard)
    assert heard.qsize() and not any(float(c.max()) for _, c in list(heard.queue)) and opened[-1] == "closed"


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


def test_off_and_on_again_waits_for_the_last_one_and_the_newest_wish_wins(tr, monkeypatch):
    import threading
    t, runs, going = tr, [], threading.Event()

    def run(stop):
        runs.append(1)
        stop.wait(5)
        going.wait(5)                     # still finishing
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


def test_a_phrase_that_sounds_like_another_language_is_asked_about_and_heard_again(tr):
    """The quick model forced Vietnamese into Chinese; the right model hears the same phrase again, and the wrong line goes."""
    class Wide:
        def begin(self, lang): self.lang = lang
        def feed(self, a): return ""
        def end(self): return "Chăng này đã giúp đội tuyển"
    tr.lang = lt.Language("en")
    tells = [("vi", .97)]
    h, said = _hearing(tr, _Light(("话无力果说的", "zh", "speech")))
    model = tr._model
    tr._model = lambda n: Wide() if n == "wide" else type("W", (), {"tell": lambda s, a: tells[0]})() if n == "which" else model(n)
    _play(h, np.concatenate([_tone(.4, 0), _tone(3.5, .9), _tone(1, 0)]))
    assert tr.lang.now == "vi" and [r["text"] for r in tr.lines] == ["Chăng này đã giúp đội tuyển"]
    tells[0] = ("ko", .97)                                   # and out again, though that model would write anything
    h.looked = 0.0
    tr._model = lambda n, m=tr._model: _Light(("해당 다리의", "ko", "speech")) if n == "light" else m(n)
    _play(h, np.concatenate([_tone(3.5, .9), _tone(1, 0)]))
    assert tr.lang.now == "ko" and tr.lines[-1]["text"] == "해당 다리의" and len(tr.lines) == 2


def test_one_foreign_word_changes_nothing():
    lang = lt.Language("en")
    assert lang.phrase("ja", .99, 1.0) == "en" and lang.phrase("ja", .6, 5.0) == "en"
    assert lt.odd("Let's go to the すし place", "en", "en") and not lt.odd("Let's go to the sushi place", "en", "en")


def test_the_words_do_not_wait_for_a_language_check(tr):
    let = lt.threading.Event()
    tr.lang = lt.Language("ja")
    h, _ = _hearing(tr, None, type("W", (), {"tell": lambda s, a: (let.wait(5), ("en", .99))[1]})())
    h.checks.add(np.zeros(8 * lt.RATE, dtype=np.float32))
    began = lt.time.time()
    h._check()
    assert lt.time.time() - began < 1 and tr.lang.now == "ja"
    let.set()
    h.asking[0].join(5)
    h._answered()
    assert h.asking is None and tr.lang.now in ("ja", "en")
    h.asking = (type("T", (), {"is_alive": lambda s: False})(), [(np.zeros(8 * lt.RATE, dtype=np.float32), "ko", .99)], "fr")
    now = tr.lang.now
    h._answered()                                            # asked while another language was on: an old answer
    assert tr.lang.now == now and h.asking is None


def test_the_graphics_card_only_when_you_allow_it_and_never_in_a_game(tr, monkeypatch):
    made = []

    class Sharp:
        def __init__(self):
            made.append(1)

        def hear(self, clip, lang):
            return "今日はいい天気ですね"
    monkeypatch.setattr(lt.models, "Sharp", Sharp)
    clip = np.zeros(lt.RATE, dtype=np.float32)
    assert tr.sharper(clip, "ja", "きょう") == "きょう" and not made
    tr.set["sharp"] = True
    assert tr.sharper(clip, "ja", "きょう") == "今日はいい天気ですね" and made == [1]
    monkeypatch.setattr(lt, "playing", lambda s=None: True)
    assert tr.sharper(clip, "ja", "きょう") == "きょう" and "sharp" not in tr._models


# A made-up voice is a loudness here: A .9, B .8; both at once .72 (all above what counts as sure speech).
A, B, BOTH = .9, .8, .72


class _Voices:
    def of(self, audio):
        a = np.abs(audio)
        a = a[a > .5]
        if len(a) < lt.RATE // 2:
            return None
        both = np.mean(np.abs(a - BOTH) < .03)
        v = np.array([np.mean(np.abs(a - A) < .03) + both, np.mean(np.abs(a - B) < .03) + both])
        return v / np.linalg.norm(v)


def _by_voice(audio):
    a = np.abs(audio)
    return "ko" if np.sum(np.abs(a - B) < .03) > np.sum(np.abs(a - A) < .03) else "ja"


def _collab(tr, voices=True):
    asked = []

    class Light:
        def hear(self, audio):
            lang = _by_voice(audio)
            return {"ja": "今日はいい天気", "ko": "오늘 날씨 좋다"}[lang], lang, "speech"

    class Which:
        def tell(self, audio):
            return _by_voice(audio), 0.0 if asked else .99                # a test can make it know nothing more
    if voices:
        tr.voices = lambda: _Voices()
    h, said = _hearing(tr, Light(), Which())
    return h, said, asked


def _turns(*levels, gap=1.0):
    return np.concatenate([x for level in levels for x in (_tone(3, level), _tone(gap, 0))])


def test_voices_are_numbered_and_an_unclear_one_is_not_learned_from():
    s, a, b = lt.Speakers(), np.array([1.0, 0, 0]), np.array([0, 1.0, 0])
    assert s.hear(a, 1.0) == (None, False) and not s.all                  # too short to number a voice
    assert s.hear(a, 3)[0].n == 1 and s.hear(b, 3)[0].n == 2 and s.hear(a, .8) == (s.all[0], False)
    before = s.all[0].total.copy()
    who, unsure = s.hear((a + b) / np.sqrt(2), 3)                        # two at once
    assert unsure and who in s.all and len(s.all) == 2 and s.match((a + b) / np.sqrt(2)) is None
    assert s.hear(np.array([.5, 0, .866]), 3)[1] and np.array_equal(before, s.all[0].total)      # half like one
    crowd = lt.Speakers()
    for voice in np.eye(14):
        crowd.hear(voice, 3)
    assert len(crowd.all) == lt.Speakers.MOST


def test_streamers_as_alike_as_real_ones_are_still_two_people():
    # Prints of two members of one collab were often 0.35 to 0.45 alike (stream sound, shared music).
    s, a = lt.Speakers(), np.array([1.0, 0, 0])
    b = np.array([0.4, np.sqrt(1 - 0.4 ** 2), 0])
    assert s.hear(a, 3.0)[0].n == 1 and s.hear(b, 3.0)[0].n == 2


def test_each_speaker_keeps_a_language_and_it_switches_at_once(tr):
    h, said, asked = _collab(tr)
    _play(h, _turns(A, B))
    assert tr.lang.now == "ko" and [s.lang.now for s in tr.speakers.all] == ["ja", "ko"]
    asked.append("from here the language check is never sure")
    _play(h, _turns(A))
    assert tr.lang.now == "ja"                                           # known again: nothing to find out
    _play(h, _turns(B))
    assert [(r["voice"], r["lang"]) for r in tr.lines] == [(1, "ja"), (2, "ko"), (1, "ja"), (2, "ko")]
    assert said.qsize() == 4 and not any(r["unsure"] for r in tr.lines)
    assert [p["voices"] for e, p in tr.sent if e == "translate_state"][-1] == {"1": "", "2": ""}


def test_a_phrase_is_cut_where_the_voice_changes_without_a_pause(tr):
    h, said, _ = _collab(tr)
    _play(h, np.concatenate([_tone(3, A), _tone(3, B), _tone(1, 0)]))
    assert [(r["voice"], r["lang"]) for r in tr.lines] == [(1, "ja"), (2, "ko")] and said.qsize() == 2


def test_two_at_once_is_marked_unsure(tr):
    h, _, _ = _collab(tr)
    _play(h, _turns(A, B))
    _play(h, _turns(BOTH))
    assert tr.lines[-1]["unsure"] and tr.lines[-1]["voice"] in (1, 2) and len(tr.speakers.all) == 2


def test_without_the_voice_model_subtitles_work_as_before(tr):
    assert tr.voices() is None and not lt.models.has("voices")
    with pytest.raises(lt.models.NotSetUp):
        lt.models.Voices()
    h, said, _ = _collab(tr, voices=False)
    _play(h, np.concatenate([_tone(3, A), _tone(3, B), _tone(1, 0)]))
    assert said.qsize() == 1 and [r["voice"] for r in tr.lines] == [0] and not tr.speakers.all


def test_a_voice_model_that_will_not_load_costs_no_line(tr, monkeypatch):
    monkeypatch.setattr(lt.models, "has", lambda folder: True)
    h, said, _ = _collab(tr, voices=False)
    _play(h, _turns(A))                                                   # _model has no "voices" here: it raises
    assert said.qsize() == 1 and tr.lines[-1]["voice"] == 0 and tr._no_voices


def test_a_name_lasts_for_the_session_and_nothing_of_a_voice_is_saved(tr):
    h, _, _ = _collab(tr)
    tr.set = lt._clean({"mode": "bilingual", "keep": True})
    _play(h, _turns(A, B))
    tr.rename("2", "  Mika the very long made-up name\n")
    assert tr.snapshot()["voices"] == {"1": "", "2": "Mika the very long made-"}
    with pytest.raises(ValueError):
        tr.rename(9, "x")
    lt.save_settings({"mode": "auto"})
    saved = "".join(open(os.path.join(d, f), encoding="utf-8").read() for d, _, files in os.walk(os.path.dirname(lt.STATE)) for f in files)
    assert "Mika" not in saved and "total" not in saved
    assert all(set(p) <= {"id", "voice", "lang", "text", "out", "to", "done", "ms", "unsure"} for e, p in tr.sent if e == "translate_line")


def test_no_room_on_the_card_costs_no_line(tr, monkeypatch):
    tries = []

    def full():
        tries.append(1)
        raise MemoryError("0.4 GB free")
    monkeypatch.setattr(lt.models, "Sharp", full)
    tr.set["sharp"] = True
    clip = np.zeros(lt.RATE, dtype=np.float32)
    assert [tr.sharper(clip, "ja", "きょう") for _ in range(3)] == ["きょう"] * 3 and tries == [1]


def test_naming_the_spoken_language_while_on_takes_effect_at_once(tr):
    tr.change({"spoken": "ja"})
    assert tr.lang.now == "ja"
    tr.change({"spoken": "auto"})
    assert tr.lang.now == ""


def test_you_can_correct_who_said_what():
    s = lt.Speakers()
    a, b = np.array([1.0, 0.0, 0.0], np.float32), np.array([0.0, 1.0, 0.0], np.float32)
    one, _ = s.hear(a, 3.0)
    wrong, _ = s.hear(np.array([0.8, 0.6, 0.0], np.float32), 3.0)      # a second person taken for the first
    assert wrong is one
    new = s.relabel(s.last, one.n, "new")
    assert new.n == 2 and np.allclose(one.total, a * 3.0)             # their print is no longer theirs
    assert s.hear(b, 3.0)[0] is new
    s.merge(2, 1)
    assert [x.n for x in s.all] == [1]
    assert s.hear(np.array([0.0, 0.0, 1.0], np.float32), 3.0)[0].n == 3   # a number is not handed out twice
    s.remove(3)
    with pytest.raises(ValueError):
        s.get(3)


def test_fixing_a_line_moves_it_and_forgetting_it_is_refused():
    sent = []
    tr = lt.Translator(None, lambda e, p: sent.append((e, p)))
    v = np.array([1.0, 0.0], np.float32)
    tr.speakers.hear(v, 2.0)
    row = tr.new_row("ja", "x", 1)
    tr._prints[row["id"]] = tr.speakers.last
    tr.fix_line(row["id"], "new")
    assert row["voice"] == 2 and sorted(tr.speakers.names()) == ["1", "2"]
    tr.remove_voice(2)
    assert row["voice"] == 0
    with pytest.raises(ValueError):
        tr.fix_line(999, 1)


def test_you_can_say_how_many_are_talking():
    tr = lt.Translator(None, lambda e, p: None)
    tr.set_people("1")
    first = tr.speakers.hear(np.array([1.0, 0.0, 0.0], np.float32), 3.0)[0]
    assert tr.speakers.hear(np.array([0.0, 1.0, 0.0], np.float32), 3.0) == (first, True)    # no second voice
    tr.speakers.add(np.zeros(3, np.float32))                                                # unless you add one
    assert tr.speakers.limit == 2 and len(tr.speakers.all) == 2
    tr.set_people(0)
    assert tr.speakers.hear(np.array([0.0, 0.0, 1.0], np.float32), 3.0)[0].n == 3
    for bad in (13, -1, "x"):
        with pytest.raises(ValueError):
            tr.set_people(bad)


def test_clear_all_removes_every_voice_and_numbers_start_over():
    sent = []
    tr = lt.Translator(None, lambda e, p: sent.append((e, p)))
    tr.set_people(4)
    for voice in np.eye(3, dtype=np.float32):
        tr.speakers.hear(voice, 3.0)
    row = tr.new_row("ja", "x", 2)
    tr.clear_voices()
    assert tr.speakers.names() == {} and row["voice"] == 0 and tr.speakers.limit == 4
    assert [p["voice"] for e, p in sent if e == "translate_line"][-1] == 0
    assert tr.speakers.hear(np.array([1.0, 0.0, 0.0], np.float32), 3.0)[0].n == 1


def test_a_subtitle_line_stays_until_it_could_be_read():
    """Two on the strip; a third waits for the oldest, and a growing draft keeps its place."""
    import json
    import shutil
    import subprocess
    if not shutil.which("node"):
        pytest.skip("node isn't installed")
    with open(os.path.join(os.path.dirname(__file__), "..", "web", "subtitles.js"), encoding="utf-8") as f:
        src = f.read()
    js = src + """
const v = { rows: [], last: 0 }, L = (id, done = true) => ({ id, out: 'a line of words', text: 'x', done });
const a = hold(v, [L(1), L(2, false)], 0), b = hold(v, [L(1), L(2), L(3, false)], 500);
const c = hold(v, [L(1), L(2), L(3)], 500 + b.wake), d = hold(v, [L(1), L(3)], 20000), e = hold(v, [], 20001);
const late = hold({ rows: [], last: 0 }, [1, 2, 3, 4, 5, 6].map((i) => L(i)), 0);
console.log(JSON.stringify([a.ids, b.ids, b.wake, c.ids, d.ids, e.ids, late.ids]));
"""
    out = json.loads(subprocess.run(["node", "--input-type=module", "-"], input=js, capture_output=True, text=True, encoding="utf-8", check=True).stdout)
    assert out == [[1, 2], [1, 2], 2000, [2, 3], [3], [], [4, 5]]
