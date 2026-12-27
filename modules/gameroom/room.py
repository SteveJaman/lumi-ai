"""The tables: every match that's going on, and the one place where a move becomes real.

A move from anywhere (page, guest, voice, sister, computer) goes through `Match.act`: the rules check it on a copy of the
state, and only then the copy becomes the state, is written to the database and is shown. A thread per live match plays the
seats that aren't people; it sleeps while it's a person's turn, so waiting costs nothing. Clocks run on the match's own time,
which stops while it's paused. After a restart every match that was going is there again, paused.
"""

from __future__ import annotations

import copy
import random
import secrets
import threading
import time
from typing import Any, Callable, Dict, List, Optional, Tuple

from modules.gameroom import core, lessons, mind, settings, store
from modules.gameroom.core import Illegal

SISTERS = ("lumi", "lux")
BOTS = {"easy": "Biscuit", "medium": "Rook", "hard": "Vector"}      # a game may offer more (chess: "master")
MAX_LIVE = 4
AWAY_S = 90.0                     # a person whose page is gone this long on their turn: the match waits, paused
MAX_LINES = 4000
MOST_BYTES = 6_000_000           # what one person may write into a match with their moves
ALONE_MOVES = 1200               # a match without people is paused after this many moves since somebody pressed a button
speed = 1.0                       # tests set 0: no pauses for show


def _id() -> str:
    return secrets.token_hex(6)


