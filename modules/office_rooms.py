"""
Office rooms: what each project chat's agent team is doing right now, for the office on the Pipeline page
(web app and Lumi Island).

A room is a chat with the agent team on (modules/team.py). It has Lumi in the lead, the agents that chat's
project uses (your own too), the steps of its newest run, and what the one at work is doing. Everything comes
from the run itself: the plan and results are the task's row, the live part (which tool, waiting for your OK)
is what the runner reported last (note). There is one graphics card, so one team works at a time; the others
are "next" or "paused", with the reason.

snapshot() is the whole picture. changed() asks for a push; several within PUSH_AFTER_S become one. Listeners
are the host-only pipeline room (modules/socketIO.py) and the Island (install_island). Never add thoughts or
an agent's instructions here: a paired Island on another device gets this too.
"""

from __future__ import annotations

import json
import threading
from typing import Callable, Dict, List, Optional

LEAD = "@lead"                         # not a name an agent of your own can have
MAX_ROOMS = 8
PUSH_AFTER_S = 0.12
ACTIVE = ("queued", "running", "paused")
RESULT_CHARS = 400

_DOING = {"web_search": ("Searching the web for", "query"), "browse_url": ("Reading", "url"),
          "browser_read": ("Reading the open page", ""), "browser_scroll": ("Scrolling the page", ""),
          "browser_back": ("Going back a page", ""), "recall_memory": ("Looking in memory for", "query"),
          "search_library": ("Looking in your documents for", "query"), "read_file": ("Reading", "path"),
          "list_dir": ("Looking in the folder", "path"), "search_files": ("Searching the files for", "query"),
          "edit_file": ("Changing", "path"), "write_file": ("Writing", "path"), "run_command": ("Running", "command")}

_listeners: List[Callable[[dict], None]] = []
_live: Dict[int, dict] = {}            # {task id: {"kind": "tool" | "ask", "tool", "text"}}
_lock = threading.Lock()
_timer: Optional[threading.Timer] = None


def register(fn: Callable[[dict], None]) -> None:
    """fn(snapshot) runs after every change, on a timer thread."""
    _listeners.append(fn)


def unregister(fn) -> None:
    if fn in _listeners:
        _listeners.remove(fn)


def changed() -> None:
    global _timer
    if not _listeners:
        return
    with _lock:
        if _timer is not None:
            return
        _timer = threading.Timer(PUSH_AFTER_S, _push)
        _timer.daemon = True
        _timer.start()


def _push() -> None:
    global _timer
    with _lock:
        _timer = None                  # a change while the snapshot is read gets a push of its own
    try:
        snap = snapshot()
    except Exception as e:
        print(f"\033[90m[Office] rooms not sent: {type(e).__name__}: {e}\033[0m")
        return
    for fn in list(_listeners):
        try:
            fn(snap)
        except Exception:
            pass


def note(task_id: int, kind: str, data: Optional[dict] = None) -> None:
    """What the runner is doing: "tool" (about to run one), "approval" (asking you), anything else: neither."""
    from modules.duet_agent import _short
    data = data or {}
    tool = str(data.get("tool") or "")
    if kind == "tool":
        said, key = _DOING.get(tool, (f"Using {tool}", ""))
        what = _short(str((data.get("args") or {}).get(key) or ""), 120) if key else ""
        _live[task_id] = {"kind": "tool", "tool": tool, "text": f"{said} {what}".strip()}
    elif kind == "approval":
        _live[task_id] = {"kind": "ask", "tool": tool, "text": f"Waiting for your OK to use {tool}"}
    else:
        _live.pop(task_id, None)
    changed()


def where(task_id: Optional[int], agent=None) -> dict:
    """{"room", "member"} of the agent at work, for its approval card. {} when it isn't a team run."""
    from modules import duet_agent
    agent = agent or duet_agent._agent
    row = agent.store.get(task_id) if agent and task_id else None
    if not row or row.get("kind") != "team" or not row.get("chat_id"):
        return {}
    step = _current(_state(row).get("steps") or [])
    return {"room": row["chat_id"], "member": step["agent"] if step else LEAD}


# ----------------------------------------------------------------------------------------------
# the snapshot
# ----------------------------------------------------------------------------------------------
def _state(row: dict) -> dict:
    try:
        state = json.loads(row.get("team") or "{}")
    except ValueError:
        state = {}
    return {"phase": state.get("phase", ""), "steps": state.get("steps") or []}        # not the thoughts


def _current(steps: list) -> Optional[dict]:
    return next((s for s in steps if s.get("status") == "running"), None)


def _kind(aid: str, agent: dict) -> str:
    """What sort of work it does: which desk it gets. "checker" is Lux; an own agent that reviews is a helper."""
    from modules import team
    if aid == "checker":
        return "checker"
    if team._makes(agent):
        return "coder"
    if team.is_checker(aid, agent):
        return "reviewer"
    if aid in ("librarian", "writer"):
        return {"librarian": "library", "writer": "writer"}[aid]
    return "researcher" if "web_search" in agent["tools"] else "helper"


