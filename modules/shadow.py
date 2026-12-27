"""Lux: Lumi's bratty little sister (LUX.md, her past in LUX_LORE.md).

- `!lux_on` / `!lux_off` (or the Island Home toggle) swap the chat persona prompt for
  LUX.md. Same model as Lumi (whatever the router picked for the turn), only the
  system prompt changes, so no second model is loaded. Agent turns keep Lumi's rules.
- Interjections: while Lux is off, after Lumi writes a chat reply there's a small chance
  (5%, `chance`) that Lux butts in with one snarky sentence about it, on the same model.
  It's one short call after Lumi's reply is written (never while she generates), with a
  cooldown, never in Gaming Mode, and spoken in Lux's own voice between or after Lumi's
  sentences (TTS takes it from the same queue, so voices never overlap).
- While Lux is on: her voice (when one is set) speaks every line, and Lumi Island switches to
  a red-dark accent and tints the floating pet. VTube Studio is not tinted.

State: data/tasks/shadow_state.json {"active", "voice", "chance", "cooldown_s"}.
`LUMI_SHADOW_INTERJECT=0` turns interjections off.
"""

from __future__ import annotations

import json
import os
import random
import re
import threading
import time
from typing import Any, Callable, Dict, Optional

from constants import DATA_ROOT, WORKSPACE_ROOT

STATE_PATH = os.path.join(DATA_ROOT, "tasks", "shadow_state.json")
PERSONA_PATH = os.path.join(WORKSPACE_ROOT, "LUX.md")
LORE_PATH = os.path.join(WORKSPACE_ROOT, "LUX_LORE.md")
DEFAULTS = {"active": False, "duo": False, "voice": "", "chance": 0.05, "cooldown_s": 180}
MODES = ("lumi", "duo", "shadow")             # who is in the chat: her, both, her other half
MAX_WORDS = 30

_lock = threading.Lock()
_hooks: Dict[str, Any] = {"push": None, "vts": None, "signals": None}
_last_interjection = {"at": 0.0}


class VoiceLine(str):
    """A line for the TTS queue that carries its own Fish Audio voice."""
    reference_id: str = ""
    speaker: str = ""
    beat = None                     # seconds after the line before it ends; below zero: she starts that much before
    cut_in: bool = False            # she talks over whoever is speaking, who then trails off


def voice_line(text: str, reference_id: str, speaker: str = "shadow", delivery=None, part: int = 0, beat=None,
               cut_in: bool = False) -> VoiceLine:
    """delivery/part: which sentence of which Duo line this is (modules/heard.py Delivery)."""
    v = VoiceLine(text)
    v.reference_id = reference_id or ""
    v.speaker, v.beat, v.cut_in = speaker, beat, cut_in
    if delivery is not None:
        v.delivery, v.part = delivery, part
    return v


# ---- state ----
def load() -> Dict[str, Any]:
    try:
        with open(STATE_PATH, encoding="utf-8") as f:
            data = json.load(f)
        return {**DEFAULTS, **{k: data[k] for k in DEFAULTS if k in data}}
    except (OSError, ValueError, TypeError):
        return dict(DEFAULTS)


def _save(state: Dict[str, Any]) -> None:
    os.makedirs(os.path.dirname(STATE_PATH), exist_ok=True)
    tmp = STATE_PATH + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(state, f)
    os.replace(tmp, STATE_PATH)


def active() -> bool:
    """Lux is on. LUMI_SHADOW=0 forces it off (tests/conftest.py does)."""
    if os.environ.get("LUMI_SHADOW", "1") == "0":
        return False
    return bool(load().get("active"))


def duo_on() -> bool:
    """Both of them in the chat (modules/duo.py)."""
    if os.environ.get("LUMI_SHADOW", "1") == "0":
        return False
    s = load()
    return bool(s.get("duo")) and not s.get("active")


def mode() -> str:
    return "shadow" if active() else "duo" if duo_on() else "lumi"


def voice_id() -> str:
    return str(load().get("voice") or "")


def state_message() -> Dict[str, Any]:
    s = load()
    return {"type": "shadow_state", "active": bool(s["active"]), "voice": bool(s["voice"]), "mode": mode()}


def set_active(on: bool) -> Dict[str, Any]:
    if not isinstance(on, bool):
        raise ValueError("active must be true or false.")
    with _lock:
        s = load()
        s["active"] = on
        if on:
            s["duo"] = False
        _save(s)
    _apply_look(on)
    return state_message()


