"""What you say or type to them that belongs to the Game Room: "Lumi, play chess with me", "both of you against the hardest
bot", "pause the game", "knight to f3".

Rules, no model, and strict: a sentence is a command only when every word in it is part of one, so "I played chess with my
uncle" stays a conversation. A move is only looked for when you sit at a table, and the game itself reads it. Everything goes
through the same checks as the page.
"""

from __future__ import annotations

import re
import time
from typing import Any, Dict, List, Optional

from modules.gameroom import core, settings
from modules.gameroom.core import Illegal
from modules.gameroom.room import SISTERS, Match, Room

NAMES = {
    "chess": "chess", "wordle": "wordle battle|word battle|wordle", "liars_dice": "liar'?s dice|liars? dice", "card_chaos": "card chaos",
    "drawing": "wonky lines|draw and guess|drawing and guessing|drawing game|guess the drawing|the drawing game", "defusal": "puzzle defusal|defusal|the defusal game",
    "word_agents": "word agents", "battleship": "battle ?ships?", "ultimate": "ultimate tic[- ]?tac[- ]?toe|ultimate",
    "trivia": "trivia showdown|trivia|a quiz|quiz", "mystery": "mystery detective|the detective game|detective|a mystery",
    "social": "night ferry|the night ferry|social deduction|the hidden role game"}
_WORDS = set("""play start begin game games match round of a an the with against me us you lumi lux your sister her both two together versus vs each other
challenge challenges to at lets let's let can could we want wanna do i i'd like to please now another new bot bots computer computers hardest hard
medium easy easiest strongest opponent level team up on my quick some hey ok okay and everyone all three for go have will would how about it at then plus
yourselves yourself alone by our turn one more again difficulty as""".split())
_GO = re.compile(r"\b(?:play|start|begin|challenges?|game of|round of|match of|up for|how about|(?:lumi|lux|you|me|us) (?:against|versus|vs))\b")
_LEVEL = {"easy": "easy", "easiest": "easy", "medium": "medium", "hard": "hard", "hardest": "hard", "strongest": "hard"}
_NAME = re.compile(r"^(?:hey |ok(?:ay)? )?(lumi|lux)\b[,:!]?\s*", re.I)
_GAME = r"(?:the |this |our )?(?:game|match|round)"
_DO = (("pause", rf"pause {_GAME}|stop the clock"), ("resume", rf"(?:resume|unpause|continue|carry on with|go on with) {_GAME}"),
       ("stop", rf"(?:stop|end|quit|cancel|abort) {_GAME}"), ("leave", rf"i(?:'m| am) (?:leaving|quitting) {_GAME}|(?:leave|let me leave) {_GAME}"),
       ("rematch", r"(?:(?:i want|i'd like|start|let's (?:have|play)|give me|how about) )?(?:a |another )?rematch"),
       ("next", rf"(?:i want to|i'd like to|let me|can i) (?:join|play)(?: in)? (?:the )?next (?:round|game|match|one)"),
       ("watch", r"(?:i want to|i'd like to|let me|can i) (?:spectate|watch)(?: (?:the|this|your) (?:game|match|round|one))?"),
       ("night_start", r"(?:(?:let's (?:have|do|start)|start|begin) )?(?:a )?game night"), ("night_stop", r"(?:end|stop) (?:the )?game night"),
       ("night_pause", r"pause (?:the )?game night"), ("night_resume", r"(?:resume|continue) (?:the )?game night"))
_YES = re.compile(r"(?:yes|yeah|yep|sure|ok(?:ay)?|fine|bring it(?: on)?|let's (?:go|do it|play)|you're on|deal|i'm in)(?: please)?(?:,? (?:lumi|lux|let's go|let's play))?", re.I)
_NO = re.compile(r"(?:no|nope|nah|not now|maybe later|later|not today|no thanks?|no thank you)(?:,? (?:lumi|lux|maybe later|not now|later|thanks?))?", re.I)
_waiting: Dict[str, Any] = {}                           # "Which game?" was asked


