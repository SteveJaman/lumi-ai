"""OBS overlays (v1.3 M5, modules/overlays.py): Browser Source pages on the host listener,
a read-only socket namespace, optional token, captions from the TTS hooks, now-playing."""
import asyncio
import json
import os
import types

import aiohttp
import pytest
import socketio

import modules.socketIO as sio_mod
from modules import avatar_stage, hitl_server, media_bridge, overlays
from modules.log_hub import LogHub

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
WEB = os.path.join(ROOT, "web", "overlay")


@pytest.fixture(autouse=True)
def on(monkeypatch):
    monkeypatch.setenv("LUMI_OVERLAYS", "1")
    monkeypatch.delenv("LUMI_OVERLAY_TOKEN", raising=False)
    monkeypatch.delenv("LUMI_OVERLAY_THOUGHTS", raising=False)


_CLIENTS = []


@pytest.fixture
def live_lumi(live_lumi):
    """The shared live_lumi, but every socket client a scenario opened is closed when it ends
    (a failed assert would otherwise leave the runner waiting on an open websocket)."""
    def run(scenario, **kw):
        async def wrapped(live):
            try:
                await scenario(live)
            finally:
                for c in _CLIENTS:
                    try:
                        await c.disconnect()
                    except Exception:
                        pass
                _CLIENTS.clear()
        live_lumi(wrapped, **kw)
    return run


class FakeBridge:
    def __init__(self):
        self.listeners, self.watched = [], 0
        self.st = {"source": "spotify", "title": "Neon Rain", "artists": "The Kites", "album": "Night Drive",
                   "art": "data:image/png;base64,AAAA", "playing": True, "progress_ms": 61000, "duration_ms": 215000}

    def add_listener(self, fn):
        self.listeners.append(fn)

    def watch(self, *a):
        self.watched += 1

    def state(self, watch=True):
        return dict(self.st)


@pytest.fixture
def bridge(monkeypatch):
    b = FakeBridge()
    monkeypatch.setattr(media_bridge, "bridge", lambda: b)
    return b


async def watch(live, kind, *, token=None, base=None, join=None, headers=None, want=()):
    """A socket.io client on /overlay with `want` events recorded. Returns (client, got)."""
    got = {}
    c = socketio.AsyncClient()
    _CLIENTS.append(c)
    for ev in want:
        def make(ev):
            async def h(data=None):
                got.setdefault(ev, []).append(data)
            return h
        c.on(ev, make(ev), namespace="/overlay")
    await c.connect(base or live.local_url, namespaces=["/overlay"], transports=["websocket"],
                    auth={"token": token} if token is not None else None, headers=headers or {})
    await c.emit("overlay_join", join or {"kind": kind}, namespace="/overlay")
    await asyncio.sleep(0.2)                            # the server has put it in its rooms
    return c, got


async def until(cond, secs=3.0):
    for _ in range(int(secs / 0.05)):
        if cond():
            return True
        await asyncio.sleep(0.05)
    return cond()


async def in_thread(fn, *a):
    return await asyncio.get_running_loop().run_in_executor(None, fn, *a)


# ---- pages ----

def test_each_overlay_page_is_served_with_its_shell(live_lumi):
    async def scenario(live):
        for kind, marker in (("avatar", 'id="stage"'), ("captions", 'id="captions"'), ("now-playing", 'id="np"')):
            r = await live.local.get(f"/overlay/{kind}")
            body = await r.text()
            assert r.status == 200 and "text/html" in r.headers["Content-Type"]
            assert marker in body and "/overlay/assets/overlay.css" in body
            assert r.headers["Cache-Control"] == "no-store"
        assert (await live.local.get("/overlay/nope")).status == 404
    live_lumi(scenario)


def test_pages_and_css_are_transparent():
    css = open(os.path.join(WEB, "overlay.css"), encoding="utf-8").read()
    assert "background: transparent !important" in css
    for name in ("avatar.html", "captions.html", "now-playing.html"):
        html = open(os.path.join(WEB, name), encoding="utf-8").read()
        assert "overlay.css" in html and "background:" not in html.split("<body")[0].replace("transparent", "")


