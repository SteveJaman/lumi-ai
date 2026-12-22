"""
Robinhood, read only: each Lumi user signs in to their own Robinhood (OAuth) and Lumi shows what
Robinhood's agent MCP server lets it read: accounts, positions, balances, orders, quotes.

    Server        https://agent.robinhood.com/mcp/trading (Streamable HTTP, OAuth 2.1 + PKCE,
                  dynamic client registration, public client).
    Read only     Only tools that read (mcp_client.is_read_only_tool, plus a money/trading word
                  list) are listed or ever called. Placing, changing or cancelling orders and moving
                  money are never sent from here, whatever the caller asks. The order ticket a person
                  clicks is modules/robinhood_orders.py, on its own session.
    Tokens        data/credentials/robinhood/<user>.json, one file per Lumi user (gitignored).
    Island        refreshing the host's overview posts one live notice to the activity feed.

The web page is web/robinhood_page.js; routes are registered by register() (/api/robinhood*).
"""

from __future__ import annotations

import asyncio
import base64
import hashlib
import json
import os
import re
import secrets
import threading
import time
from typing import Any, Dict, List, Optional, Tuple
from urllib.parse import urlencode, urlparse

import requests

import constants
from modules import mcp_client

MCP_URL = "https://agent.robinhood.com/mcp/trading"
RESOURCE_META = "https://agent.robinhood.com/.well-known/oauth-protected-resource/mcp/trading"
# Where each OAuth step may live. Metadata pointing anywhere else is refused.
ALLOWED = {
    "authorization_endpoint": ("https://robinhood.com/",),
    "token_endpoint": ("https://api.robinhood.com/",),
    "registration_endpoint": ("https://agent.robinhood.com/",),
}
FALLBACK_META = {
    "issuer": MCP_URL,
    "authorization_endpoint": "https://robinhood.com/oauth",
    "token_endpoint": "https://api.robinhood.com/oauth2/token/",
    "registration_endpoint": "https://agent.robinhood.com/oauth/trading/register",
    "scopes_supported": ["internal"],
}
CLIENT_NAME = "Lumi"
HTTP_TIMEOUT = 20
PENDING_TTL_S = 600
OVERVIEW_TTL_S = 60
MAX_OVERVIEW_CALLS = 6
OVERVIEW_WORDS = ("account", "portfolio", "position", "holding", "balance", "buying", "watchlist")

# On top of mcp_client.WRITE_WORDS: anything that trades, moves money or changes state on Robinhood
# (marking alerts read, dismissing, acknowledging) is never read-only here.
MONEY_WORDS = frozenset("""
trade trades trading sell buy order place cancel replace transfer transfers withdraw withdrawal deposit
pay payment send move swap exchange convert stake unstake borrow lend margin enable disable link unlink
mark dismiss acknowledge ack accept decline confirm subscribe unsubscribe enroll toggle archive snooze
""".split())

_lock = threading.RLock()
_pending: Dict[str, Dict[str, Any]] = {}          # state -> {user, verifier, redirect, client_id, at}
_overview_cache: Dict[str, Tuple[float, Dict[str, Any]]] = {}
_meta_cache: Optional[Dict[str, Any]] = None


class RobinhoodError(Exception):
    pass


class NotConnected(RobinhoodError):
    pass


# ── storage ─────────────────────────────────────────────────────

def cred_dir() -> str:
    return os.path.join(constants.WORKSPACE_ROOT, "data", "credentials", "robinhood")


def user_key(user: Any) -> str:
    """A file-safe key for a Lumi user (the dict _current_user returns, or a plain id)."""
    if isinstance(user, dict):
        user = user.get("user_id") or user.get("id") or user.get("username") or user.get("email")
    key = re.sub(r"[^A-Za-z0-9_.@-]+", "_", str(user or "")).strip("._")[:64]
    if not key:
        raise RobinhoodError("Sign in to Lumi first.")
    return key


def _path(name: str) -> str:
    return os.path.join(cred_dir(), name)


def _read(name: str) -> Dict[str, Any]:
    try:
        with open(_path(name), "r", encoding="utf-8") as f:
            data = json.load(f)
        return data if isinstance(data, dict) else {}
    except (OSError, ValueError):
        return {}


def _write(name: str, data: Dict[str, Any]) -> None:
    os.makedirs(cred_dir(), exist_ok=True)
    tmp = _path(name) + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(data, f, indent=2)
    os.replace(tmp, _path(name))


def _token(user: Any) -> Dict[str, Any]:
    return _read(f"user_{user_key(user)}.json")


# ── OAuth ───────────────────────────────────────────────────────

