"""The office's rooms: one per chat with an agent team, showing what the run is really doing (modules/office_rooms.py)."""

import asyncio
import filecmp
import json
import os
import shutil
import subprocess

import pytest

from modules import chats as C
from modules import duet_agent, hitl_server, office_rooms as O, team
from tests.test_chats import Sig, _resp, agent, store, who  # noqa: F401  (fixtures)


@pytest.fixture(autouse=True)
def clean():
    O._live.clear()
    yield
    O._live.clear()
    O._listeners.clear()


def room(agent, cid=None):
    rooms = O.snapshot(agent)["rooms"]
    return next(r for r in rooms if r["id"] == cid) if cid else rooms[0]


def member(r, mid):
    return next(m for m in r["members"] if m["id"] == mid)


PLAN = {"steps": [{"id": 1, "agent": "researcher", "task": "find parks"},
                  {"id": 2, "agent": "writer", "task": "write it up", "needs": [1]}]}


def test_only_team_chats_get_a_room_with_that_projects_agents(store, agent):
    sig = Sig()
    p = C.save_project(name="Trips", instructions="private words", team={
        "off": ["coder"], "custom": [{"name": "Travel Agent", "job": "secret job text", "web": True}]})
    a = C.create(sig, project_id=p["id"], team=True, title="Weekend")
    C.create(sig, title="Just talk")
    snap = O.snapshot(agent)
    assert [r["id"] for r in snap["rooms"]] == [a["id"]]
    r = snap["rooms"][0]
    assert (r["title"], r["project"], r["status"], r["run"], r["steps"]) == ("Weekend", "Trips", "idle", None, [])
    kinds = {m["id"]: m["kind"] for m in r["members"]}
    assert kinds[O.LEAD] == "lead" and kinds["checker"] == "checker" and kinds["travel_agent"] == "researcher"
    assert "coder" not in kinds
    assert "secret job text" not in json.dumps(snap) and "private words" not in json.dumps(snap)


def test_a_room_follows_its_run_from_the_plan_to_the_answer(store, agent, monkeypatch, tmp_path):
    sig = Sig()
    agent.signals, agent.tasks_dir = sig, str(tmp_path)
    ch = C.create(sig, team=True)
    team.start(sig, ch["id"], "Where should we go?")
    seen = []

    def look():
        seen.append(room(agent, ch["id"]))

    def chat(messages, tools, **k):
        look()
        return replies.pop(0)
    replies = [_resp(json.dumps(PLAN)), _resp(calls=[("web_search", {"query": "state parks"})]),
               _resp(calls=[("task_complete", {"id": 1, "result": "Red Top."})]), _resp("Go to Red Top."), _resp("Red Top it is.")]
    monkeypatch.setattr(agent, "_chat_fn", lambda *a: chat)
    monkeypatch.setattr(agent, "_tool_fn", lambda tid: lambda n, a: look() or "Red Top State Park")
    monkeypatch.setattr(agent, "_gate_for", lambda tid: lambda: None)
    agent.run_task(store.next_queued())

    planning, work = seen[0], seen[1]
    assert planning["phase"] == "planning" and member(planning, O.LEAD)["status"] == "thinking"
    assert member(planning, O.LEAD)["at"] == "plan" and planning["steps"] == []
    assert member(work, "researcher")["status"] == "executing" and member(work, O.LEAD)["status"] == "idle"
    assert member(work, "writer")["status"] == "idle" and [s["status"] for s in work["steps"]] == ["running", "waiting"]
    assert work["steps"][1]["needs"] == [1]
    tool = next(r for r in seen if member(r, "researcher")["tool"] == "web_search")
    assert member(tool, "researcher")["task"] == "Searching the web for state parks"
    answering = next(r for r in seen if r["phase"] == "answering")
    assert member(answering, O.LEAD)["status"] == "thinking"
    done = room(agent, ch["id"])
    assert done["status"] == "done" and member(done, O.LEAD)["last"] == "done"
    assert member(done, "researcher")["last"] == "done" and "Red Top" in member(done, "researcher")["result"]
    assert all(m["status"] == "idle" for m in done["members"]) and not O._live
    assert "thoughts" not in json.dumps(done)


