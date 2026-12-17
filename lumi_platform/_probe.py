"""Probe helpers shared by the adapters: they look for a package without importing it."""
from __future__ import annotations

import importlib.util
import os


def installed(module: str) -> bool:
    try:
        return importlib.util.find_spec(module) is not None
    except (ImportError, ValueError):
        return False


def has_display() -> bool:
    """An X11 display mss can capture (mss doesn't capture Wayland)."""
    return bool(os.environ.get("DISPLAY"))
