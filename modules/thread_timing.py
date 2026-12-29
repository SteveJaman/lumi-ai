"""How quickly Lumi's parts take turns (docs/performance.md, "Freezes of 7 to 14 seconds").

Every part of Lumi is a Python thread and only one runs at a time. Python's own 5 ms turns made the mic's reader fall behind
when another part was busy, so turns are 1 ms. Never below 1 ms on Windows: Python rounds the wait down to whole
milliseconds, 0.5 becomes 0, and every waiting thread then spins instead of sleeping. One call that can't be interrupted for
40 ms took 1 to 2 s that way, with 11 cores busy and the mic 1.9 s behind. Windows also needs its fine timer (1 ms instead of
up to 15.6), or a 1 ms wait takes ten times as long.
"""
from __future__ import annotations

import os
import sys

TURN_S = 0.001


def _fine_timer() -> bool:
    import ctypes
    from ctypes import wintypes

    class _Throttling(ctypes.Structure):
        _fields_ = [("Version", wintypes.ULONG), ("ControlMask", wintypes.ULONG), ("StateMask", wintypes.ULONG)]

    ok = ctypes.WinDLL("winmm").timeBeginPeriod(1) == 0           # for this process, until it ends
    try:                                                         # Windows 11 drops it for a program whose window is hidden, unless told not to
        k = ctypes.WinDLL("kernel32", use_last_error=True)
        k.GetCurrentProcess.restype = wintypes.HANDLE
        k.SetProcessInformation.argtypes = [wintypes.HANDLE, ctypes.c_int, ctypes.c_void_p, wintypes.DWORD]
        s = _Throttling(1, 0x4, 0)                               # PROCESS_POWER_THROTTLING_IGNORE_TIMER_RESOLUTION: off
        k.SetProcessInformation(k.GetCurrentProcess(), 4, ctypes.byref(s), ctypes.sizeof(s))
    except Exception:                                            # noqa: BLE001 - older Windows doesn't have it, and doesn't need it
        pass
    return ok


def install() -> bool:
    """At the very start of main.py. True when Windows' fine timer is on too (always, elsewhere)."""
    sys.setswitchinterval(TURN_S)
    if os.name != "nt":
        return True
    try:
        return _fine_timer()
    except Exception as e:                                       # noqa: BLE001 - she runs without it, only less evenly
        print(f"TIMING: Windows' fine timer isn't available ({type(e).__name__}: {e})")
        return False
