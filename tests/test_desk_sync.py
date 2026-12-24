"""Live Claude and Codex conversations (modules/desk_sync.py, modules/desk_providers.py) against stand-in providers."""
import json
import os
import shutil
import subprocess
import time
import types
import uuid

import pytest

from modules import claude_chat, codex_chat, desk_providers, desk_sync
from modules.desk_sync import Service, SyncError, Tail

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
A, B = "0" * 8 + "-aaaa", "0" * 8 + "-bbbb"


def cid():
    return str(uuid.uuid4())


class Run(desk_providers.Runner):
    """Lumi's client for one conversation, without a program behind it."""

    def __init__(self, conv=None):
        super().__init__(conv)
        self.proc = types.SimpleNamespace(poll=lambda: None, stdin=types.SimpleNamespace(close=lambda: None), wait=lambda timeout: 0)
        self.sent, self.stopped = [], 0

    def start(self, text, c):
        self.sent.append(text)
        self.turn = True
        self.conv.set_state("working")
        self.conv.upsert({"id": f"u:{c}", "kind": "user", "text": text, "state": "done", "cid": c})

    def steerable(self):
        return self.turn

    def steer(self, text, c):
        self.sent.append("steer:" + text)

    def stop(self):
        self.stopped += 1
        self.next.clear()
        self.finished()


class Fake:
    name, app, queues, steers, guards = "codex", "ChatGPT", True, True, True
    waiting_text, paused_text, stuck_text, owned_text = "waits there", "paused", "stuck", "open there"

    def __init__(self, folder, tmp):
        self.folder, self.tmp, self.busy_there, self.line, self.who = folder, tmp, False, {}, None
        self.runs = []

    def path(self, nid):
        return os.path.join(self.tmp, nid + ".jsonl")

    def parser(self):
        return desk_providers.CodexLog()

    def list(self):
        return [{"id": n, "title": n, "folder": self.folder, "folder_name": "p", "updated": time.time()} for n in (A, B)]

    def locate(self, nid):
        return self.path(nid) if os.path.exists(self.path(nid)) else None

    def info(self, nid):
        return {"title": nid, "folder": self.folder, "path": self.path(nid), "updated": 1.0} if nid in (A, B) else None

    def is_lumis(self, nid):
        return False

    def owner(self, nid):
        return self.who

    def open(self, conv):
        if self.busy_there:
            return None
        self.runs.append(Run(conv))
        return self.runs[-1]

    def queue(self, nid, text, c):
        self.line[c] = "q" + c
        return "q" + c

    def queued(self, nid):
        return self.line

    def unqueue(self, nid, qid):
        return bool([self.line.pop(k) for k, v in list(self.line.items()) if v == qid])


@pytest.fixture
def svc(tmp_path, monkeypatch):
    monkeypatch.setattr(Service, "_run", lambda self: None)            # tests turn the wheel themselves
    folder = tmp_path / "p"
    folder.mkdir()
    s = Service(str(tmp_path / "s.json"), [Fake(str(folder), str(tmp_path))])
    s.p = s.providers["codex"]
    s.store.projects = [str(folder)]
    return s


def ready(s, nid=A):
    return s.claim(f"codex:{nid}")


# ── who may write, and where a message goes ──

def test_nothing_is_written_before_the_project_is_on_and_you_continue_it(svc):
    svc.store.projects = []
    with pytest.raises(SyncError) as e:
        svc.send(f"codex:{A}", "hi", cid())
    assert e.value.code == "project"
    with pytest.raises(SyncError):
        svc.claim(f"codex:{A}")
    svc.set_project(svc.p.folder, True)
    with pytest.raises(SyncError) as e:
        svc.send(f"codex:{A}", "hi", cid())
    assert e.value.code == "claim" and not svc.p.runs and not svc.store.sends
    with pytest.raises(SyncError):
        svc.set_project(ROOT + "/tests", True)                         # only a folder one of the conversations is in