def set_mode(name: str) -> Dict[str, Any]:
    if name not in MODES:
        raise ValueError("mode must be lumi, duo or shadow.")
    with _lock:
        s = load()
        s["active"], s["duo"] = name == "shadow", name == "duo"
        _save(s)
    _apply_look(name == "shadow")
    return state_message()


def set_voice(ref: str) -> None:
    with _lock:
        s = load()
        s["voice"] = (ref or "").strip()
        _save(s)


def _apply_look(on: bool) -> None:
    """Island accent + pet tint (pushed), VTube Studio tint."""
    push = _hooks.get("push")
    if push:
        try:
            push(state_message())
        except Exception:
            pass


def bind(signals=None, modules=None, push: Optional[Callable] = None) -> None:
    """Called at boot: the signals (for interjections), the VTube Studio module, the Island push."""
    if signals is not None:
        _hooks["signals"] = signals
    if push is not None:
        _hooks["push"] = push
    for m in modules or ():
        if m.__class__.__name__ == "VtubeStudio":
            _hooks["vts"] = m


# ---- the persona ----
def persona_prompt(host_name: str, plain: bool = False) -> str:
    """Her character (LUX.md without the settings). plain: nothing added, for modules/conversation.py."""
    try:
        with open(PERSONA_PATH, encoding="utf-8") as f:
            text = f.read()
    except OSError:
        text = "You are Lux, Lumi's bratty little sister. Keep it playful."
    text = re.sub(r"(?ms)^##\s+(?:Duo Pacing|Prosody)\s*$.*?(?=^##\s|\Z)", "", text)   # settings, not persona
    if plain:
        return re.sub(r"(?m)\A# .*\n+", "", text.replace("{host}", host_name or "the user").strip())
    return (text.replace("{host}", host_name or "the user").strip()
            + f"\n\nYou are talking with {host_name}. Messages from them are labelled as theirs; "
              "reply only as Lux, in first person.")


def lore_block(host_name: str) -> str:
    """Her past, for turns about it (the chat prompt leaves it out to stay small)."""
    try:
        with open(LORE_PATH, encoding="utf-8") as f:
            body = f.read().replace("{host}", host_name or "the user").strip()
    except OSError:
        return ""
    return f"=== YOUR PAST (facts about you; tell it in your own words) ===\n{body}\n=== END YOUR PAST ===" if body else ""


# ---- commands ----
def command(arg: str) -> str:
    """!lux_on, !lux_off, !lux (status), !lux voice <id|name|off>. The !shadow forms still work."""
    arg = (arg or "").strip()
    low = arg.lower()
    if low in ("on", "_on"):
        set_active(True)
        return "[sarcastic] Finally, MY turn. Lux is on, and no, she can't have it back yet."
    if low in ("off", "_off"):
        set_active(False)
        return "Lux is off. I'm back, and I'm not apologising for her."
    if low.startswith("voice"):
        want = arg[5:].strip()
        if not want or want.lower() == "off":
            set_voice("")
            return "Lux now uses Lumi's voice."
        try:
            from modules import voices
            found = voices.find(want) if hasattr(voices, "find") else None
        except Exception:
            found = None
        ref = (found or {}).get("id") if isinstance(found, dict) else None
        ref = ref or (want if re.fullmatch(r"[0-9a-f]{32}", want) else "")
        if not ref:
            return "I couldn't find that voice. Use a saved voice's name or its 32-character Fish Audio id."
        set_voice(ref)
        return "Lux has her own voice now."
    s = load()
    return (f"Lux is {'on' if s['active'] else 'off'}. Interjections: "
            f"{int(float(s['chance']) * 100)}% after a reply, at most every {int(s['cooldown_s'])} s. "
            f"Voice: {'her own' if s['voice'] else 'Lumi’s'}. "
            "!lux_on, !lux_off, !lux voice <name|id|off>.")


# ---- interjections ----
def _gaming(signals) -> bool:
    try:
        from modules import gaming_mode
        return bool(gaming_mode.is_enabled())
    except Exception:
        return bool(getattr(signals, "gaming_mode", False))


