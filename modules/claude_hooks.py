"""
Claude Code on this PC, live in Lumi's activity feed (after Cove's AgentBridge).

Claude Code runs hook commands on its events; scripts/lumi_claude_hook.py forwards them here
through the local Event API (modules/event_server.py):

    POST /hook/claude             any hook event (SessionStart, UserPromptSubmit, PreToolUse,
                                  PostToolUse, Notification, Stop, SubagentStop, SessionEnd)
    POST /hook/claude/permission  a PermissionRequest, held open until you decide in Lumi

What you see:
  * each running session with what it's doing now: "Editing eval.py", "$ pytest", "Thinking";
  * a banner when a session finishes, with Claude's last message;
  * "Needs you" when Claude Code is waiting for input;
  * today's finished runs (data/tasks/claude_recap.json, today only);
  * Claude's permission prompts as Lumi approval cards (Approve / Deny). With no Lumi window
    open, or no answer within the timeout, the hook steps aside and Claude Code asks in its own
    window as usual: Lumi never denies on your behalf, and "Always allow" is never offered.

scripts/install_claude_hooks.py adds the hooks to ~/.claude/settings.json (with a backup) and
--remove takes them out again. Nothing here leaves the PC.

Also (after Cove):
  * Reply: answer a finished session from the dashboard; Lumi resumes it with
    `claude -p --resume <id>` in the session's own folder, and the answer comes back as a notice.
    Claude Code's own permission rules apply: a tool that needs approval asks through the
    PermissionRequest hook (Lumi's card), or is refused when nobody can answer.
  * Codex: POST /hook/codex takes Codex's notify JSON (scripts/lumi_codex_notify.py) and
    adds the finished turn to the recap.
"""

from __future__ import annotations

import json
import os
import threading
import time
from datetime import datetime
from typing import Any, Dict, List, Optional

from modules import activity_feed

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
RECAP_PATH = os.path.join(ROOT, "data", "tasks", "claude_recap.json")
PERMISSION_TIMEOUT_S = 100           # the hook script waits 110 s; Claude Code's default is 600
STALE_S = 30 * 60                    # a session with no event for this long drops off the live list
MAX_RECAP = 50
EDIT_TOOLS = {"Edit", "MultiEdit", "Write", "NotebookEdit"}

_lock = threading.Lock()
_sessions: Dict[str, Dict[str, Any]] = {}


def _short(text: Any, n: int) -> str:
    s = " ".join(str(text or "").split())
    return s if len(s) <= n else s[: n - 1] + "…"


def _project(cwd: str) -> str:
    return os.path.basename(os.path.normpath(cwd)) if cwd else "Claude Code"


def describe_tool(tool: str, args: Any) -> str:
    """What a tool call is doing, in a few words: "Editing eval.py", "$ pytest -q"."""
    a = args if isinstance(args, dict) else {}
    path = a.get("file_path") or a.get("notebook_path") or a.get("path") or ""
    name = os.path.basename(str(path)) if path else ""
    if tool in EDIT_TOOLS:
        return f"{'Writing' if tool == 'Write' else 'Editing'} {name or 'a file'}"
    if tool == "Read":
        return f"Reading {name or 'a file'}"
    if tool == "Bash":
        return "$ " + _short(a.get("command"), 60)
    if tool in ("Grep", "Glob"):
        return f"Searching {_short(a.get('pattern'), 40)}"
    if tool in ("WebFetch", "WebSearch"):
        return f"Web: {_short(a.get('url') or a.get('query'), 50)}"
    if tool in ("Task", "Agent"):
        return f"Subagent: {_short(a.get('description'), 50)}"
    return _short(tool, 40) or "Working"


