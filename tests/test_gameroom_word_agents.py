import copy
import json
import random

import pytest

from modules.gameroom import core
from modules.gameroom.core import Illegal
from modules.gameroom.games import _word_agents_links as links
from modules.gameroom.games._word_agents_words import WORDS
from modules.gameroom.games.word_agents import GAME as G
from tests.gameroom_kit import fresh, run


def do(s, action, now=0.0):
    return G.play(s, G.turn(s)[0], action, random.Random(1), now)


def clue(s, word="quixotic", number=2):
    return do(s, {"type": "clue", "word": word, "number": number})


def card(s, kind, skip=0):
    return [i for i in range(25) if s["key"][i] == kind and not s["shown"][i]][skip]


def touch(s, kind):
    return do(s, {"type": "touch", "word": card(s, kind)})


def test_the_word_list():
    assert len(WORDS) >= 400
    assert all(w.isalpha() and w.islower() and len(w) > 1 for w in WORDS)
    assert all(12 <= len(t) <= 25 and len(set(t)) == len(t) and w not in t and all(x.isalpha() and x.islower() for x in t) for w, t in WORDS.items())


def test_the_table_is_dealt_right():
    for seed in range(20):
        s, _ = fresh(G, 4, seed=seed)
        words = s["grid"].split()
        assert len(set(words)) == 25 and [s["key"].count(k) for k in (0, 1, "n", "x")] == [9, 8, 7, 1]
        assert not any(links.clash(w, [x for x in words if x != w]) for w in words)
    s, _ = fresh(G, 4, teams=[1, 0, 1, 0])
    assert s["start"] == 1 and s["key"].count(1) == 9 and G.turn(s) == [0]


def test_the_seats_have_to_fit():
    with pytest.raises(Illegal, match="same number"):
        fresh(G, 3)
    for n in range(2, 9):
        s, o = fresh(G, n, opts={"play": "together"})
        assert G.is_coop(o) and s["key"].count("x") == 1 and len(s["guessers"][0]) == n - 1
    assert not G.is_coop(core.checked_options(G, {}))


def test_what_may_be_a_clue():
    s, _ = fresh(G, 4)
    s["grid"] = " ".join(["foot", "dance", "berry", "sun", "knife", "run"] + [w for w in s["grid"].split() if w not in ("foot", "dance", "berry", "sun", "knife", "run")][:19])
    for bad in ("foot", "Feet", "football", "dancing", "dancers", "berries", "sunny", "knives", "running", "two words", "x", "", "r2d2", "ice-cream", 5, None, "a" * 40):
        with pytest.raises(Illegal):
            clue(copy.deepcopy(s), bad)
    for n in (-1, 10, True, "2", 1.5, None):
        with pytest.raises(Illegal):
            clue(copy.deepcopy(s), "quixotic", n)
    clue(s, "  Café ", 0)
    assert s["clue"] == {"word": "cafe", "number": 0}


def test_number_plus_one_then_the_turn_passes():
    s, _ = fresh(G, 4)
    clue(s, number=1)
    with pytest.raises(Illegal, match="given already"):
        clue(s, "another")
    touch(s, 0)
    assert G.turn(s) == [2] and s["stage"] == "guess"
    touch(s, 0)
    assert s["side"] == 1 and s["stage"] == "clue" and G.turn(s) == [1]
    with pytest.raises(Illegal, match="time for a clue"):
        do(s, {"type": "stop"})


def test_fog_and_the_others_words_end_the_turn():
    s, _ = fresh(G, 4)
    clue(s)
    assert touch(s, "n")[0]["kind"] == "fog" and s["side"] == 1
    clue(s)
    assert touch(s, 0)[0]["kind"] == "theirs" and G.left(s, 0) == 8 and s["side"] == 0
    clue(s, "otherwise")
    assert do(s, {"type": "stop"})[0]["kind"] == "stop" and s["side"] == 1
    clue(s, "elsewhere")
    with pytest.raises(Illegal, match="turned over"):
        do(s, {"type": "touch", "word": s["shown"].index(True)})
    with pytest.raises(Illegal, match="clue already"):
        do(s, {"type": "stop"}), clue(s, "otherwise")


