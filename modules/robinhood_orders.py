"""
Robinhood orders: the one place in Lumi that can send a stock order, and only from a person's click.

    You fill the ticket on the Robinhood page -> preview() has Robinhood simulate it and keeps exactly
    those parameters under a one-minute ticket -> your click on "Place order" calls place(ticket).

    Not a tool        Nothing here is offered to a model, the harness, Discord, voice or the signal
                      scanner. The only callers are the routes in register(): this PC, signed in, CSRF.
    Off by default    each user turns orders on for themselves on the page; LUMI_ROBINHOOD_ORDERS=0
                      removes them altogether.
    Limits            the account Robinhood marks agentic_allowed only; stocks and ETFs, market or limit,
                      good for the day; at most the user's own cap per order (never above HARD_CAP_USD).
    Once              a ticket carries one ref_id; trying a failed ticket again re-sends the same one,
                      so Robinhood can't place it twice. A placed ticket can't be used again.
    Log               every order and cancel is written to data/tasks/robinhood_orders/log.jsonl before it
                      is sent (account masked). If that can't be written, nothing is sent.

Robinhood's own answers carry a "guide" telling agents to place some orders without asking. It is data
here and is never followed. modules/robinhood.py stays read only.
"""

from __future__ import annotations

import asyncio
import json
import os
import re
import threading
import time
import uuid
from datetime import datetime, timezone
from decimal import Decimal, InvalidOperation
from typing import Any, Dict, List, Optional

import constants
from modules import mcp_client
from modules import robinhood as rh

REVIEW, PLACE, CANCEL = "review_equity_order", "place_equity_order", "cancel_equity_order"
DEFAULT_CAP_USD = 50
HARD_CAP_USD = 1000
TICKET_TTL_S = 60              # a preview's price is only worth acting on for so long
RETRY_TTL_S = 180              # a failed ticket may be sent again (same ref_id) for this long
_SYMBOL = re.compile(r"^[A-Z]{1,5}(\.[A-Z]{1,2})?$")
_ORDER_ID = re.compile(r"^[0-9a-fA-F-]{8,64}$")

_lock = threading.RLock()
_tickets: Dict[str, Dict[str, Any]] = {}


class OrderError(rh.RobinhoodError):
    """Something to tell the person; nothing was sent."""


def allowed() -> bool:
    return os.environ.get("LUMI_ROBINHOOD_ORDERS", "1").strip() != "0"


# ── settings and log ────────────────────────────────────────────

def _dir() -> str:
    return os.path.join(constants.WORKSPACE_ROOT, "data", "tasks", "robinhood_orders")


def settings(user: Any) -> Dict[str, Any]:
    try:
        with open(os.path.join(_dir(), f"settings_{rh.user_key(user)}.json"), encoding="utf-8") as f:
            got = json.load(f)
    except (OSError, ValueError):
        got = {}
    got = got if isinstance(got, dict) else {}
    cap = got.get("cap_usd")
    if isinstance(cap, bool) or not isinstance(cap, int) or not 1 <= cap <= HARD_CAP_USD:
        cap = DEFAULT_CAP_USD
    return {"available": allowed(), "enabled": allowed() and got.get("enabled") is True, "cap_usd": cap,
            "hard_cap_usd": HARD_CAP_USD}


def save_settings(user: Any, enabled: Any = None, cap_usd: Any = None) -> Dict[str, Any]:
    now = settings(user)
    if enabled is not None:
        if not isinstance(enabled, bool):
            raise OrderError("Orders are either on or off.")
        if enabled and not allowed():
            raise OrderError("Orders are turned off for this Lumi (LUMI_ROBINHOOD_ORDERS=0).")
        now["enabled"] = enabled
    if cap_usd is not None:
        if isinstance(cap_usd, bool) or not isinstance(cap_usd, int) or not 1 <= cap_usd <= HARD_CAP_USD:
            raise OrderError(f"The limit per order must be a whole number from $1 to ${HARD_CAP_USD}.")
        now["cap_usd"] = cap_usd
    path = os.path.join(_dir(), f"settings_{rh.user_key(user)}.json")
    with _lock:
        os.makedirs(_dir(), exist_ok=True)
        with open(path + ".tmp", "w", encoding="utf-8") as f:
            json.dump({"enabled": now["enabled"], "cap_usd": now["cap_usd"]}, f)
        os.replace(path + ".tmp", path)
    return settings(user)


