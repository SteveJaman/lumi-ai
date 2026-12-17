"""v1.2 Milestone 2: stateful chat cards (modules/chat_cards.py).

Approvals, agent runs, timers and screen looks become cards in the web chat; a card's buttons
go through the same approval / timer backends; card state is saved and survives a reload."""
import asyncio
import json
import time

import pytest

from modules import chat_cards as cc
from modules import hitl_server


@pytest.fixture
def cards(monkeypatch, tmp_path):
    monkeypatch.setenv("LUMI_CHAT_CARDS", "1")
    cc.reset_for_tests(str(tmp_path / "tasks" / "chat_cards.json"))
    pushed = []
    cc.register(pushed.append)
    cc.set_anchor(lambda: 41)
    yield pushed
    cc.reset_for_tests()


@pytest.fixture
def server(monkeypatch):
    """A fresh approval server with one web approver (an open chat) and the card observer."""
    s = hitl_server.HITLServer()
    s.add_approver(lambda payload: None, lambda: 1)
    s.add_observer(cc.on_approval)
    monkeypatch.setattr(hitl_server, "_server", s)
    return s


async def _wait_for(pred, timeout=2.0):
    end = time.time() + timeout
    while time.time() < end:
        if pred():
            return True
        await asyncio.sleep(0.01)
    return False


def _approval_card():
    return next((c for c in cc.recent() if c["kind"] == "approval"), None)


def test_pending_approval_is_a_card_and_approving_it_resumes_the_caller(cards, server):
    async def run():
        server._loop = asyncio.get_running_loop()
        ask = asyncio.ensure_future(server.request_approval("write_file", '{"path": "notes.md"}', 5))
        assert await _wait_for(lambda: _approval_card() is not None)
        card = _approval_card()
        assert card["state"] == "pending" and card["tool"] == "write_file"
        assert card["actions"] == ["approve", "deny"]                 # write_file never offers Always
        assert card["anchor"] == 41 and "notes.md" in card["body"]
        assert cc.act(card["card_id"], "approve") == {"ok": True}
        return await asyncio.wait_for(ask, 2), card["card_id"]
    approved, cid = asyncio.run(run())
    assert approved is True
    assert cc.get(cid)["state"] == "approved" and cc.get(cid)["actions"] == []
    assert [c["state"] for c in cards if c["card_id"] == cid] == ["pending", "approved"]


def test_denying_from_the_card_cancels_the_tool_call(cards, server):
    async def run():
        server._loop = asyncio.get_running_loop()
        ask = asyncio.ensure_future(server.request_approval("run_command", "git push", 5))
        assert await _wait_for(lambda: _approval_card() is not None)
        cc.act(_approval_card()["card_id"], "deny")
        return await asyncio.wait_for(ask, 2)
    assert asyncio.run(run()) is False
    assert _approval_card()["state"] == "denied"


def test_always_allow_only_where_the_tool_may(cards, server):
    async def run():
        server._loop = asyncio.get_running_loop()
        ask = asyncio.ensure_future(server.request_approval("spotify_play", "song", 5))
        assert await _wait_for(lambda: _approval_card() is not None)
        assert _approval_card()["actions"] == ["approve", "always", "deny"]
        cc.act(_approval_card()["card_id"], "always")
        return await asyncio.wait_for(ask, 2)
    assert asyncio.run(run()) is True
    assert "spotify_play" in hitl_server._server.always_allowed()


def test_a_stale_card_cannot_answer_and_says_so(cards, server):
    cc.on_approval({"type": "approval_request", "id": "gone", "tool": "write_file", "preview": "x"})
    res = cc.act("appr-gone", "approve")
    assert res["ok"] is False and "already ended" in res["error"]
    assert cc.get("appr-gone")["state"] == "expired"
    assert cc.act("appr-gone", "approve")["ok"] is False          # no buttons left
    assert cc.act("nope", "approve") == {"ok": False, "error": "That card is gone."}


def test_card_state_survives_a_reload_and_a_restart(cards, tmp_path):
    path = str(tmp_path / "tasks" / "chat_cards.json")
    cc.on_approval({"type": "approval_request", "id": "r1", "tool": "write_file", "preview": "a"})
    cc.on_approval({"type": "approval_request", "id": "r2", "tool": "write_file", "preview": "b"})
    cc.on_approval({"type": "approval_resolved", "id": "r2", "tool": "write_file", "decision": "approve"})
    page_reload = {c["card_id"]: c["state"] for c in cc.recent()}
    assert page_reload == {"appr-r1": "pending", "appr-r2": "approved"}
    saved = json.load(open(path, encoding="utf-8"))
    assert {c["card_id"] for c in saved} == {"appr-r1", "appr-r2"}
    cc.reset_for_tests(path)                                       # Lumi restarts
    after = {c["card_id"]: c for c in cc.recent()}
    assert after["appr-r2"]["state"] == "approved"
    assert after["appr-r1"]["state"] == "expired" and after["appr-r1"]["actions"] == []


