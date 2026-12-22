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
REFLEX_MODEL = "lumi-reflex"          # Open-Skydive-Reflex 4B, used when it is in Ollama (docs/vision-click.md)
OLLAMA = "http://127.0.0.1:11434"
LOOK_TIMEOUT_S = 120.0
MODEL_MAX_SIDE = 1280         # the longer side the model sees; boxes map back by the exact ratio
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


def pick_model() -> str:
    """LUMI_VISION_ACTOR_MODEL if set, else Reflex when it is installed, else the general vision model."""
    chosen = os.getenv(MODEL_ENV, "").strip()
    if chosen:
        return chosen
    try:
        names = [str(m.get("name") or "") for m in (_ollama("/api/tags", timeout=10).get("models") or [])]
    except (OSError, ValueError):
        return DEFAULT_MODEL
    return REFLEX_MODEL if any(n.split(":")[0] == REFLEX_MODEL for n in names) else DEFAULT_MODEL


# ---------------------------------------------------------------- screen, locate, click
def capture() -> List[Tuple[bytes, Tuple[int, int], Tuple[int, int], Tuple[int, int]]]:
    """Each monitor as its own image, primary first, in memory only: [(png, sent, captured, origin)].

    One monitor per image: two side by side squeezed into one 1280 px picture left taskbar icons about
    16 px wide, and the model missed them by 100+ px in a live test. Origins are physical and may be
    negative (a monitor left of the primary). The model gets a copy scaled to MODEL_MAX_SIDE; dpi_map maps
    its answer back with the exact ratio.
    """
    import io
    import mss
    from PIL import Image
    from modules import dpi_map
    grabber = getattr(mss, "MSS", None) or mss.mss
    out = []
    with grabber() as sct:
        mons = sct.monitors[1:] or sct.monitors[:1]
        mons = sorted(mons, key=lambda m: (not m.get("is_primary", m["left"] == 0 and m["top"] == 0)))
        for mon in mons:
            shot = sct.grab(mon)
            captured = (int(shot.size[0]), int(shot.size[1]))
            origin = (int(mon["left"]), int(mon["top"]))
            img = Image.frombytes("RGB", captured, shot.rgb)
            sent = dpi_map.model_size(captured[0], captured[1], MODEL_MAX_SIDE)
            if sent != captured:
                img = img.resize(sent)
            buf = io.BytesIO()
            img.save(buf, format="PNG")
            out.append((buf.getvalue(), sent, captured, origin))
    return out


# Qwen's vision models answer grounding questions in their own format whatever the prompt asks:
# [{"bbox_2d": [x1, y1, x2, y2], "label": ...}]. Qwen3 / Qwen3.5 put the box on a 0-1000 grid over the
# image; Qwen2.5-VL uses pixels of the image it was sent. Asking for that format is what works.
PROMPT = ('Locate {target} in this screenshot. Reply with only JSON: '
          '[{{"bbox_2d": [x1, y1, x2, y2], "label": "..."}}], or [] when it is not visible.')


def _grid(model: str) -> Optional[float]:
    """1000 for models that answer on a 0-1000 grid, None for ones that answer in pixels."""
    return None if model.lower().startswith("qwen2.5vl") or "2.5-vl" in model.lower() else 1000.0


def parse_box(text: str, sent: Tuple[int, int], model: str) -> Optional[Tuple[int, int, int, int]]:
    """The first box in a reply, as (x, y, w, h) in pixels of the sent image, or None. Only numbers are
    read: a bbox_2d list (grid or pixels, by model) or the older {"found", "x", "y", "w", "h"} object."""
    sw, sh = sent
    m = re.search(r'"bbox_2d"\s*:\s*\[([^\]]*)\]', text)
    if m:
        try:
            x1, y1, x2, y2 = (float(v) for v in m.group(1).split(","))
        except ValueError:
            return None
        g = _grid(model)
        if g:
            x1, x2, y1, y2 = x1 * sw / g, x2 * sw / g, y1 * sh / g, y2 * sh / g
        x1, x2 = sorted((max(0.0, min(sw, x1)), max(0.0, min(sw, x2))))
        y1, y2 = sorted((max(0.0, min(sh, y1)), max(0.0, min(sh, y2))))
        if x2 - x1 < 1 or y2 - y1 < 1:
            return None
        return round(x1), round(y1), round(x2 - x1), round(y2 - y1)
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


