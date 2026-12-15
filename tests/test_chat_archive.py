"""The chat archive behind "Load older messages" (modules/chat_archive.py, v1.0.1)."""

import pytest

from modules import chat_archive
from tests.conftest import LOCAL


@pytest.fixture
def archive(tmp_path, monkeypatch):
    monkeypatch.setenv("LUMI_CHAT_ARCHIVE", "1")
    monkeypatch.setattr(chat_archive, "_channel", lambda: "general")
    chat_archive.use_path(str(tmp_path / "chat_archive.db"))
    yield chat_archive
    chat_archive.use_path(None)


def _msgs(n, start=0):
    return [{"role": "user" if i % 2 == 0 else "assistant", "content": f"m{i}"} for i in range(start, start + n)]


def test_record_gives_ids_and_pages_back(archive):
    msgs = _msgs(120)
    archive.record(msgs)
    ids = [m["archive_id"] for m in msgs]
    assert ids == sorted(ids) and len(set(ids)) == 120

    page = archive.older(ids[100], limit=50)
    assert [m["content"] for m in page["history"]] == [f"m{i}" for i in range(50, 100)]
    assert page["has_more"] is True
    assert page["history"][0]["archive_id"] == ids[50]

    last = archive.older(ids[50], limit=50)
    assert [m["content"] for m in last["history"]] == [f"m{i}" for i in range(0, 50)]
    assert last["has_more"] is False


def test_record_skips_messages_already_archived(archive):
    msgs = _msgs(3)
    archive.record(msgs)
    first = [m["archive_id"] for m in msgs]
    archive.record(msgs)
    assert [m["archive_id"] for m in msgs] == first


def test_hidden_and_game_events_are_never_paged(archive):
    msgs = [{"role": "user", "content": "hi"},
            {"role": "assistant", "content": "event", "source": "sdk_event"},
            {"role": "assistant", "content": "secret", "hidden": True},
            {"role": "assistant", "content": "hello"},
            {"role": "user", "content": "now"}]
    archive.record(msgs)
    page = archive.older(msgs[-1]["archive_id"])
    assert [m["content"] for m in page["history"]] == ["hi", "hello"]


def test_sync_picks_up_streamed_replies_and_new_entries(archive):
    reply = {"role": "assistant", "content": "Hel"}
    archive.record([reply])
    reply["content"] = "Hello there, all of it."
    extra = {"role": "user", "content": "set without append"}
    archive.sync([reply, extra])
    assert extra["archive_id"] > reply["archive_id"]
    page = archive.older(extra["archive_id"] + 1)
    assert [m["content"] for m in page["history"]] == ["Hello there, all of it.", "set without append"]


def test_pages_stay_in_their_channel(archive, monkeypatch):
    archive.record(_msgs(2))
    monkeypatch.setattr(chat_archive, "_channel", lambda: "coding")
    coding = _msgs(2, start=10)
    archive.record(coding)
    assert [m["content"] for m in archive.older(10 ** 9)["history"]] == ["m10", "m11"]
    assert [m["content"] for m in archive.older(10 ** 9, channel="general")["history"]] == ["m0", "m1"]


def test_attachment_text_isnt_kept(archive):
    msg = {"role": "user", "content": "look", "attachments": [{"name": "a.png", "kind": "image", "text": "x" * 5000, "image_b64": "AAAA"}]}
    archive.record([msg])
    got = archive.older(msg["archive_id"] + 1)["history"][0]
    assert got["attachments"] == [{"name": "a.png", "kind": "image"}]
    assert msg["attachments"][0]["text"]                       # the live entry is untouched


def test_off_switch(tmp_path, monkeypatch):
    monkeypatch.setenv("LUMI_CHAT_ARCHIVE", "0")
    chat_archive.use_path(str(tmp_path / "off.db"))
    try:
        msgs = _msgs(2)
        chat_archive.record(msgs)
        assert "archive_id" not in msgs[0]
        assert chat_archive.older(10) == {"history": [], "has_more": False}
        assert not (tmp_path / "off.db").exists()
    finally:
        chat_archive.use_path(None)


def test_history_appends_are_archived(archive):
    from signals import Signals
    s = Signals.__new__(Signals)
    object.__setattr__(s, "history", [])
    s.history = []                                           # wrapped in _History, owned by s
    s.history.append({"role": "user", "content": "one"})
    s.history.extend([{"role": "assistant", "content": "two"}])
    assert [m.get("archive_id") for m in s.history] == [1, 2]


# ── GET /api/history/older ───────────────────────────────────────────────────

def test_older_endpoint(live_lumi, archive):
    async def scenario(live):
        assert (await live.local.get("/api/history/older?before_id=5")).status == 401
        await live.register()
        msgs = _msgs(60)
        chat_archive.record(msgs)                  # the test server's history is a plain list
        live.srv.signals.history = msgs
        live_ids = [m["archive_id"] for m in msgs]

        r = await live.local.get("/api/history?limit=100")
        first = (await r.json())["history"][0]
        assert first["archive_id"] == live_ids[0]

        r = await live.local.get(f"/api/history/older?before_id={live_ids[30]}&limit=20")
        body = await r.json()
        assert [m["content"] for m in body["history"]] == [f"m{i}" for i in range(10, 30)]
        assert body["has_more"] is True

        r = await live.local.get(f"/api/history/older?before_id={live_ids[10]}&limit=500")
        body = await r.json()
        assert len(body["history"]) == 10 and body["has_more"] is False

        assert (await live.local.get("/api/history/older?before_id=abc")).status == 400
        assert (await live.local.get("/api/history/older")).status == 400
    live_lumi(scenario)


# ── Island: chat_history ─────────────────────────────────────────────────────

def test_island_chat_history(archive):
    from tests.test_island_bridge import Env, recv, run
    old = _msgs(5)
    archive.record(old)

    async def t():
        async with Env(history=[]) as e:
            ws = await e.connect()
            await ws.send_json({"type": "chat_history", "id": 3, "before_id": old[4]["archive_id"], "limit": 3})
            res = await recv(ws, "chat_history")
            assert res["ok"] is True and res["id"] == 3 and res["has_more"] is True
            assert [m["content"] for m in res["messages"]] == ["m1", "m2", "m3"]
            assert all(m["n"] < 0 for m in res["messages"])
            assert [m["aid"] for m in res["messages"]] == [o["archive_id"] for o in old[1:4]]
            await ws.send_json({"type": "chat_history", "id": 4, "before_id": "x"})
            assert (await recv(ws, "chat_history"))["ok"] is False
    run(t())
