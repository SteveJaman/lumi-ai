"""
Human-in-the-loop approval server.

A tiny aiohttp WebSocket endpoint that replaces the blocking input()
prompt for tool permissions. A client (dashboard, phone, tray app)
connects to ws://127.0.0.1:5090/hitl and answers approval requests.

Protocol
    server -> client  {"type": "approval_request", "id": <uuid>,
                       "tool": <name>, "preview": <text>}
    client -> server  {"type": "approval_response", "id": <uuid>,
                       "decision": "approve" | "decline"}

Idle cost is zero: no polling loops and no heartbeat timers. The loop
only wakes for socket I/O, a new request, or a request's timeout timer.

Must run on the same event loop that calls request_approval() (the
prompter's loop), so Futures resolve without cross-thread hand-offs.
"""

import asyncio
import json
import secrets
import time
import uuid
from typing import Awaitable, Callable, Dict, Optional, Set
from urllib.parse import urlparse

from aiohttp import web, WSMsgType

from modules import agent_tracker, island_remote, runtime_state

HITL_HOST = "127.0.0.1"
HITL_PORT = 5090
HITL_PATH = "/hitl"

GRAY = "\033[90m"
YELLOW = "\033[93m"
RESET = "\033[0m"

# Browsers send an Origin header on WebSocket upgrades; any web page
# could otherwise open ws://127.0.0.1:5090 and approve shell commands.
# Non-browser clients (Python, Node) send no Origin and are allowed.
# tauri.localhost: the Lumi Island desktop app (island/), a Tauri webview.
_ALLOWED_ORIGIN_HOSTS = {"127.0.0.1", "localhost", "::1", "tauri.localhost"}

# Sentinel: the last client disconnected mid-request -> use terminal.
_NO_CLIENT = object()


# "Always allow" (for this run of Lumi only, never saved) is never offered for these: tools
# that run commands, write files, send or change mail and calendar, spend money, or drive the
# desktop / Claude Code always ask. Everything else may be allowed for the session.
NEVER_ALWAYS_ALLOW = frozenset({
    "write_file", "edit_file", "run_command", "run_in_terminal",
    "send_email", "auto_draft_reply", "create_event", "delete_event", "reschedule_event",
    "add_to_wishlist", "click_button", "ask_claude_code", "restart_crashed_game",
    "pc_control",         # risky steps while she controls an app (modules/pc_control.py): every one asks
    "vision_click",       # a click on a screen the model read (modules/vision_click.py): every one asks
    "find_local_deals", "capture_screen_context", "fill_job_application",
    "share_memory",       # shared-memory approval (modules/shared_memory_gate.py): every one asks
    "browser_domain", "browser_submit",   # live browser view (modules/live_browser.py): every one asks
    "browser_firefox_click", "browser_firefox_type", "browser_firefox_like",   # your own Firefox (modules/firefox_control.py): every one asks
})
# Plugin / MCP tools are unknown ahead of time: any whose name says it sends, deletes, writes,
# pays or runs something always asks too.
_RISKY_WORDS = ("send", "delete", "remove", "write", "pay", "buy", "purchase", "order", "transfer",
                "exec", "shell", "command", "terminal", "install", "email", "mail", "post")


def can_always_allow(tool_name: str) -> bool:
    name = str(tool_name or "").lower()
    if name.startswith("claude:"):       # Claude Code's own prompts (modules/claude_hooks.py) always ask
        return False
    return bool(name) and name not in NEVER_ALWAYS_ALLOW and not any(w in name for w in _RISKY_WORDS)


