"""Robinhood, read only (modules/robinhood.py). No network: Robinhood's endpoints are faked."""
import json
import time
from urllib.parse import parse_qs, urlparse

import pytest

from modules import robinhood as rh


class Resp:
    def __init__(self, data, status=200):
        self._data, self.status_code = data, status

    def json(self):
        return self._data


class FakeHttp:
    def __init__(self, meta=None):
        self.posts = []
        self.meta = meta or {**rh.FALLBACK_META}

    def get(self, url, timeout=None):
        if "oauth-protected-resource" in url:
            return Resp({"authorization_servers": [rh.MCP_URL]})
        return Resp(self.meta)

    def post(self, url, timeout=None, json=None, data=None, headers=None):
        self.posts.append((url, json or data))
        if url == self.meta["registration_endpoint"]:
            return Resp({"client_id": "cid-1"})
        return Resp({"access_token": "at", "refresh_token": "rt", "expires_in": 3600})


@pytest.fixture(autouse=True)
def isolated(tmp_path, monkeypatch):
    monkeypatch.setattr(rh, "cred_dir", lambda: str(tmp_path))
    monkeypatch.setattr(rh, "_meta_cache", None)
    monkeypatch.setattr(rh, "_pending", {})
    monkeypatch.setattr(rh, "_overview_cache", {})


def test_only_read_tools_are_allowed():
    for name in ("get_positions", "list_accounts", "get_portfolio", "list_orders", "get_quote"):
        assert rh.is_read_tool(name), name
    for name in ("place_order", "get_order_and_cancel", "list_and_sell", "transfer_get", "get_buy_preview",
                 "cancel_order", "withdraw_list", "get_deposit"):
        assert not rh.is_read_tool(name), name
    assert not rh.is_read_tool("get_positions", {"readOnlyHint": False})


def test_call_refuses_trading_before_connecting(monkeypatch):
    monkeypatch.setattr(rh, "_run", lambda *a: pytest.fail("must not reach Robinhood"))
    with pytest.raises(rh.RobinhoodError, match="only reads"):
        rh.call("u1", "place_order", {"symbol": "AAPL"})


def test_session_drops_write_tools_and_refuses_unlisted():
    import asyncio
    s = rh._Session("tok")
    s.era = "legacy"
    kept = s._filter_tools([{"name": "get_positions"}, {"name": "place_order"}, {"name": "cancel_order"}])
    assert [t["name"] for t in kept] == ["get_positions"]
    s.tools = kept
    with pytest.raises(rh.mcp_client.MCPError):
        asyncio.run(s.call_tool("place_order", {}))
    assert s._headers({"method": "tools/list"}, None)["Authorization"] == "Bearer tok"


def test_sign_in_uses_pkce_and_is_per_user():
    http = FakeHttp()
    url = rh.begin({"user_id": 7}, "http://127.0.0.1:8080/api/robinhood/callback", http)
    assert url.startswith("https://robinhood.com/oauth?")
    q = parse_qs(urlparse(url).query)
    assert q["code_challenge_method"] == ["S256"] and q["client_id"] == ["cid-1"]
    assert q["resource"] == [rh.MCP_URL]
    state = q["state"][0]
    with pytest.raises(rh.RobinhoodError, match="different Lumi user"):
        rh.finish({"user_id": 8}, state, "code", http=http)
    url = rh.begin({"user_id": 7}, "http://127.0.0.1:8080/api/robinhood/callback", http)
    state = parse_qs(urlparse(url).query)["state"][0]
    assert rh.finish({"user_id": 7}, state, "code", http=http)["connected"] is True
    assert rh.status({"user_id": 8})["connected"] is False
    token_form = http.posts[-1][1]
    assert token_form["grant_type"] == "authorization_code" and token_form["code_verifier"]
    with pytest.raises(rh.RobinhoodError, match="expired"):
        rh.finish({"user_id": 7}, state, "code", http=http)          # a state works once
    assert rh.disconnect({"user_id": 7})["connected"] is False


def test_foreign_endpoints_are_refused():
    http = FakeHttp({**rh.FALLBACK_META, "token_endpoint": "https://evil.example/token"})
    with pytest.raises(rh.RobinhoodError, match="unexpected address"):
        rh.metadata(http)


def test_expired_token_is_refreshed(monkeypatch):
    rh._write("user_u1.json", {"access_token": "old", "refresh_token": "rt", "expires_at": time.time() - 5,
                               "client_id": "cid-1"})
    http = FakeHttp()
    monkeypatch.setattr(rh, "requests", http)
    monkeypatch.setattr(rh, "_token_request", lambda form, h=None: {
        "access_token": "new", "refresh_token": None, "expires_at": time.time() + 3600})
    assert rh.access_token("u1") == "new"
    assert rh._token("u1")["refresh_token"] == "rt"
    with pytest.raises(rh.NotConnected):
        rh.access_token("nobody")


def test_mark_alerts_read_is_not_a_read():
    assert not rh.is_read_tool("mark_alerts_read")
    assert not rh.is_read_tool("dismiss_alert_get")


ACCOUNTS = json.dumps({"data": {"accounts": [
    {"account_number": "111122223333", "rhs_account_number": "111122223333", "brokerage_account_type": "individual",
     "is_default": False, "agentic_allowed": True, "nickname": "MCP", "state": "active"},
    {"account_number": "999988887777", "rhs_account_number": "999988887777", "brokerage_account_type": "individual",
     "is_default": True, "state": "active"},
    {"account_number": "555500001111", "deactivated": True, "state": "deactivated"}]}})


def test_overview_reads_accounts_then_each_accounts_positions(monkeypatch):
    import asyncio
    calls = []

    def fake_run(user, plan):
        ts = [{"name": "get_accounts", "inputSchema": {}},
              {"name": "get_portfolio", "inputSchema": {"required": ["account_number"]}},
              {"name": "get_crypto_positions", "inputSchema": {"required": ["rhs_account_number"]}},
              {"name": "get_bank_accounts", "inputSchema": {}},
              {"name": "get_popular_watchlists", "inputSchema": {}},
              {"name": "get_quote", "inputSchema": {"required": ["symbol"], "properties": {"symbol": {}}}}]
        out = []

        async def do(name, args=None, label=None):
            calls.append((name, args))
            row = {"tool": name, "label": label or name, "ok": True, "text": ACCOUNTS if name == "get_accounts" else "{}"}
            out.append(row)
            return row

        asyncio.run(plan(ts, do))
        return ts, out

    monkeypatch.setattr(rh, "_run", fake_run)
    data = rh.overview("u1")
    assert calls == [("get_accounts", {}),
                     ("get_portfolio", {"account_number": "999988887777"}),
                     ("get_crypto_positions", {"rhs_account_number": "999988887777"}),
                     ("get_portfolio", {"account_number": "111122223333"}),
                     ("get_crypto_positions", {"rhs_account_number": "111122223333"}),
                     ("get_bank_accounts", {})]
    assert [a["label"] for a in data["accounts"]] == ["individual ••••7777", "MCP ••••3333"]
    assert data["sections"][1]["label"] == "Portfolio · individual ••••7777"
