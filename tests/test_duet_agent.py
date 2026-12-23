"""Lumi Duet (modules/duet_agent.py): storage, standing rules, !duet, and a background research
task run end to end with a fake model, fake tools and an approval card.

Run just these:
    C:/Users/anguy/anaconda3/envs/lumi/python.exe -m pytest tests/test_duet_agent.py -q
"""
import asyncio
import time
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


# ----- the Tasks drawer: take over, snapshot, actions, routes, Island ----------------------------
@pytest.fixture
def guard(monkeypatch):
    calls = []
    monkeypatch.setattr(duet, "_browser_guard", calls.append)
    return calls


def _running(agent):
    t = agent.store.add("research ramen")
    agent.store.update(t["id"], status="running")
    agent.current = t["id"]
    return t["id"]


def test_take_over_pauses_lifts_the_guard_and_hand_back_resumes(agent, guard):
    tid = _running(agent)
    assert agent.take_over(tid)
    assert agent.takeover == tid and agent._why_waiting(tid) == "paused" and guard[-1] == ""
    assert not agent.take_over(999)
    assert agent.hand_back(tid)
    assert agent.takeover is None and agent._why_waiting(tid) in (None, "Gaming Mode is on")
    assert guard[-1] == duet.GUARD_REASON
    notes = [s["summary"] for s in agent.store.steps(tid)]
    assert notes == ["you took over the browser", "you handed the browser back"]
    assert "handed it back" in agent.store.take_steer(tid)[0]     # she's told to look again
    assert not agent.hand_back(tid)


def test_only_the_running_task_can_be_taken_over(agent, guard):
    t = agent.store.add("queued one")
    assert not agent.take_over(t["id"])
    assert guard == []


def test_runner_budget_does_not_count_waiting(store, monkeypatch):
    now = {"t": 100.0}
    monkeypatch.setattr(duet, "time", SimpleNamespace(monotonic=lambda: now["t"], time=time.time))
    waits = iter([30.0, 0.0])

    def gate():                                  # paused for 30 s, then free
        now["t"] += next(waits)
    r = duet.Runner(store, store.add("x"), None, None, None, gate)
    start = r.clock()
    r._wait()
    r._wait()
    now["t"] += 5                                # 5 s of real work
    assert r.waited == 30.0 and r.clock() - start == 5.0


def test_snapshot_and_actions(agent, guard):
    tid = _running(agent)
    agent.store.log_step(tid, "tool", "web_search", {"query": "ramen"}, "allow", "1. Ramen Ya")
    snap = duet.snapshot(agent)
    assert snap["enabled"] and snap["current"] == tid and snap["selected"]["id"] == tid
    assert snap["selected"]["steps"][0]["tool"] == "web_search"
    assert "web_search" in snap["read_only"] and "browser" in snap
    assert duet.act({"action": "add", "text": "second task"}, agent) == (True, "Queued #2.")
    assert duet.act({"action": "steer", "id": tid, "text": "near campus"}, agent)[0]
    assert duet.act({"action": "take_over", "id": tid}, agent)[0] and agent.takeover == tid
    assert duet.act({"action": "hand_back", "id": tid}, agent)[0] and agent.takeover is None
    assert duet.act({"action": "pause", "id": 2}, agent)[0]
    assert duet.act({"action": "rule", "tool": "web_search", "decision": "deny"}, agent)[0]
    ok, why = duet.act({"action": "rule", "tool": "run_command", "decision": "allow"}, agent)
    assert not ok and "always asks" in why
    assert duet.act({"action": "rm -rf"}, agent) == (False, "Unknown action.")
    assert not duet.act({"action": "pause", "id": "x"}, agent)[0]
    snap = duet.snapshot(agent, 2)
    assert snap["selected"]["id"] == 2 and snap["rules"] == {"web_search": "deny"}


def test_finished_while_taken_over_says_so(agent, guard, monkeypatch):
    tid = _running(agent)
    agent.takeover = tid

    class Done:
        def __init__(self, *a, **kw):
            pass

        async def run(self):
            return {"ok": True, "reason": "task_complete", "text": "Ramen Ya.", "steps": 2}

    monkeypatch.setattr(agent, "_chat_fn", lambda: None)
    agent.run_task(agent.store.get(tid), runner_cls=Done)
    assert agent.takeover is None and guard[0] == duet.GUARD_REASON and guard[-1] == ""
    assert "before you took over" in agent.store.steps(tid)[-1]["summary"]


