"""Everything Lumi's agents are doing or have done, in one list with one set of controls.

There is one agent engine (modules/harness/loop.py: goal loop, task list, hooks, approvals, context) and
these ways into it:

    chat        agent mode, or a request handed to it (Prompter._run_harness_turn)    autonomous_queue
    trigger     something you set to start by itself (modules/trigger_runtime.py)     autonomous_queue
    background  a task given on the Tasks page or with !duet (modules/duet_agent.py)  duet_tasks
    team        several agents on one job (modules/team.py; looking-up steps side by side)  duet_tasks

Their records stay where they are; a run is named "run:<session>" or "task:<id>" here. The Tasks page, the
Code page's jobs and the Island read this. Lumi and Lux's own conversation (modules/duo.py) isn't an agent run.
"""

from __future__ import annotations

import os
from typing import Any, Dict, List, Tuple

LIVE = ("queued", "running", "paused")


def _chat_run(r: Dict[str, Any]) -> Dict[str, Any]:
    live = r["status"] in LIVE
    return {"ref": f"run:{r['session_id']}", "kind": "trigger" if r.get("source") == "trigger" else "chat",
            "goal": r["goal"], "status": r["status"], "started": r["created_at"],
            "finished": None if live else r["updated_at"], "result": r["summary"], "steps": r["steps"], "chat": None,
            "can": ["pause"] * (r["status"] == "running") + ["cancel", "steer"] * (r["status"] in ("running", "paused"))}


def _task(t: Dict[str, Any]) -> Dict[str, Any]:
    live = t["status"] in LIVE
    return {"ref": f"task:{t['id']}", "kind": "team" if t.get("kind") == "team" else "background", "goal": t["goal"],
            "status": t["status"], "started": t.get("started") or t.get("created"), "finished": t.get("finished"),
            "result": t.get("result") or t.get("error") or "", "steps": None, "chat": t.get("chat_id"),
            "can": (["resume"] if t["status"] == "paused" else ["pause"] if live else []) + ["cancel", "steer"] * live}


def chat_runs(limit: int = 20) -> List[Dict[str, Any]]:
    from modules import autonomous_queue
    if not os.path.isfile(autonomous_queue.DB_PATH):
        return []
    try:
        return [_chat_run(r) for r in autonomous_queue.list_runs(limit)]
    except Exception:                       # no record yet, or the file is busy: the rest still shows
        return []


def runs(limit: int = 30, kinds: Tuple[str, ...] = ()) -> List[Dict[str, Any]]:
    """Newest first, from every way in."""
    from modules import duet_agent
    out = chat_runs(limit)
    if duet_agent._agent is not None:
        out += [_task(t) for t in duet_agent._agent.store.list(max(limit, 60))]
    out = [r for r in out if not kinds or r["kind"] in kinds]
    return sorted(out, key=lambda r: r["started"] or 0, reverse=True)[:limit]


def act(ref: str, action: str, text: str = "") -> Tuple[bool, str]:
    """pause | resume | cancel | steer, wherever the run is kept."""
    where, _, key = str(ref or "").partition(":")
    if where == "task":
        from modules import duet_agent
        return duet_agent.act({"action": action, "id": key, "text": text})
    if where != "run" or not key:
        return False, "Which run?"
    from modules import autonomous_queue as q
    if action == "pause":
        return (True, "She'll pause after the step she's on.") if q.pause(key) else (False, "That run isn't going.")
    if action == "cancel":
        return (True, "Cancelled after the step she's on.") if q.cancel(key) else (False, "That run already ended.")
    if action == "steer":
        return (True, "She'll get your note with her next step.") if q.steer(key, text) \
            else (False, "That run already ended, or the note is empty.")
    if action == "resume":
        return False, "Say \"continue\" in the chat and she picks it up."
    return False, "Unknown action."
