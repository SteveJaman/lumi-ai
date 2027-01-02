"""Several Gmail accounts at once: token files, the merged inbox, change pings, routes and the Island.
No network: sign-ins are faked by replacing GoogleAccount.finish, and every mailbox is a fake."""

import asyncio
import json
import types

import pytest
from aiohttp import web
from aiohttp.test_utils import TestClient, TestServer

import modules.workspace_hub as wh
from modules import island_bridge
from modules.workspace_hub import GOOGLE_SCOPES, ProviderError, WorkspaceHub
from modules.workspace_routes import register

MAIL_SCOPES = [s for s in GOOGLE_SCOPES if "calendar" not in s]


def token(folder, name, email):
    folder.mkdir(exist_ok=True)
    (folder / name).write_text(json.dumps({"refresh_token": "fake", "email": email, "granted": GOOGLE_SCOPES}))


class Mail:
    def __init__(self, provider):
        self.id, self.subject, self.read = provider, "Hello", []

    def connected(self):
        return True

    def list_recent(self, limit):
        ts = 2.0 if self.id == "gmail2" else 1.0
        return [{"id": f"{self.id}-m", "thread_id": f"{self.id}-m", "provider": self.id, "from": "Ann", "from_name": "Ann",
                 "from_addr": "ann@example.org", "to": "", "subject": self.subject, "snippet": "", "date": "",
                 "ts": ts, "unread": True, "count": 1}]

    def get_message(self, mid):
        return {"id": mid, "provider": self.id, "subject": self.subject,
                "messages": [{"from": "Ann", "date": "", "body": "<b>text</b>"}]}

    def set_read(self, mid, read):
        self.read.append(mid)


@pytest.fixture
def hub(tmp_path):
    cred = tmp_path / "cred"
    token(cred, "google_token.json", "sam@example.org")
    token(cred, "google_token_2.json", "sam.work@example.org")
    h = WorkspaceHub(cred_dir=str(cred), cache_path=str(tmp_path / "cache.json"))
    h._providers = {"gmail": Mail("gmail"), "gmail2": Mail("gmail2")}
    yield h
    h.shutdown()


def test_inboxes_are_merged_filtered_and_counted_per_account(hub):
    res = hub.get_mail("all")
    assert [m["provider"] for m in res["messages"]] == ["gmail2", "gmail"]
    assert [(a["id"], a["label"], a["unread"]) for a in res["accounts"]] == [
        ("gmail", "sam@example.org", 1), ("gmail2", "sam.work@example.org", 1)]
    assert [m["provider"] for m in hub.get_mail("gmail2")["messages"]] == ["gmail2"]
    assert hub.get_compressed_snapshot()["unread_count"] == 2
    assert "gmail2 | gmail2-m" in hub.call_tool("list_emails", {"account": "gmail2"})
    assert hub.preview_for("send_email", {"account": "gmail2"})["account"] == "gmail2 (sam.work@example.org)"
    with pytest.raises(ValueError):
        hub.get_mail("gmail9")


def test_change_ping_fires_only_when_an_inbox_changed_and_carries_nothing(hub):
    pings = []
    hub.add_mail_listener(lambda *a: pings.append(a))
    hub.refresh_mail()
    assert pings == [(), ()]
    hub.refresh_mail()
    assert len(pings) == 2
    hub._providers["gmail2"].subject = "New one"
    hub.refresh_mail()
    assert len(pings) == 3


def sign_in(monkeypatch, hub, email, granted=MAIL_SCOPES):
    def finish(self, state, code):
        self._pending.pop(state, None)
        with open(self.token_path, "w", encoding="utf-8") as f:
            json.dump({"refresh_token": "fake", "email": email, "granted": granted}, f)
        return {"email": email, "granted": granted}
    monkeypatch.setattr(wh.GoogleAccount, "finish", finish)
    hub._adder._pending["s"] = (None, 0)
    return hub.finish_google("s", "c")


