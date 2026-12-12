"""Chat channels: separate histories in SQLite, switching, the prompt hint, !channel, web, Island."""

import asyncio
import sqlite3
from types import SimpleNamespace

import pytest

from modules import chat_channels as C
from modules import duet_agent


class Sig:
    """Enough of Signals: a history list, its save, and the busy flags."""

    def __init__(self, history=None):
        self.history = list(history or [])
        self.AI_thinking = self.AI_speaking = False
        self.saved = 0

    def save_history(self):
        self.saved += 1


@pytest.fixture
def store(tmp_path, monkeypatch):
    s = duet_agent.Store(str(tmp_path / "duet.db"))
    monkeypatch.setattr(duet_agent, "_agent", None)
    C.reset_for_tests(s)
    yield s
    C.reset_for_tests()


def msg(role, text, **kw):
    return {"role": role, "content": text, **kw}


def test_schema_v2_adds_channel_history(tmp_path):
    s = duet_agent.Store(str(tmp_path / "d.db"))
    c = sqlite3.connect(s.path)
    assert c.execute("PRAGMA user_version").fetchone()[0] == 2
    tables = {r[0] for r in c.execute("SELECT name FROM sqlite_master WHERE type='table'")}
    assert {"channel_history", "meta", "channels", "tasks"} <= tables
    s.save_channel_history("coding", [msg("user", "hi")])
    s.save_channel_history("coding", [msg("user", "hi"), msg("assistant", "hey")])
    assert len(s.channel_history("coding")) == 2 and s.channel_history("gaming") == []
    s.set_meta("chat_channel", "coding")
    assert s.meta("chat_channel") == "coding" and s.meta("nope", "x") == "x"


def test_a_v1_database_is_upgraded_in_place(tmp_path):
    path = str(tmp_path / "old.db")
    c = sqlite3.connect(path)
    c.executescript(duet_agent._MIGRATIONS[1])
    c.execute("PRAGMA user_version = 1")
    c.execute("INSERT INTO tasks(goal, created) VALUES ('old task', 1.0)")
    c.commit()
    c.close()
    s = duet_agent.Store(path)
    assert s.get(1)["goal"] == "old task"
    s.save_channel_history("research", [msg("user", "x")])
    assert s.channel_history("research")[0]["content"] == "x"


def test_switching_swaps_the_chat_and_keeps_each_channel(store, monkeypatch):
    from modules import hitl_server
    sent = []
    monkeypatch.setattr(hitl_server, "broadcast_threadsafe", sent.append)
    sig = Sig([msg("user", "hi"), msg("assistant", "hello!")])
    assert C.active() == "general"

    ok, text = C.switch(sig, "#Coding")
    assert ok and text == "Switched to #coding. It's a fresh start here."
    assert sig.history == [] and C.active() == "coding" and sig.saved == 1
    assert sent == [{"type": "channel_update", "channel": "coding"}]
    sig.history.append(msg("user", "why is my loop slow?"))

    ok, text = C.switch(sig, "general")
    assert ok and text == "Switched to #general (2 messages)."
    assert [m["content"] for m in sig.history] == ["hi", "hello!"]
    C.switch(sig, "coding")
    assert [m["content"] for m in sig.history] == ["why is my loop slow?"]

    C.reset_for_tests(store)                               # a restart remembers the open channel
    assert C.active() == "coding"
    assert [c["name"] for c in C.listing() if c["active"]] == ["coding"]


def test_switch_refusals(store):
    sig = Sig([msg("user", "hi")])
    ok, text = C.switch(sig, "memes")
    assert not ok and "#general, #research, #coding, #gaming" in text
    assert C.switch(sig, "general") == (True, "We're already in #general.")
    sig.AI_thinking = True
    ok, text = C.switch(sig, "gaming")
    assert not ok and "finished answering" in text and C.active() == "general"
    assert sig.history == [msg("user", "hi")]


def test_prompt_hint_follows_the_channel(store):
    sig = Sig()
    hint = C.ChannelHint(sig)
    assert hint.get_prompt_injection().text == ""                      # #general: nothing
    C.switch(sig, "research")
    first = hint.get_prompt_injection()
    assert "#research" in first.text and "=== CHANNEL ===" in first.text
    first.text = ""                                                     # the prompter consumes it
    assert "#research" in hint.get_prompt_injection().text              # a fresh one each turn
    C.switch(sig, "gaming")
    assert "playful" in hint.get_prompt_injection().text


