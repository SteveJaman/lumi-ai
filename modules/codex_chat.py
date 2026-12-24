"""
Quick Codex: chat with OpenAI Codex from Lumi's web app, on your ChatGPT plan (no API key).

    /model                   show the model and the choices (from your plan's model list)
    /model <slug>|default    pin a model, or use the one the Codex app is set to
    /effort low|medium|high|xhigh|default   reasoning effort
    /new [title]             start a new session (the old ones stay in the list)
    /sessions                list your sessions; /switch <number> goes to one
    /rename <title>          rename this session; /delete [number] removes one from Lumi's list
    /resume                  the command that continues this session in a terminal
    /usage                   tokens of this session and your plan's limits

Codex here is read-only: it reads the project and runs read-only commands in its sandbox, and
changes nothing. (On Windows the CLI falls back to read-only for workspace-write, and the only
way past that is running with no sandbox at all, which Lumi never does; edit in the Codex app.)

It runs the `codex` CLI that ships inside the Codex desktop app (or one on PATH, or
LUMI_CODEX_CLI) headless with `codex exec --json`, signed in with your ChatGPT account. It
refuses to run on an API-key sign-in, and OPENAI_API_KEY / CODEX_API_KEY are removed from its
environment, so nothing is billed to an API key. Each session is a real Codex thread: it is kept
in ~/.codex/sessions like the app's own, and `codex resume <id>` continues it.

The Codex desktop threads on this PC (~/.codex/sessions, titles from session_index.jsonl) are
listed read only; one started in Lumi's folder can continue here. Nothing in ~/.codex is changed
by Lumi, and the sign-in file is only read for its mode (never its tokens). Your plan's usage
(the 5-hour and weekly windows) comes from the rate-limit lines Codex writes in each thread.
State (sessions, pinned model, effort) lives in data/tasks/codex_chat.json.
"""

from __future__ import annotations

import glob
import json
import os
import platform
import re
import shutil
import subprocess
import threading
import time
import uuid
from typing import Any, Dict, List, Optional

from constants import WORKSPACE_ROOT

STATE = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "data", "tasks", "codex_chat.json")
EFFORTS = ("low", "medium", "high", "xhigh")
MAX_MESSAGE_CHARS = 8000
MAX_SESSIONS = 20
MAX_HISTORY = 40
DEFAULT_CONTEXT = 258_400
_SID = re.compile(r"[0-9a-fA-F-]{8,64}")
_NOTE = ("[Sent from Lumi's web dashboard on this PC. Answer conversationally and concisely. You are "
         "read-only here: if a task needs changes, say what to change or suggest doing it in the Codex app. "
         "Don't open .env files, credential or token files, or data/memories; say so if a task needs them.]\n\n")
_STRIP_ENV = ("OPENAI_API_KEY", "CODEX_API_KEY", "OPENAI_BASE_URL", "OPENAI_ORG_ID", "OPENAI_PROJECT_ID")

_lock = threading.Lock()
_busy = threading.Lock()
_cli_cache: Dict[str, Any] = {}


class CodexChatError(RuntimeError):
    pass


def timeout_s() -> int:
    try:
        return max(30, min(1800, int(os.environ.get("LUMI_CODEX_TIMEOUT_S", "600"))))
    except ValueError:
        return 600


# ── the CLI and the sign-in ─────────────────────────────────────────────────

def codex_home() -> str:
    return os.environ.get("CODEX_HOME") or os.path.join(os.path.expanduser("~"), ".codex")


def _app_install_dir() -> Optional[str]:
    """Where the Codex desktop app (a Store/MSIX package) is installed. WindowsApps can't be listed,
    so Windows is asked; about 2 s, so find_cli() caches the answer."""
    if os.name != "nt":
        return None
    try:
        out = subprocess.run(["powershell", "-NoProfile", "-NonInteractive", "-Command",
                              "(Get-AppxPackage -Name OpenAI.Codex | Sort-Object Version -Descending | "
                              "Select-Object -First 1).InstallLocation"],
                             capture_output=True, text=True, timeout=20, creationflags=subprocess.CREATE_NO_WINDOW)
        loc = (out.stdout or "").strip()
        return loc or None
    except (OSError, subprocess.SubprocessError):
        return None


def _npm_exe(shim: str) -> Optional[str]:
    """The native codex.exe behind an npm `codex.cmd` shim (never run the shim: cmd.exe misreads arguments)."""
    base = os.path.join(os.path.dirname(shim), "node_modules", "@openai", "codex")
    hits = glob.glob(os.path.join(base, "**", "codex.exe"), recursive=True)
    return sorted(hits)[-1] if hits else None


