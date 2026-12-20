"""Live interactive browser view in the chat (v1.3 Milestone 4).

Her one headless Chromium (modules/lumi_browser.py) already streams to the Browser page. With
LUMI_LIVE_BROWSER=1 a model-driven browser tool call (web_search, browse_url, browser_click /
type / scroll / back / read) also opens a `browser` chat card (modules/chat_cards.py): a URL bar,
the live page, a "Lumi is controlling" indicator while an action runs, and Take over / Hand back /
Close buttons. The card reuses the existing screencast: this module only forwards the frames the
browser already keeps, at most LUMI_LIVE_BROWSER_FPS a second, and only while a chat tab is
watching (the card sends a heartbeat). Frames are never written to disk or history and the card
is not model context. Cookies and storage are never read; only what is on screen is streamed.

Model actions keep their existing approval policy and get a domain policy on top
(data/tasks/browser_domains.json, {"allow": [...], "deny": [...]}):
  - a host on the deny list is refused (deny always wins), also for redirects (lumi_browser);
  - a host not on the allow list asks first (an approval card, never "always allow");
  - typing into a password field is refused, and a click or Enter that would submit a
    non-GET form always asks (lumi_browser calls confirm_submit).
Private and local hosts stay refused by lumi_browser.host_allowed whatever the lists say.

While you hold the browser (Take over) model browser calls answer with an error, until Hand back.
A live view closes after LUMI_LIVE_BROWSER_MAX_SESSION_MIN (the browser keeps its own 15 minute
idle close). With LUMI_LIVE_BROWSER=0 (default) none of this runs: no card, no frames, no policy.
"""
from __future__ import annotations

import asyncio
import json
import os
import threading
import time
import uuid
from typing import Any, Callable, Dict, List, Optional
from urllib.parse import urlparse

from constants import DATA_ROOT

WATCH_GRACE_S = 5.0          # a chat tab's heartbeat keeps the stream going this long
KEEPALIVE_S = 1.0            # a frame-less "still alive" event so the card can tell a drop from a still page
DEFAULT_ALLOW = ("bing.com", "wikipedia.org")
BROWSER_TOOLS = ("web_search", "browse_url")
APPROVAL_DOMAIN = "browser_domain"
APPROVAL_SUBMIT = "browser_submit"
TAKEN_OVER = ("Error: The user has taken over the browser. Wait until they hand it back "
              "before using it, and tell them what you were going to do.")


def _flag(name: str, default: str) -> bool:
    return os.environ.get(name, default).strip().lower() not in ("0", "false", "off", "no", "")


def enabled() -> bool:
    return _flag("LUMI_LIVE_BROWSER", "0")


def fps() -> int:
    try:
        return max(1, min(5, int(float(os.environ.get("LUMI_LIVE_BROWSER_FPS", "3")))))
    except ValueError:
        return 3


def max_session_s() -> float:
    try:
        return max(0.05, float(os.environ.get("LUMI_LIVE_BROWSER_MAX_SESSION_MIN", "15"))) * 60.0
    except ValueError:
        return 15 * 60.0


# ===============================================================
# Domain policy
# ===============================================================
_path_override: Optional[str] = None
_warned = {"bad": False}


def domains_path() -> str:
    return _path_override or os.path.join(DATA_ROOT, "tasks", "browser_domains.json")


def _norm(d: str) -> str:
    d = str(d or "").strip().lower().lstrip("*.").rstrip(".")
    return urlparse("//" + d).hostname or d if d else ""


def load_domains() -> Dict[str, List[str]]:
    """{"allow": [...], "deny": [...]}; a missing file gives the built-in allow list."""
    allow, deny = list(DEFAULT_ALLOW), []
    try:
        with open(domains_path(), encoding="utf-8") as f:
            raw = json.load(f)
        if not isinstance(raw, dict):
            raise ValueError("not an object")
        allow = [_norm(x) for x in raw.get("allow", []) if _norm(x)]
        deny = [_norm(x) for x in raw.get("deny", []) if _norm(x)]
    except FileNotFoundError:
        pass
    except (OSError, ValueError) as e:
        if not _warned["bad"]:
            _warned["bad"] = True
            print(f"[live browser] {domains_path()} unreadable ({e}); using the built-in list")
    return {"allow": allow, "deny": deny}


