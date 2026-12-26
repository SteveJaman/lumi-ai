import json
import random

import pytest

from modules.gameroom.core import Illegal
from modules.gameroom.games import wordle as W
from modules.gameroom.games.wordle import GAME as G
from tests.gameroom_kit import fresh, run


def match(word, n=1, **opts):
    s, _ = fresh(G, n, opts=opts)
    s["word"] = word
    return s


def go(s, seat, word, now=0.0):
    return G.play(s, seat, {"word": word}, random.Random(1), now)


def everybody(s):
    return [G.view(s, i) for i in [None, *range(s["seats"])]]


@pytest.mark.parametrize("guess, word, want", [
    ("crane", "crane", "22222"), ("speed", "abide", "00101"), ("speed", "erase", "10110"), ("speed", "steal", "20200"), ("speed", "crepe", "01210"),
    ("allow", "llama", "12100"), ("geese", "eject", "01200"), ("mamma", "maxim", "22100"), ("robot", "floor", "11020"), ("sassy", "glass", "11020")])
def test_repeated_letters(guess, word, want):
    # a letter gets as many marks as the word has of it: in place first, then from the left
    assert W.marks(guess, word) == want


def test_the_word_lists():
    a, w = W.answers(), W.words()
    assert len(a) == len(set(a)) >= 1200 and len(w) >= 4000 and set(a) <= w
    assert all(len(x) == 5 and x.isascii() and x.isalpha() and x.islower() for x in w)
    assert set(W.OPENERS + W.CASUAL) <= set(a) and "words" in w and "words" not in a


def test_an_unknown_word_costs_nothing():
    s = match("crane")
    for bad, why in (("zzzzz", "word list"), ("cat", "five letters"), ("cranes", "five letters"), ("cr4ne", "five letters")):
        with pytest.raises(Illegal, match=why):
            go(s, 0, bad)
    assert s["boards"][0]["rows"] == []
    go(s, 0, "SLATE")
    with pytest.raises(Illegal, match="already"):
        go(s, 0, "slate")


def test_solo_won_and_lost():
    s = match("crane")
    assert go(s, 0, "slate")[0]["data"]["marks"] == "00202"
    out = go(s, 0, "crane")
    assert out[0]["big"] == 2 and "CRANE" in out[1]["text"]
    assert G.over(s)["winners"] == [0] and G.over(s)["why"] == "CRANE in 2" and G.feats(s, 0) == ["Solved in two"]
    s = match("crane")
    for w in ("slate", "mount", "birds", "jumpy", "vivid", "foggy"):
        go(s, 0, w)
    assert G.over(s) == {"winners": [], "why": "the word was CRANE", "scores": {}, "coop": True} and G.turn(s) == []


def test_a_race_goes_to_fewer_guesses_then_to_less_time():
    s = match("crane", 3)
    assert G.turn(s) == [0, 1, 2]
    go(s, 1, "slate", 1)
    go(s, 1, "crane", 9)
    assert G.turn(s) == [0, 2]
    go(s, 0, "house", 2)
    go(s, 0, "crane", 5)
    go(s, 2, "bread", 3)
    go(s, 2, "plant", 4)
    go(s, 2, "crane", 5)
    assert G.over(s)["winners"] == [0]


def test_nobody_finds_it_is_a_draw():
    s = match("crane", 2)
    for w in ("slate", "mount", "birds", "jumpy", "vivid", "foggy"):
        go(s, 0, w)
        go(s, 1, w)
    assert G.over(s)["winners"] == []


def test_several_words_with_a_pause_between():
    s = match("crane", 2, rounds=3)
    go(s, 0, "crane", 1)
    for w in ("slate", "mount", "birds", "jumpy", "vivid", "foggy"):
        go(s, 1, w, 2)
    assert G.turn(s) == [] and G.view(s, 1)["word"] == "crane" and s["points"] == [1, 0]
    G.expire(s, random.Random(1), G.deadline(s))
    assert s["round"] == 2 and G.turn(s) == [0, 1] and s["word"] != "crane" and G.view(s, 1)["word"] is None


