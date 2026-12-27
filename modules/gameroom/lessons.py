"""What a sister can take from matches that are over: counted from the records by code, never thought up by the model.

Only matches played to their end, only the last few, and only what everybody at that table saw by then (the boats after a sea
battle, the words after a round, the calls and how they came out). It goes in with her records when a new match starts, so she
can tell "you open in the middle every time" from the match in front of her. Two of a thing at least: once is no habit.
"""

from __future__ import annotations

from collections import Counter
from typing import Any, Callable, Dict, List, Optional, Tuple

from modules.gameroom import store

LAST = 8                                # matches looked at
MOST = 2                                # sentences she gets


def _edge(cells: List[str], size: int) -> bool:
    row, col = {c[0] for c in cells}, {c[1:] for c in cells}
    return row <= {"A"} or row <= {"ABCDEFGHIJKLMNOP"[size - 1]} or col <= {"1"} or col <= {str(size)}


def _one_foe(rows, foes) -> Tuple[List[Any], str, bool]:
    """(her two-player matches, whom they were with, known). Against somebody she has played twice it's about them; against
    anybody else it's about everyone so far, and says so."""
    duels = [(m, me) for m, me in rows if len(m["seats"]) == 2]
    if foes is None and duels:                              # nobody named: whoever she played last
        foes = [duels[0][0]["seats"][1 - duels[0][1]]["pid"]]
    same = [(m, me) for m, me in duels if m["seats"][1 - me]["pid"] in (foes or ())]
    if len(same) >= 2:
        return same, same[0][0]["seats"][1 - same[0][1]]["name"], True
    return duels, "the others you've played", False


def _battleship(rows, pid, foes=None) -> List[str]:
    rows, foe, _ = _one_foe(rows, foes)
    boats = [_edge(b["cells"], m["state"]["size"]) for m, me in rows for b in m["state"]["ships"][1 - me]]
    return [f"In your last {len(rows)} sea battles {foe} had {sum(boats)} of {len(boats)} ships lying along the edge of the board."] if len(boats) >= 8 else []


def _liars(rows, pid, foes=None) -> List[str]:
    rows, foe, known = _one_foe(rows, foes)
    called = right = theirs = caught = 0
    for m, me in rows:
        calls = [x["seat"] for x in store.moves(m["id"]) if x["action"].get("type") == "liar"]
        called, theirs = called + calls.count(me), theirs + calls.count(1 - me)
        right, caught = right + m["state"]["caught"][me], caught + m["state"]["caught"][1 - me]
    out = []
    if called >= 4:
        out.append(f"In your last {len(rows)} dice duels {foe} {'was' if known else 'were'} lying in {right} of the {called} bids you called.")
    if theirs >= 4:
        out.append(f"When {foe} called you, you were lying {caught} of {theirs} times.")
    return out


def _trivia(rows, pid, foes=None) -> List[str]:
    had: Counter = Counter()
    good: Counter = Counter()
    for m, me in rows:
        for q, marks in zip(m["state"]["qs"], m["state"]["marks"]):
            had[q["category"]] += 1
            good[q["category"]] += bool(marks[me])
    seen = [(good[c] / n, c, n) for c, n in had.items() if n >= 3]
    if len(seen) < 2:
        return []
    low, high = min(seen), max(seen)
    return [f"In trivia so far you got {good[high[1]]} of {high[2]} right in {high[1]} and {good[low[1]]} of {low[2]} in {low[1]}."] if low[0] < high[0] else []


def _wordle(rows, pid, foes=None) -> List[str]:
    first: Dict[str, List[int]] = {}
    for m, me in rows:
        for x in store.moves(m["id"]):
            w = str(x["action"].get("word") or "").lower()
            if x["seat"] == me and w:
                p = (m["state"]["past"] or [{}])[0]
                tries = p.get("tries") or []
                first.setdefault(w, []).append(tries[me] if m["state"]["mode"] == "race" and me < len(tries) else 0)
                break
    w, t = max(first.items(), key=lambda x: len(x[1]), default=("", []))
    if len(t) < 2:
        return []
    found = [x for x in t if x]
    return [f"You opened with {w.upper()} in {len(t)} of your last {len(rows)} word matches" + (f" and found the word in {len(found)} of them." if found else " and didn't find the word.")]


def _defusal(rows, pid, foes=None) -> List[str]:
    from modules.gameroom.games import _defusal_locks as L
    slips: Counter = Counter()
    for m, _ in rows:
        for lock in m["state"]["locks"]:
            slips[lock["kind"]] += len(lock.get("tried") or [])
    kind, n = max(slips.items(), key=lambda x: x[1], default=("", 0))
    return [f"In your last {len(rows)} boxes most wrong settings were at the {L.NAMES[kind].lower()}: {n}. Check that one twice."] if n >= 2 else []


def _chess(rows, pid, foes=None) -> List[str]:
    lost = [(m, me) for m, me in rows if store.outcome(m, me) == "lost"]
    if len(lost) < 2:
        return []
    long = sorted(len(m["state"]["san"]) // 2 for m, _ in lost)
    mated = sum("mate" in ((m["result"] or {}).get("why") or "").lower() for m, _ in lost)
    return [f"Of your last {len(rows)} chess matches you lost {len(lost)}, {mated} of them by checkmate, the shortest in {long[0]} moves."]


GAMES: Dict[str, Callable[..., List[str]]] = {
    "battleship": _battleship, "liars_dice": _liars, "trivia": _trivia, "wordle": _wordle, "defusal": _defusal, "chess": _chess}


def of(pid: str, game: str, foes: Optional[List[str]] = None) -> List[str]:
    """What her own last matches of this game show. Matches a game brain or an engine played for her teach her nothing.
    foes: who sits at the table now; what she knows about somebody is for a match with them."""
    count = GAMES.get(game)
    if count is None:
        return []
    rows = []
    try:
        for m in store.finished(game, pid):
            me = next(i for i, x in enumerate(m["seats"]) if x["pid"] == pid)
            if store.own(m["seats"][me]):
                rows.append((store.match(m["id"]), me))
            if len(rows) >= (LAST if foes is None else 3 * LAST):       # further back for one opponent's last few
                break
        if foes:
            hers = [x for x in rows if any(q["pid"] in foes for q in x[0]["seats"])]
            rows = hers[:LAST] if len(hers) >= 2 else rows[:LAST]
        return count(rows, pid, foes)[:MOST] if len(rows) >= 2 else []
    except (KeyError, IndexError, TypeError, ValueError) as e:       # an older match written down differently
        print(f"[GameRoom] no lessons from {game}: {type(e).__name__}: {e}")
        return []


def now(match, seat: int) -> str:
    """The same count for the match she's in, from what everybody at the table has seen: does the old habit hold today?"""
    s, gid = match.state, match.game.id
    if len(match.seats) != 2:
        return ""
    if gid == "battleship" and s.get("phase") == "fire":
        at = {True: [0, 0], False: [0, 0]}
        for x in s["shots"][seat]:
            k = at[_edge([x["at"]], s["size"])]
            k[0] += bool(x["hit"])
            k[1] += 1
        if at[True][1] + at[False][1] >= 3:
            return f"In this match your {at[True][1]} shots at the edge hit {at[True][0]} times, the {at[False][1]} further in {at[False][0]} times."
    if gid == "liars_dice" and (s.get("calls") or [0, 0])[seat]:
        n = s["calls"][seat]
        return f"In this match {match.names()[1 - seat]} was lying in {s['caught'][seat]} of the {n} bid{'' if n == 1 else 's'} you called."
    return ""
