"""Every chat message, kept for "Load older messages" (v1.0.1).

`signals.history` holds only the recent conversation: past ~25 messages the older ones are folded
into a summary (`signals.quantize_history`) and `chat_history.json` keeps what's left. This archive
keeps each message as it lands, so the web chat and the Island can page back through all of it.

- SQLite at `data/tasks/chat_archive.db` (WAL), one row per message: channel, role, speaker,
  source, hidden, content, time and the message as JSON (attachments slimmed to name + kind).
- `record(msgs)` runs on every history append (signals._History) and gives each message an
  `archive_id` key; `sync(history)` runs on every save and picks up replies that were streamed
  into the entry after it was added, and entries added without an append.
- `since(ts, limit)` reads the messages archived after a time (read only, for the sleep cycle).
- `older(before_id, limit, channel)` pages backwards: the newest `limit` messages below
  `before_id` in that channel, oldest first, and whether there are more.

`LUMI_CHAT_ARCHIVE=0` turns it off (set in tests, which use their own path).
"""

from __future__ import annotations

import json
import os
import sqlite3
import threading
import time
from typing import Dict, Iterable, List, Optional

KEY = "archive_id"
MAX_PAGE = 200
_lock = threading.RLock()
_conn: Optional[sqlite3.Connection] = None
_path_override: Optional[str] = None


def enabled() -> bool:
    return os.environ.get("LUMI_CHAT_ARCHIVE", "1") != "0"


def db_path() -> str:
    if _path_override:
        return _path_override
    from constants import DATA_ROOT
    return os.path.join(DATA_ROOT, "tasks", "chat_archive.db")


def use_path(path: Optional[str]) -> None:
    """Point the archive at another file (tests); None goes back to the default."""
    global _conn, _path_override
    with _lock:
        if _conn is not None:
            _conn.close()
        _conn, _path_override = None, path


def _db() -> sqlite3.Connection:
    global _conn
    if _conn is None:
        path = db_path()
        os.makedirs(os.path.dirname(path), exist_ok=True)
        from modules import sqlite_util
        conn = sqlite_util.connect(path, check_same_thread=False)
        conn.execute("""CREATE TABLE IF NOT EXISTS messages (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            channel TEXT NOT NULL DEFAULT 'general',
            role TEXT, speaker TEXT, source TEXT,
            hidden INTEGER NOT NULL DEFAULT 0,
            content TEXT, ts REAL, body TEXT)""")
        conn.execute("CREATE INDEX IF NOT EXISTS messages_channel_id ON messages(channel, id)")
        conn.commit()
        _conn = conn
    return _conn


def _channel() -> str:
    try:
        from modules import chats
        return chats.active()
    except Exception:
        return "general"


def _slim(msg: Dict) -> Dict:
    """The message as the chat shows it: attachments without their extracted text or image data."""
    out = {k: v for k, v in msg.items() if k != KEY}
    atts = out.get("attachments")
    if atts:
        out["attachments"] = [{"name": a.get("name"), "kind": a.get("kind")}
                              for a in atts if isinstance(a, dict)]
    return out


def _hidden(msg: Dict) -> int:
    return int(bool(msg.get("hidden")) or msg.get("source") == "sdk_event")


def _content(msg: Dict) -> str:
    c = msg.get("content")
    return c if isinstance(c, str) else json.dumps(c, ensure_ascii=False, default=str)


def _insert(conn, msg: Dict, channel: str) -> None:
    cur = conn.execute(
        "INSERT INTO messages (channel, role, speaker, source, hidden, content, ts, body) "
        "VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
        (channel, msg.get("role"), msg.get("speaker"), msg.get("source"), _hidden(msg),
         _content(msg), time.time(), json.dumps(_slim(msg), ensure_ascii=False, default=str)))
    msg[KEY] = cur.lastrowid


def record(msgs: Iterable[Dict], channel: Optional[str] = None) -> None:
    """Archive messages just added to the history (or to `channel`, a chat that isn't open); each
    gets an `archive_id`."""
    if not enabled():
        return
    msgs = [m for m in msgs if isinstance(m, dict) and not m.get(KEY)]
    if not msgs:
        return
    try:
        with _lock:
            conn = _db()
            channel = channel or _channel()
            for m in msgs:
                _insert(conn, m, channel)
            conn.commit()
    except Exception as e:
        print(f"\033[90mCHAT ARCHIVE: not saved ({e})\033[0m")


