"""
Where the desktop pet (Lumi Island's floating Lumi, island/src/pet.html) sits.

    spot_for(title, watcher_on=, chatting=) -> "chat" | "coding" | "corner"
    current_place(signals) -> {"spot", "panel"?, "window"?}

    chat      centre-bottom: you sent her something in the last CHAT_WINDOW_S,
              or she is thinking or speaking
    terminal  beside VS Code's (or Cursor's) terminal: the context watcher is on,
              the editor is in front and its panel is showing the Terminal tab.
              Carries the panel's and the window's rectangles (physical px,
              modules/editor_layout.py); the island puts her just outside the
              window next to the panel, or inside the panel's right end when
              the window fills the screen
    coding    top-right: the context watcher is on and a code editor is in
              front (any other editor, or no terminal showing)
    corner    bottom-right, the rest of the time

The Island bridge polls this every POLL_S and pushes `pet_place` when it
changes; `pet_get` answers {spot, enabled, panel?, window?}. The window title
is read only while the context watcher is on and never leaves this module:
only the spot name and the rectangles are sent. LUMI_PET=0 turns the pet off.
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


# Editors built on VS Code's workbench: their terminal can be found (editor_layout).
WORKBENCH_EDITORS = ("visual studio code", "cursor", "windsurf")


def enabled() -> bool:
    return os.environ.get("LUMI_PET", "1").strip() not in ("0", "false", "off", "no")


def editor_app(title: str) -> str:
    """The app name at the end of the title, lower case ("" when there's no title)."""
    t = str(title or "").strip().lower()
    for sep in (" - ", " — ", " – "):
        if sep in t:
            t = t.rsplit(sep, 1)[1]
            break
    return t.strip().lstrip("●•* ").strip()


def is_code_editor(title: str) -> bool:
    """True when the title is an editor's window (the app name is its last part)."""
    return editor_app(title) in EDITORS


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


def current_place(signals, title_fn: Optional[Callable[[], str]] = None,
                  watcher: Optional[bool] = None, now: Optional[float] = None,
                  layout_fn: Optional[Callable[[], Optional[dict]]] = None) -> dict:
    """current_spot, plus the terminal's place while a VS Code-style editor shows it."""
    on = watcher_on() if watcher is None else watcher
    title = ""
    if on:
        if title_fn is None:
            from modules.context_watcher import foreground_title as title_fn
        title = title_fn()
    spot = spot_for(title, watcher_on=on, chatting=chatting(signals, now))
    if spot == "coding" and editor_app(title) in WORKBENCH_EDITORS:
        if layout_fn is None:
            from modules import editor_layout

            def layout_fn():
                return editor_layout.terminal_place(editor_layout.foreground_hwnd())
        place = layout_fn()
        if place:
            return {"spot": "terminal", "panel": place["panel"], "window": place["window"]}
    return {"spot": spot}


def install(signals, reg, send, push, start: bool = True) -> None:
    """Register pet_get and, with `start`, the poller that pushes pet_place."""
    state = {"place": {"spot": "corner"}}

    async def pet_get(ws, data):
        await send(ws, {"type": "pet_place", "id": data.get("id"),
                        **state["place"], "enabled": enabled()})

    reg("pet_get", pet_get)
    if not (start and enabled()):
        return

    def poll():
        while not getattr(signals, "terminate", False):
            try:
                place = current_place(signals)
                if place != state["place"]:
                    state["place"] = place
                    push({"type": "pet_place", **place, "enabled": True})
            except Exception:
                pass
            time.sleep(POLL_S)

    threading.Thread(target=poll, name="desktop-pet", daemon=True).start()
