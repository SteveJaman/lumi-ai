import json
import random

import pytest

from modules.gameroom import core
from modules.gameroom.core import Illegal
from modules.gameroom.games.card_chaos import GAME as G, deck, points
from tests.gameroom_kit import fresh, run


def table(*hands, top="e5", **opts):
    """A match with these hands (space-separated codes), Ember 5 on top and seat 0 to play."""
    teams = opts.pop("teams", None)
    s, _ = fresh(G, len(hands), opts=opts, teams=teams)
    s["hands"] = [h.split() for h in hands]
    s["played"], s["suit"], s["trail"] = [top], top[0], [[top, None]]
    s["pile"] = [c for c in deck(True) if c not in ("*a", "*p")][:60]
    return s


def do(s, kind="play", card=None, **more):
    seat = G.turn(s)[0]
    return G.play(s, seat, {"type": kind, **({"card": card} if card else {}), **more}, random.Random(1), 0.0)


def total(s):
    return sorted(s["pile"] + s["played"] + [c for h in s["hands"] for c in h])


def test_what_fits():
    s = table("e1 t5 t6 *p *a", "m1 m2")
    assert {a["card"] for a in G.legal(s, 0) if a["type"] == "play"} == {"e1", "t5", "*p", "*a"}
    with pytest.raises(Illegal, match="doesn't fit"):
        do(s, card="t6")
    with pytest.raises(Illegal, match="don't have"):
        do(s, card="d9")
    with pytest.raises(Illegal, match="which suit"):
        do(s, card="*p")
    do(s, card="*p", suit="m")
    assert s["suit"] == "m" and s["to"] == 1 and [a["card"] for a in G.legal(s, 1) if a["type"] == "play"] == ["m1", "m2"]


def test_snooze_boomerang_gift():
    s = table("ez e1", "m1", "m1", "m1")
    do(s, card="ez")
    assert s["to"] == 2
    s = table("eb e1", "m1", "m1", "m1")
    do(s, card="eb")
    assert s["to"] == 3 and s["dir"] == -1
    s = table("eb e1", "m1")                            # with two players it's a missed turn
    do(s, card="eb")
    assert s["to"] == 0
    s = table("eg e1", "m1", "m1")
    assert "draws two cards" in do(s, card="eg")[0]["text"]
    assert len(s["hands"][1]) == 3 and s["to"] == 2


def test_gifts_add_up_when_stacking_is_on():
    s = table("eg e1", "tg m1", "m1 m2", stack=True)
    do(s, card="eg")
    assert G.turn(s) == [1] and s["pending"]["n"] == 2
    with pytest.raises(Illegal):
        do(s, card="m1")
    with pytest.raises(Illegal):
        do(s, "draw")
    do(s, card="tg")                                      # the third has none: four cards at once
    assert len(s["hands"][2]) == 6 and s["to"] == 0 and s["pending"] is None
    s = table("eg e1", "tg m1", stack=True)
    do(s, card="eg")
    do(s, "take")
    assert len(s["hands"][1]) == 4 and s["to"] == 0


def test_an_avalanche_honest_bluffed_and_not_allowed():
    s = table("*a e1", "m1 m2", "m3 m4")                 # a bluff: there's an Ember card
    do(s, card="*a", suit="t")
    assert "bluff" not in json.dumps(G.view(s, 1)) and {"type": "doubt"} in G.legal(s, 1)
    do(s, "doubt")
    assert len(s["hands"][0]) == 5 and s["to"] == 1 and s["suit"] == "t" and "Sharp eyes" in G.feats(s, 1)
    s = table("*a m1", "m1 m2", "m3 m4")                 # honest
    do(s, card="*a", suit="t")
    do(s, "doubt")
    assert len(s["hands"][1]) == 8 and s["to"] == 2
    s = table("*a m1", "m1 m2", "m3 m4")
    do(s, card="*a", suit="t")
    do(s, "take")
    assert len(s["hands"][1]) == 6 and s["to"] == 2
    s = table("*a e1", "m1 m2", doubt=False)
    with pytest.raises(Illegal, match="no Ember"):
        do(s, card="*a", suit="t")
    s = table("*a m1", "m1 m2", "m3 m4", doubt=False)
    do(s, card="*a", suit="t")
    assert len(s["hands"][1]) == 6 and s["to"] == 2       # nothing to decide


