"""macOS adapter. Today: screenshots, start at sign-in (launchd agent) and idle time.

Hotkeys (Quartz event tap), window automation (Accessibility API), notifications and media
controls come in a later step (docs/cross-platform-plan.md, step 4); until then they report
"not available on macOS yet".
"""
from __future__ import annotations

import re
import shutil
import subprocess
import sys

from lumi_platform._probe import installed

_MAC = sys.platform == "darwin"

PROBES = {
    "hotkeys": False,
    "window_automation": False,
    "foreground_window": False,
    "idle_time": lambda: _MAC and bool(shutil.which("ioreg")),
    "console_keys": False,
    "clipboard_watch": False,
    "notification_mirror": False,
    "camera_mic_in_use": False,
    "media_sessions": False,
    "screen_capture": lambda: installed("mss"),
    "autostart": True,                              # launchd agent (site/install.sh)
}

_HID_IDLE = re.compile(r'"HIDIdleTime"\s*=\s*(\d+)')


def parse_hid_idle(ioreg_output: str) -> float:
    """Seconds from `ioreg -c IOHIDSystem` output (HIDIdleTime is in nanoseconds)."""
    m = _HID_IDLE.search(ioreg_output or "")
    if not m:
        raise ValueError("HIDIdleTime not found")
    return int(m.group(1)) / 1_000_000_000


def idle_seconds() -> float:
    out = subprocess.run(["ioreg", "-c", "IOHIDSystem", "-d", "4"], capture_output=True,
                         text=True, timeout=2).stdout
    return parse_hid_idle(out)
