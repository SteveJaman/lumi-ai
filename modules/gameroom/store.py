"""Every match, move and result, in data/tasks/gameroom.db.

This is what happened, not what anybody says happened: rows are written by room.py as moves are made and never by a model.
Records, streaks, leaderboards and achievements are worked out from the rows each time, so deleting a match takes it out of
all of them. `facts()` is what the sisters may remember of it (and what a later version's character memory can read).
"""

from __future__ import annotations

import json
import os
import threading
import time
from collections import defaultdict
from typing import Any, Dict, List, Optional

from constants import DATA_ROOT

PATH = os.path.join(DATA_ROOT, "tasks", "gameroom.db")
_local = threading.local()

SCHEMA = """
CREATE TABLE IF NOT EXISTS matches (id TEXT PRIMARY KEY, game TEXT, status TEXT, opts TEXT, seats TEXT, state TEXT, extra TEXT,
  result TEXT, night TEXT, created REAL, ended REAL);
CREATE TABLE IF NOT EXISTS moves (match TEXT, n INTEGER, at REAL, seat INTEGER, how TEXT, action TEXT, PRIMARY KEY (match, n));
CREATE TABLE IF NOT EXISTS lines (match TEXT, n INTEGER, at REAL, kind TEXT, who TEXT, text TEXT, extra TEXT, PRIMARY KEY (match, n));
CREATE TABLE IF NOT EXISTS nights (id TEXT PRIMARY KEY, data TEXT, created REAL);
CREATE INDEX IF NOT EXISTS by_ended ON matches (ended);
"""


def db():
    from modules import sqlite_util
    if getattr(_local, "path", None) != PATH:
        os.makedirs(os.path.dirname(PATH), exist_ok=True)
        _local.conn = sqlite_util.connect(PATH)
        _local.conn.executescript(SCHEMA)
        _local.path = PATH
    return _local.conn


def close() -> None:
    if getattr(_local, "path", None):
        _local.conn.close()
        _local.path = None


def save_match(m: Dict[str, Any]) -> None:
    with db() as c:
        c.execute("INSERT INTO matches VALUES (?,?,?,?,?,?,?,?,?,?,?) ON CONFLICT(id) DO UPDATE SET status=excluded.status, seats=excluded.seats, "
                  "state=excluded.state, extra=excluded.extra, result=excluded.result, ended=excluded.ended",
                  (m["id"], m["game"], m["status"], json.dumps(m["opts"]), json.dumps(m["seats"]), json.dumps(m["state"]), json.dumps(m["extra"]),
                   json.dumps(m["result"]) if m["result"] else None, m.get("night"), m["created"], m["ended"]))


def add_move(mid: str, n: int, seat: Optional[int], how: str, action: Any) -> None:
    with db() as c:
        c.execute("INSERT OR REPLACE INTO moves VALUES (?,?,?,?,?,?)", (mid, n, time.time(), seat, how, json.dumps(action)))


def add_line(mid: str, n: int, kind: str, who: str, text: str, extra: Dict[str, Any]) -> None:
    with db() as c:
        c.execute("INSERT OR REPLACE INTO lines VALUES (?,?,?,?,?,?,?)", (mid, n, time.time(), kind, who, text, json.dumps(extra)))


def _row(r) -> Dict[str, Any]:
    j = lambda x: json.loads(x) if x else None       # noqa: E731
    return {"id": r[0], "game": r[1], "status": r[2], "opts": j(r[3]), "seats": j(r[4]), "state": j(r[5]), "extra": j(r[6]) or {},
            "result": j(r[7]), "night": r[8], "created": r[9], "ended": r[10]}


def match(mid: str) -> Optional[Dict[str, Any]]:
    r = db().execute("SELECT * FROM matches WHERE id=?", (mid,)).fetchone()
    return _row(r) if r else None


