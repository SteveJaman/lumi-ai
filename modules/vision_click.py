"""
Live vision clicking (LUMI_VISION_ACTOR=1; off by default). The last resort, after the browser extension,
the APIs and native UI Automation cannot reach an element.

One tool, `vision_click(target)`, runs these steps and stops at the first that fails:
  1. off switch, halted() (Ctrl+Alt+M or double Esc), Gaming Mode / fullscreen game (should_yield)
  2. one model only: any other model loaded in Ollama is unloaded first (single-model swap, never two)
  3. capture the primary screen (mss, kept in memory), ask the vision model where the target is
  4. draw the box on the desktop overlay, then ask the person (approval card; never always-allow)
  5. halted() again, then click the centre of the box

Risky targets (delete, send, pay, confirm, publish...) say so in the approval. Page text and the model's
reply are untrusted: the reply is parsed as numbers and checked against the screen, nothing else is run.
"""

from __future__ import annotations

import asyncio
import base64
import json
import os
import re
import sys
import urllib.request
from typing import Any, Dict, List, Optional, Tuple

from modules import automation_stop, desktop_overlay, vision_actor
from modules import standing_rules as sr

AGENT = "operate"   # the pipeline card for desktop actions (like firefox_control)
ENV_SWITCH = "LUMI_VISION_ACTOR"
MODEL_ENV = "LUMI_VISION_ACTOR_MODEL"
DEFAULT_MODEL = "qwen3.5:9b"          # the same vision model Circle-to-Ask uses (LUMI_LASSO_MODEL)
OLLAMA = "http://127.0.0.1:11434"
LOOK_TIMEOUT_S = 120.0
CLICK_TIMEOUT_S = 10.0
CONFIRM_TOOLS = {"vision_click"}
TASKS = {"vision_click": "Clicking on the screen"}

TOOL_SCHEMAS = [{"type": "function", "function": {
    "name": "vision_click",
    "description": ("Click something on the user's screen that no other tool can reach, found by looking at "
                    "the screen. The user approves each click."),
    "parameters": {"type": "object", "properties": {
        "target": {"type": "string", "description": "What to click, in plain words, e.g. 'the Save icon'."},
    }, "required": ["target"]}}}]


def enabled() -> bool:
    return os.getenv(ENV_SWITCH, "0").strip() == "1"


def available(ctx=None) -> bool:
    if not enabled():
        return False
    import lumi_platform
    return lumi_platform.feature_available("desktop_tools")


# ---------------------------------------------------------------- Ollama: one model at a time
def _ollama(path: str, body: Optional[Dict] = None, timeout: float = 60.0) -> Dict[str, Any]:
    data = json.dumps(body).encode("utf-8") if body is not None else None
    req = urllib.request.Request(OLLAMA + path, data=data, headers={"Content-Type": "application/json"} if data else {})
    with urllib.request.urlopen(req, timeout=timeout) as r:
        return json.loads(r.read().decode("utf-8", "replace"))


def loaded_models() -> List[str]:
    out = _ollama("/api/ps", timeout=10)
    return [str(m.get("name") or "") for m in (out.get("models") or []) if isinstance(m, dict)]


def swap_to(model: str) -> List[str]:
    """Unload every other loaded model before `model` is used. Returns the names unloaded."""
    gone = []
    for name in loaded_models():
        if name and name != model:
            _ollama("/api/generate", {"model": name, "keep_alive": 0, "prompt": ""}, timeout=30)
            gone.append(name)
    return gone


# ---------------------------------------------------------------- screen, locate, click
def capture() -> Tuple[bytes, int, int, int, int]:
    """The primary screen as PNG, in memory only: (png, left, top, width, height)."""
    import mss
    import mss.tools
    with mss.mss() as sct:
        mon = sct.monitors[1]
        shot = sct.grab(mon)
        png = mss.tools.to_png(shot.rgb, shot.size)
        return png, int(mon["left"]), int(mon["top"]), int(shot.size[0]), int(shot.size[1])


PROMPT = ("Find this on the screenshot: {target}. Reply with only JSON, the box in image pixels: "
          '{{"found": true, "x": left, "y": top, "w": width, "h": height}}, '
          'or {{"found": false}} when it is not visible.')