def find_cli() -> Optional[str]:
    """Path to a native codex executable, or None: LUMI_CODEX_CLI, then PATH, then the desktop app's own."""
    env = os.environ.get("LUMI_CODEX_CLI", "").strip()
    if env:
        return env if os.path.isfile(env) else None
    hit = _cli_cache.get("path")
    if hit and os.path.isfile(hit):
        return hit
    exe = shutil.which("codex")
    found = None
    if exe:
        low = exe.lower()
        if low.endswith(".exe") or (os.name != "nt" and not low.endswith((".cmd", ".bat", ".ps1"))):
            found = exe
        else:
            found = _npm_exe(exe)
    if not found and time.time() - _cli_cache.get("app_checked", 0) > 300:
        _cli_cache["app_checked"] = time.time()
        loc = _app_install_dir()
        if loc:
            cand = os.path.join(loc, "app", "resources", "codex.exe")
            found = cand if os.path.isfile(cand) else None
    if found:
        _cli_cache["path"] = found
    return found


def auth_mode() -> Optional[str]:
    """How Codex is signed in: "chatgpt" (your plan), "apikey", or None. Only the mode is read."""
    try:
        with open(os.path.join(codex_home(), "auth.json"), "r", encoding="utf-8") as f:
            data = json.load(f)
    except (OSError, ValueError):
        return None
    if not isinstance(data, dict):
        return None
    mode = str(data.get("auth_mode") or "").lower()
    if mode in ("chatgpt", "chatgptauthtokens"):
        return "chatgpt"
    if mode == "apikey" or (data.get("OPENAI_API_KEY") and not data.get("tokens")):
        return "apikey"
    return "chatgpt" if data.get("tokens") else None


def child_env() -> Dict[str, str]:
    """Codex runs on your ChatGPT sign-in: no API key or other endpoint can reach it from Lumi's .env."""
    env = dict(os.environ)
    for name in _STRIP_ENV:
        env.pop(name, None)
    return env


# ── models ──────────────────────────────────────────────────────────────────

def default_model() -> str:
    """The model the Codex app is set to (config.toml `model = ...`), or ""."""
    try:
        with open(os.path.join(codex_home(), "config.toml"), "r", encoding="utf-8") as f:
            for line in f:
                if line.lstrip().startswith("["):
                    break                                       # only the top-level table
                m = re.match(r'\s*model\s*=\s*"([^"]+)"', line)
                if m:
                    return m.group(1)
    except OSError:
        pass
    return ""


def models() -> List[Dict[str, Any]]:
    """Your plan's models, from the list the Codex app keeps (models_cache.json); listed ones only."""
    try:
        with open(os.path.join(codex_home(), "models_cache.json"), "r", encoding="utf-8") as f:
            data = json.load(f)
    except (OSError, ValueError):
        return []
    out = []
    for m in (data.get("models") if isinstance(data, dict) else None) or []:
        if not isinstance(m, dict) or m.get("visibility") != "list" or not m.get("slug"):
            continue
        out.append({"slug": str(m["slug"]), "name": str(m.get("display_name") or m["slug"]),
                    "description": str(m.get("description") or "")[:120],
                    "efforts": [str(x.get("effort")) for x in (m.get("supported_reasoning_levels") or [])
                                if isinstance(x, dict) and x.get("effort")],
                    "context_window": int(m.get("context_window") or 0)})
    return out


# ── state ───────────────────────────────────────────────────────────────────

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


def _state(path: str = STATE) -> Dict[str, Any]:
    st = _load(path)
    if not isinstance(st.get("sessions"), list):
        st["sessions"] = []
    return st


def _make(title: str = "", thread: Optional[str] = None) -> Dict[str, Any]:
    return {"id": uuid.uuid4().hex[:8], "title": title, "thread": thread, "history": [],
            "usage": {}, "last_input_tokens": 0, "updated": time.time()}


def _find(st, sid):
    return next((s for s in st.get("sessions", []) if s.get("id") == sid), None)


def _active(st):
    return _find(st, st.get("active"))


def _ordered(st):
    return sorted(st.get("sessions", []), key=lambda s: s.get("updated", 0), reverse=True)


def _add(st, title: str = "", thread: Optional[str] = None) -> Dict[str, Any]:
    s = _make(title, thread)
    st["sessions"].append(s)
    st["active"] = s["id"]
    if len(st["sessions"]) > MAX_SESSIONS:                # drop the least recently used (never the active one)
        old = sorted((x for x in st["sessions"] if x["id"] != s["id"]), key=lambda x: x.get("updated", 0))
        st["sessions"].remove(old[0])
    return s


def _pick(st, arg: str):
    arg = (arg or "").strip()
    rows = _ordered(st)
    if arg.isdigit() and 1 <= int(arg) <= len(rows):
        return rows[int(arg) - 1]
    return next((s for s in rows if arg and (s["id"] == arg or (s.get("thread") or "").startswith(arg))), None)


def pinned_model(path: str = STATE) -> Optional[str]:
    m = _load(path).get("model")
    return m if isinstance(m, str) and m else None


