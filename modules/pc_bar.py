"""
The PC control bar: Ctrl+Alt+C from any app opens a small bar at the bottom of the screen. Type or say what
Lumi should do; she does it in any app that isn't blocked (modules/pc_control.py holds every rule), a ring
marks each spot before she clicks it, and the bar stays for the next task. The shortcut again, the Stop
button or Esc twice stops her. A task you say or type to her in the chat opens the same bar, already working
(begin; pc_control.spoken_task decides what is one).

Voice: the first thing said after the shortcut is the task (if your mic is on). After that only "stop", or a
sentence that starts with her name, is taken, so a video or someone in the room can't steer her; the rest goes
to the chat as usual. What is said is never an approval: those are clicks on Lumi Island or the web page.
LUMI_PC_CONTROL=0 turns it off with the rest of PC control.
"""

from __future__ import annotations

import json
import os
import queue
import re
import threading
import time
from typing import Any, Dict, List, Optional, Tuple

from constants import WORKSPACE_ROOT
from modules import pc_control as pc
from modules.module import Module

PREFS = os.path.join(WORKSPACE_ROOT, "data", "tasks", "pc_control.json")
IDLE_CLOSE_S = 180
BG, EDGE, TEXT, DIM, ACCENT, RED = "#14181f", "#2b3340", "#eef2f7", "#9aa7b8", "#2dd4bf", "#e5534b"
_CLEAR = "#010203"                               # the ring window's see-through colour
_NAME = re.compile(r"^\W*(?:(?:hey|ok|okay)\W+)?(?:lumi|loomi|lumie|lume|lux)\b\W*", re.I)
_STOP = re.compile(r"^\W*(?:(?:please|no)\W+)?(?:stop|cancel|abort|halt|hands off)(?:\W+(?:it|that|now|please|stop))*\W*$", re.I)


def heard(text: str, live: bool, first: bool) -> Tuple[str, str]:
    """What something said means: ("start"|"tell"|"stop", words), or ("", "") when it isn't for the bar."""
    text = " ".join(str(text or "").split())
    named = _NAME.match(text)
    rest = text[named.end():].strip() if named else text
    if live and _STOP.match(rest):
        return "stop", ""
    if not rest or not (named or (first and not live)):
        return "", ""
    return ("tell" if live else "start"), rest[:500]


def _prefs() -> Dict[str, Any]:
    try:
        with open(PREFS, encoding="utf-8") as f:
            d = json.load(f)
        return d if isinstance(d, dict) else {}
    except (OSError, ValueError):
        return {}


def engine() -> str:
    """Who picked the steps last time."""
    return str(_prefs().get("engine") or "local")


def listening() -> bool:
    """May a task you say or type in the chat start PC control? (the switch on its page)"""
    return _prefs().get("listen", True) is not False


def save_prefs(**changes) -> None:
    try:
        os.makedirs(os.path.dirname(PREFS), exist_ok=True)
        with open(PREFS + ".tmp", "w", encoding="utf-8") as f:
            json.dump({**_prefs(), **changes}, f)
        os.replace(PREFS + ".tmp", PREFS)
    except OSError:
        pass


