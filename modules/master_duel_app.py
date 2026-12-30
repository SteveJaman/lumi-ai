"""Master Duel helper: modules/master_duel joined to Lumi. Off until you switch it on (modules/optional_apps.py).

Only for replays and practice, and you say which: live competitive help stays disabled. It reads the game
window and never touches the game. Lumi and Lux say nothing about a duel unless you ask; asked, one engine
gives the facts (Lumi: lines and recovery, Lux: risks), put in that turn's notes by gather_injections.

Your deck and choice of on or off are kept (data/tasks/); the mode and your hand are not, so nothing watches
after a restart. The worker that looks at the window runs only while it is on and a mode is chosen.

Web: `GET /api/masterduel`, `POST /api/masterduel` {enabled?, mode?, deck?, hand?, reset?,
teach?, card?, unteach?}; this PC only.
Island: `md_get`, `md_set` {choice: off|on|replay|practice} (this PC's island only).
"""

from __future__ import annotations

import asyncio
import json
import os
import re
import threading
import time
from collections import Counter
from datetime import date
from typing import Any, Dict, List, Optional

from modules import company, optional_apps
from modules.master_duel import formats, knowledge, rules, solver
from modules.master_duel.archetypes import maliss
from modules.master_duel.perception import regions
from modules.master_duel.perception.recognize import EMPTY
from modules.master_duel.perception.reconcile import Reconciler
from modules.master_duel.perception.watcher import Observation, Watcher
from modules.master_duel.state import GameState

APP = "master_duel"
MODES = ("replay", "practice")
SETTINGS = os.path.join("data", "tasks", "master_duel.json")     # the imported deck
LOOK_EVERY_S = 1.0
STALE_S = 15.0
SOLVE_S = 1.2               # the best lines
RETRY_S = 0.4               # and again with the first effect negated
MAX_DECK_LINES = 120
ZONES = tuple(z for z in regions.DEFAULTS if z.startswith(("monster:", "spell:")))

_lock = threading.RLock()
_look = threading.Lock()    # one look and what it changes, or one lesson; taken before _lock, never after
_loaded: tuple = (None, None)       # (what the card data was read from, the data)


class _Session:
    """What this run knows. Nothing here is written to disk."""

    def __init__(self):
        self.mode = ""
        self.hand: List[str] = []
        self.thread: Optional[threading.Thread] = None
        self.stop = threading.Event()
        self.watcher = None
        self.cache: tuple = (None, None)
        self.forget()

    def forget(self):
        self.reconciler = Reconciler(GameState())
        self.window: Optional[bool] = None      # None: not looked yet
        self.board = False                      # the field was in plain view in the latest look
        self.seen_at = 0.0
        self.error = ""
        self.read: set = set()                  # what has been recognised: "lp", "phase", zones
        self.again = True                       # the watcher must read what it already read once more


_now = _Session()


def enabled() -> bool:
    return optional_apps.is_on(APP)


def mode() -> str:
    """"replay", "practice" or "" (not said). Switching the helper off forgets it."""
    if _now.mode and not enabled():
        stop()
    return _now.mode


# ---- cards ----
def _database() -> tuple:
    """(cards, banlists, info), read again only when the local file or the day changes. Shared: don't
    change what it returns."""
    global _loaded
    try:
        st = os.stat(knowledge.DEFAULT_PATH)
        file = (st.st_mtime_ns, st.st_size, st.st_ino)
    except OSError:
        file = None
    key = (str(knowledge.DEFAULT_PATH), file, date.today())
    seen, data = _loaded
    if seen != key:
        data = _read_database()
        if not data[2]["error"]:            # a file that was busy is tried again
            _loaded = (key, data)
    return data


def _read_database() -> tuple:
    """The built-in Maliss data, with your local database over it. No downloads."""
    cards, bans = dict(maliss.CARDS), {}
    built_in = maliss.banlist_data()
    for b in built_in["banlists"]:
        bans[b["effective"]] = formats.Banlist.make(b["effective"], b["limits"], built_in["source"])
    info: Dict[str, Any] = {"schema": knowledge.SCHEMA_VERSION, "local": False, "error": "",
                            "banlist_source": built_in["source"], "retrieved": built_in["retrieved"]}
    if os.path.isfile(knowledge.DEFAULT_PATH):
        try:
            db = knowledge.KnowledgeDB(knowledge.DEFAULT_PATH)
            try:
                for cid, card in db.cards().items():
                    if card.get("verified") or cid not in cards:
                        cards[cid] = card
                for b in db.banlists():
                    bans[b.effective.isoformat()] = b
                info["local"] = True
            finally:
                db.close()
        except Exception as e:
            info["error"] = f"{type(e).__name__}: {e}"
    current = formats.banlist_for(bans.values(), date.today())
    info.update(cards=len(cards), verified=sum(1 for c in cards if rules.supported(cards, c)),
                banlist=current.effective.isoformat() if current else None,
                banlist_source=current.source if current else info["banlist_source"])
    return cards, list(bans.values()), info


