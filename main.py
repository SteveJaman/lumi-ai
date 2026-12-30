import asyncio
import os
import sys
import threading
import multiprocessing
import time
import signal

os.environ["KMP_DUPLICATE_LIB_OK"] = "TRUE"
# numpy and scipy each reserve ~30 MB per maths thread; nothing here does big matrix work (docs/performance.md).
os.environ.setdefault("OPENBLAS_NUM_THREADS", "1")

# Every part of Lumi gets its turn within a millisecond. At Python's 5 ms, one busy part was enough to keep the mic's
# reader from keeping up, and it threw away what you said (docs/natural-talk.md). Below 1 ms, Windows' waiting threads spin.
from modules import thread_timing as _thread_timing
_thread_timing.install()

# Vision clicks need per-monitor DPI awareness from the start: set it before any window exists.
# Off unless LUMI_VISION_ACTOR=1 (environment or .env, which isn't loaded yet), so nothing else changes by default.
from modules import dpi_map as _dpi_map
if _dpi_map.wanted_at_boot(os.path.join(os.path.dirname(os.path.abspath(__file__)), ".env")):
    print(f"DPI: {_dpi_map.set_awareness_at_boot()} (vision clicks)")

from signals import Signals
from constants import (WORKSPACE_ROOT, STREAMING_ENABLED, TUNNEL_PORT,
                       AUTO_START_TUNNEL, TUNNEL_METRICS_PORT)

from modules.memory import Memory
from modules.library_indexer import LibraryIndexer
from modules.multimodal import MultiModal
from modules.local_input import LocalInput
from modules.screen_lasso import ScreenLasso
from modules.pc_bar import PcBar
from modules.duet_agent import DuetAgent, set_agent as set_duet_agent
from modules.daily_brief import BriefScheduler
from modules.memory_consolidation import ConsolidationJob
from modules.call_mode import CallScheduler
from modules.streamer_mode import StreamerMode
from modules.chats import ChatContext
from modules.console_input import ConsoleInput
from modules.module import Module
import lumi_platform
from lumi_platform.extras import load_optional
from modules.browser_controller import BrowserController
from modules.prompter import Prompter
from modules.socketIO import SocketIOServer
from modules.heartbeat import Heartbeat
from modules.duo import DuoStream
from modules.emotional_state import EmotionalStateModule
from modules.ambient_perception import AmbientPerception
from modules.watchdog_agent import Watchdog
from modules.log_hub import LogHub
from modules.self_model import SelfModel
from modules.obs_control import OBSControl
from modules.tunnel import start_quick_tunnel
from modules.game_manager import GameManager
from modules import gaming_mode
from modules.island_manager import IslandManager
from modules import shortcuts_manager, media_bridge
from modules.workspace_hub import WorkspaceHub

from sdk.server import SDKServer
from modules.mcp_client import MCPRegistry

try:
    from modules.tts import TTS
except ImportError:
    from tts import TTS


class NotInstalled(Module):
    """Stands in for a start-up module whose extra (pyproject.toml) isn't installed: always
    switched off. Start-up names the missing extras in one `FEATURES:` line."""

    def __init__(self, signals, enabled=True, **_kwargs):
        super().__init__(signals, enabled=False)


# Modules that need an optional extra: a switched-off stand-in when it isn't installed.
DiscordClient = load_optional("modules.discordClient", "DiscordClient", "discord") or NotInstalled
VtubeStudio = load_optional("modules.vtubeStudio", "VtubeStudio", "avatar") or NotInstalled
avatar_enabled = (load_optional("modules.vtubeStudio", "avatar_enabled", "avatar")
                  or (lambda persona: False))
MicInput = load_optional("modules.mic_input", "MicInput", "voice") or NotInstalled


_global_signals = None
_global_prompter = None
_global_tunnel = None
_global_games = None

_shutdown_lock = threading.Lock()
_shutdown_started = False


