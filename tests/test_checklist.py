"""The checklist: today's events and Google tasks from every account, ticking them, routes and the Island.
No network: calendars and task lists are fakes, and the Tasks client is a recording stub."""

import asyncio
import json
import re
import types
from datetime import date
from pathlib import Path

import pytest
from aiohttp import web
from aiohttp.test_utils import TestClient, TestServer

from modules import island_bridge
from modules.workspace_hub import GoogleAccount, GoogleTasks, ProviderError, WorkspaceHub
from modules.workspace_routes import register


class Calendar:
    def connected(self):
        return True

    def list_range(self, start, end):
        return [{"id": "ev1", "title": "Standup", "start": f"{start}T09:00:00", "all_day": False}]


class Tasks:
    def __init__(self, title="Buy milk", allowed=True):
        self.title, self.allowed, self.done, self.fails = title, allowed, False, False

    def connected(self):
        return self.allowed

    def needs_reconnect(self):
        return not self.allowed

    def list_tasks(self):
        return [{"list": "L", "id": "t1", "title": self.title, "done": self.done}]

    def set_done(self, list_id, task_id, done):
        if self.fails:
            raise ProviderError("Couldn't reach Google.")
        self.done = done


@pytest.fixture
def hub(tmp_path):
    h = WorkspaceHub(cred_dir=str(tmp_path / "cred"), cache_path=str(tmp_path / "cache.json"),
                     checks_path=str(tmp_path / "tasks" / "calendar_checks.json"))
    h._calendars = {"gmail": Calendar()}
    h._tasks = {"gmail": Tasks(), "gmail2": Tasks("Send report")}
    yield h
    h.shutdown()


def by_key(res):
    return {i["key"]: i for i in res["items"]}


def test_todays_events_and_tasks_of_every_account(hub):
    res = hub.checklist()
    assert [i["title"] for i in res["items"]] == ["Standup", "Buy milk", "Send report"]
    assert not any(i["done"] for i in res["items"]) and res["reconnect"] == []
    assert "Standup" not in json.dumps(hub.get_compressed_snapshot().get("unread", []))


def test_ticking_a_task_writes_to_google_and_tells_the_clients(hub):
    hub.checklist()
    pings = []
    hub.add_check_listener(lambda *a: pings.append(a))
    res = hub.set_check("task:gmail2:L:t1", True)
    assert hub._tasks["gmail2"].done and by_key(res)["task:gmail2:L:t1"]["done"] and pings == [()]
    assert not hub.set_check("task:gmail2:L:t1", False)["items"][2]["done"] and not hub._tasks["gmail2"].done


def test_a_failed_write_changes_nothing(hub):
    hub.checklist()
    hub._tasks["gmail"].fails = True
    pings = []
    hub.add_check_listener(lambda: pings.append(1))
    with pytest.raises(ProviderError):
        hub.set_check("task:gmail:L:t1", True)
    assert not by_key(hub.checklist())["task:gmail:L:t1"]["done"] and not pings
    with pytest.raises(ValueError):
        hub.set_check("task:gmail:L:nothing", True)


def test_an_events_tick_stays_on_this_pc(hub, tmp_path):
    key = "event:gmail:ev1"
    assert by_key(hub.set_check(key, True))[key]["done"]
    saved = json.loads((tmp_path / "tasks" / "calendar_checks.json").read_text())
    assert saved == {date.today().isoformat(): [key]}                  # the calendar fake has no write method
    assert not by_key(hub.set_check(key, False))[key]["done"]


def test_changes_made_in_google_appear_on_refresh(hub):
    hub.checklist()
    pings = []
    hub.add_check_listener(lambda: pings.append(1))
    hub.checklist(refresh=True)
    assert not pings
    hub._tasks["gmail"].done = True
    assert by_key(hub.checklist(refresh=True))["task:gmail:L:t1"]["done"] and pings == [1]


