"""
Screen vision in chat mode (no !agent_on needed).

Two ways in:
  - The user asks outright ("Lumi, what's on my screen?"): MultiModal looks before
    the reply, no approval, as before (asks_for_screen).
  - The message only hints at the screen ("why is this erroring?"): the chat model is
    offered ONE tool, capture_screen_context, and may call it; that call asks for
    approval like it does in agent mode (might_need_screen, TOOLS).

Chat mode gets nothing else: CHAT_TOOL_NAMES is the whole allowlist, and any other
tool name the chat model writes is refused (run_command, write_file, ... stay
agent-only). Every look uses the same vision model and keep_alive as agent mode
(modules/screen_context.py), so the VLM loads on demand and leaves VRAM after 30 s.

    LUMI_CHAT_VISION=0   turns the chat tool off (explicit asks still work).
"""

from __future__ import annotations

import os
import re

from modules import screen_context, screen_tool

TOOL_NAME = screen_tool.TOOL_NAME
TOOLS = [s for s in screen_tool.TOOL_SCHEMAS if s["function"]["name"] == TOOL_NAME]
CHAT_TOOL_NAMES = frozenset({TOOL_NAME})

# "Lumi, ..." / "hey lumi ..." in front of the request.
_ADDRESS = re.compile(r"^\s*(?:hey|hi|ok|okay|yo)?[\s,]*lumi\b[\s,:!.-]*", re.IGNORECASE)
_EXPLICIT = re.compile(
    r"\b(look|see|check|view|glance|describe|tell|read|showing|open|what)\b.{0,45}"
    r"\b(screen|monitor|display|desktop)\b",
    re.IGNORECASE,
)
# Phrases that point at something on screen; only then is the tool offered. Kept
# narrow on purpose: the chat model calls the tool whenever it is offered (even for
# "tell me a joke"), so bare "see" or "look" ("see you later") must not offer it.
_HINT = re.compile(
    r"\b(screen|monitor|display|desktop)\b"
    r"|\b(this|that) (error|page|window|tab|popup|dialog|message box|warning)\b"
    r"|\blook(ing)? at (this|that)\b|\bsee (this|that)\b"
    r"|\bwhat i'?m (looking at|doing|seeing|working on)\b|\b(on|right) here\b",
    re.IGNORECASE,
)


def enabled() -> bool:
    return os.environ.get("LUMI_CHAT_VISION", "1").strip().lower() not in ("0", "false", "off", "no")


def strip_address(text: str) -> str:
    return _ADDRESS.sub("", text or "", count=1)


def asks_for_screen(text: str) -> bool:
    """The message asks outright to look at the screen."""
    return bool(_EXPLICIT.search(strip_address(text)))


def might_need_screen(text: str) -> bool:
    """The message hints that a look could help, so the chat model gets the tool."""
    return bool(_HINT.search(text or ""))


def allowed(name: str) -> bool:
    return name in CHAT_TOOL_NAMES


def look(question: str = "", capture=screen_context.capture_screen_context) -> str:
    """One look at the screen, described by the vision model (agent mode's model and
    keep_alive). Blocking; call from an executor. Never raises."""
    try:
        from modules.multimodal import _vlm_output_safe
    except Exception:                           # mss/PIL missing: skip the filter import only
        _vlm_output_safe = lambda s: bool(s)    # noqa: E731
    try:
        seen = (capture(question[:300]) or "").strip()
    except Exception as e:
        return f"Error: couldn't look at the screen ({type(e).__name__})."
    if not seen or not _vlm_output_safe(seen):
        return "The vision model gave no usable description of the screen."
    from modules import perception
    perception.note("screen", "look", seen, silent=True)      # you're getting an answer already; her sister knows too
    return f"[FROM SCREEN]\n{seen}\n[END FROM SCREEN]"