class HITLServer:
    def __init__(self, host: str = HITL_HOST, port: int = HITL_PORT):
        self.host = host
        self.port = port
        self._clients: Set[web.WebSocketResponse] = set()
        self._pending: Dict[str, asyncio.Future] = {}
        self._runner: Optional[web.AppRunner] = None
        self._terminal_lock: Optional[asyncio.Lock] = None
        self._loop: Optional[asyncio.AbstractEventLoop] = None
        self._status = "idle"
        self._signals_ref = None                    # the last signals seen (for the runtime_state replay on connect)
        self._status_msg = {"type": "lumi_status", "state": "idle"}
        self._token: Optional[str] = None
        self._remote_site: Optional[web.TCPSite] = None     # the Tailscale listener, when turned on
        self._remote_host: Optional[str] = None
        self._remote_clients: Set[web.WebSocketResponse] = set()
        self._tracking = None          # our agent_tracker callback while running
        self._handlers: Dict[str, Callable[[web.WebSocketResponse, dict], Awaitable[None]]] = {}
        # Other UIs that can answer approvals (the web app's Pipeline page,
        # over socket.io): (send(payload), count() -> live viewers). Both
        # are called from this loop and must be thread-safe.
        self._approvers = []
        # Session-only "Always allow" (tool names) and watchers of every approval event
        # (the activity feed, the phone relay): observer(payload) for approval_request,
        # approval_resolved and approval_expired. Called on this loop; must not block.
        self._always: Set[str] = set()
        self._observers: list = []
        self.signals = None

    @property
    def running(self) -> bool:
        return self._runner is not None

    @property
    def has_client(self) -> bool:
        return bool(self._clients)

    # ── external approvers (web app) ─────────────────────────────────

    def add_approver(self, send: Callable[[dict], None], count: Callable[[], int]) -> None:
        self._approvers.append((send, count))

    def _web_viewers(self) -> int:
        n = 0
        for _, count in list(self._approvers):
            try:
                n += int(count())
            except Exception:
                pass
        return n

    def _any_approver(self) -> bool:
        return bool(self._clients) or self._web_viewers() > 0

    def _push_approvers(self, payload: dict) -> int:
        sent = 0
        if self._web_viewers() <= 0:
            return 0
        for send, _ in list(self._approvers):
            try:
                send(payload)
                sent += 1
            except Exception:
                pass
        return sent

    def add_observer(self, fn: Callable[[dict], None]) -> None:
        self._observers.append(fn)

    def _notify_observers(self, payload: dict) -> None:
        for fn in list(self._observers):
            try:
                fn(dict(payload))
            except Exception:
                pass

    def always_allowed(self) -> list:
        return sorted(self._always)

    def forget_always(self, tool_name: Optional[str] = None) -> None:
        if tool_name:
            self._always.discard(tool_name)
        else:
            self._always.clear()

    def pending_payloads(self) -> list:
        return [fut.hitl_payload for fut in list(self._pending.values())
                if not fut.done() and getattr(fut, "hitl_payload", None)]

    def resolve_threadsafe(self, req_id: str, decision: str) -> None:
        """An answer from another thread (the web server)."""
        loop = self._loop
        if loop is None:
            return
        try:
            loop.call_soon_threadsafe(self._handle_approval, {"id": req_id, "decision": decision})
        except RuntimeError:
            pass

    def approvers_changed_threadsafe(self) -> None:
        """A web viewer left: if nobody can answer now, hand open requests
        back to the terminal instead of letting them time out."""
        loop = self._loop
        if loop is None:
            return

        def check():
            if not self._any_approver():
                for fut in self._pending.values():
                    if not fut.done():
                        fut.set_result(_NO_CLIENT)
        try:
            loop.call_soon_threadsafe(check)
        except RuntimeError:
            pass

    # ── lifecycle ────────────────────────────────────────────────────

    async def start(self, signals=None) -> None:
        if self._runner is not None:
            return
        self.signals = signals
        self._terminal_lock = asyncio.Lock()
        self._loop = asyncio.get_running_loop()
        if signals is not None:
            signals.on_state_change = self._on_signals
            self._status_msg = self.status_message(signals)
            self._status = self._status_msg["state"]
        app = web.Application()
        app.router.add_get(HITL_PATH, self._ws_handler)
        runner = web.AppRunner(app, access_log=None)
        await runner.setup()
        try:
            await web.TCPSite(runner, self.host, self.port).start()
        except OSError as e:
            await runner.cleanup()
            print(f"{YELLOW}[HITL] could not bind {self.host}:{self.port} "
                  f"({e}); approvals will use the terminal.{RESET}")
            return
        self._runner = runner
        print(f"{GRAY}[HITL] approval server on "
              f"ws://{self.host}:{self.port}{HITL_PATH}{RESET}")
        if self._tracking is None:
            self._tracking = lambda snap: self.broadcast_threadsafe({"type": "agent_update", "agents": snap})
            agent_tracker.register(self._tracking)
            runtime_state.subscribe(lambda snap: self.broadcast_threadsafe({"type": "runtime_state", **snap}))
        err = await self.apply_remote()
        if err:
            print(f"{YELLOW}[HITL] remote island: {err}{RESET}")

    async def apply_remote(self) -> Optional[str]:
        """Open, move or close the Tailscale listener to match the saved
        setting (modules/island_remote.py). Every change also disconnects the
        remote islands, so a new code or turning it off takes effect at once.
        Returns an error message, or None."""
        want = island_remote.bind_host()
        for ws in list(self._remote_clients):
            await ws.close(code=4401, message=b"pairing changed")
        if self._remote_site is not None and want != self._remote_host:
            await self._remote_site.stop()
            self._remote_site, self._remote_host = None, None
            print(f"{GRAY}[HITL] remote island listener closed{RESET}")
        if want and self._remote_site is None and self._runner is not None:
            site = web.TCPSite(self._runner, want, self.port)
            try:
                await site.start()
            except OSError as e:
                return f"couldn't listen on {want}:{self.port} ({e.__class__.__name__}). Is Tailscale up?"
            self._remote_site, self._remote_host = site, want
            print(f"{GRAY}[HITL] remote islands can pair at ws://{want}:{self.port}{HITL_PATH}{RESET}")
        return None

    async def stop(self) -> None:
        for fut in self._pending.values():
            if not fut.done():
                fut.set_result(False)
        self._pending.clear()
        for ws in list(self._clients):
            await ws.close()
        self._clients.clear()
        self._remote_clients.clear()
        if self._tracking is not None:
            agent_tracker.unregister(self._tracking)
            self._tracking = None
        if self._runner is not None:
            await self._runner.cleanup()      # also stops the Tailscale site
            self._runner = None
        self._remote_site, self._remote_host = None, None

    # ── websocket ────────────────────────────────────────────────────

    async def _ws_handler(self, request: web.Request) -> web.StreamResponse:
        origin = request.headers.get("Origin")
        if origin and urlparse(origin).hostname not in _ALLOWED_ORIGIN_HOSTS:
            return web.Response(status=403, text="origin not allowed")

        peer = request.remote or ""
        remote = self._is_remote_peer(request)
        if remote and not island_remote.is_enabled():
            return web.Response(status=403, text="remote islands are off")
        if remote and island_remote.locked(peer):
            return web.Response(status=429, text="too many wrong pairing codes; try again later")

        # heartbeat=None (the default) -> no ping timer while idle.
        ws = web.WebSocketResponse(heartbeat=None, max_msg_size=64 * 1024)
        await ws.prepare(request)
        if remote:
            # Another device: the pairing code is always required, whatever
            # the local token setting is.
            if not await self._authenticate_remote(ws, peer):
                await ws.close(code=4401, message=b"pairing failed")
                return ws
            self._remote_clients.add(ws)
        elif self._token is not None and not await self._authenticate(ws):
            await ws.close(code=4401, message=b"auth failed")
            return ws
        self._clients.add(ws)
        await self._safe_send(ws, {**self._hello_payload(), "remote": remote})
        await self._safe_send(ws, dict(self._status_msg))
        await self._safe_send(ws, {"type": "agent_update", "agents": agent_tracker.snapshot()})
        await self._safe_send(ws, {"type": "runtime_state", **runtime_state.snapshot(self._signals_ref)})

        # A client that connects while requests are already waiting
        # should see them; otherwise they'd only ever time out.
        for req_id, fut in list(self._pending.items()):
            payload = getattr(fut, "hitl_payload", None)
            if payload and not fut.done():
                await self._safe_send(ws, payload)

        try:
            # Suspends on the socket until a frame arrives — no polling.
            async for msg in ws:
                if msg.type == WSMsgType.TEXT:
                    self._dispatch(ws, msg.data)
                elif msg.type == WSMsgType.ERROR:
                    break
        finally:
            self._clients.discard(ws)
            self._remote_clients.discard(ws)
            if not self._any_approver():
                # Nobody left to answer: hand open requests back to the
                # terminal instead of letting them silently time out.
                for fut in self._pending.values():
                    if not fut.done():
                        fut.set_result(_NO_CLIENT)
        return ws

    # ── handshake and extra message types ────────────────────────────

    def set_token(self, token: Optional[str]) -> None:
        """Require clients to open with {"type":"hello","token":...}. Set by
        the island manager, which starts the island with the same secret in
        its environment, so only the process Lumi launched can connect.
        With no token set the server behaves as before (loopback + origin
        check only)."""
        self._token = token or None

    def register_handler(self, msg_type: str,
                         fn: Callable[[web.WebSocketResponse, dict], Awaitable[None]]) -> None:
        """Route {"type": msg_type, ...} from a client to `await fn(ws, data)`.
        Used by the Lumi Island bridge (modules/island_bridge.py) so chat and
        calendar requests don't live in the approval code."""
        self._handlers[msg_type] = fn

    async def send(self, ws: web.WebSocketResponse, payload: dict) -> bool:
        return await self._safe_send(ws, payload)

    def broadcast_threadsafe(self, payload: dict) -> None:
        """Push to every client from any thread. No-op with no loop/clients."""
        loop = self._loop
        if loop is None or not self._clients:
            return
        try:
            loop.call_soon_threadsafe(lambda: asyncio.ensure_future(self._broadcast(payload)))
        except RuntimeError:
            pass  # loop closed during shutdown

    async def _authenticate(self, ws: web.WebSocketResponse) -> bool:
        """The first frame must be hello with the right token (5 s to send it)."""
        try:
            msg = await asyncio.wait_for(ws.receive(), 5)
            if msg.type != WSMsgType.TEXT:
                return False
            data = json.loads(msg.data)
        except (asyncio.TimeoutError, ValueError, TypeError):
            return False
        if not isinstance(data, dict) or data.get("type") != "hello":
            return False
        return secrets.compare_digest(str(data.get("token") or ""), self._token or "")

    @staticmethod
    def _is_remote_peer(request) -> bool:
        return (request.remote or "") not in ("127.0.0.1", "::1")

    async def _authenticate_remote(self, ws: web.WebSocketResponse, peer: str) -> bool:
        """A remote island's first frame must be hello with the pairing code."""
        try:
            msg = await asyncio.wait_for(ws.receive(), 5)
            if msg.type != WSMsgType.TEXT:
                return False
            data = json.loads(msg.data)
        except (asyncio.TimeoutError, ValueError, TypeError):
            return False
        if not isinstance(data, dict) or data.get("type") != "hello":
            return False
        return island_remote.verify(data.get("pair"), peer)

    def _hello_payload(self) -> dict:
        import constants
        return {"type": "hello_ok", "gaming": bool(getattr(constants, "GAMING_MODE", False))}

    def _dispatch(self, ws: web.WebSocketResponse, raw: str) -> None:
        try:
            data = json.loads(raw)
        except (ValueError, TypeError):
            return
        if not isinstance(data, dict):
            return
        kind = data.get("type")
        if kind == "approval_response":
            self._handle_approval(data)
            return
        if kind == "hello":      # a client without a token set still says hello
            asyncio.ensure_future(self._safe_send(ws, self._hello_payload()))
            return
        handler = self._handlers.get(kind)
        if handler is not None:
            asyncio.ensure_future(self._run_handler(handler, ws, data))

    async def _run_handler(self, handler, ws, data) -> None:
        try:
            await handler(ws, data)
        except Exception as e:                      # a bad request must not drop the socket
            await self._safe_send(ws, {"type": "error", "id": data.get("id"),
                                       "message": f"{type(e).__name__}: {str(e)[:120]}"})

    def _handle_approval(self, data: dict) -> None:
        fut = self._pending.get(str(data.get("id")))
        if fut is None or fut.done():
            return  # unknown, late (already timed out), or answered elsewhere
        decision = data.get("decision")
        if decision == "always":
            tool = (getattr(fut, "hitl_payload", None) or {}).get("tool")
            if not can_always_allow(tool):
                return  # a forged "always" for a tool that must always ask: ignore it
            self._always.add(tool)
            print(f"{GRAY}[HITL] '{tool}' allowed for the rest of this session.{RESET}")
            fut.set_result(True)
        elif decision in ("approve", "decline"):
            fut.set_result(decision == "approve")

    async def _safe_send(self, ws: web.WebSocketResponse, payload: dict) -> bool:
        try:
            await ws.send_json(payload)
            return True
        except (ConnectionError, RuntimeError):
            self._clients.discard(ws)
            return False

    # ── live status (idle / thinking / tool_use / speaking) ──────────

    @staticmethod
    def _status_of(signals) -> str:
        if getattr(signals, "AI_speaking", False):
            return "speaking"
        if getattr(signals, "AI_tool", ""):
            return "tool_use"
        if getattr(signals, "AI_thinking", False) or getattr(signals, "duo_thinking", ""):
            return "thinking"
        return "idle"

    @classmethod
    def status_message(cls, signals) -> dict:
        """The lumi_status push: {state} plus, while a tool runs, {tool: {tool, kind, label}}
        (modules/tool_status.py; the tool's name only, never its arguments)."""
        state = cls._status_of(signals)
        msg = {"type": "lumi_status", "state": state}
        if state == "tool_use":
            from modules import tool_status
            msg["tool"] = tool_status.describe(getattr(signals, "AI_tool", ""))
        if state == "thinking":
            # Who is thinking: Lux or Lumi writing a Duo line, else whoever answers you.
            who = getattr(signals, "duo_thinking", "")
            if not who:
                try:
                    from modules import shadow
                    who = "shadow" if shadow.active() else "lumi"
                except Exception:
                    who = "lumi"
                if who == "lumi":
                    try:                             # one of your own personas has the chat
                        from modules import personas
                        sp = personas.reply_speaker()
                        f = personas.face(sp) if sp and sp != "shadow" else {}
                        if f:
                            who = sp
                            msg.update(f)
                    except Exception:
                        pass
            msg["speaker"] = who
        return msg

    def _on_signals(self, signals) -> None:
        """Called from whichever thread flipped a flag; hop to our loop."""
        self._signals_ref = signals
        runtime_state.notify(signals)
        msg = self.status_message(signals)
        if msg == self._status_msg or self._loop is None:
            return
        self._status_msg = msg
        self._status = msg["state"]
        try:
            self._loop.call_soon_threadsafe(
                lambda: asyncio.ensure_future(self._broadcast(dict(msg))))
        except RuntimeError:
            pass  # loop closed during shutdown

    # ── approval API ─────────────────────────────────────────────────

    async def request_approval(self, tool_name: str, preview_text: str,
                               timeout: float = 120, agent: str = "chat") -> bool:
        """Ask the connected client(s) to approve a tool call.

        Returns True on approve, False on decline or timeout. Falls back
        to a terminal y/n prompt when no client is connected. The agent
        (main / minecraft / office / system) shows as waiting_approval meanwhile and
        goes back to what it was doing afterwards.
        """
        agent = agent_tracker.agent_id_for(agent)
        agent = agent if agent in agent_tracker.AGENTS else agent_tracker.DEFAULT_AGENT
        before = agent_tracker.get(agent)
        agent_tracker.update(agent, "waiting_approval", task=f"Approve {tool_name}?")
        runtime_state.approval(True)
        try:
            return await self._ask(tool_name, preview_text, timeout, agent)
        finally:
            runtime_state.approval(False)
            agent_tracker.update(agent, before["status"], task=before["task"], progress=before["progress"])

    async def _ask(self, tool_name: str, preview_text: str, timeout: float, agent: str) -> bool:
        if tool_name in self._always and can_always_allow(tool_name):
            print(f"{GRAY}[HITL] '{tool_name}' approved (always allowed this session).{RESET}")
            self._notify_observers({"type": "approval_resolved", "id": None, "tool": tool_name,
                                    "decision": "approve", "always": True})
            return True
        if not self._any_approver():
            return await self._terminal_confirm(tool_name, preview_text)

        loop = asyncio.get_running_loop()
        req_id = str(uuid.uuid4())
        payload = {
            "type": "approval_request",
            "id": req_id,
            "tool": tool_name,
            "preview": preview_text,
            "agent": agent,
            "can_always": can_always_allow(tool_name),
        }
        fut = loop.create_future()
        fut.hitl_payload = payload
        self._pending[req_id] = fut

        try:
            # Broadcast; the first answer from any client wins.
            sent = [await self._safe_send(ws, payload) for ws in list(self._clients)]
            sent.append(self._push_approvers(payload) > 0)
            self._notify_observers(payload)
            if not any(sent):
                return await self._terminal_confirm(tool_name, preview_text)

            print(f"{GRAY}[HITL] waiting for approval of '{tool_name}' "
                  f"({int(timeout)}s)...{RESET}")
            try:
                # wait_for arms a single timer handle — no polling.
                result = await asyncio.wait_for(asyncio.shield(fut), timeout)
            except asyncio.TimeoutError:
                print(f"{YELLOW}[HITL] '{tool_name}' timed out; "
                      f"auto-declined.{RESET}")
                await self._broadcast({"type": "approval_expired", "id": req_id})
                return False

            if result is _NO_CLIENT:
                await self._broadcast({"type": "approval_expired", "id": req_id})
                return await self._terminal_confirm(tool_name, preview_text)
            # Every other UI drops its copy of the card.
            await self._broadcast({"type": "approval_resolved", "id": req_id, "tool": tool_name,
                                   "decision": "approve" if result else "decline"})
            print(f"{GRAY}[HITL] '{tool_name}' "
                  f"{'approved' if result else 'declined'}.{RESET}")
            return bool(result)
        finally:
            self._pending.pop(req_id, None)
            if not fut.done():
                fut.cancel()

    async def ask_or_defer(self, tool_name: str, preview_text: str, timeout: float,
                           office: Optional[dict] = None) -> Optional[str]:
        """"approve" / "decline" from an open approval UI, or None: no UI open, timed out, or the
        last UI left. Never falls back to the terminal (for an outside program's prompt, e.g.
        Claude Code, which then asks in its own window). `office` = {"room", "member"}: which agent of
        which team asks (modules/office_rooms.py)."""
        if not self._any_approver():
            return None
        loop = asyncio.get_running_loop()
        req_id = str(uuid.uuid4())
        payload = {"type": "approval_request", "id": req_id, "tool": tool_name, "preview": preview_text,
                   "agent": "build", "can_always": False}
        if office:
            payload["office"] = office
        fut = loop.create_future()
        fut.hitl_payload = payload
        self._pending[req_id] = fut
        try:
            sent = [await self._safe_send(ws, payload) for ws in list(self._clients)]
            sent.append(self._push_approvers(payload) > 0)
            self._notify_observers(payload)
            if not any(sent):
                return None
            try:
                result = await asyncio.wait_for(asyncio.shield(fut), timeout)
            except asyncio.TimeoutError:
                await self._broadcast({"type": "approval_expired", "id": req_id})
                return None
            except asyncio.CancelledError:                 # whoever asked no longer needs an answer
                await self._broadcast({"type": "approval_expired", "id": req_id})
                raise
            if result is _NO_CLIENT:
                await self._broadcast({"type": "approval_expired", "id": req_id})
                return None
            decision = "approve" if result else "decline"
            await self._broadcast({"type": "approval_resolved", "id": req_id, "tool": tool_name,
                                   "decision": decision})
            return decision
        finally:
            self._pending.pop(req_id, None)
            if not fut.done():
                fut.cancel()

    async def _broadcast(self, payload: dict) -> None:
        if payload.get("type") in ("approval_expired", "approval_resolved"):
            self._notify_observers(payload)
        for ws in list(self._clients):
            await self._safe_send(ws, payload)
        if payload.get("type") in ("approval_expired", "approval_resolved"):
            self._push_approvers(payload)

    async def _terminal_confirm(self, tool_name: str, preview_text: str) -> bool:
        # Serialize so two concurrent requests don't fight over stdin.
        lock = self._terminal_lock or asyncio.Lock()
        async with lock:
            if preview_text:
                print(f"\n{GRAY}{preview_text}{RESET}")
            prompt = f"{GRAY}  -> Allow '{tool_name}'? (y/n): {RESET}"
            loop = asyncio.get_running_loop()
            if self.signals is not None:
                self.signals.input_paused = True
            try:
                answer = await loop.run_in_executor(None, input, prompt)
            except (EOFError, KeyboardInterrupt):
                return False
            finally:
                if self.signals is not None:
                    self.signals.input_paused = False
            return answer.strip().lower() in ("y", "yes")