class Sitting:
    """What the bar does, without its window: tasks one after another, each knowing what came before."""

    def __init__(self, signals, hwnd: int = 0, start=None, show=None):
        self.signals, self.hwnd = signals, hwnd
        self.points: "queue.Queue" = queue.Queue()                   # the spots the window's ring marks
        self.show = show or (lambda x, y: self.points.put((x, y)))
        self._start = start or pc.start
        self.past: List[str] = []
        self.session = None
        self.first = True
        self.error = ""
        self.engine = engine()

    @property
    def live(self) -> bool:
        return self.session is not None and self.session.live

    def say(self, text: str) -> None:
        """Typed or spoken words: a new task, or a correction to the one running."""
        text = " ".join(str(text or "").split())
        if not text:
            return
        self.first, self.error = False, ""
        if self.live:
            if _STOP.match(text):
                self.session.stop()
            else:
                self.session.tell(text)
            return
        old = self.session
        if old is not None:
            self.past.append(f"- {old.goal[:200]}: {old.result[:200]}")
            if old.cur is not None:
                self.hwnd = old.cur.hwnd
        try:
            self.session = self._start(text, self.engine, [self.hwnd] if self.hwnd else [], self.signals,
                                       anywhere=True, before="\n".join(self.past[-3:]), show=self.show)
        except pc.PCError as e:
            self.error = str(e)

    def listen(self, text: str) -> bool:
        """signals.voice_capture. False: not for the bar, let the chat have it."""
        kind, words = heard(text, self.live, self.first)
        if kind == "stop":
            self.session.stop()
        elif kind:
            self.say(words)
        return bool(kind)

    def status(self) -> Tuple[str, str]:
        """(line, "idle"|"busy"|"ask"|"bad"|"good")"""
        s = self.session
        if self.error:
            return self.error, "bad"
        if s is None:
            return "What should I do?", "idle"
        if not s.live:
            return s.result or "Finished.", "good" if s.state == "done" else "bad"
        if s.question:
            return s.question, "ask"
        if s.state == "asking":
            return f"Needs your OK: {s.note}. Answer on Lumi Island or the PC control page.", "ask"
        return s.note, "ask" if s.state in ("yours", "waiting") else "busy"


def in_front() -> int:
    """The window you are in, or 0 when it is one she may not touch."""
    desk = pc.Desktop()
    front = desk.info(desk.u.GetForegroundWindow())
    return front.hwnd if front and front.mode != "no" else 0


