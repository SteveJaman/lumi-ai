"""Give the PC back when you need it, without being asked (docs/performance.md).

One thread looks every few seconds (well under a millisecond) at what you're doing:

    game     a full-screen app has been in front for a few seconds: Lumi's idle models leave the graphics card
             and later replies hold theirs for GAME_KEEP_ALIVE only. Voice and chat keep working. While you are talking with
             her (TALK_S) the model she talks with stays where it is: loading it again costs 6 s and a rereading of the talk.
    away     no mouse or keyboard for AWAY_MIN: her idle models leave the graphics card
    active   anything else. The small routing model comes back if a bigger one had pushed it out, once
             there is room for it; without it every unclear message waits out its 200 ms budget for nothing.

While a game is in front and the model doesn't fit beside it (or Gaming Mode is on) a reply also shares the work differently:
`options()` keeps about 70% of a model's layers on the graphics card and gives the rest to the processor, so the game gets
the card back between them. It writes at a third of the speed then, so with room for all of it, all of it is on the card.
A model that is loaded is never loaded again for another share. And work nobody is waiting for (`in_background`) steps aside for a reply.

And the card is never left overfull (`make_room`). With no graphics memory to spare Windows moves the model in and out
of normal memory all the time, and a reply that takes 2 s takes minutes. Lumi's small models leave first, also while she
is answering; if that isn't enough the big one is loaded again, a little lighter, once she's done.

Only models Lumi is set up to use are touched, never one that is answering, and never one something else on
this PC loaded. Gaming Mode (modules/gaming_mode.py) stays the stricter switch you turn on yourself.
LUMI_GOVERNOR=0 turns this off (off in tests). `snapshot()` is what `!perf` and GET /api/performance show.
"""
from __future__ import annotations

import os
import threading
import time
from typing import Any, Callable, Dict, List, Optional, Set

TICK_S = 5.0
ENTER, LEAVE = 2, 3                 # looks in a row before the mode changes, so an alt-tab doesn't reload models
AWAY_MIN = 15.0
GAME_KEEP_ALIVE = "30s"
TALK_S, TALK_KEEP_ALIVE = 180.0, "3m"      # you're talking with her until this long after her last answer; how long her model stays then, in a game too
GAME_SHARE = 0.7                    # of a model's layers on the card during a game (docs/performance.md); LUMI_GAME_SHARE
SHARE_FROM_GB = 3.0                 # smaller models are done too soon to matter
MIN_CORES = 6                       # with fewer real cores the processor's part would slow the reply down
BACKGROUND_WAIT_S, BACKGROUND_TRIES = 90.0, 3
CLASSIFIER_EVERY_S = 60.0
LOAD_TRIES_S = (20.0, 30.0, 90.0)   # a load that hangs is dropped and started again (it takes 5 to 8 s when all is well)
TIGHT_GB, TIGHT_SHARE = 0.5, 0.9    # less than this left on the card with all of a model on it: a tenth of its layers stays off
LOW_GB, LOW_LOOKS = 0.35, 2         # less than this free, this many looks in a row: the card is overfull
LIGHTER_S = 1800.0                  # how long a model that didn't fit is loaded lighter
TALK_EVERY_S = 45.0                 # how often she looks whether the model she talks with is still there (stay_ready)
PER_LAYER_SHARE = 0.7               # Gemma's E models keep a table of theirs in normal memory: 4.3 of gemma4:e4b's 6.1 GB reach the card
ROOM_GB = 1.0                       # left free on the card after bringing the routing model back

_current: Optional["Governor"] = None


def enabled() -> bool:
    return os.environ.get("LUMI_GOVERNOR", "1") != "0"


def mode() -> str:
    return _current.mode if _current is not None else "active"


def keep_alive(default):
    """How long a model stays after a reply right now. gaming_mode.keep_alive asks this for every chat call."""
    if mode() != "game" or default == 0:
        return default
    return TALK_KEEP_ALIVE if _current.talking() else GAME_KEEP_ALIVE