def _matches(host: str, domains: List[str]) -> bool:
    return any(host == d or host.endswith("." + d) for d in domains)


def host_policy(host: str) -> str:
    """"deny" (deny list wins), "allow" or "ask" for a host name."""
    host = (host or "").strip("[]").lower().rstrip(".")
    lists = load_domains()
    if _matches(host, lists["deny"]):
        return "deny"
    return "allow" if _matches(host, lists["allow"]) else "ask"


def host_denied(host: str) -> bool:
    """Used by lumi_browser for every navigation (redirects too) while the live view is on."""
    return enabled() and host_policy(host) == "deny"


def _host_of(url: str) -> str:
    try:
        return (urlparse(url if "://" in str(url) else "https://" + str(url)).hostname or "").lower()
    except ValueError:
        return ""


def decide(name: str, args: Dict[str, Any], current_url: str = "") -> Dict[str, Any]:
    """The domain verdict for one model browser call: {"verdict": allow|ask|deny, "host", "reason"}."""
    args = args or {}
    if name == "browse_url":
        host = _host_of(args.get("url", ""))
    elif name in ("browser_click", "browser_type"):
        host = _host_of(current_url)             # you act on the page that is open
    else:
        return {"verdict": "allow", "host": "", "reason": ""}
    if not host:
        return {"verdict": "allow", "host": "", "reason": ""}
    pol = host_policy(host)
    if pol == "deny":
        return {"verdict": "deny", "host": host,
                "reason": f"{host} is on your browser deny list (data/tasks/browser_domains.json)."}
    if pol == "ask":
        return {"verdict": "ask", "host": host, "reason": f"{host} is not on your browser allow list."}
    return {"verdict": "allow", "host": host, "reason": ""}


# ===============================================================
# Password fields and form submits (called by modules/lumi_browser.py)
# ===============================================================
# Whether an element is a password / card-number style field.
PASSWORD_JS = r"""
(e) => {
  if (!e || !e.tagName) return false;
  if (!/^(input|textarea)$/i.test(e.tagName)) return false;
  const t = (e.getAttribute('type') || '').toLowerCase();
  const ac = (e.getAttribute('autocomplete') || '').toLowerCase();
  const id = ((e.id || '') + ' ' + (e.name || '') + ' ' + (e.getAttribute('aria-label') || '')).toLowerCase();
  return t === 'password' || /password|new-password|current-password|one-time-code|cc-number|cc-csc/.test(ac)
    || /pass(word|wd)|pwd|cvv|cvc|card.?number|ssn/.test(id);
}
"""
# Whether clicking / pressing Enter in this element submits a form that isn't a plain GET.
SUBMIT_JS = r"""
(e) => {
  if (!e) return false;
  const f = e.form || (e.closest && e.closest('form'));
  if (!f) return false;
  const m = (f.getAttribute('method') || 'get').toLowerCase();
  return m !== 'get';
}
"""
SUBMIT_CLICK_JS = r"""
(e) => {
  if (!e || !e.tagName) return false;
  const tag = e.tagName.toLowerCase();
  const type = (e.getAttribute('type') || (tag === 'button' ? 'submit' : '')).toLowerCase();
  if (!((tag === 'button' || tag === 'input') && type === 'submit')) return false;
  const f = e.form || (e.closest && e.closest('form'));
  return !!f && (f.getAttribute('method') || 'get').toLowerCase() !== 'get';
}
"""
PASSWORD_REFUSAL = ("Lumi won't type into a password field. Take over the browser to enter it yourself, "
                    "then hand it back.")