def test_swap_and_what_you_know_afterwards():
    s = table("es e1 e2", "m1", "m2 m3")
    with pytest.raises(Illegal, match="who"):
        do(s, card="es")
    do(s, card="es", **{"with": 1})
    assert s["hands"][0] == ["m1"] and s["hands"][1] == ["e1", "e2"]
    assert G.view(s, 0)["known"] == {"1": ["e1", "e2"]} and G.view(s, 1)["known"] == {"0": ["m1"]} and G.view(s, 2)["known"] == {}
    do(s, card="e1")
    assert G.view(s, 0)["known"] == {"1": ["e2"]}


def test_carousel_goes_round_all_at_once():
    s = table("ec e1 e2", "m1 m9", "t3 t4")
    do(s, card="ec")
    assert G.turn(s) == [0, 1, 2]
    G.play(s, 1, {"type": "pass", "card": "m9"}, random.Random(1), 0.0)
    assert G.turn(s) == [0, 2] and G.view(s, 0)["picked"] == [1] and "m9" not in json.dumps(G.view(s, 0))
    with pytest.raises(Illegal):
        G.play(s, 0, {"type": "draw"}, random.Random(1), 0.0)
    G.play(s, 0, {"type": "pass", "card": "e1"}, random.Random(1), 0.0)
    out = G.play(s, 2, {"type": "pass", "card": "t3"}, random.Random(1), 0.0)
    assert s["hands"] == [["e2", "t3"], ["e1", "m1"], ["t4", "m9"]] and s["to"] == 1
    assert all(e["to"] == [e["seat"]] for e in out if e["kind"] == "got") and G.view(s, 0)["known"] == {"1": ["e1"]}


def test_drawing():
    s = table("m1", "m2 m3")
    s["pile"] += ["t9"]
    do(s, "draw")
    assert s["to"] == 1                                    # doesn't fit: that was the turn
    s = table("m1 m2", "m2 m3")
    s["pile"] += ["t5"]
    out = do(s, "draw")
    assert G.turn(s) == [0] and G.view(s, 0)["drawn"] == "t5" and G.view(s, 1)["drawn"] is None and out[1]["to"] == [0]
    with pytest.raises(Illegal):
        do(s, card="m1")
    do(s, "keep")
    assert s["to"] == 1 and len(s["hands"][0]) == 3


def test_the_played_cards_come_back_and_an_empty_pile_is_no_dead_end():
    s = table("m1", "m2 m3")
    s["pile"], s["played"] = [], ["m4", "m5", "e5"]
    before = total(s)
    do(s, "draw")
    assert total(s) == before and s["played"] == ["e5"] and len(s["pile"]) == 1
    s = table("m1", "m2 m3")
    s["pile"] = []
    assert "no cards left" in do(s, "draw")[0]["text"] and s["to"] == 1


def test_the_last_card_call():
    s = table("e1 e2", "e3 m1 m2", "m1", call=False)
    do(s, card="e1")
    assert s["uncalled"] == 0 and {"type": "catch"} in G.legal(s, 1)
    do(s, "catch")
    assert len(s["hands"][0]) == 3 and s["to"] == 1
    s = table("e1 e2", "e3 m1 m2", "m1", call=False)
    do(s, card="e1", call=True)
    assert s["uncalled"] is None
    s = table("e1 e2", "e3 m1 m2", "e7 m1", call=False)
    do(s, card="e1")
    do(s, card="e3")                                       # not noticed: too late now
    assert {"type": "catch"} not in G.legal(s, 2)


def test_one_win_points_and_teams():
    s = table("e1", "m9 *p", "mz")
    do(s, card="e1")
    assert G.over(s)["winners"] == [0]
    s = table("e1", "m9 *p", "mz ts", goal=100)
    do(s, card="e1")
    assert G.over(s) is None and s["score"] == [9 + 40 + 15 + 25, 0, 0] and G.turn(s) == [] and G.view(s, None)["hands"][1] == ["m9", "*p"]
    G.expire(s, random.Random(1), 99.0)
    assert s["round"] == 2 and s["to"] == 1 and all(len(h) == 7 for h in s["hands"])
    s, _ = fresh(G, 4, teams=[0, 0, 1, 1])
    assert s["order"] == [0, 2, 1, 3]                      # partners sit opposite each other
    s = table("e1", "m9", "m3", "m2", teams=[0, 1, 0, 1])
    do(s, card="e1")
    assert G.over(s)["winners"] == [0, 2]


def test_a_round_that_wont_end_is_ended():
    s = table("m1 m2", "m9 *p")
    s["turns"] = 10 ** 6
    s["pile"].append("t9")
    do(s, "draw")
    assert G.over(s)["winners"] == [0] and "fewest points" in G.over(s)["why"]


