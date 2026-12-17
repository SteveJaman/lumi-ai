"""
Other apps' notifications in Lumi's feed (after Cove's NotificationMirror). Off unless
LUMI_MIRROR_NOTIFICATIONS=1, because it reads every app's notifications.

Windows keeps notifications in %LOCALAPPDATA%\\Microsoft\\Windows\\Notifications\\wpndatabase.db.
Lumi copies that file to a temporary folder and reads the copy (read only, never the live
file), every 10 s when it changed. The last 20 stay in memory only: never saved, never sent to
the phone. Like Cove's, it reads a private Windows database and may need an update after a big
Windows update; if it breaks, everything else keeps working.
"""

from __future__ import annotations

import os
import re
import shutil
import sqlite3
import tempfile
import threading
import time
from typing import Dict, List, Optional
from xml.etree import ElementTree

POLL_S = 10
KEEP = 20
SKIP_APPS = ("lumi", "windows.systemtoast", "windows.defender")


def enabled() -> bool:
    return os.environ.get("LUMI_MIRROR_NOTIFICATIONS", "").strip().lower() in ("1", "true", "yes", "on")


def db_dir() -> str:
    return os.path.join(os.environ.get("LOCALAPPDATA", ""), "Microsoft", "Windows", "Notifications")


def app_name(primary_id: str) -> str:
    """'Claude_pzs8sxrjxfjjc!Claude' -> 'Claude'; 'com.squirrel.Discord.Discord' -> 'Discord'."""
    p = str(primary_id or "")
    if "!" in p:
        p = p.split("!")[-1]
    if "\\" in p:
        p = os.path.splitext(p.split("\\")[-1])[0]
    parts = [x for x in re.split(r"[._]", p) if x]
    if not parts:
        return "App"
    name = re.sub(r"Toast-[0-9A-Fa-f]+$", "", parts[-1]) or parts[-1]     # FirefoxToast-30804... -> Firefox
    return name[:1].upper() + name[1:]


def parse_payload(payload) -> Optional[Dict[str, str]]:
    """Title and body of a toast's XML, or None when it has no text."""
    if isinstance(payload, bytes):
        payload = payload.decode("utf-8", "replace")
    try:
        root = ElementTree.fromstring(str(payload or ""))
    except ElementTree.ParseError:
        return None
    texts = [" ".join((t.text or "").split()) for t in root.iter("text")]
    texts = [t for t in texts if t]
    if not texts:
        return None
    return {"title": texts[0][:120], "body": " · ".join(texts[1:])[:300]}


def filetime_to_unix(ft: int) -> float:
    return (int(ft) - 116444736000000000) / 10_000_000


def read_new(since_ft: int, folder: Optional[str] = None) -> List[dict]:
    """Toasts that arrived after since_ft (FILETIME), oldest first, from a copy of the database."""
    folder = folder or db_dir()
    tmp = tempfile.mkdtemp(prefix="lumi-wpn-")
    try:
        for name in ("wpndatabase.db", "wpndatabase.db-wal", "wpndatabase.db-shm"):
            src = os.path.join(folder, name)
            if os.path.exists(src):
                shutil.copy2(src, tmp)
        con = sqlite3.connect(f"file:{os.path.join(tmp, 'wpndatabase.db')}?mode=ro", uri=True)
        try:
            rows = con.execute(
                "SELECT n.Id, h.PrimaryId, n.ArrivalTime, n.Payload FROM Notification n "
                "JOIN NotificationHandler h ON h.RecordId = n.HandlerId "
                "WHERE n.Type = 'toast' AND n.ArrivalTime > ? ORDER BY n.ArrivalTime", (int(since_ft),)).fetchall()
        finally:
            con.close()
    finally:
        shutil.rmtree(tmp, ignore_errors=True)
    out = []
    for nid, pid, arrival, payload in rows:
        app = app_name(pid)
        if any(s in str(pid).lower() for s in SKIP_APPS):
            continue
        text = parse_payload(payload)
        if text:
            out.append({"id": int(nid), "app": app, "time": filetime_to_unix(arrival), "ft": int(arrival), **text})
    return out


_lock = threading.Lock()
_items: List[dict] = []
_cursor = {"ft": None, "mtime": None}


def poll(folder: Optional[str] = None) -> int:
    """Read new toasts into memory. The first poll only sets the starting point."""
    folder = folder or db_dir()
    try:
        mtime = max(os.path.getmtime(os.path.join(folder, n)) for n in ("wpndatabase.db", "wpndatabase.db-wal")
                    if os.path.exists(os.path.join(folder, n)))
    except ValueError:
        return 0
    if mtime == _cursor["mtime"]:
        return 0
    _cursor["mtime"] = mtime
    if _cursor["ft"] is None:
        rows = read_new(0, folder)
        _cursor["ft"] = max((r["ft"] for r in rows), default=0)
        return 0
    rows = read_new(_cursor["ft"], folder)
    if rows:
        _cursor["ft"] = rows[-1]["ft"]
        with _lock:
            for r in rows:
                _items.insert(0, {k: r[k] for k in ("app", "title", "body", "time")})
            del _items[KEEP:]
    return len(rows)


def snapshot_extra() -> Optional[List[dict]]:
    if not enabled():
        return None
    with _lock:
        return list(_items[:10])


class Monitor(threading.Thread):
    def __init__(self):
        super().__init__(name="notification-mirror", daemon=True)

    def run(self):
        while True:
            try:
                if poll():
                    from modules import activity_feed
                    activity_feed.touch()
            except Exception:
                pass
            time.sleep(POLL_S)


_monitor: Optional[Monitor] = None


def install() -> None:
    global _monitor
    import lumi_platform
    if enabled() and not lumi_platform.feature_available("notification_mirror"):
        print(f"[notifications] {lumi_platform.unavailable_reason('notification_mirror')}.")
        return
    if enabled() and _monitor is None:
        _monitor = Monitor()
        _monitor.start()


def reset_for_tests() -> None:
    with _lock:
        _items.clear()
    _cursor.update(ft=None, mtime=None)
