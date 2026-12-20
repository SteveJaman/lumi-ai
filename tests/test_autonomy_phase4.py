"""Phase 4: semantic video jumps, the browser takeover handoff, and the UIA policy."""

import pytest

from modules import browser_handoff as bh
from modules import desktop_uia as uia
from modules import standing_rules as sr
from modules import video_transcript as vt
from modules import windows_agent


# ---------- video section jumps ----------

CHAPTERS = [{"title": "Intro", "start": 0}, {"title": "Pricing and plans", "start": 310},
            {"title": "Setup walkthrough", "start": 640}]


def test_a_chapter_title_match_wins_and_seeks_two_seconds_early():
    jump = vt.find_jump("skip to the part about pricing", chapters=CHAPTERS)
    assert jump["source"] == "chapter" and jump["matched"] == "Pricing and plans"
    assert jump["seek"] == 308.0
    assert jump["say"].startswith("Jumping to Pricing and plans at 5:08")


def test_the_seek_never_goes_below_zero():
    jump = vt.find_jump("intro please", chapters=CHAPTERS)
    assert jump["seek"] == 0.0


def test_captions_are_the_fallback_when_no_chapter_matches():
    captions = [{"start": 12, "text": "welcome back everyone"},
                {"start": 95, "text": "the refund policy is thirty days from purchase"},
                {"start": 120, "text": "anyway let's continue"}]
    jump = vt.find_jump("the refund policy", chapters=[], captions=captions)
    assert jump["source"] == "caption"
    assert jump["seek"] == 93.0


def test_nothing_close_enough_returns_none():
    captions = [{"start": 5, "text": "hello there"}]
    assert vt.find_jump("quantum chromodynamics", chapters=[], captions=captions) is None
    assert vt.find_jump("", chapters=CHAPTERS) is None


def test_a_caption_phrase_split_across_two_lines_still_matches():
    captions = [{"start": 30, "text": "and then the battery"}, {"start": 33, "text": "life is the big deal"}]
    jump = vt.find_jump("battery life", captions=captions)
    assert jump is not None and jump["seek"] == 28.0


# ---------- browser takeover ----------

def test_detects_a_login_2fa_or_captcha_page_without_acting_on_it():
    assert bh.detect_block("Please verify you are human", "https://x") == "captcha"
    assert bh.detect_block("Enter the verification code we sent", "") == "2fa"
    assert bh.detect_block("Sign in to continue", "") == "login"
    assert bh.detect_block("Recipe for lemon cake", "https://food.example") is None


def test_password_and_code_fields_are_never_filled_by_lumi():
    assert not bh.may_fill("password", "")
    assert not bh.may_fill("text", "otp_code")
    assert not bh.may_fill("text", "two_factor")
    assert bh.may_fill("text", "search")


def test_checkpoint_drops_anything_that_looks_like_a_credential(tmp_path):
    h = bh.Handoff(str(tmp_path / "q.db"))
    rec = h.pause("job-1", "login", {"url": "https://shop.example/cart", "step": 4,
                                     "password": "hunter2", "otp": "123456", "session_cookie": "abc"})
    assert rec["checkpoint"] == {"url": "https://shop.example/cart", "step": 4}
    assert "hunter2" not in str(rec)


def test_pause_then_resume_hands_back_the_checkpoint_and_emits_twice(tmp_path):
    events = []
    h = bh.Handoff(str(tmp_path / "q.db"), notify=events.append)
    h.pause("job-2", "captcha", {"step": 2})
    assert h.state("job-2") == "paused"
    back = h.resume("job-2")
    assert back["checkpoint"] == {"step": 2} and back["state"] == "resumed"
    assert [e["state"] for e in events] == ["USER_TAKEOVER", "resumed"]


def test_resume_only_works_on_a_paused_job(tmp_path):
    h = bh.Handoff(str(tmp_path / "q.db"))
    assert h.resume("never-paused") is None
    h.pause("job-3", "login")
    h.resume("job-3")
    assert h.resume("job-3") is None             # not paused any more


def test_a_broken_listener_does_not_stop_the_handoff(tmp_path):
    h = bh.Handoff(str(tmp_path / "q.db"), notify=lambda e: 1 / 0)
    assert h.pause("job-4", "login")["state"] == "USER_TAKEOVER"


# ---------- native UIA ----------

class FakeWindow:
    def __init__(self, process_id=10):
        self._pid = process_id

    def process_id(self):
        return self._pid


class FakeBackend(uia.Backend):
    def __init__(self, title="Notepad", proc="notepad.exe", controls=None):
        self.title, self.proc = title, proc
        self._controls = controls if controls is not None else [("Save", "Button"), ("Text Editor", "Edit")]
        self.clicked = []

    def find(self, title):
        return FakeWindow() if title == self.title else None

    def process(self, window):
        return self.proc, window.process_id()

    def controls(self, window):
        return list(self._controls)

    def click(self, window, control):
        self.clicked.append(control)


@pytest.fixture
def rules_db(tmp_path, monkeypatch):
    monkeypatch.setattr(sr, "DB_PATH", str(tmp_path / "rules.db"))
    return str(tmp_path / "rules.db")


def test_inspect_lists_the_named_controls(rules_db, monkeypatch):
    monkeypatch.setattr(windows_agent, "blocked_reason", lambda t, p, pid: None)
    out = uia.inspect("Notepad", FakeBackend())
    assert out["ok"] and {"name": "Save", "type": "Button"} in out["controls"]


def test_inspect_refuses_a_blocked_window(rules_db, monkeypatch):
    monkeypatch.setattr(windows_agent, "blocked_reason", lambda t, p, pid: "password manager")
    out = uia.inspect("Notepad", FakeBackend())
    assert out == {"ok": False, "reason": "password manager"}


def test_inspect_says_when_no_window_matches(rules_db):
    out = uia.inspect("Nothing Open", FakeBackend())
    assert not out["ok"] and "no window" in out["reason"]


def test_click_asks_for_approval_and_clicks_only_when_approved(rules_db, monkeypatch):
    monkeypatch.setattr(windows_agent, "blocked_reason", lambda t, p, pid: None)
    b = FakeBackend()
    asked = []
    assert uia.click("Notepad", "Save", approve=lambda s: asked.append(s) or False, backend=b, db_path=rules_db) == \
        {"ok": False, "reason": "not approved"}
    assert b.clicked == [] and asked
    assert uia.click("Notepad", "Save", approve=lambda s: True, backend=b, db_path=rules_db)["ok"]
    assert b.clicked == ["Save"]


def test_click_without_an_approver_is_refused(rules_db, monkeypatch):
    monkeypatch.setattr(windows_agent, "blocked_reason", lambda t, p, pid: None)
    b = FakeBackend()
    assert not uia.click("Notepad", "Save", approve=None, backend=b, db_path=rules_db)["ok"]
    assert b.clicked == []


def test_click_on_a_login_control_needs_the_person(rules_db, monkeypatch):
    monkeypatch.setattr(windows_agent, "blocked_reason", lambda t, p, pid: None)
    b = FakeBackend(controls=[("Password", "Edit")])
    asked = []
    out = uia.click("Notepad", "Password", approve=lambda s: asked.append(s) or True, backend=b, db_path=rules_db)
    assert not out["ok"] and "a person needs" in out["reason"]
    assert asked == []                           # not even offered for approval
    assert b.clicked == []