def test_one_team_works_the_next_one_waits_its_turn(store, agent):
    sig = Sig()
    a, b = C.create(sig, team=True, title="A"), C.create(sig, team=True, title="B")
    idle = C.create(sig, team=True, title="C")
    first = team.start(sig, a["id"], "one") and store.next_queued()["id"]
    team.start(sig, b["id"], "two")
    store.update(first, status="running")
    agent.current = first
    agent._paused.add(first)
    rooms = O.snapshot(agent)["rooms"]
    assert [r["title"] for r in rooms] == ["A", "B", "C"] and rooms[2]["id"] == idle["id"]
    assert rooms[0]["waiting"] == "paused" and member(rooms[0], O.LEAD)["status"] == "waiting"
    assert (rooms[1]["status"], rooms[1]["ahead"], rooms[2]["status"]) == ("queued", 1, "idle")


def test_the_agent_that_asks_is_the_one_on_the_card(store, agent, monkeypatch):
    sig = Sig()
    ch = C.create(sig, team=True)
    team.start(sig, ch["id"], "make it blue")
    tid = store.next_queued()["id"]
    step = {"id": 1, "agent": "coder", "name": "Coder", "task": "blue", "needs": [], "status": "running", "result": ""}
    store.update(tid, status="running", team=json.dumps({"phase": "working", "steps": [step]}))
    agent.current = tid
    got = []
    monkeypatch.setattr(hitl_server, "ask_or_defer_threadsafe", lambda *a, **k: got.append((a, k)) or "approve")
    assert agent._approve("edit_file", "diff") == "approve"
    assert got[0][1]["office"] == {"room": ch["id"], "member": "coder"}
    assert not got[0][1]["stop"]()
    agent._cancel.add(tid)
    assert got[0][1]["stop"]()                                 # Cancel run doesn't wait for the card
    agent._cancel.discard(tid)
    agent._on_step(tid, "approval", {"task": tid, "tool": "edit_file"})
    m = member(room(agent), "coder")
    assert (m["status"], m["tool"]) == ("waiting_approval", "edit_file")
    agent._on_step(tid, "answered", {"task": tid, "tool": "edit_file"})
    assert member(room(agent), "coder")["status"] == "executing"
    agent.current = None
    agent._approve("write_file", "x")                          # not a team run: the card looks as before
    assert "office" not in got[1][1]


def test_what_an_agent_looks_up_is_not_broadcast_to_every_client(store, agent):
    sig = Sig()
    agent.signals = sig
    agent._on_step(1, "tool", {"task": 1, "tool": "web_search", "args": {"query": "a private question"}})
    assert sig.events == [] and "a private question" in O._live[1]["text"]


def test_a_failed_step_shows_and_a_cancelled_run_stops(store, agent):
    sig = Sig()
    ch = C.create(sig, team=True)
    team.start(sig, ch["id"], "x")
    tid = store.next_queued()["id"]
    steps = [{"id": 1, "agent": "coder", "name": "Coder", "task": "a", "needs": [], "status": "failed", "result": "no"},
             {"id": 2, "agent": "old_hand", "name": "Old Hand", "task": "b", "needs": [1], "status": "running", "result": ""}]
    store.update(tid, status="running", team=json.dumps({"phase": "working", "steps": steps}))
    r = room(agent)
    assert member(r, "coder")["status"] == "error" and member(r, "old_hand")["status"] == "executing"
    store.update(tid, status="cancelled")
    r = room(agent)
    assert r["steps"][1]["status"] == "stopped" and all(m["status"] == "idle" for m in r["members"])


def test_changes_close_together_are_one_push(store, agent, monkeypatch):
    import time
    got = []
    monkeypatch.setattr(O, "snapshot", lambda agent=None: {"rooms": []})
    O.register(got.append)
    for _ in range(5):
        O.changed()
    time.sleep(O.PUSH_AFTER_S + 0.2)
    assert got == [{"rooms": []}]


