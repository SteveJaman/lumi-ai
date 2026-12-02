"""
Quick Claude: chat with your installed Claude Code from Lumi's web app, the Island, or her chat.

    !claude <message>        Lumi's chat (host only)
    /model                   show the model and the choices
    /model haiku|sonnet|opus pin a model (cheap -> strong); also used by Lumi's own Claude Code
                             hand-offs (ask_claude_code, hard-task hand-off) instead of routing
    /model auto              back to routing (Lumi picks per task; the chat uses sonnet)
    /new                     start a fresh conversation (forgets the session)
    /usage                   tokens and cost of this conversation so far

It runs the official `claude` CLI headless on your own login, like modules/claude_code.py, with
the same read-only tools and the same deny rules (no .env, credentials, memories...), no shell
and no web. The conversation continues between messages (--resume) until /new.
State (pinned model, session id, usage) lives in data/tasks/claude_chat.json.
"""

from __future__ import annotations

import json
import os
import subprocess
import threading
from typing import Any, Dict, List, Optional

from constants import WORKSPACE_ROOT
from modules import claude_code

STATE = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "data", "tasks", "claude_chat.json")
MODELS = claude_code.MODEL_ALIASES               # ("haiku", "sonnet", "opus")
CHAT_DEFAULT = "sonnet"
MAX_MESSAGE_CHARS = 8000
TIMEOUT_S = 300
MAX_TURNS = 8
NOTES = {"haiku": "fastest, fewest tokens", "sonnet": "balanced (default)", "opus": "strongest, most tokens"}
_SYSTEM_NOTE = ("You are chatting with the user through Lumi, their local AI companion's dashboard. "
                "Answer conversationally and concisely. You can read files in the project folder; "
                "you have no shell, no web access and you cannot edit files here.")

_lock = threading.Lock()
_busy = threading.Lock()


class ClaudeChatError(RuntimeError):
    pass


def _load(path: str = STATE) -> Dict[str, Any]:
    try:
        with open(path, "r", encoding="utf-8") as f:
            data = json.load(f)
        return data if isinstance(data, dict) else {}
    except (OSError, ValueError):
        return {}


def _save(data: Dict[str, Any], path: str = STATE) -> None:
    os.makedirs(os.path.dirname(path), exist_ok=True)
    tmp = path + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(data, f)
    os.replace(tmp, path)


def pinned_model(path: str = STATE) -> Optional[str]:
    """The model /model pinned, or None for routing ("auto")."""
    m = _load(path).get("model")
    return m if m in MODELS else None


def status(path: str = STATE) -> Dict[str, Any]:
    st = _load(path)
    return {"pinned": pinned_model(path) or "auto", "chat_model": pinned_model(path) or CHAT_DEFAULT,
            "session": bool(st.get("session_id")), "usage": st.get("usage") or {},
            "available": claude_code.find_cli() is not None}


def model_text(path: str = STATE) -> str:
    cur = pinned_model(path)
    lines = [f"Model: {cur or 'auto'}" + ("" if cur else f" (chat uses {CHAT_DEFAULT}; Lumi's hand-offs are routed per task)")]
    lines += [f"  /model {m}: {NOTES[m]}" for m in MODELS] + ["  /model auto: route per task"]
    return "\n".join(lines)


def set_model(choice: str, path: str = STATE) -> str:
    choice = (choice or "").strip().lower()
    if choice not in MODELS + ("auto",):
        return f"Unknown model '{choice}'. Choose one of: {', '.join(MODELS)}, auto."
    with _lock:
        st = _load(path)
        if choice == "auto":
            st.pop("model", None)
        else:
            st["model"] = choice
        _save(st, path)
    return (f"Model set to {choice}: {NOTES[choice]}. Lumi's Claude Code hand-offs use it too."
            if choice != "auto" else "Model set to auto: Lumi routes per task; the chat uses sonnet.")


def new_session(path: str = STATE) -> str:
    with _lock:
        st = _load(path)
        st.pop("session_id", None)
        st.pop("usage", None)
        _save(st, path)
    return "Started a new Claude conversation."


def usage_text(path: str = STATE) -> str:
    u = _load(path).get("usage") or {}
    if not u:
        return "No usage yet in this conversation."
    return (f"This conversation: {u.get('turns', 0)} message(s), {u.get('input_tokens', 0):,} input + "
            f"{u.get('output_tokens', 0):,} output tokens, ${u.get('cost_usd', 0):.4f} (plan-equivalent).")


def build_command(exe: str, model: str, session_id: Optional[str]) -> List[str]:
    deny = claude_code._deny_lists()["read"]
    cmd = [exe, "-p", "--output-format", "json", "--tools", ",".join(claude_code.READ_TOOLS),
           "--disallowedTools", *deny, "--max-turns", str(MAX_TURNS),
           "--append-system-prompt", _SYSTEM_NOTE, "--model", model]
    if session_id:
        cmd += ["--resume", session_id]
    return cmd


