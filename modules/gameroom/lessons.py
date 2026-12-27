"""What a sister can take from matches that are over: counted from the records by code, never thought up by the model.

Only matches played to their end, only the last few, and only what everybody at that table saw by then (the boats after a sea
battle, the words after a round, the calls and how they came out). It goes in with her records when a new match starts, so she
can tell "you open in the middle every time" from the match in front of her. Two of a thing at least: once is no habit.
"""

from __future__ import annotations

from collections import Counter
from typing import Any, Callable, Dict, List

from modules.gameroom import store

LAST = 8                                # matches looked at
MOST = 2                                # sentences she gets


def _battleship(rows, pid) -> List[str]:
    out, edge, boats, foe, waste = [], 0, 0, "", []
    for m, me in rows:
        s = m["state"]
        if len(m["seats"]) != 2 or not foe:
            foe = m["seats"][1 - me]["name"] if len(m["seats"]) == 2 else ""
        if not foe or m["seats"][1 - me]["name"] != foe:
            continue
        last = "ABCDEFGHIJKLMNOP"[s["size"] - 1]
        for b in s["ships"][1 - me]:
            boats += 1
            row, col = {c[0] for c in b["cells"]}, {c[1:] for c in b["cells"]}
            edge += row <= {"A"} or row <= {last} or col <= {"1"} or col <= {str(s["size"])}
        waste.append(len(s["shots"][me]))
    if boats >= 8:
        out.append(f"In your last {len(waste)} sea battles {foe} had {edge} of {boats} ships lying along the edge of the board.")
    return out


def _liars(rows, pid) -> List[str]:
    called = right = 0
    for m, me in rows:
        called += sum(x["seat"] == me and x["action"].get("type") == "liar" for x in store.moves(m["id"]))
        right += m["state"]["caught"][me]
    return [f"In your last {len(rows)} dice matches you called liar {called} times and were right {right} times."] if called >= 4 else []


def _trivia(rows, pid) -> List[str]:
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


def _wordle(rows, pid) -> List[str]:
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


def _defusal(rows, pid) -> List[str]:
    from modules.gameroom.games import _defusal_locks as L
    slips: Counter = Counter()
    for m, _ in rows:
        for lock in m["state"]["locks"]:
            slips[lock["kind"]] += len(lock.get("tried") or [])
    kind, n = max(slips.items(), key=lambda x: x[1], default=("", 0))
    return [f"In your last {len(rows)} boxes most wrong settings were at the {L.NAMES[kind].lower()}: {n}. Check that one twice."] if n >= 2 else []


def _chess(rows, pid) -> List[str]:
    lost = [(m, me) for m, me in rows if store.outcome(m, me) == "lost"]
    if len(lost) < 2:
        return []
    long = sorted(len(m["state"]["san"]) // 2 for m, _ in lost)
    mated = sum("mate" in ((m["result"] or {}).get("why") or "").lower() for m, _ in lost)
    return [f"Of your last {len(rows)} chess matches you lost {len(lost)}, {mated} of them by checkmate, the shortest in {long[0]} moves."]


GAMES: Dict[str, Callable[[Any, str], List[str]]] = {
    "battleship": _battleship, "liars_dice": _liars, "trivia": _trivia, "wordle": _wordle, "defusal": _defusal, "chess": _chess}


def of(pid: str, game: str) -> List[str]:
    """What her own last matches of this game show. Matches a game brain or an engine played for her teach her nothing."""
    count = GAMES.get(game)
    if count is None:
        return []
    rows = []
    try:
        for m in store.finished(game, pid):
            me = next(i for i, x in enumerate(m["seats"]) if x["pid"] == pid)
            if store.own(m["seats"][me]):
                rows.append((store.match(m["id"]), me))
            if len(rows) >= LAST:
                break
        return count(rows, pid)[:MOST] if len(rows) >= 2 else []
    except (KeyError, IndexError, TypeError, ValueError) as e:       # an older match written down differently
        print(f"[GameRoom] no lessons from {game}: {type(e).__name__}: {e}")
        return []