def lumis_models() -> Set[str]:
    """Every local model Lumi's settings name: the roster, the agent tiers, and the ones that look at pictures."""
    import constants
    from modules import router
    names = {e.model for e in router.roster().values()} | {router.classifier_model(), constants.MODEL_NAME, constants.FAST_MODEL_NAME}
    try:
        from modules.harness import config
        names |= {*config.daily_models(), *config.coding_models(), *config.deep_models(), config.game_model()}
    except Exception:
        pass
    try:
        from modules import screen_context, vision_click
        names |= {screen_context.VISION_MODEL, vision_click.REFLEX_MODEL}
    except Exception:
        pass
    return {_full(n) for n in names if n}


def small_models() -> Set[str]:
    """The routing and the embedding model: quick to load again, and nothing stops without them."""
    from modules import researcher, router
    return {_full(router.classifier_model()), _full(researcher.EMBED_MODEL)}


def _full(name: str) -> str:
    return name if ":" in name else name + ":latest"


def loaded() -> List[Dict[str, Any]]:
    import requests
    from modules.router import OLLAMA
    try:
        return requests.get(f"{OLLAMA}/api/ps", timeout=2).json().get("models") or []
    except (requests.RequestException, ValueError):
        return []


_shape_cache: Dict[str, Optional[tuple]] = {}


def _shape(model: str) -> Optional[tuple]:
    """(layers, size in GB) of an installed model, or None."""
    if model not in _shape_cache:
        import requests
        from modules.router import OLLAMA
        try:
            info = requests.post(f"{OLLAMA}/api/show", json={"model": model}, timeout=5).json().get("model_info") or {}
            layers = next((int(v) for k, v in info.items() if k.endswith(".block_count") and ".vision." not in k), 0)
            size = next((m["size"] for m in requests.get(f"{OLLAMA}/api/tags", timeout=5).json()["models"] if m["name"] == _full(model)), 0)
        except (requests.RequestException, ValueError, KeyError, TypeError):
            return None                                          # not remembered: ask again next time
        if any(k.endswith(".embedding_length_per_layer_input") for k in info):
            size *= PER_LAYER_SHARE
        _shape_cache[model] = (layers, size / 1e9) if layers and size else None
    return _shape_cache[model]


def _cores() -> int:
    import psutil
    return psutil.cpu_count(logical=False) or 1


def in_game() -> bool:
    import constants
    return mode() == "game" or bool(constants.GAMING_MODE)


def crowded() -> bool:
    """A game is in front and the small routing model isn't loaded: loading it now would push the talk model off the card."""
    from modules import router
    return _current is not None and mode() == "game" and not is_loaded(router.classifier_model())


def running() -> bool:
    return _current is not None


def needs_lighter(model: str, light: str) -> bool:
    """Should `light` answer instead of `model`? In a game that leaves no room for all of `model` (split with the processor it
    writes 7 tokens a second). Once `light` is there it stays for the talk, also while you look at another window or the
    game's memory shrinks a little: going back and forth would load a model at every switch. The game closed: `model`."""
    if _current is None or _full(model) == _full(light):
        return False
    there = {_full(m.get("name", "")): m for m in _current._ps()}
    if _full(light) in there:
        return in_game() or _current.no_room_for(model)
    m = there.get(_full(model))
    if m and int(m.get("size_vram") or 0) >= int(m.get("size") or 0) * 0.99:      # all of it on the card
        return False
    return in_game() and _current.no_room_for(model)


_own_page_until = 0.0


def own_page_full(on: bool, seconds: float = 40.0) -> None:
    """The Game Room fills this PC's screen (its page says so with every look at the match). That's Lumi's own page, not a
    game that needs the card, and she's the one who has to think."""
    global _own_page_until
    _own_page_until = time.monotonic() + seconds if on else 0.0