def test_the_card_carries_the_agent_and_the_plain_one_does_not():
    async def go(**k):
        s = hitl_server.HITLServer()
        sent = []
        s.add_approver(sent.append, lambda: 1)
        t = asyncio.ensure_future(s.ask_or_defer("edit_file", "x", 5, **k))
        await asyncio.sleep(0)
        s._handle_approval({"id": sent[0]["id"], "decision": "approve"})
        assert await t == "approve"
        return sent[0]
    assert asyncio.run(go(office={"room": "c_1", "member": "coder"}))["office"]["member"] == "coder"
    assert "office" not in asyncio.run(go())


def test_a_card_nobody_needs_any_more_goes_away(monkeypatch):
    """Cancel run with a card up used to wait until the card was answered, up to 15 minutes."""
    import threading
    import time
    s, sent, stop = hitl_server.HITLServer(), [], threading.Event()
    s.add_approver(sent.append, lambda: 1)
    loop = asyncio.new_event_loop()
    threading.Thread(target=loop.run_forever, daemon=True).start()
    s._loop = loop
    monkeypatch.setattr(hitl_server.HITLServer, "running", True, raising=False)
    monkeypatch.setattr(hitl_server, "_server", s)
    try:
        threading.Timer(0.4, stop.set).start()
        t0 = time.monotonic()
        assert hitl_server.ask_or_defer_threadsafe("run_command", "x", 60, stop=stop.is_set) is None
        assert time.monotonic() - t0 < 5
        end = time.monotonic() + 3
        while len(sent) < 2 and time.monotonic() < end:
            time.sleep(0.02)
        assert [p["type"] for p in sent] == ["approval_request", "approval_expired"] and not s._pending
        threading.Timer(0.3, lambda: s.resolve_threadsafe(sent[-1]["id"], "approve")).start()
        assert hitl_server.ask_or_defer_threadsafe("run_command", "x", 60, stop=lambda: False) == "approve"
    finally:
        loop.call_soon_threadsafe(loop.stop)


def test_a_background_tool_does_not_leave_chat_busy(store, agent):
    from types import SimpleNamespace
    from modules import agent_tracker

    async def call(name, args):
        agent_tracker.update("chat", "thinking", task="Reading the result")
        return "ok"
    agent.signals = Sig()
    agent.prompter = SimpleNamespace(_dispatch_tool_call=call, _driver="chat")
    assert asyncio.run(agent._tool_fn(1)("web_search", {})) == "ok"
    assert agent_tracker.get("chat")["status"] == "idle"
    agent.signals.AI_thinking = True                            # she is really answering you
    asyncio.run(agent._tool_fn(1)("web_search", {}))
    assert agent_tracker.get("chat")["status"] == "thinking"
    agent_tracker.settle("chat")


def test_a_teams_tools_stay_in_the_teams_room(store, agent):
    from types import SimpleNamespace
    from modules import agent_tracker
    seen = []

    async def call(name, args):
        agent_tracker.update("research", "executing", task="Running web_search")
        seen.append(agent_tracker.get("research")["status"])
        return "ok"
    sig = agent.signals = Sig()
    agent.prompter = SimpleNamespace(_dispatch_tool_call=call, _driver="chat")
    team.start(sig, C.create(sig, team=True)["id"], "x")
    assert asyncio.run(agent._tool_fn(store.next_queued()["id"])("web_search", {})) == "ok"
    assert seen == ["idle"]
    agent_tracker.update("research", "executing", task="yours")            # outside it, as before
    assert agent_tracker.get("research")["status"] == "executing"
    agent_tracker.settle("research")


# ── the picture (web/pipeline.js) and what's around it (web/office_rooms.js) ──────────

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
KINDS = ["lead", "researcher", "library", "writer", "coder", "checker", "reviewer"]


def _js(expr, *args):
    if not shutil.which("node"):
        pytest.skip("node is not installed")
    boot = ("global.window = {};" + "".join(f"require({json.dumps(os.path.join(ROOT, 'web', f))});" for f in
            ("pipeline.js", "office_rooms.js", "office/room.js", "pixel-office/office.js"))
            + "const P = window.LumiPipeline, O = window.LumiOffice, A = " + json.dumps(args) + ";")
    out = subprocess.run(["node", "-e", boot + f"console.log(JSON.stringify({expr}))"],
                         capture_output=True, text=True, timeout=30, encoding="utf-8")
    assert out.returncode == 0, out.stderr
    return json.loads(out.stdout)


