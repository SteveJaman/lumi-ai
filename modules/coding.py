"""The Code page's shared parts: what changed in the project, a review of it, a terminal, and jobs for
Lumi's own agents. The conversations stay with their providers: Claude (modules/claude_chat.py),
Codex (modules/codex_chat.py) and the agent team (modules/team.py). Page: web/coding_page.js.

  GET  /api/coding                       the folder, branch, changed files and recent agent jobs
  GET  /api/coding/diff?path=            one changed file against the last commit
  POST /api/coding/review {provider, path?}   ask Claude or Codex to review the changes
  POST /api/coding/run {command}         run a command: the same approval card and limits as run_command
  POST /api/coding/job {text}            a job for the agent team, in a new chat

Host only, logged in; the POSTs need the same origin and the CSRF token (not in the remote allowlist).
Private files (keys, sign-ins, memories: agent_tools.is_private) are named but never shown or sent.
"""

from __future__ import annotations

import asyncio
import os
import subprocess
from typing import Any, Dict, List, Optional

DIFF_CHARS = 60_000           # one file on the page
REVIEW_CHARS = 60_000         # all of them, sent for review
MAX_FILES = 300
APPROVAL_S = 300.0
REVIEW_ASK = ("Review this uncommitted change to Lumi's code. Look for real bugs first, then risky edge cases. For each: "
              "the file and line, what goes wrong and how to fix it. Skip style. If it's fine, say so in one line.\n\n")


class CodingError(ValueError):
    pass


def root() -> str:
    from modules.agent_tools import WORKSPACE_ROOT
    return WORKSPACE_ROOT


def _git(*args: str, cwd: Optional[str] = None) -> str:
    flags = {"creationflags": subprocess.CREATE_NO_WINDOW} if os.name == "nt" else {}
    try:
        r = subprocess.run(["git", "-c", "core.quotepath=off", *args], cwd=cwd or root(), capture_output=True,
                           text=True, encoding="utf-8", errors="replace", timeout=20, **flags)
    except (OSError, subprocess.SubprocessError) as e:
        raise CodingError(f"Git didn't answer ({type(e).__name__}).") from e
    if r.returncode != 0:
        raise CodingError((r.stderr or "Git refused that.").strip().splitlines()[0][:200])
    return r.stdout


def _private(rel: str) -> bool:
    from modules.agent_tools import is_private
    return is_private(os.path.realpath(os.path.join(root(), rel)))


def changes() -> List[Dict[str, Any]]:
    """Files that differ from the last commit: {path, state, added, removed, private}."""
    counts = {}
    for line in _git("diff", "HEAD", "--numstat", "--no-renames").splitlines():
        a, d, path = (line.split("\t", 2) + ["", ""])[:3]
        counts[path] = (int(a) if a.isdigit() else None, int(d) if d.isdigit() else None)
    out = []
    for row in _git("status", "--porcelain=v1", "-z", "--no-renames", "--untracked-files=normal").split("\0"):
        if len(row) < 4:
            continue
        code, path = row[:2], row[3:]
        state = "new" if "?" in code or "A" in code else "deleted" if "D" in code else "changed"
        added, removed = counts.get(path, (None, None))
        out.append({"path": path, "state": state, "added": added, "removed": removed, "private": _private(path)})
    return out[:MAX_FILES]


def diff(path: str) -> str:
    """The change to one of the files `changes` lists."""
    row = next((c for c in changes() if c["path"] == path), None)
    if row is None:
        raise CodingError("That file has no changes.")
    if row["private"]:
        raise CodingError("That file is private, so it isn't shown.")
    full = os.path.join(root(), path)
    if row["state"] == "new" and not _git("ls-files", "--", path).strip():
        if os.path.isdir(full):
            names = sorted(os.listdir(full))
            return "A new folder:\n" + "\n".join(names[:200])
        try:
            with open(full, "rb") as f:
                raw = f.read(DIFF_CHARS + 1)
        except OSError as e:
            raise CodingError(f"Couldn't read it ({type(e).__name__}).") from e
        if b"\0" in raw[:4000]:
            return "A new file that isn't text."
        text = "".join(f"+{x}\n" for x in raw.decode("utf-8", "replace").splitlines())
    else:
        text = _git("diff", "HEAD", "--no-renames", "--", path)
    return text if len(text) <= DIFF_CHARS else text[:DIFF_CHARS] + "\n(the rest is not shown)"


