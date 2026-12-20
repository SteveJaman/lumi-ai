"""
Voice conversation hands work to the agent on demand, and the Alt chord (or "stop") cancels it.

Only a clear request for tools goes to the agent (wants_agent). Everything else stays in the fast
conversation path, so a question never starts a tool run by accident. While an agent run is open,
request_cancel() asks it to stop; the harness checks cancel_requested() between steps.

The agent run itself is the existing harness path. This module only tracks whether one is open and
whether someone asked it to stop. Nothing here runs a tool.
"""

from __future__ import annotations

import re
import threading
from typing import Optional

_lock = threading.Lock()
_running = False
_cancel = threading.Event()
_why = ""

# Explicit prefixes: the user is asking for agent work in plain words.
_PREFIX = re.compile(r"^\s*(?:lumi[,:\s]+)?(?:agent|use (?:the )?agent|agent mode)\s*[:,\-]\s*", re.I)
# Said outright: "use your tools", "remind me", "set a timer". These are tool requests on their own.
_EXPLICIT = re.compile(r"\b(use (?:your|the) tools|use agent mode|remind me|set (?:a|an) (?:timer|reminder|alarm))\b", re.I)
# Clear requests for tools: an action verb plus something on the PC, the web or an account.
_VERB = re.compile(r"\b(go find|find me|look up|search (?:for|my)|open|play|send|email|reply|book|buy|order|"
                   r"create|make a|set (?:a|an) (?:timer|reminder|alarm)|remind me|check my|run|install|"
                   r"download|upload|delete|move|rename|organi[sz]e|use your tools|use the tools)\b", re.I)
_TOOL_TARGET = re.compile(r"\b(my (?:files?|folder|email|inbox|calendar|spotify|browser|firefox|computer|pc|desktop|"
                          r"documents?|downloads?|tabs?|youtube|account)|the (?:web|internet|browser|firefox)|"
                          r"youtube|spotify|google|calendar|inbox|file|folder|website|flight|hotel|price)\b", re.I)
_QUESTION = re.compile(r"\?\s*$|^\s*(?:what|why|how|who|when|where|is|are|do|does|can you explain|tell me)\b", re.I)


def wants_agent(text: str) -> bool:
    """True for a clear request to do something with tools. False for chat, questions and small talk."""
    t = " ".join(str(text or "").split())
    if not t or len(t) > 400:
        return False
    if _PREFIX.match(t) or _EXPLICIT.search(t):
        return True
    if _QUESTION.search(t) and not re.match(r"^\s*(?:can|could|would|will) you\b", t, re.I):
        return False
    return bool(_VERB.search(t) and _TOOL_TARGET.search(t))


def strip_prefix(text: str) -> str:
    """The request without the leading "agent:" (the agent gets the plain task)."""
    return _PREFIX.sub("", " ".join(str(text or "").split()), count=1)


def agent_running() -> bool:
    return _running


def begin() -> None:
    """The harness run is starting: clear any old cancel, mark it open."""
    global _running, _why
    with _lock:
        _running = True
        _why = ""
        _cancel.clear()


def end() -> None:
    global _running
    with _lock:
        _running = False
        _cancel.clear()


def request_cancel(why: str = "") -> bool:
    """Ask the open agent run to stop after its current step. False when nothing is running."""
    global _why
    with _lock:
        if not _running:
            return False
        _why = why
        _cancel.set()
    return True


def cancel_requested() -> bool:
    return _cancel.is_set()


def cancelled_by() -> Optional[str]:
    return _why if _cancel.is_set() else None


def is_stop_phrase(text: str) -> bool:
    """"stop", "cancel that": cancels agent work when a run is open, nothing otherwise."""
    t = " ".join(str(text or "").split()).strip(" .!?,").lower()
    return t in ("stop", "stop it", "cancel", "cancel that", "cancel it", "never mind", "stop that", "lumi stop", "lumi cancel")
