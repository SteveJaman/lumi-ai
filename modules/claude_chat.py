"""
Quick Claude: chat with your installed Claude Code from Lumi's web app, the Island, or her chat.

    !claude <message>        Lumi's chat (host only)
    /model                   show the model and the choices
    /model haiku|sonnet|opus pin a model (cheap -> strong); also used by Lumi's own Claude Code
                             hand-offs (ask_claude_code, hard-task hand-off) instead of routing
    /model auto              back to routing (Lumi picks per task; the chat uses sonnet)
    /edit on|off             let Claude Code create and change files in the project folder (default on; no shell)
    /backend code|chat       Claude Code (reads files) or Claude chat (no tools); both use the CLI on your plan
    /new [title]             start a new session (the old ones stay in the list)
    /sessions                list your sessions; /switch <number> goes to one
    /rename <title>          rename this session; /delete [number] removes one from Lumi's list
    /resume                  the command that continues this session in a terminal or Claude Code
    /usage                   tokens and cost of this session so far

Claude desktop's Code sessions: desktop_sessions() lists every Claude Code session on this PC
(the Claude desktop app's Code tab, terminals and IDEs all keep them in ~/.claude/projects), with
the titles the desktop app gives them; desktop_history() reads one; continue_desktop() picks one up
here when it belongs to this project (claude --resume). Claude desktop's plain chats live on
claude.ai, not on this PC, so they aren't listed. Read only: nothing in ~/.claude is changed.

It runs the official `claude` CLI headless on your own login, like modules/claude_code.py, with
the same read-only tools and the same deny rules (no .env, credentials, memories...), no shell
and no web. Each session is a real, named Claude Code session ("Lumi: ...") whose transcript
lives with your other sessions in ~/.claude/projects, so `claude --resume <id>` continues it.
State (pinned model, sessions, usage) lives in data/tasks/claude_chat.json.
"""

from __future__ import annotations

import json
import os
import platform
import re
import subprocess
import threading
import time
import uuid
from typing import Any, Dict, List, Optional

from constants import WORKSPACE_ROOT
from modules import claude_code

STATE = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "data", "tasks", "claude_chat.json")
MODELS = claude_code.MODEL_ALIASES               # ("haiku", "sonnet", "opus")
CHAT_DEFAULT = "sonnet"
MAX_MESSAGE_CHARS = 8000
TIMEOUT_S = 300
MAX_TURNS = 8
EDIT_TURNS = 20
MAX_SESSIONS = 30
NAME_PREFIX = "Lumi: "
NOTES = {"haiku": "fastest, fewest tokens", "sonnet": "balanced (default)", "opus": "strongest, most tokens"}
_SYSTEM_NOTE = ("You are chatting with the user through Lumi, their local AI companion's dashboard. "
                "Answer conversationally and concisely. You can read files in the project folder; "
                "you have no shell, no web access and you cannot edit files here.")
_EDIT_NOTE = ("You are chatting with the user through Lumi, their local AI companion's dashboard. "
              "Answer conversationally and concisely, and do what they ask: you can read, search, create and edit "
              "files in the project folder. You have no shell and no web access, so say so if a task needs one "
              "(for example running the tests) and tell the user the exact command to run. Some paths are off "
              "limits by design (secrets, memories, Lumi's protected files); if a task needs one, say so. "
              "When you change files, finish with a short list of what you changed.")
_CHAT_NOTE = ("You are chatting with the user through Lumi, their local AI companion's dashboard. "
              "Answer conversationally and concisely. You have no tools here: no files, shell or web.")
BACKENDS = ("code", "chat")      # both run the `claude` CLI on your plan; chat has every tool switched off
CONTEXT_WINDOW = 200_000        # tokens; the share shown in the web and Island panels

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


# ── sessions ─────────────────────────────────────────────────────────────

def _make(b: str, title: str = "", sid: Optional[str] = None, started: bool = False) -> Dict[str, Any]:
    return {"id": uuid.uuid4().hex[:8], "title": title, "backend": b if b in BACKENDS else "code",
            "sid": sid or str(uuid.uuid4()), "started": started, "usage": {}, "last_input_tokens": 0,
            "updated": time.time()}