def last_message(transcript_path: str, max_bytes: int = 256 * 1024) -> str:
    """Claude's last text reply from a session transcript (JSONL), or ""."""
    try:
        with open(transcript_path, "rb") as f:
            f.seek(0, os.SEEK_END)
            f.seek(max(0, f.tell() - max_bytes))
            lines = f.read().decode("utf-8", "replace").splitlines()
    except (OSError, TypeError, ValueError):
        return ""
    for line in reversed(lines):
        try:
            row = json.loads(line)
        except ValueError:
            continue
        msg = row.get("message") if isinstance(row, dict) else None
        if not isinstance(msg, dict) or msg.get("role") != "assistant":
            continue
        content = msg.get("content")
        if isinstance(content, str) and content.strip():
            return content.strip()
        if isinstance(content, list):
            text = " ".join(c.get("text", "") for c in content if isinstance(c, dict) and c.get("type") == "text")
            if text.strip():
                return text.strip()
    return ""


# ── recap (today's finished runs) ────────────────────────────────────

def _load_recap() -> List[dict]:
    try:
        with open(RECAP_PATH, "r", encoding="utf-8") as f:
            rows = json.load(f)
    except (OSError, ValueError):
        return []
    today = datetime.now().strftime("%Y-%m-%d")
    return [r for r in rows if isinstance(r, dict) and r.get("day") == today] if isinstance(rows, list) else []


def _save_recap(rows: List[dict]) -> None:
    os.makedirs(os.path.dirname(RECAP_PATH), exist_ok=True)
    tmp = RECAP_PATH + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(rows[:MAX_RECAP], f, ensure_ascii=False, indent=1)
    os.replace(tmp, RECAP_PATH)


def recap() -> List[dict]:
    with _lock:
        return _load_recap()


# ── events ───────────────────────────────────────────────────────────

def handle_hook(body: dict) -> dict:
    """One Claude Code hook event. Returns the session's row (or {} for an ignored event)."""
    event = str(body.get("hook_event_name") or "")
    sid = str(body.get("session_id") or "")[:64]
    if not event or not sid:
        raise ValueError("hook_event_name and session_id are required")
    now = time.time()
    cwd = str(body.get("cwd") or "")
    finished = None
    with _lock:
        row = _sessions.get(sid)
        if row is None:
            if event in ("SessionEnd",):
                return {}
            row = _sessions[sid] = {"id": sid, "project": _project(cwd), "cwd": cwd, "started": now,
                                    "status": "Starting", "state": "running", "prompt": "", "tools": 0}
        row["last"] = now
        if event == "UserPromptSubmit":
            row.update(state="running", status="Thinking", prompt=_short(body.get("prompt"), 120))
        elif event == "PreToolUse":
            row.update(state="running", status=describe_tool(str(body.get("tool_name") or ""), body.get("tool_input")))
            row["tools"] = row.get("tools", 0) + 1
        elif event == "PostToolUse":
            row.update(state="running", status="Thinking")
        elif event == "Notification":
            row.update(state="attention", status=_short(body.get("message") or "Needs your input", 120))
        elif event == "Stop":
            text = _short(body.get("last_assistant_message") or last_message(str(body.get("transcript_path") or "")), 600)
            row.update(state="done", status="Finished", reply=text)
            finished = dict(row)
        elif event == "SessionEnd":
            _sessions.pop(sid, None)
        elif event == "SessionStart":
            row.update(state="running", status="Started")
        out = dict(row)
    if finished:
        dur = max(0, int(finished["last"] - finished["started"]))
        entry = {"id": sid, "project": finished["project"], "prompt": finished.get("prompt", ""),
                 "reply": finished.get("reply", ""), "tools": finished.get("tools", 0), "duration_s": dur,
                 "time": finished["last"], "day": datetime.now().strftime("%Y-%m-%d"),
                 "cwd": finished.get("cwd", ""), "agent": "claude"}
        with _lock:
            rows = [r for r in _load_recap() if r.get("id") != sid or r.get("prompt") != entry["prompt"]]
            _save_recap([entry] + rows)
        activity_feed.notify(f"Claude Code finished · {finished['project']}", finished.get("reply") or "Done.",
                             "done", f"claude-{sid}")
    elif event == "Notification":
        activity_feed.notify(f"Claude Code needs you · {out['project']}", out["status"], "attention", f"claude-{sid}")
    else:
        activity_feed.touch()
    return out


