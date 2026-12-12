"""
Chat channels (Lumi Duet): #general, #research, #coding and #gaming, each with its own chat
history, while her long-term memory (ChromaDB) and her mood stay the same in all of them.

How: the open channel's messages are the live chat history (`signals.history`, saved to
data/logs/chat_history.json as before), so chat, voice, the web app, Lumi Island and Discord all
just work. Switching stores the open channel's messages in SQLite (`channel_history` in
data/tasks/duet_tasks.db) and puts the other channel's messages in their place. Memories she
saves in any channel can come up in every channel.

Each channel other than #general adds one line to her system prompt saying what it's for.

Switch with the channel bar on the web chat or Island's chat tab, or `!channel coding`. Not while
she's answering (it would split her reply from your message).
"""

from __future__ import annotations

import asyncio
import re
import threading
from typing import Optional, Tuple

from modules.injection import Injection
from modules.module import Module

CHANNELS = ("general", "research", "coding", "gaming")
TOPICS = {
    "general": "",
    "research": ("You're in the #research channel: the user wants to look into things properly. "
                 "Be thorough, say where facts come from when you looked them up, and say when "
                 "you're not sure."),
    "coding": ("You're in the #coding channel: the user wants to talk code. Be precise and "
               "concrete, use code blocks, and don't pad answers."),
    "gaming": ("You're in the #gaming channel: games, playing together and banter. Keep it "
               "light and playful."),
}
ICONS = {"general": "💬", "research": "🔎", "coding": "⌨", "gaming": "🎮"}
_BUSY_FLAGS = ("AI_thinking", "AI_speaking", "agent_turn_active", "in_agent_turn")

_lock = threading.RLock()
_store = None
_active: Optional[str] = None


def store():
    global _store
    from modules import duet_agent
    if duet_agent._agent is not None:
        return duet_agent._agent.store
    if _store is None:
        _store = duet_agent.Store()
    return _store


def reset_for_tests(s=None) -> None:
    global _store, _active
    _store, _active = s, None


def normalize(name) -> Optional[str]:
    name = re.sub(r"^#", "", str(name or "").strip().lower())
    return name if name in CHANNELS else None


def active() -> str:
    global _active
    if _active is None:
        try:
            _active = normalize(store().meta("chat_channel")) or "general"
        except Exception:
            _active = "general"
    return _active


def listing() -> list:
    cur = active()
    try:
        updated = store().channel_updated()
    except Exception:
        updated = {}
    return [{"name": n, "icon": ICONS[n], "active": n == cur, "updated": updated.get(n)} for n in CHANNELS]


def busy(signals) -> bool:
    return any(getattr(signals, f, False) for f in _BUSY_FLAGS)


def switch(signals, name, force: bool = False) -> Tuple[bool, str]:
    """Open another channel: the open one's messages are stored, the other's become the chat."""
    global _active
    target = normalize(name)
    if target is None:
        return False, f"There's no #{str(name or '').strip('#')} channel. Channels: " + \
            ", ".join(f"#{c}" for c in CHANNELS)
    with _lock:
        cur = active()
        if target == cur:
            return True, f"We're already in #{cur}."
        if not force and busy(signals):
            return False, "Wait until I've finished answering, then switch."
        s = store()
        s.save_channel_history(cur, list(signals.history))
        signals.history = s.channel_history(target)
        s.set_meta("chat_channel", target)
        _active = target
        try:
            signals.save_history()
        except Exception:
            pass
    try:
        from modules import hitl_server
        hitl_server.broadcast_threadsafe({"type": "channel_update", "channel": target})
    except Exception:
        pass
    print(f"\033[90m[Channels] #{cur} -> #{target}\033[0m")
    n = sum(1 for m in signals.history if isinstance(m, dict) and m.get("role") in ("user", "assistant"))
    return True, f"Switched to #{target}" + (f" ({n} messages)." if n else ". It's a fresh start here.")


def topic_line() -> str:
    text = TOPICS.get(active(), "")
    return f"=== CHANNEL ===\n{text}\n=== END CHANNEL ===" if text else ""


class ChannelHint(Module):
    """Adds the open channel's one-line purpose to her chat prompt (nothing in #general)."""

    def get_prompt_injection(self):
        return Injection(topic_line(), 60)


def command(signals, arg: str) -> str:
    """!channel lists them; !channel <name> switches. The command itself isn't carried over."""
    name = arg.strip()
    if not name:
        cur = active()
        return "Channels: " + " · ".join(f"[#{c}]" if c == cur else f"#{c}" for c in CHANNELS) + \
            ". `!channel <name>` switches."
    hist = signals.history
    if hist and isinstance(hist[-1], dict) and str(hist[-1].get("content", "")).lower().startswith("!channel"):
        hist.pop()                       # the command stays out of both channels
    ok, msg = switch(signals, name, force=True)
    return msg


# ----------------------------------------------------------------------------------------------
# web app and Lumi Island
# ----------------------------------------------------------------------------------------------
_signals = None


def register(router, server) -> None:
    """GET /api/channels, POST /api/channels {channel}. Logged in; the phone may switch too."""
    from aiohttp import web
    from modules.socketIO import _json_error

    async def get_list(request):
        if not server._current_user(request):
            return _json_error(401, "Not logged in.")
        return web.json_response({"active": active(), "channels": listing()})

    async def post_switch(request):
        if not server._origin_ok(request):
            return _json_error(403, "Bad origin.")
        if not server._current_user(request):
            return _json_error(401, "Not logged in.")
        try:
            body = await request.json()
        except Exception:
            body = {}
        body = body if isinstance(body, dict) else {}
        ok, why = server._require_csrf(request, body)
        if not ok:
            return _json_error(403, why)
        loop = asyncio.get_running_loop()
        ok, msg = await loop.run_in_executor(None, switch, server.signals, body.get("channel"))
        if not ok:
            return _json_error(409 if "Wait" in msg else 400, msg)
        return web.json_response({"ok": True, "message": msg, "active": active(), "channels": listing()})

    router.add_get("/api/channels", get_list)
    router.add_post("/api/channels", post_switch)


def install_island(signals) -> None:
    """channels (list) and channel_switch for Lumi Island's chat tab."""
    from modules import hitl_server

    async def list_h(ws, data):
        await hitl_server.send(ws, {"type": "channels", "id": data.get("id"),
                                    "active": active(), "channels": listing()})

    async def switch_h(ws, data):
        loop = asyncio.get_running_loop()
        ok, msg = await loop.run_in_executor(None, switch, signals, data.get("channel"))
        await hitl_server.send(ws, {"type": "channel_ack", "id": data.get("id"), "ok": ok,
                                    "message": msg, "active": active(), "channels": listing()})

    hitl_server.register_handler("channels", list_h)
    hitl_server.register_handler("channel_switch", switch_h)