def _state(path: str = STATE) -> Dict[str, Any]:
    """The saved state, with the older one-conversation-per-backend layout turned into sessions."""
    st = _load(path)
    if not isinstance(st.get("sessions"), list):
        sessions = []
        for key, b in (("session_id", "code"), ("chat_session_id", "chat")):
            if st.get(key):
                s = _make(b, "Earlier conversation", sid=st[key], started=True)
                if b == "code":
                    s["usage"] = st.get("usage") or {}
                    s["last_input_tokens"] = int(st.get("last_input_tokens") or 0)
                sessions.append(s)
        pref = st.get("backend") if st.get("backend") in BACKENDS else "code"
        st["sessions"] = sessions
        st["active"] = next((s["id"] for s in sessions if s["backend"] == pref), None)
        for k in ("session_id", "chat_session_id", "usage", "last_input_tokens"):
            st.pop(k, None)
    return st


def _find(st: Dict[str, Any], sid: Optional[str]) -> Optional[Dict[str, Any]]:
    return next((s for s in st.get("sessions", []) if s.get("id") == sid), None)


def _active(st: Dict[str, Any]) -> Optional[Dict[str, Any]]:
    return _find(st, st.get("active"))


def _add(st: Dict[str, Any], b: str, title: str = "") -> Dict[str, Any]:
    s = _make(b, title)
    st["sessions"].append(s)
    st["active"] = s["id"]
    st["backend"] = s["backend"]
    if len(st["sessions"]) > MAX_SESSIONS:             # drop the least recently used (never the active one)
        old = sorted((x for x in st["sessions"] if x["id"] != s["id"]), key=lambda x: x.get("updated", 0))
        st["sessions"].remove(old[0])
    return s


def _ordered(st: Dict[str, Any]) -> List[Dict[str, Any]]:
    return sorted(st.get("sessions", []), key=lambda s: s.get("updated", 0), reverse=True)


def _pick(st: Dict[str, Any], arg: str) -> Optional[Dict[str, Any]]:
    arg = (arg or "").strip()
    rows = _ordered(st)
    if arg.isdigit() and 1 <= int(arg) <= len(rows):
        return rows[int(arg) - 1]
    return next((s for s in rows if arg and (s["id"] == arg or s["sid"].startswith(arg))), None)


def edit_enabled(path: str = STATE) -> bool:
    """Code mode may create and change files (default on); /edit off makes it read-only again."""
    return _load(path).get("edit", True) is not False


def set_edit(arg: str, path: str = STATE) -> str:
    arg = (arg or "").strip().lower()
    if arg not in ("on", "off"):
        return f"Edits are {'on' if edit_enabled(path) else 'off'}. /edit on or /edit off."
    with _lock:
        st = _load(path)
        st["edit"] = arg == "on"
        _save(st, path)
    if arg == "on":
        return ("Edits on: in Code mode Claude can create and change files in the project folder "
                "(not secrets, memories or Lumi's protected files). It has no shell or web.")
    return "Edits off: Code mode is read-only again."


def backend(path: str = STATE) -> str:
    st = _state(path)
    s = _active(st)
    if s:
        return s["backend"]
    return st.get("backend") if st.get("backend") in BACKENDS else "code"


def set_backend(choice: str, path: str = STATE) -> str:
    choice = (choice or "").strip().lower()
    if choice not in BACKENDS:
        return f"Unknown backend '{choice}'. Choose code or chat."
    with _lock:
        st = _state(path)
        s = next((x for x in _ordered(st) if x["backend"] == choice), None)    # your latest session of that kind
        if s:
            st["active"], st["backend"] = s["id"], choice
        else:
            _add(st, choice)
        _save(st, path)
    if choice == "chat":
        return "Backend: Claude chat (the Claude CLI with no tools, so plain conversation; can't read your files)."
    return "Backend: Claude Code (the Claude CLI with read-only file tools in the project folder)."