def effort(path: str = STATE) -> Optional[str]:
    e = _load(path).get("effort")
    return e if e in EFFORTS else None


def _set(key: str, value, path: str = STATE) -> None:
    with _lock:
        st = _load(path)
        if value is None:
            st.pop(key, None)
        else:
            st[key] = value
        _save(st, path)


def set_model(arg: str, path: str = STATE) -> str:
    arg = (arg or "").strip()
    if arg.lower() in ("default", "auto"):
        _set("model", None, path)
        return f"Model: the Codex app's default ({default_model() or 'whatever Codex picks'})."
    known = [m["slug"] for m in models()]
    if not re.fullmatch(r"[A-Za-z0-9._:-]{1,64}", arg) or (known and arg not in known):
        return f"Unknown model '{arg}'. " + (f"Choose one of: {', '.join(known)}, default." if known else "")
    _set("model", arg, path)
    return f"Model set to {arg}."


def model_text(path: str = STATE) -> str:
    cur = pinned_model(path)
    lines = [f"Model: {cur or 'default'}" + ("" if cur else f" ({default_model() or 'the Codex app’s choice'})")]
    lines += [f"  /model {m['slug']}: {m['description']}" for m in models()]
    return "\n".join(lines + ["  /model default: use the Codex app's model"])


def set_effort(arg: str, path: str = STATE) -> str:
    arg = (arg or "").strip().lower()
    if arg in ("default", "auto"):
        _set("effort", None, path)
        return "Reasoning effort: the Codex app's default."
    if arg not in EFFORTS:
        return f"Reasoning effort is {effort(path) or 'default'}. /effort {'|'.join(EFFORTS)}|default."
    _set("effort", arg, path)
    return f"Reasoning effort set to {arg}."


def new_session(title: str = "", path: str = STATE) -> str:
    with _lock:
        st = _state(path)
        _add(st, title.strip()[:60])
        _save(st, path)
    return "Started a new Codex session." + (f" ({title.strip()[:60]})" if title.strip() else "")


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
    return f"Renamed to '{title}'."


def delete_session(arg: str = "", path: str = STATE) -> str:
    with _lock:
        st = _state(path)
        s = _pick(st, arg) if arg.strip() else _active(st)
        if not s:
            return "No such session."
        st["sessions"] = [x for x in st["sessions"] if x["id"] != s["id"]]
        if st.get("active") == s["id"]:
            st["active"] = next((x["id"] for x in _ordered(st)), None)
        _save(st, path)
    return f"Removed '{s['title'] or 'untitled'}' from Lumi's list. The thread is still in Codex."


def switch_session(arg: str, path: str = STATE) -> Dict[str, Any]:
    with _lock:
        st = _state(path)
        s = _pick(st, arg)
        if not s:
            return {"text": "No such session. /sessions lists them."}
        st["active"] = s["id"]
        _save(st, path)
    return {"text": f"Switched to '{s['title'] or 'untitled'}'.", "history": list(s.get("history") or [])}


def sessions_text(path: str = STATE) -> str:
    st = _state(path)
    rows = _ordered(st)
    if not rows:
        return "No sessions yet. Send a message to start one."
    lines = [f"{'>' if s['id'] == st.get('active') else ' '} {i}. {s['title'] or 'untitled'}  "
             f"[{(s.get('usage') or {}).get('turns', 0)} msg]" for i, s in enumerate(rows, 1)]
    return "\n".join(lines + ["", "/switch <number> to change, /new to start another."])


def resume_text(path: str = STATE) -> str:
    s = _active(_state(path))
    if not s or not s.get("thread"):
        return "This session hasn't started yet. Send a message first."
    return f"Continue it in a terminal (in {WORKSPACE_ROOT}):\n  codex resume {s['thread']}"


# ── Codex threads on this PC (read only) ────────────────────────────────────

def _rollouts(limit: int = 200) -> List[str]:
    """Newest thread logs first: ~/.codex/sessions/YYYY/MM/DD/rollout-*.jsonl."""
    files = glob.glob(os.path.join(codex_home(), "sessions", "*", "*", "*", "rollout-*.jsonl"))
    files.sort(key=lambda p: os.path.getmtime(p) if os.path.exists(p) else 0, reverse=True)
    return files[:limit]


def rollout_path(thread: str) -> Optional[str]:
    if not _SID.fullmatch(thread or ""):
        return None
    hits = glob.glob(os.path.join(codex_home(), "sessions", "*", "*", "*", f"rollout-*-{thread}.jsonl"))
    return hits[0] if hits else None


def _texts(content) -> str:
    return "\n".join(str(c.get("text") or "") for c in content or []
                     if isinstance(c, dict) and c.get("type") in ("input_text", "output_text")).strip()


_meta_cache: Dict[str, Any] = {}


BIG_LOG = 12 * 1024 * 1024            # a long thread's log runs to hundreds of MB: only its two ends are read


