import copy
import json
import random
from collections import Counter

import pytest

from modules.gameroom import core
from modules.gameroom.core import Illegal
from modules.gameroom.games import trivia
from modules.gameroom.games.trivia import BANK, CATEGORIES, GAME as G
from tests.gameroom_kit import fresh, run

ALL = [(c, lv, q) for c, levels in BANK.items() for lv, qs in levels.items() for q in qs]


def ask(n=2, seed=1, teams=None, **opts):
    """A match with the first question open."""
    s, _ = fresh(G, n, seed=seed, opts=opts, teams=teams)
    while s["stage"] != "ask":
        G.expire(s, random.Random(1), G.deadline(s))
    return s


def say(s, seat, right=True, after=0.0):
    q = s["qs"][s["n"]]
    c = q["right"] if right is True else [i for i in range(4) if i != q["right"]][0 if right is False else right]
    return G.play(s, seat, {"type": "answer", "choice": c}, random.Random(1), s["until"] - s["time"] + after)


def on(s):
    """From a reveal to the next open question, or the end."""
    G.expire(s, random.Random(1), s["until"])
    while not s["done"] and s["stage"] != "ask":
        G.expire(s, random.Random(1), s["until"])


def test_the_question_bank():
    assert len(ALL) >= 480 and set(BANK) == {c for c, _ in CATEGORIES}
    for c, levels in BANK.items():
        assert {lv: len(qs) for lv, qs in levels.items()} == {"easy": 13, "medium": 14, "hard": 13}, c
    for c, lv, q in ALL:
        assert len(q) == 6 and all(isinstance(x, str) and x == x.strip() and x for x in q), q
        assert len({trivia.bare(x) for x in q[1:5]}) == 4 and all(len(x) <= 60 for x in q[1:5]), q
        assert q[0].endswith("?") and len(q[0]) <= 125 and q[5].endswith(".") and len(q[5]) <= 150, q
    assert len({trivia.plain(q[0]) for _, _, q in ALL}) == len(ALL)


def test_the_right_answer_is_anywhere():
    where = Counter()
    for seed in range(120):
        s, _ = fresh(G, 2, seed=seed)
        where.update(q["right"] for q in s["qs"])
    assert all(240 < where[i] < 360 for i in range(4))


def test_options_pick_the_questions():
    for c, _ in CATEGORIES:
        s, _ = fresh(G, 2, opts={"topic": c, "difficulty": "hard", "questions": 15})
        assert {q["category"] for q in s["qs"]} == {c} and len({q["q"] for q in s["qs"]}) == 15
        assert [q["level"] for q in s["qs"]].count("hard") == 13
    s, _ = fresh(G, 2, opts={"questions": 15})
    assert [q["level"] for q in s["qs"]] == ["easy"] * 5 + ["medium"] * 5 + ["hard"] * 5 and len({q["category"] for q in s["qs"]}) == 12


def test_all_at_once_pays_for_speed():
    s = ask(difficulty="easy")
    say(s, 0, after=0)
    assert G.turn(s) == [1] and s["scores"] == [0, 0]
    with pytest.raises(Illegal, match="already"):
        say(s, 0)
    say(s, 1, after=12.5)
    assert s["stage"] == "reveal" and s["scores"] == [150, 120]
    with pytest.raises(Illegal):
        say(s, 0)
    on(s)
    say(s, 0, False)
    say(s, 1)
    assert s["scores"][0] == 150 and s["scores"][1] > 220


def test_the_buzzer():
    s, _ = fresh(G, 3, opts={"mode": "buzzer", "difficulty": "easy"})
    G.expire(s, random.Random(1), 2.5)
    assert s["stage"] == "read" and G.turn(s) == [] and G.view(s, 0)["q"]
    G.expire(s, random.Random(1), 6.0)
    say(s, 0, False)
    assert G.turn(s) == [1, 2] and G.view(s, 1)["out"][0]["seat"] == 0
    with pytest.raises(Illegal, match="wrong already"):
        say(s, 1, False)
    say(s, 1)
    assert s["stage"] == "reveal" and s["scores"] == [-50, 100, 0]
    on(s)
    for seat in range(3):
        say(s, seat, seat)
    assert s["stage"] == "reveal" and s["scores"] == [-100, 50, -50]


def test_time_runs_out():
    s = ask()
    say(s, 1)
    out = G.expire(s, random.Random(1), s["until"])
    assert s["stage"] == "reveal" and out[0]["kind"] == "reveal" and s["marks"] == [[False, True]]
    assert G.view(s, 0)["result"]["picks"] == {"1": s["qs"][0]["right"]}