def backend_text(path: str = STATE) -> str:
    return (f"Backend: {backend(path)}\n  /backend code: Claude Code, can read project files\n"
            "  /backend chat: Claude chat, no tools, plain conversation\n(both use your Claude plan, not the API)")


def new_session(title: str = "", path: str = STATE) -> str:
    with _lock:
        st = _state(path)
        b = (_active(st) or {}).get("backend") or st.get("backend") or "code"
        _add(st, b, title.strip()[:60])
        _save(st, path)
    return "Started a new Claude session." + (f" ({title.strip()[:60]})" if title.strip() else "")


def rename_session(title: str, path: str = STATE) -> str:
    title = " ".join((title or "").split())[:60]
    if not title:
        return "Give it a name: /rename <title>."
    with _lock:
        st = _state(path)
        s = _active(st)
        if not s:
            return "No session yet. Send a message first."
        s["title"] = title
        _save(st, path)
    return f"Renamed to '{title}'. (Claude Code's own list keeps the name it was started with.)"


def delete_session(arg: str = "", path: str = STATE) -> str:
    with _lock:
        st = _state(path)
        s = _pick(st, arg) if arg.strip() else _active(st)
        if not s:
            return "No such session."
        st["sessions"] = [x for x in st["sessions"] if x["id"] != s["id"]]
        if st.get("active") == s["id"]:
            st["active"] = next((x["id"] for x in _ordered(st)), None)
            if st["active"]:
                st["backend"] = _find(st, st["active"])["backend"]
        _save(st, path)
    return f"Removed '{s['title'] or 'untitled'}' from Lumi's list. Its transcript is still in Claude Code."


def switch_session(arg: str, path: str = STATE) -> Dict[str, Any]:
    with _lock:
        st = _state(path)
        s = _pick(st, arg)
        if not s:
            return {"text": "No such session. /sessions lists them."}
        st["active"], st["backend"] = s["id"], s["backend"]
        _save(st, path)
    return {"text": f"Switched to '{s['title'] or 'untitled'}' ({s['backend']}).", "history": history(s["sid"]) if s["started"] else []}


def sessions_text(path: str = STATE) -> str:
    st = _state(path)
    rows = _ordered(st)
    if not rows:
        return "No sessions yet. Send a message to start one."
    lines = [f"{'>' if s['id'] == st.get('active') else ' '} {i}. {s['title'] or 'untitled'}  [{s['backend']}, "
             f"{(s.get('usage') or {}).get('turns', 0)} msg]" for i, s in enumerate(rows, 1)]
    return "\n".join(lines + ["", "/switch <number> to change, /new to start another, /resume for the terminal command."])


def resume_text(path: str = STATE) -> str:
    s = _active(_state(path))
    if not s or not s["started"]:
        return "This session hasn't started yet. Send a message first."
    return (f"Continue it in a terminal (in {WORKSPACE_ROOT}):\n  claude --resume {s['sid']}\n"
            "It is also in Claude Code's own session list under the name " f"'{NAME_PREFIX}{s['title']}'.")


PROJECTS: Optional[str] = None          # None: ~/.claude/projects, looked up when used


def _projects_dir() -> str:
    return PROJECTS or os.path.join(os.path.expanduser("~"), ".claude", "projects")
_SID = re.compile(r"[0-9a-fA-F-]{8,64}")


def _mangle(root: str) -> str:
    return re.sub(r"[^A-Za-z0-9]", "-", os.path.abspath(root))


def _transcript(sid: str, root: str = WORKSPACE_ROOT) -> str:
    return os.path.join(_projects_dir(), _mangle(root), f"{sid}.jsonl")


def history(sid: str, root: str = WORKSPACE_ROOT, limit: int = 40) -> List[Dict[str, str]]:
    """The visible back-and-forth of a session, read from Claude Code's transcript: [{"role", "text"}]."""
    if not _SID.fullmatch(sid or ""):
        return []
    return _read_history(_transcript(sid, root), limit)


