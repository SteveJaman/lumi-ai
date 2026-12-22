"""Live vision clicking: off by default, halted and Gaming Mode stop it, every click asks first, one model
at a time, and the model's reply is read as numbers only. The screen, the model and the mouse are faked."""

import asyncio

import pytest

from modules import automation_stop
from modules import standing_rules as sr
from modules import vision_actor
from modules import vision_click as vc


HALT = {"on": False}                          # the flag the faked automation_stop.halted() reads


class Ctx:
    def __init__(self, answer=True, halt_during=False):
        self.answer = answer
        self.halt_during = halt_during
        self.asked = []

    async def confirm(self, name, preview):
        self.asked.append((name, preview))
        if self.halt_during:
            HALT["on"] = True                     # the abort arrives while the person is deciding
        return self.answer


@pytest.fixture
def on(monkeypatch):
    monkeypatch.setenv("LUMI_VISION_ACTOR", "1")
    HALT["on"] = False
    monkeypatch.setattr(automation_stop, "halted", lambda: HALT["on"])
    monkeypatch.setattr(automation_stop, "should_yield", lambda signals=None: False)
    clicks = []
    monkeypatch.setattr(vc, "click_at", lambda x, y: clicks.append((x, y)))
    monkeypatch.setattr(vc, "_look", lambda target, model: ((100, 200, 40, 20), (0, 0)))
    monkeypatch.setattr(vc, "pick_model", lambda: "m")
    from modules import dpi_map
    monkeypatch.setattr(dpi_map, "process_awareness", lambda: dpi_map.PER_MONITOR_AWARE)
    yield clicks
    HALT["on"] = False
    automation_stop.clear()


def run(args, ctx=None):
    return asyncio.run(vc.run_tool("vision_click", args, ctx or Ctx()))


def test_off_by_default_nothing_is_looked_at_or_clicked(monkeypatch, on):
    monkeypatch.delenv("LUMI_VISION_ACTOR", raising=False)
    clicks = on
    ctx = Ctx()
    out = run({"target": "Save"}, ctx)
    assert "off" in out and ctx.asked == [] and clicks == []
    assert vc.available() is False


def test_available_only_when_switched_on_and_desktop_tools_work(monkeypatch, on):
    import lumi_platform
    monkeypatch.setattr(lumi_platform, "feature_available", lambda f: True)
    assert vc.available() is True
    monkeypatch.setattr(lumi_platform, "feature_available", lambda f: False)
    assert vc.available() is False


def test_a_halt_before_anything_stops_it(monkeypatch, on):
    HALT["on"] = True
    monkeypatch.setattr(vc, "_look", lambda *a: pytest.fail("the screen must not be captured"))
    assert "halted" in run({"target": "Save"})
    assert on == []


def test_gaming_mode_or_a_game_stops_it(monkeypatch, on):
    monkeypatch.setattr(automation_stop, "should_yield", lambda signals=None: True)
    monkeypatch.setattr(vc, "_look", lambda *a: pytest.fail("no look during a game"))
    assert "Not now" in run({"target": "Save"})


def test_a_person_only_step_is_not_clicked(monkeypatch, on):
    monkeypatch.setattr(vision_actor, "decide", lambda target, db_path=None: sr.USER_TAKEOVER)
    assert "person needs" in run({"target": "Save"})
    assert on == []


def test_nothing_found_is_an_error_and_no_click(monkeypatch, on):
    monkeypatch.setattr(vc, "_look", lambda target, model: None)
    assert "couldn't find" in run({"target": "Save"})
    assert on == []


def test_declined_means_no_click(on):
    ctx = Ctx(answer=False)
    assert "declined" in run({"target": "Save"}, ctx)
    assert on == []
    assert ctx.asked[0][0] == "vision_click"