def _plain(name: str) -> str:
    return re.sub(r"[^a-z0-9]", "", name.casefold())


def _find(cards: dict, name: str) -> Optional[str]:
    if name in cards:
        return name
    # As typed first, then without a <P> or <Q> tag: the built-in names leave those out.
    for want in (_plain(name), _plain(re.sub(r"<[^<>]*>", "", name))):
        hits = [cid for cid, c in cards.items() if _plain(c.get("name", "")) == want] if want else []
        if hits:
            return hits[0] if len(hits) == 1 else None
    return None


def parse_deck(text: str, cards: dict) -> Dict[str, List[str]]:
    """One card per line, "3 Name", "3x Name" or "Name x3". Extra Deck cards are told apart by their
    kind; a name that isn't known is kept as typed, so validation can name it."""
    main, extra, side, under_extra = [], [], False, False
    lines = str(text or "").splitlines()
    if len(lines) > MAX_DECK_LINES:
        raise ValueError(f"That list has more than {MAX_DECK_LINES} lines.")
    for raw in lines:
        line = " ".join(raw.split())[:100]
        head = line.strip("#!:= ").casefold()
        if head in ("main", "main deck", "extra", "extra deck", "side", "side deck"):
            side, under_extra = head.startswith("side"), head.startswith("extra")
            continue
        if not line or side or line.startswith(("#", "//")):
            continue
        n, name = 1, line
        if m := re.fullmatch(r"(\d)\s*[xX]?\s+(.+)", line):
            n, name = int(m[1]), m[2]
        elif m := re.fullmatch(r"(.+?)\s+[xX]\s*(\d)", line):
            n, name = int(m[2]), m[1]
        cid = _find(cards, name)
        is_extra = cards[cid].get("subtype") in rules.EXTRA_KINDS if cid else under_extra
        (extra if is_extra else main).extend([cid or name] * n)
    return {"main": main, "extra": extra}


def deck() -> Dict[str, List[str]]:
    try:
        with open(SETTINGS, encoding="utf-8") as f:
            data = json.load(f)["deck"]
        return {k: [str(c) for c in data[k]] for k in ("main", "extra")}
    except (OSError, ValueError, KeyError, TypeError):
        return {"main": [], "extra": []}


def set_deck(text: str) -> str:
    data = parse_deck(text, _database()[0])
    with _lock:
        os.makedirs(os.path.dirname(SETTINGS) or ".", exist_ok=True)
        tmp = f"{SETTINGS}.tmp"
        with open(tmp, "w", encoding="utf-8") as f:
            json.dump({"deck": data}, f)
        os.replace(tmp, SETTINGS)
        _now.cache = (None, None)
    return f"Deck saved: {len(data['main'])} main, {len(data['extra'])} extra."


def set_hand(text: str) -> str:
    cards = _database()[0]
    hand, unknown = [], []
    for name in re.split(r"[\n,;]+", str(text or ""))[:20]:
        if not (name := " ".join(name.split())[:100]):
            continue
        cid = _find(cards, name)
        if cid:
            hand.append(cid)
        else:
            unknown.append(name)
    if unknown:
        raise ValueError("Unknown card: " + ", ".join(unknown))
    with _lock:
        _now.hand = hand
    return f"Hand noted: {len(hand)} card{'s' * (len(hand) != 1)}."


# ---- the worker ----
def _make_watcher() -> Watcher:
    return Watcher(_database()[0], enabled=True)