def _read_history(path: str, limit: int = 40) -> List[Dict[str, str]]:
    out: List[Dict[str, str]] = []
    try:
        with open(path, "r", encoding="utf-8", errors="replace") as f:
            for line in f:
                if '"user"' not in line and '"assistant"' not in line:
                    continue
                try:
                    o = json.loads(line)
                except ValueError:
                    continue
                if o.get("isSidechain") or o.get("type") not in ("user", "assistant"):
                    continue
                c = (o.get("message") or {}).get("content")
                if isinstance(c, list):
                    c = "\n".join(str(b.get("text") or "") for b in c if isinstance(b, dict) and b.get("type") == "text")
                text = str(c or "").strip()
                if not text or text.startswith(("<system-reminder", "<command-", "<local-command")):
                    continue
                out.append({"role": "me" if o["type"] == "user" else "claude", "text": text[:4000]})
    except OSError:
        return []
    return out[-limit:]


# ── Claude desktop's Code sessions (read only) ─────────────────────────────

_meta_cache: Dict[str, Dict[str, Any]] = {}


def _first_text(o: dict) -> str:
    c = (o.get("message") or {}).get("content")
    if isinstance(c, list):
        c = " ".join(str(b.get("text") or "") for b in c if isinstance(b, dict) and b.get("type") == "text")
    t = str(c or "").strip()
    return "" if t.startswith(("<", "Caveat:")) else t


META_ENDS = 16 * 1024 * 1024          # a transcript can pass 1 GB: past four of these, only its two ends are read


def _session_meta(path: str) -> Optional[Dict[str, Any]]:
    """Title, folder and size of one transcript; kept, and only what was added since is read again."""
    try:
        st = os.stat(path)
    except OSError:
        return None
    m = _meta_cache.get(path)
    if m is None or st.st_size < m["pos"]:
        m = {"pos": 0, "custom": "", "summary": "", "first": "", "cwd": "", "msgs": 0, "cut": False}
    if st.st_size > m["pos"]:
        m = dict(m)
        try:
            with open(path, "rb") as f:
                f.seek(m["pos"])
                skip = not m["pos"] and st.st_size > 4 * META_ENDS
                while True:
                    if skip and f.tell() > META_ENDS:
                        f.seek(st.st_size - META_ENDS)
                        f.readline()
                        skip, m["cut"] = False, True
                    line = f.readline()
                    if not line.endswith(b"\n"):
                        break                             # the end, or a line still being written
                    m["pos"] = f.tell()
                    _meta_line(m, line)
        except OSError:
            return None
        _meta_cache[path] = m
    if not m["msgs"]:
        return None
    return {"title": (m["custom"] or m["summary"] or m["first"] or "Untitled session")[:120], "folder": m["cwd"],
            "messages": 0 if m["cut"] else m["msgs"], "updated": st.st_mtime}


def _meta_line(m: Dict[str, Any], line: bytes) -> None:
    named = b'"custom-title"' in line or b'"type":"summary"' in line
    asked = b'"type":"user"' in line
    if not named and (asked or b'"type":"assistant"' in line):
        m["msgs"] += 1
        if (m["first"] and m["cwd"]) or not asked or b'"isSidechain":true' in line:
            return
    elif not named:
        return
    try:
        o = json.loads(line)
    except ValueError:
        return
    if not named:
        m["cwd"] = m["cwd"] or str(o.get("cwd") or "")
        m["first"] = m["first"] or _first_text(o)
    elif o.get("type") == "custom-title" and o.get("customTitle"):
        m["custom"] = str(o["customTitle"])
    elif o.get("type") == "summary" and o.get("summary"):
        m["summary"] = str(o["summary"])