def unfinished() -> List[Dict[str, Any]]:
    return [_row(r) for r in db().execute("SELECT * FROM matches WHERE status IN ('playing','paused','waiting') ORDER BY created DESC")]


def lines(mid: str) -> List[Dict[str, Any]]:
    return [{"n": r[0], "at": r[1], "kind": r[2], "who": r[3], "text": r[4], **json.loads(r[5])}
            for r in db().execute("SELECT n, at, kind, who, text, extra FROM lines WHERE match=? ORDER BY n", (mid,))]


def moves(mid: str) -> List[Dict[str, Any]]:
    return [{"n": r[0], "at": r[1], "seat": r[2], "how": r[3], "action": json.loads(r[4])}
            for r in db().execute("SELECT n, at, seat, how, action FROM moves WHERE match=? ORDER BY n", (mid,))]


def finished(game: str = "", player: str = "", limit: int = 0) -> List[Dict[str, Any]]:
    """Matches played to the end, newest first, without their states."""
    q = "SELECT id, game, status, opts, seats, NULL, extra, result, night, created, ended FROM matches WHERE status='over'"
    rows = [_row(r) for r in db().execute(q + (" AND game=?" if game else "") + " ORDER BY ended DESC", (game,) if game else ())]
    if player:
        rows = [m for m in rows if any(x["pid"] == player for x in m["seats"])]
    return rows[:limit] if limit else rows


def delete(mid: str) -> bool:
    with db() as c:
        for t in ("moves", "lines"):
            c.execute(f"DELETE FROM {t} WHERE match=?", (mid,))
        return c.execute("DELETE FROM matches WHERE id=?", (mid,)).rowcount > 0


def delete_all(keep: List[str]) -> int:
    ids = [r[0] for r in db().execute("SELECT id FROM matches") if r[0] not in keep]
    with db() as c:
        c.execute("DELETE FROM nights")
    return sum(delete(i) for i in ids)


def save_night(n: Dict[str, Any]) -> None:
    with db() as c:
        c.execute("INSERT OR REPLACE INTO nights VALUES (?,?,?)", (n["id"], json.dumps(n), n["created"]))


def nights(limit: int = 10) -> List[Dict[str, Any]]:
    return [json.loads(r[0]) for r in db().execute("SELECT data FROM nights ORDER BY created DESC LIMIT ?", (limit,))]


# ---- worked out from the matches ----
def outcome(m: Dict[str, Any], seat: int) -> str:
    w = (m["result"] or {}).get("winners") or []
    if (m["result"] or {}).get("nobody"):
        return "played"
    return "won" if seat in w else "lost" if w or (m["result"] or {}).get("coop") or len(m["seats"]) == 1 else "drew"


def own(seat: Dict[str, Any]) -> bool:
    """Played by herself from start to end: no game brain, no engine's advice, no move made for her."""
    return seat.get("mode") not in ("assist", "pro") and not seat.get("lent")


def human_id(pid: str) -> bool:
    return pid.startswith(("user:", "guest:"))


def table(rows: Optional[List[Dict[str, Any]]] = None, game: str = "") -> List[Dict[str, Any]]:
    """The leaderboard: one row per player. A sister's game brain, and a sister with an engine's help, are counted apart from her own play."""
    rows = finished(game) if rows is None else rows
    who: Dict[str, Dict[str, Any]] = {}
    for m in reversed(rows):                                    # oldest first, for the streaks
        for i, x in enumerate(m["seats"]):
            pro = x.get("mode") == "pro"
            key = x["pid"] + ("" if own(x) else "*" if pro else "+")
            p = who.setdefault(key, {"pid": x["pid"], "name": x["name"], "kind": x["kind"], "assisted": not own(x) and not pro, "brain": pro, "won": 0, "lost": 0,
                                     "drew": 0, "streak": 0, "best": 0, "games": defaultdict(lambda: [0, 0, 0])})
            p["name"] = x["name"]
            o = outcome(m, i)
            if o == "played":                                   # a match without winners: it counts as played, nothing else
                p["just"] = p.get("just", 0) + 1
                continue
            p[o] += 1
            p["games"][m["game"]][("won", "lost", "drew").index(o)] += 1
            p["streak"] = p["streak"] + 1 if o == "won" else 0
            p["best"] = max(p["best"], p["streak"])
    for p in who.values():
        p["played"] = p["won"] + p["lost"] + p["drew"] + p.pop("just", 0)
        p["points"] = 3 * p["won"] + p["drew"]
        p["games"] = dict(p["games"])
    return sorted(who.values(), key=lambda p: (-p["points"], -p["won"], p["played"]))


