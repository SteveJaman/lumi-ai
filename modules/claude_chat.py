"""
Quick Claude: chat with your installed Claude Code from Lumi's web app, the Island, or her chat.

    !claude <message>        Lumi's chat (host only)
    /model                   show the model and the choices
    /model haiku|sonnet|opus pin a model (cheap -> strong); also used by Lumi's own Claude Code
                             hand-offs (ask_claude_code, hard-task hand-off) instead of routing
    /model auto              back to routing (Lumi picks per task; the chat uses sonnet)
    /backend code|chat       Claude Code (reads files) or Claude chat (no tools); both use the CLI on your plan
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
import platform
import re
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


CONTEXT_WINDOW = 200_000        # tokens; the share shown in the web and Island panels

BACKENDS = ("code", "chat")      # both run the `claude` CLI on your plan; chat has every tool switched off
_CHAT_NOTE = ("You are chatting with the user through Lumi, their local AI companion's dashboard. "
              "Answer conversationally and concisely. You have no tools here: no files, shell or web.")


def backend(path: str = STATE) -> str:
    b = _load(path).get("backend")
    return b if b in BACKENDS else "code"


def _sid_key(b: str) -> str:
    return "session_id" if b == "code" else "chat_session_id"      # each backend keeps its own conversation


def set_backend(choice: str, path: str = STATE) -> str:
    choice = (choice or "").strip().lower()
    if choice not in BACKENDS:
        return f"Unknown backend '{choice}'. Choose code or chat."
    with _lock:
        st = _load(path)
        st["backend"] = choice
        _save(st, path)
    if choice == "chat":
        return "Backend: Claude chat (the Claude CLI with no tools, so plain conversation; can't read your files)."
    return "Backend: Claude Code (the Claude CLI with read-only file tools in the project folder)."


def backend_text(path: str = STATE) -> str:
    return (f"Backend: {backend(path)}\n  /backend code: Claude Code, can read project files\n"
            "  /backend chat: Claude chat, no tools, plain conversation\n(both use your Claude plan, not the API)")


def status(path: str = STATE) -> Dict[str, Any]:
    st = _load(path)
    last_in = int(st.get("last_input_tokens") or 0)
    b = backend(path)
    return {"pinned": pinned_model(path) or "auto", "chat_model": pinned_model(path) or CHAT_DEFAULT,
            "session": bool(st.get(_sid_key(b))), "usage": st.get("usage") or {},
            "context_pct": min(100, round(100 * last_in / CONTEXT_WINDOW)) if last_in else 0,
            "available": claude_code.find_cli() is not None,
            "backend": b}


def _git_branch(root: str) -> str:
    try:
        out = subprocess.run(["git", "rev-parse", "--abbrev-ref", "HEAD"], cwd=root, capture_output=True,
                             text=True, timeout=5, **({"creationflags": subprocess.CREATE_NO_WINDOW}
                                                      if os.name == "nt" else {}))
        return out.stdout.strip() if out.returncode == 0 else ""
    except (OSError, subprocess.SubprocessError):
        return ""


def memory_dir(root: str = WORKSPACE_ROOT) -> str:
    """Where Claude Code keeps this project's auto-memory: ~/.claude/projects/<cwd with non-alphanumerics as dashes>/memory."""
    mangled = re.sub(r"[^A-Za-z0-9]", "-", os.path.abspath(root))
    return os.path.join(os.path.expanduser("~"), ".claude", "projects", mangled, "memory")


def environment(root: str = WORKSPACE_ROOT, mem_dir: Optional[str] = None,
                path: str = STATE) -> Dict[str, Any]:
    """What the Claude panels show: where Claude runs, the project's instructions and memory (read only)."""
    instructions = ""
    try:
        with open(os.path.join(root, "CLAUDE.md"), "r", encoding="utf-8", errors="replace") as f:
            instructions = f.read(6000)
    except OSError:
        pass
    mem_dir = mem_dir or memory_dir(root)
    memory: List[Dict[str, str]] = []
    try:
        for name in sorted(os.listdir(mem_dir)):
            if name.endswith(".md") and name != "MEMORY.md":
                memory.append({"name": name})
        index = os.path.join(mem_dir, "MEMORY.md")
        if os.path.isfile(index):
            with open(index, "r", encoding="utf-8", errors="replace") as f:
                index_lines = [l.strip() for l in f.read(4000).splitlines() if l.strip().startswith("- [")]
            for item in memory:
                hit = next((l for l in index_lines if f"({item['name']})" in l), "")
                item["title"] = hit.split("]", 1)[0].lstrip("- [") if hit else item["name"]
                item["hook"] = hit.split(") — ", 1)[1] if ") — " in hit else ""
    except OSError:
        pass
    return {"computer": platform.node() or "this computer", "folder": root,
            "folder_name": os.path.basename(root.rstrip("/\\")), "branch": _git_branch(root),
            "instructions": instructions, "memory": memory, **status(path)}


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
        st.pop(_sid_key(backend(path)), None)
        st.pop("usage", None)
        _save(st, path)
    return "Started a new Claude conversation."


def usage_text(path: str = STATE) -> str:
    u = _load(path).get("usage") or {}
    if not u:
        return "No usage yet in this conversation."
    return (f"This conversation: {u.get('turns', 0)} message(s), {u.get('input_tokens', 0):,} input + "
            f"{u.get('output_tokens', 0):,} output tokens, ${u.get('cost_usd', 0):.4f} (plan-equivalent).")


def build_command(exe: str, model: str, session_id: Optional[str], chat: bool = False) -> List[str]:
    if chat:
        cmd = [exe, "-p", "--output-format", "json", "--tools", "", "--max-turns", "1",
               "--append-system-prompt", _CHAT_NOTE, "--model", model]
        return cmd + (["--resume", session_id] if session_id else [])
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
    if low == "/backend" or low.startswith("/backend "):
        arg = text[8:].strip()
        return {"text": set_backend(arg, path) if arg else backend_text(path), "command": True, **status(path)}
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
    chat = backend(path) == "chat"
    key = _sid_key("chat" if chat else "code")
    exe = claude_code.find_cli()
    if exe is None:
        raise ClaudeChatError("Claude Code isn't installed (npm install -g @anthropic-ai/claude-code, then sign in once).")
    if not _busy.acquire(blocking=False):
        raise ClaudeChatError("Claude is still answering the last message.")
    try:
        st = _load(path)
        model = pinned_model(path) or CHAT_DEFAULT
        try:
            res = runner(build_command(exe, model, st.get(key), chat), text)
        except ClaudeChatError as e:
            if st.get(key) and "session" in str(e).lower():     # an expired session: start over once
                st.pop(key, None)
                res = runner(build_command(exe, model, None, chat), text)
            else:
                raise
        with _lock:
            st = _load(path)
            if res.get("session_id"):
                st[key] = res["session_id"]
            u = st.get("usage") or {}
            st["usage"] = {"turns": u.get("turns", 0) + 1,
                           "input_tokens": u.get("input_tokens", 0) + res["input_tokens"],
                           "output_tokens": u.get("output_tokens", 0) + res["output_tokens"],
                           "cost_usd": round(u.get("cost_usd", 0.0) + res["cost_usd"], 6)}
            st["last_input_tokens"] = res["input_tokens"]
            _save(st, path)
        return {"text": res["text"], "model": model, "tokens": res["input_tokens"] + res["output_tokens"],
                **status(path)}
    finally:
        _busy.release()
