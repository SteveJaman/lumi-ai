"""Shared fixtures for the web-server tests.

`live_lumi` runs the real SocketIOServer.start_sites() on two free
loopback ports, exactly as main.py does with 5000 and the tunnel port,
against a throwaway user DB and .env. Requests to `live.local` arrive
on the main port; requests to `live.remote` arrive on the tunnel port,
which is how cloudflared reaches Lumi in production.
"""

import asyncio
import os
from types import SimpleNamespace

import aiohttp
import pytest

import modules.socketIO as sio_mod
from modules.log_hub import LogHub
from modules.user_auth import UserDB


@pytest.fixture(autouse=True)
def close_the_test_databases():
    """A memory database (Chroma) keeps 19 threads and about 10 open files until its process ends. Lumi opens hers once; the
    tests opened a hundred, and after 512 files something else failed: scipy, and with it whatever test loaded the recorder first."""
    import sys
    shared = sys.modules.get("chromadb.api.shared_system_client")
    there = set(shared.SharedSystemClient._identifier_to_system) if shared else set()
    yield
    shared = sys.modules.get("chromadb.api.shared_system_client")
    if shared is None:
        return
    systems = shared.SharedSystemClient._identifier_to_system
    for name in set(systems) - there:
        systems.pop(name).stop()
        shared.SharedSystemClient._identifier_to_refcount.pop(name, None)

# Chat turns in tests never search the web or fetch headlines (modules/live_knowledge.py);
# tests of that module switch it back on themselves.
os.environ.setdefault("LUMI_LIVE_LOOKUP", "0")
os.environ.setdefault("LUMI_NEWS_BRIEFING", "0")
os.environ.setdefault("LUMI_OPTIONAL_APPS", "all")          # tests/test_optional_apps.py chooses
# Nor do they route through the multi-model roster (modules/router.py asks Ollama);
# tests/test_router.py switches it on with Ollama mocked.
os.environ.setdefault("LUMI_MODEL_ROSTER", "0")
os.environ.setdefault("LUMI_LIVE_BROWSER", "0")            # v1.3 M4 live browser card + domain policy; tests/test_live_browser.py turns it on
os.environ.setdefault("LUMI_CHAT_CARDS", "0")               # tests/test_chat_cards.py turns it on
os.environ.setdefault("LUMI_SHARED_MEMORY_APPROVAL", "0")   # tests/test_shared_memory_approval.py turns it on
os.environ.setdefault("LUMI_CRITIC_MODEL", "0")   # the critic's model pass (action_critic.model_check) calls Ollama; tests/test_autonomy_phase2.py turns it on with a stub
os.environ.setdefault("LUMI_TOM", "0")      # Milestone 4 state files: never written by tests
os.environ.setdefault("LUMI_COOP", "0")     # co-op Minecraft (data/tasks/coop_state.json); tests/test_coop.py turns it on
# Nor do memory and library searches embed with nomic-embed-text through Ollama
# (modules/rag); tests/test_rag.py passes a fake embedder instead.
os.environ.setdefault("LUMI_RAG_VECTORS", "0")
os.environ.setdefault("LUMI_TURN_LOG", "0")             # [Turn] voice timing lines (modules/turn_log.py)
os.environ.setdefault("LUMI_LATENCY", "0")              # per-command latency lines (data/tasks/latency.jsonl); tests/test_latency_probe.py turns it on
os.environ.setdefault("LUMI_RUNTIME_STATE", "1")        # the shared what-is-she-doing feed (modules/runtime_state.py): on, it is in-memory
# Temporal rhythm buffer (modules/temporal_memory.py) writes data/tasks/: off in tests.
os.environ.setdefault("LUMI_TEMPORAL", "0")
os.environ.setdefault("LUMI_GOVERNOR", "0")            # unloads real models (modules/resource_governor.py); its tests use stand-ins
# Lux (modules/shadow.py) reads data/tasks/shadow_state.json: off in tests.
os.environ.setdefault("LUMI_SHADOW", "0")
os.environ.setdefault("LUMI_SHADOW_INTERJECT", "0")
os.environ.setdefault("LUMI_DUO_MEANING", "0")      # compares lines through Ollama; tests/test_duo.py brings its own vectors
os.environ.setdefault("LUMI_DUO_STREAM", "0")       # the Duo stream room (tests/test_duo_stream.py turns it on)
os.environ.setdefault("LUMI_INNER_LIFE", "0")       # what they keep about themselves (data/tasks/inner_life.db); tests/test_inner_life.py turns it on
# Streamer Mode (modules/streamer_mode.py): no chat readers in tests.
os.environ.setdefault("LUMI_STREAMER", "0")
# bot.js control API token (modules/mc_token.py): a fixed one, so no test writes it to .env.
os.environ.setdefault("MC_API_TOKEN", "test-mc-token")
# The chat archive (modules/chat_archive.py) stays off; tests/test_chat_archive.py turns it on.
os.environ.setdefault("LUMI_CHAT_ARCHIVE", "0")
os.environ.setdefault("LUMI_MEMORY_CONSOLIDATION", "0")   # the nightly sleep cycle (tests/test_memory_consolidation.py turns it on)
os.environ.setdefault("LUMI_DATA_LOCK", "0")              # tests never take the memory lock
os.environ.setdefault("LUMI_WAKE_WORD", "0")              # v1.3 wake word gate (modules/wake_word.py): off; tests turn it on
os.environ.setdefault("LUMI_AUDIO_MIXER", "0")              # sound mixer (modules/audio_mixer.py); tests/test_audio_mixer.py turns it on
os.environ.setdefault("LUMI_CALL_MODE", "0")                # call mode (modules/call_mode.py); tests/test_call_mode.py turns it on
os.environ.setdefault("LUMI_LINKS_FIREFOX", "0")         # opens your real Firefox (modules/firefox_links.py); its test uses a stand-in
os.environ.setdefault("LUMI_STEAM", "0")                  # your real Steam library (modules/steam.py); tests/test_steam.py makes its own
os.environ.setdefault("LUMI_SEASONAL", "0")               # the web app's one seasonal greeting; tests/test_seasonal.py turns it on
os.environ.setdefault("LUMI_WATCH_TOGETHER", "0")         # remarks on a video: tests/test_watch_together.py turns them on
os.environ.setdefault("LUMI_LITE", "0")                   # the full profile; test_lite_mode picks its own
os.environ.setdefault("LUMI_OVERLAYS", "0")                # OBS overlays (modules/overlays.py): tests/test_overlays.py turns them on