def test_task_card_updates_in_place_as_steps_advance(cards):
    since = time.time()
    base = {"goal": "Find a ramen place", "since": since}
    cc.on_activity({"current": {**base, "step": 1, "task": "#1 search", "tool": "web_search", "tool_since": since}})
    cc.on_activity({"current": {**base, "step": 2, "task": "#1 search", "tool": "browse_url", "tool_since": since}})
    tasks = [c for c in cc.recent() if c["kind"] == "task"]
    assert len(tasks) == 1
    t = tasks[0]
    assert t["state"] == "running" and t["title"] == "Find a ramen place"
    assert t["data"]["step"] == 2 and t["data"]["tool"] == "browse_url" and t["data"]["since"] == since
    cc.on_activity({"current": None, "result": {"ok": True, "text": "Try Menya.", "steps": 3, "duration_s": 12.5,
                                                "reason": "task_complete"}})
    done = cc.get(t["card_id"])
    assert done["state"] == "done" and done["body"] == "Try Menya." and done["data"]["duration_s"] == 12.5
    cc.on_activity({"current": {"goal": "Next", "since": since + 60, "step": 1}})
    assert len([c for c in cc.recent() if c["kind"] == "task"]) == 2   # a new run is a new card


def test_unchanged_snapshot_writes_and_pushes_nothing(cards):
    snap = {"current": {"goal": "g", "since": 1.0, "step": 1}}
    cc.on_activity(snap)
    n = len(cards)
    cc.on_activity(snap)
    cc.on_activity(snap)
    assert len(cards) == n


def test_timer_card_runs_then_ends_and_cancel_uses_the_timers(cards, monkeypatch):
    from modules import quick_timer
    timers = quick_timer.Timers()
    monkeypatch.setattr(quick_timer, "_timers", timers)
    t = timers.start(300, "tea")
    cc.on_activity({"timers": quick_timer.snapshot_extra()})
    card = cc.get(f"timer-{t['id']}")
    assert card["state"] == "running" and card["title"] == "tea" and card["actions"] == ["cancel"]
    assert cc.act(card["card_id"], "cancel") == {"ok": True}
    assert timers.list() == [] and cc.get(card["card_id"])["state"] == "cancelled"
    t2 = timers.start(1, "egg")
    cc.on_activity({"timers": quick_timer.snapshot_extra()})
    cc._cards[f"timer-{t2['id']}"]["data"]["ends_at"] = time.time() - 5     # it has rung
    timers.due()
    cc.on_activity({"timers": []})
    assert cc.get(f"timer-{t2['id']}")["state"] == "done"


def test_image_card_keeps_the_picture_in_memory_only(cards, tmp_path):
    card = cc.image_card(b"\xff\xd8not-a-real-jpeg", "VS Code with a red error in app.js")
    assert card["kind"] == "image" and card["body"].startswith("VS Code")
    assert cc.image(card["card_id"]) is not None
    saved = (tmp_path / "tasks" / "chat_cards.json").read_text(encoding="utf-8")
    assert "not-a-real-jpeg" not in saved and card["card_id"] in saved


def test_cards_with_one_anchor_and_tool_share_a_bubble(cards):
    cc.on_approval({"type": "approval_request", "id": "a", "tool": "write_file", "preview": "1"})
    cc.on_approval({"type": "approval_request", "id": "b", "tool": "run_command", "preview": "2"})
    keys = {cc.get("appr-a")["anchor"], cc.get("appr-b")["anchor"]}
    assert keys == {41}                                            # same anchor: one approvals bubble


def test_cards_are_not_chat_history(cards, monkeypatch):
    """The model never sees a card: nothing is added to signals.history."""
    import types
    from modules import activity_feed
    monkeypatch.setattr(activity_feed, "register", lambda fn: None)
    monkeypatch.setattr(hitl_server, "add_observer", lambda fn: None)
    signals = types.SimpleNamespace(history=[{"role": "user", "content": "hi", "archive_id": 7}])
    cc._anchor_fn = None
    cc.install(signals)
    cc.on_approval({"type": "approval_request", "id": "h", "tool": "write_file", "preview": "x"})
    assert signals.history == [{"role": "user", "content": "hi", "archive_id": 7}]
    assert cc.get("appr-h")["anchor"] == 7


def test_kill_switch(cards, monkeypatch):
    monkeypatch.setenv("LUMI_CHAT_CARDS", "0")
    assert cc.upsert("x", "task", state="running") is None
    assert cc.image_card(b"x", "y") is None
