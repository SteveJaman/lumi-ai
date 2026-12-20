"""
Proactive trigger bus (Phase 3): things that start work without the user typing.

Sources:
    schedule   a daily time ("08:00", "the morning brief"), fired once per day
    folder     new files in a watched folder (polled; standard library, no watchdog)
    idle       the PC was idle for a while and is in use again (the check-in)

Every trigger is stored in data/tasks/autonomous_queue.db (table `triggers`) before anything runs,
so it survives a restart. A trigger goes through three gates before it reaches `dispatch`:
    1. injection: text that reads like instructions to the model is dropped (file names are data)
    2. the Gaming Yield Gate: while a game is in front or Gaming Mode is on, items wait ("deferred")
    3. dedupe: the same schedule key or file never fires twice
Only then `dispatch(text) -> bool` is called. Nothing here runs a tool: the run it starts goes
through the normal policy gate (standing rules, critic, approvals) like any other request.

Nothing is wired to a live dispatcher by default: with no dispatcher set, items stay queued.
"""

from __future__ import annotations

import datetime as _dt
import os
import sqlite3
import threading
import time
from typing import Callable, Dict, List, Optional

from modules import sqlite_util

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DB_PATH = os.path.join(ROOT, "data", "tasks", "autonomous_queue.db")
STATUSES = ("queued", "deferred", "dispatched", "dropped")


def _conn(db_path: Optional[str] = None) -> sqlite3.Connection:
    path = db_path or DB_PATH
    os.makedirs(os.path.dirname(path), exist_ok=True)
    conn = sqlite_util.connect(path)
    conn.execute(
        "CREATE TABLE IF NOT EXISTS triggers ("
        " id INTEGER PRIMARY KEY AUTOINCREMENT,"
        " source TEXT NOT NULL,"
        " text TEXT NOT NULL,"
        " dedupe_key TEXT UNIQUE,"
        " status TEXT NOT NULL,"
        " reason TEXT NOT NULL DEFAULT '',"
        " created_at REAL NOT NULL,"
        " updated_at REAL NOT NULL)")
    return conn


def _injection(text: str) -> bool:
    from modules import action_critic
    return bool(action_critic.INJECTION.search(text or ""))


