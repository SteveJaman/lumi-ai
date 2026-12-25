"""
Kill switch and yield gate (Phase 1).

halt()        stops her speech, cancels the running agent task between steps, and raises a flag every
              automation step checks. Ctrl+Alt+M calls it, and so does double Esc while automation runs.
halted()      True from a halt until clear() (the next request clears it).
halts()       How many halts so far: a run that remembers it can't miss one that was cleared meanwhile.
on_halt(fn)   Calls fn() at every halt, before anything slower.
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
_halts = 0
_listeners: list = []


def halt(reason: str = "stop", signals=None) -> bool:
    """Stop everything automated now. Returns True if a run or speech was stopped."""
    global _halted, _reason, _halts
    with _lock:
        _halted, _reason, _halts = True, str(reason), _halts + 1
    for fn in list(_listeners):
        try:
            fn()
        except Exception as e:
            print(f"[Stop] {type(e).__name__}: {e}")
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


def halts() -> int:
    return _halts


def on_halt(fn) -> None:
    if fn not in _listeners:
        _listeners.append(fn)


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


HER_ESC_S = 0.15          # an Esc the listener hears this soon after she pressed one is hers
_her_esc_at = float("-inf")


def note_her_esc() -> None:
    """PC control is about to press Esc in an app itself; two of those must not stop her."""
    global _her_esc_at
    _her_esc_at = time.monotonic()


def her_esc() -> bool:
    return time.monotonic() - _her_esc_at <= HER_ESC_S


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


def _under_overlays(user32, hwnd):
    """The window you really see: a click-through overlay (a game companion's, say) can be "in front" while
    showing nothing, so look at what lies under it. None for the desktop itself."""
    import ctypes
    user32.GetWindow.restype = user32.GetForegroundWindow.restype = ctypes.c_void_p
    user32.GetWindow.argtypes = [ctypes.c_void_p, ctypes.c_uint]
    user32.GetWindowLongW.argtypes = [ctypes.c_void_p, ctypes.c_int]
    user32.IsWindowVisible.argtypes = user32.IsIconic.argtypes = [ctypes.c_void_p]
    user32.MonitorFromWindow.restype, user32.MonitorFromWindow.argtypes = ctypes.c_void_p, [ctypes.c_void_p, ctypes.c_uint]
    user32.GetClassNameW.argtypes = [ctypes.c_void_p, ctypes.c_wchar_p, ctypes.c_int]
    dwm = ctypes.windll.dwmapi.DwmGetWindowAttribute
    def small_on_top(h):                                      # Lumi's pet or Island, a volume pop-up
        r = (ctypes.c_long * 4)()
        user32.GetWindowRect(h, r)
        return user32.GetWindowLongW(h, -20) & 8 and r[3] - r[1] < user32.GetSystemMetrics(1) * 0.9
    monitor, first = user32.MonitorFromWindow(hwnd, 2), True
    for _ in range(500):
        if not hwnd:
            return None
        through = user32.GetWindowLongW(hwnd, -20) & 0x80020 == 0x80020      # layered and click-through
        if first and not through:
            break
        cloaked = ctypes.c_int()
        dwm(ctypes.c_void_p(hwnd), 14, ctypes.byref(cloaked), 4)
        if not through and user32.IsWindowVisible(hwnd) and not user32.IsIconic(hwnd) and not cloaked.value \
                and not user32.GetWindowLongW(hwnd, -20) & 0x80 and not small_on_top(hwnd) and user32.MonitorFromWindow(hwnd, 2) == monitor:
            break
        hwnd, first = user32.GetWindow(hwnd, 2), False
    name = ctypes.create_unicode_buffer(64)
    user32.GetClassNameW(hwnd, name, 64)
    return None if name.value in ("Progman", "WorkerW") else hwnd


def fullscreen_foreground() -> bool:
    """True when the foreground window covers its whole monitor (a fullscreen game or video). Windows only."""
    if sys.platform != "win32":
        return False
    try:
        import ctypes
        from ctypes import wintypes
        user32 = ctypes.WinDLL("user32")              # our own copy: the types set here stay here
        user32.GetWindowRect.argtypes = [ctypes.c_void_p, ctypes.c_void_p]
        user32.GetMonitorInfoW.argtypes = [ctypes.c_void_p, ctypes.c_void_p]
        user32.GetForegroundWindow.restype = ctypes.c_void_p
        hwnd = _under_overlays(user32, user32.GetForegroundWindow())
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
