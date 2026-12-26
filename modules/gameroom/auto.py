"""Playing without being asked: the sisters start matches with each other or the computer, and may ask you to play.

Both are off until you switch them on in the Game Room, separately. Switched off, nothing starts and nothing is asked. On, they
still wait for a quiet moment: not in Gaming Mode, a call or Do Not Disturb, not while anybody talks, and not while you're
busy with them. Which game, whether her sister feels like it, and whether there's a rematch is up to them (one short call each).
"""

from __future__ import annotations

import random
import threading
import time
from typing import Any, Dict, Optional

from modules.gameroom import core, mind, settings, store
from modules.gameroom.core import Illegal
from modules.gameroom.room import SISTERS, Match, Room

TICK_S = 20.0
QUIET_S = 180.0                   # since you last said something
BETWEEN_S = (20 * 60, 50 * 60)    # between two matches of their own
ASK_EVERY_S = 90 * 60             # between two invitations
AFTER_NO_S = 4 * 3600
ANSWER_S = 10 * 60                # an invitation stands this long
HERE_S = 120.0                    # you count as here when you touched the PC this recently
MOST_REMATCHES = 2


TIRED = "They'll carry on when it's quiet again."


def blocked(room: Room) -> str:
    """Why a match of their own can't go on now, or ""."""
    from modules import duo_settings, gaming_mode, resource_governor
    if not settings.load()["autonomous"]:
        return "You've switched off matches of their own."
    s = room.signals
    if gaming_mode.is_enabled() or resource_governor.mode() == "game" or not duo_settings.talking() or any(
            getattr(s, x, False) for x in ("do_not_disturb", "call_active")):
        return TIRED
    return ""