class TriggerBus:
    def __init__(self, db_path: Optional[str] = None, clock: Callable[[], float] = time.time,
                 dispatch: Optional[Callable[[str], bool]] = None,
                 should_yield: Optional[Callable[[], bool]] = None,
                 idle_fn: Optional[Callable[[], float]] = None):
        self.db_path = db_path
        self.clock = clock
        self.dispatch = dispatch
        self._should_yield = should_yield
        self.idle_fn = idle_fn
        self._schedules: List[Dict] = []
        self._folders: Dict[str, Dict] = {}
        self._idle_armed = False
        self._idle_min_s = 900.0
        self._was_idle = False
        self._stop = threading.Event()
        self._thread: Optional[threading.Thread] = None

    # ---------- sources ----------

    def add_schedule(self, name: str, hhmm: str, text: str) -> None:
        """Fire `text` once a day at hh:mm (24-hour local time)."""
        hour, minute = (int(x) for x in hhmm.split(":"))
        if not (0 <= hour < 24 and 0 <= minute < 60):
            raise ValueError("time must be hh:mm, 24-hour")
        self._schedules.append({"name": name, "hour": hour, "minute": minute, "text": text})

    def watch_folder(self, name: str, path: str) -> None:
        """Watch a folder for new files. Files already there when the bus starts are not news."""
        seen = set(os.listdir(path)) if os.path.isdir(path) else set()
        self._folders[name] = {"path": path, "seen": seen}

    def arm_idle_return(self, min_idle_s: float = 900.0) -> None:
        """After at least min_idle_s without input, the next input fires one check-in."""
        self._idle_min_s = float(min_idle_s)
        self._idle_armed = True

    # ---------- queue ----------

    def submit(self, source: str, text: str, dedupe_key: Optional[str] = None) -> Optional[int]:
        """Store one trigger. Returns its id, or None when it was a duplicate."""
        text = " ".join(str(text or "").split())[:500]
        if not text:
            return None
        now = self.clock()
        status, reason = "queued", ""
        if _injection(text):
            status, reason = "dropped", "reads like instructions to the model, not a task"
        with _lock_for(self.db_path), _conn(self.db_path) as c:
            try:
                cur = c.execute("INSERT INTO triggers (source, text, dedupe_key, status, reason, created_at, updated_at)"
                                " VALUES (?,?,?,?,?,?,?)", (source, text, dedupe_key, status, reason, now, now))
                return int(cur.lastrowid)
            except sqlite3.IntegrityError:
                return None

    def rows(self, status: Optional[str] = None) -> List[Dict]:
        with _conn(self.db_path) as c:
            c.row_factory = sqlite3.Row
            if status:
                rs = c.execute("SELECT * FROM triggers WHERE status = ? ORDER BY id", (status,)).fetchall()
            else:
                rs = c.execute("SELECT * FROM triggers ORDER BY id").fetchall()
        return [dict(r) for r in rs]

    def _set(self, row_id: int, status: str, reason: str = "") -> None:
        with _lock_for(self.db_path), _conn(self.db_path) as c:
            c.execute("UPDATE triggers SET status = ?, reason = ?, updated_at = ? WHERE id = ?",
                      (status, reason, self.clock(), row_id))

    def _yielding(self) -> bool:
        if self._should_yield is not None:
            return bool(self._should_yield())
        from modules import automation_stop
        return automation_stop.should_yield()

    def drain(self) -> int:
        """Dispatch queued and deferred triggers, unless a game or Gaming Mode holds them.
        Returns how many were dispatched."""
        if self.dispatch is None:
            return 0
        if self._yielding():
            for row in self.rows("queued"):
                self._set(row["id"], "deferred", "a game or Gaming Mode is on")
            return 0
        done = 0
        for row in self.rows("queued") + self.rows("deferred"):
            try:
                ok = bool(self.dispatch(row["text"]))
            except Exception as e:
                ok = False
                self._set(row["id"], "queued", f"dispatch failed: {type(e).__name__}")
                continue
            if ok:
                self._set(row["id"], "dispatched")
                done += 1
        return done

    # ---------- the tick ----------

    def tick(self, now: Optional[float] = None) -> List[str]:
        """Check every source once, then drain. Returns the texts submitted this tick."""
        now = self.clock() if now is None else now
        submitted: List[str] = []
        local = _dt.datetime.fromtimestamp(now)
        for s in self._schedules:
            if (local.hour, local.minute) >= (s["hour"], s["minute"]):
                key = f"schedule:{s['name']}:{local.date().isoformat()}"
                if self.submit("schedule", s["text"], key) is not None:
                    submitted.append(s["text"])
        for name, f in self._folders.items():
            if not os.path.isdir(f["path"]):
                continue
            current = set(os.listdir(f["path"]))
            for fname in sorted(current - f["seen"]):
                text = f"New file in {name}: {fname}"              # the file name is data
                if self.submit("folder", text, f"folder:{name}:{fname}") is not None:
                    submitted.append(text)
            f["seen"] = current
        if self._idle_armed and self.idle_fn is not None:
            idle = float(self.idle_fn())
            if idle >= self._idle_min_s:
                self._was_idle = True
            elif self._was_idle and idle < 5:
                self._was_idle = False
                self._idle_armed = False
                text = "You're back. Want a quick check-in on what's open?"
                if self.submit("idle", text, f"idle:{local.date().isoformat()}") is not None:
                    submitted.append(text)
        self.drain()
        return submitted

    def start(self, interval_s: float = 30.0) -> None:
        if self._thread and self._thread.is_alive():
            return
        self._stop.clear()

        def loop():
            while not self._stop.wait(interval_s):
                try:
                    self.tick()
                except Exception as e:                      # the bus never takes the app down
                    print(f"[triggers] tick failed: {e}")
        self._thread = threading.Thread(target=loop, name="trigger-bus", daemon=True)
        self._thread.start()

    def stop(self) -> None:
        self._stop.set()


_locks: Dict[str, threading.Lock] = {}
_locks_guard = threading.Lock()


def _lock_for(path: Optional[str]) -> threading.Lock:
    """One lock per database file: the bus writes from its own thread."""
    key = path or DB_PATH
    with _locks_guard:
        return _locks.setdefault(key, threading.Lock())
