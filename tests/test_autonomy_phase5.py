"""Phase 5: the lessons loop, the vision fallback clicker, and the overlay annotation queue."""

import pytest

from modules import desktop_overlay as ov
from modules import lessons_memory as lm
from modules import vision_actor as va


# ---------- lessons ----------

@pytest.fixture
def lessons_db(tmp_path):
    return str(tmp_path / "lessons.db")


def test_a_cancel_writes_one_plain_lesson(lessons_db):
    rid = lm.record_event("cancel", "tidy my Downloads folder", "", db_path=lessons_db)
    assert rid is not None
    rows = lm.top_for("clean up my Downloads folder", db_path=lessons_db)
    assert rows and "check the plan with the user" in rows[0]["rule"]


def test_a_reason_from_the_user_is_kept_and_trimmed(lessons_db):
    lm.record_event("deny", "email the report to Dana", "not to Dana, to Sam", db_path=lessons_db)
    rule = lm.top_for("email the report", db_path=lessons_db)[0]["rule"]
    assert "Reason: not to Dana, to Sam." in rule
    assert len(rule) <= lm.MAX_RULE


def test_the_same_lesson_is_stored_once(lessons_db):
    assert lm.record_event("cancel", "x task", db_path=lessons_db) is not None
    assert lm.record_event("cancel", "x task", db_path=lessons_db) is None


def test_unknown_kind_is_refused():
    with pytest.raises(ValueError):
        lm.rule_for("praise", "task")


def test_planning_block_only_when_something_matches(lessons_db):
    assert lm.planning_block("write a poem about cats", db_path=lessons_db) == ""
    lm.record_event("correct", "summarise the meeting notes", "keep it under five bullets", db_path=lessons_db)
    block = lm.planning_block("summarise these meeting notes for me", db_path=lessons_db)
    assert block.startswith("[Lessons from earlier runs") and "five bullets" in block


def test_lessons_rank_by_overlap_and_respect_scope(lessons_db):
    lm.record("Check the plan before sending mail.", "send the invoice email", scope="email", db_path=lessons_db)
    lm.record("Keep photos in their folder.", "move photos", scope="files", db_path=lessons_db)
    got = lm.top_for("send an email with the invoice", scope="email", db_path=lessons_db)
    assert got and got[0]["scope"] == "email"
    assert all(r["scope"] in ("email", "general") for r in got)


def test_no_words_in_common_means_no_lesson(lessons_db):
    lm.record_event("cancel", "tidy my folder", db_path=lessons_db)
    assert lm.top_for("!!!", db_path=lessons_db) == []


# ---------- vision fallback ----------

BOX = (100, 200, 40, 20)


def _run(target, *, halted=lambda: False, box=BOX, approve=lambda s, b: True):
    clicks = []
    previews = []
    out = va.run(target, capture=lambda: "IMG", locate=lambda img, t: box, approve=approve,
                 click=lambda x, y: clicks.append((x, y)),
                 preview=lambda b, t: previews.append((b, t)), halted=halted)
    return out, clicks, previews


def test_a_halted_run_captures_nothing_and_clicks_nothing():
    captured = []
    out = va.run("the Save button", capture=lambda: captured.append(1) or "IMG",
                 locate=lambda i, t: BOX, approve=lambda s, b: True, click=lambda x, y: None,
                 halted=lambda: True)
    assert out == {"ok": False, "reason": "stopped", "box": None}
    assert captured == []


def test_the_click_lands_at_the_centre_of_the_approved_box():
    out, clicks, previews = _run("the Save button")
    assert out["ok"] and clicks == [(120, 210)]
    assert previews == [(BOX, "the Save button")]


def test_nothing_is_clicked_without_approval():
    out, clicks, _ = _run("the Save button", approve=lambda s, b: False)
    assert out == {"ok": False, "reason": "not approved", "box": BOX}
    assert clicks == []


def test_an_abort_during_the_approval_stops_the_click():
    state = {"n": 0}

    def halted():
        state["n"] += 1
        return state["n"] > 1                    # halted only after the approval step

    out, clicks, _ = _run("the Save button", halted=halted)
    assert out["reason"] == "stopped" and clicks == []


def test_a_target_not_found_is_reported_not_guessed():
    out, clicks, _ = _run("a unicorn", box=None)
    assert not out["ok"] and "couldn't find" in out["reason"] and clicks == []


def test_an_empty_box_is_refused():
    out, clicks, _ = _run("the Save button", box=(10, 10, 0, 5))
    assert not out["ok"] and clicks == []


def test_risky_targets_are_labelled_and_never_pre_approved():
    assert va.is_risky("Delete all")
    assert va.decide("Send the email") == "ASK_ON_SCREEN"
    asked = []
    out, _, _ = _run("Confirm purchase", approve=lambda s, b: asked.append(s) or False)
    assert asked and asked[0].startswith("This looks risky")


def test_a_password_target_is_a_takeover_step():
    assert va.decide("the password field") == "USER_TAKEOVER"
    out, clicks, _ = _run("the password field")
    assert out == {"ok": False, "reason": "a person needs to do this step", "box": None} and clicks == []


# ---------- overlay ----------

class Clock:
    def __init__(self):
        self.t = 100.0

    def __call__(self):
        return self.t


def test_adding_a_box_emits_an_overlay_event():
    events = []
    o = ov.Overlay(clock=Clock())
    o.attach(events.append)
    aid = o.box(10, 20, 30, 40, "Save")
    assert events[0]["type"] == "overlay_annotation" and events[0]["id"] == aid
    assert (events[0]["x"], events[0]["w"], events[0]["label"]) == (10, 30, "Save")


def test_annotations_expire_and_send_a_clear():
    events = []
    clk = Clock()
    o = ov.Overlay(clock=clk)
    o.attach(events.append)
    aid = o.status("working", ttl_s=5)
    assert o.active()[0]["id"] == aid
    clk.t += 6
    assert o.sweep() == [aid]
    assert events[-1] == {"type": "overlay_annotation_clear", "id": aid}
    assert o.active() == []


def test_remove_clears_one_annotation_and_ignores_unknown_ids():
    events = []
    o = ov.Overlay(clock=Clock())
    o.attach(events.append)
    aid = o.box(0, 0, 5, 5)
    assert o.remove(aid) is True
    assert o.remove(aid) is False
    assert events[-1]["type"] == "overlay_annotation_clear"


def test_a_broken_listener_does_not_break_drawing():
    o = ov.Overlay(clock=Clock())
    o.attach(lambda e: 1 / 0)
    assert o.status("ok") > 0


def test_an_unknown_annotation_kind_is_refused():
    with pytest.raises(ValueError):
        ov.Overlay(clock=Clock())._add("arrow", "x", 0, 0, 0, 0, 1)