def _check_url(field: str, url: Any) -> str:
    url = str(url or "")
    if not any(url.startswith(p) for p in ALLOWED[field]):
        raise RobinhoodError(f"Robinhood's sign-in metadata points {field} at an unexpected address.")
    return url


def metadata(http=requests) -> Dict[str, Any]:
    """The authorization server's metadata (cached), with every endpoint checked against ALLOWED."""
    global _meta_cache
    if _meta_cache is not None:
        return _meta_cache
    meta = dict(FALLBACK_META)
    try:
        res = http.get(RESOURCE_META, timeout=HTTP_TIMEOUT).json()
        issuer = (res.get("authorization_servers") or [MCP_URL])[0]
        u = urlparse(issuer)
        got = http.get(f"{u.scheme}://{u.netloc}/.well-known/oauth-authorization-server{u.path}",
                       timeout=HTTP_TIMEOUT).json()
        if isinstance(got, dict) and got.get("authorization_endpoint"):
            meta.update({k: got[k] for k in ("issuer", "authorization_endpoint", "token_endpoint",
                                             "registration_endpoint", "scopes_supported") if got.get(k)})
    except (requests.RequestException, ValueError, AttributeError, IndexError):
        pass
    for field in ALLOWED:
        _check_url(field, meta[field])
    _meta_cache = meta
    return meta


def _client_id(redirect: str, http=requests) -> str:
    """One dynamically registered public client per redirect URI, kept in clients.json."""
    with _lock:
        clients = _read("clients.json")
        if clients.get(redirect):
            return clients[redirect]
        meta = metadata(http)
        r = http.post(meta["registration_endpoint"], timeout=HTTP_TIMEOUT, json={
            "client_name": CLIENT_NAME, "redirect_uris": [redirect],
            "grant_types": ["authorization_code", "refresh_token"], "response_types": ["code"],
            "token_endpoint_auth_method": "none", "scope": " ".join(meta.get("scopes_supported") or []),
        })
        try:
            cid = r.json().get("client_id")
        except ValueError:
            cid = None
        if r.status_code >= 400 or not cid:
            raise RobinhoodError(f"Robinhood didn't register Lumi (HTTP {r.status_code}).")
        clients[redirect] = cid
        _write("clients.json", clients)
        return cid


def begin(user: Any, redirect: str, http=requests) -> str:
    """The Robinhood sign-in URL for this Lumi user. Their browser goes there; Robinhood sends it back
    to `redirect` with a code that finish() trades for tokens."""
    key = user_key(user)
    meta = metadata(http)
    cid = _client_id(redirect, http)
    verifier = secrets.token_urlsafe(64)
    challenge = base64.urlsafe_b64encode(hashlib.sha256(verifier.encode()).digest()).decode().rstrip("=")
    state = secrets.token_urlsafe(24)
    now = time.time()
    with _lock:
        for s, p in list(_pending.items()):
            if now - p["at"] > PENDING_TTL_S:
                _pending.pop(s, None)
        _pending[state] = {"user": key, "verifier": verifier, "redirect": redirect, "client_id": cid, "at": now}
    q = {"response_type": "code", "client_id": cid, "redirect_uri": redirect, "state": state,
         "code_challenge": challenge, "code_challenge_method": "S256", "resource": MCP_URL,
         "scope": " ".join(meta.get("scopes_supported") or [])}
    return f"{meta['authorization_endpoint']}?{urlencode(q)}"


def finish(user: Any, state: str, code: str, iss: Optional[str] = None, http=requests) -> Dict[str, Any]:
    """Trade the code for tokens and save them for the user who started the sign-in."""
    key = user_key(user)
    with _lock:
        p = _pending.pop(state or "", None)
    if not p or time.time() - p["at"] > PENDING_TTL_S:
        raise RobinhoodError("That sign-in link expired. Press Connect again.")
    if p["user"] != key:
        raise RobinhoodError("That sign-in was started by a different Lumi user.")
    meta = metadata(http)
    if iss and iss != meta.get("issuer"):
        raise RobinhoodError("The sign-in answer came from an unexpected issuer.")
    tok = _token_request({"grant_type": "authorization_code", "code": code, "redirect_uri": p["redirect"],
                          "client_id": p["client_id"], "code_verifier": p["verifier"], "resource": MCP_URL},
                         http)
    tok.update({"client_id": p["client_id"], "redirect": p["redirect"], "connected_at": time.time()})
    _write(f"user_{key}.json", tok)
    _overview_cache.pop(key, None)
    return status(user)


