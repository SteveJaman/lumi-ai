"""Stage (modules/stage.py): web Stage page + Island controls for Shadow, Streamer Mode, Karaoke."""

import asyncio
import types
from pathlib import Path

import pytest

from modules import ide_bridge, karaoke, shadow, stage, streamer_mode

ROOT = Path(__file__).resolve().parent.parent


@pytest.fixture
def env(tmp_path, monkeypatch):
    monkeypatch.setattr(shadow, "STATE_PATH", str(tmp_path / "shadow_state.json"))
    monkeypatch.setattr(streamer_mode, "SETTINGS_PATH", str(tmp_path / "stream_settings.json"))
    monkeypatch.setitem(streamer_mode._instance, "m", None)
    monkeypatch.setitem(shadow._hooks, "push", None)
    monkeypatch.setitem(shadow._hooks, "vts", None)
    monkeypatch.setenv("LUMI_SHADOW", "1")
    monkeypatch.setenv("LUMI_STREAMER", "1")
    songs = tmp_path / "songs"
    songs.mkdir()
    (songs / "Build Is Green.flac").write_bytes(b"x")
    (songs / "Build Is Green.lrc").write_text("[00:01.00]hi\n")
    monkeypatch.setenv("LUMI_SONGS_DIR", str(songs))
    karaoke._now.update(song=None, show=None)
    ide_bridge._jobs.clear()
    sig = types.SimpleNamespace(history=[
        {"role": "assistant", "content": "hi chat", "source": "stream", "viewer": "v1", "platform": "twitch"},
        {"role": "assistant", "content": "nice dash", "source": "game_event", "game": "Celeste"},
        {"role": "assistant", "content": "plain"}])
    stage.bind(sig, [])
    yield sig
    ide_bridge._jobs.clear()


def test_status_and_actions(env):
    st = stage.status()
    assert st["shadow"]["active"] is False and st["stream"]["active"] is False
    assert st["stream"]["recent"] == [{"text": "hi chat", "who": "v1", "platform": "twitch"}]
    assert st["games"] == [{"text": "nice dash", "who": "Celeste", "platform": ""}]
    assert [s["title"] for s in st["karaoke"]["songs"]] == ["Build Is Green"] and st["karaoke"]["playing"] is None
    assert "is on" in stage.set_shadow(active=True) and stage.status()["shadow"]["active"]
    assert "Lumi's voice" in stage.set_shadow(voice="")
    with pytest.raises(ValueError):
        stage.set_shadow(active="yes")
    assert "Tell me where" in stage.set_stream(True)
    assert "is on" in stage.set_stream(True, twitch="somechan")
    assert stage.status()["stream"] == {"active": True, "twitch": "somechan", "youtube": "", "recent": st["stream"]["recent"]}
    assert "is on" in stage.set_stream(True)                            # reuses the saved channel
    assert "is off" in stage.set_stream(False)
    assert "voice isn't running" in stage.karaoke_play("build is green")     # no TTS bound in tests
    with pytest.raises(ValueError):
        stage.karaoke_play(" ")
    assert "not singing" in stage.karaoke_stop()


def test_web_routes_need_login_csrf_and_stay_on_the_host(env, live_lumi):
    from modules import socketIO
    assert not any(path.startswith("/api/stage") for _, path in socketIO._REMOTE_API_ALLOW)

    async def scenario(live):
        assert (await live.local.get("/api/stage")).status == 401
        csrf = await live.register()
        got = await (await live.local.get("/api/stage")).json()
        assert set(got) == {"duo", "shadow", "stream", "karaoke", "ide", "games"}
        hdr = {"Origin": "http://127.0.0.1:5000"}
        r = await live.local.post("/api/stage/shadow", json={"active": True}, headers=hdr)
        assert r.status == 403 and not shadow.active()                    # no CSRF token
        r = await live.local.post("/api/stage/shadow", json={"active": True}, headers={**hdr, "X-CSRF-Token": csrf})
        body = await r.json()
        assert r.status == 200 and body["stage"]["shadow"]["active"] and shadow.active()
        r = await live.local.post("/api/stage/karaoke", json={"song": ""}, headers={**hdr, "X-CSRF-Token": csrf})
        assert r.status == 400
        r = await live.local.post("/api/stage/stream", json={"on": True, "twitch": "bad name!"},
                                  headers={**hdr, "X-CSRF-Token": csrf})
        assert r.status == 200 and "isn't a Twitch" in (await r.json())["message"]
    live_lumi(scenario)


def test_island_handlers(env, monkeypatch):
    handlers, sent = {}, []

    async def send(ws, m):
        sent.append(m)
    stage.install(lambda name, fn: handlers.__setitem__(name, fn), send)
    assert set(handlers) == {"stage_get", "stream_set", "karaoke_play", "karaoke_stop"}
    monkeypatch.setattr(shadow, "_is_remote", lambda ws: ws == "phone")
    asyncio.run(handlers["stage_get"]("phone", {"id": 1}))
    assert sent[-1]["type"] == "stage" and sent[-1]["id"] == 1 and "karaoke" in sent[-1]
    asyncio.run(handlers["stream_set"]("phone", {"id": 2, "on": True, "twitch": "somechan"}))
    assert "error" in sent[-1] and not streamer_mode.load_settings()["active"]
    asyncio.run(handlers["stream_set"]("pc", {"id": 3, "on": True, "twitch": "somechan"}))
    assert sent[-1]["type"] == "stage_ack" and sent[-1]["stream"]["active"]
    asyncio.run(handlers["karaoke_play"]("pc", {"id": 4, "song": ""}))
    assert sent[-1]["error"] == "Pick a song."


def test_clients_are_wired():
    app = (ROOT / "web" / "app.js").read_text(encoding="utf-8")
    assert "renderStagePage" in app and "id: 'stage'" in app and "  stage:" in app
    page = (ROOT / "web" / "stage_page.js").read_text(encoding="utf-8")
    assert "/api/stage/stream" in page and "/api/stage/karaoke" in page
    assert "/api/stage/shadow" in app                                      # Shadow is in the chat now
    assert "innerHTML" not in page.replace("main.innerHTML = ''", "")      # server text via textContent only
    html = (ROOT / "island" / "src" / "index.html").read_text(encoding="utf-8")
    js = (ROOT / "island" / "src" / "island.js").read_text(encoding="utf-8")
    assert 'id="stream-on"' in html and 'data-shelf="karaoke"' in html
    assert "req('stream_set'" in js and "stageCmd('karaoke_play'" in js and "req('stage_get')" in js
    css = (ROOT / "island" / "src" / "island.css").read_text(encoding="utf-8")
    assert '.island.peek .tab:not([data-app="home"])' in css          # hover keeps three quick tabs