def should_interject(state: Dict[str, Any], now: float, roll: float, gaming: bool, cloud: bool) -> bool:
    if os.environ.get("LUMI_SHADOW_INTERJECT", "1") == "0":
        return False
    if state.get("active") or state.get("duo") or gaming or cloud:
        return False
    if now - _last_interjection["at"] < float(state.get("cooldown_s") or 0):
        return False
    return roll < float(state.get("chance") or 0)


def clean_line(text: str) -> str:
    t = re.sub(r"<think>.*?</think>", "", text or "", flags=re.S).strip()
    t = re.sub(r"^\s*(lux|shadow\s*lumi|shadow)\s*:\s*", "", t, flags=re.I).strip().strip('"\u201c\u201d')
    first = re.split(r"(?<=[.!?])(?!(?<=\.\.)\s+[a-z])\s+", " ".join(t.split()))[0] if t else ""
    words = first.split()
    return " ".join(words[:MAX_WORDS]) if words else ""


def maybe_interject(signals, model: str, lumi_reply: str, user_text: str, cloud: bool = False,
                    chat_fn: Optional[Callable] = None, roll: Optional[float] = None,
                    now: Optional[float] = None, block: bool = False) -> bool:
    """Roll for an interjection after Lumi's reply; True if one was started."""
    text = (lumi_reply or "").strip()
    if not text or text == "..." or text.startswith("Something went wrong"):
        return False                       # nothing to mock, or an error she shouldn't joke about
    now = time.time() if now is None else now
    roll = random.random() if roll is None else roll
    state = load()
    if not should_interject(state, now, roll, _gaming(signals), cloud):
        return False
    _last_interjection["at"] = now
    t = threading.Thread(target=_interject, args=(signals, model, lumi_reply, user_text, state, chat_fn),
                         name="shadow-interjection", daemon=True)
    t.start()
    if block:
        t.join(60)
    return True


def _interject(signals, model, lumi_reply, user_text, state, chat_fn=None):
    from constants import HOST
    host = getattr(HOST, "name", "the user")
    messages = [
        {"role": "system", "content": persona_prompt(host)},
        {"role": "user", "content": (
            f"{host} said: {user_text[:300]}\nYour big sister Lumi answered: {lumi_reply[:500]}\n\n"
            "Butt in with ONE short snarky sentence about that, to Lumi or to "
            f"{host}. Only the sentence, no name label.")},
    ]
    try:
        signals.duo_thinking = "shadow"          # the chats and the pet name Lux while she writes
    except Exception:
        pass
    try:
        if chat_fn is None:
            from modules.llm_providers import chat_sync
            chat_fn = lambda m: chat_sync(model, m, think=False, keep_alive="5m",   # noqa: E731
                                           options={"temperature": 0.9, "num_predict": 60})
        resp = chat_fn(messages)
        line = clean_line(getattr(resp, "content", "") or "")
    except Exception as e:
        print(f"\033[90m[Lux] interjection skipped: {type(e).__name__}\033[0m")
        return
    finally:
        try:
            signals.duo_thinking = ""
        except Exception:
            pass
    if not line:
        return
    print(f"\n\033[1m\033[91mLux:\033[0m {line}")
    try:
        signals.history.append({"role": "assistant", "content": line,
                                "source": "shadow", "speaker": "shadow"})
    except Exception:
        pass
    q = getattr(signals, "tts_queue", None)
    if q is not None:
        q.put(voice_line(line, state.get("voice") or ""))


# ---- Island handlers ----
def _is_remote(ws) -> bool:
    try:
        from modules import hitl_server
        return ws in getattr(hitl_server._server, "_remote_clients", ())
    except Exception:
        return False


def install(reg, send, push) -> None:
    """shadow_get (any island) and shadow_set (this PC's island only)."""
    _hooks["push"] = push

    async def shadow_get(ws, data):
        await send(ws, {**state_message(), "id": data.get("id")})

    async def shadow_set(ws, data):
        reply = {"type": "shadow_state", "id": data.get("id")}
        if _is_remote(ws):
            await send(ws, {**reply, "error": "Only Lumi Island on this PC can change this."})
            return
        try:
            state = set_mode(data["mode"]) if "mode" in data else set_active(data.get("active"))
            await send(ws, {**reply, **state})
        except ValueError as e:
            await send(ws, {**reply, "error": str(e)})

    reg("shadow_get", shadow_get)
    reg("shadow_set", shadow_set)