def _token_request(form: Dict[str, str], http=requests) -> Dict[str, Any]:
    meta = metadata(http)
    r = http.post(meta["token_endpoint"], data=form, timeout=HTTP_TIMEOUT,
                  headers={"Accept": "application/json"})
    try:
        data = r.json()
    except ValueError:
        data = {}
    if r.status_code >= 400 or not data.get("access_token"):
        why = data.get("error_description") or data.get("error") or f"HTTP {r.status_code}"
        raise RobinhoodError(f"Robinhood refused the sign-in ({why}).")
    out = {"access_token": data["access_token"], "refresh_token": data.get("refresh_token"),
           "expires_at": time.time() + float(data.get("expires_in") or 3600) - 60,
           "scope": data.get("scope")}
    return out


def access_token(user: Any, http=requests) -> str:
    """A valid access token for this user, refreshed if it has expired."""
    key = user_key(user)
    with _lock:
        tok = _token(key)
        if not tok.get("access_token"):
            raise NotConnected("Connect your Robinhood account first.")
        if time.time() < float(tok.get("expires_at") or 0):
            return tok["access_token"]
        if not tok.get("refresh_token"):
            raise NotConnected("Your Robinhood sign-in expired. Connect again.")
        try:
            new = _token_request({"grant_type": "refresh_token", "refresh_token": tok["refresh_token"],
                                  "client_id": tok.get("client_id", ""), "resource": MCP_URL}, http)
        except RobinhoodError:
            raise NotConnected("Your Robinhood sign-in expired. Connect again.")
        new["refresh_token"] = new.get("refresh_token") or tok["refresh_token"]
        tok.update(new)
        _write(f"user_{key}.json", tok)
        return tok["access_token"]


def disconnect(user: Any) -> Dict[str, Any]:
    key = user_key(user)
    try:
        os.remove(_path(f"user_{key}.json"))
    except OSError:
        pass
    _overview_cache.pop(key, None)
    return status(user)


def status(user: Any) -> Dict[str, Any]:
    tok = _token(user)
    return {"connected": bool(tok.get("access_token")), "connected_at": tok.get("connected_at"),
            "read_only": True, "server": MCP_URL}


# ── the MCP connection (read only) ──────────────────────────────

def is_read_tool(name: str, annotations: Optional[dict] = None) -> bool:
    """Read-only by mcp_client's rule and free of any trading or money word."""
    if not mcp_client.is_read_only_tool(name, annotations):
        return False
    return not any(w in MONEY_WORDS for w in mcp_client._words(name))


class _Session(mcp_client.HttpServer):
    """Robinhood's MCP server with the user's bearer token; only read tools survive tools/list."""

    def __init__(self, token: str):
        super().__init__({"id": "robinhood", "transport": "http", "enabled": True, "read_only": True,
                          "url": MCP_URL})
        self._bearer = token

    def _headers(self, msg, version):
        h = super()._headers(msg, version)
        h["Authorization"] = f"Bearer {self._bearer}"
        return h

    def _filter_tools(self, tools):
        tools = super()._filter_tools(tools)
        return [t for t in tools if is_read_tool(t["name"], t.get("annotations"))]

    async def call_tool(self, name, arguments, timeout=30.0):
        if name not in {t["name"] for t in self.tools}:
            raise mcp_client.MCPError(f"{name} isn't one of the read-only tools Lumi may use.")
        return await super().call_tool(name, arguments, timeout)


def _run(user: Any, calls) -> Tuple[List[Dict[str, Any]], List[Dict[str, Any]]]:
    """Connect, list the read tools, then run the calls. `calls` is a list of (tool, args), or an async
    plan(tools, do) where `await do(tool, args, label, raw=False)` runs one call and returns its row
    (raw=True: the row's text is the whole answer, not the display-capped one).
    (tools, [{tool, label, ok, text}])."""
    token = access_token(user)

    async def go():
        s = _Session(token)
        try:
            await s.connect(30)
            out = []

            async def do(name, args=None, label=None, raw=False):
                try:
                    res = await s.call_tool(name, args or {})
                    text = mcp_client.format_result(res)
                    row = {"tool": name, "ok": not text.startswith("Error"), "text": text}
                    if raw and row["ok"]:            # the whole answer (format_result caps it for display)
                        row["text"] = "\n".join(str(c.get("text") or "") for c in res.get("content") or []
                                                if isinstance(c, dict) and c.get("type") == "text") or text
                except mcp_client.MCPError as e:
                    row = {"tool": name, "ok": False, "text": str(e)}
                row["label"] = label or name.replace("_", " ")
                out.append(row)
                return row

            if callable(calls):
                await calls(list(s.tools), do)
            else:
                for name, args in calls:
                    await do(name, args)
            return list(s.tools), out
        finally:
            await s.close()

    try:
        return asyncio.run(go())
    except mcp_client.MCPError as e:
        if e.http_status in (401, 403):
            raise NotConnected("Robinhood didn't accept the sign-in. Connect again.")
        raise RobinhoodError(f"Robinhood: {e}")