def test_a_message_goes_to_the_conversation_named_not_the_active_one(svc):
    ready(svc, A), ready(svc, B)
    svc.send(f"codex:{A}", "for a", cid())
    svc.send(f"codex:{B}", "for b", cid())                             # A still answering doesn't hold B up
    assert [(r.conv.nid, r.sent) for r in svc.p.runs] == [(A, ["for a"]), (B, ["for b"])]
    c = cid()
    svc.send(f"codex:{A}", "next", c, "next")
    with pytest.raises(SyncError):
        svc.send(f"codex:{B}", "next", c)                              # one ID, one conversation


def test_the_same_message_never_goes_out_twice(svc):
    ready(svc)
    c = cid()
    svc.send(f"codex:{A}", "once", c)
    again = svc.send(f"codex:{A}", "once", c)
    assert again["state"] == "done" and svc.p.runs[0].sent == ["once"]


def test_busy_messages_wait_in_order_can_be_taken_back_and_steer_the_answer(svc):
    conv = ready(svc)
    svc.send(conv.key, "one", cid())
    two, three = cid(), cid()
    assert svc.send(conv.key, "two", two)["state"] == "queued"
    svc.send(conv.key, "three", three)
    svc.send(conv.key, "left", cid(), "steer")
    svc.unqueue(conv.key, two)
    run = svc.p.runs[0]
    run.finished()
    run.tick()
    assert run.sent == ["one", "steer:left", "three"] and svc.store.sends[two]["state"] == "cancelled"
    with pytest.raises(SyncError):
        svc.unqueue(conv.key, three)
    svc.stop(conv.key)
    with pytest.raises(SyncError):
        svc.stop(conv.key)                                             # an old Stop does nothing to the next turn
    with pytest.raises(SyncError):
        svc.send(conv.key, "late", cid(), "steer")


def test_a_conversation_the_desktop_has_gets_messages_through_its_queue_only(svc):
    conv = ready(svc)
    svc.p.busy_there = True
    c = cid()
    assert svc.send(conv.key, "hello", c)["state"] == "waiting"
    m = conv.meta()
    assert m["owner"] == "desktop" and m["conn"] == "live" and m["can"]["send"] and not m["can"]["stop"] and not m["can"]["steer"]
    with pytest.raises(SyncError, match="ChatGPT"):
        svc.stop(conv.key)
    svc.unqueue(conv.key, c)
    assert not svc.p.line


def test_no_queue_and_open_elsewhere_or_unknown_means_no_writing(svc):
    conv = ready(svc)
    svc.p.queues = svc.p.guards = False
    for who in (("desktop", "idle"), None):
        svc.p.who = who
        with pytest.raises(SyncError):
            svc.send(conv.key, "x", cid())
    assert not svc.p.runs
    svc.p.who = ("desktop", "idle")
    svc.check_owner(conv, force=True)
    assert conv.meta()["conn"] == "watching" and not conv.meta()["can"]["send"]
    svc.p.who = (None, "idle")
    svc.send(conv.key, "x", cid())
    assert svc.p.runs[0].sent == ["x"]


def test_the_island_and_the_page_never_write_at_once(svc):
    conv = ready(svc)
    svc.send(conv.key, "one", cid())
    with pytest.raises(SyncError) as e:
        with svc.lease("codex", A):
            pass
    assert e.value.code == "busy"
    svc.p.runs[0].finished()
    with svc.lease("codex", A):
        assert conv.runner is None                                     # an idle client lets go first
        with pytest.raises(SyncError):
            svc.send(conv.key, "two", cid())
    svc.send(conv.key, "three", cid())