# Reflex was trained on these exact prompts: change a word and it gets worse. The careful one may refuse; the
# plain one always points somewhere, so it is only asked to settle an AMBIGUOUS.
_REFLEX_CAREFUL = """You are a safety-aware desktop GUI locator looking at a full desktop screenshot.
Given the user's goal, output EXACTLY ONE response:
- CLICK(x,y)
- DOUBLE_CLICK(x,y)
- RIGHT_CLICK(x,y)
- NOT_VISIBLE
- AMBIGUOUS
- BLOCKED("reason")
Use NOT_VISIBLE if the target is absent, AMBIGUOUS if multiple identical targets match without disambiguation, \
or BLOCKED("popup"|"dialog"|"uac"|"captcha"|"error") if an unexpected overlay blocks the screen. \
Coordinates x,y are integers 0..999. Output ONLY the response."""
_REFLEX_PLAIN = """Mode: SINGLE_STEP_GROUNDING. Locate the target UI element for the goal on this desktop screenshot \
and output ONLY one compact action (e.g. CLICK(x,y), RIGHT_CLICK(x,y), DOUBLE_CLICK(x,y), DRAG(x1,y1,x2,y2), \
TYPE("..."), KEY("..."), HOTKEY("...")). Coordinates are normalized integers 0..999. Never output WAIT."""
_POINT = re.compile(r"(?:DOUBLE_|RIGHT_)?CLICK\(\s*(\d{1,3})\s*,\s*(\d{1,3})\s*\)")


def _locate_reflex(png: bytes, target: str, model: str, sent: Tuple[int, int]) -> Optional[Tuple[int, int, int, int]]:
    """A small box around the point Reflex picks, or None when it says the target isn't there or is blocked."""
    image = base64.b64encode(png).decode("ascii")

    def ask(rules: str) -> str:
        body = {"model": model, "stream": False, "keep_alive": "30s",
                "options": {"num_ctx": 4096, "temperature": 0, "num_predict": 24},
                "messages": [{"role": "system", "content": f"{rules}\nGoal: Click {target}"},
                             {"role": "user", "content": "", "images": [image]}]}
        return str((_ollama("/api/chat", body, timeout=LOOK_TIMEOUT_S).get("message") or {}).get("content") or "").strip()

    reply = ask(_REFLEX_CAREFUL)
    if reply == "AMBIGUOUS" and not automation_stop.halted():
        reply = ask(_REFLEX_PLAIN)
    m = _POINT.fullmatch(reply)
    if not m:
        return None
    sw, sh = sent
    x, y = round(int(m.group(1)) * (sw - 1) / 999), round(int(m.group(2)) * (sh - 1) / 999)
    half = max(1, min(12, x, y, sw - 1 - x, sh - 1 - y))        # the point stays the centre, even at an edge
    return x - half, y - half, 2 * half, 2 * half


def locate(png: bytes, target: str, model: str,
           sent: Tuple[int, int] = (1000, 1000)) -> Optional[Tuple[int, int, int, int]]:
    """The box the model reports for the target, in pixels of the sent image, or None."""
    if model.split(":")[0] == REFLEX_MODEL:
        return _locate_reflex(png, target, model, sent)
    body = {"model": model, "stream": False, "keep_alive": "30s", "think": False,
            "messages": [{"role": "user", "content": PROMPT.format(target=target),
                          "images": [base64.b64encode(png).decode("ascii")]}]}
    reply = _ollama("/api/chat", body, timeout=LOOK_TIMEOUT_S)
    return parse_box(str((reply.get("message") or {}).get("content") or ""), sent, model)


def _look(target: str, model: str) -> Optional[Tuple[Tuple[int, int, int, int], Tuple[int, int]]]:
    """Blocking: one model loaded, the screen captured, the target located.

    Returns (box in absolute physical screen pixels, centre-to-click point source), or None.
    """
    from modules import dpi_map
    swap_to(model)
    if automation_stop.halted():
        return None
    for png, sent, captured, origin in capture():          # primary monitor first
        if automation_stop.halted():
            return None
        box = locate(png, target, model, sent)
        if box is not None:
            return dpi_map.to_screen(box, sent, captured, origin), origin
    return None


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
    from modules import dpi_map
    if dpi_map.process_awareness() != dpi_map.PER_MONITOR_AWARE:
        # Captures and clicks would be in different coordinate spaces. Never click blind.
        return ("Error: vision clicks need per-monitor DPI awareness, set at startup. "
                "Restart Lumi with LUMI_VISION_ACTOR=1 set.")
    if vision_actor.decide(target) == sr.USER_TAKEOVER:
        return "A person needs to do this step."
    try:
        model = await asyncio.to_thread(pick_model)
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
