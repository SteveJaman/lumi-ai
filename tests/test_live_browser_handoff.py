"""Live browser takeover wired to browser_handoff: a CAPTCHA or 2FA page hands the browser to the person,
the model waits until Hand back, and Hand back clears the paused record. Off by default (LUMI_LIVE_BROWSER)."""

import asyncio

import pytest

from modules import browser_handoff
from modules import live_browser as lb


class FakeBrowser:
    def __init__(self, url="https://example.com/"):
        self.url = url
        self.notes = []

    def _note(self, text, who="lumi"):
        self.notes.append((who, text))


class Prompter:
    async def _confirm(self, *a, **k):
        return True


@pytest.fixture
def live(monkeypatch, tmp_path):
    monkeypatch.setenv("LUMI_LIVE_BROWSER", "1")
    monkeypatch.setattr(browser_handoff, "DB_PATH", str(tmp_path / "handoff.db"))
    lb.reset_for_tests()
    s = lb.session()
    fake = FakeBrowser()
    monkeypatch.setattr(s, "_browser", lambda: fake)
    monkeypatch.setattr(s, "_card", lambda state="running", note=None: None)
    s.card_id = "card-1"
    yield s, fake
    lb.reset_for_tests()


def _run(name, text, url="https://example.com/"):
    async def call():
        return text
    return asyncio.run(lb.run(Prompter(), name, {}, call))


def test_off_by_default_nothing_pauses(monkeypatch, tmp_path):
    monkeypatch.delenv("LUMI_LIVE_BROWSER", raising=False)
    monkeypatch.setattr(browser_handoff, "DB_PATH", str(tmp_path / "h.db"))

    async def call():
        return "Verify you are human to continue"
    assert asyncio.run(lb.run(Prompter(), "browser_read", {}, call)) == "Verify you are human to continue"
    assert browser_handoff.Handoff(db_path=str(tmp_path / "h.db")).state("anything") is None


def test_a_captcha_page_hands_the_browser_to_the_person(live):
    s, fake = live
    out = _run("browser_read", "Please complete the captcha to continue")
    assert out.startswith("Please complete")
    assert s.controller == "you"
    job = s.card_id                       # each browser call opens its own live card; the job is that card
    assert browser_handoff.Handoff().state(job) == browser_handoff.PAUSED


def test_a_2fa_page_also_hands_over(live):
    s, _ = live
    _run("browser_read", "Enter the verification code from your authenticator app")
    assert s.controller == "you"


def test_while_the_person_holds_the_browser_the_model_gets_a_refusal(live):
    s, _ = live
    _run("browser_read", "Solve this captcha")
    out = _run("browser_read", "anything else")
    assert out == lb.TAKEN_OVER


def test_hand_back_resumes_and_clears_the_pause(live):
    s, _ = live
    _run("browser_read", "Solve this captcha")
    job = s.card_id
    assert s.handback() == {"ok": True}
    assert s.controller == "lumi"
    assert browser_handoff.Handoff().state(job) == browser_handoff.RESUMED


def test_login_alone_does_not_pause(live):
    s, _ = live
    _run("browser_read", "Sign in to see your account")
    assert s.controller == "lumi"


def test_an_ordinary_page_does_not_pause(live):
    s, _ = live
    _run("browser_read", "Welcome. Read the latest headlines below.")
    assert s.controller == "lumi"


def test_no_live_card_means_no_pause(live):
    s, _ = live
    s.card_id = None
    assert s.hand_to_person_if_blocked("Solve this captcha", "https://x/", "browser_read") is None
    assert s.controller == "lumi"