def test_quick_chat_takes_the_lease(svc, monkeypatch, tmp_path):
    monkeypatch.setattr(desk_sync, "_service", svc)
    monkeypatch.setattr(codex_chat, "find_cli", lambda: "codex")
    monkeypatch.setattr(codex_chat, "auth_mode", lambda: "chatgpt")
    path = str(tmp_path / "cx.json")
    with open(path, "w", encoding="utf-8") as f:
        json.dump({"active": "x1", "sessions": [{"id": "x1", "title": "t", "thread": A, "history": [], "updated": 1}]}, f)
    svc.send(ready(svc).key, "one", cid())
    with pytest.raises(codex_chat.CodexChatError, match="still answering"):
        codex_chat.send("hi", path, runner=lambda *a: pytest.fail("a second writer"))


# ── delivery after something went wrong ──

def test_after_a_restart_lost_answers_are_looked_up_before_a_retry(svc):
    conv = ready(svc)
    got, there, gone = cid(), cid(), cid()
    for c in (got, there, gone):
        svc.store.sends[c] = {"key": conv.key, "state": "sending", "at": 1}
    svc.store.save()
    svc.p.line[there] = "q1"
    with open(svc.p.path(A), "w", encoding="utf-8") as f:
        f.write(json.dumps({"type": "event_msg", "payload": {"type": "item_completed", "turn_id": "t", "item": {
            "type": "UserMessage", "id": "i", "client_id": got, "content": [{"type": "text", "text": "hi"}]}}}) + "\n")
    s2 = Service(svc.store.path, [svc.p])
    s2.conv(conv.key)
    assert [s2.store.sends[c]["state"] for c in (got, there, gone)] == ["done", "waiting", "lost"]


def test_a_client_that_dies_leaves_no_guess(svc):
    conv = ready(svc)
    c = cid()
    svc.send(conv.key, "one", cid())
    svc.send(conv.key, "two", c)
    svc.p.runs[0].close()
    assert svc.store.sends[c]["state"] == "lost" and conv.state == "idle"


def test_saved_file_holds_no_words(svc):
    conv = ready(svc)
    svc.send(conv.key, "a private sentence", cid())
    with open(svc.store.path, encoding="utf-8") as f:
        assert "private" not in f.read()


# ── the stream ──

class Sub:
    def __init__(self):
        self.rows = []

    def push(self, row):
        self.rows.append(row)


def test_a_reconnect_gets_what_it_missed_or_a_snapshot(svc):
    conv = ready(svc)
    s = Sub()
    first = svc.subscribe(conv.key, s)
    assert first[0][1]["t"] == "snapshot"
    conv.delta("m", "Hel")
    at = s.rows[-1][0]
    svc.unsubscribe(conv.key, s)
    conv.delta("m", "lo")
    rows = svc.subscribe(conv.key, Sub(), f"{svc.epoch}:{at}")
    assert [r[1]["t"] for r in rows] == ["delta", "meta"] and (rows[0][1]["at"], rows[0][1]["text"]) == (3, "lo")
    for old in ("other:1", f"{svc.epoch}:99999", "junk", ""):
        assert svc.subscribe(conv.key, Sub(), old)[0][1]["t"] == "snapshot"
    for _ in range(desk_sync.RING + 5):
        conv.delta("m", ".")
    assert svc.subscribe(conv.key, Sub(), f"{svc.epoch}:{at}")[0][1]["t"] == "snapshot"     # too long ago


def test_a_slow_tab_gets_a_snapshot_not_an_endless_backlog():
    import asyncio

    async def go():
        sub = desk_sync.Subscriber(asyncio.get_running_loop())
        for i in range(desk_sync.QUEUE + 50):
            sub._put((i, {}))
        return sub.queue.qsize(), sub.queue.get_nowait()
    assert asyncio.run(go()) == (1, None)


def test_finished_text_replaces_the_stream_once(svc):
    conv = ready(svc)
    conv.delta("m", "Hel")
    conv.upsert({"id": "m", "kind": "agent", "text": "Hello", "state": "done"})
    conv.delta("m", "lo")
    assert [i["text"] for i in conv.items.values()] == ["Hello"]