# ═══════════════ the window ═══════════════
def _run_window(owner: "PcBar") -> None:
    import ctypes
    import tkinter as tk
    u = ctypes.windll.user32
    try:
        u.SetThreadDpiAwarenessContext.argtypes = [ctypes.c_void_p]
        u.SetThreadDpiAwarenessContext(ctypes.c_void_p(-4))          # real pixels, like her clicks
    except AttributeError:
        pass
    sit = owner.sitting = owner.sitting or Sitting(owner.signals, in_front())
    points = sit.points
    from modules import screen_lasso
    mic = screen_lasso.mic_available(owner.signals)
    engines: List[Dict[str, Any]] = []
    threading.Thread(target=lambda: engines.extend(pc.engines()), daemon=True).start()

    root = tk.Tk()
    root.overrideredirect(True)
    root.attributes("-topmost", True)
    root.configure(bg=EDGE)
    k = max(1.0, u.GetDpiForSystem() / 96.0)
    px = lambda n: int(n * k)
    font = lambda n, *more: ("Segoe UI", -px(n)) + more              # negative: pixels
    frame = tk.Frame(root, bg=BG, padx=px(14), pady=px(11))
    frame.pack(padx=1, pady=1, fill="both")
    top = tk.Frame(frame, bg=BG)
    top.pack(fill="x")
    dot = tk.Label(top, text="●", bg=BG, fg=ACCENT, font=font(12))
    dot.pack(side="left", padx=(0, px(8)), anchor="n")
    line = tk.Label(top, bg=BG, fg=TEXT, font=font(14), anchor="w", justify="left", wraplength=px(500))
    line.pack(side="left", fill="x", expand=True)
    shut = tk.Label(top, text="✕", bg=BG, fg=DIM, font=font(14), cursor="hand2", padx=px(6))
    shut.pack(side="right", anchor="n")
    row = tk.Frame(frame, bg=BG)
    row.pack(fill="x", pady=(px(9), 0))
    box = tk.Entry(row, bg="#0d1015", fg=TEXT, insertbackground=TEXT, relief="flat", font=font(14),
                   highlightthickness=1, highlightbackground=EDGE, highlightcolor=ACCENT)
    box.pack(side="left", fill="x", expand=True, ipady=px(6))
    go = tk.Label(row, text="Start", bg=ACCENT, fg="#04201c", font=font(14, "bold"), padx=px(16), pady=px(6), cursor="hand2")
    go.pack(side="left", padx=(px(8), 0))
    foot = tk.Frame(frame, bg=BG)
    foot.pack(fill="x", pady=(px(7), 0))
    who = tk.Label(foot, bg=BG, fg=DIM, font=font(12), cursor="hand2")
    who.pack(side="left")
    tk.Label(foot, text="Listening, just say it" if mic else "Your mic is off, so type", bg=BG, fg=DIM, font=font(12)).pack(side="right")

    ring = tk.Toplevel(root)
    ring.overrideredirect(True)
    ring.attributes("-topmost", True)
    ring.attributes("-transparentcolor", _CLEAR)
    size = px(54)
    cv = tk.Canvas(ring, width=size, height=size, bg=_CLEAR, highlightthickness=0)
    cv.pack()
    m = px(5)
    cv.create_oval(m, m, size - m, size - m, outline="#04201c", width=px(6))
    cv.create_oval(m, m, size - m, size - m, outline=ACCENT, width=px(3))
    ring.geometry(f"{size}x{size}+-4000+-4000")
    ring.update_idletasks()
    # Never in the way: clicks go through it, and it never takes the focus.
    rh = u.GetAncestor(ring.winfo_id(), 2)
    u.SetWindowLongW(rh, -20, u.GetWindowLongW(rh, -20) | 0x80000 | 0x20 | 0x8000000 | 0x80)

    def move_ring(x, y):                             # Tk doesn't move it any more once it is click-through
        u.SetWindowPos(ctypes.c_void_p(rh), ctypes.c_void_p(-1), x, y, 0, 0, 0x0001 | 0x0010 | 0x0040)

    import win32api
    area = win32api.GetMonitorInfo(win32api.MonitorFromPoint(win32api.GetCursorPos(), 2))["Work"]
    st = {"h": 0, "seen": time.monotonic(), "ring": 0.0, "live": False}

    def place():
        root.update_idletasks()
        w, h = px(600), root.winfo_reqheight()
        if h != st["h"]:
            st["h"] = h
            root.geometry(f"{w}x{h}+{(area[0] + area[2] - w) // 2}+{area[3] - h - px(18)}")

    def close(_e=None):
        if sit.live:
            sit.session.stop()
        root.quit()

    def send(_e=None):
        text = box.get()
        if sit.live and not text.strip():
            sit.session.stop()
            return
        box.delete(0, "end")
        sit.say(text)
        st["seen"] = time.monotonic()

    def swap(_e=None):
        ready = [e["id"] for e in engines if e["ready"]]
        if ready and not sit.live:
            sit.engine = ready[(ready.index(sit.engine) + 1) % len(ready)] if sit.engine in ready else ready[0]
            save_prefs(engine=sit.engine)

    def esc(_e=None):
        if sit.live:
            sit.session.stop()
        else:
            close()

    def tick():
        if owner.closing.is_set() or getattr(owner.signals, "terminate", False):
            return close()
        now = time.monotonic()
        live = sit.live
        if live:
            sit.session.composing = bool(box.get().strip()) and root.focus_get() is box
            st["seen"] = now
        if box.get().strip():
            st["seen"] = now
        if now - st["seen"] > IDLE_CLOSE_S:
            return close()
        text, kind = sit.status()
        line.configure(text=text[:400])
        dot.configure(fg={"bad": RED, "ask": "#f0a020", "good": "#3aa76d"}.get(kind, ACCENT))
        stop = live and not box.get().strip()
        go.configure(text="Stop" if stop else "Send" if live else "Start", bg=RED if stop else ACCENT, fg="#fff" if stop else "#04201c")
        label = next((e["label"] for e in engines if e["id"] == sit.engine), "Lumi's own model" if sit.engine == "local" else sit.engine.title())
        who.configure(text=f"Steps by {label}" + ("" if live else ". Click to change"))
        try:
            x, y = points.get_nowait()
            move_ring(x - size // 2, y - size // 2)
            st["ring"] = now + 0.7
        except queue.Empty:
            if st["ring"] and now > st["ring"]:
                st["ring"] = 0.0
                move_ring(-4000, -4000)
        if mic and getattr(owner.signals, "voice_capture", None) is None:
            owner.signals.voice_capture = sit.listen
        place()
        root.after(40, tick)

    shut.bind("<Button-1>", close)
    go.bind("<Button-1>", send)
    who.bind("<Button-1>", swap)
    box.bind("<Return>", send)
    root.bind("<Escape>", esc)
    root.after(10, lambda: (root.lift(), root.focus_force(), box.focus_set()))
    root.after(0, tick)
    try:
        root.mainloop()
    finally:
        if getattr(owner.signals, "voice_capture", None) == sit.listen:
            owner.signals.voice_capture = None
        root.destroy()
        del root, frame, top, dot, line, shut, row, box, go, foot, who, ring, cv
        screen_lasso._free_tk()


_listener: Optional[Tuple[Any, Any]] = None
_bar: Optional["PcBar"] = None                   # the running one


def begin(task: str):
    """A task you said or typed in the chat. Returns the session working on it; PCError says why not."""
    if _bar is None:
        raise pc.PCError("PC control isn't running.")
    return _bar.begin(task)


class PcBar(Module):
    """The shortcut and the bar. One bar at a time, on its own thread."""

    def __init__(self, signals, enabled=True):
        super().__init__(signals, enabled)
        self._busy = threading.Lock()
        self.closing = threading.Event()
        self.sitting: Optional[Sitting] = None

    def trigger(self) -> None:
        """Working: stop her. Bar open: close it. Otherwise open it."""
        s = pc._session
        if s is not None and s.live:
            s.stop()
            return
        if not self._busy.acquire(blocking=False):
            self.closing.set()
            return
        self.closing.clear()
        threading.Thread(target=self._open, name="lumi-pc-bar", daemon=True).start()

    def begin(self, task: str):
        sit = self.sitting
        if sit is not None:                              # the bar is open: the next task, or a correction
            sit.say(task)
        else:
            free = self._busy.acquire(blocking=False)
            sit = Sitting(self.signals, in_front())
            sit.say(task)
            if free and sit.session is not None:
                self.sitting = sit
                self.closing.clear()
                threading.Thread(target=self._open, name="lumi-pc-bar", daemon=True).start()
            elif free:
                self._busy.release()
        if sit.error:
            raise pc.PCError(sit.error)
        return sit.session

    def _open(self) -> None:
        try:
            _run_window(self)
        except Exception as e:
            print(f"\033[91m[PC control] the bar failed: {type(e).__name__}: {e}\033[0m")
        finally:
            self.sitting = None
            self._busy.release()

    async def run(self):
        import asyncio
        import sys
        global _listener, _bar
        if not self.enabled or not pc.enabled() or sys.platform != "win32":
            return
        _bar = self
        try:
            from pynput import keyboard
            from modules import hotkey_config
            keys = hotkey_config.load()["bindings"]["pc_control"]
            listener = keyboard.GlobalHotKeys({keys: self.trigger})
            listener.start()
        except Exception as e:
            print(f"\033[93m[PC control] the shortcut isn't on: {e}\033[0m")
            return
        _listener = (listener, self.trigger)
        print(f"[PC control] the bar opens with {keys}")
        while not self.signals.terminate:
            await asyncio.sleep(0.2)
        _listener[0].stop()


def reload_key(keys: str) -> str:
    """Settings -> Hotkeys: use the new keys now; the old ones stay if they can't be used."""
    global _listener
    if _listener is None:
        return "applied (on next start)"
    from pynput import keyboard
    old, trigger = _listener
    try:
        new = keyboard.GlobalHotKeys({keys: trigger})
        new.start()
    except Exception as e:
        return f"not applied ({e}); the old key still works"
    old.stop()
    _listener = (new, trigger)
    return "applied"