def _watch(stop_flag: threading.Event) -> None:
    watcher, pause = None, LOOK_EVERY_S
    try:
        while not stop_flag.is_set() and enabled():
            try:
                watcher = watcher or _make_watcher()
                with _look:
                    with _lock:
                        if stop_flag.is_set():
                            break
                        _now.watcher = watcher
                        again, _now.again = _now.again, False
                    if again:
                        watcher.again()
                    seen = watcher.step()
                    with _lock:
                        if stop_flag.is_set():
                            break
                        _now.window, _now.error = seen is not None, ""
                        _now.board = seen is not None and seen.board
                        if _now.board:
                            _now.seen_at = time.time()
                            _now.reconciler.apply(seen)
                            _now.read.difference_update(f"lp:{p}" for p in seen.lp)
                            _now.read.update(f"lp:{p}" for p, v in seen.lp.items() if v is not None)
                            _now.read.update(k for k, v in seen.zones.items() if v is not None)
                            if seen.phase:
                                _now.read.add("phase")
                pause = LOOK_EVERY_S
            except Exception as e:
                _now.window, _now.error = None, f"{type(e).__name__}: {e}"[:200]
                pause = 10.0
            stop_flag.wait(pause)
    finally:
        if watcher is not None:
            with _look:
                with _lock:
                    if _now.watcher is watcher:
                        _now.watcher = None
                watcher.disable()


def _start_worker() -> None:
    if _now.thread and _now.thread.is_alive() and not _now.stop.is_set():
        return
    _now.stop = threading.Event()
    _now.thread = threading.Thread(target=_watch, args=(_now.stop,), name="master-duel", daemon=True)
    _now.thread.start()


def stop() -> None:
    """Stop looking and forget the mode, the hand and what was read."""
    with _lock:
        _now.stop.set()
        _now.mode, _now.hand, _now.cache = "", [], (None, None)
        _now.forget()


def set_mode(value: str) -> str:
    if value not in MODES + ("",):
        raise ValueError("Choose replay or practice. Live competitive help is disabled.")
    if not value:
        stop()
        return "Not watching."
    if not enabled():
        raise ValueError("Switch the Master Duel helper on first.")
    with _lock:
        _now.mode = value
        _now.forget()
        _start_worker()
    return f"Set to {value}."


# ---- teaching the zones ----
def _zone_name(zone: str) -> str:
    kind, player, slot = zone.split(":")
    side = "your" if player == "0" else "their"
    return f"{side} {'Monster' if kind == 'monster' else 'Spell & Trap'} Zone {int(slot) + 1}"


def teach(zone: str, card: str = "") -> str:
    """You say what a zone shows on screen now: a card, or nothing. "all" is the whole field, empty."""
    zones = ZONES if zone == "all" else (zone,)
    if zone != "all" and zone not in ZONES:
        raise ValueError("Unknown zone.")
    card = " ".join(str(card or "").split())[:100]
    if zone == "all" and card:
        raise ValueError("Pick one zone for a card.")
    cid = _find(_database()[0], card) if card else EMPTY
    if cid is None:
        raise ValueError(f"Unknown card: {card}")
    learned, moving, alike = [], [], []
    with _look:
        watcher = _now.watcher
        if watcher is None or not mode():
            raise ValueError("Pick a replay or a practice duel first, so the game window is watched.")
        still = watcher.still()
        for z in zones:
            if z not in still:
                moving.append(z)
            elif watcher.teach(z, cid):
                learned.append(z)
            else:
                alike.append(z)
        with _lock:
            _now.reconciler.apply(Observation(zones={z: (cid, 1.0) for z in learned}))
            _now.read.update(learned)
    problems = []
    if moving:
        problems.append("not in view or still moving: " + ", ".join(map(_zone_name, moving)))
    if alike:
        problems.append("too plain, or too like something else taught there: "
                        + ", ".join(map(_zone_name, alike)))
    if not learned:
        raise ValueError("Not learned, " + "; ".join(problems) + ".")
    what = f"{_zone_name(learned[0])}: {card or 'empty'}" if zone != "all" else f"{len(learned)} empty zones"
    return f"Learned {what}." + (f" Not learned, {'; '.join(problems)}." if problems else "")


def unteach(zone: str) -> str:
    """Forget everything taught for one zone."""
    if zone not in ZONES:
        raise ValueError("Unknown zone.")
    with _look:
        watcher = _now.watcher
        if watcher is None:
            raise ValueError("Pick a replay or a practice duel first.")
        watcher.unteach(zone)
        with _lock:
            _now.reconciler.unsee(zone)
            _now.read.discard(zone)
    return f"Forgot what was taught for {_zone_name(zone)}."