def test_level_on_words_the_fewer_guesses_decide():
    s = match("crane", 2, rounds=3)
    s.update(phase="over", points=[1, 1], past=[{"word": "crane", "by": [0], "tries": [3, 5], "times": [9.0, 9.0]}, {"word": "slate", "by": [1], "tries": [4, 3], "times": [9.0, 9.0]},
                                                {"word": "house", "by": [], "tries": [0, 0], "times": [0.0, 0.0]}])
    assert G.over(s)["winners"] == [0] and G.over(s)["scores"] == {"0": 1, "1": 1}


def test_taking_turns_on_one_board():
    s = match("crane", 3, mode="turns", rounds=3)
    assert G.turn(s) == [0]
    go(s, 0, "slate")
    assert G.turn(s) == [1] and G.view(s, 2)["boards"][0]["rows"][0]["word"] == "slate"
    go(s, 1, "crane")
    assert s["points"] == [0, 1, 0]
    G.expire(s, random.Random(1), 20.0)
    assert G.turn(s) == [1]


def test_together_is_won_or_lost_by_all():
    s = match("crane", 3, mode="together")
    assert G.is_coop({"mode": "together"}) and not G.is_coop({"mode": "race"})
    go(s, 0, "slate")
    go(s, 1, "crane")
    assert G.over(s)["winners"] == [0, 1, 2]


def test_hard_mode_wants_every_letter_found():
    s = match("crane", hard=True)
    go(s, 0, "react")                                      # r, e, a, c found, a in place
    with pytest.raises(Illegal, match="letter 3 has to be A"):
        go(s, 0, "cream")
    with pytest.raises(Illegal, match="has to use"):
        go(s, 0, "crash")
    go(s, 0, "crane")
    assert "TWICE" in W.unused("speck", [{"word": "geese", "marks": "01002"}]).upper() or "5" in W.unused("speck", [{"word": "geese", "marks": "01002"}])


def test_the_clock():
    s = match("crane", 2, timer=60)
    assert G.deadline(s) == 60
    go(s, 0, "crane", 5)
    out = G.expire(s, random.Random(1), 60.0)
    assert "ran out of time" in out[0]["text"] and G.over(s)["winners"] == [0]
    s = match("crane", 2, timer=60, mode="turns")
    go(s, 0, "slate", 5)
    assert G.deadline(s) == 65
    G.expire(s, random.Random(1), 65.0)
    assert G.turn(s) == [0] and len(s["boards"][0]["rows"]) == 2 and G.deadline(s) == 125
    G.brief(G.view(s, 0), 0)
    go(s, 0, G.bot(G.view(s, 0), 0, "hard", random.Random(1))["word"], 70)


def test_todays_word_is_the_same_for_everybody():
    a, b = match_daily(1), match_daily(2)
    assert a["word"] == b["word"] == W.daily(a["day"]) and a["rounds"] == 1
    assert len({W.daily(f"2026-01-{d:02}") for d in range(1, 29)}) > 20


def match_daily(seed):
    return fresh(G, 2, seed=seed, opts={"puzzle": "daily", "rounds": 5})[0]


