"""Linux adapter (x64 and ARM, Raspberry Pi included). Today: screenshots on X11 and start at
sign-in (systemd user unit).

Hotkeys (evdev), window automation (AT-SPI), notifications, clipboard (wl-clipboard) and idle
time come in a later step (docs/cross-platform-plan.md, step 4); until then they report
"not available on Linux yet".
"""
from __future__ import annotations

from lumi_platform._probe import has_display, installed

PROBES = {
    "hotkeys": False,
    "window_automation": False,
    "foreground_window": False,
    "idle_time": False,
    "console_keys": False,
    "clipboard_watch": False,
    "notification_mirror": False,
    "camera_mic_in_use": False,
    "media_sessions": False,
    "screen_capture": lambda: installed("mss") and has_display(),
    "autostart": True,                              # systemd user unit (site/install.sh)
}


def idle_seconds() -> float:
    raise NotImplementedError("idle time isn't read on Linux yet")
