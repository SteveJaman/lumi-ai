"""
Local Event API: scripts on this PC tell Lumi what they're doing.

    POST http://127.0.0.1:5057/notify    {"title", "body", "kind": info|running|done|error, "id"?}
    POST http://127.0.0.1:5057/progress  {"task_id", "progress": 0-100, "label"}
    POST http://127.0.0.1:5057/event     Cove's format: kind adds attention / clear, progress 0-1, sticky
    POST http://127.0.0.1:5057/hook/claude             Claude Code hook events (modules/claude_hooks.py)
    POST http://127.0.0.1:5057/hook/claude/permission  a permission prompt, held open until answered
    POST http://127.0.0.1:5057/hook/codex              Codex's notify JSON
    POST http://127.0.0.1:5057/terminal  {"exit": int|null, "program"}: a command failed in your
                                         terminal (scripts/lumi_terminal_hook.ps1); the desktop pet reacts.
                                         {"ok": true, "program"}: it succeeded after failing; she cheers
    GET  http://127.0.0.1:5057/health

The notices show in the Agent Activity Feed (web dashboard and Island). CLI wrappers:
scripts/lumi-notify.cmd and scripts/lumi-progress.cmd.

Its own small HTTP server in a daemon thread, separate from the SDK websocket (5056) and the
web app. No token, but only this machine can use it:
  * it listens on 127.0.0.1 only;
  * the Host header must be 127.0.0.1 / localhost (stops DNS rebinding);
  * a request with an Origin or Sec-Fetch-Site header (a web page) is refused, and the body
    must be Content-Type: application/json, which a page can't send cross-site without one;
  * bodies are capped at 16 KB.
One narrow exception: POST /browser from Lumi's own browser extension (extension/), which has a
chrome-extension:// or moz-extension:// Origin. It must carry the pairing token from the
dashboard (data/tasks/extension_token.txt) in X-Lumi-Token; web pages are still refused.
"""

from __future__ import annotations

import hmac
import json
import os
import secrets
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from typing import Optional, Tuple

from modules import activity_feed

HOST = "127.0.0.1"
PORT = 5057
MAX_BODY = 16 * 1024
ALLOWED_HOSTS = {"127.0.0.1", "localhost"}


class BadRequest(ValueError):
    pass


def handle_notify(body: dict) -> dict:
    title = str(body.get("title") or "").strip()
    if not title:
        raise BadRequest("title is required")
    kind = str(body.get("kind") or "info")
    if kind not in activity_feed.KINDS:
        raise BadRequest(f"kind must be one of {', '.join(activity_feed.KINDS)}")
    nid = body.get("id")
    return activity_feed.notify(title, str(body.get("body") or ""), kind,
                                str(nid)[:64] if nid not in (None, "") else None)


def handle_progress(body: dict) -> dict:
    task_id = str(body.get("task_id") or "").strip()[:64]
    if not task_id:
        raise BadRequest("task_id is required")
    try:
        value = float(body.get("progress"))
    except (TypeError, ValueError):
        raise BadRequest("progress must be a number from 0 to 100")
    if not 0 <= value <= 100:
        raise BadRequest("progress must be a number from 0 to 100")
    return activity_feed.progress(task_id, value, str(body.get("label") or "")[:120])


def handle_event(body: dict) -> dict:
    """Cove's /event format: {"title", "body"?, "kind": info|running|done|error|attention|clear,
    "id"?, "progress"? 0-1, "sticky"?}. kind "clear" removes the notice with that id."""
    kind = str(body.get("kind") or "info")
    nid = str(body.get("id"))[:64] if body.get("id") not in (None, "") else None
    if kind == "clear":
        if not nid:
            raise BadRequest("clear needs an id")
        return {"id": nid, "cleared": activity_feed.clear_notice(nid)}
    if kind not in activity_feed.KINDS:
        raise BadRequest(f"kind must be one of {', '.join(activity_feed.KINDS + ('clear',))}")
    title = str(body.get("title") or "").strip()
    if not title:
        raise BadRequest("title is required")
    prog = body.get("progress")
    if prog is not None:
        try:
            prog = float(prog)
        except (TypeError, ValueError):
            raise BadRequest("progress must be a number from 0 to 1")
        if not 0 <= prog <= 1:
            raise BadRequest("progress must be a number from 0 to 1")
        prog *= 100
    return activity_feed.notify(title, str(body.get("body") or ""), kind, nid,
                                sticky=bool(body.get("sticky")), progress=prog)