def test_together_and_alone():
    for n, opts in ((3, {"mode": "together"}), (1, {})):
        for good, wins in ((4, True), (3, False)):
            s = ask(n, questions=5, **opts)
            assert s["need"] == 4
            for k in range(5):
                for seat in range(n):
                    say(s, seat, k < good and seat < (n + 1) // 2)
                on(s)
            assert G.over(s)["winners"] == (list(range(n)) if wins else []) and s["reached"] == good
    assert G.is_coop(core.checked_options(G, {"mode": "together"})) and not G.is_coop(core.checked_options(G, {}))


def test_teams_draws_and_winners():
    s = ask(4, teams=[0, 1, 0, 1], questions=5)
    for _ in range(5):
        for seat in range(4):
            say(s, seat, seat in (0, 1, 2))
        on(s)
    assert G.over(s)["winners"] == [0, 2]
    s = ask(2, questions=5)
    for _ in range(5):
        say(s, 0, False), say(s, 1, False)
        on(s)
    assert G.over(s)["winners"] == [] and G.turn(s) == []
    s = ask(2, questions=5, difficulty="hard")
    for _ in range(5):
        say(s, 0), say(s, 1, False)
        on(s)
    assert G.over(s)["winners"] == [0] and {"Every answer right", "Three hard ones", "Fastest finger"} == set(G.feats(s, 0))


def test_nobody_sees_the_answer_before_the_reveal():
    for mode in ("showdown", "buzzer", "together"):
        s, _ = fresh(G, 3, seed=6, opts={"mode": mode, "questions": 5})
        now, n = 0.0, 0
        while G.over(s) is None:
            n += 1
            for seat in (None, 0, 1, 2):
                v = G.view(s, seat)
                q = s["qs"][s["n"]]
                if s["stage"] not in ("reveal", "over"):
                    t = copy.deepcopy(s)                      # another right answer, other explanations: the same view
                    for x in t["qs"][s["n"]:]:
                        x["right"], x["why"] = (x["right"] + 1) % 4, "secret"
                    assert json.dumps(G.view(t, seat)) == json.dumps(v) and v["result"] is None and q["why"] not in json.dumps(v)
                    if s["stage"] == "card":
                        assert q["q"] not in json.dumps(v)
                    if mode != "buzzer":                      # and what somebody else picked isn't there either
                        for a in (a for i, a in t["answers"].items() if i != str(seat)):
                            a["choice"] = (a["choice"] + 1) % 4
                        assert json.dumps(G.view(t, seat)) == json.dumps(v)
                for x in s["qs"][s["n"] + 1:]:
                    assert x["q"] not in json.dumps(v)
            if G.turn(s) and n % 9:
                seat = G.turn(s)[0]
                out = G.play(s, seat, G.bot(G.view(s, seat), seat, "medium", random.Random(n)), random.Random(n), now)
                assert s["stage"] == "reveal" or all(e["kind"] == "buzz" or e["data"] == {} and e["text"].endswith("has answered.") for e in out)
            else:
                now = s["until"]
                G.expire(s, random.Random(n), now)


def test_nonsense_answers():
    s = ask()
    for bad in ({"type": "answer", "choice": 4}, {"type": "answer", "choice": "1"}, {"type": "answer", "choice": True}, {"type": "answer"}, {"type": "bot", "level": "hard"}):
        with pytest.raises(Illegal):
            G.play(s, 0, bad, random.Random(1), 3.0)
    for _ in range(4):
        G.play(s, 0, {"type": "wait"}, random.Random(1), 3.0)
    with pytest.raises(Illegal):
        G.play(s, 0, {"type": "wait"}, random.Random(1), 3.0)
    assert s["scores"] == [0, 0] and G.turn(s) == [0, 1]


def test_reading_and_hearing_an_answer():
    s = ask()
    s["qs"][0].update(q="Which river?", choices=["The Danube", "7", "Nucleus", "Core nucleus"])
    v = G.view(s, 0)
    for text, i in (("B", 1), ("c) Nucleus", 2), ("The answer is A", 0), ("Danube", 0), ("Core nucleus.", 3), ("d", 3), ("I'd say 7", 1)):
        assert G.read(text, v, 0)["choice"] == i, text
    for text in ("", "no idea", "maybe"):
        with pytest.raises(Illegal):
            G.read(text, v, 0)
    for text, i in (("B", 1), ("Answer C.", 2), ("answer is a", 0), ("the Danube", 0), ("I say Danube", 0), ("seven", 1), ("I'll go with D", 3), ("answer see", 2)):
        assert (G.heard(text, v, 0) or {}).get("choice") == i, text
    for text in ("I was at the Danube last year", "be careful", "to be honest", "what a question", "it's a", "see you", "seven days"):
        assert G.heard(text, v, 0) is None, text
    say(s, 0)
    assert G.heard("B", G.view(s, 0), 0) is None


def test_false_claims_and_table_talk():
    s = ask()
    assert set(G.secrets(s, 0)) == set(s["qs"][0]["choices"])
    say(s, 0, False)
    assert G.false_claim("i knew that", G.view(s, 0), 0)      # nobody knows yet
    say(s, 1)
    a, b = G.view(s, 0), G.view(s, 1)
    assert G.false_claim("i knew it!", a, 0) and not G.false_claim("i knew it!", b, 1)
    assert G.false_claim("correct, of course", a, 0) and not G.false_claim("i got that wrong", a, 0)
    assert G.false_claim("i'm in the lead", a, 0) and not G.false_claim("i'm in the lead", b, 1)
    assert not G.false_claim("good question", a, 0) and G.secrets(s, 0) == []
    assert "which was wrong" in G.brief(a, 0) and "You had it right" in G.brief(b, 1)


def test_harder_is_stronger():
    for mode in ("showdown", "buzzer"):
        wins = Counter()
        for n in range(24):
            s, _ = fresh(G, 2, seed=n, opts={"mode": mode})
            s, _ = run(G, s, seed=n, check=False, who=lambda seat: "hard" if seat == n % 2 else "easy")
            wins.update("hard" if w == n % 2 else "easy" for w in G.over(s)["winners"])
        assert wins["hard"] >= 19


def test_saved_in_the_middle():
    s = ask(3, seed=8)
    say(s, 0)
    t = json.loads(json.dumps(s))
    assert t == s
    run(G, t, seed=8)