def _field(cards: dict) -> List[Dict[str, Any]]:
    """What is known of each zone, for the page. Call with _lock held."""
    state, out = _now.reconciler.state, []
    for zone in ZONES:
        kind, player, slot = zone.split(":")
        held = next((c for c in state.at(kind, int(player)) if c.slot == int(slot)), None)
        shows = ("changed" if zone in _now.reconciler.uncertain else "card" if held
                 else "empty" if zone in _now.read else "unknown")
        out.append({"zone": zone, "name": _zone_name(zone), "shows": shows,
                    "card": cards.get(held.card_id, {}).get("name", held.card_id) if held else ""})
    return out


def set_enabled(on: bool) -> str:
    optional_apps.set_on(APP, on)
    if not on:
        stop()
    return "Master Duel helper on." if on else "Master Duel helper off."


# ---- the engine ----
def _board() -> GameState:
    """What was read from the screen, plus the hand you gave and the rest of your deck."""
    state = _now.reconciler.state.copy()
    d = deck()
    left, extra = Counter(d["main"]), Counter(d["extra"])
    on_field = Counter(c.card_id for c in state.cards.values() if c.player == 0 and c.card_id)
    for cid in _now.hand:
        state.add(cid, "hand")
    for cid in (left - on_field - Counter(_now.hand)).elements():
        state.add(cid, "deck")
    for cid in (extra - on_field).elements():
        state.add(cid, "extra")
    return state


def _after(cards: dict, state: GameState, line) -> tuple:
    """(step number, the line found if the first effect in `line` is negated, or None); (0, None) when
    there is no effect to negate."""
    current = state
    for number, step in enumerate(line.steps, 1):
        if step == solver.RESOLVE:
            current = rules.resolve_chain(cards, current)
            continue
        current = rules.perform(cards, current, step)
        if step.kind == "effect":
            try:
                negated = rules.interrupt(cards, current, "negate_effect")
            except ValueError:
                return 0, None
            found = solver.solve(cards, negated, maliss.GOALS, deadline_s=RETRY_S, top=1)["lines"]
            return number, (found[0] if found else None)
        if current.chain and not any(a.kind == "effect" for a in rules.legal_actions(cards, current)):
            current = rules.resolve_chain(cards, current)
    return 0, None


def analyse() -> Dict[str, Any]:
    """The facts, for either of them: {uncertain: [...], lines, negated_step, fallback}."""
    cards, bans, info = _database()
    d = deck()
    with _lock:
        state, hand = _board(), list(_now.hand)
        unsure, read, seen_at = sorted(_now.reconciler.uncertain), set(_now.read), _now.seen_at
        theirs = _now.reconciler.turn_of == 1
    uncertain = []
    if not seen_at:
        uncertain.append("nothing has been read from the game window")
    elif time.time() - seen_at > STALE_S:
        uncertain.append("the game window was last read a while ago")
    known = len(read.intersection(ZONES))
    if not known:
        uncertain.append("your field and the graveyard were not read, so they are taken as empty")
    else:
        uncertain.append((f"only {known} of {len(ZONES)} zones are known, the others are taken as empty; "
                          if known < len(ZONES) else "")
                         + "the Extra Monster Zones, the graveyard and banished cards are not read")
    if theirs:
        uncertain.append("it is the opponent's turn now; a line is for the user's own Main Phase")
    if "phase" not in read:
        uncertain.append("the phase was not read; a Main Phase is assumed")
    if not hand:
        uncertain.append("they have not said what is in their hand")
    if not d["main"]:
        uncertain.append("no deck has been imported")
    elif not formats.validate_deck(d["main"], d["extra"], cards, bans, date.today())["ok"]:
        uncertain.append("the imported deck does not pass validation")
    if "UNVERIFIED" in str(info["banlist_source"]):
        uncertain.append("the banlist is unverified")
    out = {"uncertain": uncertain, "lines": [], "negated_step": 0, "fallback": None}
    if unsure:
        uncertain.append("these zones changed into something not recognised, so no line is worked out: "
                         + ", ".join(unsure))
        return out
    key = state.key()
    if _now.cache[0] == key:
        out["lines"], out["negated_step"], out["fallback"] = _now.cache[1]
    else:
        out["lines"] = solver.solve(cards, state, maliss.GOALS, deadline_s=SOLVE_S, top=2)["lines"]
        if out["lines"]:
            out["negated_step"], out["fallback"] = _after(cards, state, out["lines"][0])
        _now.cache = (key, (out["lines"], out["negated_step"], out["fallback"]))
    return out