class Match:
    def __init__(self, room: "Room", data: Dict[str, Any]):
        self.room = room
        self.id, self.opts, self.seats = data["id"], data["opts"], data["seats"]
        self.game = core.game(data["game"])
        self.state, self.status, self.result = data["state"], data["status"], data["result"]
        self.night, self.created, self.ended = data.get("night"), data["created"], data["ended"]
        x = data["extra"]
        self.teams: List[int] = x["teams"]
        self.watching: List[str] = x.get("watching", [])
        self.by: str = x.get("by", "")              # who started it: a player id, or "auto"
        self.seed: int = x["seed"]
        self.n: int = x.get("n", 0)                 # moves made
        self.clock_at: float = x.get("clock", 0.0)
        self.plans: Dict[int, str] = {int(k): v for k, v in (x.get("plans") or {}).items()}
        self.stats: Dict[str, Any] = x.get("stats", {})
        self.reveal: bool = bool(x.get("reveal"))
        self.next: List[Dict[str, str]] = x.get("next", [])
        self.pause_why: str = x.get("pause_why", "")
        self.coop = self.game.is_coop(self.opts)
        self.lines: List[Dict[str, Any]] = data.get("lines", [])
        self.v = 1 if self.status in ("over", "stopped") else int(time.time() * 1000) % 10 ** 9      # a page that slept over a restart still sees a new number
        self.until_n = self.n + ALONE_MOVES
        self.answering: Optional[Callable[[], None]] = None      # the last thing said that a sister hasn't answered yet
        self.talking = False
        self.rng = random.Random(self.seed)          # for show (who speaks, how long a bot waits); the rules have their own
        self.lock = threading.RLock()
        self.cond = threading.Condition(self.lock)
        self.running_since: Optional[float] = None
        self.last_talk = 0.0
        self.seen: Dict[str, float] = {}
        self.busy = ""                               # who is thinking, for the page
        self.remarking = False                       # a remark is being made beside the match (_beside)
        self.waking = 0                              # her model is being loaded, for the page
        self.next_at: Dict[int, float] = {}
        self.facts: Dict[str, List[str]] = {}
        self.lessons: Dict[str, List[str]] = {}      # counted from her own past matches (lessons.py)
        self.thread: Optional[threading.Thread] = None
        self.looping = False

    # ---- who's who ----
    def names(self) -> List[str]:
        return [s["name"] for s in self.seats]

    def seat_of(self, pid: str) -> Optional[int]:
        return next((i for i, s in enumerate(self.seats) if s["pid"] == pid), None)

    def people(self) -> List[int]:
        return [i for i, s in enumerate(self.seats) if s["kind"] in ("human", "guest")]

    def sisters(self) -> List[str]:
        return [s["pid"] for s in self.seats if s["pid"] in SISTERS] + [w for w in self.watching if self.seat_of(w) is None]

    # ---- time ----
    def now(self) -> float:
        return self.clock_at + (time.monotonic() - self.running_since if self.running_since is not None else 0.0)

    def _run_clock(self, on: bool) -> None:
        self.clock_at = self.now()
        self.running_since = time.monotonic() if on else None

    # ---- what a seat sees ----
    def view(self, seat: Optional[int]) -> Dict[str, Any]:
        return {**self.game.view(self.state, seat), "names": self.names()}      # the rules only know seat numbers

    def visible(self, seat: Optional[int]) -> List[Dict[str, Any]]:
        return [x for x in self.lines if x.get("to") is None or self.status == "over" or seat in x["to"]]

    def ending(self) -> str:
        r = self.result or {}
        names = self.names()
        w = [names[i] for i in r.get("winners", [])]
        if len(names) == 1:
            head = f"{names[0]} {'won' if w else 'lost'}"
        elif r.get("nobody"):
            head = "No winners in this one"
        elif r.get("coop"):
            head = "Everybody won together" if w else "Everybody lost together"
        else:
            head = f"{' and '.join(w)} won" if w else "It's a draw"
        return head + (f": {core.named(r['why'], names)}." if r.get("why") else ".")

    # ---- changing it ----
    def changed(self) -> None:
        self.v += 1
        self.cond.notify_all()

    def save(self) -> None:
        store.save_match({"id": self.id, "game": self.game.id, "status": self.status, "opts": self.opts, "seats": self.seats, "state": self.state,
                          "result": self.result, "night": self.night, "created": self.created, "ended": self.ended,
                          "extra": {"teams": self.teams, "watching": self.watching, "by": self.by, "seed": self.seed, "n": self.n, "clock": self.now(),
                                    "plans": {str(k): v for k, v in self.plans.items()}, "stats": self.stats, "reveal": self.reveal, "next": self.next,
                                    "pause_why": self.pause_why}})

    def note(self, kind: str, who: str, text: str, **extra) -> Dict[str, Any]:
        """A line in the match's log: "event", "talk" or "note"."""
        x = {"n": (self.lines[-1]["n"] + 1) if self.lines else 1, "at": time.time(), "kind": kind, "who": who, "text": text, **extra}
        self.lines.append(x)
        if len(self.lines) > MAX_LINES:
            del self.lines[:200]
        store.add_line(self.id, x["n"], kind, who, text, extra)
        return x

    def _tell(self, events: List[Dict[str, Any]], how: str = "") -> int:
        big = 0
        for i, e in enumerate(events):
            big = max(big, e["big"]) if e["to"] is None else big
            who = "" if e["seat"] is None else self.seats[e["seat"]]["pid"]
            self.note("event", who, core.named(e["text"], self.names()), seat=e["seat"], what=e["kind"], big=e["big"], to=e["to"], data=e["data"],
                      **({"how": how} if how and i == 0 else {}))
        return big

    def _dice(self) -> random.Random:
        return random.Random(f"{self.seed}:{self.n}")

    def try_it(self, seat: int, action: Any) -> Tuple[Dict[str, Any], bool, List[str]]:
        """Raise Illegal if this seat can't do that now. Changes nothing. (what the seat would see then, whether it would end the match, what would be
        secret then)"""
        s, _ = self._after(seat, action)
        return {**self.game.view(s, seat), "names": self.names()}, self.game.over(s) is not None, self.game.secrets(s, seat)

    def _after(self, seat: int, action: Any):
        if self.status != "playing":
            raise Illegal({"paused": "The match is paused.", "waiting": "The match hasn't started: a seat is still free."}.get(self.status, "The match is over."))
        if not isinstance(action, dict) or len(str(action)) > 60_000:
            raise Illegal("I can't read that move.")
        if seat not in self.game.turn(self.state) and seat not in self.game.free(self.state):
            raise Illegal("It isn't your turn.")
        s = copy.deepcopy(self.state)
        try:
            events = self.game.play(s, seat, copy.deepcopy(action), self._dice(), self.now())
        except Illegal as e:
            raise Illegal(core.named(str(e), self.names())) from None
        except (KeyError, TypeError, ValueError, IndexError, AttributeError, OverflowError, RecursionError) as e:
            raise Illegal("I can't read that move.") from e      # malformed from outside: never a crash, never half a move
        return s, events

    def act(self, seat: int, action: Any, how: str = "hand") -> int:
        """Make the move. Returns how big the moment was (0-2)."""
        with self.lock:
            self._expire()
            state, events = self._after(seat, action)
            if self.seats[seat]["kind"] in ("human", "guest"):
                wrote = self.stats.setdefault("wrote", {})
                wrote[str(seat)] = wrote.get(str(seat), 0) + len(str(action)) + 200
                if wrote[str(seat)] > MOST_BYTES:
                    raise Illegal("That's more than fits in one match.")
            self.state = state
            self.n += 1
            store.add_move(self.id, self.n, seat, how, action)
            self.stats[how] = self.stats.get(how, 0) + 1
            big = self._tell(events, how)
            self._finish_if_over()
            self.save()
            self.changed()
            return big

    def _expire(self) -> bool:
        """Time that ran out, handled. Call with the lock."""
        did = False
        for _ in range(20):
            until = self.game.deadline(self.state) if self.status == "playing" else None
            if until is None or self.now() < until:
                break
            self.n += 1
            events = self.game.expire(self.state, self._dice(), self.now())
            store.add_move(self.id, self.n, None, "time", {})
            self._tell(events)
            self._finish_if_over()
            did = True
        if did:
            self.save()
            self.changed()
        return did

    def _finish_if_over(self) -> None:
        r = self.game.over(self.state)
        if r is None or self.status == "over":
            return
        self._run_clock(False)
        self.status, self.ended = "over", time.time()
        feats = {str(i): f for i in range(len(self.seats)) if (f := self.game.feats(self.state, i))}
        self.result = {"winners": sorted(r["winners"]), "why": r.get("why", ""), "scores": r.get("scores") or {}, "coop": bool(r.get("coop", self.coop)), "nobody": bool(r.get("nobody")), "feats": feats}
        self.note("note", "", self.ending(), end=True)

    # ---- people's buttons ----
    def begin(self) -> None:
        with self.lock:
            if any(s["kind"] == "open" for s in self.seats):
                return
            self.status = "playing"
            self._run_clock(True)
            self.facts = {p: store.facts(p, self.game.id, limit=2) for p in SISTERS if self.seat_of(p) is not None}
            self.lessons = {p: lessons.of(p, self.game.id, [s["pid"] for s in self.seats if s["pid"] != p]) for p in SISTERS if self.seat_of(p) is not None}
            self.save()
            self.changed()
            self._thread()
        self.room.warm(self)

    def pause(self, why: str = "") -> None:
        with self.lock:
            if self.status != "playing":
                raise Illegal("There's nothing to pause.")
            self._run_clock(False)
            self.status, self.pause_why = "paused", why
            self.save()
            self.changed()

    def resume(self) -> None:
        with self.lock:
            if self.status != "paused":
                raise Illegal("The match isn't paused.")
            self.room.check_space(self)
            self.status, self.pause_why, self.until_n = "playing", "", self.n + ALONE_MOVES
            self.seen = {k: time.time() for k in self.seen}
            self._run_clock(True)
            self.save()
            self.changed()
            self._thread()
        self.room.warm(self)

    def stop(self, why: str = "Stopped before the end.") -> None:
        """Ends it without a result: it doesn't count for anybody."""
        with self.lock:
            if self.status in ("over", "stopped"):
                return
            self._run_clock(False)
            self.status, self.ended = "stopped", time.time()
            self.note("note", "", why, end=True)
            self.save()
            self.changed()
        self.room.stopped(self)

    def sit(self, seat: int, who: Dict[str, Any], only: tuple = ()) -> None:
        """Put somebody else in a seat: a computer opponent for a player who left, a guest in a free seat."""
        with self.lock:
            if self.status in ("over", "stopped"):
                raise Illegal("The match is over.")
            if who["kind"] != "bot" and self.seat_of(who["pid"]) is not None:
                raise Illegal("They already have a seat.")
            old = self.seats[seat]
            if only and old["kind"] not in only:
                raise Illegal("Somebody is sitting there already.")
            self.seats[seat] = who
            if old["kind"] != "open":
                self.note("note", "", f"{who['name']} takes over from {old['name']}.")
                self.stats.setdefault("swapped", []).append(seat)
            else:
                self.note("note", "", f"{who['name']} sits down.")
            self.plans.pop(seat, None)
            self.save()
            self.changed()
            if self.status == "waiting":
                self.begin()

    def talk(self, pid: str, name: str, text: str, how: str = "") -> None:
        with self.lock:
            self.note("talk", pid, text, name=name, **({"how": how} if how else {}))
            if pid in SISTERS:
                self.last_talk = time.time()
            self.changed()

    # ---- the seats that aren't people ----
    def _thread(self) -> None:
        if not self.looping:                                 # is_alive() would lie: a loop that has decided to end is still alive
            self.looping = True
            self.thread = threading.Thread(target=self._loop, name=f"game-{self.game.id}", daemon=True)
            self.thread.start()

    def _wait(self, seconds: float) -> None:
        with self.lock:
            v = self.v
            self.cond.wait_for(lambda: self.v != v or self.room.closing(), timeout=seconds)

    def _next_seat(self) -> Optional[int]:
        now, ready = time.monotonic(), []
        for i in self.game.turn(self.state):
            if self.seats[i]["kind"] in ("sister", "bot") and self.next_at.get(i, 0.0) <= now:
                ready.append(i)
        return min(ready, key=lambda i: self.next_at.get(i, 0.0)) if ready else None

    def _loop(self) -> None:
        over = False
        try:
            while True:
                with self.lock:
                    self._expire()
                    if self.status != "playing" or self.room.closing():
                        self.looping, over = False, self.status == "over"
                        break
                    seat = self._next_seat()
                    if not self.people() and seat is not None:
                        why = self.room.not_now(self) or ("They've been at this for a long time. Resume it if you'd like to see the end." if self.n >= self.until_n else "")
                        if why:
                            self.pause(why)
                            continue
                    if seat is None:
                        self._check_away()
                        until = self.game.deadline(self.state)
                        pauses = [t - time.monotonic() for i, t in self.next_at.items() if i in self.game.turn(self.state)]
                        wait = min([5.0] + [max(0.05, x) for x in pauses if x > 0] + ([max(0.02, until - self.now())] if until is not None else []))
                if seat is None:
                    self._wait(wait)
                    continue
                self._play_seat(seat)
        except mind.Offline as e:
            self.looping = False
            print(f"[GameRoom] {self.game.name}: the model didn't answer ({e})")
            try:
                self.pause("Lumi and Lux can't think right now: their model isn't answering. Check that Ollama is running, then resume.")
            except Illegal:
                over = self.status == "over"
        except Exception as e:                          # a bug in a game must not take the voice or the chat with it
            import traceback
            traceback.print_exc()
            self.looping = False
            try:
                self.pause(f"Something went wrong in this match ({type(e).__name__}). It's saved; you can resume it or stop it.")
            except Illegal:
                over = self.status == "over"
        finally:
            with self.lock:
                self.busy = ""
                self.changed()
        if over:
            self.room.after(self)

    def _check_away(self) -> None:
        for i in self.game.turn(self.state):
            s = self.seats[i]
            seen = self.seen.get(s["pid"])
            if s["kind"] in ("human", "guest") and seen and time.time() - seen > AWAY_S:
                self.pause(f"Waiting for {s['name']}, who has left the page.")
                return

    def _play_seat(self, seat: int) -> None:
        s, v = self.seats[seat], self.v
        with self.lock:
            view, rng = self.view(seat), random.Random(f"{self.seed}:{self.n}:{seat}")
            self.busy = s["pid"]
            self.changed()
        start, remark, took = time.monotonic(), "", 0.0
        try:
            if s["kind"] == "bot":
                action, how = self.game.bot(view, seat, s["level"], rng), "bot"
                left = (0.7 + 0.8 * self.rng.random()) * speed - (time.monotonic() - start)
                if left > 0:
                    time.sleep(left)
            elif s.get("mode") == "pro":
                self.room.let_them_finish(self, speech=False)
                start = time.monotonic()
                look = self.game.glance(view, seat)
                action, how = self.game.pro(view, seat, rng, **({"seen": mind.look(self, *look)} if look else {})), "brain"
                if action is None:                                 # nothing its training covers: this one is hers
                    action, how, _ = mind.decide(self, seat, lambda a: self.try_it(seat, a), False, rng)
                took = time.monotonic() - start
                left = (0.6 + 0.6 * self.rng.random()) * speed - took
                if left > 0:
                    time.sleep(left)
            else:
                self.room.let_them_finish(self, speech=False)      # she thinks while the last line is still being spoken
                talk = settings.load()["commentary"]
                may = talk != "quiet" and time.time() - self.last_talk > mind.REST_S[talk] and self.rng.random() < (0.45 if talk == "some" else 0.8)
                action, how, remark = mind.decide(self, seat, lambda a: self.try_it(seat, a), may, rng)
                took = time.monotonic() - start
                self.room.let_them_finish(self)                     # and moves when it has been heard
        except mind.Late:
            return
        finally:
            with self.lock:
                self.busy = ""
        with self.lock:
            gap = self.game.pace(view, seat) * speed
            self.next_at[seat] = time.monotonic() + gap
            if self.status != "playing" or self.seats[seat] is not s:
                return
            if how == "lent":                                # before the move: it may be the last one
                s["lent"] = s.get("lent", 0) + 1
            try:
                big = self.act(seat, action, how)
            except Illegal:
                if how == "lent":
                    s["lent"] -= 1
                if self.v == v + 1:                     # nothing else moved: the game itself refused its own player's move
                    self.stats["refused"] = self.stats.get("refused", 0) + 1
                    self.next_at[seat] = time.monotonic() + 0.5
                    if self.stats["refused"] > 40:
                        raise
                return                                  # time ran out or somebody was faster: look again
            if s["kind"] == "sister":
                self.stats.setdefault("times", []).append(round(took, 2))
                if how == "fumble":
                    self.note("note", "", f"{s['name']} found no legal move in three tries, so one was drawn at random.")
                elif how == "lent":
                    self.note("note", "", f"{s['name']} found no legal move in three tries, so the easy computer player made this one. The match doesn't count as her own play.")
        if remark:
            self.room.say(self, s["pid"], remark)
        self.room.reactions(self, big, s["pid"], own=how == "brain")


