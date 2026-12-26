import json
import random

import pytest

from modules.gameroom import core
from modules.gameroom.core import Illegal
from modules.gameroom.games.liars_dice import GAME as G, exactly, holds, lowest, tally
from tests.gameroom_kit import fresh, run


def table(dice, **opts):
    """A match with these dice under the cups."""
    s, _ = fresh(G, len(dice), opts=opts)
    s["dice"], s["left"] = [list(d) for d in dice], [len(d) for d in dice]
    return s


def bid(s, q, f, now=0.0):
    return G.play(s, s["to"], {"type": "bid", "n": q, "face": f}, random.Random(1), now)


def call(s, kind="liar", now=0.0):
    return G.play(s, s["to"], {"type": kind}, random.Random(1), now)


def test_a_bid_must_rise():
    assert lowest([4, 3, 0], 5, 10, False) == 4 and lowest([4, 3, 0], 3, 10, False) == 5 == lowest([4, 3, 0], 1, 10, False)
    assert lowest([10, 6, 0], 6, 10, False) is None
    s = table([[2, 3, 3], [4, 5, 6]], wild=False)
    bid(s, 2, 3)
    for bad in ((2, 3), (1, 6), (2, 2), (7, 4)):
        with pytest.raises(Illegal):
            bid(s, *bad)
    bid(s, 2, 4)
    assert s["to"] == 0 and s["bids"] == [[2, 3, 0], [2, 4, 1]]


def test_wild_ones_have_their_own_ladder_and_it_always_climbs():
    s = table([[1, 2, 3, 4, 5]] * 2)
    with pytest.raises(Illegal, match="open on ones"):
        bid(s, 1, 1)
    bid(s, 5, 6)
    with pytest.raises(Illegal, match="three 1s"):
        bid(s, 2, 1)
    bid(s, 3, 1)
    with pytest.raises(Illegal, match="seven 2s"):
        bid(s, 6, 2)
    bid(s, 7, 2)
    for f in range(1, 7):                               # whatever is bid, there's no way back to something as low
        for q in range(1, 12):
            for g in range(1, 7):
                low = lowest([q, f, 0], g, 99, True)
                again = lowest([low, g, 0], f, 99, True)
                assert again > q


def test_a_lie_a_true_bid_and_the_wild_ones():
    s = table([[4, 4, 1], [4, 2, 1], [6, 6, 6]])
    bid(s, 5, 4)
    out = call(s)
    assert s["stage"] == "show" and s["left"] == [3, 2, 3] and "true" in out[1]["text"] and out[1]["data"]["count"] == 5
    s = table([[4, 4, 1], [4, 2, 1], [6, 6, 6]], wild=False)
    bid(s, 4, 4)
    assert "lie" in call(s)[1]["text"] and s["left"] == [2, 3, 3] and s["last"]["count"] == 3


def test_the_difference_can_cost_several_and_put_you_out():
    s = table([[4, 4, 1], [4, 2, 1], [6, 6, 6]], lose="difference")
    bid(s, 9, 4)
    call(s)
    assert s["left"] == [0, 3, 3] and s["last"]["lost"] == {"0": 3} and s["last"]["out"] == [0]
    G.expire(s, random.Random(1), 20.0)
    assert s["to"] == 1 and s["dice"][0] == []         # the next one still in opens
    s = table([[4], [4]], lose="difference")
    bid(s, 2, 4)
    call(s)
    assert G.over(s)["winners"] == [0] and G.deadline(s) is None


def test_spot_on():
    s = table([[4, 4, 1], [4, 2, 1], [6, 6, 6]])
    with pytest.raises(Illegal):
        call(s, "spot")
    bid(s, 5, 4)
    call(s, "spot")
    assert s["left"] == [2, 3, 2] and s["start"] == 1 and "Spot on" in G.feats(s, 1)
    s = table([[4, 4, 1], [4, 2, 1], [6, 6, 6]])
    bid(s, 4, 4)
    call(s, "spot")
    assert s["left"] == [3, 2, 3]
    s = table([[4, 4], [4, 2]], spot=False)
    bid(s, 1, 4)
    with pytest.raises(Illegal, match="isn't allowed"):
        call(s, "spot")
    assert {"type": "spot"} not in G.legal(s, 1)


def test_everybody_sees_the_dice_for_a_moment_and_then_it_goes_on():
    s = table([[2, 3, 3], [4, 5, 6]])
    bid(s, 5, 6)
    call(s, now=10.0)
    assert G.turn(s) == [] and G.deadline(s) > 15 and G.view(s, None)["dice"] == [[2, 3, 3], [4, 5, 6]]
    with pytest.raises(Illegal):
        G.play(s, 1, {"type": "next"}, random.Random(1), 11.0)
    G.play(s, 1, {"type": "next"}, random.Random(1), 13.0)
    assert s["stage"] == "bid" and s["to"] == 0 and len(s["dice"][0]) == 2 and G.deadline(s) is None


