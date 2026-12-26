"""The Game Room's web API.

/api/gameroom          the lobby; POST {"do": ...} for everything you press
/api/gameroom/match    one match as you may see it; ?since=<v> waits until something changed (up to 20 s)
/api/gameroom/history  finished matches, the leaderboard and achievements
/api/play              the same for an invited guest: one table, by the key in X-Play-Key, no login

Signed in for the first three, from this PC or your paired phone; settings, invitations and deleting only on this PC. Every
answer goes through Match.view(): what your seat can't see isn't in it.
"""

from __future__ import annotations

import asyncio
import time
from typing import Any, Dict, Optional

from modules.gameroom import core, guests, settings, store
from modules.gameroom.core import Illegal
from modules.gameroom.room import BOTS, Match, Room

HOLD_S = 20.0
LOG = 60
_said: Dict[str, float] = {}


def seats_of(m: Match) -> list:
    return [{"name": s["name"], "kind": s["kind"], "who": s["pid"] if s["kind"] == "sister" else s["kind"], "mode": s.get("mode"), "level": s.get("level"),
             "team": m.teams[i]} for i, s in enumerate(m.seats)]


def summary(m: Match, pid: str = "") -> Dict[str, Any]:
    return {"id": m.id, "game": m.game.id, "status": m.status, "seats": seats_of(m), "seat": m.seat_of(pid), "night": m.night, "created": m.created,
            "ended": m.ended, "ending": m.ending() if m.status == "over" else "", "moves": m.n, "auto": m.by == "auto"}


def look(m: Match, pid: str, host: bool = False) -> Dict[str, Any]:
    """The match for one pair of eyes."""
    with m.lock:
        seat = m.seat_of(pid)
        m.seen[pid] = time.time()
        over = m.status == "over"
        until = m.game.deadline(m.state) if m.status in ("playing", "paused") else None
        turn = m.game.turn(m.state) if m.status in ("playing", "paused") else []
        lines = [{"n": x["n"], "kind": x["kind"], "who": x["who"] if x["who"] in ("lumi", "lux") else "", "name": x.get("name", ""), "text": x["text"],
                  "seat": x.get("seat"), "what": x.get("what", ""), "big": x.get("big", 0), "how": x.get("how", ""), "data": x.get("data") or {},
                  "end": bool(x.get("end"))} for x in m.visible(seat)[-LOG:]]
        out = {**summary(m, pid), "v": m.v, "opts": m.opts, "view": m.view(seat), "turn": turn, "can": m.status == "playing" and seat in turn, "free": m.status == "playing" and seat in m.game.free(m.state),
               "left": max(0.0, until - m.now()) if until is not None else None, "coop": m.coop, "busy": m.busy if m.busy in ("lumi", "lux") else "", "waking": bool(m.waking),
               "pause_why": m.pause_why, "lines": lines, "result": m.result if over else None, "rematch": m.stats.get("rematch"),
               "watching": m.watching, "next": [x["name"] for x in m.next], "host": host}
        if host and seat is None and m.reveal and not m.people() and m.game.hidden and not over:
            out["peeks"] = [m.view(i) for i in range(len(m.seats))]      # nobody at the table is a person: you may look into their hands
        return out


def library() -> list:
    return [{"id": g.id, "name": g.name, "blurb": g.blurb, "category": g.category, "rules": g.rules, "seats": list(g.seats), "teams": list(g.team_sizes),
             "needs_teams": g.needs_teams, "coop": g.coop, "levels": list(g.levels), "assist": g.assist, "brain": g.brain, "together": {} if g.coop else {o.key: [c[0] for c in o.choices if g.is_coop({**{y.key: y.default for y in g.options}, o.key: c[0]})] for o in g.options}, "hidden": g.hidden, "spoken": g.spoken,
             "options": [{"key": o.key, "label": o.label, "choices": [list(c) for c in o.choices], "default": o.default} for o in g.options]}
            for g in core.games().values()]


def lobby(room: Room, pid: str, host: bool) -> Dict[str, Any]:
    from modules.gameroom import night
    return {"games": library(), "live": [summary(m, pid) for m in sorted(room.live(), key=lambda m: -m.created)],
            "recent": [_short(m) for m in store.finished(limit=8)], "night": night.shared(room).public(), "nights": [night.brief(n) for n in store.nights(5)],
            "settings": settings.load(), "bots": BOTS, "invites": guests.listing() if host else [], "host": host, "asked": room.asked if host else None}


def _short(m: Dict[str, Any]) -> Dict[str, Any]:
    return {"id": m["id"], "game": m["game"], "ended": m["ended"], "night": m["night"], "why": (m["result"] or {}).get("why", ""),
            "seats": [{"name": s["name"], "who": s["pid"] if s["kind"] == "sister" else s["kind"], "mode": s.get("mode"), "level": s.get("level"),
                       "result": store.outcome(m, i)} for i, s in enumerate(m["seats"])]}