def test_the_alarm_and_the_last_word():
    s, _ = fresh(G, 4)
    clue(s)
    touch(s, "x")
    assert G.over(s)["winners"] == [1, 3] and "Lanterns touched the alarm" in G.over(s)["why"] and G.turn(s) == []
    s, _ = fresh(G, 4)
    for i in [i for i in range(25) if s["key"][i] == 1][1:]:
        s["shown"][i] = True
    clue(s)
    touch(s, 1)                                               # turning the others' last word wins it for them
    assert G.over(s)["winners"] == [1, 3]
    s, _ = fresh(G, 4)
    clue(s, number=9)
    for _ in range(9):
        out = touch(s, 0)
    assert G.over(s)["winners"] == [0, 2] and out[0]["big"] == 2
    assert {"Three with one word", "Not one wrong touch"} <= set(G.feats(s, 0)) and "Four in one turn" in G.feats(s, 2) and G.feats(s, 1) == []


def test_guessers_take_turns():
    s, _ = fresh(G, 6)
    who = []
    for n in range(6):
        clue(s, "quixotic" + "abcdef"[n])
        who.append(G.turn(s)[0])
        do(s, {"type": "stop"})
    assert who == [2, 3, 4, 5, 2, 3]
    s, _ = fresh(G, 4, opts={"giver": "last"})
    assert s["givers"] == [2, 3] and G.turn(s) == [2]


def test_together_against_the_turns():
    s, _ = fresh(G, 2, opts={"play": "together", "turns": 5})
    clue(s)
    touch(s, 1)
    assert s["turns"] == 3 and G.turn(s) == [0]
    for w in ("one", "two", "three"):
        clue(s, w + "zzz")
        do(s, {"type": "stop"})
    assert G.over(s)["winners"] == [] and "out of turns" in G.over(s)["why"]
    s, _ = fresh(G, 2, opts={"play": "together"})
    clue(s, number=9)
    for _ in range(9):
        touch(s, 0)
    assert G.over(s)["winners"] == [0, 1] and "Time to spare" in G.feats(s, 1)


def test_two_clue_givers_with_computer_guessers():
    s, _ = fresh(G, 2, seed=4)
    a = G.bot(G.view(s, 0), 0, "hard", random.Random(1))
    out = do(s, a)
    assert len(out) >= 2 and (s["won"] is not None or G.turn(s) == [1])
    assert G.view(s, 1)["key"] is not None
    run(G, s, seed=4)


def test_only_the_clue_givers_see_whose_words_they_are():
    for n, opts in ((4, {}), (8, {}), (3, {"play": "together"})):
        s, _ = fresh(G, n, seed=n, opts=opts)
        step = 0
        while G.over(s) is None:
            step += 1
            for seat in [None] + list(range(n)):
                v = G.view(s, seat)
                if seat in s["givers"]:
                    assert v["key"] == s["key"] and set(G.secrets(s, seat)) == {w for w, x in zip(s["grid"].split(), s["shown"]) if not x}
                    continue
                t = copy.deepcopy(s)                          # swap what's still hidden: nothing in the view may change
                hidden = [i for i in range(25) if not s["shown"][i]]
                kinds = [s["key"][i] for i in hidden]
                random.Random(step).shuffle(kinds)
                for i, k in zip(hidden, kinds):
                    t["key"][i] = k
                assert json.dumps(G.view(t, seat)) == json.dumps(v) and v["key"] is None
                assert seat is None or G.brief(v, seat) and G.secrets(s, seat) == []
            seat = G.turn(s)[0]
            out = G.play(s, seat, G.bot(G.view(s, seat), seat, "medium", random.Random(step)), random.Random(step), 0.0)
            assert all(e["to"] is None and set(e["data"]) <= {"word", "side", "number"} for e in out)
        assert G.view(s, None)["key"] == s["key"]


def test_the_clock():
    s, _ = fresh(G, 4, opts={"clock": 90})
    assert G.deadline(s) == 90
    G.expire(s, random.Random(1), 90.0)
    assert s["side"] == 1 and G.deadline(s) == 180
    do(s, {"type": "clue", "word": "quixotic", "number": 1}, 100.0)
    assert G.deadline(s) == 190
    G.expire(s, random.Random(1), 190.0)
    assert s["side"] == 0 and s["stage"] == "clue"


