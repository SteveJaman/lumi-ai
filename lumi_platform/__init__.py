"""Lumi's platform layer: what this device can do, and one adapter per OS behind it.

Lumi's core (chat, the harness, memory, the web app) is plain Python. Everything that
touches the OS asks this package first, so a feature that needs something this device
doesn't have switches off with one line ("Desktop tools: not available on macOS yet")
instead of crashing at start-up. Step 1 of docs/cross-platform-plan.md.

The package is ``lumi_platform``, not ``platform``: a top-level ``platform`` package would
shadow the standard library module that torch, requests and pip import.

    from lumi_platform import feature_available, unavailable_reason
    if not feature_available("desktop_tools"):
        return unavailable_reason("desktop_tools")

``LUMI_PLATFORM=windows|macos|linux`` pretends to be another OS (tests, trying the
fallbacks); it changes only what this package reports, never what the OS can do.
"""
from __future__ import annotations

import importlib
import os
import sys
import threading
from typing import Dict, List, Optional

WINDOWS, MACOS, LINUX, OTHER = "windows", "macos", "linux", "other"
OS_LABELS = {WINDOWS: "Windows", MACOS: "macOS", LINUX: "Linux", OTHER: "this OS"}

# Capabilities: the OS-facing pieces a feature can need. Each adapter says which it has.
HOTKEYS = "hotkeys"                         # global key hooks (keyboard / Quartz / evdev)
WINDOW_AUTOMATION = "window_automation"     # read and click other apps' windows
FOREGROUND_WINDOW = "foreground_window"     # which window is in front
IDLE_TIME = "idle_time"                     # seconds since the last keyboard/mouse input
CONSOLE_KEYS = "console_keys"               # key-by-key console reading (msvcrt)
CLIPBOARD_WATCH = "clipboard_watch"         # notice clipboard changes
NOTIFICATION_MIRROR = "notification_mirror" # read the OS notification store
CAMERA_MIC_IN_USE = "camera_mic_in_use"     # which apps use the camera or microphone
MEDIA_SESSIONS = "media_sessions"           # now playing, play/pause, per-app volume
SCREEN_CAPTURE = "screen_capture"           # screenshots (mss)
AUTOSTART = "autostart"                     # start at sign-in

CAPABILITIES = (HOTKEYS, WINDOW_AUTOMATION, FOREGROUND_WINDOW, IDLE_TIME, CONSOLE_KEYS,
                CLIPBOARD_WATCH, NOTIFICATION_MIRROR, CAMERA_MIC_IN_USE, MEDIA_SESSIONS,
                SCREEN_CAPTURE, AUTOSTART)

# Features: what the person sees, and the capabilities each needs (all of them).
FEATURES: Dict[str, dict] = {
    "desktop_tools": {"label": "Desktop tools", "needs": (WINDOW_AUTOMATION,)},
    "global_hotkeys": {"label": "Global hotkeys", "needs": (HOTKEYS,)},
    "notification_mirror": {"label": "Notification mirror", "needs": (NOTIFICATION_MIRROR,)},
    "clipboard_history": {"label": "Clipboard history", "needs": (CLIPBOARD_WATCH,)},
    "camera_mic_dot": {"label": "Camera and mic in use", "needs": (CAMERA_MIC_IN_USE,)},
    "media_controls": {"label": "Media controls", "needs": (MEDIA_SESSIONS,)},
    "away_detection": {"label": "Away detection", "needs": (IDLE_TIME,)},
    "screen_vision": {"label": "Screen vision", "needs": (SCREEN_CAPTURE,)},
    "start_at_login": {"label": "Start at sign-in", "needs": (AUTOSTART,)},
}

_ADAPTERS = {WINDOWS: "lumi_platform.windows", MACOS: "lumi_platform.macos",
             LINUX: "lumi_platform.linux", OTHER: "lumi_platform.other"}

_lock = threading.Lock()
_cache: Dict[str, bool] = {}


def detect_os(sys_platform: Optional[str] = None) -> str:
    """windows / macos / linux / other, from sys.platform (or the one given)."""
    p = (sys_platform if sys_platform is not None else sys.platform).lower()
    if p.startswith("win") or p == "cygwin":
        return WINDOWS
    if p == "darwin":
        return MACOS
    if p.startswith("linux"):
        return LINUX
    return OTHER


def current_os() -> str:
    """The OS Lumi reports: LUMI_PLATFORM when set to a known one, else the real one."""
    forced = os.environ.get("LUMI_PLATFORM", "").strip().lower()
    return forced if forced in _ADAPTERS else detect_os()


def os_label(name: Optional[str] = None) -> str:
    return OS_LABELS.get(name or current_os(), "this OS")


def adapter(name: Optional[str] = None):
    """The adapter module for this OS (or the one named)."""
    return importlib.import_module(_ADAPTERS.get(name or current_os(), _ADAPTERS[OTHER]))


def has(capability: str) -> bool:
    """True when this device can do it. Probes run once (cheap: no imports of heavy packages)."""
    name = current_os()
    key = f"{name}:{capability}"
    with _lock:
        if key in _cache:
            return _cache[key]
    probe = adapter(name).PROBES.get(capability)
    try:
        ok = bool(probe()) if callable(probe) else bool(probe)
    except Exception:
        ok = False
    with _lock:
        _cache[key] = ok
    return ok


def missing(feature: str) -> List[str]:
    """The capabilities this device lacks for a feature ([] when it works here)."""
    spec = FEATURES.get(feature)
    if spec is None:
        raise KeyError(f"unknown feature: {feature}")
    return [c for c in spec["needs"] if not has(c)]


def feature_available(feature: str) -> bool:
    return not missing(feature)


def unavailable_reason(feature: str) -> str:
    """One line for the person, e.g. 'Desktop tools: not available on macOS yet'. '' when it works."""
    if feature_available(feature):
        return ""
    return f"{FEATURES[feature]['label']}: not available on {os_label()} yet"


def report() -> List[dict]:
    """Every feature with whether it works here, for the Connections card and diagnostics."""
    return [{"id": fid, "label": spec["label"], "available": feature_available(fid),
             "reason": unavailable_reason(fid)} for fid, spec in FEATURES.items()]


def boot_line() -> str:
    """One start-up line: the OS and the features switched off on it."""
    off = [r["label"] for r in report() if not r["available"]]
    line = f"PLATFORM: {os_label()}"
    return line + (f"; not available here yet: {', '.join(off)}" if off else "; every feature available")


def idle_seconds() -> Optional[float]:
    """Seconds since the last keyboard/mouse input, or None when this device can't tell."""
    if not has(IDLE_TIME):
        return None
    try:
        return adapter().idle_seconds()
    except Exception:
        return None


def no_window_kwargs() -> dict:
    """subprocess keyword arguments that keep a console window from flashing up (Windows only)."""
    import subprocess
    flag = getattr(subprocess, "CREATE_NO_WINDOW", 0)
    return {"creationflags": flag} if flag and detect_os() == WINDOWS else {}


def reset_cache() -> None:
    """Forget probe results (tests, or after installing a package)."""
    with _lock:
        _cache.clear()