PUBLIC = "https://lumi.example.com"
LOCAL = "http://127.0.0.1:5000"
PASSWORD = "correct-horse-1"


@pytest.fixture
def env_file(tmp_path, monkeypatch):
    """Point the server at a temp .env; returns a writer for it."""
    path = tmp_path / ".env"
    monkeypatch.setattr(sio_mod, "_ENV_PATH", str(path))
    monkeypatch.setattr(sio_mod, "_public_origins_cache",
                        (object(), frozenset()))
    monkeypatch.setattr(sio_mod, "_tunnel_origins", frozenset())
    monkeypatch.delenv("LUMI_PUBLIC_ORIGINS", raising=False)

    def write(text):
        path.write_text(text, encoding="utf-8")
        # Force a distinct mtime even on coarse-resolution filesystems.
        st = path.stat()
        os.utime(path, ns=(st.st_atime_ns, st.st_mtime_ns + 1_000_000_000))
    return write


@pytest.fixture
def make_server(tmp_path, monkeypatch, env_file):
    """Factory for a SocketIOServer wired to temp state. Keyword args
    become SocketIOServer kwargs (e.g. modules=, prompter=)."""
    env_file(f"LUMI_PUBLIC_ORIGINS={PUBLIC}\n")
    db_path = str(tmp_path / "users.db")
    monkeypatch.setattr(sio_mod, "UserDB", lambda: UserDB(db_path))
    monkeypatch.setattr(sio_mod.HOST, "update", lambda **kw: None,
                        raising=False)

    def factory(**kwargs):
        hub = LogHub(log_file=str(tmp_path / "events.log"))
        signals = SimpleNamespace(history=[], terminate=False,
                                  last_message_time=0.0, log_hub=hub)
        kwargs.setdefault("prompter",
                          SimpleNamespace(agent_mode_enabled=False))
        return sio_mod.SocketIOServer(signals, **kwargs)
    return factory


class Live:
    def __init__(self, srv):
        self.srv = srv
        self.local_url = f"http://127.0.0.1:{srv.port}"
        self.tunnel_url = f"http://127.0.0.1:{srv.tunnel_port}"

    async def __aenter__(self):
        # unsafe=True: aiohttp otherwise refuses cookies for IP hosts.
        self.local = aiohttp.ClientSession(
            base_url=self.local_url,
            cookie_jar=aiohttp.CookieJar(unsafe=True))
        self.remote = aiohttp.ClientSession(
            base_url=self.tunnel_url,
            cookie_jar=aiohttp.CookieJar(unsafe=True))
        return self

    async def __aexit__(self, *exc):
        await self.local.close()
        await self.remote.close()

    async def register(self, username="host", password=PASSWORD):
        """Create an account from the host and return its CSRF token."""
        r = await self.local.post(
            "/auth/register", json={"username": username,
                                    "password": password},
            headers={"Origin": LOCAL})
        assert r.status == 200, await r.text()
        return (await r.json())["csrf"]

    async def remote_login(self, username="host", password=PASSWORD,
                           headers=None):
        """Sign in through the tunnel port the way a browser on the
        tunnel hostname would. Returns (response, csrf)."""
        r = await self.remote.post(
            "/auth/login", json={"username": username,
                                 "password": password},
            headers={"Origin": PUBLIC, **(headers or {})})
        data = await r.json()
        return r, data.get("csrf")


