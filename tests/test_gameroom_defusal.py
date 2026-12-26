import copy
import json
import random

import pytest

from modules.gameroom import core
from modules.gameroom.core import Illegal
from modules.gameroom.games import _defusal_locks as L
from modules.gameroom.games.defusal import GAME as G
from tests.gameroom_kit import fresh, run


def do(s, seat, action, now=0.0):
    return G.play(s, seat, action, random.Random(1), now)


def tell(s, seat, text):
    return do(s, seat, {"type": "tell", "text": text})


def only(kind, seats=2, seed=1, **opts):
    """A match whose first lock is of this kind."""
    s, _ = fresh(G, seats, seed=seed, opts=opts)
    s["locks"][0] = {"kind": kind, "seen": L.make(kind, s["book"][kind], random.Random(seed)), "open": False, "tried": []}
    s["locks"][1:] = [x for x in s["locks"][1:] if x["kind"] != kind]
    return s


def test_every_lock_has_one_setting_and_words_lose_nothing():
    for seed in range(150):
        rng = random.Random(seed)
        book = L.book(rng)
        for kind in L.KINDS:
            seen = L.make(kind, book[kind], rng)
            right = L.solve(kind, book[kind], seen)
            if kind == "pictures":
                got = {}
                for i in range(3):
                    got.update(L.understand(kind, L.describe(kind, {"at": i, "now": seen["scenes"][i]})))
                assert [got[i + 1] for i in range(3)] == seen["scenes"]
                assert L.take_answer(kind, L.tell_answer(kind, right), seen) == right and 1 <= right <= 10
                continue
            text = L.describe(kind, seen)
            assert len(text) <= 240 and L.topic(text) == kind
            assert L.solve(kind, book[kind], L.understand(kind, text)) == right, text
            said = L.tell_answer(kind, book[kind] if kind == "garden" else right)
            assert L.take_answer(kind, said, seen) == (book[kind] if kind == "garden" else right), said


def test_the_snails_walk_stays_in_the_garden_and_ends():
    for seed in range(200):
        rng = random.Random(seed)
        page = L.book(rng)["garden"]
        seen, steps = L.make("garden", page, rng), 0
        while (step := L.solve("garden", page, seen)) != "stay":
            seen["snail"] = [seen["snail"][0] + L.STEPS[step][0], seen["snail"][1] + L.STEPS[step][1]]
            steps += 1
            assert steps < 7 and all(0 <= x < 4 for x in seen["snail"])
        assert steps >= 3


def test_free_words_are_understood():
    assert L.understand("levers", "only the sun is lit")["lamps"] == {"sun": True, "moon": False, "star": False, "cloud": False}
    assert L.understand("levers", "sun and moon are on, the others are dark")["lamps"] == {"sun": True, "moon": True, "star": False, "cloud": False}
    assert L.understand("ribbons", "I see a red one with spots, a blue, a green and a white one")["ribbons"][0] == ["red", True]
    assert L.understand("wheel", "copper wheel, there's a fish on it and two bells") == {"metal": "copper", "sign": "fish", "bells": 2}
    assert L.understand("dials", "a brass moon and a copper star") is None
    keys = {"keys": [["brass", "round", 3], ["copper", "round", 8], ["silver", "square", 5], ["silver", "clover", 1], ["brass", "diamond", 6]]}
    assert L.take_answer("keys", "put the copper keys aside, then take the one with the most teeth", keys) == 5
    assert L.take_answer("keys", "the second key", keys) == 2
    assert L.take_answer("garden", "dots go up, stay on checks", {}) == {"dots": "up", "checks": "stay"}
    assert L.take_answer("levers", "up, down, up", {}) == ["up", "down", "up"]


def test_talking_hands_the_turn_over_and_back():
    s = only("dials")
    assert G.turn(s) == [0] and G.free(s) == [0, 1]
    tell(s, 0, L.describe("dials", s["locks"][0]["seen"]))
    assert G.turn(s) == [1]
    with pytest.raises(Illegal, match="just said"):
        tell(s, 0, L.describe("dials", s["locks"][0]["seen"]))
    tell(s, 1, "Set 1, 2, 3.")
    assert G.turn(s) == [0]
    do(s, 0, {"type": "wait"})
    assert G.turn(s) == [1] and G.pace(G.view(s, 1), 1) > 5
    before = copy.deepcopy(s["msgs"])
    assert do(s, 1, {"type": "wait"}) == [] and s["msgs"] == before and G.turn(s) == [0]


def test_nobody_talks_without_end():
    s = only("dials")
    for i in range(8):
        tell(s, 1, f"hello number {i}")
    with pytest.raises(Illegal, match="chance to answer"):
        tell(s, 1, "one more")
    with pytest.raises(Illegal):
        tell(s, 0, "x" * 241)


def test_two_guides_each_have_half_and_only_the_right_one_is_asked():
    for seed in range(20):
        s, _ = fresh(G, 3, seed=seed)
        a, b = set(s["pages"][1]), set(s["pages"][2])
        assert not a & b and a | b == set(L.KINDS)
        there = {x["kind"] for x in s["locks"]}
        assert a & there and b & there
    kind = s["locks"][0]["kind"]
    tell(s, 0, G.view(s, 0)["locks"][0]["say"])
    assert G.turn(s) == [1 if kind in a else 2]