def locate(png: bytes, target: str, model: str) -> Optional[Tuple[int, int, int, int]]:
    """The box the model reports for the target, or None. Only numbers are taken from the reply."""
    body = {"model": model, "stream": False, "keep_alive": "30s", "think": False,
            "messages": [{"role": "user", "content": PROMPT.format(target=target),
                          "images": [base64.b64encode(png).decode("ascii")]}]}
    reply = _ollama("/api/chat", body, timeout=LOOK_TIMEOUT_S)
    text = str((reply.get("message") or {}).get("content") or "")
    m = re.search(r"\{.*\}", text, re.S)
    if not m:
        return None
    try:
        data = json.loads(m.group(0))
    except ValueError:
        return None
    if not isinstance(data, dict) or not data.get("found"):
        return None
    try:
        x, y, w, h = (int(float(data[k])) for k in ("x", "y", "w", "h"))
    except (KeyError, TypeError, ValueError):
        return None
    return x, y, w, h


def _look(target: str, model: str) -> Optional[Tuple[Tuple[int, int, int, int], Tuple[int, int]]]:
    """Blocking: one model loaded, the screen captured, the target located. Box is absolute screen px."""
    swap_to(model)
    if automation_stop.halted():
        return None
    png, left, top, _w, _h = capture()
    box = locate(png, target, model)
    if box is None:
        return None
    x, y, w, h = box
    return (x + left, y + top, w, h), (left, top)


def click_at(x: int, y: int) -> None:
    """A left click at screen (x, y). Windows only; elsewhere it refuses rather than guessing."""
    if sys.platform != "win32":
        raise OSError("vision clicks need Windows")
    import ctypes
    user32 = ctypes.windll.user32
    user32.SetCursorPos(int(x), int(y))
    user32.mouse_event(0x0002, 0, 0, 0, 0)     # left button down
    user32.mouse_event(0x0004, 0, 0, 0, 0)     # left button up


# ---------------------------------------------------------------- the tool
async def run_tool(name: str, args: Dict[str, Any], ctx) -> str:
    if name != "vision_click":
        return f"Unknown vision tool: {name}"
    if not enabled():
        return "Error: vision clicking is off. Set LUMI_VISION_ACTOR=1 to turn it on."
    target = " ".join(str((args or {}).get("target") or "").split())[:200]
    if not target:
        return "Error: say what to click."
    if automation_stop.halted():
        return "Stopped: Lumi was halted (Ctrl+Alt+M or double Esc). Nothing was clicked."
    if automation_stop.should_yield():
        return "Not now: Gaming Mode is on or a game is in front."
    if vision_actor.decide(target) == sr.USER_TAKEOVER:
        return "A person needs to do this step."
    model = os.getenv(MODEL_ENV, DEFAULT_MODEL).strip() or DEFAULT_MODEL
    try:
        found = await asyncio.wait_for(asyncio.to_thread(_look, target, model), LOOK_TIMEOUT_S + 10)
    except asyncio.TimeoutError:
        return "Error: looking at the screen took too long."
    except (OSError, ValueError) as e:
        return f"Error: looking at the screen failed: {e}"
    if found is None:
        return f"Error: couldn't find {target!r} on screen."
    (x, y, w, h), _origin = found
    if w <= 0 or h <= 0:
        return "Error: the box it found is empty."
    cx, cy = x + w // 2, y + h // 2
    desktop_overlay.default().box(x, y, w, h, label=target)     # the preview on the screen
    risky = vision_actor.is_risky(target)
    if not await ctx.confirm("vision_click", {"action": "click", "target": target, "risky": risky,
                                              "x": cx, "y": cy}):
        return "The user declined to allow this action."
    if automation_stop.halted():                                 # the abort can come during the approval
        return "Stopped before the click. Nothing was clicked."
    try:
        await asyncio.wait_for(asyncio.to_thread(click_at, cx, cy), CLICK_TIMEOUT_S)
    except (OSError, asyncio.TimeoutError) as e:
        return f"Error: the click failed: {e}"
    return f"Clicked {target!r}."