@pytest.mark.parametrize("mode", ("race", "turns", "together"))
def test_the_word_and_the_letters_of_others_stay_hidden(mode):
    checked = 0
    for seed in range(4):
        s, _ = fresh(G, 4, seed=seed, opts={"mode": mode, "rounds": 3})
        now = 0.0
        while G.over(s) is None:
            now += 1
            if s["phase"] == "guess":
                rng = random.Random(f"{seed}{now}")
                seat, word = rng.choice(G.turn(s)), s["word"]
                out = go(s, seat, G.bot(G.view(s, seat), seat, "medium", rng)["word"], now)
                if s["phase"] == "guess":
                    assert mode != "race" or not any(r["word"].upper() in json.dumps(out) or f'"{r["word"]}"' in json.dumps(out) for r in s["boards"][seat]["rows"])
                    assert word.upper() not in json.dumps(out) and f'"{word}"' not in json.dumps(out)
                    for i, v in zip([None, *range(4)], everybody(s)):
                        text = json.dumps(v)
                        if not (mode == "race" and i is not None and s["boards"][i]["done"] == "solved"):         # who has found it has it on their own board
                            assert f'"{word}"' not in text
                            checked += 1
                        for j, b in enumerate(s["boards"] if mode == "race" else []):
                            assert j == i or all(r["word"] is None for r in v["boards"][j]["rows"])
                        if i is not None:
                            assert word.upper() not in G.brief(v, i) or s["boards"][v["mine"]]["done"] == "solved"
            else:
                G.expire(s, random.Random(now), now)
        assert all(r["word"] for b in G.view(s, None)["boards"] for r in b["rows"])
    assert checked > 50


def test_her_own_letters_are_not_for_the_table():
    s = match("crane", 2)
    go(s, 0, "slate")
    assert G.secrets(s, 0) == ["slate"] and G.secrets(s, 1) == []


def test_what_she_reads():
    s = match("creep")
    go(s, 0, "eerie")
    go(s, 0, "chomp")
    text = G.brief(G.view(s, 0), 0)
    assert "looks like this: C _ _ _ P" in text and "exactly two E" in text and "4 guesses left" in text and "I" in text.split("Not in the word: ")[1].split(".")[0]


def test_written_and_said_guesses():
    s = match("crane", 2)
    v = G.view(s, 0)
    assert G.read("CRANE", v, 0) == G.read("I'd say **crane**.", v, 0) == G.read("C-R-A-N-E", v, 0) == {"word": "crane"}
    assert G.read("After those I want PLUMB", v, 0) == {"word": "plumb"}
    with pytest.raises(Illegal, match="6 letters"):
        G.read("planet", v, 0)
    for said in ("My guess is crane.", "try crane", "I'll go with crane", "guess the word crane", "try C R A N E"):
        assert G.heard(said, v, 0) == {"word": "crane"}, said
    for said in ("hello", "great", "crane", "try again", "try to be nice", "I guess right", "let's play later", "try those", "I guess it is a plant", "is it there?"):
        assert G.heard(said, v, 0) is None, said


def test_claims_that_are_not_so():
    s = match("crane", 2)
    go(s, 0, "slate")
    v = G.view(s, 0)
    assert G.false_claim("got it!", v, 0) and not G.false_claim("once i've got it you're done", v, 0) and not G.false_claim("have you got it?", v, 0)
    assert G.false_claim("four greens already", v, 0) and not G.false_claim("two greens, not bad", v, 0)
    go(s, 0, "crane")
    assert not G.false_claim("got it!", G.view(s, 0), 0)


def test_the_solver_counts_right():
    s = match("crane")
    go(s, 0, "slate")
    n = len(W.WordBattle.candidates(s["boards"][0]["rows"]))
    assert G.hint(G.view(s, 0), 0, random.Random(1)).startswith(f"{n} words fit")


def test_harder_is_stronger():
    def average(level, n=60):
        used = 0
        for seed in range(n):
            s, _ = fresh(G, 1, seed=seed)
            s, _ = run(G, s, seed=seed, level=level, check=False)
            used += s["past"][0]["tries"][0] or 8
        return used / n
    easy, medium, hard = average("easy"), average("medium"), average("hard", 25)
    print(easy, medium, hard)
    assert easy > medium + 0.3 and medium > hard + 0.15


def test_taking_turns_rewards_the_better_player():
    wins = 0
    for seed in range(8):
        s, _ = fresh(G, 2, seed=seed, opts={"mode": "turns", "rounds": 3})
        s, _ = run(G, s, seed=seed, check=False, who=lambda seat: "hard" if seat == seed % 2 else "easy")
        wins += (s["points"][seed % 2] > s["points"][1 - seed % 2]) - (s["points"][seed % 2] < s["points"][1 - seed % 2])
    assert wins > 0