def test_each_added_account_gets_its_own_token_file(hub, tmp_path, monkeypatch):
    cred = tmp_path / "cred"
    first = (cred / "google_token.json").read_text()
    sign_in(monkeypatch, hub, "third@example.org")
    assert sorted(p.name for p in cred.iterdir()) == ["google_token.json", "google_token_2.json", "google_token_3.json"]
    sign_in(monkeypatch, hub, "THIRD@example.org")                       # signing in again reuses its file
    assert len(list(cred.iterdir())) == 3
    with pytest.raises(ProviderError, match="already connected"):
        sign_in(monkeypatch, hub, "sam@example.org")
    with pytest.raises(ProviderError, match="didn't allow Gmail"):
        sign_in(monkeypatch, hub, "fourth@example.org", granted=["openid"])
    assert len(list(cred.iterdir())) == 3 and (cred / "google_token.json").read_text() == first


def test_added_accounts_ask_for_the_same_permissions_and_let_you_pick_the_account(hub):
    assert hub._adder.scopes == GOOGLE_SCOPES and "select_account" in hub._adder.prompt


def test_removing_one_account_leaves_the_others(hub, tmp_path, monkeypatch):
    revoked = []
    monkeypatch.setattr(wh.requests, "post", lambda url, **kw: revoked.append(url))
    hub._providers = {}
    hub._store("mail:gmail2", [{"id": "x", "unread": True}])
    hub.remove_account("gmail2")
    assert revoked == ["https://oauth2.googleapis.com/revoke"]
    assert [p.name for p in (tmp_path / "cred").iterdir()] == ["google_token.json"]
    assert "mail:gmail2" not in hub._cache
    with pytest.raises(ValueError):
        hub.remove_account("gmail")                                       # the first one has its own Disconnect


def test_add_and_remove_routes_need_csrf(hub):
    class Server:
        signals = types.SimpleNamespace(workspace_hub=hub)
        def _origin_ok(self, request): return True
        def _current_user(self, request): return {"id": 1}
        def _require_csrf(self, request, body):
            return (True, None) if request.headers.get("X-CSRF-Token") == "t" else (False, "Missing CSRF token.")

    app = web.Application()
    register(app.router, Server())

    async def go():
        async with TestClient(TestServer(app)) as c:
            for path in ("/api/workspace/google/accounts", "/api/workspace/google/accounts/gmail2/remove"):
                assert (await c.post(path, json={})).status == 403
            r = await c.post("/api/workspace/google/accounts/gmail7/remove", json={}, headers={"X-CSRF-Token": "t"})
            assert r.status == 400
    asyncio.run(go())


def test_island_reads_mail_on_this_pc_only(hub):
    handlers, sent, pushed = {}, [], []

    class Server:
        _clients, _remote_clients = {"pc", "tablet"}, {"tablet"}
        def register_handler(self, kind, fn): handlers[kind] = fn
        def broadcast_threadsafe(self, payload): pushed.append(payload)
        async def send(self, ws, payload): sent.append(payload)

    signals = types.SimpleNamespace(workspace_hub=hub, history=[])
    island_bridge.install(signals, server=Server(), info=types.SimpleNamespace(add_listener=lambda fn: None))

    async def go():
        await handlers["get_mail"]("pc", {"id": 1})
        await handlers["get_mail_message"]("pc", {"id": 2, "provider": "gmail2", "mid": "gmail2-m"})
        await handlers["mark_mail_read"]("pc", {"id": 3, "provider": "gmail2", "mid": "gmail2-m"})
        for kind in ("get_mail", "get_mail_message", "mark_mail_read"):
            await handlers[kind]("tablet", {"id": 4, "provider": "gmail", "mid": "gmail-m"})
    asyncio.run(go())
    assert [m["provider"] for m in sent[0]["messages"]] == ["gmail2", "gmail"]
    assert sent[1]["message"]["subject"] == "Hello" and hub._providers["gmail2"].read == ["gmail2-m"]
    assert all(p["code"] == "remote" and "messages" not in p and "message" not in p for p in sent[3:])
    assert {"type": "mail_changed"} in pushed and hub._providers["gmail"].read == []