def _tool_row(t: Dict[str, Any]) -> Dict[str, Any]:
    schema = t.get("inputSchema") or {}
    props = schema.get("properties") or {}
    params = list(props.keys())[:12]
    return {"name": t["name"], "title": t.get("title") or t["name"].replace("_", " "),
            "description": str(t.get("description") or "")[:400],
            "params": params, "required": list(schema.get("required") or []),
            "types": {p: (props[p].get("type") if isinstance(props[p], dict) else None) for p in params}}


def tools(user: Any) -> List[Dict[str, Any]]:
    found, _ = _run(user, [])
    return [_tool_row(t) for t in found]


def call(user: Any, name: str, arguments: Optional[dict] = None) -> Dict[str, Any]:
    """Run one read tool. Anything that isn't a read tool is refused before the request is sent."""
    if not is_read_tool(str(name or "")):
        raise RobinhoodError("Lumi only reads from Robinhood here. Orders are placed by you, on the Robinhood page.")
    _, out = _run(user, [(name, arguments if isinstance(arguments, dict) else {})])
    return out[0]


OVERVIEW_SKIP = ("popular", "onboarding")                  # noise on an overview
PER_ACCOUNT = (("get_portfolio", "account_number", "Portfolio"),
               ("get_equity_positions", "account_number", "Stock positions"),
               ("get_option_positions", "account_number", "Option positions"),
               ("get_crypto_positions", "rhs_account_number", "Crypto positions"))
MAX_ACCOUNTS = 3


def _overview_tools(found: List[Dict[str, Any]]) -> List[str]:
    """Read tools that need no input and whose names say account / portfolio / position / balance..."""
    picks = []
    for t in found:
        schema = t.get("inputSchema") or {}
        name = t["name"].lower()
        if schema.get("required") or name == "get_accounts" or any(w in name for w in OVERVIEW_SKIP):
            continue
        if any(w in name for w in OVERVIEW_WORDS):
            picks.append(t["name"])
    return picks[:MAX_OVERVIEW_CALLS]


def mask(number: Any) -> str:
    s = str(number or "")
    return f"••••{s[-4:]}" if len(s) > 4 else s


def accounts_from(text: str) -> List[Dict[str, Any]]:
    """The active accounts in a get_accounts answer, default first, then agent-accessible ones."""
    try:
        data = json.loads(text)
    except ValueError:
        return []
    rows = ((data.get("data") or data).get("accounts") or []) if isinstance(data, dict) else []
    rows = [a for a in rows if isinstance(a, dict) and a.get("account_number")
            and not a.get("deactivated") and a.get("state", "active") == "active"]
    rows.sort(key=lambda a: (not a.get("is_default"), not a.get("agentic_allowed")))
    return rows[:MAX_ACCOUNTS]


def _account_label(a: Dict[str, Any]) -> str:
    name = a.get("nickname") or str(a.get("brokerage_account_type") or "account").replace("_", " ")
    return f"{name} {mask(a.get('account_number'))}"


async def _overview_plan(found: List[Dict[str, Any]], do) -> None:
    names = {t["name"] for t in found}
    if "get_accounts" in names:
        acc = await do("get_accounts", {}, "Accounts")
        for a in accounts_from(acc["text"]) if acc["ok"] else []:
            for tool, field, title in PER_ACCOUNT:
                if tool in names and a.get(field):
                    await do(tool, {field: a[field]}, f"{title} · {_account_label(a)}")
    for n in _overview_tools(found):
        await do(n, {})


def overview(user: Any, refresh: bool = False, announce: bool = False) -> Dict[str, Any]:
    """Accounts, then each account's portfolio and positions, then the other no-input account reads."""
    key = user_key(user)
    hit = _overview_cache.get(key)
    if hit and not refresh and time.time() - hit[0] < OVERVIEW_TTL_S:
        return hit[1]
    found, out = _run(user, _overview_plan)
    accounts = []
    for row in out:
        if row["tool"] == "get_accounts" and row["ok"]:
            accounts = [{"account_number": a["account_number"], "rhs_account_number": a.get("rhs_account_number"),
                         "label": _account_label(a)} for a in accounts_from(row["text"])]
    data = {"at": time.time(), "tools": [_tool_row(t) for t in found], "sections": out, "accounts": accounts}
    _overview_cache[key] = (time.time(), data)
    if announce:
        _announce(data)
    return data