def desktop_sessions(limit: int = 60, projects: Optional[str] = None, root: str = WORKSPACE_ROOT) -> List[Dict[str, Any]]:
    """Every Claude Code session on this PC, newest first: the Claude desktop app's Code tab,
    terminals and IDEs. `here` marks the ones in Lumi's own folder (they can continue in Lumi)."""
    rows: List[Dict[str, Any]] = []
    projects = projects or _projects_dir()
    try:
        dirs = os.listdir(projects)
    except OSError:
        return rows
    files = []
    for d in dirs:
        full = os.path.join(projects, d)
        if not os.path.isdir(full):
            continue
        try:
            names = os.listdir(full)
        except OSError:
            continue
        for n in names:
            sid = n[:-6] if n.endswith(".jsonl") else ""
            if sid and _SID.fullmatch(sid):
                p = os.path.join(full, n)
                try:
                    files.append((os.path.getmtime(p), d, sid, p))
                except OSError:
                    pass
    files.sort(reverse=True)
    mine = _mangle(root)
    for _, d, sid, p in files[:limit * 2]:
        meta = _session_meta(p)
        if not meta:
            continue
        folder = meta["folder"] or d
        rows.append({"project": d, "sid": sid, "title": meta["title"], "folder": folder,
                     "folder_name": os.path.basename(folder.rstrip("\\/")) or folder,
                     "messages": meta["messages"], "updated": meta["updated"], "here": d == mine,
                     "lumi": meta["title"].startswith(NAME_PREFIX)})
        if len(rows) >= limit:
            break
    return rows


def desktop_history(project: str, sid: str, projects: Optional[str] = None, limit: int = 80) -> List[Dict[str, str]]:
    """The visible messages of one session from desktop_sessions()."""
    if not _SID.fullmatch(sid or "") or not re.fullmatch(r"[A-Za-z0-9._-]{1,255}", project or ""):
        raise ClaudeChatError("Unknown session.")
    path = os.path.join(projects or _projects_dir(), project, f"{sid}.jsonl")
    if not os.path.isfile(path):
        raise ClaudeChatError("That session isn't on this PC any more.")
    return _read_history(path, limit)


def continue_desktop(sid: str, title: str = "", path: str = STATE, root: str = WORKSPACE_ROOT) -> Dict[str, Any]:
    """Pick up a Claude desktop session from Lumi's folder here: later messages resume it."""
    if not _SID.fullmatch(sid or "") or not os.path.isfile(_transcript(sid, root)):
        raise ClaudeChatError("Only sessions from Lumi's own folder can continue here; others continue in Claude.")
    with _lock:
        st = _state(path)
        s = next((x for x in st["sessions"] if x.get("sid") == sid), None)
        if s is None:
            s = _make("code", (title or "Claude desktop session")[:80], sid=sid, started=True)
            st["sessions"].append(s)
        s["updated"] = time.time()
        st["active"], st["backend"] = s["id"], s["backend"]
        _save(st, path)
    return {"text": f"Continuing '{s['title'] or 'untitled'}' here.", "history": history(sid, root)}


def status(path: str = STATE) -> Dict[str, Any]:
    st = _state(path)
    s = _active(st)
    last_in = int((s or {}).get("last_input_tokens") or 0)
    b = (s or {}).get("backend") or (st.get("backend") if st.get("backend") in BACKENDS else "code")
    return {"pinned": pinned_model(path) or "auto", "chat_model": pinned_model(path) or CHAT_DEFAULT,
            "session": bool(s and s.get("started")), "usage": (s or {}).get("usage") or {},
            "context_pct": min(100, round(100 * last_in / CONTEXT_WINDOW)) if last_in else 0,
            "available": claude_code.find_cli() is not None, "backend": b, "edit": edit_enabled(path),
            "active": (s or {}).get("id"), "resume_id": (s or {}).get("sid") if (s or {}).get("started") else None,
            "sessions": [{"id": x["id"], "title": x["title"] or "untitled", "backend": x["backend"],
                          "turns": (x.get("usage") or {}).get("turns", 0)} for x in _ordered(st)]}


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


def usage_text(path: str = STATE) -> str:
    u = (_active(_state(path)) or {}).get("usage") or {}
    if not u:
        return "No usage yet in this session."
    return (f"This session: {u.get('turns', 0)} message(s), {u.get('input_tokens', 0):,} input + "
            f"{u.get('output_tokens', 0):,} output tokens, ${u.get('cost_usd', 0):.4f} (plan-equivalent, not billed; tokens add up every internal step of a reply).")


