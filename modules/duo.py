"""Duo: Lumi and Lux in the same conversation.

In Duo mode (the chat's Lumi / Duo / Lux switch) Lux answers after every chat reply,
and Lumi sometimes comes back at her; a message that starts with her name goes to her alone.
`!duo <topic>` lets the two of them talk it out. Every line is one short call on the model
already in use, shown in chat under its speaker and spoken in that speaker's voice, one after
the other. A new message from you, barge-in, `!duo stop` or leaving Duo ends it.
"""

from __future__ import annotations

import os
import random
import re
import threading
import time
from typing import Any, Callable, Dict, List, Optional

from modules import shadow

NAMES = {"lumi": "Lumi", "shadow": "Lux"}
COMEBACK_CHANCE = 0.5
BANTER_LINES = 6
MAX_WORDS = 45
_ADDRESSED = re.compile(r"^\s*(?:(?:hey|yo|ok|okay)[\s,]+)?(?:lux|shadow(?:\s+lumi)?|evil\s+lumi)\b(?=\s*[,:!?]|\s*$|\s+(?:what|how|why|do|are|can|will|tell|you)\b)",
                        re.I)
_run = {"n": 0}                   # a newer conversation (or stop) retires the older one
_lock = threading.Lock()


def addressed_to_shadow(text: str) -> bool:
    return bool(_ADDRESSED.match(text or ""))


def speaker_of(msg: Dict[str, Any]) -> str:
    return "shadow" if msg.get("speaker") == "shadow" else "lumi"


def transcript(history: List[Dict[str, Any]], host: str, n: int = 10) -> str:
    lines = []
    for m in history:
        role, text = m.get("role"), m.get("content")
        if (role not in ("user", "assistant") or m.get("hidden") or not isinstance(text, str)
                or m.get("source") in ("command", "sdk_event", "watchdog_event", "announce_event", "stream")):
            continue
        who = host if role == "user" else NAMES[speaker_of(m)]
        text = re.sub(r"^\[(?:Shadow Lumi|Lux)\]\s*", "", text).strip()
        if text:
            lines.append(f"{who}: {text[:400]}")
    return "\n".join(lines[-n:])


def persona(speaker: str, host: str) -> str:
    if speaker == "shadow":
        base = shadow.persona_prompt(host)
    else:
        from constants import build_chat_system_prompt
        base = build_chat_system_prompt(host, examples=False)
    other = NAMES["lumi" if speaker == "shadow" else "shadow"]
    return (f"{base}\n\nThis is a three-way conversation: {host}, you, and {other} ({'your big sister' if speaker == 'shadow' else 'your little sister'}, a "
            f"separate voice). Speak only your own line as {NAMES[speaker]}. Never write {other}'s or "
            f"{host}'s lines. Talk to {other} directly, as \"you\": when the topic is which of you, "
            f"it means you and {other}, not {host}. Call {host} by name or \"they\".")


def clean(text: str, speaker: str, host: str) -> str:
    """One speaker's line: no thinking, no name label, nothing written for someone else."""
    t = re.sub(r"<think>.*?</think>", "", text or "", flags=re.S).strip()
    own = r"(?:lux|shadow(?:\s+lumi)?)" if speaker == "shadow" else r"lumi"
    t = re.sub(rf"^\s*\**{own}\**\s*:\s*", "", t, flags=re.I)
    others = [re.escape(host), r"(?:lux|shadow(?:\s+lumi)?)" if speaker == "lumi" else r"lumi"]
    t = re.split(rf"(?:^|\n)\s*\**(?:{'|'.join(others)})\**\s*:", t, flags=re.I)[0]
    t = " ".join(t.split()).strip('"“” ')
    kept, words = [], 0
    for sentence in re.split(r"(?<=[.!?])\s+", t):
        count = len(sentence.split())
        if kept and (words + count > MAX_WORDS or len(kept) >= 2):
            break
        kept.append(" ".join(sentence.split()[:MAX_WORDS]))
        words += count
    return " ".join(k for k in kept if k).strip()


def _host() -> str:
    from constants import HOST
    return getattr(HOST, "name", "the user")


def say(speaker: str, signals, model: str, instruction: str, chat_fn: Optional[Callable] = None) -> str:
    host = _host()
    messages = [
        {"role": "system", "content": persona(speaker, host)},
        {"role": "user", "content": f"The conversation so far:\n{transcript(list(signals.history), host)}\n\n"
                                    f"{instruction} One or two short sentences, only your line."},
    ]
    try:
        if chat_fn is None:
            from modules.llm_providers import chat_sync
            chat_fn = lambda m: chat_sync(model, m, think=False, keep_alive="5m",   # noqa: E731
                                          options={"temperature": 0.9, "num_predict": 110})
        return clean(getattr(chat_fn(messages), "content", "") or "", speaker, host)
    except Exception as e:
        print(f"\033[90m[Duo] {NAMES[speaker]} had nothing: {type(e).__name__}: {e}\033[0m")
        return ""