def options(model: str, opts: Optional[dict]) -> Optional[dict]:
    """The options a local call really goes out with. OllamaClient.chat asks this for every one.

    num_ctx: at least what the model is already loaded with (another number makes Ollama load it all over again), and
    chat's own size when the caller named none, instead of Ollama's default, which reserves graphics memory for nothing.
    num_gpu: during a game that leaves no room for all of it, about GAME_SHARE of the layers. Never for a model that is loaded:
    a call that names none keeps it as it is, another number loads it again (6 s, and the whole talk is read again)."""
    if _current is None:
        return opts
    import constants
    from modules import router
    out, there = dict(opts or {}), None
    if _full(model) != _full(router.classifier_model()):
        there = next((m for m in _current._ps() if _full(m.get("name", "")) == _full(model)), None)
        out["num_ctx"] = max(int(out.get("num_ctx") or 0), int((there or {}).get("context_length") or 0)) or constants.MAIN_NUM_CTX
        if there is None and "num_gpu" not in out and not in_game() and _current.no_room_for(model):
            out["num_gpu"] = round((_shape(model)[0] + 1) * TIGHT_SHARE)
    if in_game() and "num_gpu" not in out and there is None and (constants.GAMING_MODE or not _current.fits(model)):
        try:
            share = float(os.environ.get("LUMI_GAME_SHARE", GAME_SHARE))
        except ValueError:
            share = GAME_SHARE
        shape = _shape(model) if 0 <= share < 1 and _cores() >= MIN_CORES else None
        if shape and shape[1] >= SHARE_FROM_GB:
            out["num_gpu"] = round((shape[0] + 1) * share)
            _current.shared.add(_full(model))
    return out


def is_loaded(model: str) -> bool:
    return any(_full(m.get("name", "")) == _full(model) for m in (_current._ps() if _current is not None else loaded()))


def wake(model: str, keep: Any = "10m") -> bool:
    """Loads a local model before it's needed, and starts over when the load hangs. With the card almost full (a game, a
    browser) Ollama sometimes stops halfway through one for minutes; the next try usually takes seconds. From the second
    try on, or when there's hardly any room to begin with, a few layers go to the processor. Calls that name no num_gpu
    afterwards keep the model as it is. False: nothing to do here, or it never loaded, which the call itself will report."""
    if _current is None or is_loaded(model):
        return False
    shape = _shape(model)
    if not shape:                                                # a cloud model, or Ollama isn't there
        return False
    import requests
    from modules.router import OLLAMA
    for n, seconds in enumerate(LOAD_TRIES_S):
        if n and is_loaded(model):                               # it got there just as we hung up: other options would load it again
            return True
        opts = options(model, {}) or {}
        if n and "num_gpu" not in opts and _cores() >= MIN_CORES:
            opts["num_gpu"] = round((shape[0] + 1) * TIGHT_SHARE)
        try:
            return requests.post(f"{OLLAMA}/api/generate", json={"model": model, "keep_alive": keep, "stream": False, "options": opts},
                                 timeout=(5, seconds)).ok
        except requests.ReadTimeout:                             # hanging up makes Ollama drop the load
            print(f"[governor] {model} was still loading after {seconds:.0f} s" + ("; starting over" if n + 1 < len(LOAD_TRIES_S) else ""))
            time.sleep(1.0)
        except requests.RequestException:
            return False
    return False


STAY = "10m"


def touch(model: str, keep: str) -> bool:
    """A loaded model stays for `keep` from now. Nothing is written or read."""
    import requests
    from modules.router import OLLAMA
    try:
        return requests.post(f"{OLLAMA}/api/generate", json={"model": model, "keep_alive": keep, "stream": False,
                                                             "options": options(model, {}) or {}}, timeout=(5, 20)).ok
    except requests.RequestException:
        return False


def looker(default: str) -> str:
    """The model for a look at the screen: `default`, unless it isn't loaded and the agent's own model, which is, can
    see too. Then that one looks: swapping both in and out costs more than the look (docs/performance.md)."""
    if _current is None:
        return default
    from modules.harness import config
    from modules.llm_providers import OllamaClient
    from modules.router import OLLAMA
    there = {_full(m.get("name", "")) for m in _current._ps()}
    if _full(default) in there:
        return default
    return next((m for m in config.daily_models() if _full(m) in there and "vision" in (OllamaClient(OLLAMA).capabilities(m) or ())), default)


def in_background(chat: Callable) -> Callable:
    """`chat` for work nobody is waiting for (reflection, summaries, consolidation). The card does one thing at a time,
    so a summary under way used to hold your reply up until it was written. It waits while she is answering, stops when
    a reply starts, and starts over afterwards; the last try runs to the end so nothing is put off for good."""
    if _current is None:
        return chat
    gov = _current

    def run(*args, **kw):
        for n in range(BACKGROUND_TRIES):
            until = gov._clock() + BACKGROUND_WAIT_S
            while gov.answering() and gov._clock() < until:
                time.sleep(0.25)
            stopped = []

            def go_on(_piece):
                if gov.answering():
                    stopped.append(1)
                    return False

            if n == BACKGROUND_TRIES - 1:
                resp = chat(*args, **kw)
            else:
                mine = dict(kw, on_text=go_on)
                if kw.get("on_thinking"):                  # it stops while thinking too, not only while writing
                    mine["on_thinking"] = lambda p: go_on(p) if gov.answering() else kw["on_thinking"](p)
                resp = chat(*args, **mine)
            if not stopped:
                return resp
        return resp
    return run