def build_command(exe: str, model: str, session_id: Optional[str], chat: bool = False,
                  new_id: Optional[str] = None, name: Optional[str] = None, edit: bool = False) -> List[str]:
    """Resume `session_id`, or start the session `new_id` (named `name`) when there is nothing to resume."""
    if chat:
        cmd = [exe, "-p", "--output-format", "json", "--tools", "", "--max-turns", "1",
               "--append-system-prompt", _CHAT_NOTE, "--model", model]
    else:
        lists = claude_code._deny_lists()
        tools = claude_code.EDIT_TOOLS if edit else claude_code.READ_TOOLS
        deny = lists["read"] + (lists["edit"] if edit else [])
        cmd = [exe, "-p", "--output-format", "json", "--tools", ",".join(tools),
               "--disallowedTools", *deny, "--max-turns", str(EDIT_TURNS if edit else MAX_TURNS),
               "--append-system-prompt", _EDIT_NOTE if edit else _SYSTEM_NOTE, "--model", model]
        if edit:
            # Headless: nobody to ask, so edits would all be refused. Accepting them is safe only because
            # the deny rules above still win (same arrangement as modules/claude_code.py).
            cmd += ["--permission-mode", "acceptEdits"]
    if session_id:
        cmd += ["--resume", session_id]
    elif new_id:
        cmd += ["--session-id", new_id]
        if name:
            cmd += ["-n", name]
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
            "cost_usd": float(data.get("total_cost_usd") or 0.0),
            "turns": int(data.get("num_turns") or 1)}


def _run_cli(cmd: List[str], message: str, cwd: str = WORKSPACE_ROOT, timeout: int = TIMEOUT_S) -> Dict[str, Any]:
    kw: Dict[str, Any] = {}
    if os.name == "nt":
        kw["creationflags"] = subprocess.CREATE_NO_WINDOW
    try:
        proc = subprocess.Popen(cmd, cwd=cwd, env=claude_code.child_env(), stdin=subprocess.PIPE,
                                stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True,
                                encoding="utf-8", errors="replace", **kw)
    except OSError as e:
        raise ClaudeChatError(f"Couldn't start Claude Code ({type(e).__name__}).")
    try:
        out, err = proc.communicate(message, timeout=timeout)
    except subprocess.TimeoutExpired:
        claude_code._kill_tree(proc)
        raise ClaudeChatError(f"Claude took longer than {timeout // 60} minutes, so I stopped it.")
    return parse(proc.returncode, out, err)


def _title_from(text: str) -> str:
    return " ".join(text.split())[:40]


def add_session(sid: str, title: str = "", path: str = STATE) -> None:
    """A session the live view (modules/desk_sync.py) is about to start, in Lumi's list; it doesn't become the active one."""
    with _lock:
        st = _state(path)
        was = st.get("active")
        s = _add(st, "code", title)
        s["sid"], st["active"] = sid, was or s["id"]
        _save(st, path)


def note_turn(sid: str, title: str, result: Dict[str, Any], path: str = STATE) -> None:
    """A turn finished in the live view: the Island and !claude sessions count it too."""
    with _lock:
        st = _state(path)
        s = next((x for x in st["sessions"] if x.get("sid") == sid), None)
        if s is None:
            return                                        # another project's session: Lumi keeps no copy of it
        usage = result.get("usage") or {}
        n = sum(int(usage.get(k) or 0) for k in ("input_tokens", "cache_read_input_tokens", "cache_creation_input_tokens"))
        u = s.get("usage") or {}
        s["started"], s["title"] = True, s["title"] or title[:40]
        s["usage"] = {"turns": u.get("turns", 0) + 1, "input_tokens": u.get("input_tokens", 0) + n,
                      "output_tokens": u.get("output_tokens", 0) + int(usage.get("output_tokens") or 0),
                      "cost_usd": round(u.get("cost_usd", 0.0) + float(result.get("total_cost_usd") or 0), 6)}
        s["last_input_tokens"], s["updated"] = n // max(1, int(result.get("num_turns") or 1)), time.time()
        _save(st, path)