def test_tail_partial_lines_growth_truncation_and_rotation(tmp_path):
    p = tmp_path / "t.jsonl"
    p.write_bytes(b'{"n":1}\n{"n":')
    t = Tail(str(p))
    assert t.poll() == (False, [{"n": 1}])
    with open(p, "ab") as f:
        f.write(b'2}\nnot json\n[1]\n')
    assert t.poll() == (False, [{"n": 2}])
    p.write_bytes(b'{"n":9}\n')
    assert t.poll() == (True, [{"n": 9}])
    os.replace(p, tmp_path / "old")
    assert t.poll() == (False, [])
    p.write_bytes(b'{"n":10}\n{"n":11}\n')
    assert t.poll() == (True, [{"n": 10}, {"n": 11}])
    p.write_bytes(b'{"n":0}\n' * 100)
    big = Tail(str(p))
    big.FIRST = 24
    assert len(big.poll()[1]) < 5 and big.cut


# ── what is shown ──

def feed(parser, rows):
    return [x for r in rows for x in parser.feed(r)]


def test_codex_log_shows_messages_and_steps_never_reasoning():
    def ev(t, **k):
        return {"type": "event_msg", "timestamp": "2026-12-24T00:00:00Z", "payload": {"type": t, **k}}

    def item(**k):
        return ev("item_completed", turn_id="t1", item=k)
    out = feed(desk_providers.CodexLog(), [
        ev("task_started", turn_id="t1"),
        {"type": "response_item", "payload": {"type": "message", "role": "user", "content": [{"type": "input_text", "text": "<environment_context>x"}]}},
        item(type="UserMessage", id="i1", client_id="c1", content=[{"type": "text", "text": "do it"}]),
        item(type="Reasoning", id="r", summary_text=["my secret plan"]),
        item(type="CommandExecution", id="x1", command=["pwsh", "-Command", "git status"], exit_code=1, status="failed"),
        item(type="AgentMessage", id="msg_1", content=[{"type": "Text", "text": "done"}]),
        ev("task_complete", turn_id="t1")])
    items = [v for k, v in out if k == "item"]
    assert [(i["kind"], i["text"], i["state"]) for i in items] == [("user", "do it", "done"), ("tool", "$ git status", "failed"), ("agent", "done", "done")]
    assert items[0]["cid"] == "c1" and "secret plan" not in json.dumps(out)
    assert [v[0] for k, v in out if k == "state"] == ["working", "idle"]
    live = desk_providers.codex_item({"type": "agentMessage", "id": "msg_1", "text": "done"}, "t1", True, 1.0)
    assert live["id"] == items[2]["id"]                                # the stream and the log are one message


def test_claude_log_leaves_out_thinking_side_chains_and_wrappers():
    def row(t, content, **k):
        return {"type": t, "uuid": k.pop("uuid", "u1"), "timestamp": "2026-12-24T00:00:00Z", "message": {"id": "m1", "content": content, **k.pop("m", {})}, **k}
    out = feed(desk_providers.ClaudeLog(), [
        row("user", "<command-name>/x</command-name>"), row("user", "meta", isMeta=True), row("user", "side", isSidechain=True),
        row("user", "wrapped", isMeta=True, uuid="p", origin={"kind": "peer", "name": "Other", "body": "hello from there"}),
        row("user", "hi", uuid="u2"),
        row("assistant", [{"type": "thinking", "thinking": "hidden thought"}], uuid="a0"),
        row("assistant", [{"type": "tool_use", "id": "t1", "name": "Read", "input": {"file_path": "C:/p/a.py"}}], uuid="a1"),
        row("user", [{"type": "tool_result", "tool_use_id": "t1", "content": "file words"}]),
        row("assistant", [{"type": "text", "text": "there"}], uuid="a2", m={"stop_reason": "end_turn"})])
    items = [v for k, v in out if k == "item"]
    assert [i["text"] for i in items if i["text"] and i["kind"] != "tool"] == ["From Other: hello from there", "hi", "there"]
    assert [i["state"] for i in items if i["kind"] == "tool"] == ["running", "done"]
    said = json.dumps(out)
    assert "hidden thought" not in said and "file words" not in said and "side" not in said
    assert [v[0] for k, v in out if k == "state"][-1] == "idle" and items[-1]["id"] == "a:m1:0"