def parse(code: int, out: str, err: str) -> Dict[str, Any]:
    try:
        data = json.loads((out or "").strip() or "null")
    except ValueError:
        data = None
    if not isinstance(data, dict):
        tail = " ".join((err or out or "no output").split())[:240]
        raise ClaudeChatError(f"Claude didn't return a usable answer (exit {code}): {tail}")
    result = str(data.get("result") or "").strip()
    if data.get("is_error") or str(data.get("subtype") or "").startswith("error"):
        low = result.lower()
        if "login" in low or "authenticate" in low:
            raise ClaudeChatError("Claude Code isn't signed in. Run `claude` once in a terminal and log in.")
        raise ClaudeChatError(f"Claude reported a problem: {result[:300] or data.get('subtype') or 'unknown'}")
    usage = data.get("usage") or {}
    return {"text": result or "(no reply)", "session_id": data.get("session_id"),
            "input_tokens": int(usage.get("input_tokens") or 0) + int(usage.get("cache_read_input_tokens") or 0)
                            + int(usage.get("cache_creation_input_tokens") or 0),
            "output_tokens": int(usage.get("output_tokens") or 0),
            "cost_usd": float(data.get("total_cost_usd") or 0.0)}


def _run_cli(cmd: List[str], message: str) -> Dict[str, Any]:
    kw: Dict[str, Any] = {}
    if os.name == "nt":
        kw["creationflags"] = subprocess.CREATE_NO_WINDOW
    try:
        proc = subprocess.Popen(cmd, cwd=WORKSPACE_ROOT, env=claude_code.child_env(), stdin=subprocess.PIPE,
                                stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True,
                                encoding="utf-8", errors="replace", **kw)
    except OSError as e:
        raise ClaudeChatError(f"Couldn't start Claude Code ({type(e).__name__}).")
    try:
        out, err = proc.communicate(message, timeout=TIMEOUT_S)
    except subprocess.TimeoutExpired:
        claude_code._kill_tree(proc)
        raise ClaudeChatError(f"Claude took longer than {TIMEOUT_S // 60} minutes, so I stopped it.")
    return parse(proc.returncode, out, err)


def send(message: str, path: str = STATE, runner=_run_cli) -> Dict[str, Any]:
    """Blocking. A slash command or a message to Claude -> {"text", "model", "command"?}."""
    text = str(message or "").strip()
    if not text:
        raise ClaudeChatError("Say something to Claude.")
    low = text.lower()
    if low == "/model" or low.startswith("/model "):
        arg = text[6:].strip()
        return {"text": set_model(arg, path) if arg else model_text(path), "command": True, **status(path)}
    if low in ("/new", "/clear"):
        return {"text": new_session(path), "command": True, **status(path)}
    if low in ("/usage", "/cost"):
        return {"text": usage_text(path), "command": True, **status(path)}
    if low == "/help":
        return {"text": __doc__.split("\n\n")[1], "command": True, **status(path)}
    if len(text) > MAX_MESSAGE_CHARS:
        raise ClaudeChatError(f"That's too long ({len(text)} characters; the limit is {MAX_MESSAGE_CHARS}).")
    exe = claude_code.find_cli()
    if exe is None:
        raise ClaudeChatError("Claude Code isn't installed (npm install -g @anthropic-ai/claude-code, then sign in once).")
    if not _busy.acquire(blocking=False):
        raise ClaudeChatError("Claude is still answering the last message.")
    try:
        st = _load(path)
        model = pinned_model(path) or CHAT_DEFAULT
        try:
            res = runner(build_command(exe, model, st.get("session_id")), text)
        except ClaudeChatError as e:
            if st.get("session_id") and "session" in str(e).lower():     # an expired session: start over once
                st.pop("session_id", None)
                res = runner(build_command(exe, model, None), text)
            else:
                raise
        with _lock:
            st = _load(path)
            if res.get("session_id"):
                st["session_id"] = res["session_id"]
            u = st.get("usage") or {}
            st["usage"] = {"turns": u.get("turns", 0) + 1,
                           "input_tokens": u.get("input_tokens", 0) + res["input_tokens"],
                           "output_tokens": u.get("output_tokens", 0) + res["output_tokens"],
                           "cost_usd": round(u.get("cost_usd", 0.0) + res["cost_usd"], 6)}
            _save(st, path)
        return {"text": res["text"], "model": model, "tokens": res["input_tokens"] + res["output_tokens"],
                **status(path)}
    finally:
        _busy.release()