def review_text(path: str = "") -> str:
    """What the reviewer gets: tracked text changes and new text files, private ones left out."""
    rows = [c for c in changes() if not c["private"] and (not path or c["path"] == path)]
    if not rows:
        raise CodingError("There's nothing to review.")
    parts, size, left = [], 0, []
    for c in rows:
        if c["state"] == "new" and os.path.isdir(os.path.join(root(), c["path"])):
            continue
        d = diff(c["path"])
        if d.startswith("A new file that isn't text") or not d.strip():
            continue
        if size + len(d) > REVIEW_CHARS:
            left.append(c["path"])
            continue
        size += len(d)
        parts.append(f"=== {c['path']} ({c['state']})\n{d}")
    if not parts:
        raise CodingError("There's no text change to review." if not left else "That change is too big to review at once. Pick one file.")
    return REVIEW_ASK + "\n".join(parts) + (f"\n\nNot included, too big: {', '.join(left[:20])}" if left else "")


def review(provider: str, path: str = "") -> Dict[str, Any]:
    if provider == "claude":
        from modules import claude_chat as chat
    elif provider == "codex":
        from modules import codex_chat as chat
    else:
        raise CodingError("Pick Claude or Codex to review it.")
    try:
        return {"provider": provider, "text": str(chat.send(review_text(path)).get("text") or "")}
    except RuntimeError as e:                    # ClaudeChatError / CodexChatError: said for people
        raise CodingError(str(e)) from e


def _agent():
    from modules import duet_agent
    if duet_agent._agent is None or not duet_agent.enabled():
        raise CodingError("Lumi's agents are off (LUMI_DUET=0).")
    return duet_agent._agent


def run_command(command: str, approve=None) -> str:
    """Your command, through run_command's own rules: what it always refuses stays refused, and a card
    asks before it runs, showing the whole command."""
    from modules import agent_tools, hitl_server
    command = str(command or "").strip()
    if not command:
        raise CodingError("Type a command.")
    refusal = agent_tools.command_refusal(command)
    if refusal:
        raise CodingError(refusal)
    prompter = _agent().prompter
    if prompter is None:
        raise CodingError("Lumi's tools aren't ready yet.")
    ask = approve or (lambda name, card: hitl_server.ask_or_defer_threadsafe(name, card, APPROVAL_S))
    if ask("run_command", agent_tools.command_card(command)) != "approve":
        return "Not run: you didn't approve it."
    return str(asyncio.run(prompter.run_approved_change("run_command", {"command": command})))


def start_job(text: str) -> Dict[str, Any]:
    """A job for the agent team in a chat of its own."""
    from modules import chats, team
    text = str(text or "").strip()
    if not text:
        raise CodingError("Say what the agents should do.")
    agent = _agent()
    try:
        ch = chats.create(agent.signals, team=True)
        return {"chat": ch["id"], "message": team.start(agent.signals, ch["id"], text, agent)}
    except chats.ChatError as e:
        raise CodingError(str(e)) from e


def jobs(n: int = 12) -> List[Dict[str, Any]]:
    """The team's latest runs, newest first."""
    try:
        rows = [t for t in _agent().store.list(60) if t.get("kind") == "team"][:n]
    except CodingError:
        return []
    return [{"id": t["id"], "goal": str(t["goal"])[:200], "status": t["status"], "chat": t.get("chat_id"),
             "finished": t.get("finished") or t.get("started") or t.get("created")} for t in rows]


def status() -> Dict[str, Any]:
    out: Dict[str, Any] = {"folder": root(), "jobs": jobs(), "changes": [], "branch": "", "problem": ""}
    try:
        out["branch"] = _git("rev-parse", "--abbrev-ref", "HEAD").strip()
        out["changes"] = changes()
    except CodingError as e:
        out["problem"] = str(e)
    return out


def register(router, server) -> None:
    from aiohttp import web
    from modules.socketIO import _json_error

    def gate(request):
        if not server._current_user(request):
            return _json_error(401, "Not logged in.")
        if not server._is_local(request):
            return _json_error(403, "The Code page only works on this PC.")
        return None

    async def answer(fn, *args):
        try:
            return web.json_response({"ok": True, **(await asyncio.get_running_loop().run_in_executor(None, fn, *args))})
        except CodingError as e:
            return _json_error(400, str(e))

    async def get_status(request):
        return gate(request) or await answer(status)

    async def get_diff(request):
        return gate(request) or await answer(lambda: {"diff": diff(request.query.get("path", ""))})

    def post(fn):
        async def handler(request):
            err = gate(request)
            if err:
                return err
            if not server._origin_ok(request):
                return _json_error(403, "Bad origin.")
            try:
                body = await request.json()
            except Exception:
                body = {}
            body = body if isinstance(body, dict) else {}
            ok, why = server._require_csrf(request, body)
            return await answer(fn, body) if ok else _json_error(403, why)
        return handler

    router.add_get("/api/coding", get_status)
    router.add_get("/api/coding/diff", get_diff)
    router.add_post("/api/coding/review", post(lambda b: review(str(b.get("provider") or ""), str(b.get("path") or ""))))
    router.add_post("/api/coding/run", post(lambda b: {"output": run_command(b.get("command"))}))
    router.add_post("/api/coding/job", post(lambda b: start_job(b.get("text"))))
