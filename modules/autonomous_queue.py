"""
Durable run records for the agent harness (Phase 2): pause, resume, steer, cancel, budgets, restart recovery.

Every harness run gets a row in `runs` (data/tasks/autonomous_queue.db). The harness loop asks
`control(session_id)` between steps and acts on it:

    cancel   -> the run ends "cancelled" with a summary of what was done
    pause    -> the run ends "paused"; its open tasks stay saved and `resume` continues them
    steers   -> the user's notes are read in as messages before the next step

Steering is a note for the model, not a new goal; it can't widen what tools may do (the policy
gate still applies to every call). Budgets (`max_steps`, `max_wall_time_sec`, `max_retries`) are
stored per run; a missing value falls back to the harness config.

Restart recovery: a run still "running" when Lumi starts was cut off, so it becomes "paused".
"""

from __future__ import annotations

import json
import os
import sqlite3
import threading
import time
import uuid
from typing import Any, Dict, List, Optional

from modules import sqlite_util

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DB_PATH = os.path.join(ROOT, "data", "tasks", "autonomous_queue.db")
STATUSES = ("running", "paused", "done", "cancelled", "failed", "stopped", "queued")
_lock = threading.Lock()


def _conn(db_path: Optional[str] = None) -> sqlite3.Connection:
    path = db_path or DB_PATH
    os.makedirs(os.path.dirname(path), exist_ok=True)
    conn = sqlite_util.connect(path)
    conn.execute(
        "CREATE TABLE IF NOT EXISTS runs ("
        " session_id TEXT PRIMARY KEY,"
        " goal TEXT NOT NULL,"
        " status TEXT NOT NULL,"
        " budgets_json TEXT NOT NULL,"
        " steps INTEGER NOT NULL DEFAULT 0,"
        " summary TEXT NOT NULL DEFAULT '',"
        " created_at REAL NOT NULL,"
        " updated_at REAL NOT NULL)")
    cols = {r[1] for r in conn.execute("PRAGMA table_info(runs)").fetchall()}
    if "source" not in cols:                       # databases from before triggers: "user" for every old run
        conn.execute("ALTER TABLE runs ADD COLUMN source TEXT NOT NULL DEFAULT 'user'")
    conn.execute(
        "CREATE TABLE IF NOT EXISTS steers ("
        " id INTEGER PRIMARY KEY AUTOINCREMENT,"
        " session_id TEXT NOT NULL,"
        " text TEXT NOT NULL,"
        " ts REAL NOT NULL,"
        " consumed INTEGER NOT NULL DEFAULT 0)")
    return conn


def _row(r) -> Dict[str, Any]:
    d = dict(r)
    d["budgets"] = json.loads(d.pop("budgets_json") or "{}")
    return d


def start(goal: str, budgets: Optional[Dict[str, Any]] = None, session_id: Optional[str] = None,
          db_path: Optional[str] = None) -> str:
    sid = session_id or time.strftime("%Y%m%d-%H%M%S-") + uuid.uuid4().hex[:6]
    now = time.time()
    with _lock, _conn(db_path) as c:
        c.execute("INSERT OR REPLACE INTO runs (session_id, goal, status, budgets_json, created_at, updated_at)"
                  " VALUES (?,?,?,?,?,?)",
                  (sid, str(goal)[:2000], "running", json.dumps(_clean_budgets(budgets)), now, now))
    return sid


def _clean_budgets(b: Optional[Dict[str, Any]]) -> Dict[str, Any]:
    out = {}
    for key, lo, hi in (("max_steps", 1, 2000), ("max_wall_time_sec", 10, 24 * 3600), ("max_retries", 0, 5)):
        if b and b.get(key) is not None:
            out[key] = max(lo, min(hi, int(b[key])))
    return out


def get(session_id: str, db_path: Optional[str] = None) -> Optional[Dict[str, Any]]:
    with _conn(db_path) as c:
        c.row_factory = sqlite3.Row
        r = c.execute("SELECT * FROM runs WHERE session_id = ?", (session_id,)).fetchone()
    return _row(r) if r else None


