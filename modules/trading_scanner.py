"""
Preview-only trade signal scanner on top of the read-only Robinhood connection (modules/robinhood.py).

Three parts:

    Engine      read_market() + evaluate(): quotes, 15-minute and daily bars for the watchlist and the
                agentic account's positions; 20-period EMA, session VWAP, 14-period RSI; the entry and
                exit rules with the $25 default / $50 cap sizing and +4% / -2% brackets. Deterministic:
                evaluate() is a pure function of the market snapshot and the rules.
    Adapter     ExecutionAdapter is the hand-off point for every matched row. The only adapter in Lumi
                is PreviewAdapter, which records "PREVIEWED" and order_id null. Lumi's own callers (the
                run_trade_scanner tool, the web page, the scheduler) always use it; another adapter can
                only be passed to scan() from Python code, never from tool arguments or chat.
    Tool        run_trade_scanner, an everyday tool (agent_tools.EVERYDAY_MODULES) for the local model.

Every Robinhood call goes through robinhood._run, whose session lists and calls only read tools, and
this module has no order code.

    Rules       defaults in DEFAULT_RULES; overrides in data/tasks/signals/rules.json
    Last scans  data/tasks/signals/last_<user>.json
    Schedule    weekdays at rules["schedule"] (US/Eastern), for every connected Lumi user
    Island      one live notice per scan ("Signals (preview only)")
    Web         GET/POST /api/robinhood/signals, shown on the Robinhood page
"""

from __future__ import annotations

import json
import math
import os
import re
import threading
from abc import ABC, abstractmethod
from datetime import datetime, timedelta, timezone
from typing import Any, Dict, List, Optional

import constants
from modules import robinhood as rh

DEFAULT_RULES: Dict[str, Any] = {
    "watchlist": ["SPY", "QQQ", "NVDA", "AMD", "MSFT"],
    "default_notional": 25.0,          # unspecified size
    "max_notional": 50.0,              # single-order cap; nothing (rules.json, tool args) can raise it
    "cash_reserve": 5.0,               # cash that must stay after a buy
    "min_buying_power": 10.0,          # below this every buy is skipped
    "max_positions": 3,
    "ema_period": 20,
    "rsi_period": 14,
    "rsi_entry_max": 45.0,             # dip entry: RSI(14) at or below
    "take_profit": 0.04,               # bracket after an entry
    "stop_loss": 0.02,
    "trim_gain": 0.035,                # exit: unrealized gain at or above
    "cut_loss": 0.02,                  # exit: unrealized loss at or below minus this
    "schedule": ["10:00", "15:30"],    # US/Eastern, weekdays
}
HARD_MAX_NOTIONAL = 50.0
PREVIEW_ONLY = "PREVIEW_ONLY"
ACTION_FILTERS = ("all", "buy", "sell")
EASTERN = "America/New_York"
_TICKER = re.compile(r"^[A-Z][A-Z.]{0,5}$")


def base_dir() -> str:
    return os.path.join(constants.WORKSPACE_ROOT, "data", "tasks", "signals")


def rules() -> Dict[str, Any]:
    out = dict(DEFAULT_RULES)
    try:
        with open(os.path.join(base_dir(), "rules.json"), encoding="utf-8") as f:
            data = json.load(f)
        if isinstance(data, dict):
            out.update({k: v for k, v in data.items() if k in DEFAULT_RULES})
    except (OSError, ValueError):
        pass
    out["watchlist"] = clean_tickers(out["watchlist"]) or list(DEFAULT_RULES["watchlist"])
    out["max_notional"] = min(float(out["max_notional"]), HARD_MAX_NOTIONAL)
    out["default_notional"] = min(float(out["default_notional"]), out["max_notional"])
    return out


def clean_tickers(values: Any) -> List[str]:
    """Upper-cased, de-duplicated ticker symbols (at most 20); anything that isn't one is dropped."""
    if isinstance(values, str):
        values = re.split(r"[,\s]+", values)
    out: List[str] = []
    for v in values or []:
        s = str(v).strip().upper().lstrip("$")
        if _TICKER.match(s) and s not in out:
            out.append(s)
    return out[:20]


