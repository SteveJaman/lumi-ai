"""
Vision fallback clicker (Phase 5): the last resort, used only when the browser extension, the APIs
and native UI Automation (modules/desktop_uia.py) cannot target the element.

Steps, in order, each one able to stop the run:
  1. halted?  (Ctrl+Alt+M or double Esc set automation_stop) -> aborted, nothing captured
  2. capture the screen (mss, injected), locate the target with the resident VLM (injected)
  3. draw the preview box (desktop_overlay) and ask the person (approve callback)
  4. halted again? -> aborted. Otherwise click the centre of the box

Risky targets (delete, send, pay, confirm, publish...) are never pre-approved and always need the
approval card. Nothing here reads or logs the screenshot beyond the call that locates the target.
"""

from __future__ import annotations

import re
from typing import Callable, Dict, Optional, Tuple

from modules import automation_stop
from modules import standing_rules as sr

RISKY = re.compile(r"\b(delete|remove|send|submit|buy|pay|purchase|confirm|sign|transfer|format|uninstall|"
                   r"reset|overwrite|publish|post|checkout|place order)\b", re.I)


def is_risky(target: str) -> bool:
    return bool(RISKY.search(str(target or "")))


def decide(target: str, db_path: Optional[str] = None) -> str:
    """The tier for a vision click. Never pre-approved: a click on a screen the model read is always asked."""
    if sr.is_takeover("vision_click", {"target": target}):
        return sr.USER_TAKEOVER
    return sr.ASK_ON_SCREEN


def run(target: str, *, capture: Callable[[], object], locate: Callable[[object, str], Optional[Tuple[int, int, int, int]]],
        approve: Callable[[str, Tuple[int, int, int, int]], bool],
        click: Callable[[int, int], None], preview: Optional[Callable[[Tuple[int, int, int, int], str], None]] = None,
        halted: Callable[[], bool] = automation_stop.halted, db_path: Optional[str] = None) -> Dict:
    """Locate, preview, ask, click. Returns {'ok', 'reason', 'box'}."""
    if halted():
        return {"ok": False, "reason": "stopped", "box": None}
    tier = decide(target, db_path)
    if tier == sr.USER_TAKEOVER:
        return {"ok": False, "reason": "a person needs to do this step", "box": None}
    image = capture()
    box = locate(image, target)
    if not box:
        return {"ok": False, "reason": f"couldn't find {target!r} on screen", "box": None}
    x, y, w, h = (int(v) for v in box)
    if w <= 0 or h <= 0:
        return {"ok": False, "reason": "the located box is empty", "box": None}
    if preview is not None:
        preview((x, y, w, h), target)
    note = "This looks risky: " if is_risky(target) else ""
    if not approve(f"{note}Click {target!r}?", (x, y, w, h)):
        return {"ok": False, "reason": "not approved", "box": (x, y, w, h)}
    if halted():                                 # the abort can come during the approval
        return {"ok": False, "reason": "stopped", "box": (x, y, w, h)}
    click(x + w // 2, y + h // 2)
    return {"ok": True, "reason": "clicked", "box": (x, y, w, h)}
