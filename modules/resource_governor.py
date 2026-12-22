"""Give the PC back when you need it, without being asked (docs/performance.md).

One thread looks every few seconds (well under a millisecond) at what you're doing:

    game     a full-screen app has been in front for a few seconds: Lumi's idle models leave the graphics card
             and later replies hold theirs for GAME_KEEP_ALIVE only. Voice and chat keep working.
    away     no mouse or keyboard for AWAY_MIN: her idle models leave the graphics card
    active   anything else. The small routing model comes back if a bigger one had pushed it out, once
             there is room for it; without it every unclear message waits out its 200 ms budget for nothing.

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
CLASSIFIER_EVERY_S = 60.0
ROOM_GB = 1.0                       # left free on the card after bringing the routing model back

_current: Optional["Governor"] = None


def enabled() -> bool:
    return os.environ.get("LUMI_GOVERNOR", "1") != "0"


def mode() -> str:
    return _current.mode if _current is not None else "active"


def keep_alive(default):
    """How long a model stays after a reply right now. gaming_mode.keep_alive asks this for every chat call."""
    return GAME_KEEP_ALIVE if mode() == "game" and default != 0 else default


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


def _full(name: str) -> str:
    return name if ":" in name else name + ":latest"


def loaded() -> List[Dict[str, Any]]:
    import requests
    from modules.router import OLLAMA
    try:
        return requests.get(f"{OLLAMA}/api/ps", timeout=2).json().get("models") or []
    except (requests.RequestException, ValueError):
        return []


def _unload(name: str) -> bool:
    from modules.model_manager import ModelManager
    return ModelManager().unload(name)[0]


def vram_free_gb() -> Optional[float]:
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
        self.mode, self.freed = "active", []
        self._seen = 0
        self._due = False
        self._classifier_at = clock()

    def busy(self) -> bool:
        s = self.signals
        return any(bool(getattr(s, k, False)) for k in ("AI_thinking", "duo_thinking", "automation_active", "call_active"))

    def wanted(self) -> str:
        if self._full():
            return "game"
        return "away" if self._idle() >= AWAY_MIN * 60 else "active"

    def tick(self) -> str:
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
            self.freed = self.release()
        if self.mode == "active" and self._clock() - self._classifier_at >= CLASSIFIER_EVERY_S:
            self._classifier_at = self._clock()
            self.restore_classifier()
        return self.mode

    def release(self) -> List[str]:
        """Take Lumi's own models off the graphics card."""
        mine = self._models()
        return [m["name"] for m in self._ps() if _full(m.get("name", "")) in mine and self._unload(m["name"])]

    def restore_classifier(self) -> bool:
        from modules import gaming_mode, router
        if not router.enabled() or gaming_mode.is_enabled() or self.busy():
            return False
        name, there = _full(router.classifier_model()), self._ps()
        if any(_full(m.get("name", "")) == name for m in there):
            return False
        free = self._free()
        if free is None or free < 1.4 + ROOM_GB:                 # loading it would push the bigger one out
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