async def confirm_submit(what: str) -> bool:
    """Ask for approval to submit a form (an approval card, never "always allow"). Runs on the
    browser's loop without blocking it; False when approvals can't be reached."""
    try:
        from modules import hitl_server
        loop = hitl_server._server._loop
        if loop is None:
            return False
        fut = asyncio.run_coroutine_threadsafe(
            hitl_server.request_approval(APPROVAL_SUBMIT, json.dumps({"action": what}, ensure_ascii=False),
                                         120), loop)
        return bool(await asyncio.wrap_future(fut))
    except Exception as e:
        print(f"[live browser] submit approval failed: {type(e).__name__}")
        return False


# ===============================================================
# The live session (one card)
# ===============================================================
class Session:
    def __init__(self):
        self.lock = threading.RLock()
        self.card_id: Optional[str] = None
        self.started = 0.0
        self.controller = "lumi"
        self.acting = False
        self.busy = ""
        self.last_heartbeat = 0.0
        self.last_seq = -1
        self.last_emit = 0.0
        self.last_keepalive = 0.0
        self.emitter: Optional[Callable[[str, dict], None]] = None
        self._thread: Optional[threading.Thread] = None

    # ---- state ----
    def active(self) -> bool:
        return self.card_id is not None

    def _browser(self):
        from modules import lumi_browser
        return lumi_browser.browser()

    def _card(self, state: str = "running", note: Optional[str] = None) -> None:
        from modules import chat_cards
        if not self.card_id:
            return
        b = self._browser()
        you = self.controller == "you"
        actions = [] if state != "running" else (["handback", "close"] if you else ["takeover", "close"])
        chat_cards.upsert(
            self.card_id, "browser", "browser", state=state, title="Lumi's browser", actions=actions,
            note=note if note is not None else "",
            data={"url": b.url, "title": b.title, "controller": self.controller, "acting": self.acting,
                  "busy": self.busy, "fps": fps(), "started_at": self.started,
                  "ends_at": self.started + max_session_s()})

    def ensure(self) -> Optional[str]:
        """Open the card (and the stream thread) if there isn't a live one."""
        with self.lock:
            self.tick()
            if self.card_id is None:
                self.card_id = f"browser-{uuid.uuid4().hex[:10]}"
                self.started = time.time()
                self.controller = "lumi"
                self.acting = False
                self.last_seq = -1
                self._start_thread()
            self._card()
            return self.card_id

    def begin_action(self, name: str) -> None:
        with self.lock:
            self.ensure()
            self.acting, self.busy = True, _LABEL.get(name, name)
            self._card()

    def end_action(self) -> None:
        with self.lock:
            self.acting, self.busy = False, ""
            if self.card_id:
                self._card()

    def takeover(self) -> Dict[str, Any]:
        with self.lock:
            if not self.card_id:
                return {"ok": False, "error": "The live view has ended."}
            self.controller = "you"
            self._card()
        self._browser()._note("you took over the browser", "you")
        return {"ok": True}

    def handback(self) -> Dict[str, Any]:
        with self.lock:
            if not self.card_id:
                return {"ok": False, "error": "The live view has ended."}
            self.controller = "lumi"
            if self.card_id:
                _handoff().resume(self.card_id)        # clears the paused record (browser_handoff)
            self._card()
        self._browser()._note("you handed the browser back", "you")
        return {"ok": True}

    def hand_to_person_if_blocked(self, page_text: str, url: str, tool: str) -> Optional[Dict[str, Any]]:
        """After a model browser call: a CAPTCHA or 2FA page hands the browser to the person. Login alone
        does not (too many pages mention signing in). Returns the handoff record, or None."""
        from modules import browser_handoff
        block = browser_handoff.detect_block(page_text, url)
        if block not in ("captcha", "2fa"):
            return None
        with self.lock:
            if not self.card_id or self.controller == "you":
                return None
            rec = _handoff().pause(self.card_id, block, {"url": url, "tool": tool})
            self.controller = "you"
            self._card(note=rec["message"])
        return rec

    def close(self, note: str = "Closed.") -> None:
        """End the live view: the card ends and the stream stops. The browser itself stays."""
        with self.lock:
            if not self.card_id:
                return
            self._card("ended", note)
            self.card_id = None
            self.controller, self.acting, self.busy = "lumi", False, ""

    def tick(self, now: Optional[float] = None) -> None:
        now = time.time() if now is None else now
        with self.lock:
            if self.card_id and now - self.started >= max_session_s():
                mins = max_session_s() / 60.0
                self.close(f"Live view ended after {mins:g} min. Lumi's browser is still open; "
                           "it opens a new view the next time she uses it.")

    # ---- user input from the card ----
    def user_input(self, ev: Dict[str, Any]) -> str:
        from modules.lumi_browser import BrowserError
        with self.lock:
            if not self.card_id:
                raise BrowserError("The live view has ended.")
            if self.controller != "you":
                raise BrowserError("Press Take over first; Lumi is driving the browser.")
        out = self._browser().user_input(ev)
        with self.lock:
            if self.card_id:
                self._card()
        return out

    # ---- streaming ----
    def heartbeat(self, now: Optional[float] = None) -> None:
        now = time.time() if now is None else now
        with self.lock:
            if now - self.last_heartbeat > WATCH_GRACE_S:
                self.last_seq = -1              # a new watcher gets the current picture at once
            self.last_heartbeat = now

    def pump_once(self, now: Optional[float] = None) -> Optional[str]:
        """One step of the stream: "frame", "keepalive" or None. At most fps() frames a second."""
        now = time.time() if now is None else now
        with self.lock:
            self.tick(now)
            card_id = self.card_id
            emit = self.emitter
            if not card_id or emit is None or now - self.last_heartbeat > WATCH_GRACE_S:
                return None
            b = self._browser()
            try:
                b.watch()
            except Exception:
                pass
            meta = {"card_id": card_id, "url": b.url, "title": b.title, "acting": self.acting,
                    "controller": self.controller, "busy": self.busy}
            frame, seq = b.frame, b.frame_seq
            if frame and seq != self.last_seq and now - self.last_emit >= 1.0 / fps() - 1e-6:
                self.last_seq, self.last_emit, self.last_keepalive = seq, now, now
                emit("live_browser_frame", {**meta, "seq": seq, "jpeg": frame})
                return "frame"
            if now - self.last_keepalive >= KEEPALIVE_S:
                self.last_keepalive = now
                emit("live_browser_frame", {**meta, "seq": seq, "keepalive": True})
                return "keepalive"
        return None

    def _start_thread(self) -> None:
        if self.emitter is None or (self._thread is not None and self._thread.is_alive()):
            return

        def loop():
            while True:
                with self.lock:
                    if not self.card_id:
                        return
                try:
                    self.pump_once()
                except Exception as e:
                    print(f"[live browser] stream step failed: {type(e).__name__}")
                time.sleep(1.0 / fps())

        self._thread = threading.Thread(target=loop, name="live-browser-stream", daemon=True)
        self._thread.start()