def _members(project: Optional[dict], steps: list) -> List[dict]:
    from modules import team
    roster = team.roster((project or {}).get("team"))
    out = [{"id": LEAD, "name": "Lumi", "kind": "lead"}]
    out += [{"id": k, "name": v["name"], "kind": _kind(k, v)} for k, v in roster.items()]
    known = {m["id"] for m in out}
    for s in steps:                    # one that worked on this run and has since left the team
        if s.get("agent") and s["agent"] not in known:
            known.add(s["agent"])
            role = team.ROLES.get(s["agent"])
            out.append({"id": s["agent"], "name": s.get("name") or s["agent"],
                        "kind": _kind(s["agent"], role) if role else "helper"})
    return out


def _room(chat: dict, project: Optional[dict], row: Optional[dict], ahead: int, waiting: Optional[str]) -> dict:
    from modules.duet_agent import _short
    state = _state(row) if row else {"phase": "", "steps": []}
    steps, phase = state["steps"], state["phase"]
    status = row["status"] if row else "idle"
    live = (_live.get(row["id"]) or {}) if status == "running" else {}
    members = _members(project, steps)
    for m in members:
        m.update(status="idle", task="", tool="", at="", last="", step=None, seconds=None, result="")
    by_id = {m["id"]: m for m in members}

    for s in steps:                    # its newest step is the one that counts
        m = by_id.get(s.get("agent"))
        if m is None:
            continue
        done = s.get("status") in ("done", "failed")
        m.update(step=s.get("id"), seconds=s.get("seconds"), last=s["status"] if done else "",
                 task=s.get("task") or "", result=_short(s.get("result") or "", RESULT_CHARS) if done else "")
        if status == "running" and s.get("status") == "failed":
            m["status"] = "error"
        elif done:
            m["status"] = "idle"
    lead = by_id[LEAD]
    if status == "running":
        step = _current(steps) if phase == "working" else None
        busy = by_id.get(step["agent"]) if step else None
        if phase in ("planning", "queued", ""):
            busy = lead
            lead.update(status="thinking", task="Planning the work", at="plan")
        elif phase == "answering":
            busy = lead
            lead.update(status="thinking", task="Writing the answer")
        elif busy is not None:
            busy.update(status="waiting_approval" if live.get("kind") == "ask" else "executing",
                        task=live.get("text") or busy["task"], tool=live.get("tool", ""))
        if busy is not None and waiting and busy["status"] != "waiting_approval":
            busy.update(status="waiting", task=f"Waiting: {waiting}", tool="")
    elif row:
        lead["last"] = status          # done, failed, cancelled, queued, paused
    return {
        "id": chat["id"], "title": chat["title"], "project": (project or {}).get("name") or "",
        "run": row["id"] if row else None, "goal": _short((row or {}).get("goal") or "", 300),
        "status": status, "phase": phase if row else "", "waiting": waiting, "ahead": ahead,
        "members": members,
        "steps": [{"id": s.get("id"), "agent": s.get("agent"), "name": s.get("name"), "needs": s.get("needs") or [],
                   "task": _short(s.get("task") or "", 300), "seconds": s.get("seconds"),
                   # a run that was cancelled or broke off leaves its last step "running"
                   "status": "stopped" if s.get("status") == "running" and status not in ACTIVE else s.get("status")}
                  for s in steps],
    }


def snapshot(agent=None) -> dict:
    """{"rooms": [...]}: the teams at work or waiting first, then the chats used last."""
    from modules import chats, duet_agent
    agent = agent or duet_agent._agent
    if agent is None or not duet_agent.enabled():
        return {"rooms": []}
    with chats.store()._conn() as c:
        rows = [dict(r) for r in c.execute(
            "SELECT * FROM tasks WHERE id IN (SELECT MAX(id) FROM tasks WHERE kind = 'team' GROUP BY chat_id)")]
        runs = {r["chat_id"]: r for r in rows}
        found = [chats._chat(r) for r in c.execute("SELECT * FROM chats ORDER BY updated DESC")]
        projects = {p["id"]: p for p in map(chats._project, c.execute("SELECT * FROM projects"))}
        queue = [r[0] for r in c.execute("SELECT id FROM tasks WHERE status = 'queued' ORDER BY id")]
    order = {s: n for n, s in enumerate(("running", "paused", "queued"))}
    rank = lambda ch: order.get((runs.get(ch["id"]) or {}).get("status"), len(order))
    found = sorted((ch for ch in found if ch["team"] or rank(ch) < len(order)), key=rank)[:MAX_ROOMS]
    out = []
    for ch in found:
        run = runs.get(ch["id"])
        waiting = agent._why_waiting(run["id"]) if run and run["status"] == "running" else None
        ahead = (queue.index(run["id"]) + (agent.current is not None)
                 if run and run["status"] == "queued" and run["id"] in queue else 0)
        out.append(_room(ch, projects.get(ch["project_id"]), run, ahead, waiting))
    return {"rooms": out}


def install_island(signals) -> None:
    """office_rooms for the Island: pushed on every change, and asked for with office_get."""
    import asyncio
    from modules import hitl_server

    async def get(ws, data):
        snap = await asyncio.get_running_loop().run_in_executor(None, snapshot)
        await hitl_server.send(ws, {"type": "office_rooms", "id": data.get("id"), **snap})

    hitl_server.register_handler("office_get", get)
    register(lambda snap: hitl_server.broadcast_threadsafe({"type": "office_rooms", **snap}))