def test_assets_are_served(live_lumi):
    async def scenario(live):
        r = await live.local.get("/overlay/assets/overlay.js")
        assert r.status == 200 and "javascript" in r.headers["Content-Type"]
        assert "overlay_join" in await r.text()
        assert (await live.local.get("/overlay/assets/overlay.css")).status == 200
        assert (await live.local.get("/overlay/assets/secret.py")).status == 404
    live_lumi(scenario)


def test_overlay_js_sends_only_a_join():
    js = open(os.path.join(WEB, "overlay.js"), encoding="utf-8").read()
    emits = [ln for ln in js.splitlines() if ".emit(" in ln]
    assert len(emits) == 1 and "overlay_join" in emits[0]


# ---- who may use them ----

def test_the_remote_tier_is_refused(live_lumi):
    async def scenario(live):
        for path in ("/overlay/captions", "/overlay/assets/overlay.js",
                     "/overlay/avatar-model/lumi/status", "/overlay/avatar-model/lumi/file/x.json"):
            r = await live.remote.get(path)
            assert r.status == 403, path
        with pytest.raises(socketio.exceptions.ConnectionError):
            c = socketio.AsyncClient()
            await c.connect(live.tunnel_url, namespaces=["/overlay"], transports=["websocket"])
    live_lumi(scenario)


def test_a_proxy_header_or_foreign_host_is_refused(live_lumi):
    async def scenario(live):
        assert (await live.local.get("/overlay/captions", headers={"Cf-Connecting-Ip": "1.2.3.4"})).status == 403
        r = await live.local.get("/overlay/captions", headers={"Host": "lumi.example.com"})
        assert r.status == 403 and "PC running Lumi" in await r.text()
        r = await live.local.get("/overlay/avatar-model/lumi/status", headers={"Origin": "https://evil.example"})
        assert r.status == 403
    live_lumi(scenario)


def test_without_a_token_configured_nothing_is_asked(live_lumi):
    async def scenario(live):
        assert (await live.local.get("/overlay/captions")).status == 200
        c, _ = await watch(live, "captions")
        assert c.connected
        await c.disconnect()
    live_lumi(scenario)


def test_token_is_required_everywhere_when_set(live_lumi, monkeypatch):
    monkeypatch.setenv("LUMI_OVERLAY_TOKEN", "s3cret-token")

    async def scenario(live):
        r = await live.local.get("/overlay/captions")
        body = await r.text()
        assert r.status == 403 and "Overlay token invalid" in body and "data-overlay-error" in body
        assert (await live.local.get("/overlay/captions?token=nope")).status == 403
        assert (await live.local.get("/overlay/captions?token=s3cret-tokeN")).status == 403
        r = await live.local.get("/overlay/avatar-model/lumi/status")
        assert r.status == 403
        r = await live.local.get("/overlay/captions?token=s3cret-token")
        assert r.status == 200 and 'id="captions"' in await r.text()
        cookie = r.cookies["lumi_overlay"]
        assert cookie["httponly"] and cookie["path"] == "/overlay"
        # the page's own cookie then carries the model files
        assert (await live.local.get("/overlay/avatar-model/lumi/status")).status == 200
        assert (await live.local.get("/overlay/avatar-model/lumi/status?token=bad")).status == 403
        # socket: wrong token refused, right one in
        errs = []
        c = socketio.AsyncClient()

        @c.on("connect_error", namespace="/overlay")
        async def _err(data):
            errs.append(data)
        with pytest.raises(socketio.exceptions.ConnectionError):
            await c.connect(live.local_url, namespaces=["/overlay"], transports=["websocket"], auth={"token": "bad"})
        assert errs and "Overlay token invalid" in json.dumps(errs)
        c, _ = await watch(live, "captions", token="s3cret-token")
        assert c.connected
        await c.disconnect()
    live_lumi(scenario)


