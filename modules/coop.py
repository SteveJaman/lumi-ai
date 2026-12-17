"""Co-op Minecraft (v1.2): Lumi plays alongside you with a goal of her own.

With co-op on, Lumi (this process, not the game agent) keeps one goal of her own, such as
"get an iron pickaxe", as a short plan of ordinary orders ("get some wood", "make a stone
pickaxe", ...). She chooses the next order from what the game tells her: the Minecraft
agent's 30 s status line and its events (order done or failed, a death, diamonds, a house).
Each order goes to the agent through the same inbox as your orders
(`GameManager.send_directive`, so bot.js's token check applies), and her progress shows in
one chat card (modules/chat_cards.py, kind "coop") with Stop and Skip step.

Rules, in order, each time the game reports something:
  - your own order comes first: while the agent works on an order that isn't hers, she waits;
  - a death holds her plan for DEATH_HOLD_S (the agent goes back for the items first);
  - low health, hunger or an emergency (drowning, lava) holds it too;
  - her order finished: next step; failed: once more, then she skips that step;
  - her order went missing (no done or failed after ORDER_LOST_S): sent again (counts as a try);
  - at most one order every ORDER_GAP_S, nothing while the game is off;
  - the plan done: the card says so and she picks the next goal she hasn't done yet.

Co-op off (the default; `!coop on`) changes nothing anywhere: `observe` returns at once and
no order is sent. `LUMI_COOP=0` keeps it off whatever was saved. No model calls: the goals,
plans and choices are rules, so the chat model is never kept busy. State in
data/tasks/coop_state.json.

The agent (plugin/minecraft_bot.py) and bot.js (sdk/examples/minecraft/) are unchanged:
this reads what they already send over the SDK and sends what the Games page already can.
"""
from __future__ import annotations

import json
import os
import re
import threading
import time
from typing import Any, Callable, Dict, List, Optional

from constants import DATA_ROOT

DEATH_HOLD_S = 90.0
ORDER_GAP_S = 20.0
ORDER_LOST_S = 180.0
MIN_HEALTH = 8.0
MIN_FOOD = 6.0
MAX_TRIES = 2
CARD_ID = "coop-minecraft"
GAME = "minecraft"
AGENT_CLIENT = "MinecraftAgent"

# Her goals: (label, plan). Every step is an order the agent's own parser understands
# (tests/test_coop.py checks that against plugin.minecraft_bot._parse_order).
GOALS: Dict[str, Dict[str, Any]] = {
    "iron_pickaxe": {"label": "Get an iron pickaxe",
                     "steps": ["get some wood", "make a stone pickaxe", "make a furnace",
                               "mine for iron", "make an iron pickaxe"]},
    "house": {"label": "Build us a house", "steps": ["get some wood", "build a house"]},
    "diamonds": {"label": "Find diamonds", "steps": ["make an iron pickaxe", "get some coal",
                                                     "get 3 diamonds"]},
    "torches": {"label": "Light up the mine", "steps": ["get some coal", "make torches", "go mining"]},
    "bed": {"label": "Set up a bed", "steps": ["make a bed", "go home"]},
}
GOAL_ORDER = ("iron_pickaxe", "house", "diamonds", "torches", "bed")

_ORDER_LINE = re.compile(r"Your player's current order:\s*\"([^\"]+)\"", re.I)
_HEALTH = re.compile(r"health\s+([\d.]+)\s*/\s*20", re.I)
_FOOD = re.compile(r"hunger\s+([\d.]+)\s*/\s*20", re.I)
_EMERGENCY = re.compile(r"\b(?:drowning|lava|emergency|suffocat)", re.I)
_QUOTED = re.compile(r"\"([^\"]+)\"")


def env_allows() -> bool:
    return os.environ.get("LUMI_COOP", "1").strip().lower() not in ("0", "false", "off", "no")


def state_path() -> str:
    return os.path.join(DATA_ROOT, "tasks", "coop_state.json")


def _norm(text: str) -> str:
    return " ".join(str(text or "").lower().split())


def parse_status(text: str) -> Dict[str, Any]:
    """What the agent's silent status line says: health, food, emergency, the current order
    (quoted text, "" for none; following or staying put aren't orders)."""
    t = str(text or "")
    m = _ORDER_LINE.search(t)
    h, f = _HEALTH.search(t), _FOOD.search(t)
    return {"order": m.group(1) if m else "",
            "health": float(h.group(1)) if h else None,
            "food": float(f.group(1)) if f else None,
            "emergency": bool(_EMERGENCY.search(t)),
            "night": ", night," in t}


