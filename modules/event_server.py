"""
Local Event API: scripts on this PC tell Lumi what they're doing.

    POST http://127.0.0.1:5057/notify    {"title", "body", "kind": info|running|done|error, "id"?}
    POST http://127.0.0.1:5057/progress  {"task_id", "progress": 0-100, "label"}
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
"""

from __future__ import annotations

import json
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


ROUTES = {"/notify": handle_notify, "/progress": handle_progress}


def check_request(method: str, path: str, headers) -> Optional[Tuple[int, str]]:
    """(status, reason) to refuse with, or None when the request may proceed."""
    host = (headers.get("Host") or "").lower()
    if host.rsplit(":", 1)[0] not in ALLOWED_HOSTS:
        return 403, "only local requests"
    if headers.get("Origin") or headers.get("Sec-Fetch-Site"):
        return 403, "requests from web pages are refused"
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

    def do_GET(self):
        refused = check_request("GET", self.path, self.headers)
        if refused:
            return self._reply(refused[0], {"ok": False, "error": refused[1]})
        if self.path.split("?")[0] == "/health":
            return self._reply(200, {"ok": True, "service": "lumi-events"})
        self._reply(404, {"ok": False, "error": "not found"})

    def do_POST(self):
        path = self.path.split("?")[0]
        refused = check_request("POST", path, self.headers)
        if refused:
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
        self._reply(200, {"ok": True, "item": item})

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