# ── indicators ──────────────────────────────────────────────────

def ema(values: List[float], period: int) -> Optional[float]:
    """Exponential moving average of the whole series, seeded with the first `period` values' mean."""
    if len(values) < period:
        return None
    k = 2 / (period + 1)
    e = sum(values[:period]) / period
    for v in values[period:]:
        e = v * k + e * (1 - k)
    return e


def rsi(values: List[float], period: int = 14) -> Optional[float]:
    """Wilder's RSI."""
    if len(values) <= period:
        return None
    gains = losses = 0.0
    for a, b in zip(values[:period], values[1:period + 1]):
        d = b - a
        gains += max(d, 0.0)
        losses += max(-d, 0.0)
    ag, al = gains / period, losses / period
    for a, b in zip(values[period:], values[period + 1:]):
        d = b - a
        ag = (ag * (period - 1) + max(d, 0.0)) / period
        al = (al * (period - 1) + max(-d, 0.0)) / period
    if al == 0:
        return 100.0 if ag > 0 else 50.0
    return 100 - 100 / (1 + ag / al)


def vwap(bars: List[Dict[str, Any]]) -> Optional[float]:
    """Volume-weighted average of the typical price ((high + low + close) / 3)."""
    pv = vol = 0.0
    for b in bars:
        v = float(b.get("volume") or 0)
        tp = (float(b["high"]) + float(b["low"]) + float(b["close"])) / 3
        pv += tp * v
        vol += v
    return pv / vol if vol else None


def _bar(raw: Dict[str, Any]) -> Dict[str, Any]:
    return {"t": raw["begins_at"], "open": float(raw["open_price"]), "high": float(raw["high_price"]),
            "low": float(raw["low_price"]), "close": float(raw["close_price"]), "volume": float(raw.get("volume") or 0)}