# ---- the turn's notes ----
_ASKED = re.compile(
    r"\b(master ?duel|yu-?gi-?oh|maliss|combos?\b|"
    r"(my|the|any|a|this) (line|lines|opener)\b|"
    r"what (can|should) i (play|summon|activate)\b|"
    r"(what|which) (line|lines|opener|combo) (can|should|do|would) (i|you|we)\b(?! (stand|wait|get|queue))|"
    r"best (line|opener|play) (here|now|from here|with (this|these|my))\b|"
    r"(what|which|should i|help|best)\b.{0,60}\b(ranked|ladder|tournament|live) duel|"
    r"what (can|should) i do (here|now|next|with (this|these|my))\b|"
    r"(this|my) (hand|board|duel)\b(?! hurts)|"
    r"(ash(ed)? blossom|ashed|nibiru|droll|veiler|imperm(anence)?)\b|"
    r"misplay|play around|risks? (here|with (this|that) (line|hand|play|board))|risky (line|play))", re.I)
_LIVE = re.compile(r"\b(ranked|ladder|tournament|duelist cup|live (duel|game|match))\b", re.I)

_HEAD = "=== MASTER DUEL (they asked) ===\n"
_TAIL = "\n=== END MASTER DUEL ==="


def _asked(query: str, history: list, consume: bool) -> bool:
    if not query or not _ASKED.search(query):
        return False
    if not consume:             # a draft of what you are saying now: it isn't in the history yet
        return True
    last = history[-1] if history else {}
    # Yours alone, typed or spoken: not a guest, a stream, or a place where others hear the answer.
    return last.get("role") == "user" and bool(last.get("from_host")) and not company.no_tools(last)


def turn_note(query: str, history: list, lux: bool = False, consume: bool = True) -> str:
    """This turn's Master Duel notes, or "" (off, or nobody asked)."""
    if not _asked(query or "", history, consume) or not enabled():
        return ""
    if _LIVE.search(query):
        return (_HEAD + "Help with a live competitive duel is disabled. Say so and give no advice on it; "
                "you can go over a replay or a practice duel." + _TAIL)
    if not mode():
        return (_HEAD + "They have not said whether this is a replay or practice, so give no duel advice. "
                "Ask them to pick one on the Master Duel page; live competitive help is disabled." + _TAIL)
    facts = analyse()
    out = [f"Mode: {mode()}. Use only the facts below and add no card effects of your own. Lines are ranked "
           "by a board score, never a chance of winning: give no odds or percentages."]
    if facts["uncertain"]:
        out.append("Not certain, say so briefly: " + "; ".join(facts["uncertain"]) + ".")
    lines, step, fallback = facts["lines"], facts["negated_step"], facts["fallback"]
    if not lines:
        out.append("No line was found from what is known. Say what is missing.")
    elif lux:
        out.append("Give the risks. The line at stake: " + "; then ".join(lines[0].text) + ".")
        out.append("Limits: " + "; ".join(lines[0].limits) + ".")
        if step:
            out.append(f"Weak point: if the effect at step {step} is negated, "
                       + ("there is still another line." if fallback else "no further line was found."))
    else:
        out.append("Give the lines and how to recover.")
        for i, line in enumerate(lines, 1):
            out.append(f"Line {i}: " + "; then ".join(line.text) + f". Limits: {'; '.join(line.limits)}.")
        if step:
            out.append(f"If the effect at step {step} of line 1 is negated: "
                       + ("then " + "; then ".join(fallback.text) if fallback else "no further line was found")
                       + ".")
    return _HEAD + "\n".join(out) + _TAIL


# ---- status, web app and Island ----
def brief() -> Dict[str, Any]:
    return {"on": enabled(), "mode": mode()}