def test_without_the_tasks_permission_events_still_show(hub):
    hub._tasks = {"gmail": Tasks(allowed=False)}
    res = hub.checklist()
    assert [i["kind"] for i in res["items"]] == ["event"] and [r["id"] for r in res["reconnect"]] == ["gmail"]


def test_google_tasks_client_writes_the_two_statuses(tmp_path):
    calls = []

    class Call:
        def __init__(self, result): self.result = result
        def execute(self): return self.result

    class Api:
        def tasklists(self): return types.SimpleNamespace(list=lambda **kw: Call({"items": [{"id": "L"}]}))
        def tasks(self):
            def listing(**kw):
                return Call({"items": [{"id": "done", "title": "Old", "status": "completed"}] if kw["showCompleted"]
                             else [{"id": "open", "title": "New", "status": "needsAction"}]})
            return types.SimpleNamespace(list=listing, patch=lambda **kw: Call(calls.append(kw)))

    account = GoogleAccount(str(tmp_path))
    account.service = lambda name, version: Api()
    client = GoogleTasks(account)
    assert [(t["id"], t["done"]) for t in client.list_tasks()] == [("open", False), ("done", True)]
    client.set_done("L", "open", True)
    client.set_done("L", "open", False)
    assert [c["body"] for c in calls] == [{"status": "completed"}, {"status": "needsAction", "completed": None}]
    assert "https://www.googleapis.com/auth/tasks" in account.scopes


def test_routes_need_csrf_and_report_a_failed_write(hub):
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
            url, good = "/api/workspace/checklist", {"X-CSRF-Token": "t"}
            assert len((await (await c.get(url)).json())["items"]) == 3
            body = {"key": "task:gmail:L:t1", "done": True}
            assert (await c.post(url, json=body)).status == 403 and not hub._tasks["gmail"].done
            hub._tasks["gmail"].fails = True
            assert (await c.post(url, json=body, headers=good)).status == 502
            assert (await c.post(url, json={"key": "x"}, headers=good)).status == 400
    asyncio.run(go())


def test_island_ticks_on_this_pc_only(hub):
    handlers, sent, pushed = {}, [], []

    class Server:
        _clients, _remote_clients = {"pc", "tablet"}, {"tablet"}
        def register_handler(self, kind, fn): handlers[kind] = fn
        def broadcast_threadsafe(self, payload): pushed.append(payload)
        async def send(self, ws, payload): sent.append(payload)

    signals = types.SimpleNamespace(workspace_hub=hub, history=[])
    island_bridge.install(signals, server=Server(), info=types.SimpleNamespace(add_listener=lambda fn: None))

    async def go():
        await handlers["get_checklist"]("pc", {"id": 1})
        await handlers["set_check"]("tablet", {"id": 2, "key": "task:gmail:L:t1", "done": True})
        await handlers["get_checklist"]("tablet", {"id": 3})
        assert not hub._tasks["gmail"].done
        await handlers["set_check"]("pc", {"id": 4, "key": "task:gmail:L:t1", "done": True})
    asyncio.run(go())
    assert [p.get("code") for p in sent] == [None, "remote", "remote", None]
    assert all("items" not in p for p in sent[1:3]) and hub._tasks["gmail"].done
    assert {"type": "checklist_changed"} in pushed and "Buy milk" not in json.dumps(pushed)


def test_web_home_defines_every_loader_it_starts():
    """Home once called a checklist loader nobody wrote, which stopped the whole page from loading."""
    js = (Path(__file__).parent.parent / "web" / "home_summary.js").read_text(encoding="utf-8")
    called = set(re.findall(r"(?<![.\w])(load[A-Z]\w*)\b", js))
    defined = set(re.findall(r"(?:function |const )(load[A-Z]\w*)\b", js))
    assert "loadChecks" in called and called <= defined, called - defined
    assert "/api/workspace/checklist" in js and "'checklist_changed'" in js