class Host:
    def __init__(self, room: Room, rng: Optional[random.Random] = None, clock=time.time):
        self.room, self.rng, self.clock = room, rng or random.Random(), clock
        self.next_match = clock() + self.rng.uniform(60, 600)
        self.next_ask = clock() + self.rng.uniform(600, 2400)
        room.on_over.append(self.over)

    # ---- when ----
    def quiet(self) -> bool:
        """Nothing going on that a game would get in the way of."""
        s = self.room.signals
        from modules import duo_settings, gaming_mode, resource_governor
        if gaming_mode.is_enabled() or resource_governor.mode() == "game" or not duo_settings.talking() or self.room.closing():
            return False
        if any(getattr(s, x, False) for x in ("do_not_disturb", "call_active", "AI_thinking", "AI_speaking", "human_speaking", "agent_turn_active")):
            return False
        return self.clock() - (getattr(s, "last_message_time", 0) or 0) > QUIET_S

    def tick(self) -> str:
        """One look round. Returns what it did ("", "match", "asked")."""
        now, on = self.clock(), settings.load()
        r = self.room
        if r.asked and now - r.asked["at"] > ANSWER_S:
            r.asked = None                               # no answer is an answer too; she doesn't nag
            self.next_ask = now + ASK_EVERY_S * 2
        if not (on["autonomous"] or on["invites"]) or r.playing() or not self.quiet():
            return ""
        m = next((x for x in r.live() if x.by == "auto" and x.status == "paused" and x.pause_why == TIRED), None)
        if m and not blocked(r):
            m.resume()
            return "match"
        from modules.gameroom import night
        n = night.shared(r).data
        if n and n["status"] in ("playing", "break"):
            return ""
        if on["invites"] and not r.asked and now >= self.next_ask and self._here():
            self.next_ask = now + ASK_EVERY_S * self.rng.uniform(1, 1.6)
            return self.ask_you()
        if on["autonomous"] and now >= self.next_match:
            self.next_match = now + self.rng.uniform(*BETWEEN_S)
            return self.own_match()
        return ""

    @staticmethod
    def _here() -> bool:
        try:
            import lumi_platform
            idle = lumi_platform.idle_seconds()
        except Exception:
            return False
        return idle is not None and idle < HERE_S

    # ---- what ----
    def own_match(self) -> str:
        who = self.rng.choice(SISTERS)
        other = SISTERS[1 - SISTERS.index(who)]
        want = mind.choose(who, [g for g in core.games().values() if g.seats[0] <= 2 or g.id == "social"], self.rng)
        if want is None:
            return ""
        g, foe = want["game"], want["with"]
        if foe == "sister" and not mind.accepts(other, who, g, want["say"]):
            foe = "computer"
        seats: list = [who, other] if foe == "sister" else [who, {"who": "bot", "level": self.rng.choice(g.levels)}]
        while len(seats) < g.seats[0]:
            seats.append({"who": "bot", "level": "medium"})
        if not settings.load()["autonomous"] or not self.quiet() or self.room.playing():    # you were faster than they were at deciding
            return ""
        self.room.start(g.id, seats[:g.seats[1]], None, by="auto", shuffle=not g.needs_teams and not g.coop, reveal=True)
        return "match"

    def ask_you(self) -> str:
        who = self.rng.choice(SISTERS)
        want = mind.choose(who, [g for g in core.games().values() if g.seats[0] <= 2], self.rng, you=True)
        if want is None or not want["say"] or not settings.load()["invites"] or not self.quiet():
            return ""
        self.room.asked = {"who": who, "game": want["game"].id, "line": mind.shown(want["say"]), "at": self.clock()}
        s = self.room.signals
        from modules import duo
        key = "shadow" if who == "lux" else "lumi"
        duo.post(s, key, want["say"], speak=settings.load()["voice"] and duo._voice_on(s), to="User")
        return "asked"

    # ---- afterwards ----
    def over(self, m: Match) -> None:
        """A match of their own ended: maybe once more, if they both feel like it."""
        self.next_match = max(self.next_match, self.clock() + BETWEEN_S[0])
        on = settings.load()
        if m.by != "auto" or not on["autonomous"] or m.coop or m.people() or m.next or m.stats.get("again", 0) >= MOST_REMATCHES or not self.quiet():
            return
        sides = [i for i, s in enumerate(m.seats) if s["kind"] == "sister"]
        won = m.result["winners"]
        asks = next((i for i in sides if i not in won), sides[0] if sides else None)
        if asks is None or not mind.again(m, m.seats[asks]["pid"]):
            return
        if any(i != asks and not mind.again(m, m.seats[i]["pid"]) for i in sides):
            return
        if not settings.load()["autonomous"] or not self.quiet() or self.room.playing():
            return
        new = self.room.rematch(m)
        new.stats["again"] = m.stats.get("again", 0) + 1


def answered(room: Room, yes: bool, me: Dict[str, str]) -> Optional[Match]:
    """You answered her invitation."""
    a, room.asked = room.asked, None
    if a is None:
        raise Illegal("Nobody is waiting for an answer.")
    if not yes:
        h = _host.get("h")
        if h:
            h.next_ask = h.clock() + AFTER_NO_S
        return None
    g = core.game(a["game"])
    seats: list = ["me", a["who"]] + [{"who": "bot", "level": "medium"}] * max(0, g.seats[0] - 2)
    return room.start(g.id, seats, me, by=me["pid"], shuffle=not g.needs_teams and not g.coop)


_host: Dict[str, Host] = {}


def start(room: Room) -> Host:
    """The thread that looks round every 20 seconds. It reads two switches and goes back to sleep unless one is on."""
    if "h" in _host and _host["h"].room is room:
        return _host["h"]
    h = _host["h"] = Host(room)

    def run():
        while not room.closing():
            time.sleep(TICK_S)
            try:
                h.tick()
            except (mind.Offline, Illegal) as e:
                print(f"[GameRoom] no match of their own just now: {e}")
            except Exception as e:
                print(f"[GameRoom] {type(e).__name__}: {e}")
    threading.Thread(target=run, name="gameroom-auto", daemon=True).start()
    return h