def test_cards_never_appear_or_vanish_and_nobody_sees_too_much():
    for n, opts in ((2, {}), (4, {"stack": True, "call": False, "goal": 100})):
        s, _ = fresh(G, n, seed=n, opts=opts)
        full = sorted(deck(True))
        for k in range(700):
            if G.over(s):
                break
            assert total(s) == full
            for seat in [None, *range(n)]:
                v = G.view(s, seat)
                if s["stage"] == "show":
                    continue
                assert "hands" not in v and v["hand"] == (s["hands"][seat] if seat is not None else [])
                fake = {**s, "hands": [h if i == seat else ["e1"] * len(h) for i, h in enumerate(s["hands"])], "pile": ["e1"] * len(s["pile"]),
                        "picks": {i: c if i == str(seat) else "e1" for i, c in s["picks"].items()}, "drawn": s["drawn"] if seat == s["to"] else None}
                if s["pending"]:
                    fake["pending"] = {**s["pending"], "bluff": not s["pending"]["bluff"]}
                assert json.dumps(G.view(fake, seat)) == json.dumps(v), "the view depends on something this seat can't know"
                for i, cards in v["known"].items():
                    assert all(c in s["hands"][int(i)] for c in cards)
            if not G.turn(s):
                G.expire(s, random.Random(k), 0.0)
                continue
            seat = G.turn(s)[-1]
            G.play(s, seat, G.bot(G.view(s, seat), seat, "medium", random.Random(k)), random.Random(k), 0.0)
        assert "hands" in G.view(s, None)


def test_said_and_written():
    s = table("e1 t5 t7 *p", "m1 m2", "m1 m2")
    v = {**G.view(s, 0), "names": ["Lumi", "Lux", "sam"]}
    assert G.read("2", v, 0) == {"type": "play", "card": "t5"} == G.read("Tide 5", v, 0) == G.read("the blue five", v, 0) == G.heard("play the blue five", v, 0)
    assert G.read("4 moss", v, 0) == {"type": "play", "card": "*p", "suit": "m"} == G.read("Prism, Moss", v, 0) == G.heard("I'll play the prism and make it green", v, 0) == G.read("4 (Prism) to Moss", v, 0)
    assert G.read("draw", v, 0) == {"type": "draw"} == G.heard("I draw a card", v, 0) == G.heard("draw", v, 0)
    with pytest.raises(Illegal, match="which suit"):
        G.read("4", v, 0)
    for talk in ("nice draw", "seven", "I like the blue one", "the sea is blue", "play a song", "five minutes"):
        assert G.heard(talk, v, 0) is None, talk
    s = table("es e1 e2", "m1", "m2 m3")
    v = {**G.view(s, 0), "names": ["Lumi", "Lux", "sam"]}
    assert G.read("1 Lux", v, 0) == {"type": "play", "card": "es", "with": 1} == G.heard("swap with Lux", v, 0) and G.read("Swap with sam", v, 0)["with"] == 2
    s = table("e1 e2", "m1 m2", call=False)
    assert G.read("1, last card", G.view(s, 0), 0) == {"type": "play", "card": "e1", "call": True} and G.read("1", G.view(s, 0), 0)["call"] is False


def test_false_claims_are_about_open_facts():
    s = table("e1 t5 t7", "m1", "m1 m2")
    v = {**G.view(s, 0), "names": ["Lumi", "Lux", "sam"]}
    assert G.false_claim("i have two cards left", v, 0) and not G.false_claim("i have three cards left", v, 0)
    assert G.false_claim("lux has five cards", v, 0) and not G.false_claim("lux has one card", v, 0)
    assert G.false_claim("the suit is tide", v, 0) and G.false_claim("last card!", v, 0) and not G.false_claim("i have nothing but gifts", v, 0)


def test_points():
    assert [points(c) for c in ("e7", "tg", "ms", "*a")] == [7, 15, 25, 40] and len(deck(True)) == 112 and len(deck(False)) == 104


def test_harder_is_stronger(monkeypatch):
    monkeypatch.setattr(core, "THINK", 0)
    for strong, weak, n in (("medium", "easy", 120), ("hard", "easy", 30)):
        won = 0
        for k in range(n):
            s, _ = fresh(G, 2, seed=k // 2)
            s, _ = run(G, s, seed=k // 2, check=False, who=lambda i: strong if i == k % 2 else weak)
            won += G.over(s)["winners"] == [k % 2]
        assert won > n * 0.55, (strong, won, n)
