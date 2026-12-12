"""
Foreground window awareness (Phase 5). CPU only, no screenshots: it reads the title
of the window you're in (Win32 GetForegroundWindow + GetWindowTextW) and turns it
into a scene preset Lumi can use.

    foreground_title() -> str            the active window's title, sanitised and capped
    scene_for(title, hour, gaming) ->    "Gaming Mode" | "Focus Mode" | "Late Night Chill" | None

Off unless turned on in Settings, AI, "Notice which app you’re in" (CONTEXT_WATCHER in constants). Titles can
contain file names and private text, so they are cut to 120 characters, control
characters are removed, and nothing is stored: the title only feeds the preset.
"""

from __future__ import annotations

import re
import sys
from typing import Optional

MAX_TITLE = 120
_CONTROL = re.compile(r"[\x00-\x1f\x7f]")
FOCUS_WORDS = ("visual studio", "code", "pycharm", "intellij", "notepad", "word", "excel", "pdf", "docs")
LATE_HOURS = range(0, 5)


def sanitise(title: str) -> str:
    return _CONTROL.sub(" ", str(title or "")).strip()[:MAX_TITLE]


def foreground_title() -> str:
    if sys.platform != "win32":
        return ""
    try:
        import ctypes
        from ctypes import wintypes
        user32 = ctypes.windll.user32
        hwnd = user32.GetForegroundWindow()
        if not hwnd:
            return ""
        length = user32.GetWindowTextLengthW(hwnd)
        buf = ctypes.create_unicode_buffer(min(length, MAX_TITLE) + 1)
        user32.GetWindowTextW(hwnd, buf, len(buf))
        return sanitise(buf.value)
    except Exception:
        return ""


# Window titles are raw text ("Master Duel | Best Decks ... | Master Duel Meta — Mozilla
# Firefox"). Given to her as-is, she read them out word for word. describe_activity turns
# one into a short phrase she can mention in her own words.
_APPS = {
    "mozilla firefox": "Firefox", "firefox": "Firefox", "google chrome": "Chrome",
    "chrome": "Chrome", "microsoft edge": "Edge", "microsoft​ edge": "Edge",
    "opera": "Opera", "brave": "Brave", "visual studio code": "VS Code",
    "visual studio": "Visual Studio", "pycharm": "PyCharm", "discord": "Discord",
    "spotify": "Spotify", "steam": "Steam", "obs": "OBS", "notepad": "Notepad",
    "file explorer": "File Explorer", "word": "Word", "excel": "Excel",
    "powerpoint": "PowerPoint", "windows terminal": "the terminal", "terminal": "the terminal",
    "command prompt": "the terminal", "windows powershell": "the terminal",
    "youtube": "YouTube", "twitch": "Twitch",
}
_BROWSERS = {"Firefox", "Chrome", "Edge", "Opera", "Brave"}
_SEPARATORS = re.compile(r"\s+[—–|·•]\s+|\s+-\s+")
_TOPIC_WORDS = 6


def describe_activity(title: str) -> str:
    """A short phrase for what the window shows, for her prompt: never the raw title.
    "Master Duel | Best Decks | Master Duel Meta — Mozilla Firefox" -> "in Firefox, on a page
    about Master Duel"; "prompter.py - Lumi - Visual Studio Code" -> "in VS Code, on prompter.py"."""
    parts = [p.strip() for p in _SEPARATORS.split(sanitise(title)) if p.strip()]
    if not parts:
        return ""
    app = None
    for i in (len(parts) - 1, 0):
        name = _APPS.get(parts[i].lower().strip(" ​"))
        if name:
            app = name
            parts.pop(i)
            break
    # A page title often ends with the site's name again; the first part is the subject.
    topic = " ".join(parts[0].split()[:_TOPIC_WORDS]) if parts else ""
    topic = topic.strip(" .,:;!?\"'")
    if app and topic:
        return f"in {app}, on a page about {topic}" if app in _BROWSERS else f"in {app}, on {topic}"
    if app:
        return f"in {app}"
    return f"on something called {topic}" if topic else ""


_WORD = re.compile(r"[a-z0-9']+")
_RUN = 4


def leaks_title(text: str, title: str) -> bool:
    """True when text repeats the window title: a run of 4 of its words in a row, or its
    separators (" | ", "— Mozilla Firefox")."""
    title = sanitise(title)
    if not text or not title:
        return False
    low = text.lower()
    if " | " in text or re.search(r"[—–-]\s*(mozilla firefox|google chrome|microsoft edge)", low):
        return True
    words = _WORD.findall(title.lower())
    runs = {" ".join(words[i:i + _RUN]) for i in range(len(words) - _RUN + 1)}
    said = _WORD.findall(low)
    return any(" ".join(said[i:i + _RUN]) in runs for i in range(len(said) - _RUN + 1))


def scene_for(title: str, hour: int, gaming: bool = False) -> Optional[str]:
    if gaming:
        return "Gaming Mode"
    low = sanitise(title).lower()
    if hour in LATE_HOURS:
        return "Late Night Chill"
    if any(w in low for w in FOCUS_WORDS):
        return "Focus Mode"
    return None