def _log(user: Any, event: str, **row) -> None:
    """Raises OSError when it can't be written: the callers that send something let that stop them."""
    with _lock:
        os.makedirs(_dir(), exist_ok=True)
        with open(os.path.join(_dir(), "log.jsonl"), "a", encoding="utf-8") as f:
            f.write(json.dumps({"at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
                                "user": rh.user_key(user), "event": event, **row}, ensure_ascii=False) + "\n")


def _log_result(user: Any, event: str, **row) -> None:
    """After something was sent the answer matters more than the log line."""
    try:
        _log(user, event, **row)
    except OSError as e:
        print(f"[robinhood] couldn't write the order log ({e})")


# ── the connection ──────────────────────────────────────────────

class _OrderSession(rh._Session):
    """Robinhood's server cut down to the tools named for this one job."""

    def __init__(self, token: str, allow):
        super().__init__(token)
        self._allow = frozenset(allow)
        self.cfg["expose_tools"] = False      # no model sees these, so list past the model-facing cap

    def _filter_tools(self, tools):
        return [t for t in mcp_client.HttpServer._filter_tools(self, tools) if t["name"] in self._allow]


def _talk(user: Any, allow, plan) -> Any:
    """Run `await plan(call)` in one session, where call(tool, args) gives the tool's data or raises."""
    token = rh.access_token(user)

    async def go():
        s = _OrderSession(token, allow)

        async def call(name: str, args: Dict[str, Any]) -> Dict[str, Any]:
            res = await s.call_tool(name, args)
            if res.get("isError"):
                raise rh.RobinhoodError(mcp_client.format_result(res)[7:607] or "Robinhood refused it.")
            data = res.get("structuredContent")
            if not isinstance(data, dict):
                try:
                    data = json.loads("\n".join(str(c.get("text") or "") for c in res.get("content") or []
                                                if isinstance(c, dict) and c.get("type") == "text"))
                except ValueError:
                    data = None
            data = data.get("data") if isinstance(data, dict) else None
            if not isinstance(data, dict):
                raise rh.RobinhoodError("Robinhood sent an answer Lumi couldn't read.")
            return data

        try:
            await s.connect(30)
            missing = sorted(set(allow) - {t["name"] for t in s.tools})
            if missing:
                raise OrderError(f"Robinhood doesn't offer {', '.join(missing)} to Lumi right now. Nothing was sent.")
            return await plan(call)
        finally:
            await s.close()

    try:
        return asyncio.run(go())
    except mcp_client.MCPError as e:
        if e.http_status in (401, 403):
            raise rh.NotConnected("Robinhood didn't accept the sign-in. Connect again.")
        raise rh.RobinhoodError(f"Robinhood: {e}")
    except (asyncio.TimeoutError, OSError):
        raise rh.RobinhoodError("Robinhood didn't answer in time.")


async def _account(call) -> str:
    """The account number Robinhood lets an agent trade in. There is at most one."""
    rows = [a for a in (await call("get_accounts", {})).get("accounts") or []
            if isinstance(a, dict) and a.get("agentic_allowed") is True and a.get("account_number")
            and not a.get("deactivated") and a.get("state", "active") == "active"]
    if not rows:
        raise OrderError("Robinhood only takes orders from Lumi in an Agentic account, and you don't have one "
                         "yet. Open and fund it in the Robinhood app, then try again.")
    if len(rows) > 1:
        raise OrderError("Robinhood lists more than one account Lumi may trade in, so nothing was sent.")
    return str(rows[0]["account_number"])