def to_15m(bars5: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
    """Combine 5-minute bars into 15-minute ones (Robinhood has no 15-minute interval)."""
    out: List[Dict[str, Any]] = []
    for b in bars5:
        t = datetime.fromisoformat(b["t"].replace("Z", "+00:00"))
        key = t.replace(minute=t.minute - t.minute % 15, second=0, microsecond=0).isoformat()
        if out and out[-1]["t"] == key:
            o = out[-1]
            o["high"] = max(o["high"], b["high"])
            o["low"] = min(o["low"], b["low"])
            o["close"] = b["close"]
            o["volume"] += b["volume"]
        else:
            out.append({**b, "t": key})
    return out


def session_bars(bars: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
    """The bars of the latest trading day in the list (for VWAP)."""
    if not bars:
        return []
    day = bars[-1]["t"][:10]
    return [b for b in bars if b["t"][:10] == day]


# ── reading (read tools only) ───────────────────────────────────

def _data(text: str) -> Any:
    try:
        d = json.loads(text)
    except ValueError:
        return {}
    return d.get("data", d) if isinstance(d, dict) else d


def _list(d: Any) -> List[Any]:
    if isinstance(d, list):
        return d
    if isinstance(d, dict):
        for v in d.values():
            if isinstance(v, list):
                return v
    return []


def _num(v: Any) -> Optional[float]:
    try:
        f = float(v)
        return f if math.isfinite(f) else None
    except (TypeError, ValueError):
        return None


def read_market(user: Any, tickers: List[str], include_held: bool = True,
                now: Optional[datetime] = None) -> Dict[str, Any]:
    """One Robinhood session: accounts, the agentic account's portfolio, positions and open orders,
    then quotes and 5-minute + daily bars for `tickers` (plus held symbols when include_held)."""
    now = now or datetime.now(timezone.utc)
    got: Dict[str, Any] = {}

    async def plan(tools, do):
        async def read(name, args):              # whole answers: bar lists outgrow the display cap
            return await do(name, args, None, raw=True)

        names = {t["name"] for t in tools}
        acc = await read("get_accounts", {})
        accounts = _list(_data(acc["text"])) if acc["ok"] else []
        agentic = next((a for a in accounts if isinstance(a, dict) and a.get("agentic_allowed")
                        and not a.get("deactivated")), None)
        got["account"] = agentic
        held: List[Dict[str, Any]] = []
        if agentic:
            num = agentic["account_number"]
            pf = await read("get_portfolio", {"account_number": num})
            got["portfolio"] = _data(pf["text"]) if pf["ok"] else {}
            pos = await read("get_equity_positions", {"account_number": num})
            held = [p for p in _list(_data(pos["text"])) if isinstance(p, dict)] if pos["ok"] else []
            if "get_equity_orders" in names:
                od = await read("get_equity_orders", {"account_number": num, "state_group": "open"})
                got["open_orders"] = [o for o in _list(_data(od["text"])) if isinstance(o, dict)] if od["ok"] else []
        got["positions"] = held
        extra = [p["symbol"] for p in held if p.get("symbol")] if include_held else []
        symbols = list(dict.fromkeys(list(tickers) + extra))
        got["symbols"] = symbols
        if not symbols:
            return
        q = await read("get_equity_quotes", {"symbols": symbols})
        got["quotes"] = {}
        for r in _list(_data(q["text"])) if q["ok"] else []:
            if isinstance(r, dict) and r.get("symbol"):
                got["quotes"][r["symbol"]] = r.get("quote") or r
        start5 = (now - timedelta(days=6)).strftime("%Y-%m-%dT%H:%M:%SZ")
        h5 = await read("get_equity_historicals", {"symbols": symbols, "start_time": start5, "interval": "5minute"})
        hd = await read("get_equity_historicals", {"symbols": symbols, "start_time": (now - timedelta(days=120)).strftime("%Y-%m-%d"),
                                                 "interval": "day"})
        for key, res in (("bars5", h5), ("daily", hd)):
            got[key] = {}
            for r in _list(_data(res["text"])) if res["ok"] else []:
                if isinstance(r, dict) and r.get("symbol"):
                    got[key][r["symbol"]] = [_bar(b) for b in r.get("bars") or []]

    rh._run(user, plan)
    return got


# ── rules (deterministic) ───────────────────────────────────────

def _r2(v: Optional[float]) -> Optional[float]:
    return None if v is None else round(v + 1e-9, 2)


def indicators(bars15: List[Dict[str, Any]], daily: List[Dict[str, Any]], cfg: Dict[str, Any]) -> Dict[str, Any]:
    closes = [b["close"] for b in bars15]
    dcloses = [b["close"] for b in daily]
    return {"ema20_15m": ema(closes, cfg["ema_period"]), "rsi14_15m": rsi(closes, cfg["rsi_period"]),
            "vwap": vwap(session_bars(bars15)), "ema20_daily": ema(dcloses, cfg["ema_period"]),
            "rsi14_daily": rsi(dcloses, cfg["rsi_period"]), "bars_15m": len(bars15), "bars_daily": len(daily)}


def evaluate(market: Dict[str, Any], cfg: Dict[str, Any], intent: str = "scheduled scan",
             now: Optional[datetime] = None, action_filter: str = "all",
             max_notional_usd: Optional[float] = None) -> Dict[str, Any]:
    """The JSON log before any adapter runs: rules that match are status "MATCHED", the rest
    "SKIPPED"; order_id is null everywhere. A pure function of its arguments."""
    now = now or datetime.now(timezone.utc)
    action_filter = action_filter if action_filter in ACTION_FILTERS else "all"
    cap = min(cfg["max_notional"], HARD_MAX_NOTIONAL)
    if max_notional_usd is not None and _num(max_notional_usd) is not None:
        cap = max(0.0, min(cap, float(max_notional_usd)))
    size = min(cfg["default_notional"], cap)
    acct = market.get("account")
    pf = market.get("portfolio") or {}
    bp = _num((pf.get("buying_power") or {}).get("buying_power")) if isinstance(pf.get("buying_power"), dict) \
        else _num(pf.get("buying_power"))
    bp = bp if bp is not None else _num(pf.get("cash")) or 0.0
    held = {p["symbol"]: p for p in market.get("positions") or [] if p.get("symbol")}
    open_syms = {str(o.get("symbol") or "").upper() for o in market.get("open_orders") or []}
    halted = None
    if not acct:
        halted = "No agentic account is connected, so no buy can be previewed."
    elif bp < cfg["min_buying_power"]:
        halted = f"Agentic buying power ${bp:.2f} is under ${cfg['min_buying_power']:.2f}."

    rows: List[Dict[str, Any]] = []
    budget = bp
    slots = cfg["max_positions"] - len(held)
    for sym in market.get("symbols") or []:
        side = "SELL" if sym in held else "BUY"
        if action_filter != "all" and side.lower() != action_filter:
            continue
        q = market.get("quotes", {}).get(sym) or {}
        bid, ask, last = _num(q.get("bid_price")), _num(q.get("ask_price")), _num(q.get("last_trade_price"))
        ind = indicators(to_15m(market.get("bars5", {}).get(sym) or []), market.get("daily", {}).get(sym) or [], cfg)
        e, v, r = ind["ema20_15m"], ind["vwap"], ind["rsi14_15m"]
        facts = (f"last {last}, bid {bid}, ask {ask}, EMA20(15m) {_r2(e)}, VWAP {_r2(v)}, RSI14(15m) "
                 f"{None if r is None else round(r, 1)}, EMA20(day) {_r2(ind['ema20_daily'])}, "
                 f"RSI14(day) {None if ind['rsi14_daily'] is None else round(ind['rsi14_daily'], 1)}")

        if side == "SELL":                                  # exits for what the agentic account holds
            p = held[sym]
            qty, avg = _num(p.get("quantity")) or 0.0, _num(p.get("average_buy_price"))
            gain = (bid - avg) / avg if bid and avg else None
            row = {"ticker": sym, "side": "SELL", "order_type": "LIMIT", "limit_price": _r2(bid),
                   "notional_usd": _r2(qty * bid) if bid else None, "take_profit_target": None,
                   "stop_loss_trigger": None, "order_id": None}
            if gain is None:
                row.update(signal="SKIP", status="SKIPPED", reason=f"No bid or cost basis. {facts}")
            elif gain >= cfg["trim_gain"]:
                row.update(signal="PASS", status="MATCHED",
                           reason=f"Take profit: gain {gain:+.2%} >= +{cfg['trim_gain']:.1%} (avg {avg}). {facts}")
            elif gain <= -cfg["cut_loss"]:
                row.update(signal="PASS", status="MATCHED",
                           reason=f"Cut loss: {gain:+.2%} <= -{cfg['cut_loss']:.1%} (avg {avg}). {facts}")
            else:
                row.update(signal="SKIP", status="SKIPPED", reason=f"Holding: {gain:+.2%} inside the exit bands. {facts}")
            rows.append(row)
            continue

        row = {"ticker": sym, "side": "BUY", "order_type": "LIMIT", "limit_price": None, "notional_usd": None,
               "take_profit_target": None, "stop_loss_trigger": None, "order_id": None}
        dip = last is not None and r is not None and r <= cfg["rsi_entry_max"] and \
            ((e is not None and last <= e) or (v is not None and last <= v))
        if last is None or e is None or r is None:
            row.update(signal="SKIP", status="SKIPPED", reason=f"Not enough data for the indicators. {facts}")
        elif not dip:
            row.update(signal="SKIP", status="SKIPPED",
                       reason=f"No dip entry (needs last <= EMA20 or VWAP and RSI <= {cfg['rsi_entry_max']:g}). {facts}")
        elif sym in open_syms:
            row.update(signal="SKIP", status="SKIPPED", reason=f"Duplicate guard: an open order exists. {facts}")
        else:
            limit = _r2(min(x for x in (bid, e) if x is not None))
            notional = min(size, max(0.0, budget - cfg["cash_reserve"]))
            row.update(limit_price=limit, take_profit_target=_r2(limit * (1 + cfg["take_profit"])),
                       stop_loss_trigger=_r2(limit * (1 - cfg["stop_loss"])))
            if halted:
                row.update(signal="PASS", status="SKIPPED", notional_usd=_r2(size),
                           reason=f"Dip entry matched, but {halted} {facts}")
            elif slots <= 0:
                row.update(signal="PASS", status="SKIPPED", reason=f"Dip entry matched, but {cfg['max_positions']} positions are open. {facts}")
            elif notional < 1:
                row.update(signal="PASS", status="SKIPPED", reason=f"Dip entry matched, but buying power after the ${cfg['cash_reserve']:.2f} reserve (or the size cap) is too low. {facts}")
            else:
                row.update(signal="PASS", status="MATCHED", notional_usd=_r2(notional),
                           reason=f"Dip entry: last {last} <= EMA20/VWAP and RSI {r:.1f} <= {cfg['rsi_entry_max']:g}. {facts}")
                budget -= notional
                slots -= 1
        rows.append(row)

    return {
        "timestamp_utc": now.strftime("%Y-%m-%dT%H:%M:%SZ"),
        "account_verified": f"Robinhood agentic account {rh.mask(acct.get('account_number'))}" if acct else None,
        "raw_user_intent": intent,
        "normalized_execution_plan": {
            "mode": None,                                   # set by the adapter in apply()
            "tickers_evaluated": list(market.get("symbols") or []),
            "action_filter": action_filter,
            "sizing_rule_applied": f"${size:.2f} per buy, ${cap:.2f} cap, ${cfg['cash_reserve']:.2f} cash reserve, "
                                   f"{cfg['max_positions']} positions max",
            "price_rule_applied": "BUY limit = min(bid, EMA20 15m); SELL limit = bid; brackets "
                                  f"+{cfg['take_profit']:.0%} / -{cfg['stop_loss']:.0%}",
        },
        "buying_power_usd": _r2(bp),
        "halted": halted,
        "executions": rows,
    }


# ── execution adapters ──────────────────────────────────────────

class ExecutionAdapter(ABC):
    """What happens to a matched row. handle() gets a copy of the row and returns the fields to
    record on it, at least {"status": str, "order_id": str | None}."""

    mode: str = ""

    @abstractmethod
    def handle(self, row: Dict[str, Any], log: Dict[str, Any]) -> Dict[str, Any]:
        ...


class PreviewAdapter(ExecutionAdapter):
    """Lumi's only adapter: records the match as PREVIEWED and does nothing else."""

    mode = PREVIEW_ONLY

    def handle(self, row: Dict[str, Any], log: Dict[str, Any]) -> Dict[str, Any]:
        return {"status": "PREVIEWED", "order_id": None}


PREVIEW = PreviewAdapter()


def apply(log: Dict[str, Any], adapter: ExecutionAdapter) -> Dict[str, Any]:
    """Hand each MATCHED row to the adapter and record what it returns."""
    if not isinstance(adapter, ExecutionAdapter):
        raise TypeError("adapter must be an ExecutionAdapter")
    log["normalized_execution_plan"]["mode"] = adapter.mode or type(adapter).__name__
    for row in log["executions"]:
        if row.get("status") != "MATCHED":
            continue
        try:
            out = adapter.handle(dict(row), log) or {}
        except Exception as e:                              # one failing row must not lose the rest
            out = {"status": "ERROR", "order_id": None, "error": f"{type(e).__name__}: {e}"}
        row.update({k: out[k] for k in ("status", "order_id", "error") if k in out})
        row.setdefault("order_id", None)
    return log


# ── running, saving, announcing ─────────────────────────────────

def _path(user: Any) -> str:
    return os.path.join(base_dir(), f"last_{rh.user_key(user)}.json")


def last(user: Any) -> Optional[Dict[str, Any]]:
    try:
        with open(_path(user), encoding="utf-8") as f:
            return json.load(f)
    except (OSError, ValueError):
        return None


def scan(user: Any, intent: str = "scan", announce: bool = False, tickers: Optional[List[str]] = None,
         action_filter: str = "all", max_notional_usd: Optional[float] = None,
         adapter: ExecutionAdapter = PREVIEW) -> Dict[str, Any]:
    """Read, evaluate, hand matches to `adapter` (the preview one unless Python code passes
    another), save, and (for the host) post one Island notice."""
    cfg = rules()
    picked = clean_tickers(tickers) if tickers else []
    market = read_market(user, picked or cfg["watchlist"], include_held=action_filter != "buy" and not picked)
    log = apply(evaluate(market, cfg, intent, action_filter=action_filter, max_notional_usd=max_notional_usd), adapter)
    os.makedirs(base_dir(), exist_ok=True)
    tmp = _path(user) + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(log, f, indent=2)
    os.replace(tmp, _path(user))
    if announce:
        _announce(log)
    return log


def summary(log: Dict[str, Any]) -> str:
    hits = [e for e in log.get("executions") or [] if e["status"] == "PREVIEWED"]
    if not hits:
        held_back = [e["ticker"] for e in log.get("executions") or [] if e.get("signal") == "PASS"]
        if held_back:
            return (f"Rules matched {', '.join(held_back)}, but nothing was previewed: "
                    + (log.get("halted") or "the guards held them back (see each reason)."))
        return f"No matches in {len(log.get('executions') or [])} tickers." + (f" {log['halted']}" if log.get("halted") else "")
    return "; ".join(f"{e['side']} {e['ticker']} @ {e['limit_price']}" for e in hits[:4]) + " (preview only)"


def _announce(log: Dict[str, Any]) -> None:
    try:
        from modules import activity_feed
        activity_feed.notify("Signals (preview only)", summary(log), "info", "signals")
    except Exception:
        pass


def due(now_et: datetime, times: List[str], done: set) -> Optional[str]:
    """The schedule slot to run now ("YYYY-MM-DD HH:MM"), or None. Weekdays only, within 10 minutes."""
    if now_et.weekday() >= 5:
        return None
    for hhmm in times:
        try:
            h, m = (int(x) for x in str(hhmm).split(":"))
        except ValueError:
            continue
        slot = now_et.replace(hour=h, minute=m, second=0, microsecond=0)
        key = slot.strftime("%Y-%m-%d %H:%M")
        if key not in done and timedelta(0) <= now_et - slot < timedelta(minutes=10):
            return key
    return None


class Scheduler(threading.Thread):
    """Runs a preview scan on weekdays at rules()["schedule"] (US/Eastern) for each connected user."""

    def __init__(self) -> None:
        super().__init__(name="lumi-signals", daemon=True)
        self._halt = threading.Event()
        self._done: set = set()

    def run(self) -> None:
        from zoneinfo import ZoneInfo
        tz = ZoneInfo(EASTERN)
        while not self._halt.wait(60):
            try:
                key = due(datetime.now(tz), rules()["schedule"], self._done)
                if not key:
                    continue
                self._done.add(key)
                for user in connected_users():
                    try:
                        scan(user, f"scheduled scan {key} ET", announce=True, adapter=PREVIEW)
                    except rh.RobinhoodError as e:
                        print(f"[signals] {user}: {e}")
            except Exception as e:
                print(f"[signals] scheduler error ({type(e).__name__}: {e})")

    def stop(self) -> None:
        self._halt.set()


def connected_users() -> List[str]:
    try:
        names = sorted(os.listdir(rh.cred_dir()))
    except OSError:
        return []
    return [n[5:-5] for n in names if n.startswith("user_") and n.endswith(".json")]


_scheduler: Optional[Scheduler] = None


def install() -> None:
    global _scheduler
    if _scheduler is None:
        _scheduler = Scheduler()
        _scheduler.start()


# ── run_trade_scanner (everyday tool for the local model) ───────

AGENT = "operate"
CONFIRM_TOOLS: frozenset = frozenset()          # reads only; nothing to approve
TASKS = {"run_trade_scanner": "Scanning trade signals (preview only)"}
TOOL_SCHEMAS = [
    {"type": "function", "function": {
        "name": "run_trade_scanner",
        "description": "Scan tickers on the user's read-only Robinhood data for EMA/VWAP/RSI entry and exit "
                       "signals and return a JSON log where every match is PREVIEWED, never ordered.",
        "parameters": {"type": "object", "properties": {
            "tickers": {"type": "array", "items": {"type": "string"},
                        "description": "Symbols like ['NVDA','AMD']; omit for the watchlist plus held positions."},
            "action_filter": {"type": "string", "enum": list(ACTION_FILTERS),
                              "description": "buy = entries only, sell = exits only, all = both."},
            "max_notional_usd": {"type": "number", "minimum": 1, "maximum": HARD_MAX_NOTIONAL,
                                 "description": "Per-buy size cap in USD (default 25, never above 50)."},
            "execution_mode": {"type": "string", "enum": [PREVIEW_ONLY],
                               "description": "Always PREVIEW_ONLY."},
        }, "required": []}}},
]


def available(ctx=None) -> bool:
    return bool(connected_users())


def _tool_user() -> str:
    users = connected_users()
    if not users:
        raise rh.NotConnected("Robinhood isn't connected. Connect it on the Robinhood page first.")
    return "1" if "1" in users else users[0]


def _brief(log: Dict[str, Any]) -> Dict[str, Any]:
    """The log with long reasons kept, for the model (the full log is saved to disk)."""
    return {k: log[k] for k in ("timestamp_utc", "account_verified", "normalized_execution_plan",
                                "buying_power_usd", "halted", "executions")}


async def run_tool(name: str, args: Dict[str, Any], ctx=None) -> str:
    if name != "run_trade_scanner":
        return f"Unknown tool: {name}"
    mode = str(args.get("execution_mode") or PREVIEW_ONLY).strip().upper()
    if mode != PREVIEW_ONLY:
        return ("Error: run_trade_scanner only previews (execution_mode PREVIEW_ONLY). Lumi never places "
                "orders; tell the user to trade in Robinhood themselves.")
    action = str(args.get("action_filter") or "all").strip().lower()
    if action not in ACTION_FILTERS:
        return f"Error: action_filter must be one of {', '.join(ACTION_FILTERS)}."
    cap = args.get("max_notional_usd")
    if cap is not None:
        cap = _num(cap)
        if cap is None or cap < 1:
            return "Error: max_notional_usd must be a number from 1 to 50."
        cap = min(cap, HARD_MAX_NOTIONAL)
    tickers = clean_tickers(args.get("tickers")) if args.get("tickers") else None
    if args.get("tickers") and not tickers:
        return "Error: no valid ticker symbols in tickers."
    import asyncio
    try:
        log = await asyncio.get_running_loop().run_in_executor(
            None, lambda: scan(_tool_user(), "run_trade_scanner from chat", False, tickers, action, cap, PREVIEW))
    except rh.RobinhoodError as e:
        return f"Error: {e}"
    return "Preview only, nothing was ordered. " + summary(log) + "\n" + json.dumps(_brief(log), indent=1)


# ── web routes ──────────────────────────────────────────────────

def register(router, server) -> None:
    """GET /api/robinhood/signals (the last scan), POST (scan now). Logged in; CSRF on POST."""
    import asyncio
    from aiohttp import web
    from modules.socketIO import _json_error

    async def run(fn, *a):
        return await asyncio.get_running_loop().run_in_executor(None, fn, *a)

    async def get_last(request):
        user = server._current_user(request)
        if not user:
            return _json_error(401, "Not logged in.")
        return web.json_response({"log": await run(last, user), "rules": rules()})

    async def post_scan(request):
        user = server._current_user(request)
        if not user:
            return _json_error(401, "Not logged in.")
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
            log = await run(lambda: scan(user, "scan from the Robinhood page", server._is_local(request),
                                         adapter=PREVIEW))
        except rh.NotConnected as e:
            return _json_error(409, str(e))
        except rh.RobinhoodError as e:
            return _json_error(502, str(e))
        return web.json_response({"log": log, "rules": rules()})

    router.add_get("/api/robinhood/signals", get_last)
    router.add_post("/api/robinhood/signals", post_scan)
