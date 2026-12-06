"""Preview-only trade signal scanner (modules/trading_scanner.py). No network: Robinhood is faked."""
import asyncio
import json
import re
from datetime import datetime, timedelta, timezone

import pytest

from modules import robinhood as rh
from modules import trading_scanner as ts

NOW = datetime(2026, 12, 4, 20, 0, tzinfo=timezone.utc)


def bars(closes, start=datetime(2026, 12, 4, 14, 30, tzinfo=timezone.utc), step=5):
    out = []
    for i, c in enumerate(closes):
        t = (start + timedelta(minutes=step * i)).strftime("%Y-%m-%dT%H:%M:%SZ")
        out.append({"begins_at": t, "open_price": str(c), "close_price": str(c), "high_price": str(c + 0.5),
                    "low_price": str(c - 0.5), "volume": 1000, "session": "reg"})
    return out


FALLING = [100 - i * 0.3 for i in range(75)]           # 25 fifteen-minute bars, steadily down
RISING = [100 + i * 0.3 for i in range(75)]


def market(**over):
    m = {"account": {"account_number": "111122227810", "agentic_allowed": True},
         "portfolio": {"buying_power": {"buying_power": "100"}},
         "positions": [], "open_orders": [], "symbols": ["NVDA"],
         "quotes": {"NVDA": {"bid_price": "77.5", "ask_price": "77.7", "last_trade_price": "77.6"}},
         "bars5": {"NVDA": [ts._bar(b) for b in bars(FALLING)]},
         "daily": {"NVDA": [ts._bar(b) for b in bars(FALLING, step=1440)]}}
    m.update(over)
    return m


@pytest.fixture(autouse=True)
def isolated(tmp_path, monkeypatch):
    monkeypatch.setattr(ts, "base_dir", lambda: str(tmp_path / "signals"))
    monkeypatch.setattr(rh, "cred_dir", lambda: str(tmp_path / "creds"))


# ── indicators ──

def test_ema_rsi_vwap():
    assert ts.ema([1, 2, 3], 5) is None
    assert ts.ema([2.0] * 30, 20) == pytest.approx(2.0)
    assert ts.rsi(RISING, 14) == 100.0
    assert ts.rsi(FALLING, 14) == 0.0
    assert ts.rsi([1, 2] * 20, 14) == pytest.approx(50, abs=5)
    b = [{"high": 11, "low": 9, "close": 10, "volume": 1}, {"high": 21, "low": 19, "close": 20, "volume": 3}]
    assert ts.vwap(b) == pytest.approx(17.5)
    assert ts.vwap([]) is None


def test_to_15m_combines_three_5m_bars():
    b15 = ts.to_15m([ts._bar(b) for b in bars([1, 2, 3, 4, 5, 6])])
    assert len(b15) == 2
    assert b15[0]["open"] == 1 and b15[0]["close"] == 3 and b15[0]["high"] == 3.5 and b15[0]["low"] == 0.5
    assert b15[0]["volume"] == 3000


# ── rules ──

def _run(m, **kw):
    return ts.apply(ts.evaluate(m, ts.rules(), "test", NOW, **kw), ts.PREVIEW)


def test_dip_entry_is_previewed_with_sizing_and_brackets():
    log = _run(market())
    row = log["executions"][0]
    assert row["status"] == "PREVIEWED" and row["side"] == "BUY" and row["order_id"] is None
    assert row["notional_usd"] == 25.0
    assert row["take_profit_target"] == round(row["limit_price"] * 1.04, 2)
    assert row["stop_loss_trigger"] == round(row["limit_price"] * 0.98, 2)
    assert log["normalized_execution_plan"]["mode"] == "PREVIEW_ONLY"
    json.dumps(log)


def test_size_cap_never_above_50(monkeypatch, tmp_path):
    (tmp_path / "signals").mkdir()
    (tmp_path / "signals" / "rules.json").write_text(json.dumps({"max_notional": 500, "default_notional": 400}))
    cfg = ts.rules()
    assert cfg["max_notional"] == 50 and cfg["default_notional"] == 50
    row = _run(market(), max_notional_usd=10)["executions"][0]
    assert row["notional_usd"] == 10.0
    row = _run(market(), max_notional_usd=999)["executions"][0]
    assert row["notional_usd"] == 50.0                      # rules.json's 400 default, held at the $50 cap


def test_no_dip_is_skipped():
    m = market(bars5={"NVDA": [ts._bar(b) for b in bars(RISING)]},
               quotes={"NVDA": {"bid_price": "122", "ask_price": "122.2", "last_trade_price": "122.1"}})
    row = _run(m)["executions"][0]
    assert row["status"] == "SKIPPED" and "No dip" in row["reason"]


def test_halt_without_buying_power_or_agentic_account():
    log = _run(market(portfolio={"buying_power": {"buying_power": "3"}}))
    assert log["halted"] and log["executions"][0]["status"] == "SKIPPED"
    log = _run(market(account=None))
    assert "No agentic account" in log["halted"]
    assert all(r["status"] != "PREVIEWED" for r in log["executions"])


def test_duplicate_guard():
    row = _run(market(open_orders=[{"symbol": "NVDA"}]))["executions"][0]
    assert row["status"] == "SKIPPED" and "Duplicate" in row["reason"]


def test_exits_take_profit_and_cut_loss_and_filter():
    held = [{"symbol": "NVDA", "quantity": "0.5", "average_buy_price": "70"}]   # bid 77.5 -> +10.7%
    log = _run(market(positions=held))
    row = log["executions"][0]
    assert row["side"] == "SELL" and row["status"] == "PREVIEWED" and "Take profit" in row["reason"]
    held = [{"symbol": "NVDA", "quantity": "0.5", "average_buy_price": "80"}]   # -3.1%
    assert "Cut loss" in _run(market(positions=held))["executions"][0]["reason"]
    held = [{"symbol": "NVDA", "quantity": "0.5", "average_buy_price": "77"}]   # +0.6%
    assert _run(market(positions=held))["executions"][0]["status"] == "SKIPPED"
    assert _run(market(positions=held), action_filter="buy")["executions"] == []


