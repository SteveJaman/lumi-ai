"""Get the chat model ready while you're still talking or typing (docs/performance.md).

A local model has to be in memory and has to read the conversation before it can write its first word. The conversation
so far is already known when you start your sentence, so it is read then: the same prompt her reply will have, up to but
not including your new message, with one token asked for and thrown away. Nothing is said, shown, remembered or done.

Not in Gaming Mode, not in a game that leaves no room for her model, not in agent mode, while she answers, while a team or background task has the card, or in a team chat (another
model does those), and at most once per message. LUMI_GET_READY=0 turns it off."""
from __future__ import annotations

import os
import threading
import time

AGAIN_S = 240.0                     # the same conversation again only when the model could have left memory since

_lock = threading.Lock()
_last = {"key": None, "at": 0.0}


def enabled() -> bool:
    return os.environ.get("LUMI_GET_READY", "1") != "0"


def nudge(signals) -> bool:
    """You started talking or typing. Returns at once; True when it began to read."""
    from modules import resource_governor as gov
    from modules import gaming_mode
    prompter = getattr(signals, "prompter", None)
    if prompter is None or gov._current is None or not enabled() or gaming_mode.is_enabled() or getattr(prompter, "agent_mode_enabled", False):
        return False
    if gov._current.answering() or getattr(signals, "automation_active", False):
        return False
    from modules import chats, duet_agent
    if duet_agent.working() or (chats.open_chat() or {}).get("team"):
        return False
    history = signals.history
    key = (len(history), id(history[-1]) if history else 0)
    now = time.monotonic()
    if _last["key"] == key and now - _last["at"] < AGAIN_S or not _lock.acquire(blocking=False):
        return False
    _last.update(key=key, at=now)
    threading.Thread(target=_read, args=(prompter,), name="lumi-get-ready", daemon=True).start()
    return True


def _read(prompter) -> None:
    try:
        req = prompter.prefix_request()
        from modules import resource_governor as gov
        if req is not None and not (gov.in_game() and not gov.is_loaded(req["model"]) and not gov._current.fits(req["model"])):
            from modules.llm_providers import chat_sync
            chat_sync(req["model"], req["messages"], think=False, keep_alive=req["keep_alive"],
                      options={**req["options"], "num_predict": 1})
    except Exception as e:                           # noqa: BLE001 - only a head start
        print(f"[get ready] {type(e).__name__}: {e}")
    finally:
        _lock.release()
