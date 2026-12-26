"""What every Game Room game is tested with (tests/test_gameroom_games.py), and helpers for a game's own tests."""

import copy
import json
import random

from modules.gameroom import core

core.THINK = 0.08


def seats_for(g, n=None):
    return n or max(g.seats[0], 2 if g.seats[1] >= 2 else 1)


def fresh(g, n=None, seed=1, opts=None, teams=None):
    """(state, options) of a new match."""
    n = seats_for(g, n)
    o = core.checked_options(g, opts)
    if teams is None:
        teams = [0] * n if g.is_coop(o) else [i % 2 for i in range(n)] if getattr(g, "needs_teams", False) else list(range(n))
    return g.setup(n, o, teams, random.Random(seed)), o


def run(g, s, seed=1, level="medium", most=3000, check=True, who=None):
    """Play a match out with the computer opponents. Everything a match does on the way is checked. who(seat) -> level."""
    now, events, n = 0.0, [], 0
    while g.over(s) is None:
        n += 1
        assert n < most, f"{g.id} didn't end in {most} steps"
        rng = random.Random(f"{seed}:{n}")
        seats = g.turn(s)
        until = g.deadline(s)
        assert seats or until is not None, f"{g.id}: nobody to move and no clock"
        acted = False
        for seat in rng.sample(seats, len(seats)):
            view = g.view(copy.deepcopy(s), seat)
            if check:
                assert json.loads(json.dumps(view)) == view, "a view is plain JSON"
            action = g.bot(copy.deepcopy(view), seat, who(seat) if who else level, rng)
            if check:
                assert isinstance(g.brief(view, seat), str) and g.how(view, seat)
                legal = g.legal(s, seat)
                assert legal is None or action in legal, (action, legal[:5])
            t = copy.deepcopy(s)
            try:
                got = g.play(t, seat, json.loads(json.dumps(action)), rng, now)
            except core.Illegal:
                continue                       # e.g. a guess when somebody just ended the round
            assert all(set(e) == {"kind", "text", "seat", "big", "to", "data"} for e in got)
            s = t
            events += got
            acted = True
            now += 1.0 + g.pace(view, seat)
            break
        until = g.deadline(s) if g.over(s) is None else None
        if until is not None and (now >= until or not acted):
            now = max(now, until)
            events += g.expire(s, rng, now)
        else:
            assert acted or g.over(s) is not None, f"{g.id}: every computer move was refused"
        if check:
            s = json.loads(json.dumps(s))      # saved and restored after every single move
    r = g.over(s)
    assert set(r) >= {"winners", "why"} and all(isinstance(i, int) for i in r["winners"])
    assert g.turn(s) == []
    return s, events


JUNK = (None, 5, "x", [], {}, {"board": 99}, {"board": "a", "cell": None}, {"type": "x" * 5000}, {"a": {"b": [1, 2, {"c": None}]}}, {"type": True}, {"type": ["bid"]})
