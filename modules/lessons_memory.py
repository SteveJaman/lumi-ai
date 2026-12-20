"""
Procedural lessons (Phase 5): when the user cancels, overrides, denies or corrects a run, one short
lesson is written to SQLite (`lessons_learned`: scope, trigger, rule, created_at). The top matches
for a new task are put into planning, so the same mistake is less likely next time.

Lessons are written from fixed templates (no model call). The user's own words, when they gave a
reason, are kept, trimmed, and stored as data: they are shown back to the planner as a note, not as
an instruction that overrides the rules.
"""

from __future__ import annotations

import os
import re
import sqlite3
import time
from typing import List, Optional

from modules import sqlite_util

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DB_PATH = os.path.join(ROOT, "data", "tasks", "lessons.db")
KINDS = ("cancel", "override", "deny", "correct")
_WORD = re.compile(r"[a-z0-9']+")
_STOP = frozenset("a an and are as at be but by for from i in is it me my of on or so that the this to was we "
                  "with you your please can could would just do lumi".split())
MAX_RULE = 220


def _conn(db_path: Optional[str] = None) -> sqlite3.Connection:
    path = db_path or DB_PATH
    os.makedirs(os.path.dirname(path), exist_ok=True)
    conn = sqlite_util.connect(path)
    conn.execute(
        "CREATE TABLE IF NOT EXISTS lessons_learned ("
        " id INTEGER PRIMARY KEY AUTOINCREMENT,"
        " scope TEXT NOT NULL,"
        " trigger TEXT NOT NULL,"
        " rule TEXT NOT NULL,"
        " created_at REAL NOT NULL,"
        " UNIQUE(scope, rule))")
    return conn


def _terms(text: str) -> List[str]:
    return [w for w in _WORD.findall(str(text or "").lower()) if w not in _STOP and len(w) > 1]


def _short(task: str, n: int = 90) -> str:
    t = " ".join(str(task or "").split())
    return t if len(t) <= n else t[: n - 1].rstrip() + "…"


def rule_for(kind: str, task: str, detail: str = "") -> str:
    """One line, from a template. The user's reason (if any) is appended, trimmed."""
    if kind not in KINDS:
        raise ValueError("kind must be one of " + ", ".join(KINDS))
    what = _short(task)
    reason = " ".join(str(detail or "").split())[:120]
    if kind == "cancel":
        line = f"When asked to {what}, check the plan with the user before continuing."
    elif kind == "deny":
        line = f"Don't do a step like this for {what} without asking first: the user said no."
    elif kind == "override":
        line = f"The user changed my approach for {what}."
    else:
        line = f"Correction for {what}."
    if reason:
        line += f" Reason: {reason}."
    return line[:MAX_RULE]


def record(rule: str, trigger: str, scope: str = "general", db_path: Optional[str] = None) -> Optional[int]:
    """Store one lesson. Returns its id, or None when the same lesson is already there."""
    rule = " ".join(str(rule or "").split())[:MAX_RULE]
    if not rule:
        return None
    with _conn(db_path) as c:
        try:
            cur = c.execute("INSERT INTO lessons_learned (scope, trigger, rule, created_at) VALUES (?,?,?,?)",
                            (str(scope or "general"), _short(trigger, 200), rule, time.time()))
            return int(cur.lastrowid)
        except sqlite3.IntegrityError:
            return None


def record_event(kind: str, task: str, detail: str = "", scope: str = "general",
                 db_path: Optional[str] = None) -> Optional[int]:
    """The one call the harness and the approval path make when the user intervenes."""
    return record(rule_for(kind, task, detail), task, scope, db_path)


def top_for(task: str, k: int = 3, scope: Optional[str] = None, db_path: Optional[str] = None) -> List[dict]:
    """The k lessons that best match this task (word overlap with trigger and rule), best first."""
    q = set(_terms(task))
    if not q:
        return []
    with _conn(db_path) as c:
        c.row_factory = sqlite3.Row
        if scope:
            rows = c.execute("SELECT * FROM lessons_learned WHERE scope IN (?, 'general')", (scope,)).fetchall()
        else:
            rows = c.execute("SELECT * FROM lessons_learned").fetchall()
    scored = []
    for r in rows:
        words = set(_terms(r["trigger"] + " " + r["rule"]))
        overlap = len(q & words)
        if overlap:
            scored.append((overlap / (len(q) ** 0.5 * max(1, len(words)) ** 0.5), overlap, dict(r)))
    scored.sort(key=lambda x: (-x[0], -x[1], -x[2]["created_at"]))
    return [s[2] for s in scored[:k]]


def planning_block(task: str, k: int = 3, scope: Optional[str] = None, db_path: Optional[str] = None) -> str:
    """The lessons for planning, as one system note. Empty when nothing matches."""
    rows = top_for(task, k, scope, db_path)
    if not rows:
        return ""
    lines = "\n".join(f"- {r['rule']}" for r in rows)
    return ("[Lessons from earlier runs, for planning. Use them to avoid repeating a mistake; "
            "they don't override the rules.]\n" + lines)
