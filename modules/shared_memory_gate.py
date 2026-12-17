"""Shared-memory approval gate (v1.2 Milestone 1).

Before anything is written to a store that more than one sister reads (the shared core
facts and the relational memories between Lumi and Lux), the user is asked on an approval
card: who wants to write it, what would be shared, and who could read it. The card goes
through the existing approval server (modules/hitl_server.py) as the tool `share_memory`,
so it shows wherever approvals already show (Activity feed, Pipeline page, Island, phone
relay). Private memories (one sister's own collection, curiosity notes) never ask.

Nothing is written unless the answer is approve: a denial, a timeout, or no approval window
being open all leave the shared stores (and both private collections) untouched. Every
decision is logged to data/tasks/shared_memory_decisions.jsonl.

Switches (environment, read at call time):
- LUMI_SHARED_MEMORY_APPROVAL=0: no card; shared writes go straight through (pre-1.2).
- LUMI_SHARED_MEMORY_APPROVAL_TIMEOUT_S: how long a card waits (default 300 s).

ask() blocks until answered, so call it from a worker thread, never from the approval
server's own event loop.
"""
import datetime
import json
import os
import threading

from constants import DATA_ROOT

TOOL_NAME = "share_memory"
DEFAULT_TIMEOUT_S = 300.0
APPROVE, DENY, NO_ANSWER, OFF = "approve", "deny", "no_answer", "off"
LOG_MAX_BYTES = 512 * 1024
_log_lock = threading.Lock()


def enabled() -> bool:
    return os.environ.get("LUMI_SHARED_MEMORY_APPROVAL", "1").strip().lower() not in ("0", "false", "off", "no")


def timeout_s() -> float:
    try:
        value = float(os.environ.get("LUMI_SHARED_MEMORY_APPROVAL_TIMEOUT_S", DEFAULT_TIMEOUT_S))
    except ValueError:
        return DEFAULT_TIMEOUT_S
    return min(max(value, 5.0), 3600.0)


def log_path() -> str:
    return os.path.join(DATA_ROOT, "tasks", "shared_memory_decisions.jsonl")


def _names(ids) -> str:
    from modules import persona_registry as reg
    names = []
    for pid in ids or ():
        try:
            names.append(reg.display(pid))
        except Exception:
            names.append(str(pid))
    if len(names) <= 1:
        return "".join(names)
    return ", ".join(names[:-1]) + " and " + names[-1]


def preview(store: str, kind: str, text: str, writer: str, readers, views=None) -> str:
    """The card's text: who wants to write, what would be shared, who could read it."""
    label = {"relational": "a memory between the sisters", "shared_facts": "a core fact"}.get(store, "a shared memory")
    lines = [f"{writer} want{'s' if ' and ' not in writer else ''} to save {label}"
             + (f" ({kind})" if kind else "") + ":",
             f"\u201c{str(text).strip()[:400]}\u201d"]
    for pid, view in (views or {}).items():
        if str(view or "").strip():
            lines.append(f"{_names([pid])}'s version: \u201c{str(view).strip()[:400]}\u201d")
    lines.append(f"Who can read it: {_names(readers)}.")
    lines.append("Deny keeps it out of every memory.")
    return "\n".join(lines)


def _log(entry: dict) -> None:
    try:
        path = log_path()
        os.makedirs(os.path.dirname(path), exist_ok=True)
        line = json.dumps({**entry, "at": datetime.datetime.now().isoformat(timespec="seconds")},
                          ensure_ascii=False)
        with _log_lock:
            if os.path.exists(path) and os.path.getsize(path) > LOG_MAX_BYTES:
                with open(path, encoding="utf-8") as f:
                    keep = f.readlines()
                with open(path, "w", encoding="utf-8") as f:
                    f.writelines(keep[len(keep) // 2:])
            with open(path, "a", encoding="utf-8") as f:
                f.write(line + "\n")
    except OSError as e:
        print(f"MEMORY: shared-memory decision not logged: {e}")


def approver_open() -> bool:
    """An approval window (web chat tab or Island) is connected, so a card would be seen."""
    try:
        from modules import hitl_server
        return bool(hitl_server._server._any_approver())
    except Exception:
        return False


def _ask_ui(text: str, timeout: float):
    """"approve" / "decline" from an open approval window, else None. Patched in tests."""
    import asyncio
    from modules import hitl_server
    try:
        on_loop = asyncio.get_running_loop() is hitl_server._server._loop
    except RuntimeError:
        on_loop = False
    if on_loop:                       # would wait on itself until the timeout: refuse at once
        print("MEMORY: shared-memory approval asked from the approval loop; not saved.")
        return None
    return hitl_server.ask_or_defer_threadsafe(TOOL_NAME, text, timeout)


def ask(store: str, text: str, readers, writer: str = "", kind: str = "", views=None,
        source: str = "") -> str:
    """Ask before a shared write. Returns APPROVE, DENY, NO_ANSWER, or OFF (gate switched off:
    write as before). Only APPROVE and OFF may write."""
    if not enabled():
        return OFF
    writer = writer or _names(readers)
    card = preview(store, kind, text, writer, readers, views)
    try:
        answer = _ask_ui(card, timeout_s())
    except Exception as e:                       # a broken UI never lets a write through
        print(f"MEMORY: shared-memory approval failed ({e}); not saved.")
        answer = None
    decision = APPROVE if answer == "approve" else DENY if answer == "decline" else NO_ANSWER
    _log({"store": store, "kind": kind, "writer": writer, "readers": list(readers or ()),
          "text": str(text)[:300], "decision": decision, "source": str(source)[:80]})
    if decision != APPROVE:
        why = "denied" if decision == DENY else "no answer"
        print(f"\033[93mMEMORY: shared memory not saved ({why}): {str(text)[:60]}\033[0m")
    return decision


def allows(decision: str) -> bool:
    return decision in (APPROVE, OFF)