def stop_tunnel():
    """Kill cloudflared and drop its URL from .env. Safe to call twice."""
    global _global_tunnel
    tunnel, _global_tunnel = _global_tunnel, None
    if tunnel is not None:
        try:
            tunnel.stop()
            print("\033[90mTUNNEL: closed\033[0m")
        except Exception as e:
            print(f"\033[91mTUNNEL: shutdown failed — {e}\033[0m")


def stop_games():
    """Stop background game agents (bot.js, minecraft_bot.py). The
    autoplay flag is left as is, so they restart on the next boot."""
    # Do not import the duel engine just to shut down an unused feature.
    duel = sys.modules.get("modules.master_duel_app")
    if duel is not None:
        try:
            duel.shutdown()
        except Exception as e:
            print(f"MASTER DUEL: shutdown failed: {e}")
    if _global_games is not None:
        try:
            _global_games.shutdown()
        except Exception as e:
            print(f"\033[91mGAMES: shutdown failed: {e}\033[0m")
    workspace = getattr(_global_signals, "workspace_hub", None)
    if workspace is not None:
        try:
            workspace.shutdown()
        except Exception as e:
            print(f"\033[91mWORKSPACE: shutdown failed: {e}\033[0m")
    island = getattr(_global_signals, "island_manager", None)
    if island is not None:
        try:
            island.shutdown()     # the switch stays on; it returns next boot
        except Exception as e:
            print(f"\033[91mISLAND: shutdown failed: {e}\033[0m")
    try:
        from modules import lumi_browser
        lumi_browser.browser().shutdown()    # her headless Chromium
    except Exception as e:
        print(f"\033[91mBROWSER: shutdown failed: {e}\033[0m")
    mcp = getattr(_global_signals, "mcp", None)
    if mcp is not None:
        try:
            mcp.shutdown()        # close every MCP stdio subprocess and HTTP client
        except Exception as e:
            print(f"\033[91mMCP: shutdown failed: {e}\033[0m")


def handle_exit(sig, frame):
    global _shutdown_started

    if multiprocessing.current_process().name != "MainProcess":
        return

    with _shutdown_lock:
        if _shutdown_started:
            return
        _shutdown_started = True

    print("\n\033[93m[System] Interrupt received, shutting down cleanly...\033[0m")

    if _global_signals:
        _global_signals.closing = True          # nothing new is said while the session is being saved
        _global_signals.speech_epoch = getattr(_global_signals, "speech_epoch", 0) + 1

    if _global_prompter:
        try:
            if not getattr(_global_prompter, "_session_saved_this_run", False):
                _global_prompter.save_session_state()
        except Exception as e:
            print(f"\033[91mSESSION: Shutdown save failed: {e}\033[0m")

    if _global_signals:
        _global_signals.terminate = True

    stop_games()
    stop_tunnel()
    time.sleep(3.0)
    os._exit(0)


signal.signal(signal.SIGINT, handle_exit)


AUDIO_MODES = {"1": "local", "2": "discord", "3": "both", "local": "local", "discord": "discord", "both": "both"}
# `python main.py` starts in PC + Discord. While you're in her Discord voice channel she
# speaks only there and the PC mic pauses (modules/audio_route.py), so nothing echoes.
DEFAULT_AUDIO_MODE = "both"


def wants_audio_menu(argv=None) -> bool:
    """--audio ask shows the routing menu instead of the default."""
    argv = sys.argv[1:] if argv is None else argv
    for i, arg in enumerate(argv):
        if arg.lower() == "--audio=ask" or (arg == "--audio" and i + 1 < len(argv) and argv[i + 1].lower() == "ask"):
            return True
    return False


def preset_audio_mode(argv=None, env=None):
    """--audio local|discord|both (or LUMI_AUDIO_MODE) skips the prompt, e.g. when Lumi is
    started from a script or a terminal tab nobody types into. None means ask as usual."""
    argv = sys.argv[1:] if argv is None else argv
    env = os.environ if env is None else env
    value = env.get("LUMI_AUDIO_MODE", "")
    for i, arg in enumerate(argv):
        if arg.startswith("--audio="):
            value = arg.split("=", 1)[1]
        elif arg == "--audio" and i + 1 < len(argv):
            value = argv[i + 1]
    return AUDIO_MODES.get(str(value).strip().lower())


