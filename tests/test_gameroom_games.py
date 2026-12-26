"""Every game in the room, through the same checks: it can be played to the end from any table size and difficulty, saved after
every move, and nonsense never changes anything. What's special to a game is in tests/test_gameroom_<game>.py."""

import copy
import json
import random

import pytest

from modules.gameroom import core
from tests.gameroom_kit import JUNK, fresh, run

GAMES = list(core.games())


@pytest.mark.parametrize("gid", GAMES)
@pytest.mark.parametrize("level", ("easy", "medium"))
def test_played_to_the_end(gid, level):
    g = core.game(gid)
    for n in sorted({g.seats[0], min(g.seats[1], max(2, g.seats[0])), min(g.seats[1], 4)}):
        s, _ = fresh(g, n, seed=n)
        s, events = run(g, s, seed=n, level=level)
        assert events, "something happened"
        assert all(0 <= w < n for w in g.over(s)["winners"])
        for i in range(n):
            assert isinstance(g.feats(s, i), list)


@pytest.mark.parametrize("gid", GAMES)
def test_every_option_works(gid):
    g = core.game(gid)
    for o in g.options:
        for value, _ in o.choices:
            s, _ = fresh(g, seed=3, opts={o.key: value})
            run(g, s, seed=3, level="easy", check=False)


@pytest.mark.parametrize("gid", GAMES)
def test_nonsense_changes_nothing(gid):
    g = core.game(gid)
    s, _ = fresh(g, seed=5)
    for seat in g.turn(s) or [0]:
        for junk in JUNK:
            t = copy.deepcopy(s)
            try:
                g.play(t, seat, junk, random.Random(1), 0.0)
            except core.Illegal as e:
                assert str(e)
            except (KeyError, TypeError, ValueError, IndexError, AttributeError):
                pass                            # room.py turns these into "I can't read that move" and drops the copy
            else:
                pytest.fail(f"{gid} took {str(junk)[:80]} for a move")


@pytest.mark.parametrize("gid", GAMES)
def test_somebody_watching_sees_no_secrets(gid):
    g = core.game(gid)
    s, _ = fresh(g, seed=7)
    seen = json.dumps(g.view(s, None)).lower()
    for seat in range(max(1, g.seats[0])):
        for w in g.secrets(s, seat):
            assert f'"{w.lower()}"' not in seen


@pytest.mark.parametrize("gid", GAMES)
def test_the_shelf_card_is_filled_in(gid):
    g = core.game(gid)
    assert g.name and g.blurb and len(g.rules) > 60 and g.category in ("Strategy", "Words", "Party", "Cards and dice", "Co-op")
    s, _ = fresh(g)
    seat = (g.turn(s) or [0])[0]
    with pytest.raises(core.Illegal):
        g.read("", g.view(s, seat), seat)
    assert g.heard("what's the weather like tomorrow?", g.view(s, seat), seat) is None