def live_sessions(now: Optional[float] = None) -> List[dict]:
    """Running and waiting sessions, newest first (finished ones show in the recap)."""
    now = now or time.time()
    with _lock:
        for sid in [s for s, r in _sessions.items() if now - r.get("last", now) > STALE_S]:
            _sessions.pop(sid, None)
        rows = [dict(r) for r in _sessions.values() if r.get("state") != "done"]
    rows.sort(key=lambda r: r.get("last", 0), reverse=True)
    for r in rows:
        r.pop("cwd", None)
    return rows


def snapshot_extra() -> dict:
    rows = [{k: v for k, v in r.items() if k != "cwd"} for r in recap()[:10]]
    for r in rows:
        r["can_reply"] = r.get("agent", "claude") == "claude"
    return {"live": live_sessions(), "recap": rows}


# ── Codex (notify) ───────────────────────────────────────────────────

def handle_codex(body: dict) -> dict:
    """Codex's notify payload: {"type": "agent-turn-complete", "thread-id", "cwd"?,
    "input-messages": [...], "last-assistant-message"}."""
    if body.get("type") != "agent-turn-complete":
        return {}
    tid = str(body.get("thread-id") or body.get("turn-id") or "codex")[:64]
    msgs = body.get("input-messages") or []
    prompt = _short(msgs[-1] if msgs else "", 120)
    reply = _short(body.get("last-assistant-message") or "", 600)
    project = _project(str(body.get("cwd") or "")) if body.get("cwd") else "Codex"
    entry = {"id": tid, "project": f"Codex · {project}" if project != "Codex" else "Codex", "prompt": prompt,
             "reply": reply, "tools": 0, "duration_s": 0, "time": time.time(),
             "day": datetime.now().strftime("%Y-%m-%d"), "agent": "codex"}
    with _lock:
        rows = [r for r in _load_recap() if not (r.get("id") == tid and r.get("prompt") == prompt)]
        _save_recap([entry] + rows)
    activity_feed.notify(f"Codex finished · {project}", reply or "Done.", "done", f"codex-{tid}")
    return {"id": tid}


# ── reply to a finished session ──────────────────────────────────────

REPLY_TIMEOUT_S = 15 * 60


def _session_cwd(sid: str) -> Optional[str]:
    with _lock:
        row = _sessions.get(sid)
        if row and row.get("cwd"):
            return row["cwd"]
        for r in _load_recap():
            if r.get("id") == sid and r.get("cwd"):
                return r["cwd"]
    return None


def reply(sid: str, text: str, runner=None) -> dict:
    """Send a follow-up to a Claude Code session in the background. Raises ValueError when it
    can't (unknown session, folder gone, Claude Code missing)."""
    sid, text = str(sid or "").strip(), str(text or "").strip()
    if not sid or not text:
        raise ValueError("Say what to send.")
    if len(text) > 8000:
        raise ValueError("That reply is too long (8000 characters at most).")
    cwd = _session_cwd(sid)
    if not cwd or not os.path.isdir(cwd):
        raise ValueError("Lumi doesn't know that session's folder (it may be from before Lumi started).")
    if runner is None:
        from modules import claude_code
        exe = claude_code.find_cli()
        if not exe:
            raise ValueError("Claude Code isn't installed (claude.exe not found).")
        from modules import claude_chat
        runner = lambda: claude_chat._leased(sid, True, lambda: _run_reply(exe, sid, cwd, text))
    project = _project(cwd)
    with _lock:
        row = _sessions.setdefault(sid, {"id": sid, "project": project, "cwd": cwd, "started": time.time(),
                                         "tools": 0})
        row.update(state="running", status="Replying", prompt=_short(text, 120), last=time.time())
    activity_feed.touch()

    def work():
        try:
            answer = runner()
            kind, title = "done", f"Claude Code replied · {project}"
        except Exception as e:
            answer, kind, title = str(e)[:400], "error", f"Reply to Claude Code failed · {project}"
        with _lock:
            row = _sessions.get(sid)
            if row and row.get("status") == "Replying":
                row.update(state="done", status="Finished", reply=_short(answer, 600))
        activity_feed.notify(title, answer or "Done.", kind, f"claude-{sid}")

    threading.Thread(target=work, name="claude-reply", daemon=True).start()
    return {"id": sid, "project": project}