def test_token_compare_is_constant_time_and_handles_odd_input(monkeypatch):
    monkeypatch.setenv("LUMI_OVERLAY_TOKEN", "abc")
    assert overlays.token_ok("abc") and not overlays.token_ok("abd") and not overlays.token_ok("")
    assert not overlays.token_ok(None) and not overlays.token_ok("é")
    import inspect
    assert "compare_digest" in inspect.getsource(overlays.token_ok)


# ---- captions ----

def test_a_caption_is_sent_per_line_and_cleared_at_the_end(live_lumi):
    async def scenario(live):
        c, got = await watch(live, "captions", want=("overlay_caption", "overlay_caption_clear", "overlay_state"))
        await until(lambda: "overlay_state" in got)
        assert got["overlay_state"][0]["caption"] is None and got["overlay_state"][0]["thoughts"] is False
        sig = live.srv.signals
        sig.speaking_as = "shadow"
        await in_thread(overlays.line_started, sig, "Hmm. *smirks* [laughing] I told you so.", 2.5)
        assert await until(lambda: "overlay_caption" in got)
        cap = got["overlay_caption"][0]
        assert cap["speaker"] == "lux" and cap["name"] == "Lux" and cap["color"] == "#ff5a64"
        assert cap["text"] == "Hmm. I told you so." and cap["duration"] == 2.5 and cap["ts"] > 0
        assert set(cap) == {"speaker", "name", "color", "text", "duration", "ts"}
        await in_thread(overlays.line_ended)
        assert await until(lambda: "overlay_caption_clear" in got)
        await in_thread(overlays.line_ended)            # nothing playing: no second clear
        await asyncio.sleep(0.2)
        assert len(got["overlay_caption_clear"]) == 1
        await c.disconnect()
    live_lumi(scenario)


def test_lumi_lines_use_lumis_name_and_colour(live_lumi):
    async def scenario(live):
        c, got = await watch(live, "captions", want=("overlay_caption",))
        live.srv.signals.speaking_as = ""
        await in_thread(overlays.line_started, live.srv.signals, "Good morning.", 1.0)
        assert await until(lambda: "overlay_caption" in got)
        assert got["overlay_caption"][0]["speaker"] == "lumi" and got["overlay_caption"][0]["color"] == "#7ee0c3"
        await c.disconnect()
    live_lumi(scenario)


def test_a_late_page_gets_the_line_in_progress(live_lumi):
    async def scenario(live):
        live.srv.signals.speaking_as = ""
        c0, _ = await watch(live, "captions")
        await in_thread(overlays.line_started, live.srv.signals, "Still talking.", 3.0)
        await asyncio.sleep(0.1)
        c, got = await watch(live, "captions", want=("overlay_state",))
        assert await until(lambda: "overlay_state" in got)
        assert got["overlay_state"][0]["caption"]["text"] == "Still talking."
        await c.disconnect(); await c0.disconnect()
    live_lumi(scenario)


def test_empty_after_cleaning_sends_nothing(live_lumi):
    async def scenario(live):
        c, got = await watch(live, "captions", want=("overlay_caption",))
        await in_thread(overlays.line_started, live.srv.signals, "*sighs* [pause]", 1.0)
        await asyncio.sleep(0.3)
        assert "overlay_caption" not in got
        await c.disconnect()
    live_lumi(scenario)


def test_thoughts_only_with_the_switch(live_lumi, monkeypatch):
    async def scenario(live):
        c, got = await watch(live, "captions", want=("overlay_thought",))
        await in_thread(live.srv.signals.broadcast_event, "inner_thought", {"text": "She won't notice."})
        await asyncio.sleep(0.3)
        assert "overlay_thought" not in got
        monkeypatch.setenv("LUMI_OVERLAY_THOUGHTS", "1")
        await in_thread(live.srv.signals.broadcast_event, "inner_thought", {"text": "She won't notice."})
        assert await until(lambda: "overlay_thought" in got)
        assert got["overlay_thought"][0]["text"] == "She won't notice."
        await c.disconnect()
    live_lumi(scenario)