def which_game(text: str) -> str:
    found = [(m.end() - m.start(), gid) for gid, rx in NAMES.items() if rx and gid in core.games() for m in [re.search(rf"\b(?:{rx})\b", text)] if m]
    return max(found)[1] if found else ""


_SHORT = {"stop": "stop the game", "pause": "pause the game", "resume": "resume the game", "continue": "resume the game", "leave": "leave the game", "night": "game night",
          "watch": "let me watch", "next": "let me join the next round"}


def ordered(text: str, speaker: str = "lumi") -> Optional[Dict[str, Any]]:
    """The same after !game, where it's clear that a game is meant."""
    low = " ".join(text.lower().split())
    return parse(_SHORT.get(low, text), speaker) or parse(f"play {text}", speaker) or parse(f"play a game {text}", speaker)


def parse(text: str, speaker: str = "lumi") -> Optional[Dict[str, Any]]:
    """{"do": ...} for a clear command, else None. speaker: who the chat is with, so who "you" is."""
    raw = (text or "").replace("\u2019", "'").strip()
    if not raw or len(raw) > 160 or "\n" in raw or raw.startswith("!"):
        return None
    called = _NAME.match(raw)
    if called and re.match(r"(?:against|versus|vs)\b", raw[called.end():], re.I):
        called = None                                       # "Lumi against Lux": a side, not somebody spoken to
    body = raw[called.end():] if called else raw
    low = re.sub(r"\s+", " ", re.sub(r"[,.!?;:]+", " ", body.lower())).strip()
    low = re.sub(r"^(?:please|can you|could you|would you|ok(?:ay)?|hey) ", "", re.sub(r" please$", "", low))
    you = called.group(1).lower() if called else speaker
    if re.match(r"how (?!about\b)", low) or "my sister" in low:
        return None
    for what, rx in _DO:
        if re.fullmatch(rx, low):
            return {"do": what}
    if not _GO.search(low) or re.match(r"(?:do|did|have|are|were|does|why|when|who|what|have you|i|we|they) ?(?:you |we |they )?(?:ever |like |play(?:ed|ing)?\b)", low) \
            and not re.match(r"(?:i want|i'd like|we |do you want)", low):
        return None
    gid = which_game(low)
    rest = re.sub(rf"\b(?:{NAMES[gid]})\b", " ", low) if gid else low
    words = rest.split()
    if any(w.replace("lux's", "lux") not in _WORDS and core.number_in(w) is None for w in words):
        return None
    if not gid and not re.search(r"\bgame\b|\bsomething\b|\bplay with (?:me|us|you|lumi|lux|each other)\b|\bplay each other\b|\b(?:against|versus|vs|with|challenges?)\b", rest):
        return None
    sides = re.split(r"\b(?:against|versus|vs)\b", rest, maxsplit=1)
    m = re.match(r"(.*?)\bchallenges?\b(.*)", rest)
    if m and len(sides) == 1:
        sides = [m[1] + " you " if not re.search(r"\b(?:i|we|lumi|lux)\b", m[1]) else m[1], re.sub(r"\bto\b.*", "", m[2])]

    def people(part: str, first: bool) -> List[Any]:
        out: List[Any] = []
        w = part.split()
        if any(x in w for x in ("both", "sister", "yourselves", "everyone", "all")) or "each other" in part or "you two" in part:
            out += list(SISTERS)
        out += [x for x in SISTERS if x in w and x not in out]
        if "you" in w and you in SISTERS and you not in out:
            out.append(you)
        if any(x in w for x in ("me", "i", "i'd", "us", "we", "let's", "lets", "my", "our", "everyone", "all")) and not re.search(r"\blet (?:lumi|lux)", part):
            out.append("me")
        level = next((_LEVEL[x] for x in w if x in _LEVEL), "medium")
        count = next((n for x in w if x not in ("to", "for") and (n := core.number_in(x)) and re.search(rf"\b{x}\s+(?:\w+ )?(?:bots|computers)\b", part)), 1)
        if re.search(r"\b(?:bots?|computers?|opponent)\b", part):
            out += [{"who": "bot", "level": level}] * max(1, min(7, count))
        return out
    a = people(sides[0], True)
    b = people(sides[1], False) if len(sides) > 1 else []
    # an order without a subject is to her: "play chess with me", "play against the hardest bot"
    subject = re.match(r"(?:(?:let )?(?:me|us)\b|let's|lets|i\b|i'd|we\b|lumi|lux|both|you|let (?:lumi|lux))", rest)
    if not subject and you in SISTERS and you not in a and you not in b and "each other" not in rest:
        a.insert(0, you)
    if re.match(r"(?:let's|lets|we\b)", rest) and you in SISTERS and not any(x in SISTERS for x in a + b) and not any(isinstance(x, dict) for x in a + b):
        a.append(you)
    if re.search(r"\b(?:you|let's) .*\byou\b", rest) and you not in a + b:
        a.append(you)
    seen: List[Any] = []
    sideways: List[int] = []
    for k, side in enumerate((a, b)):
        for x in side:
            if isinstance(x, dict) or x not in seen:
                seen.append(x)
                sideways.append(k)
    if len(seen) == 1 and seen[0] == "me" and you in SISTERS:
        seen, sideways = ["me", you], [0, 1]
    return {"do": "start", "game": gid, "seats": seen, "sides": sideways if b else [], "level": next((_LEVEL[w] for w in words if w in _LEVEL), "")} if seen else None


