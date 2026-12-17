"""Windows adapter: everything Lumi does today on Windows 10/11 (x64, and ARM64 where packages exist)."""
from __future__ import annotations

import sys

from lumi_platform._probe import installed

_WIN = sys.platform == "win32"


def _ctypes_windows() -> bool:
    return _WIN    # user32/kernel32 through ctypes: always there on real Windows


PROBES = {
    "hotkeys": lambda: _WIN and installed("keyboard"),
    "window_automation": lambda: _WIN and installed("pywinauto"),
    "foreground_window": _ctypes_windows,
    "idle_time": _ctypes_windows,
    "console_keys": lambda: _WIN and installed("msvcrt"),
    "clipboard_watch": _ctypes_windows,
    "notification_mirror": _ctypes_windows,        # wpndatabase.db, read with sqlite3
    "camera_mic_in_use": lambda: _WIN and installed("winreg"),
    "media_sessions": lambda: _WIN and installed("winrt"),
    "screen_capture": lambda: installed("mss"),
    "autostart": True,                              # HKCU Run key (scripts/install_lumi_service.py)
}


def idle_seconds() -> float:
    """GetLastInputInfo: milliseconds since the last input anywhere in this session."""
    import ctypes

    class LASTINPUTINFO(ctypes.Structure):
        _fields_ = [("cbSize", ctypes.c_uint), ("dwTime", ctypes.c_uint)]

    info = LASTINPUTINFO()
    info.cbSize = ctypes.sizeof(info)
    if not ctypes.windll.user32.GetLastInputInfo(ctypes.byref(info)):
        raise OSError("GetLastInputInfo failed")
    return max(0, (ctypes.windll.kernel32.GetTickCount() - info.dwTime) & 0xFFFFFFFF) / 1000.0