# Module-level singleton so callers can just import request_approval.
_server = HITLServer()


async def start(signals=None) -> HITLServer:
    await _server.start(signals)
    return _server


async def stop() -> None:
    await _server.stop()


async def request_approval(tool_name: str, preview_text: str,
                           timeout: float = 120, agent: str = "chat") -> bool:
    return await _server.request_approval(tool_name, preview_text, timeout, agent)


def ask_or_defer_threadsafe(tool_name: str, preview_text: str, timeout: float,
                            office: Optional[dict] = None, stop=None) -> Optional[str]:
    """ask_or_defer from another thread (the Event API's worker); blocks until answered.
    None when the approval server isn't running, or once `stop()` is true (the card then goes away)."""
    import concurrent.futures
    loop = _server._loop
    if loop is None or not _server.running:
        return None
    try:
        fut = asyncio.run_coroutine_threadsafe(_server.ask_or_defer(tool_name, preview_text, timeout, office), loop)
    except RuntimeError:
        return None
    end = time.monotonic() + timeout + 10
    try:
        while stop is not None and not fut.done() and time.monotonic() < end:
            if stop():
                fut.cancel()
                return None
            concurrent.futures.wait([fut], 0.3)
        return fut.result(max(0.0, end - time.monotonic()))
    except (concurrent.futures.TimeoutError, concurrent.futures.CancelledError):
        fut.cancel()
        return None


# ── Helpers for the Lumi Island bridge (modules/island_bridge.py) ────

def set_token(token: Optional[str]) -> None:
    _server.set_token(token)


def register_handler(msg_type: str, fn) -> None:
    _server.register_handler(msg_type, fn)


def broadcast_threadsafe(payload: dict) -> None:
    _server.broadcast_threadsafe(payload)


# ── Helpers for the web app's Pipeline page (modules/socketIO.py) ────

def add_approver(send, count) -> None:
    _server.add_approver(send, count)


def add_observer(fn) -> None:
    _server.add_observer(fn)


def always_allowed() -> list:
    return _server.always_allowed()


def forget_always(tool_name: Optional[str] = None) -> None:
    _server.forget_always(tool_name)


def pending_payloads() -> list:
    return _server.pending_payloads()


def resolve_threadsafe(req_id: str, decision: str) -> None:
    _server.resolve_threadsafe(req_id, decision)


def approvers_changed_threadsafe() -> None:
    _server.approvers_changed_threadsafe()


async def send(ws, payload: dict) -> bool:
    return await _server.send(ws, payload)