def _run_reply(exe: str, sid: str, cwd: str, text: str) -> str:
    import subprocess
    from modules import claude_code
    kw = {"creationflags": subprocess.CREATE_NO_WINDOW} if os.name == "nt" else {}
    proc = subprocess.Popen([exe, "-p", "--resume", sid, "--output-format", "json"], cwd=cwd,
                            env=claude_code.child_env(), stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                            stderr=subprocess.PIPE, text=True, encoding="utf-8", errors="replace", **kw)
    try:
        out, err = proc.communicate(text, timeout=REPLY_TIMEOUT_S)
    except subprocess.TimeoutExpired:
        claude_code._kill_tree(proc)
        raise RuntimeError("Claude took longer than 15 minutes, so Lumi stopped waiting.")
    try:
        data = json.loads(out.strip() or "null")
    except ValueError:
        data = None
    if not isinstance(data, dict):
        raise RuntimeError(" ".join((err or out or "no output").split())[:300])
    if data.get("is_error"):
        raise RuntimeError(str(data.get("result") or data.get("subtype") or "Claude reported an error")[:300])
    return str(data.get("result") or "").strip() or "Done."


# ── permission prompts ───────────────────────────────────────────────

def _preview(body: dict) -> str:
    tool = str(body.get("tool_name") or "")
    args = body.get("tool_input") if isinstance(body.get("tool_input"), dict) else {}
    head = f"Claude Code ({_project(str(body.get('cwd') or ''))}) wants to use {tool}"
    if tool == "Bash":
        return f"{head}:\n$ {_short(args.get('command'), 400)}"
    if tool in EDIT_TOOLS:
        old, new = str(args.get("old_string") or ""), str(args.get("new_string") or args.get("content") or "")
        diff = "".join(f"\n- {l}" for l in old.splitlines()[:12]) + "".join(f"\n+ {l}" for l in new.splitlines()[:12])
        return f"{head} on {args.get('file_path') or args.get('notebook_path') or 'a file'}:{diff}"
    return f"{head}:\n{_short(json.dumps(args, ensure_ascii=False, default=str), 400)}"


def decision_output(decision: Optional[str]) -> dict:
    """The hook's stdout for Claude Code. None -> {} (Claude Code asks in its own window)."""
    if decision not in ("approve", "decline"):
        return {}
    d = {"behavior": "allow"} if decision == "approve" else {
        "behavior": "deny", "message": "Denied in Lumi."}
    return {"hookSpecificOutput": {"hookEventName": "PermissionRequest", "decision": d}}


def handle_permission(body: dict, timeout: float = PERMISSION_TIMEOUT_S) -> dict:
    """Ask in Lumi's approval cards; blocks this (HTTP worker) thread until answered."""
    tool = str(body.get("tool_name") or "").strip()
    if not tool:
        raise ValueError("tool_name is required")
    sid = str(body.get("session_id") or "")[:64]
    if sid:
        with _lock:
            row = _sessions.get(sid)
            if row:
                row.update(state="attention", status=f"Waiting for approval: {tool}", last=time.time())
        activity_feed.touch()
    from modules import hitl_server
    try:
        decision = hitl_server.ask_or_defer_threadsafe(f"claude:{tool}", _preview(body), timeout)
    except Exception:
        decision = None
    if sid:
        with _lock:
            row = _sessions.get(sid)
            if row and row.get("state") == "attention":
                row.update(state="running", status="Thinking")
        activity_feed.touch()
    return decision_output(decision)


def reset_for_tests() -> None:
    with _lock:
        _sessions.clear()
