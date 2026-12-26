"""The Game Room: Lumi, Lux, you, guests and plain computer opponents at one table (docs/game-room.md).

core.py      what a game is; games/ has the twelve of them
room.py      matches: turns, clocks, saving, pausing, rematches, who sits where
mind.py      how a sister picks a move and what she says at the table (the only model calls)
store.py     every match and move in data/tasks/gameroom.db; records, streaks and achievements come from it
night.py     Game Night and tournaments;  auto.py  what the sisters start themselves (off unless you allow it)
voice.py     spoken and typed commands;   guests.py  invited players;  routes.py  the web API

LUMI_GAMEROOM=0 turns the whole thing off.
"""

import os


def enabled() -> bool:
    return os.environ.get("LUMI_GAMEROOM", "1") != "0"


def login() -> str:
    """Your sign-in name: the same player whether you click, type or talk."""
    from constants import HOST
    return str(getattr(HOST, "user_id", "") or "you")


def register(router, server) -> None:
    if not enabled():
        return
    from modules.gameroom import auto, room, routes
    r = room.shared(server.signals, server.modules)
    routes.register(router, server, r)
    auto.start(r)
