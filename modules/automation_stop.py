"""
Kill switch and yield gate (Phase 1).

halt()        stops her speech, cancels the running agent task between steps, and raises a flag every
              automation step checks. Ctrl+Alt+M calls it, and so does double Esc while automation runs.
halted()      True from a halt until clear() (the next request clears it).
EscWatch      two Esc presses within 0.5 s count as one double-Esc.
should_yield()  True while a game is fullscreen or gaming mode is on: heavy background work waits,
                and focus-stealing UI actions are blocked.
"""

from __future__ import annotations

import sys
import threading
import time
from typing import Optional

DOUBLE_ESC_S = 0.5
_lock = threading.Lock()
_halted = False
_reason = ""


def halt(reason: str = "stop", signals=None) -> bool:
    """Stop everything automated now. Returns True if a run or speech was stopped."""
    global _halted, _reason
    with _lock:
        _halted, _reason = True, str(reason)
    stopped = False
    try:
        from modules import voice_handoff
        stopped = bool(voice_handoff.request_cancel(reason)) or stopped
    except Exception:
        pass
    tts = getattr(signals, "tts_instance", None)
    if tts is not None and hasattr(tts, "interrupt"):
        try:
            stopped = bool(tts.interrupt(source=reason)) or stopped
        except Exception:
            pass
    print(f"\033[93m[Stop] halted ({reason})\033[0m")
    try:
        from modules import runtime_state
        runtime_state.finish("cancelled", str(reason))
    except Exception:
        pass
    return stopped


def halted() -> bool:
    return _halted


def halt_reason() -> str:
    return _reason


def reset_flag() -> None:
    """A new message from you: the earlier halt no longer blocks tools. Doesn't touch a running agent."""
    global _halted, _reason
    with _lock:
        _halted, _reason = False, ""


def clear() -> None:
    global _halted, _reason
    with _lock:
        _halted, _reason = False, ""
    try:
        from modules import voice_handoff
        voice_handoff.end()
    except Exception:
        pass


def automation_active(signals=None) -> bool:
    """An agent run is open, or the signals say automation is running."""
    try:
        from modules import voice_handoff
        if voice_handoff.agent_running():
            return True
    except Exception:
        pass
    return bool(getattr(signals, "automation_active", False))


class EscWatch:
    """Counts Esc presses; press() returns True on the second one within DOUBLE_ESC_S."""

    def __init__(self, window_s: float = DOUBLE_ESC_S):
        self.window_s = window_s
        self._last: Optional[float] = None

    def press(self, now: Optional[float] = None) -> bool:
        now = time.monotonic() if now is None else now
        if self._last is not None and now - self._last <= self.window_s:
            self._last = None
            return True
        self._last = now
        return False


def fullscreen_foreground() -> bool:
    """True when the foreground window covers its whole monitor (a fullscreen game or video). Windows only."""
    if sys.platform != "win32":
        return False
    try:
        import ctypes
        from ctypes import wintypes
        user32 = ctypes.windll.user32
        hwnd = user32.GetForegroundWindow()
        if not hwnd:
            return False
        rect = wintypes.RECT()
        user32.GetWindowRect(hwnd, ctypes.byref(rect))
        MONITOR_DEFAULTTONEAREST = 2

        class MONITORINFO(ctypes.Structure):
            _fields_ = [("cbSize", wintypes.DWORD), ("rcMonitor", wintypes.RECT),
                        ("rcWork", wintypes.RECT), ("dwFlags", wintypes.DWORD)]

        mon = user32.MonitorFromWindow(hwnd, MONITOR_DEFAULTTONEAREST)
        info = MONITORINFO()
        info.cbSize = ctypes.sizeof(MONITORINFO)
        if not user32.GetMonitorInfoW(mon, ctypes.byref(info)):
            return False
        m = info.rcMonitor
        return (rect.left <= m.left and rect.top <= m.top and rect.right >= m.right and rect.bottom >= m.bottom)
    except Exception:
        return False


def should_yield(signals=None) -> bool:
    """Heavy background work waits while a game is in front or gaming mode is on."""
    try:
        from modules import gaming_mode
        if gaming_mode.is_enabled():
            return True
    except Exception:
        pass
    return fullscreen_foreground()
