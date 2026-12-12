"""Circle-to-Ask (modules/screen_lasso.py): crop, answer stream, model choice, hotkey.

Run just these:
    C:/Users/anguy/anaconda3/envs/lumi/python.exe -m pytest tests/test_screen_lasso.py -q
"""
import json
import queue
from types import SimpleNamespace

from PIL import Image

from modules import screen_lasso as sl

LOOP = [(100, 100), (200, 90), (260, 150), (200, 220), (110, 200)]


def test_bounding_box_pads_and_stays_on_screen():
    assert sl.bounding_box(LOOP, 16, (1000, 800)) == (84, 74, 276, 236)
    assert sl.bounding_box([(2, 3), (40, 5), (30, 50)], 16, (100, 100)) == (0, 0, 56, 66)
    assert sl.bounding_box([(990, 790), (999, 760), (960, 799)], 16, (1000, 800))[2:] == (1000, 800)


def test_stray_clicks_are_not_loops():
    assert sl.bounding_box([(10, 10), (12, 11)]) is None
    assert sl.bounding_box([(10, 10), (14, 12), (12, 15), (11, 11)]) is None


def test_crop_gives_clean_and_annotated_images():
    img = Image.new("RGB", (1000, 800), (255, 255, 255))
    clean, annotated, box = sl.crop(img, LOOP)
    assert box == (84, 74, 276, 236)
    assert clean.size == annotated.size == (192, 162)
    assert clean.getpixel((16, 26)) == (255, 255, 255)
    assert annotated.getpixel((16, 26)) == sl.LINE          # the loop is drawn on the annotated one
    assert sl.crop(img, [(1, 1), (2, 2), (3, 1)]) is None


def test_speakable_drops_thoughts_and_tags():
    assert sl.speakable("<think>hmm</think>[happy] It's 42.") == "It's 42."
    assert sl.speakable("Done. <thought>half a tho") == "Done."
    assert sl.speakable("[sighing] Fine. [laughing] Really.") == "Fine. Really."


def test_model_prefers_qwen35_then_falls_back(monkeypatch):
    monkeypatch.delenv("LUMI_LASSO_MODEL", raising=False)
    assert sl.model_name(lambda: ["qwen3.5:9b", "qwen2.5vl:latest"]) == "qwen3.5:9b"
    from modules.screen_context import VISION_MODEL
    assert sl.model_name(lambda: ["qwen2.5vl:latest"]) == VISION_MODEL
    monkeypatch.setenv("LUMI_LASSO_MODEL", "llava:13b")
    assert sl.model_name(lambda: []) == "llava:13b"


class _Resp:
    def __init__(self, pieces):
        self.lines = [json.dumps({"response": p}).encode() for p in pieces]
        self.lines.append(json.dumps({"response": "", "done": True}).encode())

    def raise_for_status(self):
        pass

    def iter_lines(self):
        return iter(self.lines)


def test_ask_streams_with_thinking_off_and_short_keep_alive():
    sent = {}

    def post(url, json=None, timeout=None, stream=None):
        sent.update(url=url, body=json, stream=stream)
        return _Resp(["The answer ", "is 42."])

    got = []
    out = sl.ask(b"jpeg", "what is this?", got.append, model="qwen3.5:9b", post=post)
    assert out == "The answer is 42." and got == ["The answer ", "is 42."]
    body = sent["body"]
    assert sent["url"].endswith("/api/generate") and sent["stream"] is True
    assert body["think"] is False and body["keep_alive"] in ("30s", 0, "0")
    assert body["model"] == "qwen3.5:9b" and body["images"] and "what is this?" in body["prompt"]


def _signals():
    return SimpleNamespace(history=[], tts_queue=queue.Queue())


def test_answer_streams_to_chat_and_voice_without_tags():
    s = _signals()
    img = Image.new("RGB", (1000, 800), (240, 240, 240))

    def fake_ask(jpeg_bytes, question, on_text):
        assert jpeg_bytes[:2] == b"\xff\xd8" and question == sl.DEFAULT_QUESTION
        for piece in ["[curious] That's a quadratic. ", "x equals 3. ", "<think>check</think>Or -3."]:
            on_text(piece)

    shown = sl.answer(s, img, LOOP, ask_fn=fake_ask)
    assert shown == "That's a quadratic. x equals 3. Or -3."
    spoken = [s.tts_queue.get_nowait() for _ in range(s.tts_queue.qsize())]
    assert spoken == ["That's a quadratic.", "x equals 3.", "Or -3."]
    user, reply = s.history
    assert user["role"] == "user" and user["source"] == "lasso"
    assert reply == {"role": "assistant", "content": shown, "source": "lasso"}   # no longer streaming