def _unload(name: str) -> bool:
    from modules.model_manager import ModelManager
    return ModelManager().unload(name)[0]


def vram_free_gb() -> Optional[float]:
    try:                                                         # the driver itself, in microseconds, where its library is installed
        import pynvml
        pynvml.nvmlInit()
        return pynvml.nvmlDeviceGetMemoryInfo(pynvml.nvmlDeviceGetHandleByIndex(0)).free / 2**30
    except Exception:                                            # noqa: BLE001 - not installed, or no NVIDIA card
        pass
    import subprocess
    try:
        out = subprocess.run(["nvidia-smi", "--query-gpu=memory.free", "--format=csv,noheader,nounits"], capture_output=True,
                             text=True, timeout=5, creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0)).stdout
        return float(out.split()[0]) / 1024
    except (OSError, ValueError, IndexError, subprocess.SubprocessError):
        return None


class Governor:
    def __init__(self, signals=None, *, fullscreen: Callable[[], bool] = None, idle: Callable[[], float] = None,
                 ps=loaded, unload=_unload, warm=None, free=vram_free_gb, models=lumis_models, clock=time.monotonic):
        from modules import automation_stop, phone_relay, router
        self.signals = signals
        self._full, self._idle = fullscreen or automation_stop.fullscreen_foreground, idle or phone_relay.idle_seconds
        self._ps, self._unload, self._free, self._models, self._clock = ps, unload, free, models, clock
        self._warm = warm or router.warm_classifier
        self._wake, self._touch = wake, touch
        self.mode, self.freed = "active", []
        self.shared: Set[str] = set()                            # loaded partly on the processor, for a game
        self._talked_at = float("-inf")
        self._seen = 0
        self._due = False
        self._low = 0
        self.lighter: Dict[str, float] = {}                      # models that turned out too big for the card, until when
        self._classifier_at = clock()
        self._talk_at = clock()
        self._waking = False

    def busy(self) -> bool:
        s = self.signals
        return any(bool(getattr(s, k, False)) for k in ("AI_thinking", "duo_thinking", "automation_active", "call_active"))

    def answering(self) -> bool:
        return any(bool(getattr(self.signals, k, False)) for k in ("AI_thinking", "duo_thinking"))

    def talking(self) -> bool:
        """You two are in the middle of a talk: she's answering, you're speaking, or either was a moment ago."""
        if self.answering() or getattr(self.signals, "human_speaking", False):
            self._talked_at = self._clock()
        return self._clock() - self._talked_at < TALK_S

    def fits(self, model: str) -> bool:
        """Is there room for all of a model that isn't loaded, beside what's on the card now? Not known: no."""
        return self._free() is not None and not self.no_room_for(model)

    def wanted(self) -> str:
        if self._full() and time.monotonic() >= _own_page_until:
            return "game"
        return "away" if self._idle() >= AWAY_MIN * 60 else "active"

    def no_room_for(self, model: str) -> bool:
        """Would the whole of a model that isn't loaded leave next to nothing on the card? Ollama can't tell: it doesn't count
        what other programs hold. A big model that is there now would make way."""
        shape = _shape(model)
        if not shape or shape[1] < SHARE_FROM_GB or _cores() < MIN_CORES:
            return False
        if self.lighter.get(_full(model), 0.0) > self._clock():
            return True
        free = self._free()
        if free is None:
            return False
        free += sum(v for v in (int(m.get("size_vram") or 0) / 2**30 for m in self._ps()) if v >= SHARE_FROM_GB)
        return free - shape[1] * 1e9 / 2**30 * 1.08 < TIGHT_GB

    def make_room(self) -> List[str]:
        """The card is overfull while a big model of hers is on it: her small ones leave. None there: the big one, between two
        answers, and it comes back lighter. Returns what left."""
        there = [(_full(m.get("name", "")), int(m.get("size_vram") or 0) / 2**30, m) for m in self._ps()]
        free = self._free() if any(gb >= SHARE_FROM_GB for _, gb, _ in there) else None
        self._low = self._low + 1 if free is not None and free < LOW_GB else 0
        if self._low < LOW_LOOKS:
            return []
        self._low, mine = 0, self._models() | small_models()
        big = [x for x in there if x[0] in mine and x[1] >= SHARE_FROM_GB]
        if not big:
            return []
        gone = [n for n, gb, _ in there if n in mine and gb < SHARE_FROM_GB and self._unload(n)]
        if not gone and not self.busy() and not getattr(self.signals, "human_speaking", False):    # not while you talk: your answer would wait for it
            for n, gb, m in big:
                if gb * 2**30 >= int(m.get("size") or 0) * 0.99:     # all of it on the card
                    self.lighter[n] = self._clock() + LIGHTER_S
                    gone += [n] if self._unload(n) else []
                    self._talk_at = float("-inf")          # back at once, lighter, not at your next sentence
        if gone:
            self._classifier_at = self._clock()
            print(f"[governor] the graphics card was full ({free:.1f} GB left): {', '.join(gone)} made room")
        return gone

    def tick(self) -> str:
        self.make_room()
        talking = self.talking()
        want = self.wanted()
        self._seen = 0 if want == self.mode else self._seen + 1
        if self._seen >= (LEAVE if self.mode == "game" else ENTER):
            self._seen, self.mode = 0, want
            self.freed = []
            self._due = want in ("game", "away")
            if want == "active":
                self._classifier_at = float("-inf")              # you're back: the routing model too, on this look
            self._say(want)
        if self._due and self.mode in ("game", "away") and not self.busy():
            self._due = False                                    # an answer under way finishes first
            keep = self.staying() if talking and self.mode == "game" else set()
            self.freed = self.release(self._models() - keep) if keep else self.release()
        if self.shared and not in_game() and not self.busy() and not talking:      # the game is over: whole on the card again next time
            self.release(self.shared)
            self.shared = set()
        if self.mode == "active" and self._clock() - self._classifier_at >= CLASSIFIER_EVERY_S:
            self._classifier_at = self._clock()
            self.restore_classifier()
        if self.mode == "active" and self._clock() - self._talk_at >= TALK_EVERY_S:
            self._talk_at = self._clock()
            self.stay_ready()
        return self.mode

    def staying(self) -> Set[str]:
        """What stays loaded when a game comes to the front during a talk: her talk model and the one that looks up memories,
        unless the card is about full."""
        from modules import researcher
        free = self._free()
        return {_full(n) for n in (self.talk_model(), researcher.EMBED_MODEL) if n} if free is not None and free >= LOW_GB else set()

    def talk_model(self) -> str:
        """The local model she answers you with, or "" for a cloud one."""
        from modules import router
        m = router.duo_model() if router.enabled() else None
        return m.model if m is not None else ""

    def stay_ready(self) -> bool:
        """You're at the PC and she can hear you: the model she talks with stays loaded, or your first sentence after a quiet
        while waits 12 s for it (docs/natural-talk.md). Not with the mic off, in a game, or when it wouldn't fit."""
        from modules import duet_agent, gaming_mode
        if (os.environ.get("LUMI_STAY_READY", "1") == "0" or self._waking
                or not getattr(getattr(self.signals, "mic_input", None), "is_listening", False)
                or gaming_mode.is_enabled() or self.busy() or duet_agent.working()):
            return False
        name = self.talk_model()
        if not name or any(int(m.get("size_vram") or 0) / 2**30 >= SHARE_FROM_GB for m in self._ps() if _full(m.get("name", "")) != _full(name)):
            return False                                         # another big model has the card: it's being used
        lighter = self.lighter.get(_full(name), 0.0) > self._clock()      # it left to come back with fewer layers
        if not lighter and not any(_full(m.get("name", "")) == _full(name) for m in self._ps()) and self.no_room_for(name):
            return False
        self._waking = True
        threading.Thread(target=self._hold, args=(name,), name="lumi-stay-ready", daemon=True).start()
        return True

    def _hold(self, name: str) -> None:
        try:
            if is_loaded(name):
                self._touch(name, STAY)
            else:
                self._wake(name, STAY)
        finally:
            self._waking = False

    def release(self, only: Optional[Set[str]] = None) -> List[str]:
        """Take Lumi's own models off the graphics card."""
        mine = self._models() & only if only is not None else self._models()
        return [m["name"] for m in self._ps() if _full(m.get("name", "")) in mine and self._unload(m["name"])]

    def may_load_classifier(self) -> bool:
        """It isn't loaded, nothing else has the card, and there's room beside what is."""
        from modules import duet_agent, gaming_mode, router
        if not router.enabled() or gaming_mode.is_enabled() or self.busy() or duet_agent.working():
            return False
        name, there = _full(router.classifier_model()), self._ps()
        if any(_full(m.get("name", "")) == name for m in there):
            return False
        free = self._free()
        return free is not None and free >= 1.4 + ROOM_GB        # less, and loading it would push the bigger one out

    def restore_classifier(self) -> bool:
        if not self.may_load_classifier():
            return False
        self._warm()
        return True

    def _say(self, want: str) -> None:
        from modules.log_hub import emit
        try:
            emit(self.signals, "system", {"game": "a full-screen app is in front: models leave the graphics card",
                                          "away": "you've been away a while: models leave the graphics card",
                                          "active": "back to normal"}[want])
        except Exception:
            pass

    def run(self) -> None:
        while not getattr(self.signals, "terminate", False):
            try:
                self.tick()
            except Exception as e:                               # noqa: BLE001 - never takes Lumi down
                print(f"[governor] {type(e).__name__}: {e}")
            time.sleep(TICK_S)