def pick_goal(text: str) -> Optional[str]:
    """A goal key from free text ("diamonds", "iron pickaxe", "build a house"), or None."""
    t = _norm(text)
    if not t:
        return None
    if t.replace(" ", "_") in GOALS:
        return t.replace(" ", "_")
    for key, g in GOALS.items():
        words = set(re.findall(r"[a-z]+", g["label"].lower())) | set(key.split("_"))
        words -= {"get", "an", "a", "the", "us", "up", "set", "find", "build", "light"}
        if any(w in t.split() or w.rstrip("s") in t for w in words):
            return key
    return None


class Coop:
    """One co-op session. `send(order)` hands an order to the game (raises on failure),
    `active()` says whether the game is on, `clock()` is the time."""

    def __init__(self, send: Optional[Callable[[str], Any]] = None,
                 active: Optional[Callable[[], bool]] = None,
                 clock: Callable[[], float] = time.time, path: Optional[str] = None):
        self._send = send
        self._active = active
        self.clock = clock
        self.path = path
        self.lock = threading.RLock()
        self.state: Dict[str, Any] = self._load()

    # ---- state ----
    def _default(self) -> Dict[str, Any]:
        return {"on": False, "goal": "", "custom": [], "step": 0, "tries": 0, "pending": "",
                "sent_at": 0.0, "hold_until": 0.0, "waiting": "", "done_goals": [], "log": []}

    def _file(self) -> str:
        return self.path or state_path()

    def _load(self) -> Dict[str, Any]:
        st = self._default()
        try:
            with open(self._file(), encoding="utf-8") as f:
                got = json.load(f)
            if isinstance(got, dict):
                st.update({k: got[k] for k in st if k in got})
        except (OSError, ValueError):
            pass
        return st

    def _save(self) -> None:
        path = self._file()
        try:
            os.makedirs(os.path.dirname(path), exist_ok=True)
            tmp = path + ".tmp"
            with open(tmp, "w", encoding="utf-8") as f:
                json.dump(self.state, f, indent=1)
            os.replace(tmp, path)
        except OSError:
            pass

    def on(self) -> bool:
        return bool(self.state.get("on")) and env_allows()

    def steps(self) -> List[str]:
        if self.state.get("custom"):
            return list(self.state["custom"])
        g = GOALS.get(self.state.get("goal") or "")
        return list(g["steps"]) if g else []

    def goal_label(self) -> str:
        if self.state.get("custom"):
            return self.state["custom"][0][:1].upper() + self.state["custom"][0][1:]
        g = GOALS.get(self.state.get("goal") or "")
        return g["label"] if g else ""

    def _note(self, text: str) -> None:
        self.state["log"] = (self.state.get("log") or [])[-7:] + [text]

    # ---- controls ----
    def turn_on(self, goal_text: str = "") -> str:
        if not env_allows():
            return "Co-op is switched off (LUMI_COOP=0)."
        with self.lock:
            self.state.update(on=True, waiting="")
            if goal_text.strip():
                msg = self._set_goal(goal_text)
                if msg.startswith("I don't"):
                    self.state["on"] = False
                    self._save()
                    return msg
            elif not self.state.get("goal") and not self.state.get("custom"):
                self._next_goal()
            self._note("co-op on")
            self._save()
        self.card()
        return f"Co-op on. My goal: {self.goal_label().lower()}."

    def turn_off(self) -> str:
        with self.lock:
            was = self.state.get("on")
            self.state.update(on=False, pending="", waiting="")
            self._note("co-op off")
            self._save()
        self.card()
        return "Co-op off. I'll just play near you again." if was else "Co-op was already off."

    def _set_goal(self, text: str) -> str:
        key = pick_goal(text)
        if key:
            self.state.update(goal=key, custom=[], step=0, tries=0, pending="")
            return f"New goal: {GOALS[key]['label'].lower()}."
        order = " ".join(text.split())[:120]
        try:
            from modules import game_orders
            ok = game_orders._parse(order) is not None
        except Exception:
            ok = False
        if not ok:
            return f"I don't know how to make \"{order}\" a goal in the game."
        self.state.update(goal="", custom=[order], step=0, tries=0, pending="")
        return f"New goal: {order}."

    def set_goal(self, text: str) -> str:
        with self.lock:
            msg = self._set_goal(text)
            self._save()
        self.card()
        return msg

    def skip(self) -> str:
        with self.lock:
            if not self.on():
                return "Co-op is off."
            st = self.steps()
            if self.state["step"] < len(st):
                self._note(f"skipped: {st[self.state['step']]}")
            self._advance()
            self._save()
        self.card()
        return "Skipped that step."

    def _advance(self) -> None:
        self.state.update(step=self.state["step"] + 1, tries=0, pending="", sent_at=0.0)
        if self.state["step"] >= len(self.steps()):
            label = self.goal_label()
            if self.state.get("goal"):
                self.state["done_goals"] = (self.state.get("done_goals") or [])[-10:] + [self.state["goal"]]
            self._note(f"goal done: {label}")
            self._next_goal()

    def _next_goal(self) -> None:
        done = set(self.state.get("done_goals") or [])
        nxt = next((k for k in GOAL_ORDER if k not in done), None)
        if nxt is None:                               # every goal done once: start over
            self.state["done_goals"] = []
            nxt = GOAL_ORDER[0]
        self.state.update(goal=nxt, custom=[], step=0, tries=0, pending="", sent_at=0.0)

    # ---- the game talks ----
    def observe(self, kind: str = "", text: str = "") -> Optional[str]:
        """A status line (kind "") or an event (order_done, order_failed, death, diamond,
        house, milestone ...) from the Minecraft agent. Returns the order sent, if any.
        Co-op off: returns None and does nothing else."""
        if not self.on():
            return None
        with self.lock:
            sent = self._decide(kind or "", text or "")
            self._save()
        self.card()
        return sent

    def _mine(self, quoted_text: str) -> bool:
        return bool(self.state.get("pending")) and _norm(quoted_text) == _norm(self.state["pending"])

    def _decide(self, kind: str, text: str) -> Optional[str]:
        now = self.clock()
        st = self.state
        quoted = _QUOTED.search(text)
        if kind == "order_done" and st.get("pending") and (not quoted or self._mine(quoted.group(1))):
            self._note(f"done: {st['pending']}")
            self._advance()
        elif kind == "order_failed" and st.get("pending") and (not quoted or self._mine(quoted.group(1))):
            st["tries"] += 1
            self._note(f"failed: {st['pending']}")
            st["pending"] = ""
            if st["tries"] >= MAX_TRIES:
                self._note(f"skipped: {self.steps()[st['step']]}" if st["step"] < len(self.steps()) else "skipped")
                self._advance()
        elif kind == "death":
            st["hold_until"] = now + DEATH_HOLD_S
            st["pending"] = ""
            self._note("died: getting my things back first")
        elif kind in ("diamond", "house", "milestone"):
            self._note({"diamond": "found diamonds", "house": "house built"}.get(kind, "milestone"))

        status = parse_status(text) if not kind else {}
        if not kind:
            busy = status.get("order", "")
            if busy and not self._mine(busy):
                if st.get("pending"):                  # yours interrupted mine: send it again later
                    self._note(f"paused for your order: {st['pending']}")
                    st["pending"] = ""
                st["waiting"] = f"your order first: {busy}"
                return None
            if status.get("emergency"):
                st["waiting"] = "staying safe"
                return None
            hp, food = status.get("health"), status.get("food")
            if (hp is not None and hp < MIN_HEALTH) or (food is not None and food < MIN_FOOD):
                st["waiting"] = "patching up first"
                return None
            if busy and self._mine(busy):
                st["waiting"] = ""
                return None
            if st.get("pending") and now - st.get("sent_at", 0.0) >= ORDER_LOST_S:
                st["tries"] += 1                       # finished or dropped without telling us
                self._note(f"no word on: {st['pending']}")
                st["pending"] = ""
                if st["tries"] >= MAX_TRIES:
                    self._advance()
        if now < st.get("hold_until", 0.0):
            st["waiting"] = "getting my things back"
            return None
        if st.get("pending") or now - st.get("sent_at", 0.0) < ORDER_GAP_S:
            return None
        if self._active is not None and not self._active():
            st["waiting"] = "the game is off"
            return None
        steps = self.steps()
        if st["step"] >= len(steps):
            return None
        order = steps[st["step"]]
        try:
            if self._send is not None:
                self._send(order)
        except Exception as e:
            st["waiting"] = f"couldn't send: {str(e)[:80]}"
            st["sent_at"] = now
            return None
        st.update(pending=order, sent_at=now, waiting="")
        self._note(f"doing: {order}")
        return order

    # ---- the chat card ----
    def card(self) -> Optional[dict]:
        try:
            from modules import chat_cards
        except Exception:
            return None
        st = self.state
        steps = self.steps()
        on = self.on()
        done_n = min(st.get("step", 0), len(steps))
        body = "\n".join(
            ("✓ " if i < done_n else "▶ " if i == done_n and on else "○ ") + s for i, s in enumerate(steps))
        meta = st.get("waiting") or (f"doing: {st['pending']}" if st.get("pending") else "")
        return chat_cards.upsert(
            CARD_ID, "coop", tool="coop_minecraft",
            title=f"Co-op Minecraft: {self.goal_label() or 'no goal yet'}",
            state=("running" if on else "stopped"), body=body,
            actions=(["skip", "stop"] if on else []),
            data={"step": done_n, "steps": len(steps), "waiting": meta,
                  "log": list((st.get("log") or [])[-4:])})