def sync(history: Iterable[Dict]) -> None:
    """Bring the archive up to date with the history: new entries added, edited ones updated
    (a reply streams into its entry after the entry was added)."""
    if not enabled():
        return
    try:
        with _lock:
            conn = _db()
            channel = None
            changed = False
            for m in history:
                if not isinstance(m, dict):
                    continue
                aid = m.get(KEY)
                if not aid:
                    channel = channel or _channel()
                    _insert(conn, m, channel)
                    changed = True
                    continue
                cur = conn.execute(
                    "UPDATE messages SET content = ?, hidden = ?, body = ? "
                    "WHERE id = ? AND (content IS NOT ? OR hidden != ?)",
                    (_content(m), _hidden(m), json.dumps(_slim(m), ensure_ascii=False, default=str),
                     aid, _content(m), _hidden(m)))
                changed = changed or cur.rowcount > 0
            if changed:
                conn.commit()
    except Exception as e:
        print(f"\033[90mCHAT ARCHIVE: sync skipped ({e})\033[0m")


# Before 1.10.1 a streamed reply was archived twice: as it began, and again when it was finished. The
# unfinished copy is left out when reading (nothing is deleted).
_NOT_HALF = """NOT (body LIKE '%"streaming": true%' AND EXISTS (SELECT 1 FROM messages n
    WHERE n.channel = messages.channel AND n.id > messages.id AND n.id <= messages.id + 3 AND n.role = 'assistant'
    AND n.speaker IS messages.speaker AND n.body NOT LIKE '%"streaming": true%'
    AND (substr(n.content, 1, 12) = substr(messages.content, 1, 12) OR n.content LIKE '%[Interrupted by user]')))"""


def older(before_id: int, limit: int = 50, channel: Optional[str] = None) -> Dict:
    """{"history": [messages, oldest first], "has_more": bool}: the newest `limit` visible
    messages of `channel` (the open one by default) whose id is below `before_id`."""
    limit = max(1, min(int(limit), MAX_PAGE))
    if not enabled():
        return {"history": [], "has_more": False}
    with _lock:
        conn = _db()
        rows = conn.execute(
            f"SELECT id, body FROM messages WHERE channel = ? AND hidden = 0 AND id < ? AND {_NOT_HALF} "
            "ORDER BY id DESC LIMIT ?",
            (channel or _channel(), int(before_id), limit + 1)).fetchall()
    has_more = len(rows) > limit
    out: List[Dict] = []
    for rid, body in reversed(rows[:limit]):
        try:
            msg = json.loads(body)
        except Exception:
            continue
        msg[KEY] = rid
        out.append(msg)
    return {"history": out, "has_more": has_more}


def forget(channel: str) -> None:
    """Delete a chat's archived messages (the user deleted the chat, modules/chats.py)."""
    if not enabled():
        return
    with _lock:
        conn = _db()
        conn.execute("DELETE FROM messages WHERE channel = ?", (channel,))
        conn.commit()


def since(ts: float, limit: int = 400) -> List[Dict]:
    """Read only: the newest `limit` visible messages (any channel) archived at or after the
    epoch time `ts`, oldest first, each with its archive time as `ts`. For the memory sleep
    cycle (modules/memory_consolidation.py). Empty when the archive is off."""
    limit = max(1, min(int(limit), 2000))
    if not enabled():
        return []
    with _lock:
        conn = _db()
        rows = conn.execute(
            f"SELECT id, ts, body FROM messages WHERE hidden = 0 AND ts >= ? AND {_NOT_HALF} ORDER BY id DESC LIMIT ?",
            (float(ts), limit)).fetchall()
    out: List[Dict] = []
    for rid, t, body in reversed(rows):
        try:
            msg = json.loads(body)
        except Exception:
            continue
        msg[KEY] = rid
        msg["ts"] = t
        out.append(msg)
    return out
