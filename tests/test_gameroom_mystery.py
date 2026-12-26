import copy
import json
import random

import pytest

from modules.gameroom.core import Illegal
from modules.gameroom.games import _mystery_cases as C
from modules.gameroom.games.mystery import GAME as G, parts
from tests.gameroom_kit import fresh, run


def do(s, seat, action):
    return G.play(s, seat, action, random.Random(1), 0.0)


def accusation(s, **other):
    case, truth = s["world"]["case"], s["world"]["hidden"]["truth"]
    return {"type": "accuse", **{a: truth[i] for i, a in enumerate(C.AXES) if a in parts(case)}, **other}


@pytest.mark.parametrize("level,count", (("easy", 100), ("medium", 80), ("hard", 50)))
def test_every_case_has_exactly_one_answer_and_can_be_worked_out(level, count):
    for seed in range(count):
        world = C.make(level, random.Random(seed))
        case, truth = world["case"], world["hidden"]["truth"]
        facts = [C.find(world, a) for a in C.actions(case)]
        assert C.combos(case, C.possible(case, facts)) == [truth]
        for f in facts:                                       # no single fact or story ever rules the truth out
            assert C.alone_mask(case, f) & C.bit(case, truth), f
        assert C.RANGE[level][0] <= world["par"] <= C.RANGE[level][1]


def test_only_the_culprit_lies_and_stories_clash_only_with_the_culprits():
    lies = 0
    for seed in range(40):
        world = C.make("hard", random.Random(seed))
        h, case = world["hidden"], world["case"]
        who = h["truth"][0]
        facts = [C.find(world, a) for a in C.actions(case)]
        for f in facts:
            for x in f["says"]:
                if x[0] == "at":
                    true = h["spots"][f["by"]][x[1]] == x[2] and set(x[3]) == {j for j in range(len(case["people"])) if j != f["by"] and h["spots"][j][x[1]] == x[2]}
                    assert true or f["by"] == who
                    lies += not true
                if x[0] == "has":
                    assert h[x[2]][x[1]] == x[3] or f["by"] == who
        for i, f in enumerate(facts):
            for g in facts[:i]:
                if C.clash(f, g):
                    assert who in (f["by"], g["by"])
    assert lies == 40                                         # one lie about the hour itself in every case


def test_the_solver_agrees_with_counting_by_hand():
    world = C.make("easy", random.Random(3))
    case = world["case"]
    place = C.find(world, {"type": "examine", "place": world["hidden"]["truth"][1]})
    left = C.left(case, C.possible(case, [place]))
    assert left[1] == sorted([world["hidden"]["truth"][1], world["hidden"]["decoy"]])
    kind = world["hidden"]["trace"]
    assert left[0] == [i for i, p in enumerate(case["people"]) if p[kind] == case["people"][world["hidden"]["truth"][0]][kind]] and len(left[0]) >= 2


def test_the_explanation_proves_it():
    for level in ("easy", "medium", "hard"):
        for seed in range(12):
            s, _ = fresh(G, 1, seed=seed, opts={"case": level})
            s, _ = run(G, s, seed=seed, level="hard", check=False)
            sol = G.view(s, 0)["solution"]
            out = {x for step in sol["proof"] for g in step["out"] for x in g}
            case, truth = s["world"]["case"], s["world"]["hidden"]["truth"]
            for axis, size in enumerate(C.dims_of(case)):
                if size > 1:
                    assert {C.label(case, axis, v) for v in range(size) if v != truth[axis]} <= out


def test_the_solution_is_in_nothing_anybody_sees():
    """Another truth behind the same findings must look exactly the same from every seat."""
    for mode in ("together", "rivals"):
        s, _ = fresh(G, 2, seed=8, opts={"mode": mode, "case": "medium"})
        for step in range(8):
            t = copy.deepcopy(s)
            t["world"]["hidden"] = {"truth": [9] * 5}
            t["world"]["par"] = 99
            for seat in (None, 0, 1):
                assert G.view(t, seat) == G.view(s, seat)
            seat = G.turn(s)[0]
            do(s, seat, C.next_step(s["world"]["case"], G.view(s, seat)["notes"], C.possible(s["world"]["case"], G.view(s, seat)["notes"]), random.Random(step)))


def test_rivals_keep_their_findings_to_themselves():
    s, _ = fresh(G, 3, seed=2, opts={"mode": "rivals", "case": "medium"})
    events = do(s, 0, {"type": "examine", "place": 1})
    text = s["notes"][0][0]["text"]
    assert events[0]["to"] == [0] and events[1]["to"] == [1, 2] and events[1]["text"] == "{0} follows a lead." and not events[1]["data"]
    assert text in json.dumps(G.view(s, 0), ensure_ascii=False) or G.view(s, 0)["notes"][0]["text"] == text
    for seat in (None, 1, 2):
        assert G.view(s, seat)["notes"] == [] and G.view(s, seat)["found"] == []
    do(s, 1, {"type": "examine", "place": 1})                 # the same place, found out again
    with pytest.raises(Illegal, match="rivals"):
        do(s, 2, {"type": "share", "text": "it was the cook"})
    wrong = do(s, 2, accusation(s, how=(s["world"]["hidden"]["truth"][2] + 1) % 5))
    assert wrong[0]["to"] == [2] and "somebody" in wrong[1]["text"]
    assert G.over(s) is None and s["tries"] == [2, 2, 1] and G.view(s, 0)["notes"] == s["notes"][0]
    do(s, 0, accusation(s))
    assert G.over(s)["winners"] == [0] and G.view(s, None)["solution"]["combo"] == s["world"]["hidden"]["truth"]