_LABEL = {"web_search": "Searching", "browse_url": "Opening a page", "browser_click": "Clicking",
          "browser_type": "Typing", "browser_scroll": "Scrolling", "browser_back": "Going back",
          "browser_read": "Reading the page"}
_session = Session()


def _handoff():
    """The takeover record (browser_handoff): one per live card, in data/tasks/autonomous_queue.db."""
    from modules import browser_handoff
    return browser_handoff.Handoff()


def session() -> Session:
    return _session


def reset_for_tests() -> None:
    global _session, _path_override
    _session = Session()
    _path_override = None
    _warned["bad"] = False


# ===============================================================
# The model-call wrapper (modules/prompter.py _run_tool)
# ===============================================================
def covers(name: str) -> bool:
    from modules import lumi_browser
    return name in lumi_browser.TOOL_NAMES or name in BROWSER_TOOLS


async def run(prompter, name: str, args: Dict[str, Any], call: Callable[[], Any]):
    """Run one model browser call. Off: just `await call()`. On: you-have-the-browser refusal,
    domain policy (deny -> error, unknown host -> approval), then the live card around the call."""
    if not enabled():
        return await call()
    s = session()
    s.tick()
    if s.active() and s.controller == "you":
        return TAKEN_OVER
    current = ""
    try:
        current = s._browser().url
    except Exception:
        pass
    d = decide(name, args, current)
    if d["verdict"] == "deny":
        print(f"[live browser] {name} refused: {d['reason']}")
        return f"Error: {d['reason']} Pick another source or tell the user."
    if d["verdict"] == "ask":
        preview = {"action": name, "domain": d["host"], "why": d["reason"], **{
            k: v for k, v in (args or {}).items() if k in ("url", "text", "field", "submit")}}
        if not await prompter._confirm(APPROVAL_DOMAIN, preview):
            return "The user declined to allow this browser action."
    s.begin_action(name)
    try:
        result = await call()
    finally:
        s.end_action()
    if isinstance(result, str) and not s.controller == "you":
        # A CAPTCHA or 2FA page: the person finishes it (browser_handoff); the model waits until Hand back.
        try:
            page = s._browser().url
        except Exception:
            page = current
        s.hand_to_person_if_blocked(result, page, name)
    return result


