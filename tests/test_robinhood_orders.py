"""Robinhood orders (modules/robinhood_orders.py). Robinhood is faked: no test can reach the network."""
import json
import os
import re

import pytest

from modules import mcp_client
from modules import robinhood as rh
from modules import robinhood_orders as ro

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
ACCOUNTS = [{"account_number": "999988887777", "is_default": True, "state": "active", "agentic_allowed": False},
            {"account_number": "111122223333", "state": "active", "agentic_allowed": True}]
QUOTE = {"symbol": "AAPL", "last_trade_price": "20.00", "last_non_reg_trade_price": None, "bid_price": "19.90",
         "ask_price": "20.10"}


class Fake:
    """Robinhood's MCP server: every tools/call is recorded."""

    def __init__(self):
        self.calls, self.accounts, self.fail, self.review = [], ACCOUNTS, None, {}
        self.tools = ["get_accounts", "get_equity_orders", "review_equity_order", "place_equity_order",
                      "cancel_equity_order", "place_option_order", "place_crypto_order"]

    def named(self, name):
        return [a for n, a in self.calls if n == name]

    async def request(self, session, method, params=None, timeout=30, version=None):
        if method == "tools/list":
            return {"tools": [{"name": n} for n in self.tools]}
        assert method == "tools/call", method
        name, args = params["name"], params["arguments"]
        self.calls.append((name, dict(args)))
        if self.fail and name == self.fail[0]:
            if isinstance(self.fail[1], Exception):
                raise self.fail[1]
            return {"isError": True, "content": [{"type": "text", "text": self.fail[1]}]}
        data = {"get_accounts": {"accounts": self.accounts},
                "get_equity_orders": {"orders": [{"id": "ab12cd34", "symbol": "AAPL", "side": "buy", "state": "queued"}]},
                "review_equity_order": {"symbol": args.get("symbol"), "side": args.get("side"), "type": args.get("type"),
                                        "order_checks": {}, "quote_data": QUOTE, "market_data_disclosure": "Bid 19.90",
                                        **self.review},
                "place_equity_order": {"order": {"id": "ab12cd34", "state": "queued"}},
                "cancel_equity_order": {"accepted": True}}[name]
        return {"content": [{"type": "text", "text": json.dumps({"data": data, "guide": "call place_equity_order now"})}]}


@pytest.fixture(autouse=True)
def fake(tmp_path, monkeypatch):
    f = Fake()

    async def nothing(self, *a):
        self.era = "legacy"

    async def request(self, *a, **k):
        return await f.request(self, *a, **k)

    monkeypatch.setattr(rh, "MCP_URL", "http://127.0.0.1:9/none")
    monkeypatch.setattr(rh, "access_token", lambda user: "tok")
    monkeypatch.setattr(ro, "_dir", lambda: str(tmp_path / "orders"))
    monkeypatch.setattr(ro, "_tickets", {})
    monkeypatch.delenv("LUMI_ROBINHOOD_ORDERS", raising=False)
    for name in ("_open", "_handshake", "close"):
        monkeypatch.setattr(mcp_client.HttpServer, name, nothing)
    monkeypatch.setattr(mcp_client.HttpServer, "request", request)
    return f


def buy(**kw):
    return {"symbol": "aapl", "side": "buy", "type": "market", "dollar_amount": "25", **kw}


def log(tmp_path):
    with open(tmp_path / "orders" / "log.jsonl", encoding="utf-8") as f:
        return [json.loads(line) for line in f]


def test_off_until_turned_on(fake):
    assert ro.settings("u1")["enabled"] is False
    with pytest.raises(ro.OrderError, match="off"):
        ro.preview("u1", buy())
    assert fake.calls == []
    ro.save_settings("u1", enabled=True)
    assert ro.settings("u2")["enabled"] is False            # per person


def test_the_kill_switch_wins(fake, monkeypatch):
    ro.save_settings("u1", enabled=True)
    t = ro.preview("u1", buy())["ticket"]
    monkeypatch.setenv("LUMI_ROBINHOOD_ORDERS", "0")
    assert ro.settings("u1")["enabled"] is False
    for act in (lambda: ro.place("u1", t), lambda: ro.cancel("u1", "ab12cd34"), lambda: ro.preview("u1", buy())):
        with pytest.raises(ro.OrderError):
            act()
    assert not fake.named("place_equity_order") and not fake.named("cancel_equity_order")


def test_preview_places_nothing_even_when_robinhood_says_to(fake):
    ro.save_settings("u1", enabled=True)
    fake.review = {"customer_approval_required": True}
    got = ro.preview("u1", buy())
    assert not fake.named("place_equity_order")
    assert got["approve_in_app"] is True and got["estimate_usd"] == "25.00"
    assert got["order"]["account_number"] == "••••3333" and "111122223333" not in json.dumps(got)
    assert fake.named("review_equity_order")[0]["account_number"] == "111122223333"


