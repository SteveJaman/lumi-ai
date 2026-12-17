"""
The shelf (after Cove's ShelfStore, ClipboardMonitor, FileBrowser and FileConverter).

  * File shelf: drop files on the dashboard to keep them handy (data/tasks/shelf/, up to 50 MB a
    file, 40 files); download or delete them there.
  * Convert: images -> one PDF, images -> PNG / JPG / WEBP, and PDF -> PNG pages when PyMuPDF
    is installed. Results land on the shelf; originals are never changed.
  * Find files: search file names in your Desktop, Documents, Downloads, Pictures, Videos and
    Music, then keep a result on the shelf or open it with its usual app (never programs or
    scripts).
  * Clipboard (off unless LUMI_CLIPBOARD_SHELF=1): the last 20 texts you copied, in memory only
    (never saved), to copy again. Text that looks like a password, key or token is skipped.
"""

from __future__ import annotations

import os
import re
import shutil
import threading
import time
import uuid
from typing import Dict, List, Optional

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SHELF_DIR = os.path.join(ROOT, "data", "tasks", "shelf")
MAX_FILE = 50 * 1024 * 1024
MAX_FILES = 40
IMAGE_EXT = {".png", ".jpg", ".jpeg", ".webp", ".bmp", ".gif", ".tif", ".tiff"}
NEVER_OPEN = {".exe", ".bat", ".cmd", ".com", ".ps1", ".psm1", ".vbs", ".vbe", ".js", ".jse", ".wsf", ".wsh",
              ".msi", ".msp", ".lnk", ".scr", ".pif", ".reg", ".hta", ".cpl", ".jar", ".appref-ms", ".url"}
_SAFE_NAME = re.compile(r"[^A-Za-z0-9 ._()\-]+")


class ShelfError(ValueError):
    pass


# ── file shelf ───────────────────────────────────────────────────────

def safe_name(name: str) -> str:
    base = os.path.basename(str(name or "").replace("\\", "/"))
    base = _SAFE_NAME.sub("_", base).strip(" .")[:120]
    return base or "file"


def _unique(name: str) -> str:
    os.makedirs(SHELF_DIR, exist_ok=True)
    stem, ext = os.path.splitext(safe_name(name))
    cand, n = stem + ext, 1
    while os.path.exists(os.path.join(SHELF_DIR, cand)):
        n += 1
        cand = f"{stem} ({n}){ext}"
    return cand


def path_for(name: str) -> Optional[str]:
    """The shelf file's path, only for a plain name that is on the shelf."""
    n = str(name or "")
    if not n or n != os.path.basename(n) or n.startswith("."):
        return None
    p = os.path.join(SHELF_DIR, n)
    return p if os.path.isfile(p) else None


def list_items() -> List[dict]:
    try:
        names = os.listdir(SHELF_DIR)
    except OSError:
        return []
    out = []
    for n in names:
        p = os.path.join(SHELF_DIR, n)
        if os.path.isfile(p) and not n.endswith(".part"):
            st = os.stat(p)
            out.append({"name": n, "size": st.st_size, "time": st.st_mtime,
                        "kind": "image" if os.path.splitext(n)[1].lower() in IMAGE_EXT else
                        ("pdf" if n.lower().endswith(".pdf") else "file")})
    out.sort(key=lambda x: x["time"], reverse=True)
    return out


def _room() -> None:
    if len(list_items()) >= MAX_FILES:
        raise ShelfError(f"The shelf holds {MAX_FILES} files; delete some first.")


def save_stream(name: str, chunks) -> dict:
    """Write an upload (an iterable of bytes) to the shelf, refusing anything over 50 MB."""
    _room()
    final = _unique(name)
    tmp = os.path.join(SHELF_DIR, final + ".part")
    size = 0
    try:
        with open(tmp, "wb") as f:
            for chunk in chunks:
                size += len(chunk)
                if size > MAX_FILE:
                    raise ShelfError("Files on the shelf are up to 50 MB.")
                f.write(chunk)
        os.replace(tmp, os.path.join(SHELF_DIR, final))
    finally:
        if os.path.exists(tmp):
            os.remove(tmp)
    return next(i for i in list_items() if i["name"] == final)


def keep(path: str) -> dict:
    """Copy a file (a search result) onto the shelf."""
    p = os.path.abspath(str(path or ""))
    if not _under_roots(p) or not os.path.isfile(p):
        raise ShelfError("Only files from your own folders can go on the shelf.")
    if os.path.getsize(p) > MAX_FILE:
        raise ShelfError("Files on the shelf are up to 50 MB.")
    _room()
    final = _unique(os.path.basename(p))
    shutil.copy2(p, os.path.join(SHELF_DIR, final))
    return next(i for i in list_items() if i["name"] == final)


