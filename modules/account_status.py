"""Whether Claude and ChatGPT (Codex) are signed in on this PC, and a button that starts their own sign-in.

The sign-in is the tool's own (`claude auth login`, `codex login`) in a console window you can see:
Lumi never asks for, reads or keeps a password or token."""
from __future__ import annotations

import json
import os
import subprocess
import threading
from typing import Any, Dict

from modules import claude_code, codex_chat

_NO_WINDOW = {"creationflags": subprocess.CREATE_NO_WINDOW} if os.name == "nt" else {}
_running: Dict[str, subprocess.Popen] = {}
_lock = threading.Lock()


def claude() -> Dict[str, Any]:
    exe = claude_code.find_cli()
    if not exe:
        return {"installed": False, "connected": False, "plan": ""}
    try:
        out = subprocess.run([exe, "auth", "status"], capture_output=True, text=True, encoding="utf-8",
                             errors="replace", timeout=15, env=claude_code.child_env(), **_NO_WINDOW)
        data = json.loads(out.stdout)
    except (OSError, ValueError, subprocess.SubprocessError):
        return {"installed": True, "connected": False, "plan": ""}
    data = data if isinstance(data, dict) else {}
    on = data.get("loggedIn") is True
    # Only these two fields leave here: the rest names you and your organisation.
    return {"installed": True, "connected": on, "plan": str(data.get("subscriptionType") or "") if on else ""}


def chatgpt() -> Dict[str, Any]:
    mode = codex_chat.auth_mode()
    return {"installed": codex_chat.find_cli() is not None, "connected": mode == "chatgpt", "api_key": mode == "apikey"}


def status() -> Dict[str, Any]:
    return {"claude": claude(), "chatgpt": chatgpt()}


def sign_in(service: str) -> None:
    """Start the tool's own sign-in, once at a time. It opens your browser; you finish there."""
    if service == "claude":
        exe, args, env = claude_code.find_cli(), ["auth", "login"], claude_code.child_env
    elif service == "chatgpt":
        exe, args, env = codex_chat.find_cli(), ["login"], codex_chat.child_env
    else:
        raise ValueError("Unknown account.")
    if not exe:
        raise ValueError(("Claude Code" if service == "claude" else "Codex") + " isn't installed on this PC.")
    with _lock:
        old = _running.get(service)
        if old and old.poll() is None:
            old.terminate()          # a sign-in left waiting: start over
        window = {"creationflags": subprocess.CREATE_NEW_CONSOLE} if os.name == "nt" else {}
        _running[service] = subprocess.Popen([exe, *args], env=env(), **window)


def register(router, server) -> None:
    """/api/accounts/cli: logged in, on this PC only; starting a sign-in needs the CSRF token."""
    import asyncio
    from aiohttp import web
    from modules.socketIO import _json_error

    def gate(request):
        if not server._current_user(request):
            return _json_error(401, "Not logged in.")
        return None if server._is_local(request) else _json_error(403, "Accounts are only shown on this PC.")

    async def show(request):
        return gate(request) or web.json_response(await asyncio.to_thread(status), headers={"Cache-Control": "no-store"})

    async def start(request):
        err = gate(request)
        if err:
            return err
        if not server._origin_ok(request):
            return _json_error(403, "Bad origin.")
        try:
            body = await request.json()
        except Exception:
            body = None
        body = body if isinstance(body, dict) else {}
        ok, why = server._require_csrf(request, body)
        if not ok:
            return _json_error(403, why)
        try:
            await asyncio.to_thread(sign_in, str(body.get("service") or ""))
        except (ValueError, OSError) as e:
            return _json_error(400, str(e))
        return web.json_response({"ok": True})

    router.add_get("/api/accounts/cli", show)
    router.add_post("/api/accounts/cli", start)
