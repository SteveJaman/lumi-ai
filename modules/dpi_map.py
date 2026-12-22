"""
DPI and coordinate mapping for vision clicks (modules/vision_click.py).

The rule that keeps clicks on the right pixel: capture and click must use the same coordinate space.
When Lumi is per-monitor DPI aware (awareness 2), mss grabs physical pixels, the virtual-screen origin
comes from physical monitor bounds, and SetCursorPos takes physical pixels, so all three agree.
When it is not aware, Windows hands out scaled (logical) numbers and they stop matching.

Awareness is set once, at process start, before any window exists. Setting it later fails
(E_ACCESSDENIED), and mss tries to set it on every capture session, which is why the vision path checks
`process_awareness()` and refuses instead of clicking in the wrong space.

Everything below the Windows helpers is plain arithmetic, so it is tested on any OS.
"""

from __future__ import annotations

import os
import sys
from typing import Optional, Tuple

PER_MONITOR_AWARE = 2
BASE_DPI = 96.0


def scale_factor(dpi: int) -> float:
    """Display scale for a DPI value: 96 is 100%, 120 is 125%, 144 is 150%."""
    try:
        d = float(dpi)
    except (TypeError, ValueError):
        return 1.0
    return d / BASE_DPI if d > 0 else 1.0


def model_size(width: int, height: int, max_side: int) -> Tuple[int, int]:
    """The size the model sees: the capture scaled down so its longer side is at most `max_side`."""
    w, h = max(1, int(width)), max(1, int(height))
    if max(w, h) <= max_side:
        return w, h
    k = max_side / float(max(w, h))
    return max(1, round(w * k)), max(1, round(h * k))


def to_screen(box: Tuple[int, int, int, int], sent: Tuple[int, int], captured: Tuple[int, int],
              origin: Tuple[int, int]) -> Tuple[int, int, int, int]:
    """Map a box the model reported (in the `sent` image) to absolute screen pixels.

    `captured` is the physical size of the grab, `origin` the physical top-left of the virtual screen
    (negative for a monitor left of the primary). Nothing is divided by the display scale: the grab is
    already physical, so a 150% screen simply has bigger numbers than a 100% one.
    """
    x, y, w, h = box
    sw, sh = max(1, sent[0]), max(1, sent[1])
    cw, ch = captured
    kx, ky = cw / float(sw), ch / float(sh)
    left = origin[0] + round(x * kx)
    top = origin[1] + round(y * ky)
    width = max(0, round(w * kx))
    height = max(0, round(h * ky))
    return left, top, width, height


def centre(box: Tuple[int, int, int, int]) -> Tuple[int, int]:
    x, y, w, h = box
    return x + w // 2, y + h // 2


def inside(point: Tuple[int, int], monitor: Tuple[int, int, int, int]) -> bool:
    """True when a screen point (x, y) lies inside a monitor (left, top, width, height)."""
    px, py = point
    left, top, width, height = monitor
    return left <= px < left + width and top <= py < top + height


# ---------------------------------------------------------------- Windows: awareness (read or set once)
def process_awareness() -> Optional[int]:
    """0 unaware, 1 system aware, 2 per-monitor aware; None off Windows or when unreadable."""
    if sys.platform != "win32":
        return None
    try:
        import ctypes
        value = ctypes.c_int(-1)
        ctypes.windll.shcore.GetProcessDpiAwareness(None, ctypes.byref(value))
        return int(value.value)
    except (OSError, AttributeError):
        return None


def wanted_at_boot(env_path: str) -> bool:
    """True when LUMI_VISION_ACTOR is 1 in the environment, or in .env when the environment doesn't say."""
    value = os.environ.get("LUMI_VISION_ACTOR")
    if value is None:
        try:
            from dotenv import dotenv_values
            value = dotenv_values(env_path).get("LUMI_VISION_ACTOR")
        except (ImportError, OSError, ValueError):
            value = None
    return (value or "0").strip() == "1"


def set_awareness_at_boot() -> str:
    """Ask for per-monitor awareness. Call only from main.py, before any window is created. Never raises."""
    if sys.platform != "win32":
        return "not Windows"
    try:
        import ctypes
        hr = ctypes.windll.shcore.SetProcessDpiAwareness(PER_MONITOR_AWARE)
        if hr == 0:
            return "per-monitor"
        current = process_awareness()
        return "already set" if current == PER_MONITOR_AWARE else f"not set (hr {hr & 0xFFFFFFFF:#x})"
    except (OSError, AttributeError) as e:
        return f"not set ({type(e).__name__})"