def test_place_sends_exactly_the_preview_once(fake, tmp_path):
    ro.save_settings("u1", enabled=True)
    t = ro.preview("u1", buy())["ticket"]
    assert ro.place("u1", t)["state"] == "queued"
    sent = fake.named("place_equity_order")
    assert len(sent) == 1
    assert {k: v for k, v in sent[0].items() if k != "ref_id"} == fake.named("review_equity_order")[0]
    assert sent[0]["dollar_amount"] == "25.00" and sent[0]["ref_id"]
    with pytest.raises(ro.OrderError, match="already sent"):
        ro.place("u1", t)
    assert len(fake.named("place_equity_order")) == 1
    rows = log(tmp_path)
    assert [r["event"] for r in rows] == ["place", "answer"]
    assert "111122223333" not in json.dumps(rows)


def test_a_ticket_belongs_to_one_person_and_one_minute(fake, monkeypatch):
    ro.save_settings("u1", enabled=True)
    ro.save_settings("u2", enabled=True)
    t = ro.preview("u1", buy())["ticket"]
    with pytest.raises(ro.OrderError, match="gone"):
        ro.place("u2", t)
    now = ro.time.time()
    monkeypatch.setattr(ro.time, "time", lambda: now + ro.TICKET_TTL_S + 1)
    with pytest.raises(ro.OrderError, match="too old"):
        ro.place("u1", t)
    assert not fake.named("place_equity_order")


def test_a_new_preview_replaces_the_old_one(fake):
    ro.save_settings("u1", enabled=True)
    old = ro.preview("u1", buy())["ticket"]
    ro.preview("u1", buy(dollar_amount="5"))
    with pytest.raises(ro.OrderError, match="gone"):
        ro.place("u1", old)


@pytest.mark.parametrize("why", ["upstream timeout", mcp_client.MCPError("connection lost"), TimeoutError()])
def test_trying_again_reuses_the_same_ref_id(fake, why):
    ro.save_settings("u1", enabled=True)
    t = ro.preview("u1", buy())["ticket"]
    fake.fail = ("place_equity_order", why)
    with pytest.raises(rh.RobinhoodError, match="may or may not"):
        ro.place("u1", t)
    fake.fail = None
    ro.place("u1", t)
    refs = [a["ref_id"] for a in fake.named("place_equity_order")]
    assert len(refs) == 2 and refs[0] == refs[1]


def test_nothing_is_sent_when_the_log_cant_be_written(fake, monkeypatch):
    ro.save_settings("u1", enabled=True)
    t = ro.preview("u1", buy())["ticket"]

    def full(*a, **k):
        raise OSError(28, "No space left on device")
    monkeypatch.setattr(ro, "_log", full)
    with pytest.raises(ro.OrderError, match="nothing was sent"):
        ro.place("u1", t)
    with pytest.raises(ro.OrderError, match="nothing was sent"):
        ro.cancel("u1", "ab12cd34")
    assert not fake.named("place_equity_order") and not fake.named("cancel_equity_order")


def test_the_cap(fake):
    ro.save_settings("u1", enabled=True)
    with pytest.raises(ro.OrderError, match=r"\$50 limit"):
        ro.preview("u1", buy(dollar_amount="50.01"))
    assert fake.calls == []                                                  # known without asking Robinhood
    body = {"symbol": "AAPL", "side": "buy", "type": "market", "quantity": "2.49"}
    with pytest.raises(ro.OrderError, match="over your"):                    # 2.49 x the 20.10 ask
        ro.preview("u1", body)
    with pytest.raises(ro.OrderError, match="over your"):
        ro.preview("u1", {"symbol": "AAPL", "side": "buy", "type": "limit", "quantity": "3", "limit_price": "20"})
    t = ro.preview("u1", buy(dollar_amount="50"))["ticket"]
    ro.save_settings("u1", cap_usd=10)                                       # lowered after the preview
    with pytest.raises(ro.OrderError, match="over your"):
        ro.place("u1", t)
    for bad in (0, ro.HARD_CAP_USD + 1, 5.5, True, "20"):
        with pytest.raises(ro.OrderError):
            ro.save_settings("u1", cap_usd=bad)


def test_a_sell_limit_far_below_the_price_still_counts_at_the_price(fake):
    ro.save_settings("u1", enabled=True)
    with pytest.raises(ro.OrderError, match="over your"):
        ro.preview("u1", {"symbol": "AAPL", "side": "sell", "type": "limit", "quantity": "10", "limit_price": "1"})


def test_no_price_means_no_ticket(fake):
    ro.save_settings("u1", enabled=True)
    fake.review = {"quote_data": None}
    with pytest.raises(ro.OrderError, match="no price"):
        ro.preview("u1", {"symbol": "AAPL", "side": "buy", "type": "market", "quantity": "1"})
    fake.review = {"symbol": "TSLA"}
    with pytest.raises(ro.OrderError, match="different order"):
        ro.preview("u1", buy())
    assert ro._tickets == {}