# ---- the shared session ----
_shared: Dict[str, Coop] = {}


def _game_send(signals):
    def send(order: str):
        gm = getattr(signals, "game_manager", None)
        if gm is None:
            raise RuntimeError("the game manager isn't running")
        return gm.send_directive(GAME, order, source="lumi")
    return send


def _game_active(signals):
    def active() -> bool:
        try:
            from modules import game_manager
            return game_manager.is_game_active(GAME, getattr(signals, "game_manager", None))
        except Exception:
            return False
    return active


def shared(signals=None) -> Coop:
    c = _shared.get("c")
    if c is not None and signals is not None and _shared.get("signals") is None:
        # built earlier without signals (a card button before any game status): wire it up now
        c._send, c._active = _game_send(signals), _game_active(signals)
        _shared["signals"] = signals
        return c
    if c is None or (signals is not None and _shared.get("signals") is not signals):
        c = _shared["c"] = Coop(send=_game_send(signals) if signals is not None else None,
                                active=_game_active(signals) if signals is not None else None)
        _shared["signals"] = signals
    return c


BOT_CLIENT = "MinecraftBot"


def observe(client_name: str, kind: str = "", text: str = "", signals=None) -> Optional[str]:
    """The SDK server's hook: the agent's status lines and events, bot.js's events (a death),
    only while co-op is on. Anything else returns None at once."""
    if client_name not in (AGENT_CLIENT, BOT_CLIENT) or (client_name == BOT_CLIENT and not kind):
        return None
    c = _shared.get("c")
    if c is None:
        if signals is None or not _saved_on():
            return None
        c = shared(signals)
    elif signals is not None and _shared.get("signals") is None:
        c = shared(signals)
    return c.observe(kind, text)