def test_keys_and_tokens_are_hidden():
    t = desk_sync.safe_text("key sk-" + "abcdef0123" * 3 + " and Bearer abcdefghijklmnopqrstuv and ghp_" + "a" * 36 + " plain words")
    assert "abcdef" not in t and "aaaa" not in t and t.endswith("plain words") and t.count("[hidden]") == 3
    assert len(desk_sync.safe_text("x" * 90_000)) < 41_000


# ── the providers' own rules ──

class App:
    calls, replies = [], {}

    def __init__(self, on_event=None, on_exit=None):
        self.on_event, self.proc = on_event, Run().proc

    def call(self, method, params, timeout=25):
        App.calls.append((method, params))
        r = App.replies.get(method, {})
        if isinstance(r, Exception):
            raise r
        return r

    def close(self):
        pass


@pytest.fixture
def app(monkeypatch):
    App.calls, App.replies = [], {}
    monkeypatch.setattr(desk_providers, "AppServer", App)
    monkeypatch.setattr(codex_chat, "pinned_model", lambda: None)
    monkeypatch.setattr(codex_chat, "effort", lambda: None)
    return App


def test_codex_is_read_only_and_never_takes_a_thread_from_the_desktop(app):
    p, conv = desk_providers.Codex(), types.SimpleNamespace(nid=A)
    p.open(conv)
    resume = dict(app.calls)["thread/resume"]
    assert resume["sandbox"] == "read-only" and resume["approvalPolicy"] == "never"
    app.replies["thread/resume"] = desk_providers.CodexRefused("thread already has an active writer")
    assert p.open(conv) is None
    app.calls.clear()
    app.replies["thread/queue/list"] = {"data": [{"id": "q", "clientUserMessageId": "c"}]}
    assert p.open(conv) is None and "thread/resume" not in dict(app.calls)   # messages wait there: keep the order
    app.replies = {"thread/start": {"thread": {"id": B}}}
    p.create("C:/p", "hi")
    assert dict(app.calls)["thread/start"]["sandbox"] == "read-only"


def test_codex_api_key_sign_in_is_refused(monkeypatch):
    monkeypatch.setattr(codex_chat, "find_cli", lambda: "codex")
    monkeypatch.setattr(codex_chat, "auth_mode", lambda: "apikey")
    with pytest.raises(SyncError, match="API key"):
        desk_providers.AppServer()


def test_claude_keeps_the_edit_switch_and_its_folder(monkeypatch):
    p = desk_providers.Claude()
    monkeypatch.setattr(desk_providers.claude_code, "find_cli", lambda: "claude")
    monkeypatch.setattr(p, "locate", lambda nid: "x")
    monkeypatch.setattr(p, "_saved", lambda nid: None)
    monkeypatch.setattr(claude_chat, "pinned_model", lambda: None)
    monkeypatch.setattr(claude_chat, "edit_enabled", lambda: True)
    here, other = p._command(A, desk_providers.WORKSPACE_ROOT, "t"), p._command(A, "C:/elsewhere", "t")
    assert "acceptEdits" in here and "acceptEdits" not in other and "--disallowedTools" in other
    assert here[here.index("--resume") + 1] == A and here[here.index("--output-format") + 1] == "stream-json"
    assert not any("dangerously" in x for x in here + other)


def test_claude_signed_out_sends_nothing(monkeypatch):
    p = desk_providers.Claude()
    monkeypatch.setattr(desk_providers.Claude, "signed_in_at", 0.0)
    monkeypatch.setattr(p, "_cli", lambda *a, **k: '{"loggedIn": false}')
    with pytest.raises(SyncError) as e:
        p.open(types.SimpleNamespace(nid=A, folder="C:/p", title="t"))
    assert e.value.code == "signin"


