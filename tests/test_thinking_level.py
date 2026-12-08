"""Thinking levels (modules/thinking_level.py), photos from Discord and math read from a photo."""
from types import SimpleNamespace

import pytest

from modules import discord_extras as dx
from modules import quick_math, thinking_level


@pytest.fixture(autouse=True)
def _state(tmp_path, monkeypatch):
    monkeypatch.setattr(thinking_level, "STATE_PATH", str(tmp_path / "thinking_level.json"))
    monkeypatch.setattr(thinking_level, "_cache", None)


def test_default_is_medium_and_levels_persist():
    assert thinking_level.get() == "medium"
    assert thinking_level.set_level("HIGH") == "high"
    thinking_level._cache = None                          # read back from disk
    assert thinking_level.get() == "high"
    assert thinking_level.set_level("fast") == "low"
    with pytest.raises(ValueError):
        thinking_level.set_level("turbo")


def test_command():
    assert "medium" in thinking_level.command("")
    assert thinking_level.command("high").startswith("Set.")
    assert thinking_level.get() == "high"
    assert "low, medium or high" in thinking_level.command("ultra")
    assert thinking_level.get() == "high"


KW = dict(mouth_model="mouth", professor_model="prof")


def test_low_skips_thinking_and_keeps_puzzles_on_the_chat_model():
    assert thinking_level.adjust("low", category="REASONING", has_image=False,
                                 model="prof", think=True, **KW) == ("mouth", False)
    assert thinking_level.adjust("low", category=None, has_image=True,
                                 model="main", think=True, **KW) == ("main", False)


def test_medium_changes_nothing():
    for cat in ("CASUAL", "REASONING", None):
        assert thinking_level.adjust("medium", category=cat, has_image=cat is None,
                                     model="x", think="t", **KW) == ("x", "t")


def test_high_sends_puzzles_and_photos_to_the_professor_but_not_small_talk():
    assert thinking_level.adjust("high", category="REASONING", has_image=False,
                                 model="x", think=False, **KW) == ("prof", True)
    assert thinking_level.adjust("high", category=None, has_image=True,
                                 model="main", think=True, **KW) == ("prof", True)
    assert thinking_level.adjust("high", category="CASUAL", has_image=False,
                                 model="mouth", think=False, **KW) == ("mouth", False)
    # No Professor installed: keep the model, still think.
    assert thinking_level.adjust("high", category="REASONING", has_image=False, model="x",
                                 think=False, mouth_model=None, professor_model=None) == ("x", True)


def test_vision_reads_more_at_higher_levels():
    lo, med, hi = (thinking_level.vision_options(l) for l in thinking_level.LEVELS)
    assert lo[0] < med[0] < hi[0] and lo[1] < med[1] < hi[1]


REPORT = """TEXT IN IMAGE:
Worksheet 3
1) 12 x 7 + 3 = ?
2) 2x + 3 = 11

DESCRIPTION:
A photo of a math worksheet.

KEY DETAILS:
- two problems

MATH:
12*7+3 =
2x+3=11
- 1,250 * 0.15
none
"""


def test_math_is_read_from_an_image_report():
    got = quick_math.from_image_report(REPORT)
    assert got == [quick_math.MathAnswer("12*7+3", "87"), quick_math.MathAnswer("1,250 * 0.15", "187.5")]
    block = quick_math.image_block(got)
    assert "12*7+3 = 87" in block and "EXACT MATH FROM THE PHOTO" in block
    assert quick_math.from_image_report("TEXT IN IMAGE:\nhi\n\nMATH:\nnone\n") == []
    assert quick_math.from_image_report("no sections at all") == []
    assert quick_math.image_block([]) == ""


def test_math_section_stops_at_the_next_heading():
    rep = "MATH:\n3+4\n\nNOTES:\n5+5\n"
    assert [a.value for a in quick_math.from_image_report(rep)] == ["7"]


def _att(name, ctype="image/png", size=1000):
    return SimpleNamespace(filename=name, content_type=ctype, size=size)


def test_discord_photo_attachments():
    atts = [_att("a.png"), _att("notes.pdf", "application/pdf"), _att("b.JPG", None),
            _att("huge.png", size=dx.PHOTO_MAX_BYTES + 1), _att("c.webp"), _att("d.png")]
    assert [a.filename for a in dx.photo_attachments(atts)] == ["a.png", "b.JPG", "c.webp"]
    assert dx.photo_attachments(None) == []


def test_discord_think_command_needs_manage_server_to_change():
    assert "Only people who can manage" in dx.thinking_reply("high", can_change=False)
    assert thinking_level.get() == "medium"
    assert "medium" in dx.thinking_reply("", can_change=False)
    assert dx.thinking_reply("high", can_change=True).startswith("Set.")
    assert thinking_level.get() == "high"


def test_history_message_keeps_photo_attachments(tmp_path):
    from signals import Signals
    s = Signals.__new__(Signals)
    s.history, s.log_dir, s.log_file = [], str(tmp_path), str(tmp_path / "h.json")
    s.save_history = lambda: None
    s.add_message("user", "Steve: what is this?", attachments=[{"name": "p.png", "kind": "image", "text": "r"}])
    assert s.history[-1]["attachments"][0]["kind"] == "image"
    s.add_message("user", "hi")
    assert "attachments" not in s.history[-1]


def test_prompter_image_attachments_helper():
    from modules.prompter import _image_attachments
    msg = {"attachments": [{"kind": "image", "text": "x"}, {"kind": "text"}, "junk"]}
    assert _image_attachments(msg) == [{"kind": "image", "text": "x"}]
    assert _image_attachments({}) == [] and _image_attachments(None) == []


def test_web_api_allows_the_phone_to_change_it():
    from modules import socketIO
    assert ("GET", "/api/thinking") in socketIO._REMOTE_API_ALLOW
    assert ("POST", "/api/thinking") in socketIO._REMOTE_API_ALLOW