def _leased(sid: Optional[str], real: bool, fn):
    """One writer per conversation, whichever of Lumi's windows (or Claude's own) has it."""
    from modules import desk_sync
    try:
        with desk_sync.lease("claude", sid):
            if real and sid and desk_sync.enabled():
                who = desk_sync.service().providers["claude"].owner(sid)
                if who and who[0] == "desktop":
                    raise ClaudeChatError("Claude has this session open on this PC. Answer it there, or close it there first.")
            return fn()
    except desk_sync.SyncError as e:
        raise ClaudeChatError(str(e))


def send(message: str, path: str = STATE, runner=_run_cli) -> Dict[str, Any]:
    """Blocking. A slash command or a message to Claude -> {"text", "model", "command"?}."""
    text = str(message or "").strip()
    if not text:
        raise ClaudeChatError("Say something to Claude.")
    low = text.lower()
    cmd, _, arg = text.partition(" ")
    cmd, arg = cmd.lower(), arg.strip()
    if cmd == "/backend":
        return {"text": set_backend(arg, path) if arg else backend_text(path), "command": True, **status(path)}
    if cmd == "/edit":
        return {"text": set_edit(arg, path), "command": True, **status(path)}
    if cmd == "/model":
        return {"text": set_model(arg, path) if arg else model_text(path), "command": True, **status(path)}
    if cmd in ("/new", "/clear"):
        return {"text": new_session(arg, path), "command": True, **status(path)}
    if cmd == "/sessions":
        return {"text": sessions_text(path), "command": True, **status(path)}
    if cmd == "/switch":
        res = switch_session(arg, path)
        return {**res, "command": True, **status(path)}
    if cmd == "/rename":
        return {"text": rename_session(arg, path), "command": True, **status(path)}
    if cmd == "/delete":
        return {"text": delete_session(arg, path), "command": True, **status(path)}
    if cmd == "/resume":
        return {"text": resume_text(path), "command": True, **status(path)}
    if cmd == "/history":
        s = _active(_state(path))
        return {"text": "", "history": history(s["sid"]) if s and s["started"] else [], "command": True, **status(path)}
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
        with _lock:
            st = _state(path)
            s = _active(st)
            if s is None:
                s = _add(st, st.get("backend") if st.get("backend") in BACKENDS else "code")
            _save(st, path)                        # the session exists from the first message
            local, chat, started, sid = s["id"], s["backend"] == "chat", s["started"], s["sid"]
            title = s["title"] or _title_from(text)
        model = pinned_model(path) or CHAT_DEFAULT
        name = NAME_PREFIX + title
        edit = edit_enabled(path) and not chat
        try:
            res = _leased(sid if started else None, runner is _run_cli, lambda: runner(
                build_command(exe, model, sid if started else None, chat, None if started else sid, name, edit), text))
        except ClaudeChatError as e:
            if started and "session" in str(e).lower() and "open on this pc" not in str(e).lower():     # an expired session: start over once, same entry
                sid, started = str(uuid.uuid4()), False
                res = runner(build_command(exe, model, None, chat, sid, name, edit), text)
            else:
                raise
        with _lock:
            st = _state(path)
            s = _find(st, local)
            if s is not None:                       # (it may have been deleted while Claude was answering)
                s["sid"] = res.get("session_id") or sid
                s["started"] = True
                s["title"] = s["title"] or title
                u = s.get("usage") or {}
                s["usage"] = {"turns": u.get("turns", 0) + 1,
                              "input_tokens": u.get("input_tokens", 0) + res["input_tokens"],
                              "output_tokens": u.get("output_tokens", 0) + res["output_tokens"],
                              "cost_usd": round(u.get("cost_usd", 0.0) + res["cost_usd"], 6)}
                # the CLI adds up every internal turn of a reply, so the context now is about one turn's share
                s["last_input_tokens"] = res["input_tokens"] // max(1, int(res.get("turns") or 1))
                s["updated"] = time.time()
                _save(st, path)
        return {"text": res["text"], "model": model, "tokens": res["input_tokens"] + res["output_tokens"],
                **status(path)}
    finally:
        _busy.release()