def test_it_ends_when_nobody_ever_touches_anything():
    s, _ = fresh(G, 4)
    for n in range(40):
        clue(s, "quix" + "abcdefghij"[n // 10] + "abcdefghij"[n % 10] + "zz")
        do(s, {"type": "stop"})
    assert G.over(s)["winners"] == [1, 3]                     # eight words to go against nine


def test_reading_what_a_sister_writes():
    s, _ = fresh(G, 4)
    v = G.view(s, 0)
    for text in ("QUIXOTIC 2", "quixotic, 2", "Clue: Quixotic two", '"quixotic" for 2', "My clue is QUIXOTIC (2)"):
        a = G.read(text, v, 0)
        assert (a["word"].lower(), a["number"]) == ("quixotic", 2)
    for text in ("", "quixotic", "I don't know"):
        with pytest.raises(Illegal):
            G.read(text, v, 0)
    clue(s)
    v, words = G.view(s, 2), s["grid"].split()
    assert G.read(f"I touch {words[3].upper()}.", v, 2) == {"type": "touch", "word": 3}
    assert G.read("Stop", v, 2) == {"type": "stop"}
    with pytest.raises(Illegal):
        G.read("umbrellas", v, 2)
    assert "QUIXOTIC for 2" in G.brief(v, 2)
    assert "alarm" in G.brief(G.view(s, 0), 0) and s["grid"].split()[card(s, "x")] in G.brief(G.view(s, 0), 0)


def test_spoken_moves():
    s, _ = fresh(G, 4)
    v = G.view(s, 0)
    assert G.heard("clue river two", v, 0) == G.heard("My clue is river, 2.", v, 0) == G.heard("clue river for two", v, 0) == {"type": "clue", "word": "river", "number": 2}
    for text in ("river two", "I have no clue about that", "give me a clue", "touch " + s["grid"].split()[0]):
        assert G.heard(text, v, 0) is None
    clue(s)
    v, word = G.view(s, 2), s["grid"].split()[7]
    assert G.heard(f"Touch {word}.", v, 2) == G.heard(f"let's guess {word}", v, 2) == {"type": "touch", "word": 7}
    assert G.heard("stop guessing", v, 2) == {"type": "stop"}
    for text in (word, "stop", "touch nothing", f"I guess {word} is nice"):
        assert G.heard(text, v, 2) is None
    assert G.heard(f"touch {word}", G.view(s, 3), 3) is None


def test_false_claims():
    s, _ = fresh(G, 4)
    v = G.view(s, 1)
    assert G.false_claim("only three words to go", v, 1) and not G.false_claim("we have eight words left", v, 1)
    assert G.false_claim("we're behind already", v, 1) and not G.false_claim("we're ahead", v, 1)
    assert not G.false_claim("nice clue", v, 1)


def test_clue_words_nobody_wrote_down():
    assert links.score("animals", "horse") == links.score("animal", "horse") > 0.5
    assert links.score("colour", "paint") > 0.3 and links.score("grey", "elephant") == links.score("gray", "elephant") > 0.5
    assert links.known("xylograph") == "" and links.score("xylograph", "horse") == 0
    s, _ = fresh(G, 4)
    clue(s, "xqzwv", 3)
    assert G.bot(G.view(s, 2), 2, "hard", random.Random(1)) == {"type": "stop"}


def test_bot_clues_are_allowed_and_harder_is_stronger():
    wins = {"hard": 0, "easy": 0}
    for n in range(16):
        s, _ = fresh(G, 4, seed=n)
        hard = n % 2
        s, _ = run(G, s, seed=n, check=False, who=lambda seat: "hard" if s["sides"][seat] == hard else "easy")
        for i in G.over(s)["winners"]:
            wins["hard" if s["sides"][i] == hard else "easy"] += 0.5
    assert wins["hard"] >= 12


def test_saved_in_the_middle():
    s, _ = fresh(G, 4, seed=9)
    clue(s)
    t = json.loads(json.dumps(s))
    assert t == s and G.view(t, 2) == G.view(s, 2)
    run(G, t, seed=9)