def choose_audio_mode():
    preset = preset_audio_mode()
    if preset:
        print(f"\nAudio routing: {preset} (from --audio / LUMI_AUDIO_MODE)")
        return preset
    if not wants_audio_menu():
        print("\nAudio routing: PC + Discord (default; --audio local|discord|ask to change). "
              "In her voice channel she speaks only in Discord, so nothing echoes.")
        return DEFAULT_AUDIO_MODE
    print("\n=======================================================")
    print("  Lumi Audio Routing Setup")
    print("=======================================================")
    print("1. Local PC Only")
    print("2. Discord Voice Channel Only")
    print("3. Both (PC + Discord)")

    while True:
        choice = input("\nSelect audio routing (1/2/3): ").strip()
        if choice == "1":
            return "local"
        elif choice == "2":
            return "discord"
        elif choice == "3":
            return "both"
        print("Invalid choice. Please enter 1, 2, or 3.")


def start_tunnel(sio_server):
    """Start the quick tunnel if AUTO_START_TUNNEL is on. Blocks until
    cloudflared publishes its URL (up to 30 s). Returns the URL, or None
    when disabled or it failed."""
    global _global_tunnel
    if not AUTO_START_TUNNEL:
        return None
    # Only tunnel a port Lumi's remote-tier listener actually holds;
    # otherwise whatever else bound it would be put on the internet.
    if getattr(sio_server, "tunnel_port", None) != TUNNEL_PORT:
        print(f"\033[91mTUNNEL: not started — Lumi's remote-tier "
              f"listener isn't on port {TUNNEL_PORT}\033[0m")
        return None
    print(f"\033[90mTUNNEL: starting quick tunnel on port "
          f"{TUNNEL_PORT}...\033[0m")
    try:
        _global_tunnel = start_quick_tunnel(
            TUNNEL_PORT, metrics_port=TUNNEL_METRICS_PORT)
    except Exception as e:
        print(f"\033[91mTUNNEL: auto-start failed — {e}\033[0m")
        _global_tunnel = None
        return None
    return _global_tunnel.url


def print_banner(audio_mode, tunnel_url):
    print("\n=======================================================")
    print(f"  Lumi AI Ready — Audio routed to: {audio_mode.upper()}")
    print(f"  Mic: active (press \\ to toggle mute)")
    print(f"  Web client:  http://127.0.0.1:5000/")
    print(f"  Remote tier: http://127.0.0.1:{TUNNEL_PORT}/  (what tunnel visitors get)")
    print(f"  Diagnostics: http://127.0.0.1:5001/")
    print(f"  SDK:         ws://127.0.0.1:5056/ws")
    print(f"  MCP servers: Integrations page (config/mcp_servers.json)")
    if tunnel_url:
        print(f"  Public URL:  \033[96m{tunnel_url}\033[0m")
    else:
        print(f"  Public URL:  (not started — enable AUTO_START_TUNNEL "
              f"or run scripts/setup_tunnel.py quick)")
    print("=======================================================\n")


def _build_module_map(modules_list):
    """SocketIOServer expects a dict keyed by short names."""
    mapping = {}
    for m in modules_list:
        cls   = m.__class__.__name__
        if cls == "VtubeStudio":
            # Lumi's avatar keeps the old name (web controls, integrations); Lux's is beside it.
            persona = getattr(m, "persona", "lumi")
            mapping["vtube_studio" if persona == "lumi" else f"vtube_studio_{persona}"] = m
        elif cls == "AudioPlayer":
            mapping["audio_player"] = m
        elif cls == "MultiModal":
            mapping["multimodal"] = m
        elif cls == "Memory":
            mapping["memory"] = m
        elif cls == "OBSControl":
            mapping["obs"] = m
    return mapping


