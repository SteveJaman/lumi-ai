"""
Screenshot Shelf: new screen captures land on the dashboard, one click from Lumi.

Watches the Windows screenshot folder (Pictures\\Screenshots, found through the Pictures known
folder, so a OneDrive-moved Pictures works; LUMI_SCREENSHOT_DIR overrides it) by polling every
few seconds. New captures are copied into data/tasks/screenshots/ (Lumi never edits or deletes
the originals); the store keeps the newest KEEP and the dashboard shows the newest 10.
"""

from __future__ import annotations

import os
import re
import shutil
import threading
import time
from typing import Callable, List, Optional

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
STORE = os.path.join(ROOT, "data", "tasks", "screenshots")
EXTS = (".png", ".jpg", ".jpeg", ".webp", ".bmp")
KEEP = 50
SHOW = 10
PER_SCAN = 10          # on first run an old folder may hold hundreds: take only the newest
POLL_S = 4.0
_NAME_RE = re.compile(r"^[\w.\- ()]+$")


def pictures_dir() -> str:
    """The user's Pictures folder (the known folder, wherever OneDrive moved it)."""
    try:
        import ctypes
        from ctypes import wintypes
        import uuid
        guid = uuid.UUID("{33E28130-4E1E-4676-835A-98395C3BC3BB}")      # FOLDERID_Pictures

        class GUID(ctypes.Structure):
            _fields_ = [("d1", wintypes.DWORD), ("d2", wintypes.WORD), ("d3", wintypes.WORD),
                        ("d4", ctypes.c_ubyte * 8)]
        g = GUID(guid.fields[0], guid.fields[1], guid.fields[2],
                 (ctypes.c_ubyte * 8).from_buffer_copy(guid.bytes[8:]))
        out = ctypes.c_wchar_p()
        if ctypes.windll.shell32.SHGetKnownFolderPath(ctypes.byref(g), 0, None, ctypes.byref(out)) == 0:
            path = out.value
            ctypes.windll.ole32.CoTaskMemFree(out)
            if path:
                return path
    except Exception:
        pass
    return os.path.join(os.path.expanduser("~"), "Pictures")


def source_dir() -> str:
    override = os.environ.get("LUMI_SCREENSHOT_DIR", "").strip().strip('"')
    return override or os.path.join(pictures_dir(), "Screenshots")


def _images(folder: str) -> List[os.DirEntry]:
    try:
        return [e for e in os.scandir(folder) if e.is_file() and e.name.lower().endswith(EXTS)]
    except OSError:
        return []


def stored_name(entry_name: str, mtime: float) -> str:
    base = re.sub(r"[^\w.\- ()]", "_", entry_name)[-120:]
    return f"{int(mtime)}_{base}"


def scan(src: Optional[str] = None, dst: str = STORE) -> List[str]:
    """Copy captures not on the shelf yet; returns the new stored names (newest first)."""
    src = src or source_dir()
    os.makedirs(dst, exist_ok=True)
    have = set(os.listdir(dst))
    fresh = []
    for e in sorted(_images(src), key=lambda e: e.stat().st_mtime, reverse=True)[:PER_SCAN]:
        name = stored_name(e.name, e.stat().st_mtime)
        if name in have:
            continue
        try:
            shutil.copy2(e.path, os.path.join(dst, name))
            fresh.append(name)
        except OSError:
            continue
    prune(dst)
    return fresh


def prune(dst: str = STORE, keep: int = KEEP) -> None:
    for e in sorted(_images(dst), key=lambda e: e.stat().st_mtime, reverse=True)[keep:]:
        try:
            os.remove(e.path)
        except OSError:
            pass


def list_recent(n: int = SHOW, dst: str = STORE) -> List[dict]:
    items = sorted(_images(dst), key=lambda e: e.stat().st_mtime, reverse=True)[:n]
    return [{"name": e.name, "time": e.stat().st_mtime, "size": e.stat().st_size} for e in items]


def path_for(name: str, dst: str = STORE) -> Optional[str]:
    """The stored file for a shelf name, or None for anything that isn't one (no paths)."""
    name = str(name or "")
    if not name or name != os.path.basename(name) or not _NAME_RE.match(name) or ".." in name:
        return None
    if not name.lower().endswith(EXTS):
        return None
    path = os.path.join(dst, name)
    return path if os.path.isfile(path) else None


class Watcher:
    """Polls the screenshot folder in a daemon thread; on_new(names) after each find."""

    def __init__(self, on_new: Callable[[List[str]], None] = lambda names: None,
                 src: Optional[str] = None, dst: str = STORE, poll_s: float = POLL_S):
        self.on_new, self.src, self.dst, self.poll_s = on_new, src, dst, poll_s
        self._stop = threading.Event()
        self._thread: Optional[threading.Thread] = None

    def start(self) -> None:
        if self._thread and self._thread.is_alive():
            return
        self._stop.clear()
        self._thread = threading.Thread(target=self._run, name="screenshot-shelf", daemon=True)
        self._thread.start()

    def stop(self) -> None:
        self._stop.set()

    def check_now(self) -> List[str]:
        fresh = scan(self.src, self.dst)
        if fresh:
            try:
                self.on_new(fresh)
            except Exception:
                pass
        return fresh

    def _run(self) -> None:
        while not self._stop.is_set():
            self.check_now()
            self._stop.wait(self.poll_s)


def ask_prompt(question: str = "") -> str:
    q = (question or "").strip()[:300]
    return q or "Here's a screenshot I just took. What's in it, and is there anything I should notice?"