def test_wrong_settings_count_and_only_the_operator_sets():
    s = only("wheel", mistakes=3)
    right = L.solve("wheel", s["book"]["wheel"], s["locks"][0]["seen"])
    with pytest.raises(Illegal, match="Only the operator"):
        do(s, 1, {"type": "do", "lock": 0, "set": right})
    for bad in (0, 9, True, "3", [right]):
        with pytest.raises(Illegal):
            do(s, 0, {"type": "do", "lock": 0, "set": bad})
    assert s["mistakes"] == 0
    do(s, 0, {"type": "do", "lock": 0, "set": right % 8 + 1})
    assert s["mistakes"] == 1 and s["locks"][0]["tried"] == [str(right % 8 + 1)]
    do(s, 0, {"type": "do", "lock": 0, "set": right})
    assert s["locks"][0]["open"]
    with pytest.raises(Illegal, match="open already"):
        do(s, 0, {"type": "do", "lock": 0, "set": right})


def test_it_pops_on_the_last_mistake_or_when_time_runs_out():
    s = only("wheel", mistakes=1)
    right = L.solve("wheel", s["book"]["wheel"], s["locks"][0]["seen"])
    do(s, 0, {"type": "do", "lock": 0, "set": right % 8 + 1})
    assert G.over(s)["winners"] == [] and G.turn(s) == [] == G.free(s) and G.deadline(s) is None
    s = only("wheel", time="tight")
    assert G.deadline(s) == 210
    G.expire(s, random.Random(1), 210.0)
    assert G.over(s)["winners"] == [] and "time" in G.over(s)["why"]
    assert G.deadline(only("wheel", time="off")) is None


def test_pictures_that_are_gone_are_nowhere_in_the_view():
    s = only("pictures")
    s["locks"][0]["seen"]["scenes"] = [["fox", 1], ["owl", 2], ["bear", 5]]
    with pytest.raises(Illegal, match="third picture"):
        do(s, 0, {"type": "do", "lock": 0, "set": 3})
    assert "owl" not in json.dumps(G.view(s, 0)) and "fox" in json.dumps(G.view(s, 0))
    do(s, 0, {"type": "do", "lock": 0, "set": "next"})
    seen = json.dumps(G.view(s, 0))
    assert "owl" in seen and "fox" not in seen and "bear" not in seen
    do(s, 0, {"type": "do", "lock": 0, "set": "next"})
    do(s, 0, {"type": "do", "lock": 0, "set": L.solve("pictures", s["book"]["pictures"], s["locks"][0]["seen"])})
    assert s["locks"][0]["open"]


def test_nobody_sees_the_others_part_through_whole_matches():
    for n in (2, 3):
        s, _ = fresh(G, n, seed=n, opts={"locks": 7})
        for step in range(400):
            if G.over(s):
                break
            for seat in (None, *range(n)):
                v = G.view(s, seat)
                assert ("locks" in v) == (seat == 0) and ("pages" in v) == (seat not in (None, 0))
                if seat == 0:
                    assert not any("answer" in x for x in v["locks"])
                    assert not {"book", "pages", "rules"} & set(v)
            seat = G.turn(s)[0]
            for e in do(s, seat, G.bot(G.view(s, seat), seat, "medium", random.Random(step))):
                if e["to"] is None:                              # what everybody hears names no lock and no setting
                    assert not any(x.lower() in e["text"].lower() for x in L.NAMES.values()) and not e["data"]
                else:
                    assert e["to"] == [0]
        assert G.over(s) and "answer" in G.view(s, 1)["locks"][0] | {"answer": 1} and G.view(s, 0)["pages"]


def test_written_and_spoken_moves():
    s = only("dials")
    v = G.view(s, 0)
    assert G.read("DO flower dials 2 5 1", v, 0) == {"type": "do", "lock": 0, "set": [2, 5, 1]}
    assert G.read('TELL the guide: "Flower dials: brass moon"', v, 0) == {"type": "tell", "text": "Flower dials: brass moon"}
    assert G.read("WAIT", v, 0) == {"type": "wait"} == G.read("wait.", G.view(s, 1), 1)
    assert G.read("Flower dials: set 1, 2, 3.", G.view(s, 1), 1)["type"] == "tell"
    with pytest.raises(Illegal):
        G.read("DO something", v, 0)
    assert G.heard("set the dials to three five one", v, 0) == {"type": "do", "lock": 0, "set": [3, 5, 1]}
    assert G.heard("tell them dinner is ready", v, 0) is None
    assert G.heard("tell the guide it's a brass moon", v, 0) == {"type": "tell", "text": "it's a brass moon"}
    assert G.heard("set a timer for five minutes", v, 0) is None and G.heard("take the garbage out", v, 0) is None
    assert G.heard("set the dials to three five one", G.view(s, 1), 1) is None
    assert G.false_claim("only two locks left!", v, 0) == (len(s["locks"]) != 2) and G.false_claim("no mistakes so far", v, 0) is False


def test_harder_players_do_better():
    won = {}
    for level in ("easy", "medium", "hard"):
        won[level] = 0
        for seed in range(24):
            s, _ = fresh(G, 2, seed=seed, opts={"locks": 7})
            s, _ = run(G, s, seed=seed, level=level, check=False)
            won[level] += bool(G.over(s)["winners"])
    assert won["easy"] < won["medium"] <= won["hard"] == 24


def test_achievements():
    s, _ = fresh(G, 2, seed=4)
    s, _ = run(G, s, seed=4, level="hard")
    assert "Not one slip" in G.feats(s, 1) and "Time to spare" in G.feats(s, 0)
    assert core.game("defusal") is G