def test_channel_command_leaves_itself_out(store):
    sig = Sig([msg("user", "talk about zelda"), msg("assistant", "yes!"),
               msg("user", "!channel gaming", from_host=True)])
    assert C.command(sig, "") .startswith("Channels: [#general] · #research")
    assert C.command(sig, " gaming") == "Switched to #gaming. It's a fresh start here."
    assert C.store().channel_history("general")[-1]["content"] == "yes!"     # the command isn't kept
    sig.AI_thinking = True                                  # the command runs mid-turn: allowed
    sig.history.append(msg("user", "!channel general"))
    assert C.command(sig, "general").startswith("Switched to #general")
    assert "no #nope channel" in C.command(sig, "nope")


def test_channel_routes(monkeypatch, live_lumi, store):
    async def scenario(live):
        assert (await live.local.get("/api/channels")).status == 401
        csrf = await live.register()
        got = await (await live.local.get("/api/channels")).json()
        assert got["active"] == "general" and len(got["channels"]) == 4
        hdr = {"Origin": "http://127.0.0.1:5000"}
        r = await live.local.post("/api/channels", json={"channel": "coding"}, headers=hdr)
        assert r.status == 403 and C.active() == "general"                 # no CSRF token
        r = await live.local.post("/api/channels", json={"channel": "coding"},
                                  headers={**hdr, "X-CSRF-Token": csrf})
        body = await r.json()
        assert r.status == 200 and body["active"] == "coding" and C.active() == "coding"
        r = await live.local.post("/api/channels", json={"channel": "memes"},
                                  headers={**hdr, "X-CSRF-Token": csrf})
        assert r.status == 400
    live_lumi(scenario)


def test_phone_may_list_and_switch():
    from modules import socketIO
    assert ("GET", "/api/channels") in socketIO._REMOTE_API_ALLOW
    assert ("POST", "/api/channels") in socketIO._REMOTE_API_ALLOW


def test_island_handlers(store, monkeypatch):
    from modules import hitl_server
    handlers, sent = {}, []
    monkeypatch.setattr(hitl_server, "register_handler", lambda n, fn: handlers.__setitem__(n, fn))
    monkeypatch.setattr(hitl_server, "broadcast_threadsafe", lambda p: None)

    async def send(ws, payload):
        sent.append(payload)
    monkeypatch.setattr(hitl_server, "send", send)
    sig = Sig([msg("user", "hi")])
    C.install_island(sig)
    assert set(handlers) == {"channels", "channel_switch"}
    asyncio.run(handlers["channels"](object(), {"id": 1}))
    assert sent[-1]["type"] == "channels" and sent[-1]["active"] == "general"
    asyncio.run(handlers["channel_switch"](object(), {"id": 2, "channel": "research"}))
    assert sent[-1]["ok"] and sent[-1]["active"] == "research" and sig.history == []
    sig.AI_speaking = True
    asyncio.run(handlers["channel_switch"](object(), {"id": 3, "channel": "general"}))
    assert sent[-1]["ok"] is False and sent[-1]["active"] == "research"


def test_switching_touches_only_the_chat(store, monkeypatch):
    """Memory and mood live outside signals.history: a switch must leave every other part alone."""
    sig = Sig([msg("user", "hi")])
    sig.mood, sig.memory_marker = {"valence": 0.7}, object()
    before = {k: v for k, v in vars(sig).items() if k not in ("history", "saved")}
    C.switch(sig, "gaming")
    after = {k: v for k, v in vars(sig).items() if k not in ("history", "saved")}
    assert after == before


def test_wired_into_lumi():
    assert "ChannelHint(signals, enabled=True)" in open("main.py", encoding="utf-8").read()
    p = open("modules/prompter.py", encoding="utf-8").read()
    assert "chat_channels.install_island(self.signals)" in p and 'startswith("!channel ")' in p
    assert "chat_channels.register(r, self)" in open("modules/socketIO.py", encoding="utf-8").read()
    app = open("web/app.js", encoding="utf-8").read()
    assert 'id="chat-channels"' in app and "/api/channels" in app
    js = open("island/src/island.js", encoding="utf-8").read()
    assert "channel_switch" in js and "case 'channel_update'" in js
    assert 'id="chan-bar"' in open("island/src/index.html", encoding="utf-8").read()