def test_adapter_interface():
    class Recorder(ts.ExecutionAdapter):
        mode = "TEST"

        def __init__(self):
            self.rows = []

        def handle(self, row, log):
            self.rows.append(row["ticker"])
            return {"status": "HANDED_OFF", "order_id": "x1"}

    rec = Recorder()
    log = ts.apply(ts.evaluate(market(), ts.rules(), "t", NOW), rec)
    assert rec.rows == ["NVDA"] and log["executions"][0]["status"] == "HANDED_OFF"
    assert log["normalized_execution_plan"]["mode"] == "TEST"
    with pytest.raises(TypeError):
        ts.apply(ts.evaluate(market(), ts.rules(), "t", NOW), object())


# ── reading: read tools only ──

def test_read_market_calls_only_read_tools(monkeypatch):
    called = []
    answers = {
        "get_accounts": {"data": {"accounts": [{"account_number": "111122227810", "agentic_allowed": True}]}},
        "get_portfolio": {"data": {"buying_power": {"buying_power": "40"}}},
        "get_equity_positions": {"data": {"positions": []}},
        "get_equity_orders": {"data": {"results": []}},
        "get_equity_quotes": {"data": {"results": [{"symbol": "NVDA", "quote": {"bid_price": "1"}}]}},
        "get_equity_historicals": {"data": {"results": [{"symbol": "NVDA", "bars": bars([1, 2, 3])}]}},
    }

    def fake_run(user, plan):
        async def do(name, args, label=None, raw=False):
            assert raw, name                                # whole answers, not the display-capped text
            called.append(name)
            return {"tool": name, "ok": True, "text": json.dumps(answers[name])}
        asyncio.run(plan([{"name": n} for n in answers], do))
        return [], []

    monkeypatch.setattr(rh, "_run", fake_run)
    m = ts.read_market("1", ["NVDA"], now=NOW)
    assert m["symbols"] == ["NVDA"] and len(m["bars5"]["NVDA"]) == 3
    assert called and all(rh.is_read_tool(n) for n in called)


def test_module_has_no_order_code():
    src = open(ts.__file__, encoding="utf-8").read()
    for word in ("place_order", "submit_order", "create_order", "cancel_order", "order_equity", "post_order",
                 "alpaca", "/orders/"):
        assert word not in src.lower(), word
    calls = re.findall(r"await read\(\s*\"(\w+)\"", src)
    assert len(calls) >= 6 and all(c.startswith("get_") for c in calls)   # every Robinhood call is a get_*


# ── the tool ──

def test_tool_schema_is_compact_and_preview_only():
    from modules import agent_tools
    assert ts in agent_tools.EVERYDAY_MODULES
    s = ts.TOOL_SCHEMAS[0]["function"]
    assert s["name"] == "run_trade_scanner"
    assert s["description"].count(". ") < 2
    p = s["parameters"]["properties"]
    assert set(p) == {"tickers", "action_filter", "max_notional_usd", "execution_mode"}
    assert p["execution_mode"]["enum"] == ["PREVIEW_ONLY"]
    assert p["max_notional_usd"]["maximum"] == 50


def test_tool_refuses_non_preview_and_bad_args(monkeypatch):
    monkeypatch.setattr(ts, "scan", lambda *a, **k: pytest.fail("scan must not run"))
    for args in ({"execution_mode": "LIVE"}, {"execution_mode": "paper"}, {"action_filter": "short"},
                 {"max_notional_usd": 0}, {"tickers": ["!!"]}):
        out = asyncio.run(ts.run_tool("run_trade_scanner", args))
        assert out.startswith("Error"), args


def test_tool_always_uses_preview_adapter(monkeypatch, tmp_path):
    (tmp_path / "creds").mkdir()
    (tmp_path / "creds" / "user_1.json").write_text("{}")
    seen = {}

    def fake_scan(user, intent, announce, tickers, action, cap, adapter):
        seen.update(user=user, tickers=tickers, action=action, cap=cap, adapter=adapter)
        return ts.apply(ts.evaluate(market(), ts.rules(), intent, NOW), adapter)

    monkeypatch.setattr(ts, "scan", fake_scan)
    out = asyncio.run(ts.run_tool("run_trade_scanner", {"tickers": ["nvda", "$amd"], "action_filter": "BUY",
                                                         "max_notional_usd": 80, "execution_mode": "PREVIEW_ONLY"}))
    assert out.startswith("Preview only") and "PREVIEWED" in out
    assert seen == {"user": "1", "tickers": ["NVDA", "AMD"], "action": "buy", "cap": 50.0, "adapter": ts.PREVIEW}


def test_tool_needs_a_connection():
    assert not ts.available()
    out = asyncio.run(ts.run_tool("run_trade_scanner", {}))
    assert out.startswith("Error") and "Robinhood" in out


# ── schedule ──

def test_due_weekdays_within_ten_minutes():
    fri = datetime(2026, 12, 4, 10, 3)
    assert ts.due(fri, ["10:00", "15:30"], set()) == "2026-12-04 10:00"
    assert ts.due(fri, ["10:00"], {"2026-12-04 10:00"}) is None
    assert ts.due(fri.replace(minute=15), ["10:00"], set()) is None
    assert ts.due(datetime(2026, 12, 5, 10, 3), ["10:00"], set()) is None      # Saturday
    assert ts.due(fri, ["bad"], set()) is None
