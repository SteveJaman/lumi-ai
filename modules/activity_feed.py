"""
Agent Activity Feed: one place that knows what Lumi's agent is doing right now.

The harness (prompter._run_harness_turn) reports run start, each step, each tool call and the
end of the run; the local Event API (modules/event_server.py) adds notices and progress bars
from outside scripts. Every change pushes a snapshot to the listeners: the web dashboard
(socket.io "activity_update") and the Island (the approval server's broadcast).

Approvals are not stored here: the approval server already sends approval_request /
approval_resolved, and the UIs render those cards next to this feed.

Everything here is thread-safe; listeners are called outside the lock.
"""

from __future__ import annotations

import json
import os
import threading
import time
from collections import deque
from typing import Callable, Dict, List, Optional

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SESSIONS_LOG = os.path.join(ROOT, "data", "tasks", "sessions.log")
KINDS = ("info", "running", "done", "error", "attention")
MAX_NOTICES = 20

_lock = threading.Lock()
_listeners: List[Callable[[dict], None]] = []
_event_hooks: List[Callable[[str, dict], None]] = []
_extras: Dict[str, Callable[[], object]] = {}
_current: Dict[str, object] = {}
_result: Optional[dict] = None
_notices: "deque[dict]" = deque(maxlen=MAX_NOTICES)


def register(fn: Callable[[dict], None]) -> None:
    """fn(snapshot) on every change (the web app, the Island)."""
    _listeners.append(fn)


def on_event(fn: Callable[[str, dict], None]) -> None:
    """fn(kind, data) for run_finished / notify (the phone relay)."""
    _event_hooks.append(fn)


def add_extra(name: str, fn: Callable[[], object]) -> None:
    """A value computed into every snapshot (e.g. the calendar's next event)."""
    _extras[name] = fn


def _short(value, n: int = 120) -> str:
    text = value if isinstance(value, str) else json.dumps(value, ensure_ascii=False, default=str)
    return text if len(text) <= n else text[: n - 1] + "…"


def recent_sessions(n: int = 10, path: Optional[str] = None) -> List[dict]:
    """The last n lines of data/tasks/sessions.log, newest first."""
    path = path or SESSIONS_LOG
    try:
        with open(path, "rb") as f:
            f.seek(0, os.SEEK_END)
            f.seek(max(0, f.tell() - 64 * 1024))
            lines = f.read().decode("utf-8", "replace").splitlines()
    except OSError:
        return []
    out = []
    for line in reversed(lines):
        try:
            row = json.loads(line)
        except ValueError:
            continue
        if isinstance(row, dict):
            out.append(row)
        if len(out) >= n:
            break
    return out


def snapshot() -> dict:
    with _lock:
        notices = sorted(_notices, key=lambda n: not n.get("sticky"))      # stable: sticky first
        snap = {"type": "activity_update", "current": dict(_current) or None,
                "result": dict(_result) if _result else None, "notices": notices}
    snap["sessions"] = recent_sessions(10)
    for name, fn in list(_extras.items()):
        try:
            snap[name] = fn()
        except Exception:
            snap[name] = None
    return snap


def _push() -> None:
    snap = snapshot()
    for fn in list(_listeners):
        try:
            fn(snap)
        except Exception:
            pass


def _fire(kind: str, data: dict) -> None:
    for fn in list(_event_hooks):
        try:
            fn(kind, data)
        except Exception:
            pass


# ── the harness ──────────────────────────────────────────────────────

def run_started(goal: str) -> None:
    global _result
    with _lock:
        _current.clear()
        _current.update({"goal": _short(goal or "", 160), "step": 0, "task": None, "tool": None,
                         "since": time.time()})
        _result = None
    _push()


def step(n: int, task: Optional[dict]) -> None:
    with _lock:
        _current["step"] = n
        _current["task"] = f"#{task['id']} {_short(task.get('description', ''), 80)}" if task else None
    _push()


def tool_started(name: str, args) -> None:
    with _lock:
        _current["tool"] = name
        _current["tool_args"] = _short(args or {}, 120)
        _current["tool_since"] = time.time()
    _push()


def tool_finished(name: str, ok: bool) -> None:
    with _lock:
        if _current.get("tool") == name:
            _current["tool"] = None
            _current["last_tool"] = {"name": name, "ok": bool(ok)}
            _current["recent"] = [{"name": name, "ok": bool(ok), "time": time.time()},
                                  *(_current.get("recent") or [])][:3]      # newest first, for Home
    _push()


def run_finished(reason: str, text: str, steps: int = 0, duration_s: float = 0.0) -> None:
    global _result
    with _lock:
        goal = _current.get("goal")
        _current.clear()
        ok = reason in ("task_complete", "turn_complete")
        _result = {"reason": reason, "ok": ok, "text": _short(text or "", 600), "goal": goal,
                   "steps": steps, "duration_s": round(duration_s, 1), "time": time.time()}
        data = dict(_result)
    _push()
    _fire("run_finished", data)


# ── the Event API ────────────────────────────────────────────────────

def touch() -> None:
    """Push a fresh snapshot (an extra, e.g. the Claude Code sessions, changed)."""
    _push()


def notify(title: str, body: str = "", kind: str = "info", nid: Optional[str] = None,
           sticky: bool = False, progress: Optional[float] = None) -> dict:
    """A notice; one with the same id replaces the older one (a live activity). sticky notices
    stay pinned at the top of the list until cleared."""
    kind = kind if kind in KINDS else "info"
    item = {"id": nid or f"n{int(time.time() * 1000)}", "title": _short(title, 120),
            "body": _short(body or "", 400), "kind": kind, "time": time.time()}
    if sticky:
        item["sticky"] = True
    if progress is not None:
        item["progress"] = max(0.0, min(100.0, float(progress)))
    with _lock:
        for old in list(_notices):
            if old["id"] == item["id"]:
                if "progress" not in item and old.get("progress") is not None and kind == "running":
                    item["progress"] = old["progress"]
                _notices.remove(old)
        _notices.appendleft(item)
    _push()
    _fire("notify", dict(item))
    return item


def progress(task_id: str, value: float, label: str = "") -> dict:
    """A progress bar (0-100) on the notice with this id."""
    value = max(0.0, min(100.0, float(value)))
    kind = "done" if value >= 100 else "running"
    with _lock:
        old = next((n for n in _notices if n["id"] == task_id), None)
        title = label or (old["title"] if old else task_id)
        body = old["body"] if old else ""
    item = notify(title, body, kind, task_id)
    with _lock:
        for n in _notices:
            if n["id"] == task_id:
                n["progress"] = value
                item = dict(n)
    _push()
    return item


def clear_notice(nid: str) -> bool:
    with _lock:
        before = len(_notices)
        for n in list(_notices):
            if n["id"] == nid:
                _notices.remove(n)
        changed = len(_notices) != before
    if changed:
        _push()
    return changed


def reset_for_tests() -> None:
    global _result
    with _lock:
        _current.clear()
        _notices.clear()
        _result = None
    _listeners.clear()
    _event_hooks.clear()
    _extras.clear()