def _announce(data: Dict[str, Any]) -> None:
    try:
        from modules import activity_feed
        ok = [s for s in data["sections"] if s["ok"]]
        n = len(data.get("accounts") or [])
        activity_feed.notify("Robinhood (read only)",
                             f"{n} account(s), {len(ok)} section(s) read. Open Robinhood in Lumi to see them.",
                             "info", "robinhood")
    except Exception:
        pass


# ── web routes ──────────────────────────────────────────────────

_LOOPBACK = {"127.0.0.1", "localhost", "::1"}


def redirect_for(request) -> str:
    """The callback URL for this request: http on this PC, https anywhere else (a tunnel)."""
    host = urlparse(f"//{request.host}").hostname or ""
    if host in _LOOPBACK:
        return f"http://{request.host}/api/robinhood/callback"
    proto = (request.headers.get("X-Forwarded-Proto") or request.scheme or "").lower()
    if proto != "https":
        raise RobinhoodError("Connect Robinhood from this PC (127.0.0.1) or over https.")
    return f"https://{request.host}/api/robinhood/callback"


def register(router, server) -> None:
    """/api/robinhood*: each logged-in Lumi user's own read-only Robinhood. CSRF on every change."""
    import html as _html
    from aiohttp import web
    from modules.socketIO import _json_error

    async def run(fn, *a):
        return await asyncio.get_running_loop().run_in_executor(None, fn, *a)

    def who(request):
        return server._current_user(request)

    async def body_of(request):
        user = who(request)
        if not user:
            return None, None, _json_error(401, "Not logged in.")
        if not server._origin_ok(request):
            return None, None, _json_error(403, "Bad origin.")
        try:
            body = await request.json()
        except Exception:
            body = {}
        body = body if isinstance(body, dict) else {}
        ok, why = server._require_csrf(request, body)
        if not ok:
            return None, None, _json_error(403, why or "Bad CSRF token.")
        return user, body, None

    def fail(e: Exception):
        if isinstance(e, NotConnected):
            return _json_error(409, str(e))
        return _json_error(502, str(e))

    async def get_status(request):
        user = who(request)
        if not user:
            return _json_error(401, "Not logged in.")
        return web.json_response(await run(status, user))

    async def get_overview(request):
        user = who(request)
        if not user:
            return _json_error(401, "Not logged in.")
        refresh = request.query.get("refresh") == "1"
        announce = refresh and server._is_local(request)
        try:
            return web.json_response(await run(overview, user, refresh, announce))
        except RobinhoodError as e:
            return fail(e)

    async def post_call(request):
        user, body, err = await body_of(request)
        if err:
            return err
        try:
            return web.json_response(await run(call, user, str(body.get("tool") or ""), body.get("arguments")))
        except RobinhoodError as e:
            return fail(e)

    async def post_connect(request):
        user, body, err = await body_of(request)
        if err:
            return err
        try:
            if body.get("action") == "disconnect":
                return web.json_response(await run(disconnect, user))
            url = await run(begin, user, redirect_for(request))
        except (RobinhoodError, requests.RequestException) as e:
            return _json_error(502, str(e))
        return web.json_response({"auth_url": url})

    async def callback(request):
        def page(title, message, status=200):
            text = (f"<!doctype html><meta charset=utf-8><title>{_html.escape(title)}</title>"
                    "<body style='font:16px system-ui;max-width:32rem;margin:4rem auto;padding:0 1rem'>"
                    f"<h2>{_html.escape(title)}</h2><p>{_html.escape(message)}</p>")
            return web.Response(text=text, status=status, content_type="text/html")

        user = who(request)
        if not user:
            return page("Sign in to Lumi first", "Open Lumi, sign in, and connect Robinhood again.", 401)
        if request.query.get("error"):
            return page("Robinhood sign-in cancelled", f'Robinhood said: {request.query["error"][:80]}', 400)
        code, state = request.query.get("code", ""), request.query.get("state", "")
        if not code or not state:
            return page("Something's missing", "That link doesn't carry a sign-in code.", 400)
        try:
            await run(finish, user, state, code, request.query.get("iss"))
        except (RobinhoodError, requests.RequestException) as e:
            return page("Couldn't connect Robinhood", str(e), 400)
        return page("Robinhood connected",
                    "Lumi can now show your accounts and positions. Close this tab and go back to Lumi.")

    router.add_get("/api/robinhood", get_status)
    router.add_get("/api/robinhood/overview", get_overview)
    router.add_post("/api/robinhood/call", post_call)
    router.add_post("/api/robinhood/connect", post_connect)
    router.add_get("/api/robinhood/callback", callback)