def history(player: str = "", game: str = "") -> Dict[str, Any]:
    rows = store.finished(game)
    table = store.table(rows)
    everything = store.finished()
    return {"matches": [_short(m) for m in rows if not player or any(s["pid"] == player for s in m["seats"])][:200], "table": table,
            "achievements": {p: store.achievements(p, everything) for p in dict.fromkeys(x["pid"] for x in table) if not p.startswith("bot:")},
            "total": len(everything)}


async def _changed(m: Match, since: str) -> None:
    until = time.monotonic() + HOLD_S
    while since == str(m.v) and time.monotonic() < until and not m.room.closing():
        await asyncio.sleep(0.12)


def register(router, server, room: Room) -> None:
    from aiohttp import web
    from modules.socketIO import _json_error

    async def run(fn, *a):
        return await asyncio.get_running_loop().run_in_executor(None, fn, *a)

    def reply(data):
        return web.json_response(data, headers={"Cache-Control": "no-store"})

    def me(request) -> Optional[Dict[str, str]]:
        u = server._current_user(request)
        if not u:
            return None
        login = str(u.get("username") or "you")
        from modules import duo
        return {"pid": f"user:{login}", "name": (duo._host() if server._is_local(request) else "") or login, "kind": "human"}

    def guard(fn):
        async def handler(request):
            who = me(request)
            if not who:
                return _json_error(401, "Not logged in.")
            try:
                return await fn(request, who, server._is_local(request))
            except Illegal as e:
                return _json_error(400, str(e))
        return handler

    @guard
    async def get_lobby(request, who, local):
        return reply(await run(lobby, room, who["pid"], local))

    @guard
    async def get_match(request, who, local):
        m = await run(room.get, request.query.get("id"))
        if local:
            from modules import resource_governor
            resource_governor.own_page_full(request.query.get("full") == "1")
        await _changed(m, request.query.get("since", ""))
        return reply(await run(look, m, who["pid"], local))

    @guard
    async def get_history(request, who, local):
        q = request.query
        return reply(await run(history, who["pid"] if q.get("player") == "me" else str(q.get("player", ""))[:60], str(q.get("game", ""))[:30]))

    @guard
    async def post(request, who, local):
        if not server._origin_ok(request):
            return _json_error(403, "Bad origin.")
        try:
            body = await request.json()
        except Exception:
            body = None
        if not isinstance(body, dict):
            return _json_error(400, "Bad request.")
        ok, why = server._require_csrf(request, body)
        if not ok:
            return _json_error(403, why)
        try:
            return reply(await run(do, room, who, local, body))
        except ValueError as e:                                    # Illegal is one too
            return _json_error(400, str(e))
        except PermissionError as e:
            return _json_error(403, str(e) or "Only on the PC Lumi runs on.")

    # ---- guests ----
    def guest(request):
        g = guests.who(request.headers.get("X-Play-Key"))
        if g is None:
            raise PermissionError
        return g

    async def play_get(request):
        try:
            g = guest(request)
            m = await run(room.get, g["match"])
            await _changed(m, request.query.get("since", ""))
            g = guest(request)                                     # taken back while we waited?
            m = await run(room.get, g["match"])
            return reply({**await run(look, m, f"guest:{g['id']}"), "me": g["name"], "library": [x for x in library() if x["id"] == m.game.id]})
        except PermissionError:
            return _json_error(403, "This invitation doesn't work any more. Ask for a new link.")
        except Illegal as e:
            return _json_error(404, str(e))

    async def play_post(request):
        try:
            g = guest(request)
            if not server._origin_ok(request):
                return _json_error(403, "Bad origin.")
            body = await request.json()
            if not isinstance(body, dict):
                raise ValueError("Bad request.")
            return reply(await run(guest_do, room, g, body))
        except PermissionError:
            return _json_error(403, "This invitation doesn't work any more. Ask for a new link.")
        except ValueError as e:
            return _json_error(400, str(e) if isinstance(e, Illegal) else "Bad request.")

    router.add_get("/api/gameroom", get_lobby)
    router.add_get("/api/gameroom/match", get_match)
    router.add_get("/api/gameroom/history", get_history)
    router.add_post("/api/gameroom", post)
    router.add_get("/api/play", play_get)
    router.add_post("/api/play", play_post)


def _say(room: Room, m: Match, pid: str, name: str, text: Any) -> None:
    now = time.monotonic()
    if now - _said.get(pid, -9.0) < 1.2:
        raise Illegal("One thing at a time.")
    _said[pid] = now
    if len(_said) > 500:
        _said.clear()
    room.heard(m, pid, name, core.clean_text(text, 300))


