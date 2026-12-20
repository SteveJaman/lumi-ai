"""
Action and undo journal (Phase 1): every side-effecting action is recorded, and a run's file changes
can be rolled back.

  record(run_id, tool, args, tier, rollback)   one row per action, with its policy tier
  snapshot_file(run_id, path)                  copy a file before an autonomous change, or note that it didn't exist
  rollback_run(run_id)                         undo the run's file changes, newest first

Snapshots live under data/tasks/journal/<run_id>/. Rolling back restores the copy, or deletes a file
the run created. Git branches are not created here; coding runs that want one use their own branch.
Table: action_journal (data/tasks/action_journal.db).
"""

from __future__ import annotations

import hashlib
import json
import os
import shutil
import sqlite3
import time
from typing import Any, Dict, List, Optional

from modules import sqlite_util

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DB_PATH = os.path.join(ROOT, "data", "tasks", "action_journal.db")
SNAP_ROOT = os.path.join(ROOT, "data", "tasks", "journal")


def _conn(db_path: Optional[str] = None) -> sqlite3.Connection:
    path = db_path or DB_PATH
    os.makedirs(os.path.dirname(path), exist_ok=True)
    conn = sqlite_util.connect(path)
    conn.execute(
        "CREATE TABLE IF NOT EXISTS action_journal ("
        " id INTEGER PRIMARY KEY AUTOINCREMENT,"
        " run_id TEXT NOT NULL,"
        " ts REAL NOT NULL,"
        " tool TEXT NOT NULL,"
        " args_json TEXT NOT NULL,"
        " tier TEXT NOT NULL,"
        " rollback_json TEXT,"
        " status TEXT NOT NULL DEFAULT 'done')")
    conn.execute("CREATE INDEX IF NOT EXISTS action_journal_run ON action_journal (run_id)")
    return conn


def record(run_id: str, tool: str, args: Optional[Dict[str, Any]], tier: str,
           rollback: Optional[Dict[str, Any]] = None, db_path: Optional[str] = None) -> int:
    with _conn(db_path) as c:
        cur = c.execute(
            "INSERT INTO action_journal (run_id, ts, tool, args_json, tier, rollback_json) VALUES (?,?,?,?,?,?)",
            (str(run_id), time.time(), str(tool), json.dumps(args or {}, default=str)[:4000], str(tier),
             json.dumps(rollback) if rollback else None))
        return int(cur.lastrowid)


def entries(run_id: str, db_path: Optional[str] = None) -> List[Dict[str, Any]]:
    with _conn(db_path) as c:
        c.row_factory = sqlite3.Row
        rows = c.execute("SELECT * FROM action_journal WHERE run_id = ? ORDER BY id", (str(run_id),)).fetchall()
    out = []
    for r in rows:
        d = dict(r)
        d["args"] = json.loads(d.pop("args_json") or "{}")
        d["rollback"] = json.loads(d.pop("rollback_json") or "null")
        out.append(d)
    return out


def snapshot_file(run_id: str, path: str, db_path: Optional[str] = None, snap_root: Optional[str] = None) -> Dict[str, Any]:
    """Keep a copy of `path` before it changes. Returns the rollback payload recorded for it."""
    snap_root = snap_root or SNAP_ROOT
    full = os.path.abspath(path)
    if not os.path.exists(full):
        payload = {"kind": "delete_file", "path": full}           # the run creates it; undo deletes it
    else:
        digest = hashlib.sha256(full.encode("utf-8")).hexdigest()[:16]
        folder = os.path.join(snap_root, str(run_id))
        os.makedirs(folder, exist_ok=True)
        backup = os.path.join(folder, f"{digest}_{os.path.basename(full)}")
        shutil.copy2(full, backup)
        payload = {"kind": "restore_file", "path": full, "backup": backup}
    record(run_id, "snapshot_file", {"path": full}, "AUTO_ALLOW", payload, db_path)
    return payload


def latest_run_with_changes(db_path: Optional[str] = None) -> Optional[str]:
    """The newest run that still has a file change to undo."""
    with _conn(db_path) as c:
        r = c.execute("SELECT run_id FROM action_journal WHERE rollback_json IS NOT NULL"
                      " AND status != 'rolled_back' ORDER BY id DESC LIMIT 1").fetchone()
    return str(r[0]) if r else None


def undo_last(db_path: Optional[str] = None) -> str:
    """The reply for `!undo`: rolls back the newest run that changed files."""
    run_id = latest_run_with_changes(db_path)
    if not run_id:
        return "Nothing to undo: no agent run has changed a file that's still waiting to be put back."
    out = rollback_run(run_id, db_path)
    parts = [f"restored {d['restored']}" for d in out["undone"] if "restored" in d]
    parts += [f"removed {d['removed']}" for d in out["undone"] if "removed" in d]
    if out["failed"]:
        parts.append(f"{len(out['failed'])} could not be put back")
    return f"Undid run {run_id}: " + ("; ".join(parts) if parts else "nothing to change") + "."


def rollback_run(run_id: str, db_path: Optional[str] = None) -> Dict[str, Any]:
    """Undo the file changes of one run, newest first. Returns what was restored or removed."""
    done, failed = [], []
    for e in reversed(entries(run_id, db_path)):
        rb = e.get("rollback")
        if not rb:
            continue
        try:
            if rb["kind"] == "restore_file":
                shutil.copy2(rb["backup"], rb["path"])
                done.append({"restored": rb["path"]})
            elif rb["kind"] == "delete_file":
                if os.path.exists(rb["path"]):
                    os.remove(rb["path"])
                done.append({"removed": rb["path"]})
        except OSError as ex:
            failed.append({"path": rb.get("path"), "error": str(ex)})
    if done or failed:
        with _conn(db_path) as c:
            c.execute("UPDATE action_journal SET status = 'rolled_back' WHERE run_id = ?", (str(run_id),))
    return {"run_id": str(run_id), "undone": done, "failed": failed}