def status() -> Dict[str, Any]:
    cards, bans, info = _database()
    d = deck()

    def name(cid):
        return cards.get(cid, {}).get("name", cid)

    checked = formats.validate_deck(d["main"], d["extra"], cards, bans, date.today()) if d["main"] else None
    if checked:             # ids read badly on a page
        for key in ("errors", "warnings"):
            checked[key] = [re.sub(r"^([^:]+):", lambda m: f"{name(m[1])}:", e) for e in checked[key]]
    current = brief()
    with _lock:
        state = _now.reconciler.state
        confidence = {"cards": [{"card": name(c.card_id), "zone": c.zone, "yours": c.player == 0,
                                 "confidence": c.confidence} for c in state.cards.values()],
                      "uncertain": sorted(_now.reconciler.uncertain)}
        diagnostics = {"watching": bool(_now.thread and _now.thread.is_alive() and not _now.stop.is_set()),
                       "window": _now.window, "board": _now.board, "error": _now.error,
                       "seconds_since_read": round(time.time() - _now.seen_at) if _now.seen_at else None,
                       "lp": [v if f"lp:{p}" in _now.read else None for p, v in enumerate(state.lp)],
                       "turn": {0: "yours", 1: "theirs"}.get(_now.reconciler.turn_of),
                       "phase": state.phase if "phase" in _now.read else None}
        hand = [name(c) for c in _now.hand]
        field = _field(cards)
    return {**current, "field": field, "database": info, "hand": hand, "confidence": confidence, "diagnostics": diagnostics,
            "deck": {"names": sorted({name(c) for c in d["main"] + d["extra"]}), "text": "\n".join(f"{n} {name(c)}" for c, n in Counter(d["main"] + d["extra"]).items()),
                     "main": len(d["main"]), "extra": len(d["extra"]), "check": checked}}


def change(body: Dict[str, Any]) -> str:
    """One POST from the web page."""
    if "enabled" in body:
        if not isinstance(body["enabled"], bool):
            raise ValueError("enabled must be true or false.")
        return set_enabled(body["enabled"])
    if "mode" in body:
        return set_mode(body["mode"])
    if "deck" in body:
        return set_deck(body["deck"])
    if "hand" in body:
        return set_hand(body["hand"])
    if "teach" in body:
        return teach(str(body["teach"]), body.get("card") or "")
    if "unteach" in body:
        return unteach(str(body["unteach"]))
    if body.get("reset") is True:
        with _lock:
            _now.hand, _now.cache = [], (None, None)
            _now.forget()
        return "Board and hand cleared."
    raise ValueError("Say enabled, mode, deck, hand, teach, unteach or reset.")


def choose(choice: str) -> str:
    """The Island's one menu: off, on (nothing watched yet), replay or practice."""
    if choice == "off":
        return set_enabled(False)
    if choice not in ("on",) + MODES:
        raise ValueError("Choose off, on, replay or practice.")
    message = set_enabled(True)
    if choice == "on":
        set_mode("")
        return message
    return set_mode(choice)


def register(router, server) -> None:
    from aiohttp import web
    from modules.socketIO import _json_error

    def gate(request):
        if not server._current_user(request):
            return _json_error(401, "Not logged in.")
        return None if server._is_local(request) else _json_error(403, "Open this on the PC Lumi runs on.")

    async def run(fn, *args):
        return await asyncio.get_running_loop().run_in_executor(None, fn, *args)

    async def get_status(request):
        return gate(request) or web.json_response(await run(status))

    async def post(request):
        err = gate(request)
        if err:
            return err
        if not server._origin_ok(request):
            return _json_error(403, "Bad origin.")
        try:
            body = await request.json()
        except Exception:
            body = None
        body = body if isinstance(body, dict) else {}
        ok, why = server._require_csrf(request, body)
        if not ok:
            return _json_error(403, why)
        try:
            message = await run(change, body)
        except ValueError as e:
            return _json_error(400, str(e))
        return web.json_response({"ok": True, "message": message, "status": await run(status)})

    router.add_get("/api/masterduel", get_status)
    router.add_post("/api/masterduel", post)


def install(reg, send) -> None:
    from modules import shadow

    async def md_get(ws, data):
        await send(ws, {"type": "masterduel", "id": data.get("id"), **brief()})

    async def md_set(ws, data):
        reply = {"type": "masterduel", "id": data.get("id")}
        if shadow._is_remote(ws):
            await send(ws, {**reply, "error": "Only Lumi Island on this PC can change this."})
            return
        try:
            await asyncio.get_running_loop().run_in_executor(None, choose, str(data.get("choice") or ""))
        except ValueError as e:
            await send(ws, {**reply, "error": str(e)})
            return
        await send(ws, {**reply, **brief()})

    reg("md_get", md_get)
    reg("md_set", md_set)