def start(signals) -> Optional[Governor]:
    global _current
    if not enabled():
        return None
    _current = Governor(signals)
    threading.Thread(target=_current.run, name="lumi-governor", daemon=True).start()
    return _current


# ── what `!perf` shows ──
def snapshot(seconds: float = 1.0) -> Dict[str, Any]:
    """This Lumi, every process under it, and Ollama: CPU (of the whole PC), memory, and models on the card."""
    import psutil
    me = psutil.Process()
    kids = me.children(recursive=True)
    island = {c.pid for c in kids if "lumi-island" in c.name().lower()}
    island |= {g.pid for c in kids if c.pid in island for g in c.children(recursive=True)}
    groups = {"Lumi": [me] + [c for c in kids if c.pid not in island], "Island": [c for c in kids if c.pid in island],
              "Ollama": [p for p in psutil.process_iter(["name"]) if (p.info["name"] or "").lower().startswith(("ollama", "llama-server"))]}

    def cpu(ps):
        t = 0.0
        for p in ps:
            try:
                t += sum(p.cpu_times()[:2])
            except psutil.Error:
                pass
        return t

    def rss(ps):
        t = 0
        for p in ps:
            try:
                t += p.memory_info().rss
            except psutil.Error:
                pass
        return t

    a, t0 = {k: cpu(v) for k, v in groups.items()}, time.monotonic()
    time.sleep(seconds)
    span = max(time.monotonic() - t0, 1e-3) * (psutil.cpu_count() or 1)
    free = vram_free_gb()
    return {"mode": mode(), "groups": [{"name": k, "processes": len(v), "cpu_pct": round((cpu(v) - a[k]) / span * 100, 1),
                                        "memory_mb": round(rss(v) / 1e6)} for k, v in groups.items()],
            "models": [{"name": m.get("name"), "vram_gb": round(m.get("size_vram", 0) / 1e9, 1)} for m in loaded()],
            "vram_free_gb": None if free is None else round(free, 1), "pc_cpu_pct": psutil.cpu_percent(None)}


def report() -> str:
    s = snapshot()
    lines = [f"{g['name']}: {g['cpu_pct']}% CPU, {g['memory_mb']} MB" for g in s["groups"]]
    on = ", ".join(f"{m['name']} ({m['vram_gb']} GB)" for m in s["models"]) or "none"
    tail = "" if s["vram_free_gb"] is None else f", {s['vram_free_gb']} GB free"
    why = {"game": "A full-screen app is in front, so I'm staying light.", "away": "You were away, so I'm resting.", "active": ""}[s["mode"]]
    return "\n".join(lines + [f"Models on the graphics card: {on}{tail}"] + ([why] if why else []))