@pytest.fixture
def live_lumi(make_server):
    """Run `scenario(live)` against a server on real sockets."""
    def run(scenario, **server_kwargs):
        srv = make_server(**server_kwargs)

        async def go():
            runner = await srv.start_sites("127.0.0.1", 0, 0)
            try:
                async with Live(srv) as live:
                    await scenario(live)
            finally:
                await runner.cleanup()
        asyncio.run(go())
    return run


@pytest.fixture(autouse=True)
def _isolated_island_remote(tmp_path, monkeypatch):
    """Every test sees remote islands OFF, from a temp file: never the
    pairing state in your real data/island_remote.json."""
    from modules import island_remote
    monkeypatch.setattr(island_remote, "STATE_PATH", str(tmp_path / "island_remote.json"))
    island_remote._failures.clear()
    yield
    island_remote._failures.clear()


@pytest.fixture(autouse=True)
def _isolated_thinking_level(tmp_path, monkeypatch):
    """Every test starts at the default thinking level, from a temp file: never the level saved
    in your real data/tasks/thinking_level.json (a saved "low" turned the Professor's thinking off)."""
    from modules import thinking_level
    monkeypatch.setattr(thinking_level, "STATE_PATH", str(tmp_path / "thinking_level.json"))
    monkeypatch.setattr(thinking_level, "_cache", None)


@pytest.fixture(autouse=True)
def _nothing_fullscreen(monkeypatch):
    """Background work waits while a window is fullscreen (modules/automation_stop.py): tests never
    ask what's really on your screen. Tests of the waiting set it to True themselves."""
    from modules import automation_stop
    monkeypatch.setattr(automation_stop, "fullscreen_foreground", lambda: False)


@pytest.fixture(autouse=True)
def _never_open_spotify(monkeypatch):
    """No test opens the real Spotify app (modules/spotify.py starts it for play commands)."""
    from modules import spotify
    monkeypatch.setattr(spotify, "start_spotify", lambda: False)


@pytest.fixture(autouse=True)
def _never_launch_lumis_browser(monkeypatch):
    """No test starts the real headless Chromium (modules/lumi_browser.py); tests of it fake
    the browser themselves."""
    from modules import lumi_browser

    async def no_browser(self):
        raise lumi_browser.BrowserError("test run: Lumi's browser is not started in tests")
    monkeypatch.setattr(lumi_browser.LumiBrowser, "_open", no_browser)


@pytest.fixture(autouse=True)
def _own_pet_settings(tmp_path, monkeypatch):
    """Tests never read or write your Floating Lumi switch (data/tasks/pet_settings.json)."""
    from modules import desktop_pet
    monkeypatch.setattr(desktop_pet, "SETTINGS_PATH", str(tmp_path / "pet_settings.json"))


@pytest.fixture(autouse=True)
def _fresh_touch_gates():
    """Every test starts with no avatar touch cooldown running (modules/avatar_touch.gate_for
    keeps one gate per avatar for the whole process)."""
    from modules import avatar_touch
    avatar_touch.reset_gates()
    yield
    avatar_touch.reset_gates()


@pytest.fixture(autouse=True)
def _own_instant_control(tmp_path, monkeypatch):
    """Tests never read or write your Instant control settings (data/tasks/instant_control.json), and
    every test starts with no control session open (modules/instant_control.py)."""
    from modules import instant_control
    monkeypatch.setattr(instant_control, "PATH", str(tmp_path / "instant_control.json"))
    for var in ("LUMI_INSTANT_ACTIONS", "LUMI_SILENT_SUCCESS", "LUMI_ACKNOWLEDGE",
                "LUMI_CONTROL_WINDOW_S", "LUMI_COMMAND_SILENCE_S"):
        monkeypatch.delenv(var, raising=False)
    instant_control.end_session()
    yield
    instant_control.end_session()


@pytest.fixture(autouse=True)
def _own_duo_settings(tmp_path, monkeypatch):
    """Whether Lumi and Lux may talk to each other is your setting: tests keep their own."""
    from modules import duo_settings
    monkeypatch.setattr(duo_settings, "PATH", str(tmp_path / "own_duo_settings.json"))


@pytest.fixture(params=["classic", "plain"])
def either_style(request, monkeypatch):
    """The same test with the older Duo prompt and with the short one (modules/conversation.py)."""
    monkeypatch.setenv("LUMI_TALK_STYLE", request.param)
    return request.param