def test_tasks_routes(monkeypatch, live_lumi, agent):
    monkeypatch.setattr(duet, "_agent", agent)
    monkeypatch.setattr(duet, "_browser_guard", lambda why: None)

    async def scenario(live):
        assert (await live.local.get("/api/duet")).status == 401
        csrf = await live.register()
        snap = await (await live.local.get("/api/duet")).json()
        assert snap["enabled"] and snap["tasks"] == []
        hdr = {"Origin": "http://127.0.0.1:5000"}
        r = await live.local.post("/api/duet/action", json={"action": "add", "text": "find ramen"}, headers=hdr)
        assert r.status == 403 and agent.store.list() == []              # no CSRF token
        r = await live.local.post("/api/duet/action", json={"action": "add", "text": "find ramen"},
                                  headers={**hdr, "X-CSRF-Token": csrf})
        assert r.status == 200 and (await r.json())["message"] == "Queued #1."
        r = await live.local.post("/api/duet/action", json={"action": "take_over", "id": 1},
                                  headers={**hdr, "X-CSRF-Token": csrf})
        assert r.status == 400                                            # queued, not running
        assert (await live.remote.get("/api/duet")).status in (401, 403)  # never over the tunnel
    live_lumi(scenario)


def test_island_handlers(monkeypatch, agent):
    from modules import hitl_server, lumi_browser
    handlers, sent = {}, []
    monkeypatch.setattr(hitl_server, "register_handler", lambda name, fn: handlers.__setitem__(name, fn))

    async def send(ws, payload):
        sent.append(payload)
    monkeypatch.setattr(hitl_server, "send", send)
    monkeypatch.setattr(duet, "_agent", agent)
    monkeypatch.setattr(duet, "_browser_guard", lambda why: None)
    b = lumi_browser.LumiBrowser()
    b.frame, b.frame_seq = b"\xff\xd8jpg", 4
    inputs = []
    b.user_input = lambda ev: inputs.append(ev) or "ok"
    monkeypatch.setattr(lumi_browser, "browser", lambda: b)
    remote_ws, local_ws = object(), object()
    monkeypatch.setattr(hitl_server._server, "_remote_clients", {remote_ws}, raising=False)
    duet.install_island()
    assert set(handlers) == {"duet_state", "duet_action", "duet_frame", "duet_input"}
    run = lambda name, ws, data: asyncio.run(handlers[name](ws, data))   # noqa: E731

    run("duet_action", local_ws, {"id": 1, "action": "add", "text": "find ramen"})
    assert sent[-1] == {"type": "duet_ack", "id": 1, "ok": True, "message": "Queued #1."}
    run("duet_state", remote_ws, {"id": 2})
    assert sent[-1]["type"] == "duet_state" and sent[-1]["tasks"][0]["goal"] == "find ramen"
    run("duet_frame", local_ws, {"id": 3, "seq": -1})
    assert sent[-1]["seq"] == 4 and sent[-1]["jpeg"]
    run("duet_frame", local_ws, {"id": 4, "seq": 4})
    assert "jpeg" not in sent[-1]                                         # nothing new
    run("duet_frame", remote_ws, {"id": 5})
    assert "only on this PC" in sent[-1]["error"]
    run("duet_input", local_ws, {"id": 6, "event": {"type": "click", "x": 1, "y": 2}})
    assert sent[-1]["ok"] is False and inputs == []                       # take over first
    tid = _running(agent)
    agent.take_over(tid)
    run("duet_input", remote_ws, {"id": 7, "event": {"type": "click", "x": 1, "y": 2}})
    assert sent[-1]["ok"] is False and inputs == []
    run("duet_input", local_ws, {"id": 8, "event": {"type": "click", "x": 1, "y": 2}})
    assert sent[-1]["ok"] is True and inputs == [{"type": "click", "x": 1, "y": 2}]


def test_web_and_island_wire_the_drawer():
    app = open("web/app.js", encoding="utf-8").read()
    assert "renderTasksPage" in app and "id: 'tasks'" in app
    page = open("web/tasks_page.js", encoding="utf-8").read()
    for route in ("/api/duet", "/api/duet/action", "/api/browser/frame", "/api/browser/input"):
        assert route in page
    html = open("island/src/index.html", encoding="utf-8").read()
    js = open("island/src/island.js", encoding="utf-8").read()
    assert 'data-app="tasks"' in html and 'id="app-tasks"' in html
    for msg in ("duet_state", "duet_action", "duet_frame", "duet_input", "duet_update"):
        assert msg in js
    assert "duet_agent.register(r, self)" in open("modules/socketIO.py", encoding="utf-8").read()
    assert "duet_agent.install_island()" in open("modules/prompter.py", encoding="utf-8").read()


def test_project_work_uses_the_coding_model(monkeypatch):
    from modules.harness import config
    monkeypatch.setattr(config, "daily_models", lambda: ["day:1"])
    monkeypatch.setattr(config, "coding_models", lambda: ["gone:1", "code:1"])
    from modules import duet_agent
    assert duet_agent.pick_model(["day:1", "code:1"])[0] == "day:1"
    from modules import duet_agent
    assert duet_agent.pick_model(["day:1", "code:1"], coding=True)[0] == "code:1"
