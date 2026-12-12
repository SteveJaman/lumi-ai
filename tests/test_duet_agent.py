"""Lumi Duet (modules/duet_agent.py): storage, standing rules, !duet, and a background research
task run end to end with a fake model, fake tools and an approval card.

Run just these:
    C:/Users/anguy/anaconda3/envs/lumi/python.exe -m pytest tests/test_duet_agent.py -q
"""
import asyncio
import json
import sqlite3
from types import SimpleNamespace

import pytest

from modules import duet_agent as duet


@pytest.fixture
def store(tmp_path):
    return duet.Store(str(tmp_path / "duet_tasks.db"))


@pytest.fixture
def agent(store):
    a = duet.DuetAgent(SimpleNamespace(terminate=False), enabled=True, store=store)
    return a


# ----- storage ----------------------------------------------------------------------------------
def test_schema_has_the_four_tables_and_channels(store):
    c = sqlite3.connect(store.path)
    tables = {r[0] for r in c.execute("SELECT name FROM sqlite_master WHERE type='table'")}
    assert {"tasks", "task_steps", "standing_rules", "channels"} <= tables
    assert c.execute("PRAGMA user_version").fetchone()[0] == duet.SCHEMA_VERSION
    assert {r[0] for r in c.execute("SELECT name FROM channels")} == set(duet.CHANNELS)
    duet.Store(store.path)                                  # opening again migrates nothing twice


def test_tasks_queue_in_order_and_requeue_after_a_restart(store):
    a = store.add("  compare   three laptops ")
    b = store.add("find a ramen place", channel="nowhere")
    assert a["goal"] == "compare three laptops" and b["channel"] == "general"
    assert store.next_queued()["id"] == a["id"]
    store.update(a["id"], status="running")
    assert store.next_queued()["id"] == b["id"]
    assert store.requeue_interrupted() == [a["id"]]
    assert store.get(a["id"])["status"] == "queued"
    with pytest.raises(ValueError):
        store.add("   ")


def test_steering_notes_are_taken_once(store):
    t = store.add("x")
    store.add_steer(t["id"], "only EU shops")
    store.add_steer(t["id"], "under $50")
    assert store.take_steer(t["id"]) == ["only EU shops", "under $50"]
    assert store.take_steer(t["id"]) == []


# ----- standing rules ---------------------------------------------------------------------------
def test_defaults_allow_reading_and_ask_for_the_rest():
    for tool in ("web_search", "browse_url", "browser_read", "recall_memory", "run_trade_scanner"):
        assert duet.decide(tool) == duet.ALLOW
    for tool in ("write_file", "run_command", "run_in_terminal", "send_email", "save_report", "mystery"):
        assert duet.decide(tool) == duet.ASK


def test_rules_tighten_but_never_allow_writes(store):
    store.set_rule("web_search", "deny")
    store.set_rule("save_report", "allow")
    assert duet.decide("web_search", store.rules()) == duet.DENY
    assert duet.decide("save_report", store.rules()) == duet.ALLOW
    for tool in ("write_file", "run_command", "send_email", "browser_type", "browser_click"):
        with pytest.raises(ValueError):
            store.set_rule(tool, "allow")
    # A rule written straight into the database still can't open a protected tool.
    assert duet.decide("run_command", {"run_command": "allow"}) == duet.ASK
    store.set_rule("web_search", None)
    assert duet.decide("web_search", store.rules()) == duet.ALLOW


# ----- a background research task with an approval -----------------------------------------------
class _Call:
    def __init__(self, name, args):
        self.function = SimpleNamespace(name=name, arguments=args)

    def as_ollama(self):
        return {"function": {"name": self.function.name, "arguments": self.function.arguments}}


def _resp(content="", calls=()):
    return SimpleNamespace(content=content, tool_calls=[_Call(n, a) for n, a in calls])


def _scripted(replies):
    seen = []

    def chat(messages, tools):
        seen.append(([m.get("role") for m in messages], [t["function"]["name"] for t in tools or []]))
        return replies.pop(0)
    return chat, seen


def _runner(store, task, chat, approve, tools_used, gate=lambda: None):
    def tool_fn(name, args):
        tools_used.append(name)
        if name == duet.REPORT_TOOL:
            return "Saved the report."
        return {"web_search": "1. Ramen Ya — 4.7 stars, open late", "browse_url": "Menu: tonkotsu $14"}[name]
    return duet.Runner(store, task, chat, tool_fn, approve, gate, tasks_dir=str(store.path) + "_dir")


def test_research_task_runs_and_asks_before_saving(store):
    task = store.add("find a late-night ramen place and save a short report")
    chat, seen = _scripted([
        _resp(calls=[("task_next", {})]),
        _resp(calls=[("web_search", {"query": "late night ramen"})]),
        _resp(calls=[("browse_url", {"url": "https://ramen.example"})]),
        _resp(calls=[("save_report", {"title": "Ramen", "content": "Ramen Ya, open late."})]),
        _resp(calls=[("task_complete", {"id": 1, "result": "Ramen Ya: 4.7 stars, open late, tonkotsu $14."})]),
    ])
    asked, used = [], []
    approve = lambda tool, preview: (asked.append((tool, preview)), "approve")[1]   # noqa: E731
    out = asyncio.run(_runner(store, task, chat, approve, used).run())
    assert out["ok"] and "Ramen Ya" in out["text"]
    assert used == ["web_search", "browse_url", "save_report"]
    assert [a[0] for a in asked] == ["save_report"]               # only the write asked
    assert f"#{task['id']}" in asked[0][1]
    offered = set(seen[0][1])
    assert {"save_report", "web_search", "browse_url", "browser_read", "task_complete"} <= offered
    assert not offered & {"run_command", "write_file", "browser_type", "browser_click"}
    steps = store.steps(task["id"])
    assert [(s["tool"], s["decision"], s["ok"]) for s in steps] == [
        ("web_search", "allow", 1), ("browse_url", "allow", 1), ("save_report", "ask", 1)]