def begin(room: Room, cmd: Dict[str, Any], me: Dict[str, str]) -> str:
    """Start what was asked. The sentence for the chat."""
    g = core.game(cmd["game"])
    seats, sides = list(cmd["seats"]), list(cmd["sides"])
    low, high = g.seats
    if len(seats) == 1 and low <= 1:
        pass
    while len(seats) < max(low, 2 if len(seats) == 1 and low > 1 else low):
        seats.append({"who": "bot", "level": cmd.get("level") or "medium"})
        if sides:
            sides.append(0 if sides.count(0) < sides.count(1) else 1)
    if len(seats) > high:
        return f"{g.name} is for {'two' if high == 2 else f'at most {high}'}. Who's playing?"
    if g.needs_teams and len(seats) % 2 and not g.uneven:
        seats.append({"who": "bot", "level": cmd.get("level") or "medium"})
        sides = sides and sides + [0 if sides.count(0) < sides.count(1) else 1]
    teams = sides or None
    if teams and not g.needs_teams:
        size = {teams.count(t) for t in set(teams)}
        if not g.team_sizes or any(x not in g.team_sizes for x in size) or (len(size) > 1 and not g.uneven):
            teams = None                                                # everybody for themselves
    watching = [] if any(s in SISTERS for s in seats) and "me" in seats else []
    m = room.start(g.id, seats, me, teams=teams, watching=watching, by=me["pid"], shuffle=not teams and not g.is_coop(core.checked_options(g, None)))
    who = " and ".join([", ".join(m.names()[:-1]), m.names()[-1]]) if len(m.seats) > 1 else m.names()[0]
    return f"{g.name}: {who}. The table is open in the Game Room."


def command(room: Room, text: str, me: Dict[str, str], speaker: str = "lumi", order: bool = False) -> Optional[str]:
    """None: this has nothing to do with the games. Otherwise it has been done, and this is what to tell you ("" for nothing: the
    board shows it)."""
    try:
        return _command(room, text, me, speaker, order)
    except Illegal as e:
        return str(e)