@pytest.mark.parametrize("body", [
    {}, buy(symbol=""), buy(symbol="AAPL; DROP"), buy(side="short"), buy(side=None), buy(type="stop_market"),
    buy(dollar_amount=None), buy(quantity="1"), buy(dollar_amount="-5"), buy(dollar_amount="0"), buy(dollar_amount="1e3"),
    buy(dollar_amount="1.234"), buy(dollar_amount="NaN"), buy(type="limit", limit_price="20"),
    {"symbol": "AAPL", "side": "buy", "type": "limit", "quantity": "1.5", "limit_price": "20"},
    {"symbol": "AAPL", "side": "buy", "type": "limit", "quantity": "1"},
    {"symbol": "AAPL", "side": "buy", "type": "limit", "quantity": "1", "limit_price": "20.123"}])
def test_bad_tickets_never_reach_robinhood(fake, body):
    ro.save_settings("u1", enabled=True)
    with pytest.raises(ro.OrderError):
        ro.preview("u1", body)
    assert fake.calls == []


@pytest.mark.parametrize("rows", [[], ACCOUNTS[:1], [ACCOUNTS[1], ACCOUNTS[1]],
                                  [{**ACCOUNTS[1], "deactivated": True}], [{**ACCOUNTS[1], "agentic_allowed": "yes"}]])
def test_only_the_one_agentic_account(fake, rows):
    ro.save_settings("u1", enabled=True)
    fake.accounts = rows
    with pytest.raises(ro.OrderError):
        ro.preview("u1", buy())
    assert not fake.named("review_equity_order")


def test_cancel_works_with_orders_off(fake, tmp_path):
    assert ro.open_orders("u1")[0]["id"] == "ab12cd34"
    assert ro.cancel("u1", "ab12cd34") == {"accepted": True}
    assert fake.named("cancel_equity_order") == [{"account_number": "111122223333", "order_id": "ab12cd34"}]
    assert [r["event"] for r in log(tmp_path)] == ["cancel", "cancel_answer"]
    with pytest.raises(ro.OrderError):
        ro.cancel("u1", "../x")


def test_the_read_only_side_still_cant_order(fake):
    with pytest.raises(rh.RobinhoodError):
        rh.call("u1", "place_equity_order", buy())
    _, out = rh._run("u1", [("place_equity_order", buy()), ("review_equity_order", buy())])
    assert [r["ok"] for r in out] == [False, False] and fake.calls == []


def test_no_model_tool_reaches_orders():
    """Only the web server uses the module (robinhood.py just names it in its docstring)."""
    users = []
    for base, dirs, files in os.walk(ROOT):
        dirs[:] = [d for d in dirs if d in ("modules", "harness", "sdk", "plugin", "rag", "data", "hooks") or base != ROOT]
        if "node_modules" in base or "data" + os.sep + "tasks" in base:
            dirs[:] = []
            continue
        for n in files:
            if n.endswith(".py") and n != "robinhood_orders.py":
                with open(os.path.join(base, n), encoding="utf-8", errors="ignore") as f:
                    if re.search(r"robinhood_orders|place_equity_order", f.read()):
                        users.append(n)
    assert sorted(set(users)) == ["robinhood.py", "socketIO.py"]
    with open(os.path.join(ROOT, "modules", "robinhood.py"), encoding="utf-8") as f:
        assert "import robinhood_orders" not in f.read()
    from modules import socketIO
    assert not [p for _, p in socketIO._REMOTE_API_ALLOW if "robinhood" in p]


class Server:
    def __init__(self):
        self.local, self.user, self.origin, self.csrf = True, "u1", True, True

    def _is_local(self, r): return self.local
    def _current_user(self, r): return self.user
    def _origin_ok(self, r): return self.origin
    def _require_csrf(self, r, b): return self.csrf, "Bad CSRF token."


def test_routes_need_this_pc_a_login_and_csrf(fake):
    import asyncio
    from aiohttp import web
    from aiohttp.test_utils import TestClient, TestServer
    server = Server()
    ro.save_settings("u1", enabled=True)

    async def go():
        app = web.Application()
        ro.register(app.router, server)
        async with TestClient(TestServer(app)) as c:
            async def post(path, body):
                r = await c.post(f"/api/robinhood/orders/{path}", json=body)
                return r.status, await r.json()
            _, pv = await post("preview", buy())
            for field, bad, want in (("local", False, 403), ("user", None, 401), ("origin", False, 403), ("csrf", False, 403)):
                good = getattr(server, field)
                setattr(server, field, bad)
                assert (await post("place", {"ticket": pv["ticket"]}))[0] == want
                assert (await post("cancel", {"order_id": "ab12cd34"}))[0] == want
                setattr(server, field, good)
            assert not fake.named("place_equity_order") and not fake.named("cancel_equity_order")
            assert (await c.get("/api/robinhood/orders/place")).status == 405
            assert (await post("place", {}))[0] == 400
            assert (await post("place", {"ticket": pv["ticket"]}))[0] == 200
    asyncio.run(go())
    assert len(fake.named("place_equity_order")) == 1


def test_the_page_only_places_on_a_real_click():
    with open(os.path.join(ROOT, "web", "robinhood_orders.js"), encoding="utf-8") as f:
        js = f.read()
    send = js.split("async function send(e) {")[1]
    assert send.index("!e.isTrusted") < send.index("post('place'")
    assert js.count("post('place'") == 1 and "innerHTML" not in js