# ── the ticket ──────────────────────────────────────────────────

def _dec(v: Any, places: int, what: str) -> Decimal:
    s = str(v if v is not None else "").strip()
    if not re.fullmatch(r"\d{1,7}(\.\d{1,%d})?" % places, s):
        raise OrderError(f"{what} must be a number above 0 with at most {places} decimals.")
    d = Decimal(s)
    if d <= 0:
        raise OrderError(f"{what} must be above 0.")
    return d


def order_args(body: Dict[str, Any]) -> Dict[str, str]:
    """The person's ticket as Robinhood's parameters. Anything missing is asked for, never filled in."""
    symbol = str(body.get("symbol") or "").strip().upper()
    side, kind = body.get("side"), body.get("type")
    if not _SYMBOL.match(symbol):
        raise OrderError("Type a stock symbol, like AAPL.")
    if side not in ("buy", "sell"):
        raise OrderError("Choose Buy or Sell.")
    if kind not in ("market", "limit"):
        raise OrderError("Choose Market or Limit.")
    shares, dollars = body.get("quantity"), body.get("dollar_amount")
    if (shares in (None, "")) == (dollars in (None, "")):
        raise OrderError("Enter an amount in dollars or in shares.")
    args = {"symbol": symbol, "side": side, "type": kind, "time_in_force": "gfd", "market_hours": "regular_hours"}
    if kind == "limit":
        if shares in (None, ""):
            raise OrderError("A limit order needs a number of shares, not dollars.")
        qty = _dec(shares, 6, "Shares")
        if qty != qty.to_integral_value():
            raise OrderError("A limit order takes whole shares only.")
        price = _dec(body.get("limit_price"), 4, "The limit price")
        if price >= 1 and price != price.quantize(Decimal("0.01")):
            raise OrderError("At $1 or more, the limit price goes in whole cents.")
        args.update(quantity=str(int(qty)), limit_price=format(price, "f"))
    elif dollars in (None, ""):
        args["quantity"] = format(_dec(shares, 6, "Shares"), "f")
    else:
        args["dollar_amount"] = format(_dec(dollars, 2, "The amount").quantize(Decimal("0.01")), "f")
    return args


def _price(v: Any) -> Optional[Decimal]:
    try:
        d = Decimal(str(v))
    except InvalidOperation:
        return None
    return d if d.is_finite() and d > 0 else None


def estimate(args: Dict[str, str], quote: Any) -> Optional[Decimal]:
    """What the order comes to in dollars, on the high side; None when there is no price to go by."""
    if "dollar_amount" in args:
        return Decimal(args["dollar_amount"])
    if "limit_price" in args and args["side"] == "buy":
        return (Decimal(args["quantity"]) * Decimal(args["limit_price"])).quantize(Decimal("0.01"))
    quote = quote if isinstance(quote, dict) else {}
    seen = [_price(quote.get(k)) for k in ("last_trade_price", "last_non_reg_trade_price",
                                           "ask_price" if args["side"] == "buy" else "bid_price")]
    seen = [p for p in seen + [_price(args.get("limit_price"))] if p]
    if not _price(quote.get("last_trade_price")) or not seen:
        return None
    return (Decimal(args["quantity"]) * max(seen)).quantize(Decimal("0.01"))


def _check(user: Any, value: Optional[Decimal]) -> None:
    s = settings(user)
    if not s["enabled"]:
        raise OrderError("Orders are off. Turn them on first.")
    if value is not None and value > s["cap_usd"]:
        raise OrderError(f"That comes to about ${value:,.2f}, over your ${s['cap_usd']} limit per order. "
                         "Nothing was sent.")