def test_the_tts_hooks_are_wired():
    src = open(os.path.join(ROOT, "modules", "tts.py"), encoding="utf-8").read()
    assert src.count("overlays.line_started(") == 2
    assert src.count("overlays.line_ended()") == 2          # audio_ended and stop


# ---- the active avatar ----

def test_the_active_persona_follows_the_speaker(live_lumi):
    async def scenario(live):
        c, got = await watch(live, "avatar", want=("overlay_state", "overlay_active"))
        assert await until(lambda: "overlay_state" in got)
        assert got["overlay_state"][0]["active"] == "lumi"
        live.srv.signals.speaking_as = "shadow"
        await in_thread(overlays.line_started, live.srv.signals, "Move over.", 1.0)
        assert await until(lambda: "overlay_active" in got)
        assert got["overlay_active"][0]["persona"] == "lux"
        await c.disconnect()
    live_lumi(scenario)


def test_avatar_frames_go_only_to_the_chosen_persona(live_lumi):
    async def scenario(live):
        live.srv.signals.AI_speaking = False
        c, got = await watch(live, "avatar", join={"kind": "avatar", "persona": "lux"},
                             want=("avatar_frame", "avatar_frame_lux"))
        assert await until(lambda: len(got.get("avatar_frame_lux", [])) >= 2)
        assert "avatar_frame" not in got
        f = got["avatar_frame_lux"][0]
        assert "ParamAngleX" in f["p"] and f["t"] > 0
        await c.disconnect()
        await asyncio.sleep(0.3)
        assert not live.srv.sio.manager.rooms.get("/overlay", {}).get("avatar_lux")
    live_lumi(scenario)


def test_avatar_model_routes_serve_only_the_model_folder(live_lumi, tmp_path, monkeypatch):
    cfg = tmp_path / "avatars"
    cfg.mkdir()
    folder = tmp_path / "ariu"
    folder.mkdir()
    (folder / "ariu.model3.json").write_text("{}", encoding="utf-8")
    (folder / "tex.png").write_bytes(b"png")
    (folder / "secret.txt").write_text("no", encoding="utf-8")
    (cfg / "live2d.json").write_text(json.dumps({"folder": str(folder)}), encoding="utf-8")
    monkeypatch.setattr(avatar_stage, "FOLDER", str(cfg))
    monkeypatch.setattr(avatar_stage, "_lite", lambda: False)

    async def scenario(live):
        r = await live.local.get("/overlay/avatar-model/lumi/status")
        st = await r.json()
        assert r.status == 200 and st["model"] and st["entry"] == "ariu.model3.json"
        assert (await live.local.get("/overlay/avatar-model/lumi/file/tex.png")).status == 200
        assert (await live.local.get("/overlay/avatar-model/lumi/file/secret.txt")).status == 404
        assert (await live.local.get("/overlay/avatar-model/lumi/file/..%2F..%2Fx.png")).status == 404
        assert (await live.local.get("/overlay/avatar-model/lux/status")).status == 200
        assert (await (await live.local.get("/overlay/avatar-model/lux/status")).json())["model"] is False
        assert (await live.local.get("/overlay/avatar-model/evil/status")).status == 404
    live_lumi(scenario)


# ---- now playing ----

def test_now_playing_payload_shape():
    p = overlays.now_playing_payload({"source": "spotify", "title": "Neon Rain", "artists": "The Kites",
                                      "album": "Night Drive", "art": "data:x", "playing": True,
                                      "progress_ms": 5, "duration_ms": 10, "liked": True, "uri": "spotify:track:1"})
    assert set(p) == {"visible", "title", "artists", "album", "art", "playing", "progress_ms", "duration_ms", "ts"}
    assert p["visible"] is True and p["title"] == "Neon Rain" and p["progress_ms"] == 5
    assert overlays.now_playing_payload(None)["visible"] is False
    assert overlays.now_playing_payload({"source": None, "title": ""})["visible"] is False