def achievements(pid: str, rows: Optional[List[Dict[str, Any]]] = None) -> List[Dict[str, Any]]:
    """[{"name", "about", "at", "match"}], in the order they were earned. Earned only by one's own play."""
    from modules.gameroom import core
    got: Dict[str, Dict[str, Any]] = {}
    won_games, streak, played = set(), 0, 0

    def give(name, about, m):
        got.setdefault(name, {"name": name, "about": about, "at": m["ended"], "match": m["id"]})
    for m in reversed(finished() if rows is None else rows):
        for i, x in enumerate(m["seats"]):
            if x["pid"] != pid or not own(x):
                continue
            g = core.games().get(m["game"])
            title, won = g.name if g else m["game"], outcome(m, i) == "won"
            played += 1
            streak = streak + 1 if won else streak if m["result"].get("nobody") else 0
            if won:
                won_games.add(m["game"])
                give("First win", f"Won a match of {title}", m)
                if any(y["kind"] == "bot" and y.get("level") == "hard" for j, y in enumerate(m["seats"]) if j not in m["result"]["winners"]):
                    give("Giant slayer", f"Beat a hard computer opponent at {title}", m)
            for n in (3, 5, 10):
                if streak >= n:
                    give(f"{n} in a row", f"Won {n} matches in a row", m)
            for n in (3, 6, 12):
                if len(won_games) >= n:
                    give("Champion of the room" if n == 12 else f"Won {n} different games", f"Won at {n} different games", m)
            for n in (10, 50, 100):
                if played >= n:
                    give(f"{n} matches", f"Played {n} matches to the end", m)
            for f in (m["result"].get("feats") or {}).get(str(i), []):
                give(f, title, m)
    return list(got.values())


def facts(pid: str, game: str = "", against: str = "", limit: int = 3) -> List[str]:
    """What really happened at the table, in sentences, for a sister's prompt or a later memory system."""
    from modules.gameroom import core
    rows = [m for m in finished(game, pid) if not against or any(x["pid"] == against for x in m["seats"])]
    if not rows:
        return []
    out, total, aided = [], [0, 0, 0], 0
    for m in rows:
        me = next(i for i, x in enumerate(m["seats"]) if x["pid"] == pid)
        o = outcome(m, me)
        if not own(m["seats"][me]):
            aided += 1
        elif o != "played":
            total[("won", "lost", "drew").index(o)] += 1
        if len(out) < limit:
            g = core.games().get(m["game"])
            foes = [x["name"] for j, x in enumerate(m["seats"]) if j != me]
            when = time.strftime("%A, %B %d", time.localtime(m["ended"]))
            why = (m["result"] or {}).get("why") or ""
            help_ = "" if own(m["seats"][me]) else " with an engine's help"
            out.append(f"{when}: {g.name if g else m['game']} with {', '.join(foes) or 'nobody else'}: {m['seats'][me]['name']} {o}{help_}{f' ({why})' if why else ''}.")
    who = next(x["name"] for x in rows[0]["seats"] if x["pid"] == pid)
    more = f", and {aided} more with an engine's help" if aided else ""
    return [f"{who}'s record{' at ' + core.games()[game].name if game in core.games() else ''}: {total[0]} won, {total[1]} lost, {total[2]} drawn{more}."] + out