def preview(user: Any, body: Dict[str, Any]) -> Dict[str, Any]:
    """Robinhood's simulation of the order. Places nothing; gives the ticket place() needs."""
    args = order_args(body)
    _check(user, Decimal(args["dollar_amount"]) if "dollar_amount" in args else None)

    async def plan(call):
        args["account_number"] = await _account(call)
        return await call(REVIEW, args)

    data = _talk(user, ("get_accounts", REVIEW), plan)
    for k in ("symbol", "side", "type"):
        if str(data.get(k) or "").lower() != args[k].lower():
            raise OrderError("Robinhood previewed a different order than you asked for, so nothing was kept.")
    value = estimate(args, data.get("quote_data"))
    if value is None:
        raise OrderError(f"Robinhood has no price for {args['symbol']} right now, so Lumi can't check your limit.")
    _check(user, value)
    checks = data.get("order_checks")
    now = time.time()
    t = {"id": uuid.uuid4().hex, "ref_id": str(uuid.uuid4()), "user": rh.user_key(user), "args": args,
         "value": value, "state": "ready", "until": now + TICKET_TTL_S,
         "alerts": checks if isinstance(checks, dict) and checks else None,
         "disclosure": str(data.get("market_data_disclosure") or "")[:600],
         "approval": data.get("customer_approval_required") is True}
    with _lock:
        for k, old in list(_tickets.items()):       # one live ticket per person, and no stale ones
            if (old["user"] == t["user"] and old["state"] != "placing") or now > old["until"] + RETRY_TTL_S:
                del _tickets[k]
        _tickets[t["id"]] = t
    return {"ticket": t["id"], "seconds": TICKET_TTL_S, "order": _shown(args), "estimate_usd": str(value),
            "alerts": t["alerts"], "disclosure": t["disclosure"], "approve_in_app": t["approval"]}


def _shown(args: Dict[str, str]) -> Dict[str, str]:
    return {**args, "account_number": rh.mask(args.get("account_number"))}


def place(user: Any, ticket: str) -> Dict[str, Any]:
    """Send the previewed order, exactly as previewed. Called only by the person's click."""
    with _lock:
        t = _tickets.get(str(ticket or ""))
        if not t or t["user"] != rh.user_key(user):
            raise OrderError("That preview is gone. Preview the order again.")
        if t["state"] == "placing":
            raise OrderError("That order is already being sent.")
        if t["state"] == "placed":
            raise OrderError("That order was already sent.")
        if time.time() > t["until"]:
            raise OrderError("That preview is too old to act on. Preview the order again.")
        _check(user, t["value"])
        again = t["state"] == "failed"
        try:
            _log(user, "retry" if again else "place", ref_id=t["ref_id"], order=_shown(t["args"]),
                 estimate_usd=str(t["value"]))
        except OSError as e:
            raise OrderError(f"Lumi couldn't write its order log ({e.strerror or e}), so nothing was sent.")
        t["state"] = "placing"

    sent = False

    async def plan(call):
        nonlocal sent
        sent = True
        return await call(PLACE, {**t["args"], "ref_id": t["ref_id"]})

    try:
        data = _talk(user, (PLACE,), plan)
    except Exception as e:
        with _lock:
            if sent:
                t["state"], t["until"] = "failed", (t["until"] if again else time.time() + RETRY_TTL_S)
            else:                         # it never left; a retry keeps its ref_id, a first try starts over
                t["state"] = "failed" if again else "ready"
        _log_result(user, "error", ref_id=t["ref_id"], sent=sent, message=str(e)[:300])
        if not sent:
            raise
        raise rh.RobinhoodError(f"{e} The order may or may not have gone through: check it in Robinhood. "
                                "Pressing Try again here can't place it twice.")
    with _lock:
        t["state"] = "placed"
    rh._overview_cache.pop(t["user"], None)
    order = data.get("order") if isinstance(data.get("order"), dict) else None
    approval = data.get("approval") if isinstance(data.get("approval"), dict) else None
    out = {"state": str((order or {}).get("state") or (approval or {}).get("state") or "sent"),
           "order_id": (order or {}).get("id"), "waiting_for_you": bool(
               approval and approval.get("state") == "APPROVAL_STATE_PENDING"),
           "reject_reason": str((order or {}).get("reject_reason") or "")[:300]}
    _log_result(user, "answer", ref_id=t["ref_id"], **out)
    return out