def handle_claude_hook(body: dict) -> dict:
    from modules import claude_hooks
    return claude_hooks.handle_hook(body)


ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
TOKEN_PATH = os.path.join(ROOT, "data", "tasks", "extension_token.txt")
SITES = {"chatgpt": "ChatGPT", "claude": "Claude", "gemini": "Gemini", "deepseek": "DeepSeek",
         "perplexity": "Perplexity", "copilot": "Copilot", "test": "Lumi extension"}


def extension_token() -> str:
    """The browser extension's pairing token (made on first use)."""
    try:
        with open(TOKEN_PATH, "r", encoding="utf-8") as f:
            tok = f.read().strip()
        if len(tok) >= 20:
            return tok
    except OSError:
        pass
    tok = secrets.token_urlsafe(24)
    os.makedirs(os.path.dirname(TOKEN_PATH), exist_ok=True)
    with open(TOKEN_PATH, "w", encoding="utf-8") as f:
        f.write(tok)
    return tok


def handle_browser(body: dict) -> dict:
    """An AI chat tab: {"site", "state": running|done|attention, "title"?, "tab"?}."""
    site = str(body.get("site") or "").lower()
    if site not in SITES:
        raise BadRequest(f"site must be one of {', '.join(SITES)}")
    state = str(body.get("state") or "")
    if state not in ("running", "done", "attention"):
        raise BadRequest("state must be running, done or attention")
    name = SITES[site]
    title = " ".join(str(body.get("title") or "").split())[:100]
    tab = str(body.get("tab") or "")[:16]
    text = {"running": f"{name} is answering", "done": f"{name} finished",
            "attention": f"{name} needs you"}[state]
    return activity_feed.notify(text, title, state, f"chat-{site}-{tab}")


def handle_browser_result(body: dict) -> dict:
    """The Firefox add-on's outcome for a queued command (modules/firefox_control.py)."""
    from modules import firefox_control
    return firefox_control.handle_result(body)


def handle_codex(body: dict) -> dict:
    from modules import claude_hooks
    return claude_hooks.handle_codex(body)


def handle_claude_permission(body: dict) -> dict:
    from modules import claude_hooks
    return claude_hooks.handle_permission(body)


def handle_terminal(body: dict) -> dict:
    from modules import desktop_pet
    if body.get("ok") is True:
        return desktop_pet.terminal_recovered(body.get("program"))
    try:
        return desktop_pet.terminal_failed(body.get("exit"), body.get("program"))
    except ValueError as e:
        raise BadRequest(str(e))


def handle_ide_diagnostic(body: dict) -> dict:
    """The VS Code extension asks for a fix (modules/ide_bridge.py); poll GET /ide/fix/<id>."""
    from modules import ide_bridge
    return ide_bridge.submit(body)


ROUTES = {"/notify": handle_notify, "/progress": handle_progress, "/event": handle_event,
          "/hook/claude": handle_claude_hook, "/hook/claude/permission": handle_claude_permission,
          "/hook/codex": handle_codex, "/browser": handle_browser, "/browser/result": handle_browser_result, "/terminal": handle_terminal,
          "/ide/diagnostic": handle_ide_diagnostic}
# Routes whose answer is the raw result (a Claude Code hook prints it), not {"ok", "item"}.
RAW_ROUTES = {"/hook/claude/permission"}


EXTENSION_ROUTES = {("POST", "/browser"), ("POST", "/browser/result"), ("GET", "/browser/next")}
EXTENSION_ORIGINS = ("chrome-extension://", "moz-extension://")