def guest_do(room: Room, g: Dict[str, Any], body: Dict[str, Any]) -> Dict[str, Any]:
    m, pid, do_ = room.get(g["match"]), f"guest:{g['id']}", body.get("do")
    if do_ == "sit":
        if m.seat_of(pid) is None:                                            # once you sit, you keep your name
            from modules import duo
            name = guests.rename(g["id"], body.get("name"), [duo._host(), *(s["name"] for s in m.seats if s["kind"] != "open")])
            free = next((i for i, s in enumerate(m.seats) if s["kind"] == "open"), None)
            if free is not None:
                m.sit(free, {"pid": pid, "name": name, "kind": "guest"}, only=("open",))
            elif body.get("next"):
                with m.lock:
                    m.next = [x for x in m.next if x["pid"] != pid] + [{"pid": pid, "name": name, "kind": "guest"}]
                    m.save()
                    m.changed()
    elif not g["name"]:
        raise Illegal("Tell us your name first.")
    elif do_ == "act":
        seat = m.seat_of(pid)
        if seat is None:
            raise Illegal("You're watching this one.")
        m.act(seat, body.get("action"))
    elif do_ == "say":
        _say(room, m, pid, g["name"], body.get("text"))
    elif do_ == "leave":
        room.leave(m, pid)
    else:
        raise Illegal("I don't know what that means.")
    return look(m, pid)


def do(room: Room, who: Dict[str, str], local: bool, body: Dict[str, Any]) -> Dict[str, Any]:
    """Everything you can press. Returns the match (or the lobby) as it is afterwards."""
    from modules.gameroom import night
    what, pid = body.get("do"), who["pid"]
    here = lambda: look(room.get(body.get("id")), pid, local)                 # noqa: E731

    def only_here():
        if not local:
            raise PermissionError("Only on the PC Lumi runs on.")
    if what == "start":
        m = room.start(body.get("game"), body.get("seats"), who, body.get("opts"), body.get("teams"), body.get("watching") or (), by=pid,
                       shuffle=body.get("shuffle") is True, reveal=body.get("reveal") is True)
        return look(m, pid, local)
    if what == "settings":
        only_here()
        settings.save(body.get("set") if isinstance(body.get("set"), dict) else {})
        return lobby(room, pid, local)
    if what == "delete":
        only_here()
        if body.get("all") is True:
            store.delete_all([m.id for m in room.live()])
            room.forget_finished()
        else:
            m = room.get(body.get("id"))
            m.stop()
            room.matches.pop(m.id, None)
            store.delete(m.id)
        return history()
    if what in ("invite", "revoke"):
        only_here()
        if what == "revoke":
            guests.revoke(str(body.get("guest")))
            return lobby(room, pid, local)
        m = room.get(body.get("id"))
        from modules.socketIO import _public_origins
        return {**guests.invite(m.id), "origins": sorted(o for o in _public_origins() if o.startswith("https://"))[:3]}
    if what in ("night", "night_next", "night_pause", "night_resume", "night_stop"):
        n = night.shared(room)
        if what != "night" and not local and (n.data or {}).get("by") != pid:
            raise PermissionError("Whoever started this Game Night decides that.")
        {"night": lambda: n.start(body, who), "night_next": lambda: n.go_on(body.get("wish") is True), "night_pause": n.pause, "night_resume": n.resume, "night_stop": n.stop}[what]()
        return lobby(room, pid, local)
    if what == "asked":                                                       # a sister asked you to play
        from modules.gameroom import auto
        only_here()                                                           # she asked the person at this PC
        m = auto.answered(room, body.get("yes") is True, who)
        return look(m, pid, local) if m else lobby(room, pid, local)

    m = room.get(body.get("id"))
    seat = m.seat_of(pid)
    mine = seat is not None or m.by in (pid, "auto") or local
    if what == "act":
        if seat is None:
            raise Illegal("You're watching this one.")
        m.act(seat, body.get("action"))
    elif what == "say":
        _say(room, m, pid, who["name"], body.get("text"))
    elif what == "leave":
        room.leave(m, pid)
    elif not mine:
        raise Illegal("That's up to the people at the table.")
    elif what == "pause":
        m.pause()
    elif what == "resume":
        m.resume()
    elif what == "stop":
        m.stop()
    elif what == "rematch":
        new = room.rematch(m)
        return look(new, pid, local)
    elif what == "next":                                                      # play in the next round
        with m.lock:
            there = any(x["pid"] == pid for x in m.next)
            m.next = [x for x in m.next if x["pid"] != pid] + ([] if there else [{"pid": pid, "name": who["name"], "kind": "human"}])
            m.save()
            m.changed()
    elif what == "sit":                                                       # fill a free seat, or hand one to a computer
        i = core.whole(body.get("seat"), 0, len(m.seats) - 1, "seat")
        spec = body.get("who")
        new = room.seat(spec, who, m.seats, m.game, m.opts)
        m.sit(i, new, only=("open", "guest") if new["kind"] == "bot" else ("open",))      # nobody slips into a hand somebody has seen or played
    elif what == "reveal":
        only_here()
        with m.lock:
            m.reveal = body.get("on") is True
            m.save()
            m.changed()
    else:
        raise Illegal("I don't know what that means.")
    return here()