def post(signals, speaker: str, line: str) -> None:
    color = "\033[91m" if speaker == "shadow" else "\033[95m"
    print(f"\n\033[1m{color}{NAMES[speaker]}:\033[0m {line}")
    entry = {"role": "assistant", "content": line, "source": "duo"}
    if speaker == "shadow":
        entry["speaker"] = "shadow"
    signals.history.append(entry)
    save = getattr(signals, "save_history", None)
    if save:
        save()
    q = getattr(signals, "tts_queue", None)
    if q is not None:
        q.put(shadow.voice_line(line, shadow.voice_id()) if speaker == "shadow" else line)


def _users(signals) -> int:
    return sum(1 for m in list(signals.history) if m.get("role") == "user")


def _start() -> int:
    with _lock:
        _run["n"] += 1
        return _run["n"]


def stop() -> None:
    _start()


def _alive(signals, ticket: int, epoch: int, users: int) -> bool:
    return (ticket == _run["n"] and shadow.duo_on() and getattr(signals, "speech_epoch", 0) == epoch
            and _users(signals) <= users)


def _wait_quiet(signals, alive: Callable[[], bool], limit_s: float = 60.0) -> bool:
    """Let the current line finish before the next one is thought up, so they take turns."""
    end = time.time() + limit_s
    while time.time() < end and alive():
        q = getattr(signals, "tts_queue", None)
        if not getattr(signals, "AI_speaking", False) and (q is None or q.empty()):
            return True
        time.sleep(0.1)
    return alive()


def _converse(signals, model, turns, ticket, epoch, users, chat_fn=None) -> int:
    """turns: [(speaker, instruction)]. Returns how many lines were said."""
    said = 0
    alive = lambda: _alive(signals, ticket, epoch, users)   # noqa: E731
    for speaker, instruction in turns:
        if not _wait_quiet(signals, alive):
            break
        line = say(speaker, signals, model, instruction, chat_fn)
        if not line or not alive():
            break
        post(signals, speaker, line)
        said += 1
    return said


def _spawn(args, block: bool) -> None:
    t = threading.Thread(target=_converse, args=args, name="duo", daemon=True)
    t.start()
    if block:
        t.join(60)


def after_reply(signals, model: str, reply: str, chat_fn: Optional[Callable] = None,
                roll: Optional[float] = None, block: bool = False) -> bool:
    """Lumi has answered: Lux gets her say, and Lumi may come back at her."""
    text = (reply or "").strip()
    if not shadow.duo_on() or not text or text == "..." or text.startswith("Something went wrong"):
        return False
    host = _host()
    turns = [("shadow", f"Jump in on what Lumi just told {host}: disagree, mock it, or add your own take.")]
    if (random.random() if roll is None else roll) < COMEBACK_CHANCE:
        turns.append(("lumi", "Answer Lux back."))
    _spawn((signals, model, turns, _start(), getattr(signals, "speech_epoch", 0), _users(signals), chat_fn), block)
    return True


def shadow_turn(signals, model: str, chat_fn: Optional[Callable] = None) -> str:
    """The message was for her: she answers instead of Lumi."""
    stop()
    line = say("shadow", signals, model, f"{_host()} is talking to you. Answer them.", chat_fn)
    if line:
        post(signals, "shadow", line)
    return line


def banter(signals, model: str, topic: str = "", lines: int = BANTER_LINES,
           chat_fn: Optional[Callable] = None, block: bool = False) -> str:
    """!duo <topic> / !duo stop: the two of them talk on their own for a few lines."""
    topic = (topic or "").strip()
    if topic.lower() in ("stop", "off"):
        stop()
        return "Alright, break it up."
    from modules import gaming_mode
    if gaming_mode.is_enabled():
        return "Gaming Mode is on, so we'll keep it down."
    if os.environ.get("LUMI_SHADOW", "1") == "0":
        return "Lux is switched off on this PC."
    if not shadow.duo_on():
        shadow.set_mode("duo")
    about = f"about: {topic[:200]}" if topic else "about whatever was just being discussed, or pick something"
    turns = [("lumi", f"Start a conversation with Lux {about}.")]
    for i in range(1, max(2, lines)):
        who = "shadow" if i % 2 else "lumi"
        other = NAMES["lumi" if who == "shadow" else "shadow"]
        ending = " Wrap it up with a last jab." if i == lines - 1 else ""
        turns.append((who, f"Reply to what {other} just said and push the conversation {about} further.{ending}"))
    _spawn((signals, model, turns, _start(), getattr(signals, "speech_epoch", 0), _users(signals), chat_fn), block)
    return ""