def test_nobody_sees_the_others_dice():
    for n in (2, 5):
        s, _ = fresh(G, n, seed=n)
        for k in range(300):
            if G.over(s):
                break
            for seat in [None, *range(n)]:
                v = G.view(s, seat)
                if s["stage"] == "bid":
                    assert [d is None for d in v["dice"]] == [i != seat for i in range(n)]
                    if seat is not None:
                        other = {**s, "dice": [d if i == seat else [7] * len(d) for i, d in enumerate(s["dice"])]}
                        assert json.dumps(G.view(other, seat)) == json.dumps(v) and G.brief(G.view(other, seat), seat) == G.brief(v, seat)
            if s["stage"] == "show":
                G.expire(s, random.Random(k), 0.0)
            else:
                G.play(s, s["to"], G.bot(G.view(s, s["to"]), s["to"], "easy", random.Random(k)), random.Random(k), 0.0)
        assert all(d is not None for d in G.view(s, None)["dice"])


def test_time_runs_out():
    s = table([[2, 3, 3], [4, 5, 6]], timer=45)
    s["until"] = 45.0
    assert "opens with one 2" in G.expire(s, random.Random(1), 45.0)[0]["text"] and G.deadline(s) == 90.0
    assert "runs out of time" in G.expire(s, random.Random(1), 90.0)[0]["text"] and s["stage"] == "show"


def test_the_chances():
    mine = tally([1, 4, 4, 2, 6], True)
    assert mine[4] == 3 and mine[1] == 1 and holds(3, 4, mine, 5, True) == 1.0
    assert abs(holds(4, 4, mine, 5, True) - (1 - (2 / 3) ** 5)) < 1e-9 and abs(holds(2, 1, mine, 5, True) - (1 - (5 / 6) ** 5)) < 1e-9
    assert exactly(2, 4, mine, 5, True) == 0.0
    s = table([[1, 4, 4, 2, 6], [3] * 5])
    s["to"] = 1
    bid(s, 4, 4)
    text = G.brief({**G.view(s, 0), "names": ["Lumi", "Lux"]}, 0)
    assert "four 4s by Lux" in text and "87%" in text and "3 3 3" not in text


def test_said_and_written():
    s = table([[2, 3, 3, 1, 1], [4, 5, 6, 1, 1]])
    v = G.view(s, 0)
    b = lambda q, f: {"type": "bid", "n": q, "face": f}                                       # noqa: E731
    assert G.heard("liar", v, 0) is None                  # nothing to call yet
    assert G.heard("Four fives!", v, 0) == b(4, 5) == G.heard("I'll say four 5s", v, 0) == G.heard("for fives", v, 0)
    assert G.heard("three sixes", v, 0) == b(3, 6) and G.heard("make it one five", v, 0) == b(1, 5)
    for talk in ("there are four fives in the deck", "two of us", "one five", "I have three sixes", "you two", "at six"):
        assert G.heard(talk, v, 0) is None, talk
    bid(s, 3, 4)
    v = G.view(s, 1)
    assert G.heard("Liar!", v, 1) == {"type": "liar"} == G.heard("I call", v, 1) == G.heard("you're lying", v, 1) and G.heard("spot on", v, 1) == {"type": "spot"}
    assert G.heard("I call my mother on sundays", v, 1) is None and G.heard("Biscuit is a liar", v, 1) is None
    assert G.read("five 4s", v, 1) == b(5, 4) == G.read("I bid 5 x 4", v, 1) == G.read("Raise three 4s to five 4s.", v, 1)
    assert G.read("Liar", v, 1) == {"type": "liar"} == G.read("call, there aren't three 4s", v, 1) == G.read("I call that three 4s a lie", v, 1)
    assert G.read("spot on", v, 1) == {"type": "spot"} == G.read("Exactly three 4s", v, 1)
    with pytest.raises(Illegal):
        G.read("hmm, let me think", v, 1)


def test_only_open_facts_can_be_false():
    s = table([[2, 3, 3], [4, 5]])
    v = {**G.view(s, 0), "names": ["Lumi", "Lux"]}
    assert G.false_claim("i have two dice left", v, 0) and not G.false_claim("i have three dice left", v, 0)
    assert G.false_claim("lux has four dice", v, 0) and not G.false_claim("you've only got two dice", v, 0)
    assert not G.false_claim("i have three sixes under here", v, 0) and not G.false_claim("i've got two dice showing six", v, 0)      # a bluff, that's the game
    bid(s, 2, 3)
    assert G.false_claim("the bid is four 5s", G.view(s, 0), 0)


def test_harder_is_stronger(monkeypatch):
    monkeypatch.setattr(core, "THINK", 0)          # a fixed number of tries, so a busy PC gives the same answer
    for strong, weak, n in (("medium", "easy", 60), ("hard", "easy", 60)):
        won = 0
        for k in range(n):
            s, _ = fresh(G, 2, seed=k, opts={"dice": 3 if strong == "hard" else 5})
            s, _ = run(G, s, seed=k, check=False, who=lambda i: strong if i == k % 2 else weak)
            won += G.over(s)["winners"] == [k % 2]
        assert won > n * 0.55, (strong, won, n)