def _log_lines(path: str):
    with open(path, "rb") as f:
        size = os.fstat(f.fileno()).st_size
        if size > BIG_LOG:
            for _ in range(40):                          # the folder and first message are at the start
                yield f.readline().decode("utf-8", "replace")
            if size - BIG_LOG // 2 > f.tell():
                f.seek(size - BIG_LOG // 2)
                f.readline()
        for line in f:
            yield line.decode("utf-8", "replace")


def thread_meta(path: str) -> Dict[str, str]:
    """Where a thread runs and its first message, from the start of its log; kept, since they don't change."""
    hit = _meta_cache.get(path)
    if hit and hit["first"]:
        return hit
    out = {"cwd": "", "originator": "", "first": ""}
    try:
        with open(path, "rb") as f:
            for _ in range(400):
                line = f.readline()
                if not line or out["first"] or f.tell() > BIG_LOG:
                    break
                try:
                    o = json.loads(line)
                except ValueError:
                    continue
                p = o.get("payload") or {}
                if o.get("type") == "session_meta":
                    out["cwd"], out["originator"] = str(p.get("cwd") or ""), str(p.get("originator") or "")
                elif o.get("type") == "response_item" and p.get("type") == "message" and p.get("role") == "user":
                    text = _texts(p.get("content"))
                    if text.startswith(_NOTE[:30]) and "]" in text:
                        text = text.split("]", 1)[1].strip()
                    if text and not text.startswith(("<", "# AGENTS.md")):
                        out["first"] = text[:400]
    except OSError:
        pass
    _meta_cache[path] = out
    return out


def thread_state(thread: str, updated: float, max_age: float = 600) -> str:
    """"working" while its log has a turn that started and hasn't ended (only a log written to lately is read)."""
    path = rollout_path(thread) if time.time() - updated < max_age else None
    if not path:
        return "idle"
    try:
        with open(path, "rb") as f:
            f.seek(max(0, os.fstat(f.fileno()).st_size - 2 * 1024 * 1024))
            data = f.read()
    except OSError:
        return "idle"
    end = max(data.rfind(b'"type":"task_complete"'), data.rfind(b'"type":"turn_aborted"'))
    return "working" if data.rfind(b'"type":"task_started"') > end else "idle"


def read_rollout(path: str, history_limit: int = 80) -> Dict[str, Any]:
    """A thread log -> {"cwd", "originator", "history", "limits", "context_window", "last_input"}."""
    out: Dict[str, Any] = {"cwd": "", "originator": "", "history": [], "limits": None,
                           "context_window": 0, "last_input": 0, "first": ""}
    try:
        for line in _log_lines(path):
            try:
                o = json.loads(line)
            except ValueError:
                continue
            p = o.get("payload") or {}
            t = o.get("type")
            if t == "session_meta":
                out["cwd"] = str(p.get("cwd") or "")
                out["originator"] = str(p.get("originator") or "")
            elif t == "response_item" and p.get("type") == "message" and p.get("role") in ("user", "assistant"):
                text = _texts(p.get("content"))
                if not text or text.startswith("<"):
                    continue                                # environment and instruction blocks
                if p["role"] == "user" and text.startswith(_NOTE[:30]):
                    text = text.split("]", 1)[1].strip() if "]" in text else text   # Lumi's own note
                if p["role"] == "user" and not out["first"]:
                    out["first"] = text
                out["history"].append({"role": "me" if p["role"] == "user" else "codex", "text": text[:4000]})
            elif t == "event_msg" and p.get("type") == "token_count":
                info = p.get("info") or {}
                last = info.get("last_token_usage") or {}
                out["last_input"] = int(last.get("input_tokens") or 0) or out["last_input"]
                out["context_window"] = int(info.get("model_context_window") or 0) or out["context_window"]
                if p.get("rate_limits"):
                    out["limits"] = p["rate_limits"]
    except OSError:
        pass
    out["history"] = out["history"][-history_limit:]
    return out


def _names() -> Dict[str, str]:
    names: Dict[str, str] = {}
    try:
        with open(os.path.join(codex_home(), "session_index.jsonl"), "r", encoding="utf-8", errors="replace") as f:
            for line in f:
                try:
                    o = json.loads(line)
                except ValueError:
                    continue
                if o.get("id") and o.get("thread_name"):
                    names[str(o["id"])] = str(o["thread_name"])
    except OSError:
        pass
    return names


def _same_folder(a: str, b: str) -> bool:
    try:
        return os.path.normcase(os.path.abspath(a)) == os.path.normcase(os.path.abspath(b))
    except (TypeError, ValueError):
        return False


def desktop_threads(limit: int = 40, root: str = WORKSPACE_ROOT) -> List[Dict[str, Any]]:
    """Every Codex thread on this PC, newest first (the app's, terminals', and Lumi's own)."""
    names = _names()
    rows: List[Dict[str, Any]] = []
    for p in _rollouts(limit * 2):
        m = re.search(r"([0-9a-fA-F-]{36})\.jsonl$", p)
        if not m:
            continue
        thread = m.group(1)
        try:
            st = os.stat(p)
        except OSError:
            continue
        meta = thread_meta(p)
        title = names.get(thread) or meta["first"] or "Untitled thread"
        folder = meta["cwd"]
        rows.append({"thread": thread, "title": " ".join(title.split())[:120], "folder": folder,
                     "folder_name": os.path.basename(folder.rstrip("\\/")) or folder,
                     "updated": st.st_mtime, "here": bool(folder) and _same_folder(folder, root),
                     "app": meta["originator"] != "codex_exec"})
        if len(rows) >= limit:
            break
    return rows


def desktop_history(thread: str, limit: int = 80) -> List[Dict[str, str]]:
    p = rollout_path(thread)
    if not p:
        raise CodexChatError("That thread isn't on this PC.")
    return read_rollout(p, limit)["history"]


def continue_thread(thread: str, title: str = "", path: str = STATE, root: str = WORKSPACE_ROOT) -> Dict[str, Any]:
    """Pick up a Codex thread from Lumi's folder here: later messages resume it."""
    p = rollout_path(thread)
    if not p:
        raise CodexChatError("That thread isn't on this PC.")
    r = read_rollout(p, MAX_HISTORY)
    if not _same_folder(r["cwd"], root):
        raise CodexChatError("Only threads from Lumi's own folder can continue here; others continue in Codex.")
    with _lock:
        st = _state(path)
        s = next((x for x in st["sessions"] if x.get("thread") == thread), None)
        if s is None:
            s = _add(st, (title or "Codex thread")[:80], thread)
        s["history"] = r["history"][-MAX_HISTORY:]
        s["updated"] = time.time()
        st["active"] = s["id"]
        _save(st, path)
    return {"text": f"Continuing '{s['title'] or 'untitled'}' here.", "history": s["history"]}


# ── plan limits ─────────────────────────────────────────────────────────────

def _window(w) -> Optional[Dict[str, Any]]:
    if not isinstance(w, dict) or w.get("used_percent") is None:
        return None
    return {"used_percent": float(w.get("used_percent") or 0), "window_minutes": int(w.get("window_minutes") or 0),
            "resets_at": int(w.get("resets_at") or 0)}


def plan_limits() -> Optional[Dict[str, Any]]:
    """Your plan's usage windows, from the newest thread log that has them (no request is made)."""
    for p in _rollouts(15):
        lim = read_rollout(p, 0)["limits"]
        if isinstance(lim, dict):
            return {"plan": str(lim.get("plan_type") or ""), "primary": _window(lim.get("primary")),
                    "secondary": _window(lim.get("secondary")),
                    "reached": lim.get("rate_limit_reached_type"),
                    "as_of": os.path.getmtime(p)}
    return None


# ── running Codex ───────────────────────────────────────────────────────────

def build_command(exe: str, thread: Optional[str], model: Optional[str], effort_: Optional[str],
                  root: str = WORKSPACE_ROOT) -> List[str]:
    """`codex exec` for a new thread (read-only sandbox), `codex exec resume <thread>` to continue
    one (it keeps the sandbox it started with). The prompt goes on stdin."""
    if thread:
        cmd = [exe, "exec", "resume", thread, "--json", "--skip-git-repo-check"]
    else:
        cmd = [exe, "exec", "--json", "--skip-git-repo-check", "-C", root, "-s", "read-only"]
    cmd += ["-c", 'approval_policy="never"']          # headless: nobody to ask; the sandbox is the limit
    if model:
        cmd += ["-m", model]
    if effort_:
        cmd += ["-c", f'model_reasoning_effort="{effort_}"']
    return cmd + ["-"]


def parse(code: int, out: str, err: str) -> Dict[str, Any]:
    """`codex exec --json` events -> {"text", "thread", "input_tokens", "output_tokens", "changes"}."""
    thread, finals, msgs, changes, errors = None, [], [], [], []
    usage: Dict[str, Any] = {}
    for line in (out or "").splitlines():
        line = line.strip()
        if not line.startswith("{"):
            continue
        try:
            o = json.loads(line)
        except ValueError:
            continue
        t = o.get("type")
        if t == "thread.started":
            thread = o.get("thread_id")
        elif t == "item.completed":
            it = o.get("item") or {}
            kind = it.get("type")
            if kind == "agent_message" and str(it.get("text") or "").strip():
                (finals if it.get("phase") == "final_answer" else msgs).append(str(it["text"]).strip())
            elif kind == "file_change":
                for c in it.get("changes") or []:
                    if isinstance(c, dict) and c.get("path"):
                        changes.append(f"{c.get('kind') or 'edit'} {os.path.basename(str(c['path']))}")
            elif kind == "error" and it.get("message"):
                errors.append(str(it["message"]))
        elif t == "turn.completed":
            usage = o.get("usage") or {}
        elif t in ("turn.failed", "error"):
            e = o.get("error") if isinstance(o.get("error"), dict) else {}
            errors.append(str(e.get("message") or o.get("message") or "unknown error"))
    text = "\n\n".join(finals) or (msgs[-1] if msgs else "")
    if not text:
        blob = " ".join(errors) or " ".join((err or out or "no output").split())
        low = blob.lower()
        if "401" in low or "unauthorized" in low or "log in" in low or "login" in low or "sign in" in low:
            raise CodexChatError("Codex isn't signed in. Open the Codex app (or run `codex login`) and sign in with ChatGPT.")
        if "active writer" in low:
            raise CodexChatError("ChatGPT has this conversation open. Answer it on the Code page, where your message "
                                 "joins ChatGPT's queue, or start another with /new.")
        if "usage limit" in low or "rate limit" in low or "429" in low:
            raise CodexChatError(f"Your ChatGPT plan's Codex limit is used up for now: {blob[:240]}")
        raise CodexChatError(f"Codex didn't return an answer (exit {code}): {blob[:240]}")
    return {"text": text, "thread": thread, "changes": changes,
            "input_tokens": int(usage.get("input_tokens") or 0),
            "cached_tokens": int(usage.get("cached_input_tokens") or 0),
            "output_tokens": int(usage.get("output_tokens") or 0) + int(usage.get("reasoning_output_tokens") or 0)}


def _kill_tree(proc: subprocess.Popen) -> None:
    try:
        if os.name == "nt":
            subprocess.run(["taskkill", "/T", "/F", "/PID", str(proc.pid)], capture_output=True, timeout=10,
                           creationflags=subprocess.CREATE_NO_WINDOW)
        else:
            proc.kill()
    except Exception:
        pass
    try:
        proc.communicate(timeout=5)
    except Exception:
        pass


def _run_cli(cmd: List[str], message: str, cwd: str = WORKSPACE_ROOT, timeout: Optional[int] = None) -> Dict[str, Any]:
    kw: Dict[str, Any] = {}
    if os.name == "nt":
        kw["creationflags"] = subprocess.CREATE_NO_WINDOW
    try:
        proc = subprocess.Popen(cmd, cwd=cwd, env=child_env(), stdin=subprocess.PIPE,
                                stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True,
                                encoding="utf-8", errors="replace", **kw)
    except OSError as e:
        raise CodexChatError(f"Couldn't start Codex ({type(e).__name__}).")
    limit = timeout or timeout_s()
    try:
        out, err = proc.communicate(message, timeout=limit)
    except subprocess.TimeoutExpired:
        _kill_tree(proc)
        raise CodexChatError(f"Codex took longer than {limit // 60} minutes, so I stopped it.")
    return parse(proc.returncode, out, err)


def _context_window(model: Optional[str]) -> int:
    for m in models():
        if m["slug"] == (model or default_model()) and m["context_window"]:
            return m["context_window"]
    return DEFAULT_CONTEXT


def status(path: str = STATE, check_cli: bool = False) -> Dict[str, Any]:
    st = _state(path)
    s = _active(st)
    last_in = int((s or {}).get("last_input_tokens") or 0)
    cw = int((s or {}).get("context_window") or 0) or _context_window(pinned_model(path))
    out = {"pinned": pinned_model(path) or "default", "default_model": default_model(),
           "effort": effort(path) or "default", "auth": auth_mode(),
           "session": bool(s and s.get("thread")), "usage": (s or {}).get("usage") or {},
           "context_pct": min(100, round(100 * last_in / cw)) if last_in else 0,
           "active": (s or {}).get("id"), "thread": (s or {}).get("thread"),
           "sessions": [{"id": x["id"], "title": x["title"] or "untitled",
                         "turns": (x.get("usage") or {}).get("turns", 0)} for x in _ordered(st)]}
    out["available"] = (find_cli() is not None) if check_cli else bool(_cli_cache.get("path") or
                                                                       os.environ.get("LUMI_CODEX_CLI"))
    return out


def _git_branch(root: str) -> str:
    try:
        out = subprocess.run(["git", "rev-parse", "--abbrev-ref", "HEAD"], cwd=root, capture_output=True,
                             text=True, timeout=5, **({"creationflags": subprocess.CREATE_NO_WINDOW}
                                                      if os.name == "nt" else {}))
        return out.stdout.strip() if out.returncode == 0 else ""
    except (OSError, subprocess.SubprocessError):
        return ""


def environment(root: str = WORKSPACE_ROOT, path: str = STATE) -> Dict[str, Any]:
    """What the Codex page shows: where it runs, the models, AGENTS.md, your plan's usage (read only)."""
    instructions = ""
    for name in ("AGENTS.md", "CLAUDE.md"):
        try:
            with open(os.path.join(root, name), "r", encoding="utf-8", errors="replace") as f:
                instructions = f.read(6000)
            instructions_file = name
            break
        except OSError:
            instructions_file = ""
    return {"computer": platform.node() or "this computer", "folder": root,
            "folder_name": os.path.basename(root.rstrip("/\\")), "branch": _git_branch(root),
            "instructions": instructions, "instructions_file": instructions_file,
            "models": models(), "limits": plan_limits(), "cli": find_cli() is not None,
            **status(path, check_cli=True)}


def usage_text(path: str = STATE) -> str:
    u = (_active(_state(path)) or {}).get("usage") or {}
    lines = [f"This session: {u.get('turns', 0)} message(s), {u.get('input_tokens', 0):,} input "
             f"({u.get('cached_tokens', 0):,} cached) + {u.get('output_tokens', 0):,} output tokens, on your plan."
             if u else "No usage yet in this session."]
    lim = plan_limits()
    if lim:
        for key, label in (("primary", "5-hour window"), ("secondary", "Weekly window")):
            w = lim.get(key)
            if w:
                when = time.strftime("%a %H:%M", time.localtime(w["resets_at"])) if w["resets_at"] else "?"
                lines.append(f"{label}: {w['used_percent']:.0f}% used, resets {when}.")
        if lim.get("plan"):
            lines.append(f"Plan: ChatGPT {lim['plan'].title()}.")
    return "\n".join(lines)


def _title_from(text: str) -> str:
    return " ".join(text.split())[:40]


def note_turn(thread: str, title: str, asked: str, reply: str, context: int, tokens: int, path: str = STATE) -> None:
    """A turn finished in the live view (modules/desk_sync.py): the Island and !codex sessions see it too."""
    with _lock:
        st = _state(path)
        s = next((x for x in st["sessions"] if x.get("thread") == thread), None)
        if s is None:
            was = st.get("active")
            s = _add(st, title[:80], thread)
            st["active"] = was or s["id"]                 # watching one conversation never switches another
        s["history"] = (list(s.get("history") or []) + [{"role": "me", "text": asked[:4000]},
                                                        {"role": "codex", "text": reply[:4000]}])[-MAX_HISTORY:]
        u = s.get("usage") or {}
        s["usage"] = {**u, "turns": u.get("turns", 0) + 1, "input_tokens": u.get("input_tokens", 0) + int(tokens or 0)}
        s["last_input_tokens"], s["updated"] = int(context or 0) or s.get("last_input_tokens", 0), time.time()
        _save(st, path)


def _leased(thread: Optional[str], fn):
    """One writer per conversation, whichever of Lumi's windows it comes from."""
    from modules import desk_sync
    try:
        with desk_sync.lease("codex", thread):
            return fn()
    except desk_sync.SyncError as e:
        raise CodexChatError(str(e))


def send(message: str, path: str = STATE, runner=_run_cli) -> Dict[str, Any]:
    """Blocking. A slash command or a message to Codex -> {"text", "model", "command"?, ...status}."""
    text = str(message or "").strip()
    if not text:
        raise CodexChatError("Say something to Codex.")
    cmd, _, arg = text.partition(" ")
    cmd, arg = cmd.lower(), arg.strip()
    simple = {"/model": lambda: set_model(arg, path) if arg else model_text(path),
              "/effort": lambda: set_effort(arg, path),
              "/new": lambda: new_session(arg, path), "/clear": lambda: new_session(arg, path),
              "/sessions": lambda: sessions_text(path),
              "/rename": lambda: rename_session(arg, path),
              "/delete": lambda: delete_session(arg, path),
              "/resume": lambda: resume_text(path),
              "/usage": lambda: usage_text(path), "/limits": lambda: usage_text(path),
              "/help": lambda: __doc__.split("\n\n")[1]}
    if cmd in simple:
        return {"text": simple[cmd](), "command": True, **status(path)}
    if cmd == "/switch":
        return {**switch_session(arg, path), "command": True, **status(path)}
    if cmd == "/history":
        s = _active(_state(path))
        return {"text": "", "history": list((s or {}).get("history") or []), "command": True, **status(path)}
    if len(text) > MAX_MESSAGE_CHARS:
        raise CodexChatError(f"That's too long ({len(text)} characters; the limit is {MAX_MESSAGE_CHARS}).")
    exe = find_cli()
    if exe is None:
        raise CodexChatError("Codex isn't installed. Install the Codex app (or the codex CLI) and sign in with ChatGPT.")
    auth = auth_mode()
    if auth == "apikey":
        raise CodexChatError("Codex is signed in with an API key, not your ChatGPT plan. Sign in with ChatGPT "
                             "in the Codex app (or `codex login`) and try again.")
    if auth is None:
        raise CodexChatError("Codex isn't signed in. Open the Codex app (or run `codex login`) and sign in with ChatGPT.")
    if not _busy.acquire(blocking=False):
        raise CodexChatError("Codex is still answering the last message.")
    try:
        with _lock:
            st = _state(path)
            s = _active(st) or _add(st)
            _save(st, path)
            local, thread = s["id"], s.get("thread")
            title = s["title"] or _title_from(text)
        model, eff = pinned_model(path), effort(path)
        prompt = text if thread else _NOTE + text
        try:
            res = _leased(thread, lambda: runner(build_command(exe, thread, model, eff), prompt))
        except CodexChatError as e:
            if thread and ("not found" in str(e).lower() or "no rollout" in str(e).lower()):
                thread = None                                  # the thread is gone: start over once
                res = runner(build_command(exe, None, model, eff), _NOTE + text)
            else:
                raise
        reply = res["text"] + (("\n\nChanged: " + ", ".join(res["changes"][:12])) if res.get("changes") else "")
        with _lock:
            st = _state(path)
            s = _find(st, local)
            if s is not None:                       # (it may have been deleted while Codex was answering)
                s["thread"] = res.get("thread") or thread
                s["title"] = s["title"] or title
                hist = list(s.get("history") or []) + [{"role": "me", "text": text[:4000]},
                                                       {"role": "codex", "text": reply[:4000]}]
                s["history"] = hist[-MAX_HISTORY:]
                u = s.get("usage") or {}
                s["usage"] = {"turns": u.get("turns", 0) + 1,
                              "input_tokens": u.get("input_tokens", 0) + res["input_tokens"],
                              "cached_tokens": u.get("cached_tokens", 0) + res.get("cached_tokens", 0),
                              "output_tokens": u.get("output_tokens", 0) + res["output_tokens"]}
                s["last_input_tokens"] = res["input_tokens"]
                rp = rollout_path(s["thread"] or "")
                if rp:                                  # Codex's own count of this turn's context, if logged
                    r = read_rollout(rp, 0)
                    s["last_input_tokens"] = r["last_input"] or s["last_input_tokens"]
                    s["context_window"] = r["context_window"] or s.get("context_window", 0)
                s["updated"] = time.time()
                _save(st, path)
        return {"text": reply, "model": model or default_model() or "codex",
                "tokens": res["input_tokens"] + res["output_tokens"], **status(path)}
    finally:
        _busy.release()


# ── web routes ──────────────────────────────────────────────────────────────

def register(router, server) -> None:
    """/api/codex_chat*: the web Codex page. Logged in, on this PC only, origin + CSRF on every POST;
    none of these are in the remote allowlist."""
    import asyncio
    from aiohttp import web
    from modules.socketIO import _json_error

    def gate(request):
        if not server._current_user(request):
            return _json_error(401, "Not logged in.")
        if not server._is_local(request):
            return _json_error(403, "Codex is only used on this PC.")
        return None

    async def body_of(request):
        err = gate(request)
        if err:
            return None, err
        if not server._origin_ok(request):
            return None, _json_error(403, "Bad origin.")
        try:
            body = await request.json()
        except Exception:
            body = {}
        body = body if isinstance(body, dict) else {}
        ok, why = server._require_csrf(request, body)
        if not ok:
            return None, _json_error(403, why)
        return body, None

    async def run(fn, *a):
        return await asyncio.get_running_loop().run_in_executor(None, lambda: fn(*a))

    async def get_status(request):
        return gate(request) or web.json_response(await run(status))

    async def get_environment(request):
        return gate(request) or web.json_response(await run(environment))

    async def post_send(request):
        body, err = await body_of(request)
        if err:
            return err
        try:
            res = await run(send, str(body.get("text") or ""))
        except CodexChatError as e:
            return web.json_response({"ok": False, "error": str(e), **(await run(status))})
        return web.json_response({"ok": True, **res})

    async def get_threads(request):
        return gate(request) or web.json_response({"threads": await run(desktop_threads)})

    async def get_thread_history(request):
        err = gate(request)
        if err:
            return err
        try:
            return web.json_response({"history": await run(desktop_history, request.query.get("thread", ""))})
        except CodexChatError as e:
            return _json_error(404, str(e))

    async def post_continue(request):
        body, err = await body_of(request)
        if err:
            return err
        try:
            res = await run(continue_thread, str(body.get("thread") or ""), str(body.get("title") or ""))
        except CodexChatError as e:
            return _json_error(400, str(e))
        return web.json_response({"ok": True, **res, **(await run(status))})

    router.add_get("/api/codex_chat", get_status)
    router.add_get("/api/codex_chat/environment", get_environment)
    router.add_post("/api/codex_chat", post_send)
    router.add_get("/api/codex_chat/threads", get_threads)
    router.add_get("/api/codex_chat/threads/history", get_thread_history)
    router.add_post("/api/codex_chat/threads/continue", post_continue)