class Room:
    def __init__(self, signals=None, modules=None):
        self.signals, self.modules = signals, modules or {}
        self.matches: Dict[str, Match] = {}
        self.lock = threading.RLock()
        self.closed = False
        self.on_over: List[Callable[[Match], None]] = []     # Game Night, the autonomy
        self.on_stop: List[Callable[[Match], None]] = []
        self.asked: Optional[Dict[str, Any]] = None          # a sister's invitation waiting for your answer (auto.py)
        self._loaded = False

    # ---- finding them ----
    def load(self) -> None:
        """Matches that were going when Lumi last closed, paused."""
        with self.lock:
            if self._loaded:
                return
            self._loaded = True
            for d in store.unfinished():
                try:
                    d["lines"] = store.lines(d["id"])[-MAX_LINES:]
                    m = Match(self, d)
                    if m.status == "playing":
                        m.status, m.pause_why = "paused", "Lumi was restarted. Carry on when you like."
                        m.save()
                    self.matches[m.id] = m
                except Exception as e:
                    print(f"[GameRoom] couldn't open match {d.get('id')}: {type(e).__name__}: {e}")

    def get(self, mid: Any) -> Match:
        self.load()
        m = self.matches.get(mid) if isinstance(mid, str) else None
        if m is None and isinstance(mid, str) and (d := store.match(mid)):
            d["lines"] = store.lines(mid)
            m = Match(self, d)                              # an old one, to look at
            if m.status not in ("over", "stopped"):
                self.matches[mid] = m
        if m is None:
            raise Illegal("I can't find that match.")
        return m

    def live(self) -> List[Match]:
        self.load()
        return [m for m in self.matches.values() if m.status in ("playing", "paused", "waiting")]

    def playing(self) -> List[Match]:
        return [m for m in self.live() if m.status == "playing"]

    def forget_finished(self) -> None:
        with self.lock:
            for k in [k for k, x in self.matches.items() if x.status in ("over", "stopped")]:
                del self.matches[k]

    def of(self, pid: str) -> Optional[Match]:
        """The match this player is in, the one being played first."""
        mine = [m for m in self.live() if m.seat_of(pid) is not None]
        return max(mine, key=lambda m: (m.status == "playing", m.created), default=None)

    def check_space(self, but: Optional[Match] = None) -> None:
        if sum(m is not but for m in self.playing()) >= MAX_LIVE:
            raise Illegal(f"{MAX_LIVE} matches are going already. Pause or stop one first.")

    def not_now(self, m: Match) -> str:
        """Why a match they started themselves has to wait, or ""."""
        if m.by != "auto":
            return ""
        from modules.gameroom import auto
        return auto.blocked(self)

    # ---- starting one ----
    @staticmethod
    def usual(g: core.Game, opts: Optional[Dict[str, Any]] = None) -> str:
        """How a sister plays this when nobody said: with her game brain where there is one, unless you'd rather see her think. Not on a
        puzzle you solve together: it would be done before you've read it."""
        return "pro" if g.brain and settings.load()["skill"] == "pro" and (g.coop or not g.is_coop(core.checked_options(g, None) if opts is None else opts)) else "own"

    def seat(self, spec: Any, me: Optional[Dict[str, str]], taken: List[Dict[str, Any]], g: core.Game,
             opts: Optional[Dict[str, Any]] = None) -> Dict[str, Any]:
        spec = spec if isinstance(spec, dict) else {"who": spec}
        who = spec.get("who")
        if who == "me":
            if not me:
                raise Illegal("I don't know who's playing.")
            return {"pid": me["pid"], "name": me["name"], "kind": me.get("kind", "human")}
        if who in SISTERS:
            mode = spec.get("mode") or self.usual(g, opts)
            if mode not in ("own", "assist", "pro") or (mode == "assist" and not g.assist) or (mode == "pro" and not g.brain):
                raise Illegal(f"She can't play {g.name} that way.")
            return {"pid": who, "name": mind.NAMES[who], "kind": "sister", "mode": mode}
        if who == "bot":
            level = spec.get("level", "medium")
            if level not in g.levels:
                raise Illegal("I don't know that difficulty.")
            same = sum(x["kind"] == "bot" and x["level"] == level for x in taken)
            return {"pid": f"bot:{level}", "name": BOTS.get(level, level.title()) + (f" {same + 1}" if same else ""), "kind": "bot", "level": level}
        if who == "open":
            return {"pid": f"open:{len(taken)}", "name": "Free seat", "kind": "open"}
        raise Illegal("I don't know that player.")

    def start(self, game: Any, seats: Any, me: Optional[Dict[str, str]] = None, opts: Any = None, teams: Any = None, watching: Any = (), by: str = "",
              shuffle: bool = False, night: Optional[str] = None, reveal: bool = False, seed: Optional[int] = None) -> Match:
        g = core.game(game)
        self.load()
        if not isinstance(seats, list) or not g.seats[0] <= len(seats) <= g.seats[1]:
            raise Illegal(f"{g.name} is for {g.seats[0]}{'' if g.seats[0] == g.seats[1] else f' to {g.seats[1]}'} player{'' if g.seats[1] == 1 else 's'}.")
        o = core.checked_options(g, opts)
        who: List[Dict[str, Any]] = []
        for x in seats:
            s = self.seat(x, me, who, g, o)
            if s["kind"] != "bot" and any(y["pid"] == s["pid"] for y in who):
                raise Illegal(f"{s['name']} can't sit in two seats.")
            who.append(s)
        side = self._sides(g, teams, len(who), o)
        seed = secrets.randbits(48) if seed is None else seed
        rng = random.Random(seed)
        if shuffle:                                          # the order, never the sides
            order = list(range(len(who)))
            if len(set(side)) == len(who):
                rng.shuffle(order)
                who = [who[i] for i in order]
            elif rng.random() < 0.5:
                who, side = who[1:] + who[:1], side[1:] + side[:1]
        self.check_space()
        m = Match(self, {"id": _id(), "game": g.id, "opts": o, "seats": who, "state": g.setup(len(who), o, side, rng), "status": "waiting", "result": None,
                         "night": night, "created": time.time(), "ended": None,
                         "extra": {"teams": side, "watching": [w for w in watching or () if w in SISTERS], "by": by, "seed": seed, "reveal": bool(reveal)}})
        with self.lock:
            self.matches[m.id] = m
            for old in [k for k, x in self.matches.items() if x.status in ("over", "stopped") and time.time() - (x.ended or 0) > 3600]:
                del self.matches[old]
        m.begin()
        if m.status == "waiting":
            m.save()
        return m

    def fits(self, g: core.Game, n: int) -> None:
        """Raise Illegal when this many players can't play it as it comes."""
        o = core.checked_options(g, None)
        g.setup(n, o, self._sides(g, None, n, o), random.Random(1))

    @staticmethod
    def _sides(g: core.Game, teams: Any, n: int, opts: Dict[str, Any]) -> List[int]:
        if g.is_coop(opts):
            return [0] * n
        if not teams:
            if g.needs_teams:
                return [i % 2 for i in range(n)]
            return list(range(n))
        if not (isinstance(teams, list) and len(teams) == n and all(type(t) is int and 0 <= t < n for t in teams)):
            raise Illegal("Those teams don't fit the seats.")
        sizes = [teams.count(t) for t in set(teams)]
        if len(sizes) == n and not g.needs_teams:
            return list(range(n))
        if not g.team_sizes or len(sizes) < 2 or any(x not in g.team_sizes for x in sizes) or (len(set(sizes)) > 1 and not g.uneven):
            raise Illegal(f"{g.name} can't be played with those teams.")
        first = {t: i for i, t in enumerate(dict.fromkeys(teams))}
        return [first[t] for t in teams]

    def rematch(self, old: Match) -> Match:
        """The same table again; the other side starts. Whoever asked to join takes a computer's seat, and guests come along."""
        with old.lock:
            if old.stats.get("rematch") in self.matches:
                return self.matches[old.stats["rematch"]]
            m = self._rematch(old)
        from modules.gameroom import guests
        try:
            guests.moved(old.id, m.id)
        except Illegal as e:                                 # the match goes on; a guest needs a new link
            print(f"[GameRoom] {e}")
        m.begin()
        return m

    def _rematch(self, old: Match) -> Match:
        if old.status not in ("over", "stopped"):
            raise Illegal("Finish this match first.")
        seats = [{k: v for k, v in s.items() if k != "lent"} for s in old.seats]
        for p in old.next:
            free = next((i for i, s in enumerate(seats) if s["kind"] in ("bot", "open")), None)
            if free is None or any(s["pid"] == p["pid"] for s in seats):
                continue
            seats[free] = {"pid": p["pid"], "name": p["name"], "kind": p.get("kind", "human")}
        side = list(old.teams)
        if len(seats) > 1:
            seats, side = seats[1:] + seats[:1], side[1:] + side[:1]
        g = old.game
        seed = secrets.randbits(48)
        self.check_space()
        side = [{t: i for i, t in enumerate(dict.fromkeys(side))}[t] for t in side]
        m = Match(self, {"id": _id(), "game": g.id, "opts": dict(old.opts), "seats": seats, "state": g.setup(len(seats), old.opts, side, random.Random(seed)),
                         "status": "waiting", "result": None, "night": None, "created": time.time(), "ended": None,
                         "extra": {"teams": side, "watching": old.watching, "by": old.by, "seed": seed, "reveal": old.reveal}})
        with self.lock:
            self.matches[m.id] = m
        old.opts = {**old.opts}
        old.stats["rematch"] = m.id
        old.save()
        old.changed()
        return m

    def leave(self, m: Match, pid: str) -> None:
        """A person gets up. Somebody else still playing: a computer takes the seat. Nobody left: the match is stopped."""
        i = m.seat_of(pid)
        if i is None:
            return
        others = [s for j, s in enumerate(m.seats) if j != i and s["kind"] in ("human", "guest", "sister")]
        if m.status == "waiting" or not others:
            m.stop()
            return
        m.sit(i, self.seat({"who": "bot", "level": "medium"}, None, m.seats, m.game))
        if m.status == "paused" and m.pause_why.startswith("Waiting for"):
            m.resume()

    # ---- the table talks ----
    def _signal(self, name: str) -> bool:
        return bool(getattr(self.signals, name, False))

    def closing(self) -> bool:
        return self.closed or self._signal("terminate") or self._signal("closing")

    def warm(self, m: Match) -> None:
        """While you make the first move, the sister who answers it gets ready (mind.warm). Not when she moves first: then she's at it already."""
        turn = m.game.turn(m.state)
        there = [s["pid"] for s in m.seats if s["kind"] == "sister"]
        if there and turn and all(m.seats[i]["kind"] in ("human", "guest") for i in turn):
            threading.Thread(target=mind.warm, args=(m, there[0]), name="game-warm", daemon=True).start()

    def let_them_finish(self, m: Match, speech: bool = True) -> None:
        """What somebody is saying is heard before the next sister moves; the chat goes first. speech=False: only the chat, and you talking."""
        timed = m.status == "playing" and m.game.deadline(m.state) is not None      # her clock is running
        until = time.monotonic() + (6 if timed else 25) * speed
        while time.monotonic() < until and not self.closing() and m.status == "playing" and any(
                self._signal(x) for x in (("AI_speaking",) if speech else ()) + ("AI_thinking", "agent_turn_active", "human_speaking")):
            time.sleep(0.15)

    def say(self, m: Match, who: str, line: str) -> None:
        """Her line at the table: in the match's talk, and spoken when that's on."""
        m.talk(who, mind.NAMES[who], mind.shown(line), "watching" if m.seat_of(who) is None else "")
        if self.signals is None or not settings.load()["voice"] or self._signal("do_not_disturb") or self._signal("human_speaking"):
            return
        try:
            from modules import duo
            if duo._voice_on(self.signals):
                duo._speak(self.signals, "shadow" if who == "lux" else "lumi", line)
        except Exception as e:
            print(f"[GameRoom] couldn't speak: {type(e).__name__}: {e}")

    def reactions(self, m: Match, big: int, mover: str, own: bool = False) -> None:
        """Maybe one of them says something about what just happened. Never on every move. own: her game brain moved, so the words
        about it come now, and beside the match: the next move doesn't wait for them."""
        if m.status == "over":
            return                                          # after() has the last word
        level = settings.load()["commentary"]
        who = [w for w in m.sisters() if own or w != mover]
        if not who or not mind.wants_to_react(m, level, big):
            return
        w = m.rng.choice(who)
        what = next((x["text"] for x in reversed(m.visible(m.seat_of(w))) if x["kind"] == "event" and x.get("big", 0) >= min(big, 2)), "")
        if what and (own or any(s.get("mode") == "pro" for s in m.seats)):
            self._beside(m, lambda: self._line(m, w, lambda: mind.react(m, w, what)))
        elif what:
            self._line(m, w, lambda: mind.react(m, w, what))

    def _beside(self, m: Match, say: Callable[[], None]) -> None:
        with m.lock:
            if m.remarking:                                 # she's still on the last one: this moment passes
                return
            m.remarking = True

        def run():
            try:
                say()
            except Exception as e:
                print(f"[GameRoom] table talk: {type(e).__name__}: {e}")
            finally:
                m.remarking = False
        threading.Thread(target=run, name="game-remark", daemon=True).start()

    def _line(self, m: Match, who: str, make: Callable[[], str]) -> None:
        self.let_them_finish(m)
        with m.lock:
            m.busy = who
            m.changed()
        try:
            line = make()
        except mind.Offline:
            line = ""
        finally:
            with m.lock:
                m.busy = ""
                m.changed()
        if line and not self.closing():
            self.say(m, who, line)

    def heard(self, m: Match, pid: str, name: str, text: str) -> None:
        """Somebody wrote or said something at the table. A sister answers when it's for her, or when she's the only one there."""
        text = core.clean_text(text, 300)
        if not text:
            return
        m.talk(pid, name, text)
        there = m.sisters()
        if not there or m.status in ("waiting", "stopped"):
            return
        low = text.lower()
        called = [w for w in there if w in low]
        both = any(x in low for x in ("both of you", "you two", "you guys"))
        who = there if both else called or [m.rng.choice(there)]
        if not called and not both and len([s for s in m.seats if s["kind"] in ("human", "guest")]) > 1 and "?" not in text:
            return                                          # people talking among themselves

        def say():
            for w in who:
                if m.status != "stopped" and not self.closing():
                    self._line(m, w, lambda w=w: mind.answer(m, w, name, text, "both of you" if both else ""))

        def run():
            while True:
                with m.lock:
                    todo, m.answering = m.answering, None
                    if todo is None or m.status == "stopped" or self.closing():
                        m.talking = False
                        return
                try:
                    todo()
                except Exception as e:
                    print(f"[GameRoom] table talk: {type(e).__name__}: {e}")
        with m.lock:                                        # one answer at a time; while they think, only the newest line waits
            m.answering = say
            if m.talking:
                return
            m.talking = True
        threading.Thread(target=run, name="game-talk", daemon=True).start()

    def after(self, m: Match) -> None:
        """The match is over: a last word, then whoever wants to know."""
        level = settings.load()["commentary"]
        there = m.sisters()
        if there and level != "quiet":
            first = m.rng.choice(there)
            for w in [first] + ([x for x in there if x != first] if m.rng.random() < 0.6 else []):
                self._line(m, w, lambda w=w: mind.react(m, w, m.ending()))
        try:                                                # so they can bring it up in the chat, as something that really happened
            from modules import perception
            if there and self.signals is not None:
                perception.note("game", "normal", f"{m.game.name} in the Game Room ended. {m.ending()}", salience=0.5, silent=True)
        except Exception:
            pass
        for fn in list(self.on_over):
            try:
                fn(m)
            except Exception as e:
                print(f"[GameRoom] after a match: {type(e).__name__}: {e}")

    def stopped(self, m: Match) -> None:
        for fn in list(self.on_stop):
            fn(m)

    def close(self) -> None:
        self.closed = True
        for m in list(self.matches.values()):
            with m.lock:
                if m.status == "playing":
                    m.pause("Lumi was closed.")
                m.changed()


_shared: Dict[str, Room] = {}


def shared(signals=None, modules=None) -> Room:
    r = _shared.get("r")
    if r is None or (signals is not None and r.signals is not signals):
        r = _shared["r"] = Room(signals, modules)
    return r