def test_approved_clicks_the_centre_of_the_box(on):
    out = run({"target": "Save"}, Ctx(answer=True))
    assert out == "Clicked 'Save'."
    assert on == [(100 + 40 // 2, 200 + 20 // 2)]


def test_an_abort_during_the_approval_stops_the_click(on):
    out = run({"target": "Save"}, Ctx(answer=True, halt_during=True))
    assert "Stopped" in out and on == []


def test_a_risky_target_is_marked_in_the_approval(on):
    ctx = Ctx(answer=False)
    run({"target": "Delete the draft"}, ctx)
    assert ctx.asked[0][1]["risky"] is True
    ctx2 = Ctx(answer=False)
    run({"target": "Save"}, ctx2)
    assert ctx2.asked[0][1]["risky"] is False


def test_the_model_reply_is_read_as_numbers_only(monkeypatch):
    def fake(reply):
        monkeypatch.setattr(vc, "_ollama", lambda path, body=None, timeout=60: {"message": {"content": reply}})
        return vc.locate(b"png", "Save", "m")
    assert fake('Here: {"found": true, "x": "10", "y": 20.7, "w": 30, "h": 40}') == (10, 20, 30, 40)
    assert fake('{"found": false}') is None
    assert fake("no json at all") is None
    assert fake('{"found": true, "x": 1}') is None
    assert fake('{"found": true, "x": "rm -rf", "y": 1, "w": 1, "h": 1}') is None


def test_one_model_at_a_time_unloads_the_others_first(monkeypatch):
    calls = []
    monkeypatch.setattr(vc, "loaded_models", lambda: ["qwen2.5:1.5b", "qwen3.5:9b"])
    monkeypatch.setattr(vc, "_ollama", lambda path, body=None, timeout=60: calls.append((path, body)) or {})
    gone = vc.swap_to("qwen3.5:9b")
    assert gone == ["qwen2.5:1.5b"]
    assert calls == [("/api/generate", {"model": "qwen2.5:1.5b", "keep_alive": 0, "prompt": ""})]


def test_it_refuses_to_click_off_windows(monkeypatch):
    monkeypatch.setattr(vc.sys, "platform", "linux")
    with pytest.raises(OSError):
        vc.click_at(1, 1)


def test_the_tool_schema_has_a_short_description():
    s = vc.TOOL_SCHEMAS[0]["function"]
    assert s["name"] == "vision_click"
    assert s["description"].count(". ") + 1 <= 2


def test_it_is_never_always_allowed():
    from modules import hitl_server
    assert "vision_click" in hitl_server.NEVER_ALWAYS_ALLOW
    assert "vision_click" in vc.CONFIRM_TOOLS


# ---- found live: Qwen answers in its own box format, and one monitor per image ----------------
def test_qwen35_boxes_are_on_a_0_to_1000_grid():
    # qwen3.5:9b's real reply for a window on the right half of a 1280x720 image
    box = vc.parse_box('```json\n[{"bbox_2d": [510, 6, 998, 972], "label": "the Discord window"}]\n```',
                       (1280, 720), "qwen3.5:9b")
    assert box == (653, 4, 625, 696)


def test_qwen25vl_boxes_are_in_pixels():
    assert vc.parse_box('[{"bbox_2d": [10, 20, 50, 60]}]', (1280, 720), "qwen2.5vl:latest") == (10, 20, 40, 40)


def test_no_box_or_an_empty_box_is_not_found():
    assert vc.parse_box("[]", (1280, 720), "qwen3.5:9b") is None
    assert vc.parse_box('[{"bbox_2d": [5, 5, 5, 5]}]', (1280, 720), "qwen3.5:9b") is None
    assert vc.parse_box('[{"bbox_2d": ["a", 1, 2, 3]}]', (1280, 720), "qwen3.5:9b") is None


def test_each_monitor_is_tried_primary_first_and_mapped_with_its_own_origin(monkeypatch):
    monkeypatch.setattr(vc, "swap_to", lambda model: [])
    monkeypatch.setattr(automation_stop, "halted", lambda: False)
    primary = (b"p", (1280, 720), (1920, 1080), (0, 0))
    left = (b"l", (1280, 720), (1920, 1080), (-1920, 0))
    monkeypatch.setattr(vc, "capture", lambda: [primary, left])
    asked = []

    def fake_locate(png, target, model, sent):
        asked.append(png)
        return None if png == b"p" else (640, 360, 20, 20)     # only on the left monitor

    monkeypatch.setattr(vc, "locate", fake_locate)
    (x, y, w, h), origin = vc._look("Save", "m")
    assert asked == [b"p", b"l"]
    assert origin == (-1920, 0)
    assert (x, y) == (-1920 + 960, 540) and (w, h) == (30, 30)


# ---- Reflex, the small model that only finds where to click ----------------
def _reflex(monkeypatch, *replies):
    asked, left = [], list(replies)
    monkeypatch.setattr(automation_stop, "halted", lambda: False)
    monkeypatch.setattr(vc, "_ollama", lambda path, body=None, timeout=60:
                        asked.append(body) or {"message": {"content": left.pop(0)}})
    return vc.locate(b"png", "the Save icon", "lumi-reflex:latest", (1280, 720)), asked


def test_reflex_points_are_the_centre_of_a_small_box(monkeypatch):
    (x, y, w, h), asked = _reflex(monkeypatch, "CLICK(500,250)")
    assert (x + w // 2, y + h // 2) == (640, 180) and len(asked) == 1
    assert asked[0]["messages"][0]["content"].endswith("Goal: Click the Save icon")
    (x, y, w, h), _ = _reflex(monkeypatch, "CLICK(3,999)")
    assert x >= 0 and w > 0 and x + w // 2 == 4 and y + h // 2 == 719


@pytest.mark.parametrize("reply", ["NOT_VISIBLE", 'BLOCKED("uac")', 'BLOCKED("captcha")', "", "CLICK(5000,2)",
                                   "Sure! CLICK(5,5)", 'TYPE("rm")'])
def test_reflex_refusals_and_odd_replies_are_not_clicked(monkeypatch, reply):
    box, asked = _reflex(monkeypatch, reply)
    assert box is None and len(asked) == 1


def test_an_ambiguous_target_gets_one_second_look(monkeypatch):
    box, asked = _reflex(monkeypatch, "AMBIGUOUS", "CLICK(100,100)")
    assert box is not None and len(asked) == 2 and "SINGLE_STEP_GROUNDING" in asked[1]["messages"][0]["content"]
    assert _reflex(monkeypatch, "AMBIGUOUS", "AMBIGUOUS")[0] is None


def test_reflex_is_used_only_when_installed_and_the_setting_wins(monkeypatch):
    monkeypatch.delenv(vc.MODEL_ENV, raising=False)
    have = {"models": [{"name": "qwen3.5:9b"}]}
    monkeypatch.setattr(vc, "_ollama", lambda *a, **k: have)
    assert vc.pick_model() == vc.DEFAULT_MODEL
    have["models"].append({"name": "lumi-reflex:latest"})
    assert vc.pick_model() == vc.REFLEX_MODEL
    monkeypatch.setenv(vc.MODEL_ENV, "qwen3.5:9b")
    assert vc.pick_model() == "qwen3.5:9b"
    monkeypatch.delenv(vc.MODEL_ENV)

    def down(*a, **k):
        raise OSError("no Ollama")
    monkeypatch.setattr(vc, "_ollama", down)
    assert vc.pick_model() == vc.DEFAULT_MODEL
