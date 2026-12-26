"""Game Night: several matches in a row with one score. Also tournaments (everybody meets everybody, or knock-out).

The plan is made at the start and kept in the database; one match runs at a time. Between two there's a break in which you can
go on at once, pause or end it; nobody has to stay. A win is 3 points, a draw 1.
"""

from __future__ import annotations

import itertools
import random
import secrets
import threading
import time
from typing import Any, Dict, List, Optional

from modules.gameroom import core, mind, settings, store
from modules.gameroom.core import Illegal
from modules.gameroom.room import SISTERS, Match, Room

BREAK_S = 20.0
MOST_MATCHES = 40


def brief(n: Dict[str, Any]) -> Dict[str, Any]:
    return {k: n.get(k) for k in ("id", "status", "how", "created", "players", "score", "champion", "done")} | {"total": len(n["plan"])}


class Night:
    def __init__(self, room: Room):
        self.room, self.data, self.lock = room, None, threading.RLock()
        self.timer: Optional[threading.Timer] = None
        room.on_over.append(self._over)
        room.on_stop.append(self._stopped)
        room.load()
        last = next(iter(store.nights(1)), None)
        if last and last["status"] in ("playing", "break"):
            last["status"], last["next_at"] = "paused", None
            self.data = last
            self._save()
        elif last and last["status"] == "paused":
            self.data = last

    def public(self) -> Optional[Dict[str, Any]]:
        with self.lock:
            n = self.data
            if not n:
                return None
            now = n["plan"][n["done"]] if n["done"] < len(n["plan"]) else None
            return {**brief(n), "match": n["match"], "next": now, "in": max(0, round(n["next_at"] - time.time())) if n.get("next_at") else None,
                    "results": n["results"], "idea": n.get("idea", ""), "early": bool(n.get("early")), "wish": n.get("wish")}

    def _save(self) -> None:
        store.save_night(self.data)

    def start(self, spec: Dict[str, Any], who: Dict[str, str]) -> None:
        with self.lock:
            if self.data and self.data["status"] in ("playing", "break", "paused"):
                raise Illegal("A Game Night is on already. End it first.")
            games = [core.game(g).id for g in (spec.get("games") if isinstance(spec.get("games"), list) else [])][:12]
            specs = spec.get("players") if isinstance(spec.get("players"), list) else []
            how = spec.get("how", "rounds")
            rounds = core.whole(spec.get("rounds", 1), 1, 5, "number of rounds")
            if not games:
                raise Illegal("Pick at least one game.")
            if how not in ("rounds", "league", "knockout"):
                raise Illegal("Pick how you want to play.")
            players: List[Dict[str, Any]] = []
            for x in specs[:8]:
                first = core.game(games[0])
                if isinstance(x, dict) and x.get("mode") in ("assist", "pro"):      # kept for the games that have it
                    s = {**self.room.seat({**x, "mode": "own"}, who, players, first), "mode": x["mode"]}
                else:
                    s = self.room.seat(x, who, players, first)
                    if s["kind"] == "sister" and not (isinstance(x, dict) and x.get("mode")):
                        s.pop("mode")                                           # as usual in each game
                if s["kind"] == "open":
                    raise Illegal("Everybody in a Game Night needs a name.")
                if s["kind"] == "bot":
                    s["pid"] = f"bot:{s['level']}:{sum(p['kind'] == 'bot' for p in players)}"
                if any(p["pid"] == s["pid"] for p in players):
                    raise Illegal(f"{s['name']} is in twice.")
                players.append(s)
            if len(players) < 2:
                raise Illegal("A Game Night needs at least two players.")
            rng = random.Random(secrets.randbits(48))
            pairs = how != "rounds"
            fits = [g for g in games if (core.game(g).seats[0] <= 2 <= core.game(g).seats[1] and not core.game(g).coop if pairs else True)]
            if not fits:
                raise Illegal("None of those games can be played by two against each other.")
            plan: List[Dict[str, Any]] = []
            ids = [p["pid"] for p in players]
            if how == "rounds":
                for r in range(rounds):
                    order = list(fits)
                    if spec.get("random") is True:
                        rng.shuffle(order)
                    for g in order:
                        low, high = core.game(g).seats
                        plan += [{"game": g, "who": list(t)} for t in self._tables(ids, low, high, r)]
            elif how == "league":
                for r in range(rounds):
                    for i, (a, b) in enumerate(itertools.combinations(ids, 2)):
                        g = rng.choice(fits) if spec.get("random") is True else fits[(i + r) % len(fits)]
                        plan.append({"game": g, "who": [a, b] if (i + r) % 2 == 0 else [b, a]})
            else:
                rng.shuffle(ids)
                plan = self._bracket(ids, fits, 1, rng)
            if not plan:
                raise Illegal("Those games don't fit that many players.")
            for g, size in {(x["game"], len(x["who"])) for x in plan}:
                try:
                    self.room.fits(core.game(g), size)
                except Illegal as e:
                    raise Illegal(f"{core.game(g).name} doesn't work with {size} players: {e}") from None
            self.data = {"id": secrets.token_hex(6), "how": how, "players": players, "plan": plan[:MOST_MATCHES], "done": 0, "status": "playing", "match": None,
                         "score": {p["pid"]: 0 for p in players}, "results": [], "created": time.time(), "next_at": None, "champion": None, "by": who["pid"],
                         "games": fits, "round": 1, "seed": rng.randrange(10 ** 9)}
            self._save()
        self._play_next()

    @staticmethod
    def _tables(ids: List[str], low: int, high: int, r: int) -> List[List[str]]:
        """Everybody at one table when they fit; else tables of `high`, turned a little each round."""
        ids = ids[r % len(ids):] + ids[:r % len(ids)]
        if low <= len(ids) <= high:
            return [ids]
        if len(ids) < low:
            return []
        if high == 2:
            return [[a, b] for a, b in itertools.combinations(ids, 2)]
        return [t for i in range(0, len(ids), high) if len(t := ids[i:i + high]) >= low]

    @staticmethod
    def _bracket(ids: List[str], games: List[str], r: int, rng: random.Random) -> List[Dict[str, Any]]:
        return [{"game": rng.choice(games), "who": [ids[i], ids[i + 1]], "round": r} for i in range(0, len(ids) - 1, 2)]

    def _play_next(self) -> None:
        with self.lock:
            n = self.data
            if not n or n["status"] not in ("playing", "break") or n["match"]:      # a second press, or the break's timer
                return
            if n["done"] >= len(n["plan"]):
                return self._finish()
            step, by_id = n["plan"][n["done"]], {p["pid"]: p for p in n["players"]}
            g = core.game(step["game"])
            seats = [by_id[p] for p in step["who"]]
            spec, me = [], None
            for s in seats:
                if s["kind"] == "bot":
                    spec.append({"who": "bot", "level": s["level"] if s["level"] in g.levels else g.levels[-1]})
                elif s["kind"] == "sister":
                    mode = s.get("mode") or self.room.usual(g)
                    spec.append({"who": s["pid"], "mode": mode if {"assist": g.assist, "pro": g.brain}.get(mode) else "own"})
                else:
                    spec.append("me")
                    me = s
            try:
                m = self.room.start(g.id, spec, me, watching=[s for s in SISTERS if s not in step["who"]] if any(p["pid"] in SISTERS for p in n["players"]) else (),
                                    by=n["by"], night=n["id"], shuffle=n["how"] == "rounds")
            except Illegal as e:
                n["status"], n["idea"] = "paused", str(e)
                return self._save()
            n["status"], n["match"], n["next_at"], n["wish"] = "playing", m.id, None, None
            n["seats"] = {s["pid"]: s["name"] for s in seats}
            self._save()

    def _over(self, m: Match) -> None:
        with self.lock:
            n = self.data
            if not n or m.id != n["match"] or n["status"] not in ("playing", "paused"):
                return
            step = n["plan"][n["done"]]
            pids = self._pids(m, step["who"])
            won = [pids[i] for i in m.result["winners"] if pids[i]]      # nobody scores with a seat they left
            for p in won:
                n["score"][p] += 3
            if not m.result["winners"] and not m.result.get("coop") and not m.result.get("nobody"):
                for p in filter(None, pids):
                    n["score"][p] += 1
            n["results"].append({"game": m.game.id, "match": m.id, "won": won, "ending": m.ending()})
            n["done"] += 1
            n["match"] = None
            if n["how"] == "knockout":
                step["through"] = won[0] if won else random.Random(f"{n['seed']}:{n['done']}").choice([p for p in pids if p] or step["who"])       # a draw is decided by lot
                self._next_round(n)
            if n["done"] >= len(n["plan"]):
                self._finish()
                return
            if n["status"] == "playing":
                n["status"], n["next_at"] = "break", time.time() + BREAK_S
                self._after_break(BREAK_S)
                self._suggest()
            self._save()

    def _stopped(self, m: Match) -> None:
        """The match was called off: the night waits, and Resume plays that one again."""
        with self.lock:
            n = self.data
            if n and m.id == n["match"] and n["status"] in ("playing", "paused"):
                n["status"], n["match"], n["next_at"] = "paused", None, None
                self._save()

    def _pids(self, m: Match, who: List[str]) -> List[Optional[str]]:
        """Which player of the night sat where (seats may have been shuffled; two computers can share a level).
        None: somebody else took the seat over."""
        left, out = list(who), []
        for i, s in enumerate(m.seats):
            p = None if i in m.stats.get("swapped", ()) else next((x for x in left if x == s["pid"] or (s["kind"] == "bot" and x.startswith(s["pid"] + ":"))), None)
            if p:
                left.remove(p)
            out.append(p)
        return out

    def _next_round(self, n: Dict[str, Any]) -> None:
        r = n["round"]
        this = [x for x in n["plan"] if x.get("round") == r]
        if n["done"] < len(n["plan"]) or not all("through" in x for x in this):
            return
        seen = [p for x in this for p in x["who"]]
        ids = [x["through"] for x in this] + [p["pid"] for p in n["players"] if r == 1 and p["pid"] not in seen] + n.pop("bye", [])
        if len(ids) < 2:
            n["champion"] = ids[0]
            return
        if len(ids) % 2:
            n["bye"] = [ids[-1]]
        n["round"] += 1
        n["plan"] += self._bracket(ids[:len(ids) - len(ids) % 2], n["games"], n["round"], random.Random(f"{n['seed']}:{n['round']}"))

    def _finish(self, early: bool = False) -> None:
        n = self.data
        n["early"] = early
        n["status"], n["match"], n["next_at"] = "over", None, None
        if not n["champion"] and n["results"] and not early:
            best = max(n["score"].values())
            top = [p for p, x in n["score"].items() if x == best]
            n["champion"] = top[0] if len(top) == 1 else None
        self._save()

    def _after_break(self, seconds: float) -> None:
        if self.timer:
            self.timer.cancel()
        self.timer = threading.Timer(seconds, self._play_next)
        self.timer.daemon = True
        self.timer.start()

    def _suggest(self) -> None:
        """One of the sisters may say what she'd like next. It's only a wish: you press the button, or the plan goes on."""
        n = self.data
        here = [p["pid"] for p in n["players"] if p["pid"] in SISTERS]
        rng, at = random.Random(f"{n['seed']}:wish:{n['done']}"), n["done"]
        size = len(n["plan"][at]["who"])
        fits = [g for g in core.games().values() if g.id != n["plan"][at]["game"] and g.seats[0] <= size <= g.seats[1] and not g.coop and not g.needs_teams]
        if not here or not fits or settings.load()["commentary"] == "quiet" or rng.random() < 0.5:
            return
        who = rng.choice(here)

        def run():
            try:
                want = mind.choose(who, fits, rng, night=True)
            except mind.Offline:
                return
            with self.lock:
                if want and self.data is n and n["status"] == "break" and n["done"] == at:
                    n["wish"] = {"who": who, "game": want["game"].id, "line": mind.shown(want["say"])}
        threading.Thread(target=run, name="night-wish", daemon=True).start()

    def go_on(self, wish: bool = False) -> None:
        with self.lock:
            if not self.data or self.data["status"] != "break":
                raise Illegal("There's no break to skip.")
            if wish and self.data.get("wish"):
                self.data["plan"][self.data["done"]]["game"] = self.data["wish"]["game"]
            if self.timer:
                self.timer.cancel()
        self._play_next()

    def _current(self) -> Optional[Match]:
        return self.room.matches.get(self.data["match"]) if self.data and self.data["match"] else None

    def pause(self) -> None:
        with self.lock:
            if not self.data or self.data["status"] not in ("playing", "break"):
                raise Illegal("There's no Game Night to pause.")
            if self.timer:
                self.timer.cancel()
            self.data["status"], self.data["next_at"] = "paused", None
            m = self._current()
            if m and m.status == "playing":
                m.pause()
            self._save()

    def resume(self) -> None:
        with self.lock:
            if not self.data or self.data["status"] != "paused":
                raise Illegal("There's no paused Game Night.")
            self.data["status"] = "playing"
            m = self._current()
            if m and m.status == "paused":
                m.resume()
                return self._save()
            if m and m.status == "playing":
                return self._save()
        self._play_next()

    def stop(self) -> None:
        with self.lock:
            if not self.data or self.data["status"] == "over":
                raise Illegal("There's no Game Night on.")
            if self.timer:
                self.timer.cancel()
            m = self._current()
            n_left = len(self.data["plan"]) - self.data["done"]
            self._finish(early=n_left > 0)
            if m:
                m.stop("Game Night was ended.")


_shared: Dict[int, Night] = {}


def shared(room: Room) -> Night:
    if id(room) not in _shared:
        _shared.clear()
        _shared[id(room)] = Night(room)
    return _shared[id(room)]
