"""browse_url runs in Lumi's own headless browser (modules/lumi_browser.py) and survives a
dead browser: one relaunch, then a clean error. Playwright is faked; nothing starts."""

import types

import pytest

from modules import browser_controller as bc
from modules import lumi_browser as LB


@pytest.fixture
def fresh(monkeypatch):
    b = LB.LumiBrowser()
    monkeypatch.setattr(LB, "_browser", b)
    opened, closed = [], []

    async def fake_open():
        opened.append(1)

    async def fake_close():
        closed.append(1)
    monkeypatch.setattr(b, "_open", fake_open)
    monkeypatch.setattr(b, "_close", fake_close)
    yield b, opened, closed
    b.shutdown()


def controller():
    return bc.BrowserController(types.SimpleNamespace(), enabled=True)


def test_a_dead_browser_is_relaunched_once_and_the_page_still_loads(fresh, monkeypatch):
    b, opened, closed = fresh
    tries = []

    async def a_open(url, who):
        tries.append(url)
        if len(tries) == 1:
            raise RuntimeError("Page.goto: Target page, context or browser has been closed")
        return f"Page: Example\nURL: https://{url}\n\nhello"
    monkeypatch.setattr(b, "_a_open", a_open)
    out = controller().browse_url("example.com")
    assert out.startswith("System Info - Contents of Page: Example") and out.endswith("hello")
    assert len(tries) == 2 and closed == [1]


def test_a_second_crash_is_an_error_for_the_model(fresh, monkeypatch):
    b, opened, closed = fresh

    async def a_open(url, who):
        raise RuntimeError("Target closed")
    monkeypatch.setattr(b, "_a_open", a_open)
    out = controller().browse_url("example.com")
    assert out.startswith("Error:")                  # counted as a failure by the harness


def test_an_ordinary_page_error_is_not_a_crash(fresh, monkeypatch):
    b, opened, closed = fresh

    async def a_open(url, who):
        raise RuntimeError("net::ERR_NAME_NOT_RESOLVED at https://nope.invalid")
    monkeypatch.setattr(b, "_a_open", a_open)
    out = controller().browse_url("nope.invalid")
    assert out.startswith("Error: RuntimeError: net::ERR_NAME_NOT_RESOLVED") and closed == []


def test_master_duel_top_decks_go_to_the_tier_list(fresh, monkeypatch):
    b, _, _ = fresh
    seen = []

    async def a_open(url, who):
        seen.append(url)
        return "Page: x\nURL: y\n\nz"
    monkeypatch.setattr(b, "_a_open", a_open)
    controller().browse_url("masterduelmeta.com/top-decks")
    assert seen == ["https://www.masterduelmeta.com/tier-list"]
