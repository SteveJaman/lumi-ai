"""
Turns in a group chat with your own personas in it (modules/chats.py). Lumi + Lux alone is Duo
(modules/duo.py) and never comes here.

You say something: whoever you named answers, "everyone" gets everybody, and otherwise the next
member in line does and one other joins in. The first answer is a normal chat turn as that member
(`lead`, the same persona switch the chat bar uses); the others follow with one short tools-free
call each (`follow`), on the same model, one at a time. Your next message or opening another chat
stops whoever hasn't spoken yet.
"""

from __future__ import annotations

import random
import re
import threading
import time
from typing import Callable, List, Optional

EVERYONE = re.compile(r"\b(every(?:one|body)|all of you|you all|y'?all|you guys|you (?:two|three|four|five)|both of you|each of you)\b", re.I)
CONTEXT_LINES = 14
MAX_SENTENCES = 4
QUIET_LIMIT_S = 45.0

_last_lead = ""
_running = 0
_run_lock = threading.Lock()


def running() -> bool:
    return _running > 0


def _names() -> dict:
    from modules import chats
    return chats.member_names()


def named(text: str, members: List[str], names: Optional[dict] = None) -> List[str]:
    """The members you called by name, in the order you did."""
    names = names or _names()
    hits = []
    for m in members:
        found = re.search(rf"(?<!\w){re.escape(names.get(m, m))}(?!\w)", text or "", re.I)
        if found:
            hits.append((found.start(), m))
    return [m for _, m in sorted(hits)]


def pick(text: str, members: List[str], last: str = "", names: Optional[dict] = None, rng=random) -> List[str]:
    """Who answers this message, in order."""
    called = named(text, members, names)
    if called:
        return called
    start = (members.index(last) + 1) % len(members) if last in members else 0
    line = members[start:] + members[:start]
    if EVERYONE.search(text or ""):
        return line
    return [line[0], rng.choice(line[1:])] if len(line) > 1 else line


def prompt_block(members: List[str], me: str) -> str:
    names = _names()
    others = [names.get(m, m) for m in members if m != me]
    return (f"=== GROUP CHAT ===\nYou are {names.get(me, me)}, in a group chat with the user and "
            f"{', '.join(others)}. Lines that start with a name in brackets are what the others said. "
            f"Answer only as yourself, briefly, never write their lines and don't put your name in front.\n"
            f"=== END GROUP CHAT ===")


def lead(signals, text: str) -> List[str]:
    """Pick who answers and give the first one the chat. Returns the ones who follow."""
    global _last_lead
    from modules import chats, personas
    members = chats.group_members()
    if not members:
        return []
    order = pick(text, members, _last_lead)
    _last_lead = order[0]
    if personas.mode() != order[0]:
        personas.set_active(order[0])
    return order[1:]


def _transcript(history, names: dict, host: str) -> str:
    out = []
    for m in [m for m in history if isinstance(m, dict) and m.get("role") in ("user", "assistant")
              and m.get("source") != "command" and not m.get("hidden")][-CONTEXT_LINES:]:
        who = host if m["role"] == "user" else names.get(m.get("speaker") or "lumi", "Lumi")
        out.append(f"[{who}]: {str(m.get('content') or '')[:600]}")
    return "\n".join(out)


def _persona_prompt(member: str, host: str) -> str:
    from modules import personas
    mine = personas.get(member)
    if mine:
        back = personas.backstory_block(mine, host)
        return personas.custom_prompt(mine, host) + (f"\n\n{back}" if back else "")
    from modules import persona_registry
    return persona_registry.persona_transform(member, "pre_prompt", {"host": host})["system"]


def clean(text: str, me: str, names: dict, host: str) -> str:
    """Her own line only: no thinking, no label, nothing written for anyone else."""
    text = re.sub(r"<think>.*?(</think>|$)", "", str(text or ""), flags=re.S).strip()
    text = re.sub(rf"^\[?{re.escape(names.get(me, me))}\]?\s*:\s*", "", text, flags=re.I)
    for other in [host, *(n for m, n in names.items() if m != me)]:
        cut = re.search(rf"(?:^|\n)\s*\[?{re.escape(other)}\]?\s*:", text, re.I)
        if cut:
            text = text[: cut.start()]
    parts = re.split(r"(?<=[.!?…])\s+", text.strip())
    return " ".join(parts[:MAX_SENTENCES]).strip()


def _say(signals, model: str, member: str, members: List[str], chat_fn: Optional[Callable]) -> str:
    from modules import chats
    from modules.duet_agent import _host
    names, host = _names(), _host()
    ch = chats.open_chat() or {}
    proj = chats.project(ch.get("project_id"))
    system = _persona_prompt(member, host) + "\n\n" + prompt_block(members, member)
    if proj and proj["instructions"]:
        system += f"\n\nThe user's instructions for this project ({proj['name']}):\n{proj['instructions']}"
    messages = [{"role": "system", "content": system},
                {"role": "user", "content": f"The conversation so far:\n{_transcript(list(signals.history), names, host)}\n\n"
                                            f"Add your own short reply (one to three sentences), as {names.get(member, member)}. "
                                            "Say something the others haven't."}]
    if chat_fn is None:
        from modules.llm_providers import chat_sync

        def chat_fn(m):
            return chat_sync(model, m, think=False, keep_alive="5m",
                             options={"temperature": 0.9, "num_predict": 180, "repeat_penalty": 1.15})
    return clean(getattr(chat_fn(messages), "content", ""), member, names, host)


def _speak(signals, member: str, line: str) -> None:
    q = getattr(signals, "tts_queue", None)
    if q is None:
        return
    from modules import personas, shadow, voices
    if member == "lumi":
        q.put(shadow.voice_line(line, voices.active_id() or "", speaker="lumi"))
    else:
        mine = personas.get(member) or {}
        ref = shadow.voice_id() if member == "shadow" else str(mine.get("voice") or "") or voices.active_id()
        q.put(shadow.voice_line(line, ref or "", speaker=member))


def _user_lines(signals) -> int:
    return sum(1 for m in list(signals.history) if isinstance(m, dict) and m.get("role") == "user")


def follow(signals, model: str, order: List[str], chat_fn: Optional[Callable] = None, block: bool = False) -> None:
    """The rest of the group answers, one after the other."""
    from modules import chats
    members, chat_id, users = chats.group_members(), chats.active(), _user_lines(signals)
    if not order or not members:
        return

    def alive() -> bool:
        return (chats.active() == chat_id and _user_lines(signals) == users
                and not getattr(signals, "new_message", False) and not getattr(signals, "terminate", False))

    def work():
        global _running
        try:
            for member in order:
                end = time.time() + QUIET_LIMIT_S
                while alive() and time.time() < end and (getattr(signals, "AI_thinking", False)
                                                         or getattr(signals, "AI_speaking", False)):
                    time.sleep(0.1)
                if not alive():
                    return
                line = _say(signals, model, member, members, chat_fn)
                if not line or not alive():
                    continue
                entry = {"role": "assistant", "content": line, "source": "group"}
                if member != "lumi":
                    entry["speaker"] = member
                signals.history.append(entry)
                save = getattr(signals, "save_history", None)
                if save:
                    save()
                _speak(signals, member, line)
        except Exception as e:
            print(f"\033[90m[Group] skipped: {type(e).__name__}: {e}\033[0m")
        finally:
            with _run_lock:
                _running -= 1

    global _running
    with _run_lock:
        _running += 1
    if block:
        work()
    else:
        threading.Thread(target=work, name="lumi-group-chat", daemon=True).start()