def check_request(method: str, path: str, headers) -> Optional[Tuple[int, str]]:
    """(status, reason) to refuse with, or None when the request may proceed."""
    host = (headers.get("Host") or "").lower()
    if host.rsplit(":", 1)[0] not in ALLOWED_HOSTS:
        return 403, "only local requests"
    origin = (headers.get("Origin") or "").lower()
    if origin or headers.get("Sec-Fetch-Site"):
        # Firefox leaves Origin off an add-on's GET and marks it same-origin. No page is ever served from
        # this port, so no web page can send that; the token below is still required.
        addon_poll = (not origin and (method, path) == ("GET", "/browser/next")
                      and headers.get("Sec-Fetch-Site") == "same-origin")
        if not addon_poll and not ((method, path) in EXTENSION_ROUTES and origin.startswith(EXTENSION_ORIGINS)):
            return 403, "requests from web pages are refused"
    if (method, path) in EXTENSION_ROUTES:
        sent = headers.get("X-Lumi-Token") or ""
        if not hmac.compare_digest(sent.encode(), extension_token().encode()):
            return 403, "pair the extension first (token from Lumi's dashboard)"
    if method == "POST":
        if path not in ROUTES:
            return 404, "not found"
        ctype = (headers.get("Content-Type") or "").split(";")[0].strip().lower()
        if ctype != "application/json":
            return 415, "Content-Type must be application/json"
    return None


class _Handler(BaseHTTPRequestHandler):
    server_version = "LumiEvents/1"

    def log_message(self, fmt, *args):     # quiet: no access log in Lumi's terminal
        pass

    def _reply(self, status: int, payload: dict) -> None:
        data = json.dumps(payload).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        self.wfile.write(data)

    def _drain(self) -> None:
        try:
            n = int(self.headers.get("Content-Length") or 0)
        except ValueError:
            return
        if 0 < n <= MAX_BODY:
            self.rfile.read(n)

    def do_GET(self):
        path, _, query = self.path.partition("?")
        refused = check_request("GET", path, self.headers)
        if refused:
            return self._reply(refused[0], {"ok": False, "error": refused[1]})
        if path == "/browser/next":      # long poll from the Firefox add-on
            from urllib.parse import parse_qs
            from modules import firefox_control
            cmd = firefox_control.handle_next((parse_qs(query).get("wait") or ["25"])[0])
            if cmd is None:
                self.send_response(204)
                self.send_header("Content-Length", "0")
                self.end_headers()
                return
            return self._reply(200, cmd)
        if path == "/health":
            return self._reply(200, {"ok": True, "service": "lumi-events"})
        if path.startswith("/ide/fix/"):
            from modules import ide_bridge
            fix = ide_bridge.result(path[len("/ide/fix/"):])
            if fix is None:
                return self._reply(404, {"ok": False, "error": "no such fix (expired?)"})
            return self._reply(200, {"ok": True, "item": fix})
        self._reply(404, {"ok": False, "error": "not found"})

    def do_POST(self):
        path = self.path.split("?")[0]
        refused = check_request("POST", path, self.headers)
        if refused:
            self._drain()           # unread bytes make Windows reset the socket before the reply lands
            return self._reply(refused[0], {"ok": False, "error": refused[1]})
        try:
            length = int(self.headers.get("Content-Length") or 0)
        except ValueError:
            length = -1
        if not 0 < length <= MAX_BODY:
            return self._reply(413 if length > MAX_BODY else 400, {"ok": False, "error": "bad body size"})
        try:
            body = json.loads(self.rfile.read(length).decode("utf-8"))
            if not isinstance(body, dict):
                raise BadRequest("body must be a JSON object")
            item = ROUTES[path](body)
        except (ValueError, UnicodeDecodeError) as e:      # BadRequest and JSON errors
            return self._reply(400, {"ok": False, "error": str(e)[:200]})
        self._reply(200, item if path in RAW_ROUTES else {"ok": True, "item": item})

    def do_PUT(self):
        self._reply(405, {"ok": False, "error": "method not allowed"})

    do_DELETE = do_PATCH = do_PUT


_server: Optional[ThreadingHTTPServer] = None


def start(host: str = HOST, port: int = PORT) -> Optional[ThreadingHTTPServer]:
    """Start once, in a daemon thread. Returns None (and Lumi carries on) if the port is taken."""
    global _server
    if _server is not None:
        return _server
    try:
        srv = ThreadingHTTPServer((host, port), _Handler)
    except OSError as e:
        print(f"[events] local Event API not started on {host}:{port} ({e}).")
        return None
    srv.daemon_threads = True
    threading.Thread(target=srv.serve_forever, name="lumi-event-api", daemon=True).start()
    _server = srv
    print(f"[events] local Event API on http://{host}:{port} (/notify, /progress)")
    return srv


def stop() -> None:
    global _server
    if _server is not None:
        _server.shutdown()
        _server.server_close()
        _server = None