def delete(name: str) -> bool:
    p = path_for(name)
    if not p:
        return False
    os.remove(p)
    return True


# ── convert ──────────────────────────────────────────────────────────

TARGETS = ("pdf", "png", "jpg", "webp", "pages")


def convert(names: List[str], to: str) -> List[str]:
    """Convert shelf files; returns the new shelf names."""
    to = str(to or "").lower()
    if to not in TARGETS:
        raise ShelfError(f"Convert to one of: {', '.join(TARGETS)}.")
    paths = [path_for(n) for n in names or []]
    if not paths or not all(paths):
        raise ShelfError("Pick files that are on the shelf.")
    from PIL import Image
    out: List[str] = []
    if to == "pdf":
        imgs = []
        for p in paths:
            if os.path.splitext(p)[1].lower() not in IMAGE_EXT:
                raise ShelfError(f"{os.path.basename(p)} isn't an image.")
            im = Image.open(p)
            imgs.append(im.convert("RGB"))
        name = _unique(os.path.splitext(os.path.basename(paths[0]))[0] + (" and more" if len(paths) > 1 else "") + ".pdf")
        imgs[0].save(os.path.join(SHELF_DIR, name), save_all=True, append_images=imgs[1:])
        return [name]
    if to == "pages":
        try:
            import fitz  # PyMuPDF
        except ImportError:
            raise ShelfError("PDF to images needs PyMuPDF (pip install pymupdf in the lumi env).")
        for p in paths:
            if not p.lower().endswith(".pdf"):
                raise ShelfError(f"{os.path.basename(p)} isn't a PDF.")
            with fitz.open(p) as doc:
                for i, page in enumerate(doc):
                    if i >= 50:
                        break
                    name = _unique(f"{os.path.splitext(os.path.basename(p))[0]} p{i + 1}.png")
                    page.get_pixmap(dpi=150).save(os.path.join(SHELF_DIR, name))
                    out.append(name)
        return out
    fmt = {"png": "PNG", "jpg": "JPEG", "webp": "WEBP"}[to]
    for p in paths:
        if os.path.splitext(p)[1].lower() not in IMAGE_EXT:
            raise ShelfError(f"{os.path.basename(p)} isn't an image.")
        im = Image.open(p)
        if fmt == "JPEG":
            im = im.convert("RGB")
        name = _unique(os.path.splitext(os.path.basename(p))[0] + "." + to)
        im.save(os.path.join(SHELF_DIR, name), fmt)
        out.append(name)
    return out


# ── find files ───────────────────────────────────────────────────────

def search_roots() -> List[str]:
    home = os.path.expanduser("~")
    roots = []
    for sub in ("Desktop", "Documents", "Downloads", "Pictures", "Videos", "Music"):
        for base in (home, os.path.join(home, "OneDrive")):
            p = os.path.join(base, sub)
            if os.path.isdir(p) and p not in roots:
                roots.append(p)
    return roots


def _under_roots(path: str, roots: Optional[List[str]] = None) -> bool:
    p = os.path.normcase(os.path.abspath(path))
    for r in roots or search_roots():
        r = os.path.normcase(os.path.abspath(r))
        if p == r or p.startswith(r + os.sep):
            return True
    return False


def find(query: str, roots: Optional[List[str]] = None, limit: int = 40, max_dirs: int = 6000) -> List[dict]:
    """Files whose name contains every word of the query, newest first."""
    words = [w for w in str(query or "").lower().split() if w][:6]
    if not words:
        return []
    hits, dirs = [], 0
    stack = list(roots or search_roots())
    while stack and dirs < max_dirs:
        d = stack.pop()
        dirs += 1
        try:
            with os.scandir(d) as it:
                for e in it:
                    if e.name.startswith((".", "$")) or e.name in ("node_modules", "__pycache__", "AppData"):
                        continue
                    if e.is_dir(follow_symlinks=False):
                        stack.append(e.path)
                    elif all(w in e.name.lower() for w in words):
                        try:
                            st = e.stat()
                        except OSError:
                            continue
                        hits.append({"path": e.path, "name": e.name, "folder": os.path.dirname(e.path),
                                     "size": st.st_size, "time": st.st_mtime})
        except OSError:
            continue
    hits.sort(key=lambda h: h["time"], reverse=True)
    return hits[:limit]