def open_orders(user: Any) -> List[Dict[str, Any]]:
    async def plan(call):
        num = await _account(call)
        return (await call("get_equity_orders", {"account_number": num, "state_group": "open"})).get("orders")

    rows = _talk(user, ("get_accounts", "get_equity_orders"), plan) or []
    keep = ("id", "symbol", "side", "type", "state", "quantity", "cumulative_quantity", "price", "created_at")
    return [{**{k: o.get(k) for k in keep}, "dollars": (o.get("dollar_based_amount") or {}).get("amount")}
            for o in rows if isinstance(o, dict) and o.get("id")][:50]


def cancel(user: Any, order_id: Any) -> Dict[str, Any]:
    """Ask Robinhood to cancel one open order. Works with orders switched off: it only removes risk."""
    if not allowed():
        raise OrderError("Orders are turned off for this Lumi (LUMI_ROBINHOOD_ORDERS=0).")
    order_id = str(order_id or "")
    if not _ORDER_ID.match(order_id):
        raise OrderError("That isn't an order.")
    try:
        _log(user, "cancel", order_id=order_id)
    except OSError as e:
        raise OrderError(f"Lumi couldn't write its order log ({e.strerror or e}), so nothing was sent.")

    async def plan(call):
        num = await _account(call)
        return await call(CANCEL, {"account_number": num, "order_id": order_id})

    ok = _talk(user, ("get_accounts", CANCEL), plan).get("accepted") is True
    _log_result(user, "cancel_answer", order_id=order_id, accepted=ok)
    rh._overview_cache.pop(rh.user_key(user), None)
    return {"accepted": ok}


# ── web routes ──────────────────────────────────────────────────

def register(router, server) -> None:
    """/api/robinhood/orders*: this PC only (also not in the remote allowlist), signed in, CSRF on POST."""
    from aiohttp import web
    from modules.socketIO import _json_error

    async def run(fn, *a):
        return await asyncio.get_running_loop().run_in_executor(None, fn, *a)

    def handler(post, work):
        async def handle(request):
            if not server._is_local(request):
                return _json_error(403, "Robinhood orders work only on the PC that runs Lumi.")
            user = server._current_user(request)
            if not user:
                return _json_error(401, "Not logged in.")
            body: Dict[str, Any] = {}
            if post:
                if not server._origin_ok(request):
                    return _json_error(403, "Bad origin.")
                try:
                    body = await request.json()
                except Exception:
                    body = {}
                body = body if isinstance(body, dict) else {}
                ok, why = server._require_csrf(request, body)
                if not ok:
                    return _json_error(403, why or "Bad CSRF token.")
            try:
                return web.json_response(await run(work, user, body))
            except OrderError as e:
                return _json_error(400, str(e))
            except rh.NotConnected as e:
                return _json_error(409, str(e))
            except rh.RobinhoodError as e:
                return _json_error(502, str(e))
        return handle

    router.add_get("/api/robinhood/orders", handler(False, lambda u, b: settings(u)))
    router.add_get("/api/robinhood/orders/open", handler(False, lambda u, b: {"orders": open_orders(u)}))
    router.add_post("/api/robinhood/orders/settings",
                    handler(True, lambda u, b: save_settings(u, b.get("enabled"), b.get("cap_usd"))))
    router.add_post("/api/robinhood/orders/preview", handler(True, preview))
    router.add_post("/api/robinhood/orders/place", handler(True, lambda u, b: place(u, b.get("ticket"))))
    router.add_post("/api/robinhood/orders/cancel", handler(True, lambda u, b: cancel(u, b.get("order_id"))))