def list_runs(limit: int = 20, db_path: Optional[str] = None) -> List[Dict[str, Any]]:
    with _conn(db_path) as c:
        c.row_factory = sqlite3.Row
        rows = c.execute("SELECT * FROM runs ORDER BY created_at DESC LIMIT ?", (int(limit),)).fetchall()
    return [_row(r) for r in rows]


def latest(statuses=("running", "paused"), db_path: Optional[str] = None) -> Optional[Dict[str, Any]]:
    marks = ",".join("?" * len(statuses))
    with _conn(db_path) as c:
        c.row_factory = sqlite3.Row
        r = c.execute(f"SELECT * FROM runs WHERE status IN ({marks}) ORDER BY updated_at DESC LIMIT 1",
                      tuple(statuses)).fetchone()
    return _row(r) if r else None


def _set(session_id: str, status: str, summary: Optional[str] = None, steps: Optional[int] = None,
         db_path: Optional[str] = None) -> None:
    if status not in STATUSES:
        raise ValueError(f"unknown status {status}")
    with _lock, _conn(db_path) as c:
        c.execute("UPDATE runs SET status = ?, updated_at = ?, summary = COALESCE(?, summary),"
                  " steps = COALESCE(?, steps) WHERE session_id = ?",
                  (status, time.time(), summary, steps, session_id))


def finish(session_id: str, termination_reason: str, summary: str = "", steps: int = 0,
           db_path: Optional[str] = None) -> str:
    """Record how a run ended. Returns the status it was given."""
    status = {"task_complete": "done", "turn_complete": "done", "cancelled": "cancelled",
              "paused": "paused", "error": "failed"}.get(termination_reason, "stopped")
    _set(session_id, status, summary, steps, db_path)
    return status


def pause(session_id: str, db_path: Optional[str] = None) -> bool:
    r = get(session_id, db_path)
    if not r or r["status"] != "running":
        return False
    _set(session_id, "paused", db_path=db_path)
    return True


def cancel(session_id: str, db_path: Optional[str] = None) -> bool:
    r = get(session_id, db_path)
    if not r or r["status"] not in ("running", "paused"):
        return False
    _set(session_id, "cancelled", db_path=db_path)
    return True


def steer(session_id: str, text: str, db_path: Optional[str] = None) -> bool:
    text = " ".join(str(text or "").split())[:500]
    r = get(session_id, db_path)
    if not text or not r or r["status"] not in ("running", "paused"):
        return False
    with _lock, _conn(db_path) as c:
        c.execute("INSERT INTO steers (session_id, text, ts) VALUES (?,?,?)", (session_id, text, time.time()))
    return True


def control(session_id: str, db_path: Optional[str] = None) -> Dict[str, Any]:
    """What the loop should do before its next step: {'cancel', 'pause', 'steers': [text, ...]}.
    Reading the steers marks them consumed, so each note reaches the model once."""
    r = get(session_id, db_path)
    out = {"cancel": False, "pause": False, "steers": []}
    if not r:
        return out
    out["cancel"] = r["status"] == "cancelled"
    out["pause"] = r["status"] == "paused"
    with _lock, _conn(db_path) as c:
        c.row_factory = sqlite3.Row
        rows = c.execute("SELECT id, text FROM steers WHERE session_id = ? AND consumed = 0 ORDER BY id",
                         (session_id,)).fetchall()
        if rows:
            c.execute("UPDATE steers SET consumed = 1 WHERE id IN (%s)" % ",".join("?" * len(rows)),
                      tuple(x["id"] for x in rows))
    out["steers"] = [x["text"] for x in rows]
    return out