# ===============================================================
# Card buttons (modules/chat_cards.py act) and web routes
# ===============================================================
def act(card: dict, action: str) -> dict:
    s = session()
    if card.get("card_id") != s.card_id:
        return {"ok": False, "error": "This live view has ended."}
    if action == "takeover":
        return s.takeover()
    if action == "handback":
        return s.handback()
    if action == "close":
        s.close("Closed by you.")
        return {"ok": True}
    return {"ok": False, "error": "Unknown action."}


def install_routes(router, server) -> None:
    """POST /api/browser/live/input (host only, same-origin, CSRF) and the socket heartbeat."""
    from aiohttp import web
    from modules.socketIO import _json_error

    s = session()
    s.emitter = lambda event, payload: server._emit_room_threadsafe("browser_live", event, payload)

    async def post_input(request):
        if not enabled():
            return _json_error(404, "The live browser view is off.")
        if not server._current_user(request):
            return _json_error(401, "Not logged in.")
        if not server._is_local(request):
            return _json_error(403, "Lumi's browser can only be used on this PC.")
        if not server._origin_ok(request):
            return _json_error(403, "Bad origin.")
        try:
            body = await request.json()
        except Exception:
            body = {}
        body = body if isinstance(body, dict) else {}
        ok, why = server._require_csrf(request, body)
        if not ok:
            return _json_error(403, why)
        from modules import lumi_browser
        ev = {k: v for k, v in body.items() if k not in ("csrf", "card_id")}
        if body.get("card_id") != session().card_id:
            return _json_error(409, "This live view has ended.")
        loop = asyncio.get_running_loop()
        try:
            out = await loop.run_in_executor(None, session().user_input, ev)
        except lumi_browser.BrowserError as e:
            return _json_error(400, str(e))
        return web.json_response({"ok": True, "result": out if isinstance(out, str) else "ok"})

    router.add_post("/api/browser/live/input", post_input)

    sio = getattr(server, "sio", None)
    if sio is not None:
        @sio.on("live_browser_watch")
        async def live_browser_watch(sid, data=None):
            """Heartbeat from a chat tab that shows the card (host only): joins the stream room."""
            sess = await sio.get_session(sid)
            if not enabled() or not sess or not sess.get("user") or not sess.get("is_local"):
                return
            if not isinstance(data, dict) or data.get("card_id") != session().card_id:
                return
            r = sio.enter_room(sid, "browser_live")
            if asyncio.iscoroutine(r):
                await r
            session().heartbeat()