def test_claude_sessions_open_elsewhere(monkeypatch):
    p = desk_providers.Claude()
    monkeypatch.setattr(p, "_cli", lambda *a, **k: json.dumps([{"sessionId": A, "status": "busy"}]))
    assert p.owner(A) == ("desktop", "working") and p.owner(B) == (None, "idle")
    monkeypatch.setattr(p, "_cli", lambda *a, **k: "error")
    p._agents_at = 0
    assert p.owner(A) is None                                          # can't tell isn't "nobody"


# ── this PC only ──

def routes(monkeypatch, svc, user=True, local=True, origin=True, csrf=True):
    import asyncio
    from aiohttp import web
    monkeypatch.setattr(desk_sync, "_service", svc)
    server = types.SimpleNamespace(_current_user=lambda r: user, _is_local=lambda r: local, _origin_ok=lambda r: origin,
                                   _require_csrf=lambda r, b: (csrf, "no csrf"))
    app_ = web.Application()
    desk_sync.register(app_.router, server)
    found = {r.resource.canonical: r.handler for r in app_.router.routes() if r.method in ("GET", "POST")}

    def call(path, body=None):
        async def js():
            return body or {}
        req = types.SimpleNamespace(json=js, query=body or {}, headers={})
        return asyncio.run(found["/api/sync/" + path](req))
    return call


def test_routes_refuse_other_devices_strangers_and_other_sites(monkeypatch, svc):
    body = {"key": f"codex:{A}", "text": "x", "cid": cid()}
    for bad, code in (({"user": None}, 401), ({"local": False}, 403)):
        call = routes(monkeypatch, svc, **bad)
        assert {call(p, body).status for p in ("list", "recent", "stream", "send", "claim", "stop", "new", "project", "open", "pin", "unqueue")} == {code}
    for bad in ({"origin": False}, {"csrf": False}):
        call = routes(monkeypatch, svc, **bad)
        assert {call(p, body).status for p in ("send", "claim", "stop", "new", "project", "open", "pin", "unqueue")} == {403}
    r = routes(monkeypatch, svc)("send", body)
    assert r.status == 409 and json.loads(r.text)["code"] == "claim"
    assert routes(monkeypatch, svc)("stream", {"key": "codex:../../x"}).status == 404
    monkeypatch.setenv("LUMI_DESK_SYNC", "0")
    assert routes(monkeypatch, svc)("list").status == 404              # off: the page falls back to the quick chat
    assert not svc.p.runs


def test_a_paired_phone_never_reaches_them():
    from modules import socketIO
    with open(socketIO.__file__, encoding="utf-8") as f:
        assert "/api/sync" not in f.read().replace("/api/sync/* (host-only", "")


def test_page_folds_steps_and_joins_pieces():
    node = shutil.which("node")
    if not node:
        pytest.skip("node isn't installed")
    js = """import { blocks, addDelta, stepsLabel } from './web/sync_page.js';
const t = (id, state) => ({ id, kind: 'tool', text: id, state });
const b = blocks([{ id: 'u', kind: 'user' }, t('a', 'done'), t('b', 'failed'), { id: 'm', kind: 'agent' }, t('c', 'running')]);
console.log(JSON.stringify([b.map((x) => [x.kind, x.items.length]), stepsLabel(b[1].items), stepsLabel(b[3].items),
  addDelta('Hel', 3, 'lo'), addDelta('Hello', 3, 'lo'), addDelta('H', 3, 'lo')]));"""
    r = subprocess.run([node, "--input-type=module", "-e", js], cwd=ROOT, capture_output=True, text=True, encoding="utf-8")
    assert json.loads(r.stdout or "null") == [[["user", 1], ["tool", 2], ["agent", 1], ["tool", 1]], "2 steps, 1 failed", "c", "Hello", "Hello", None], r.stderr
