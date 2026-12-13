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
changes; `pet_get` answers {spot, enabled, panel?, window?}. A failed terminal
command (`terminal_failed`, from the Event API) pushes `pet_react`; when that
program then succeeds (`terminal_recovered`) she cheers. The window title
is read only while the context watcher is on and never leaves this module:
only the spot name and the rectangles are sent. LUMI_PET=0 turns the pet off; so does the Floating Lumi switch (set_enabled,
`pet_set` from Island Home, `desktop_pet` in web Settings > General).
"""

from __future__ import annotations

import json
import os
import re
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


SETTINGS_PATH = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))),
                             "data", "tasks", "pet_settings.json")
_settings_lock = threading.Lock()
_push_ref: dict = {"push": None, "place": None}


def env_allows() -> bool:
    return os.environ.get("LUMI_PET", "1").strip() not in ("0", "false", "off", "no")


def turned_on() -> bool:
    """The Floating Lumi switch (web Settings and Island Home), saved in pet_settings.json."""
    try:
        with open(SETTINGS_PATH, encoding="utf-8") as f:
            return json.load(f).get("enabled", True) is not False
    except (OSError, ValueError, AttributeError):
        return True


def enabled() -> bool:
    return env_allows() and turned_on()


def set_enabled(on) -> dict:
    """Flip the Floating Lumi switch and tell every island at once."""
    if not isinstance(on, bool):
        raise ValueError("enabled must be true or false")
    with _settings_lock:
        os.makedirs(os.path.dirname(SETTINGS_PATH), exist_ok=True)
        tmp = SETTINGS_PATH + ".tmp"
        with open(tmp, "w", encoding="utf-8") as f:
            json.dump({"enabled": on}, f)
        os.replace(tmp, SETTINGS_PATH)
    push = _push_ref["push"]
    if push is not None:
        push({"type": "pet_place", **(_push_ref["place"] or {"spot": "corner"}), "enabled": enabled()})
    return {"enabled": on, "active": enabled()}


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


# ── reacting to a failed terminal command ─────────────────────────
# scripts/lumi_terminal_hook.ps1 (your PowerShell prompt) posts the exit code
# and the program's name to the Event API (POST /terminal); nothing else of
# the command line. She reacts on the pet: a look, a little shake and a line
# that gets drier the more failures in a row.

STREAK_WINDOW_S = 180      # failures closer together than this count as a streak
REACT_GAP_S = 3.0          # at most one reaction this often (a script failing in a loop)
# Ctrl+C and other "you stopped it" codes aren't failures worth a reaction.
STOPPED_CODES = frozenset({130, -1073741510, 3221225786})
_PROGRAM_RE = re.compile(r"[^\w.+-]")

RECOVER_WINDOW_S = 30 * 60  # she cheers for a program that failed at most this long ago
_react = {"push": None, "last": 0.0, "shown": 0.0, "streak": 0, "failed": {}}


def clean_program(program) -> str:
    """The program's bare name: no path, no quotes, at most 32 safe characters."""
    p = str(program or "").strip().strip("&.").strip().strip("'\"")
    p = re.split(r"[\\/]", p)[-1]
    return _PROGRAM_RE.sub("", p)[:32]


def speaker(who: str, done: bool = False) -> bool:
    """Who is talking ("lumi" or "shadow"), or who just finished (done): pushes pet_speaker so in
    Duo the pet shows whoever is speaking, then the other sister once she's done. False if
    nothing was sent (no Island, or Floating Lumi off)."""
    push = _react.get("push")
    if push is None or who not in ("lumi", "shadow") or not enabled():
        return False
    push({"type": "pet_speaker", "speaker": who, "done": bool(done)})
    return True


def terminal_failed(exit_code, program, now: Optional[float] = None) -> dict:
    """A command failed in your terminal: count the streak and push pet_react."""
    now = time.time() if now is None else now
    if exit_code is not None:
        if isinstance(exit_code, bool) or not isinstance(exit_code, int) or abs(exit_code) > 2 ** 32:
            raise ValueError("exit must be a whole number or null")
        if exit_code in STOPPED_CODES:
            return {"reacted": False, "reason": "stopped"}
    st = _react
    st["streak"] = st["streak"] + 1 if now - st["last"] < STREAK_WINDOW_S else 1
    st["last"] = now
    prog = clean_program(program)
    failed = st.setdefault("failed", {})
    if prog:
        _, tries = failed.get(prog, (0.0, 0))
        failed[prog] = (now, tries + 1)
        if len(failed) > 20:                       # keep only the most recent few
            for old in sorted(failed, key=lambda k: failed[k][0])[:-20]:
                failed.pop(old, None)
    msg = {"type": "pet_react", "kind": "command_failed", "exit": exit_code,
           "program": prog, "streak": st["streak"]}
    if st["push"] is None or not enabled() or now - st["shown"] < REACT_GAP_S:
        return {"reacted": False, "streak": st["streak"]}
    st["shown"] = now
    st["push"](msg)
    return {"reacted": True, "streak": st["streak"]}


def terminal_recovered(program, now: Optional[float] = None) -> dict:
    """A program that failed lately just succeeded: push a cheer (pet_react, recovered)."""
    now = time.time() if now is None else now
    st = _react
    prog = clean_program(program)
    when, tries = st.setdefault("failed", {}).pop(prog, (0.0, 0)) if prog else (0.0, 0)
    if not tries or now - when > RECOVER_WINDOW_S:
        return {"reacted": False, "reason": "no recent failure"}
    st["streak"] = 0
    if st["push"] is None or not enabled():
        return {"reacted": False}
    st["shown"] = now
    st["push"]({"type": "pet_react", "kind": "recovered", "program": prog, "tries": tries})
    return {"reacted": True, "tries": tries}


def _is_remote(ws) -> bool:
    try:
        from modules import hitl_server
        return ws in getattr(hitl_server._server, "_remote_clients", ())
    except Exception:
        return False


def install(signals, reg, send, push, start: bool = True) -> None:
    """Register pet_get and, with `start`, the poller that pushes pet_place."""
    state = {"place": {"spot": "corner"}}
    _react["push"] = push
    _push_ref["push"] = push
    _push_ref["place"] = state["place"]

    async def pet_get(ws, data):
        await send(ws, {"type": "pet_place", "id": data.get("id"),
                        **state["place"], "enabled": enabled()})

    async def pet_set(ws, data):
        # The switch on Island Home. Only this PC's island: a remote one (another
        # device over Tailscale) can't turn the desktop pet on or off here.
        reply = {"type": "pet_set", "id": data.get("id")}
        if _is_remote(ws):
            await send(ws, {**reply, "error": "Only Lumi Island on this PC can change this."})
            return
        try:
            await send(ws, {**reply, **set_enabled(data.get("enabled"))})
        except ValueError as e:
            await send(ws, {**reply, "error": str(e)})

    reg("pet_get", pet_get)
    reg("pet_set", pet_set)
    if not (start and env_allows()):
        return

    def poll():
        while not getattr(signals, "terminate", False):
            try:
                if turned_on():                       # switched off: no title or layout reads
                    place = current_place(signals)
                    if place != state["place"]:
                        state["place"] = place
                        _push_ref["place"] = place
                        push({"type": "pet_place", **place, "enabled": True})
            except Exception:
                pass
            time.sleep(POLL_S)

    threading.Thread(target=poll, name="desktop-pet", daemon=True).start()