def test_answer_hides_secrets_and_reports_failures():
    s = _signals()
    img = Image.new("RGB", (1000, 800))

    def leaky(jpeg_bytes, question, on_text):
        on_text("Your key is sk-abcdefghijklmnopqrstuvwxyz0123456789. ")
        on_text("It's an API settings page.")

    shown = sl.answer(s, img, LOOP, ask_fn=leaky)
    assert "sk-" not in shown and shown == "It's an API settings page."

    s = _signals()

    def broken(*_a):
        raise ConnectionError("ollama down")

    shown = sl.answer(s, img, LOOP, ask_fn=broken)
    assert "couldn't read" in shown and s.history[-1]["content"] == shown


def test_stray_click_answers_nothing():
    s = _signals()
    assert sl.answer(s, Image.new("RGB", (100, 100)), [(5, 5), (6, 6), (5, 6)]) is None
    assert s.history == []


def test_hotkey_and_switch(monkeypatch):
    monkeypatch.delenv("LUMI_LASSO_HOTKEY", raising=False)
    assert sl.hotkey() == "<alt>+<shift>+c"
    monkeypatch.setenv("LUMI_LASSO_HOTKEY", "<ctrl>+<alt>+l")
    assert sl.hotkey() == "<ctrl>+<alt>+l"
    monkeypatch.setenv("LUMI_LASSO", "0")
    assert not sl.enabled()


def test_one_lasso_at_a_time(monkeypatch):
    lasso = sl.ScreenLasso(SimpleNamespace(terminate=False), enabled=True)
    started = []
    monkeypatch.setattr(sl.threading, "Thread",
                        lambda **kw: SimpleNamespace(start=lambda: started.append(kw["name"])))
    lasso.trigger()
    lasso.trigger()                      # still busy: ignored
    assert started == ["screen-lasso"]


def test_default_hotkey_is_one_pynput_accepts():
    from pynput import keyboard
    assert len(keyboard.HotKey.parse(sl.HOTKEY)) == 3


# ----- spoken follow-up -------------------------------------------------------------------------
def test_listen_takes_the_next_transcript_once():
    s = SimpleNamespace()
    got = sl.Listen(s)
    assert callable(s.voice_capture)
    s.voice_capture("  what does this error mean? ")
    assert got.done.is_set() and got.text == "what does this error mean?"
    got.close()
    assert s.voice_capture is None


def test_listen_close_leaves_someone_elses_listener():
    s = SimpleNamespace()
    got = sl.Listen(s)
    other = lambda t: None                       # noqa: E731
    s.voice_capture = other
    got.close()
    assert s.voice_capture is other


def test_mic_must_be_up_and_unmuted():
    assert sl.mic_available(SimpleNamespace(mic_ready=True))
    assert not sl.mic_available(SimpleNamespace(mic_ready=True, mic_muted=True))
    assert not sl.mic_available(SimpleNamespace())


def test_question_from_speech_or_default():
    assert sl.question_from("  translate   this ") == "translate this"
    assert sl.question_from("") == sl.DEFAULT_QUESTION
    assert sl.question_from(None) == sl.DEFAULT_QUESTION
    assert sl.question_from("a") == sl.DEFAULT_QUESTION


def test_hotkey_held_reads_every_key():
    assert sl.hotkey_vks("<alt>+<shift>+c") == [0x12, 0x10, ord("C")]
    assert sl.hotkey_vks("<ctrl>+<alt>+l") == [0x11, 0x12, ord("L")]
    assert sl.hotkey_vks("<f13>") == []
    down = {0x12, 0x10, ord("C")}
    assert sl.hotkey_held("<alt>+<shift>+c", state=lambda vk: 0x8000 if vk in down else 0)
    assert not sl.hotkey_held("<alt>+<shift>+c", state=lambda vk: 0x8000 if vk != 0x10 else 0)


def test_mic_hands_the_next_transcript_to_a_listener():
    from modules.mic_input import MicInput
    mic = MicInput.__new__(MicInput)
    mic.signals = SimpleNamespace(voice_capture=None)
    assert mic._hand_to_capture("hello") is False          # nobody listening: a chat turn
    heard = []
    mic.signals.voice_capture = heard.append
    assert mic._hand_to_capture("solve it") is True
    assert heard == ["solve it"] and mic.signals.voice_capture is None
    assert mic._hand_to_capture("next one") is False       # one shot


def test_spoken_question_is_asked_and_marked():
    s = _signals()
    asked = []
    sl.answer(s, Image.new("RGB", (1000, 800)), LOOP, "translate this",
              ask_fn=lambda j, q, on: (asked.append(q), on("It says hello.")))
    assert asked == ["translate this"]
    assert s.history[0]["content"] == "(circled part of my screen) translate this"
    assert s.history[0]["spoken"] is True


def test_pressing_the_hotkey_again_while_busy_flags_listening(monkeypatch):
    lasso = sl.ScreenLasso(SimpleNamespace(terminate=False), enabled=True)
    monkeypatch.setattr(sl.threading, "Thread", lambda **kw: SimpleNamespace(start=lambda: None))
    lasso.trigger()
    assert not lasso._again.is_set()
    lasso.trigger()
    assert lasso._again.is_set()