def open_file(path: str) -> None:
    """Open a found file with its usual app. Programs and scripts are refused."""
    p = os.path.abspath(str(path or ""))
    if not _under_roots(p) or not os.path.isfile(p):
        raise ShelfError("Only files in your own folders can be opened from here.")
    if os.path.splitext(p)[1].lower() in NEVER_OPEN:
        raise ShelfError("Lumi doesn't open programs or scripts from the dashboard.")
    os.startfile(p)  # type: ignore[attr-defined]


# ── clipboard ────────────────────────────────────────────────────────

CLIP_KEEP = 20
CLIP_MAX = 10_000
_SECRET = [re.compile(p) for p in (
    r"^(sk|pk|rk)[-_][A-Za-z0-9_-]{16,}$", r"^gh[pousr]_[A-Za-z0-9]{20,}$", r"^github_pat_\w{20,}$",
    r"^xox[abprs]-[A-Za-z0-9-]{10,}$", r"^AKIA[0-9A-Z]{16}$", r"^eyJ[\w-]+\.[\w-]+\.[\w-]+$",
    r"^AIza[0-9A-Za-z_-]{30,}$", r"-----BEGIN [A-Z ]*PRIVATE KEY-----")]


def clipboard_enabled() -> bool:
    return os.environ.get("LUMI_CLIPBOARD_SHELF", "").strip().lower() in ("1", "true", "yes", "on")


def looks_secret(text: str) -> bool:
    t = text.strip()
    if any(p.search(t) for p in _SECRET):
        return True
    if " " not in t and 12 <= len(t) <= 128:
        classes = sum(bool(re.search(p, t)) for p in (r"[a-z]", r"[A-Z]", r"\d", r"[^A-Za-z0-9]"))
        if classes >= 3 and not re.match(r"^(https?://|[A-Za-z]:\\|/)", t):
            return True          # a single dense token: probably a password or key
    return False


_clip_lock = threading.Lock()
_clips: List[dict] = []


def add_clip(text: str) -> bool:
    t = str(text or "")
    if not t.strip() or len(t) > CLIP_MAX or looks_secret(t):
        return False
    with _clip_lock:
        for c in list(_clips):
            if c["text"] == t:
                _clips.remove(c)
        _clips.insert(0, {"id": uuid.uuid4().hex[:8], "text": t, "time": time.time()})
        del _clips[CLIP_KEEP:]
    return True


def clips() -> List[dict]:
    with _clip_lock:
        return [{"id": c["id"], "preview": " ".join(c["text"].split())[:140], "time": c["time"]} for c in _clips]


def clip_text(cid: str) -> Optional[str]:
    with _clip_lock:
        return next((c["text"] for c in _clips if c["id"] == cid), None)


def clear_clips() -> None:
    with _clip_lock:
        _clips.clear()


def _read_clipboard_text() -> Optional[str]:
    import ctypes
    from ctypes import wintypes
    user32, kernel32 = ctypes.windll.user32, ctypes.windll.kernel32
    user32.GetClipboardData.restype = wintypes.HANDLE
    kernel32.GlobalLock.restype = ctypes.c_void_p
    kernel32.GlobalLock.argtypes = [wintypes.HANDLE]
    kernel32.GlobalUnlock.argtypes = [wintypes.HANDLE]
    if not user32.OpenClipboard(None):
        return None
    try:
        h = user32.GetClipboardData(13)          # CF_UNICODETEXT
        if not h:
            return None
        ptr = kernel32.GlobalLock(h)
        if not ptr:
            return None
        try:
            return ctypes.wstring_at(ptr)
        finally:
            kernel32.GlobalUnlock(h)
    finally:
        user32.CloseClipboard()


class ClipboardWatcher(threading.Thread):
    """Checks the clipboard's change counter once a second; reads text only when it changed."""

    def __init__(self):
        super().__init__(name="clipboard-shelf", daemon=True)

    def run(self):
        import ctypes
        seq = ctypes.windll.user32.GetClipboardSequenceNumber
        last = seq()
        while True:
            time.sleep(1)
            now = seq()
            if now == last:
                continue
            last = now
            try:
                text = _read_clipboard_text()
                if text and add_clip(text):
                    from modules import activity_feed
                    activity_feed.touch()
            except Exception:
                pass


_watcher: Optional[ClipboardWatcher] = None


def install() -> None:
    global _watcher
    import lumi_platform
    if clipboard_enabled() and not lumi_platform.feature_available("clipboard_history"):
        print(f"[shelf] {lumi_platform.unavailable_reason('clipboard_history')}.")
        return
    if clipboard_enabled() and _watcher is None:
        _watcher = ClipboardWatcher()
        _watcher.start()


def snapshot_extra() -> Dict[str, object]:
    return {"files": list_items()[:20], "clips": clips() if clipboard_enabled() else None}
