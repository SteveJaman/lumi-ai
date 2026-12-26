"""What Lumi and Lux know of the Game Room in the chat: the match that's on, and what the records say when you talk about games.

It goes in with their memories, as lines from the records: who played, who won, when. Never what somebody bluffed, planned or
was hiding, and never anything from a hidden hand. A later version's character memory can read the same `store.facts`.
"""

from __future__ import annotations

import re
import time
from typing import List

from modules.gameroom import core, enabled, store
from modules.gameroom.voice import NAMES, which_game

_ABOUT = re.compile(r"\b(?:game ?room|game night|games?|match(?:es)?|rematch|play(?:ed|ing)?|won|win|wins|lost|lose|beat|beaten|undefeated|streak|record|score|leaderboard|champion|"
                    + "|".join(x for x in NAMES.values() if x) + r")\b", re.I)


def now_line(room, who: str, about: bool = True) -> str:
    """The match that's going on or has just ended. Only who, what and the result: what happens at the table can hold words that
    guests wrote or a bluff, and those stay there. A paused one only when you talk about games."""
    m = max((x for x in room.matches.values() if x.status == "playing" or (about and x.status == "paused") or (x.status == "over" and time.time() - x.ended < 600)),
            key=lambda x: (x.status == "playing", x.ended or x.created), default=None)
    if m is None:
        return ""
    me = m.seat_of(who)
    names = " and ".join(m.names())
    if m.status == "over":
        return f"In the Game Room, {m.game.name} just ended ({names}). {m.ending()}"
    return (f"In the Game Room right now: {m.game.name}, {names}{', paused' if m.status == 'paused' else ''}. "
            f"{'You are playing.' if me is not None else 'You are not playing in it.'}")


def lines(who: str, query: str, room=None) -> List[str]:
    if not enabled():
        return []
    out, about = [], bool(_ABOUT.search(query or ""))
    try:
        if room is not None and (x := now_line(room, who, about)):
            out.append(x)
        if about:
            gid = which_game(query.lower())
            out += [f"From the Game Room's records: {x}" for x in store.facts(who, gid, limit=3)]
    except Exception as e:
        print(f"[GameRoom] nothing for the chat: {type(e).__name__}: {e}")
    return out


def add(block: str, who: str, query: str) -> str:
    """Her recalled memories with these lines among them."""
    from modules.gameroom import room as rooms
    r = rooms._shared.get("r")
    got = [f"- {x}" for x in lines(who, query, r) if x not in (block or "")]
    if not got:
        return block
    end = "End of memory recall."
    if end in (block or ""):
        return block.replace(end, "\n".join(got + [end]), 1)
    head = f"{'Lux' if who == 'lux' else 'Lumi'} remembers these relevant details:"
    return "\n".join(x for x in (block, head, *got, end) if x)