def _offices():
    for f in ("office/room.js", "pixel-office/office.js"):
        src = open(os.path.join(ROOT, "web", f), encoding="utf-8").read()
        yield json.loads(src[src.index("=") + 1:].strip().rstrip(";"))


@pytest.mark.parametrize("office", list(_offices()), ids=["illustrated", "pixel"])
@pytest.mark.parametrize("own", [0, 1, 5])
def test_everyone_on_a_team_gets_a_place_of_their_own_they_can_walk_to(office, own):
    from tests.test_pixel_office import reachable
    team_ = [{"id": k, "kind": k, "name": k} for k in KINDS] + [{"id": f"own{i}", "kind": "custom", "name": f"Own {i}"} for i in range(own)]
    seats = _js("P.seatRoom(A[0], A[1])", office, team_)
    assert set(seats) == {m["id"] for m in team_}
    work = [(s["work"]["col"], s["work"]["row"]) for s in seats.values()]
    assert len(set(work)) == len(work)
    start = seats["lead"]["rest"]
    for mid, s in seats.items():
        for spot in (s["work"], s["rest"]):
            assert reachable(office["walk"], (start["col"], start["row"]), (spot["col"], spot["row"])), (mid, spot)


def _pic(steps, phase="working", run=1):
    agents = {1: "coder", 2: "checker", 3: "coder"}
    return {"run": run, "phase": phase, "members": [{"id": "@lead", "kind": "lead"}],
            "steps": [{"id": i, "agent": agents[i], "status": st, "needs": [i - 1] if i > 1 else []} for i, st in steps]}


def _hand(a, b):
    return [(h["from"], h["to"], h["what"]) for h in _js("P.handovers(A[0], A[1])", a, b)]


def test_work_is_handed_to_whoever_needs_it_and_back_to_the_coder_for_a_fix():
    plan = _pic([(1, "waiting"), (2, "waiting")])
    one = _pic([(1, "running"), (2, "waiting")])
    two = _pic([(1, "done"), (2, "running")])
    fix = _pic([(1, "done"), (2, "done"), (3, "running")])
    end = _pic([(1, "done"), (2, "done"), (3, "done")], "answering")
    assert _hand(plan, one) == [(None, "coder", "card")]                 # its card, off the whiteboard
    assert _hand(one, two) == [("coder", "checker", "folder")]
    assert _hand(two, fix) == [("checker", "coder", "folder")]
    assert _hand(fix, end) == [("coder", "@lead", "folder")]
    assert _hand(two, two) == _hand(None, two) == _hand(_pic([(1, "done")], run=9), two) == []   # nothing replayed


def test_a_room_says_how_it_stands():
    base = {"members": [], "steps": [{"id": 1, "name": "Coder", "status": "running"}], "waiting": None, "ahead": 0}
    say = lambda **k: _js("[O.stateOf(A[0])[0], O.lineOf(A[0])]", {**base, "status": "running", "phase": "working", **k})
    assert say() == ["Live", "Step 1 of 1: Coder."]
    assert say(members=[{"status": "waiting_approval"}])[0] == "Needs you"
    assert say(waiting="Gaming Mode is on") == ["Waiting", "Waiting: Gaming Mode is on."]
    assert say(waiting="paused") == ["Paused", "Paused."]
    assert say(status="queued", ahead=1)[0] == "Next"
    assert say(status="done") == ["Done", "The answer is in the chat."]


def test_web_and_island_ship_the_same_rooms():
    for f in ("office_rooms.js", "office_rooms.css"):
        assert filecmp.cmp(os.path.join(ROOT, "web", f), os.path.join(ROOT, "island", "src", f), shallow=False), f
        for page in ("web/index.html", "island/src/index.html"):
            assert f in open(os.path.join(ROOT, page), encoding="utf-8").read(), (page, f)