def _command(room: Room, text: str, me: Dict[str, str], speaker: str, order: bool = False) -> Optional[str]:
    from modules.gameroom import auto, night
    pid, plain = me["pid"], re.sub(r"[.!?]+$", "", (text or "").strip())
    if room.asked and time.time() - room.asked["at"] < auto.ANSWER_S:
        # a bare "yes" only right after she asked; later you'd have to say what you mean
        if _YES.fullmatch(plain) and (not room.asked.get("passed") and time.time() - room.asked["at"] < 90 or re.search(r"\b(?:lumi|lux|play)\b", plain, re.I)):
            auto.answered(room, True, me)
            return ""
        if _NO.fullmatch(plain):
            auto.answered(room, False, me)
            return None                                                 # she hears the no herself
        if room.asked:
            room.asked["passed"] = True
    if _waiting and time.time() - _waiting["at"] < 40:
        low = plain.lower()
        gid, cmd = which_game(low), _waiting["cmd"]
        mine = _waiting["pid"] == pid
        if mine:
            _waiting.clear()                                            # the next thing you say is the answer, or there is none
        rest = re.sub(rf"\b(?:{NAMES[gid]})\b", " ", low) if gid else ""
        if mine and gid and re.fullmatch(r"(?:\W|\b(?:let's|lets|play|how about|maybe|um+|uh|oh|then|i'd like|i want|we could|can we|a|game|round|of|please|the|ok|okay|yes|some|lumi|lux|to|do)\b)*", rest):
            return begin(room, {**cmd, "game": gid}, me)
    m = room.of(pid)
    cmd = (ordered if order else parse)(text, speaker)
    if cmd is None and m and m.status == "playing":
        done = _move(m, pid, plain)
        if done is not None:
            return done
    if cmd is None:
        return None
    what = cmd["do"]
    if what == "start":
        if not cmd["game"]:
            _waiting.update(at=time.time(), cmd=cmd, pid=pid)
            return "Which game?"
        return begin(room, cmd, me)
    n = night.shared(room)
    if what.startswith("night_"):
        if what == "night_start":
            fits = [g.id for g in core.games().values() if g.seats[0] <= 3 <= g.seats[1] and not g.coop and not g.needs_teams]
            n.start({"games": fits, "players": ["me", "lumi", "lux"], "how": "rounds", "random": True}, me)
            n.data["plan"] = n.data["plan"][:3]
            n._save()
            return "Game Night: you, Lumi and Lux, three games. It's in the Game Room."
        {"night_stop": n.stop, "night_pause": n.pause, "night_resume": n.resume}[what]()
        return ""
    going = room.live() if order or what == "resume" else room.playing()                     # yours first; else the one being played, not an old paused one
    live = m or max(going, key=lambda x: (x.status == "playing", x.created), default=None)
    if what == "rematch":
        last = max((x for x in room.matches.values() if x.status in ("over", "stopped") and time.time() - (x.ended or 0) < 1800), key=lambda x: x.ended, default=None)
        if last is None or last.stats.get("rematch") in room.matches:
            return None
        room.rematch(last)
        return ""
    if live is None:
        return None                                                     # no table: "stop the game" means something else
    if what == "watch":
        return f"{live.game.name} is open in the Game Room." if m is None else None
    if what == "next":
        if live.seat_of(pid) is not None:
            return "You're playing already."
        with live.lock:
            if not any(x["pid"] == pid for x in live.next):
                live.next.append({"pid": pid, "name": me["name"], "kind": "human"})
            live.save()
            live.changed()
        return "You're in the next one."
    if what == "leave":
        room.leave(live, pid)
        return ""
    {"pause": live.pause, "resume": live.resume, "stop": live.stop}[what]()
    return ""


def _move(m: Match, pid: str, text: str) -> Optional[str]:
    seat = m.seat_of(pid)
    name = _NAME.match(text)
    body = text[name.end():] if name else text
    with m.lock:
        if seat not in m.game.turn(m.state) and seat not in m.game.free(m.state):
            return None
        action = m.game.heard(body, m.view(seat), seat)
        if action is None:
            return None
        m.act(seat, action, "voice")
    return ""