def test_declined_write_is_not_done_and_the_task_still_finishes(store):
    task = store.add("save a report about ramen")
    chat, _ = _scripted([
        _resp(calls=[("task_next", {})]),
        _resp(calls=[("save_report", {"title": "Ramen", "content": "x"})]),
        _resp(calls=[("task_complete", {"id": 1, "result": "I didn't save it; here it is: Ramen Ya."})]),
    ])
    used = []
    out = asyncio.run(_runner(store, task, chat, lambda t, p: "decline", used).run())
    assert out["ok"] and used == []
    step = store.steps(task["id"])[-1]
    assert step["tool"] == "save_report" and step["ok"] == 0 and "declined" in step["summary"]


def test_tools_outside_the_offered_set_are_refused(store):
    task = store.add("x")
    r = _runner(store, task, None, lambda t, p: "approve", [])
    out = asyncio.run(r.dispatch("run_command", {"command": "del *"}))
    assert out.startswith("Refused") and store.steps(task["id"])[-1]["decision"] == "deny"
    out = asyncio.run(r.dispatch("browser_type", {"text": "hunter2"}))
    assert out.startswith("Refused")


def test_steering_reaches_her_with_the_next_tool_result(store):
    task = store.add("x")
    store.add_steer(task["id"], "only places near campus")
    used = []
    r = _runner(store, task, None, lambda t, p: "approve", used)
    out = asyncio.run(r.dispatch("web_search", {"query": "ramen"}))
    assert "only places near campus" in out and "steered" in out
    assert "steered" not in asyncio.run(r.dispatch("web_search", {"query": "ramen"}))


# ----- the worker -------------------------------------------------------------------------------
def test_worker_waits_for_gaming_mode_and_conversation(agent, monkeypatch):
    from modules import gaming_mode
    t = agent.store.add("x")
    monkeypatch.setattr(gaming_mode, "is_enabled", lambda: True)
    assert agent._why_waiting(t["id"]) == "Gaming Mode is on"
    monkeypatch.setattr(gaming_mode, "is_enabled", lambda: False)
    agent.signals.AI_thinking = True
    assert agent._why_waiting(t["id"]) == "she's talking with you"
    agent.signals.AI_thinking = False
    assert agent._why_waiting(t["id"]) is None
    agent.pause(t["id"])
    assert agent._why_waiting(t["id"]) == "paused"


def test_cancel_stops_a_running_task_at_its_next_step(agent, monkeypatch):
    from modules import gaming_mode
    monkeypatch.setattr(gaming_mode, "is_enabled", lambda: False)
    t = agent.store.add("x")
    agent.store.update(t["id"], status="running")
    agent.cancel(t["id"])
    with pytest.raises(duet.Cancelled):
        agent._gate_for(t["id"])()


def test_run_task_records_the_result(agent, monkeypatch):
    t = agent.store.add("x")

    class Done:
        def __init__(self, *a, **kw):
            pass

        async def run(self):
            return {"ok": True, "reason": "task_complete", "text": "All done.", "steps": 3}

    monkeypatch.setattr(agent, "_chat_fn", lambda: None)
    agent.run_task(agent.store.get(t["id"]), runner_cls=Done)
    got = agent.store.get(t["id"])
    assert got["status"] == "done" and got["result"] == "All done." and got["finished"]

    class Boom(Done):
        async def run(self):
            raise duet.Cancelled()

    t2 = agent.store.add("y")
    agent.run_task(agent.store.get(t2["id"]), runner_cls=Boom)
    assert agent.store.get(t2["id"])["status"] == "cancelled"


def test_report_is_written_under_data_tasks(tmp_path):
    msg = duet.save_report(7, {"title": "Ramen: the list!", "content": "Ramen Ya"}, folder=str(tmp_path))
    f = tmp_path / "7-ramen-the-list.md"
    assert f.read_text(encoding="utf-8").startswith("# Ramen: the list!") and "Saved" in msg


# ----- !duet ------------------------------------------------------------------------------------
def test_duet_command(agent):
    assert "No background tasks" in duet.command("", agent)
    assert duet.command("find cheap flights to Tokyo", agent).startswith("Queued #1")
    assert "#1 [queued] find cheap flights to Tokyo" in duet.command("list", agent)
    assert duet.command("pause 1", agent) == "Paused #1."
    assert agent.store.get(1)["status"] == "paused"
    assert duet.command("resume #1", agent) == "Resumed #1."
    assert duet.command("steer 1 only nonstop", agent).startswith("Got it")
    assert "#1 [queued]" in duet.command("show 1", agent)
    assert duet.command("cancel 1", agent) == "Cancelling #1."
    assert agent.store.get(1)["status"] == "cancelled"
    assert "no task #9" in duet.command("show 9", agent)
    assert "always asks first" in duet.command("allow run_command", agent)
    assert duet.command("deny browse_url", agent) == "browse_url: deny from now on."
    assert "browse_url: deny" in duet.command("rules", agent)


def test_command_when_off(monkeypatch):
    monkeypatch.setattr(duet, "_agent", None)
    assert "off" in duet.command("list")


def test_prompter_routes_duet_for_the_host_only():
    src = open("modules/prompter.py", encoding="utf-8").read()
    block = src[src.index('stripped_lower.startswith("!duet ")'):][:600]
    assert "from_host" in block and "duet_agent.command" in block
    main = open("main.py", encoding="utf-8").read()
    assert "duet.attach(prompter)" in main and "DuetAgent(signals" in main