def test_now_playing_page_gets_state_and_pushes(live_lumi, bridge):
    async def scenario(live):
        c, got = await watch(live, "now-playing", want=("overlay_now_playing",))
        assert await until(lambda: "overlay_now_playing" in got)
        np = got["overlay_now_playing"][0]
        assert np["visible"] and np["title"] == "Neon Rain" and np["duration_ms"] == 215000
        assert bridge.watched >= 1 and len(bridge.listeners) == 1
        bridge.listeners[0](dict(bridge.st, title="Second Song", playing=False))      # the poller's thread
        assert await until(lambda: len(got["overlay_now_playing"]) >= 2)
        assert got["overlay_now_playing"][-1]["title"] == "Second Song"
        bridge.listeners[0]({"source": None, "title": ""})
        assert await until(lambda: len(got["overlay_now_playing"]) >= 3)
        assert got["overlay_now_playing"][-1]["visible"] is False
        await c.disconnect()
    live_lumi(scenario)


# ---- switches and neighbours ----

def test_kill_switch_makes_everything_404_and_silent(live_lumi, monkeypatch):
    async def scenario(live):
        c, got = await watch(live, "captions", want=("overlay_caption",))
        monkeypatch.setenv("LUMI_OVERLAYS", "0")
        for path in ("/overlay/captions", "/overlay/avatar", "/overlay/now-playing", "/overlay/assets/overlay.js",
                     "/overlay/avatar-model/lumi/status"):
            assert (await live.local.get(path)).status == 404, path
        await in_thread(overlays.line_started, live.srv.signals, "Nobody hears this.", 1.0)
        await asyncio.sleep(0.3)
        assert "overlay_caption" not in got
        await c.disconnect()
        with pytest.raises(socketio.exceptions.ConnectionError):
            c2 = socketio.AsyncClient()
            await c2.connect(live.local_url, namespaces=["/overlay"], transports=["websocket"])
    live_lumi(scenario)


def test_overlays_are_off_in_the_test_default():
    conftest = open(os.path.join(ROOT, "tests", "conftest.py"), encoding="utf-8").read()
    assert 'setdefault("LUMI_OVERLAYS", "0")' in conftest


def test_overlay_clients_are_not_approvers_and_change_nothing(live_lumi, bridge):
    async def scenario(live):
        srv = live.srv
        before = hitl_server._server._web_viewers()
        srv.signals.chat_mode = "duo"
        c1, _ = await watch(live, "captions")
        c2, _ = await watch(live, "now-playing")
        c3, _ = await watch(live, "avatar", join={"kind": "avatar", "persona": "lumi"})
        await asyncio.sleep(0.3)
        assert hitl_server._server._web_viewers() == before
        assert not srv._pipeline_sids and not srv._activity_sids and not srv._card_sids
        assert srv.signals.chat_mode == "duo"
        assert not any(s for s in srv._stage_subscribers) and not srv._stage_subscribers_lux
        for c in (c1, c2, c3):
            await c.disconnect()
    live_lumi(scenario)


def test_the_main_socket_still_needs_a_login(live_lumi):
    async def scenario(live):
        c = socketio.AsyncClient()
        with pytest.raises(socketio.exceptions.ConnectionError):
            await c.connect(live.local_url, transports=["websocket"])
    live_lumi(scenario)


def test_overlay_events_never_reach_the_main_namespace_or_carry_chat():
    import ast
    src = open(os.path.join(ROOT, "modules", "overlays.py"), encoding="utf-8").read()
    calls = [n for n in ast.walk(ast.parse(src)) if isinstance(n, ast.Call)
             and isinstance(n.func, ast.Attribute) and n.func.attr == "emit" and "sio" in ast.unparse(n.func)]
    assert calls and all(any(k.arg == "namespace" for k in c.keywords) for c in calls)
    assert "signals.history" not in src and "recall_memory" not in src