def observe_soon(client_name: str, kind: str = "", text: str = "", signals=None) -> bool:
    """observe() off the caller's thread (the SDK server's event loop must not wait on an
    order going out). False, and no thread, while co-op is off."""
    c = _shared.get("c")
    if not env_allows() or (c is not None and not c.on()) or (c is None and not _saved_on()):
        return False
    _observer().submit(observe, client_name, kind, text, signals)   # one worker, in order
    return True


def _observer():
    ex = _shared.get("observer")
    if ex is None:
        from concurrent.futures import ThreadPoolExecutor
        ex = _shared["observer"] = ThreadPoolExecutor(max_workers=1, thread_name_prefix="coop-observe")
    return ex


def _saved_on() -> bool:
    try:
        with open(state_path(), encoding="utf-8") as f:
            return bool(json.load(f).get("on")) and env_allows()
    except (OSError, ValueError, AttributeError):
        return False


def command(arg: str, signals=None) -> str:
    """!coop [on [goal] | off | goal <text> | skip | status]."""
    c = shared(signals)
    a = " ".join((arg or "").split())
    low = a.lower()
    if low == "on" or low.startswith("on "):
        return c.turn_on(a[2:].strip())
    if low in ("off", "stop"):
        return c.turn_off()
    if low.startswith("goal"):
        return c.set_goal(a[4:].strip()) if a[4:].strip() else \
            "Goals: " + ", ".join(f"{k} ({g['label'].lower()})" for k, g in GOALS.items())
    if low == "skip":
        return c.skip()
    if not c.on():
        return "Co-op is off. `!coop on [goal]` to play together."
    st = c.state
    return (f"Co-op on. Goal: {c.goal_label().lower()}, step {min(st['step'] + 1, len(c.steps()))} "
            f"of {len(c.steps())}" + (f" ({st['waiting']})" if st.get("waiting") else "") + ".")


def reset_for_tests() -> None:
    _shared.clear()
