"""
Where the desktop pet (Lumi Island's floating Lumi, island/src/pet.html) sits.

    spot_for(title, watcher_on=, chatting=) -> "chat" | "coding" | "corner"

    chat    centre-bottom: you sent her something in the last CHAT_WINDOW_S,
            or she is thinking or speaking
    coding  top-right: the context watcher is on (Settings, CONTEXT_WATCHER) and a
            code editor is the window in front, so she doesn't cover the terminal
    corner  bottom-right, the rest of the time

The Island bridge polls this every POLL_S and pushes `pet_place {spot}` when it
changes; `pet_get` answers {spot, enabled}. The window title is read only while
the context watcher is on and never leaves this module: only the spot name is
sent. LUMI_PET=0 turns the pet off.
"""

from __future__ import annotations

import os
import threading
import time
from typing import Callable, Optional

SPOTS = ("corner", "coding", "chat")
CHAT_WINDOW_S = 45
POLL_S = 1.5

# Editors, matched on the app name at the end of the title
# ("main.py - Lumi-master - Visual Studio Code", "notes.md - Cursor").
EDITORS = ("visual studio code", "cursor", "pycharm", "intellij idea", "webstorm",
           "android studio", "sublime text", "zed", "neovim", "vim", "visual studio",
           "windsurf", "rider", "clion", "goland")


def enabled() -> bool:
    return os.environ.get("LUMI_PET", "1").strip() not in ("0", "false", "off", "no")


def is_code_editor(title: str) -> bool:
    """True when the title is an editor's window (the app name is its last part)."""
    t = str(title or "").strip().lower()
    if not t:
        return False
    for sep in (" - ", " — ", " – "):
        if sep in t:
            t = t.rsplit(sep, 1)[1]
            break
    t = t.strip().lstrip("●•* ").strip()
    return t in EDITORS


def chatting(signals, now: Optional[float] = None) -> bool:
    now = time.time() if now is None else now
    if getattr(signals, "AI_thinking", False) or getattr(signals, "AI_speaking", False):
        return True
    last = getattr(signals, "last_message_time", 0) or 0
    return last > 0 and 0 <= now - last < CHAT_WINDOW_S


def watcher_on() -> bool:
    try:
        import constants
        return bool(getattr(constants, "CONTEXT_WATCHER", False))
    except Exception:
        return False


def spot_for(title: str, *, watcher_on: bool, chatting: bool) -> str:
    if chatting:
        return "chat"
    if watcher_on and is_code_editor(title):
        return "coding"
    return "corner"


def current_spot(signals, title_fn: Optional[Callable[[], str]] = None,
                 watcher: Optional[bool] = None, now: Optional[float] = None) -> str:
    on = watcher_on() if watcher is None else watcher
    title = ""
    if on:  # read the title only when the user has allowed it
        if title_fn is None:
            from modules.context_watcher import foreground_title as title_fn
        title = title_fn()
    return spot_for(title, watcher_on=on, chatting=chatting(signals, now))


def install(signals, reg, send, push, start: bool = True) -> None:
    """Register pet_get and, with `start`, the poller that pushes pet_place."""
    state = {"spot": "corner"}

    async def pet_get(ws, data):
        await send(ws, {"type": "pet_place", "id": data.get("id"),
                        "spot": state["spot"], "enabled": enabled()})

    reg("pet_get", pet_get)
    if not (start and enabled()):
        return

    def poll():
        while not getattr(signals, "terminate", False):
            try:
                spot = current_spot(signals)
                if spot != state["spot"]:
                    state["spot"] = spot
                    push({"type": "pet_place", "spot": spot, "enabled": True})
            except Exception:
                pass
            time.sleep(POLL_S)

    threading.Thread(target=poll, name="desktop-pet", daemon=True).start()