def recover_on_boot(db_path: Optional[str] = None) -> int:
    """Runs still 'running' when Lumi (re)starts were cut off: mark them paused. Returns how many."""
    with _lock, _conn(db_path) as c:
        cur = c.execute("UPDATE runs SET status = 'paused', updated_at = ?,"
                        " summary = CASE WHEN summary = '' THEN 'Lumi restarted during this run.' ELSE summary END"
                        " WHERE status = 'running'", (time.time(),))
        return cur.rowcount


def _describe(r: Dict[str, Any]) -> str:
    when = time.strftime("%H:%M", time.localtime(r["updated_at"]))
    line = f"{r['status']} ({when}): {r['goal'][:80]}"
    if r.get("summary"):
        line += f" — {r['summary'][:160]}"
    return line


def command(text: str, db_path: Optional[str] = None) -> Dict[str, Any]:
    """The reply for `!run ...`: status | pause | resume | cancel | steer <note>.
    Returns {'reply': str, 'cancel_now': bool}; cancel_now asks the caller to stop the live run
    too (the Alt chord / "stop" path), since the loop checks it between steps."""
    parts = str(text or "").strip().split(None, 1)
    verb = parts[1].split(None, 1)[0].lower() if len(parts) > 1 else "status"
    rest = parts[1].split(None, 1)[1] if len(parts) > 1 and len(parts[1].split(None, 1)) > 1 else ""
    if verb in ("status", "list", "show"):
        runs = list_runs(5, db_path)
        if not runs:
            return {"reply": "No runs yet.", "cancel_now": False}
        return {"reply": "\n".join(_describe(r) for r in runs), "cancel_now": False}
    if verb == "pause":
        r = latest(("running",), db_path)
        if not r:
            return {"reply": "Nothing is running to pause.", "cancel_now": False}
        pause(r["session_id"], db_path)
        return {"reply": "I'll pause after the step I'm on. Say \"resume\" when you want me to carry on.",
                "cancel_now": False}
    if verb == "resume":
        r = latest(("paused",), db_path)
        if not r:
            return {"reply": "Nothing is paused.", "cancel_now": False}
        return {"reply": "Say \"continue\" and I'll pick up the open tasks from: " + r["goal"][:120],
                "cancel_now": False}
    if verb == "cancel":
        r = latest(("running", "paused"), db_path)
        if not r:
            return {"reply": "Nothing is running.", "cancel_now": False}
        cancel(r["session_id"], db_path)
        return {"reply": "Cancelled. I'll give you what I got done.", "cancel_now": True}
    if verb == "steer":
        r = latest(("running", "paused"), db_path)
        if not r:
            return {"reply": "Nothing is running to steer.", "cancel_now": False}
        if not rest.strip():
            return {"reply": "Tell me what to steer toward: !run steer <note>.", "cancel_now": False}
        steer(r["session_id"], rest, db_path)
        return {"reply": "Noted. I'll take that into my next step.", "cancel_now": False}
    return {"reply": "Try: !run, !run pause, !run resume, !run cancel, !run steer <note>.",
            "cancel_now": False}


def enqueue(goal: str, source: str = "trigger", db_path: Optional[str] = None) -> str:
    """A run waiting to be started (a trigger's request). Nothing runs it by itself: the user starts
    queued goals, and each run's tools still go through the policy gate when it runs."""
    sid = time.strftime("%Y%m%d-%H%M%S-") + uuid.uuid4().hex[:6]
    now = time.time()
    with _lock, _conn(db_path) as c:
        c.execute("INSERT INTO runs (session_id, goal, status, budgets_json, created_at, updated_at, source)"
                  " VALUES (?,?,?,?,?,?,?)",
                  (sid, str(goal)[:2000], "queued", "{}", now, now, str(source)[:20]))
    return sid


def queued_runs(limit: int = 20, db_path: Optional[str] = None) -> List[Dict[str, Any]]:
    with _conn(db_path) as c:
        c.row_factory = sqlite3.Row
        rows = c.execute("SELECT * FROM runs WHERE status = 'queued' ORDER BY created_at LIMIT ?",
                         (int(limit),)).fetchall()
    return [_row(r) for r in rows]