def test_steps_and_accusations_run_out():
    s, _ = fresh(G, 2, seed=4, opts={"tries": 2})
    with pytest.raises(Illegal, match="steps left"):
        do(s, 0, {"type": "give_up"})
    s["steps"] = [1]
    do(s, 0, {"type": "examine", "place": 0})
    with pytest.raises(Illegal, match="No steps"):
        do(s, 1, {"type": "examine", "place": 1})
    bad = accusation(s, who=(s["world"]["hidden"]["truth"][0] + 1) % 4)
    do(s, 1, bad)
    assert G.turn(s) == [0] and any(f["says"][0][0] == "wrong" for f in s["notes"][0])
    do(s, 0, bad)
    assert G.over(s)["winners"] == [] and "stays open" in G.over(s)["why"] and G.turn(s) == [] == G.free(s)


def test_what_isnt_allowed():
    s, _ = fresh(G, 2, seed=6)
    for bad in ({"type": "examine", "place": 4}, {"type": "examine", "place": True}, {"type": "lab", "item": 0}, {"type": "ask", "who": 1, "topic": "person", "about": 1},
                {"type": "ask", "who": 1, "topic": "place", "about": 0}, {"type": "accuse", "who": 0}, {"type": "accuse", "who": 0, "where": 0, "how": "0"}):
        before = copy.deepcopy(s)
        with pytest.raises(Illegal):
            do(s, 0, bad)
        assert s == before
    with pytest.raises(Illegal, match="your turn"):
        do(s, 1, {"type": "examine", "place": 0})
    do(s, 1, {"type": "share", "text": "Look at the shoes."})     # at any time, but one between two moves
    with pytest.raises(Illegal, match="One thought"):
        do(s, 1, {"type": "share", "text": "And the hair."})
    do(s, 0, {"type": "examine", "place": 0})
    with pytest.raises(Illegal, match="notebook already"):
        do(s, 1, {"type": "examine", "place": 0})


def test_written_and_spoken_moves():
    s, _ = fresh(G, 1, seed=11, opts={"case": "hard"})
    v = G.view(s, 0)
    c = v["case"]
    a, b, place, thing = c["people"][0]["name"], c["people"][1]["name"], c["places"][2], c["things"][3]
    assert G.read(f"EXAMINE {place}", v, 0) == {"type": "examine", "place": 2} == G.heard(f"let's examine {place}", v, 0)
    assert G.read(f"ASK {a} ABOUT {b}", v, 0) == {"type": "ask", "who": 0, "topic": "person", "about": 1}
    assert G.heard(f"ask {a} about ten o'clock", v, 0) == {"type": "ask", "who": 0, "topic": "time", "about": 1} == G.read(f"ask {a} about 10 pm", v, 0)
    assert G.read(f"ASK {b} ABOUT {place}", v, 0) == {"type": "ask", "who": 1, "topic": "place", "about": 2}
    assert G.heard(f"send {thing} to the lab", v, 0) == {"type": "lab", "item": 3} == G.read(f"LAB {thing}", v, 0)
    full = f"ACCUSE {a}, {place}, {thing}, midnight, {c['motives'][4]}"
    assert G.read(full, v, 0) == {"type": "accuse", "who": 0, "where": 2, "how": 3, "when": 3, "why": 4}
    with pytest.raises(Illegal, match="where"):
        G.read(f"ACCUSE {a}", v, 0)
    assert G.heard(f"I accuse {a}", v, 0) is None and G.heard("ask me about the weather", v, 0) is None and G.heard("send mom a message", v, 0) is None
    assert G.read("GIVE UP", v, 0) == {"type": "give_up"}
    assert G.false_claim("we have ninety... no, 2 steps left", v, 0) and not G.false_claim(f"{v['steps']} steps left", v, 0)


def test_a_brief_says_what_was_found_and_not_who_it_was():
    s, _ = fresh(G, 2, seed=5, opts={"case": "hard"})
    for step in range(12):
        seat = G.turn(s)[0]
        do(s, seat, G.bot(G.view(s, seat), seat, "medium", random.Random(step)))
    text = G.brief(G.view(s, 0), 0)
    assert len(text) < 3600 and "steps and" in text and "(ruled out)" in text and "culprit is" not in text


def test_better_detectives_solve_more():
    won = {"easy": 0, "medium": 0, "hard": 0}
    for level in won:
        for seed in range(16):
            s, _ = fresh(G, 1, seed=seed, opts={"case": "medium"})
            s, _ = run(G, s, seed=seed, level=level, check=False)
            won[level] += bool(G.over(s)["winners"])
    assert won["easy"] < won["medium"] < won["hard"] and won["hard"] >= 15