def main():
    global _global_signals, _global_prompter, _global_games
    from modules import single_instance
    single_instance.check_or_exit()         # a second copy can't bind the web ports
    import constants as _c
    _lite = _c.LUMI_PROFILE.lite
    print(("\033[93m" if _lite else "\033[90m") + _c.LUMI_PROFILE.boot_line() + "\033[0m")
    print("\033[90m" + lumi_platform.boot_line() + "\033[0m")   # what this OS can't do yet
    from lumi_platform import extras as _extras
    if _extras.boot_line():
        print("\033[93m" + _extras.boot_line() + "\033[0m")      # extras not installed
    selected_audio_mode = choose_audio_mode()

    signals = Signals()
    signals.audio_mode = selected_audio_mode       # audio_route: PC mic pauses while you're in her VC
    from modules import diagnostics
    diagnostics.install(signals)            # Dashboard → Diagnostics: catch errors from here on

    signals.log_hub = LogHub()
    signals.log_hub.start()

    _global_signals = signals

    # Gaming Mode survives restarts (data/gaming_mode.json).
    if gaming_mode.load_persisted():
        print("Gaming Mode is ON: models unload after each reply, "
              "Minecraft agent sleeps until ordered.")

    # MicInput spins up its own local Whisper model (~1 GB RAM, several
    # seconds of startup). Skip it entirely when audio is routed to
    # Discord only.
    mic_enabled = selected_audio_mode in ("local", "both")
    # Why the mic isn't coming, for the wake-up screen ("" when it is).
    signals.mic_off = ("not installed" if MicInput is NotInstalled
                       else "" if mic_enabled else "she listens in Discord")

    modules = [
        Memory(signals, enabled=True),
        LibraryIndexer(signals, enabled=True),
        MultiModal(signals, enabled=True),
        LocalInput(signals, enabled=True),
        ScreenLasso(signals, enabled=True),     # Circle-to-Ask: Alt+Shift+C
        PcBar(signals, enabled=True),           # PC control bar: Ctrl+Alt+C
        duet := DuetAgent(signals, enabled=True),  # background tasks (!duet)
        BriefScheduler(signals, enabled=True),  # morning / evening brief, welcome back (!brief)
        ConsolidationJob(signals, enabled=True),  # nightly memory sleep cycle (!consolidate)
        CallScheduler(signals, enabled=True),   # call mode: max length, idle ring (!call)
        ChatContext(signals, enabled=True),     # the open chat: its project's instructions, its group
        ConsoleInput(signals, enabled=True),
        MicInput(signals, enabled=mic_enabled),
        DiscordClient(signals, enabled=True, audio_mode=selected_audio_mode),
        VtubeStudio(signals, enabled=not _lite),   # Lite Mode: no VTube Studio probing
        # Lux's own VTube Studio (port 8002, constants.VTS_AVATARS); off in Lite Mode or LUMI_VTS_LUX=0.
        VtubeStudio(signals, enabled=not _lite and avatar_enabled("lux"), persona="lux"),
        BrowserController(signals, enabled=True),
        Heartbeat(signals, enabled=True),
        DuoStream(signals, enabled=True),       # Duo stream room: dead air starts Lumi and Lux talking
        StreamerMode(signals, enabled=True),    # !stream_on: read-only Twitch / YouTube chat banter
        EmotionalStateModule(signals, enabled=True),
        AmbientPerception(signals, enabled=not _lite),   # looks only while "Look at the window in front" is on (off by default)
        SelfModel(signals, enabled=True),
        SDKServer(signals, enabled=True),
        MCPRegistry(signals, enabled=True),     # MCP servers; connects in the background
        Watchdog(signals, enabled=True),
    ]
    if STREAMING_ENABLED:
        modules.append(OBSControl(signals, enabled=True))

    tts_module = TTS(signals, enabled=True, modules=modules,
                     audio_mode=selected_audio_mode)
    modules.append(tts_module)

    threads = []
    for module in modules:
        t = threading.Thread(target=module.init_event_loop, daemon=True)
        t.start()
        threads.append(t)

    prompter = Prompter(signals, modules)
    _global_prompter = prompter
    duet.attach(prompter)                  # Duet tasks use her tools; it waits until now
    set_duet_agent(duet)
    from modules import voice_hotkey       # Left + Right Alt: start or end voice mode (LUMI_VOICE_HOTKEY=0 off)
    voice_hotkey.install(signals)
    # Proactive triggers (schedule, folder, idle return): off unless LUMI_TRIGGERS=1 (modules/trigger_runtime.py)
    try:
        from modules import trigger_runtime
        trigger_runtime.start(signals)
    except Exception as _e:
        print(f"[triggers] not started: {_e}")
    # Desktop overlay events to Island (LUMI_DESKTOP_OVERLAY=1; off by default, modules/desktop_overlay.py)
    try:
        from modules import desktop_overlay
        if desktop_overlay.attach_to_island():
            print("[overlay] desktop overlay on (LUMI_DESKTOP_OVERLAY=1)")
    except Exception as _e:
        print(f"[overlay] not attached: {_e}")
    # Agent runs cut off by a restart become paused, so "continue" picks them back up (Phase 2)
    try:
        from modules import autonomous_queue
        _n = autonomous_queue.recover_on_boot()
        if _n:
            print(f"[runs] {_n} agent run(s) were cut off by a restart; they're paused.")
    except Exception as _e:
        print(f"[runs] restart recovery skipped: {_e}")

    # Multi-model roster (modules/router.py): load the small intent classifier now and
    # keep it resident, so it can sort messages inside its 200 ms budget. Not in Gaming Mode.
    try:
        from modules import router as roster_router
        import constants as _constants
        if roster_router.enabled() and not _constants.GAMING_MODE:
            roster_router.warm_classifier()
    except Exception as e:
        print(f"[Router] couldn't warm the classifier: {e}")

    # Frees the graphics card for full-screen games and while you're away (modules/resource_governor.py)
    try:
        from modules import resource_governor
        resource_governor.start(signals)
    except Exception as e:
        print(f"[governor] not started: {e}")

    # Background game agents, toggled from the web dashboard.
    _global_games = GameManager(signals)

    sio_server = SocketIOServer(
        signals,
        stt=None,
        tts=tts_module,
        llmWrapper=None,
        prompter=prompter,
        modules=_build_module_map(modules),
    )
    try:
        from modules import voice_session
        voice_session.attach_transports()
        voice_session.bind_socketio(sio_server)

        def _voice_session_tick():
            sess = voice_session.get_session()
            while True:
                try:
                    sess.tick(signals)
                except Exception:
                    pass
                time.sleep(0.5)

        threading.Thread(target=_voice_session_tick, daemon=True, name="voice-session-tick").start()
    except Exception as e:
        print(f"[voice_session] not started: {e}")
    threading.Thread(target=sio_server.run, daemon=True).start()
    try:
        from modules import activity_wiring
        activity_wiring.install(signals)   # Event API :5057, activity feed, screenshots, calendar, phone
    except Exception as e:
        print(f"[activity] not started: {e}")

    time.sleep(1.5)

    tunnel_url = start_tunnel(sio_server)
    print_banner(selected_audio_mode, tunnel_url)

    signals.system_ready = True

    signals.log_hub.emit("system", f"Lumi booting — audio mode = {selected_audio_mode}")
    _global_games.resume_if_enabled()
    IslandManager(signals).start_at_boot()   # rebuilds a stale island in the background, then starts it
    shortcuts_manager.list_shortcuts()       # Island Hub: seeds data/shortcuts.json on first run
    WorkspaceHub(signals)       # Google Calendar / Gmail / KSU mail; idle until you connect

    try:
        asyncio.run(prompter.run())
    except KeyboardInterrupt:
        print("\nShutting down companion engine...")
        try:
            if not getattr(prompter, "_session_saved_this_run", False):
                prompter.save_session_state()
        except Exception as e:
            print(f"\033[91mSESSION: Shutdown save failed: {e}\033[0m")
        signals.terminate = True
        stop_games()
        stop_tunnel()
        time.sleep(3.0)
        os._exit(0)


if __name__ == "__main__":
    multiprocessing.freeze_support()
    main()