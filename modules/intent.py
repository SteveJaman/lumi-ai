"""
Intent for one chat or voice message (Phase 2): does it need the agent, a direct command, or just a reply?

    fastpath     a clear command or sum that runs with no model: the Firefox video/browser
                 commands (modules/firefox_control.py) and exact arithmetic (modules/quick_math.py)
    agent_goal   a request to do something with tools: files, mail, calendar, music, browser,
                 timers, a computer. No magic phrase is needed; "use your tools" still works
    chat         everything else, answered as conversation

Deterministic on purpose: the rules are short, testable and cost no model call. A question
("how do I ...?") is chat, even if it names a tool target. An ambiguous message is chat, so a
wrong guess never starts a run the user didn't ask for; the user can always say "agent:".
"""

from __future__ import annotations

import re

from modules import voice_handoff

# Imperative verbs that ask for an action (not a chat opener like "tell me").
_ACTION_VERB = re.compile(
    r"^\s*(?:(?:please|lumi|hey lumi|can you|could you|would you|will you)[,:\s]+)*"
    r"(list|show me|show|open|find|search|look up|create|make|write|save|delete|remove|move|rename|copy|"
    r"download|send|email|check|run|start|play|pause|resume|skip|set|schedule|remind|book|order|fix|install|"
    r"organize|sort|summari[sz]e|read|add|play|turn (?:on|off)|close|switch|mute|unmute|shut down|restart)\b",
    re.I)
# Words that make the target a tool target (a file, mail, calendar, music, a page, a timer, the PC).
_TARGET = re.compile(
    r"\b(files?|folders?|documents?|downloads?|desktop|pc|computer|screen|window|windows|app|apps|program|"
    r"email|emails|mail|inbox|gmail|calendar|meeting|event|schedule|spotify|music|song|songs|playlist|album|"
    r"video|videos|youtube|browser|tabs?|pages?|websites?|site|google|web|internet|timer|timers|reminder|"
    r"alarm|job|jobs|application|resume|repo|repository|git|code|terminal|command|weather|news|score|scores|"
    r"price|prices|deal|deals|flight|hotel|account|screenshot)\b", re.I)
# A question is chat, even when it names a tool target.
_QUESTION = re.compile(r"\?\s*$|^\s*(?:what|why|how|who|when|where|is|are|do|does|did|was|were|"
                       r"tell me|explain|should|would it|could it)\b"
                       r"|^\s*(?:can|could|would) you (?:tell|explain|describe|help me understand)\b", re.I)


def _fastpath(text: str) -> bool:
    try:
        from modules import firefox_control
        if firefox_control.direct_command(text) is not None:
            return True
    except Exception:
        pass
    try:
        from modules import quick_math
        if quick_math.solve(text) is not None:
            return True
    except Exception:
        pass
    return False


def classify(text: str) -> str:
    """'fastpath', 'agent_goal' or 'chat' for one message."""
    t = " ".join(str(text or "").split())
    if not t or len(t) > 400:
        return "chat"
    if _fastpath(t):
        return "fastpath"
    if voice_handoff._PREFIX.match(t) or voice_handoff._EXPLICIT.search(t):   # "agent:", "remind me", ...
        return "agent_goal"
    if _QUESTION.search(t):
        return "chat"
    if voice_handoff.wants_agent(t) or (_ACTION_VERB.match(t) and _TARGET.search(t)):
        return "agent_goal"
    return "chat"
