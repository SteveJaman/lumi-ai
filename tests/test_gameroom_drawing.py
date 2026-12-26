import json
import random
import re

import pytest

from modules.gameroom.core import Illegal
from modules.gameroom.games import drawing as D
from modules.gameroom.games.drawing import GAME as G, WORDS
from tests.gameroom_kit import fresh, run

R = random.Random(1)
DOT = {"k": "circle", "p": [50, 30, 12], "c": "red", "f": "yellow", "w": 1}


def act(s, seat, now=1.0, **a):
    return G.play(s, seat, a, R, now)


def match(word="whale", n=3, now=1.0, **opts):
    """A match in which seat 0 is drawing `word`."""
    s, _ = fresh(G, n, opts=opts)
    s["offers"][1] = word
    act(s, 0, now, type="choose", word=1)
    return s


def drawn(word="whale", n=3, **opts):
    s = match(word, n, **opts)
    act(s, 0, 2.0, type="draw", cmds=[DOT, DOT, DOT])
    return s


def words_in(data):
    return " ".join(D.tokens(json.dumps(data)))


# ---- words and recipes ----
def test_enough_words_and_every_recipe_draws_something():
    assert len(WORDS) >= 350 and {w.level for w in WORDS.values()} == {0, 1, 2}
    assert len(D.RECIPE) >= 60 and all(w in WORDS for w in D.RECIPE)
    for w, text in D.RECIPES.items():
        assert len(D.RECIPE[w]) == len(text.strip().splitlines()), w
        assert len(D.render(D.RECIPE[w], (100, 75)).getcolors(10000)) > 1
        assert D.is_it(w, WORDS[w])


def test_right_close_and_wrong_guesses():
    right = [("ice cream", "icecream"), ("bike", "a bicycle"), ("mouse", "it's a mouse!"), ("scissors", "scissor"), ("whale", "blue whale"), ("cup", "a cup with straw"), ("sleeping", "sleep"), ("cherry", "cherries"),
             ("hot dog", "hot-dog"), ("ufo", "Flying Saucer"), ("running", "a man running"), ("robot", "is it a robot?"), ("cake", "birthday cake")]
    for word, said in right:
        assert D.is_it(D.tidy_guess(said), WORDS[word]), (word, said)
    for word, said in (("whale", "wale"), ("boat", "sailboat"), ("fire truck", "truck"), ("helicopter", "helikopter")):
        assert D.is_close(said, WORDS[word]) and not D.is_it(said, WORDS[word]), (word, said)
    for word, said in (("cat", "dog"), ("fishing", "fish"), ("box", "boxing"), ("dog", "hot dog"), ("fire", "fire truck"), ("whale", "shark"), ("sun", "a sunny day at sea with friends")):
        assert not D.is_it(said, WORDS[word])


# ---- a round ----
def test_the_clock_starts_with_the_first_stroke_or_after_a_while():
    s = match(now=3.0)
    assert G.deadline(s) == 28.0 and G.turn(s) == [0] and not G.view(s, 1)["running"]
    act(s, 0, 9.0, type="draw", cmds=[DOT])
    assert s["until"] == 99.0 and G.view(s, 1)["running"]
    s = match(now=3.0)
    G.expire(s, R, 28.0)
    assert s["until"] == 118.0 and s["phase"] == "draw"
    with pytest.raises(Illegal, match="first stroke"):
        act(s, 1, 29.0, type="guess", text="whale")


def test_points_go_by_time_and_the_drawer_gets_the_average():
    s = drawn("whale")
    early = act(s, 1, 2.0, type="guess", text="a whale")
    act(s, 2, 47.0, type="guess", text="whales")
    assert [x["points"] for x in s["solved"]] == [110, 80] and s["score"] == [95, 110, 80] and s["phase"] == "reveal"
    assert "whale" not in early[0]["text"]
    assert act(s, 2, 48.0, type="guess", text="shark") == [] and act(s, 0, 48.0, type="draw", cmds=[DOT]) == []      # too late: harmless
    act(s, 1, 49.0, type="next")
    assert s["phase"] == "choose" and s["drawer"] == 1 and act(s, 0, 49.5, type="draw", cmds=[DOT]) == [] and s["cmds"] == []


def test_time_runs_out_and_letters_turn_up():
    s = drawn("elephant")
    seen = []
    while s["phase"] == "draw":
        G.expire(s, R, G.deadline(s))
        seen.append(G.view(s, 1)["pattern"])
    assert [sum(c != "_" for c in p) for p in seen if p] == [1, 2] and s["phase"] == "reveal" and s["score"] == [0, 0, 0]
    assert G.view(s, None)["word"] == "elephant"
    for hints in ("category", "none"):
        s = drawn("elephant", hints=hints)
        v = G.view(s, 1)
        assert v["pattern"] is None and (v["category"] is None) == (hints == "none") and s["letters_at"] == []


def test_near_misses_are_told_only_to_who_guessed():
    s = drawn("whale")
    out = act(s, 1, 5.0, type="guess", text="wale")
    assert [e["to"] for e in out] == [None, [1]]
    assert G.view(s, 1)["close"] == ["wale"] and G.view(s, 2)["close"] == G.view(s, None)["close"] == G.view(s, 0)["close"] == []
    assert "close" not in json.dumps(G.view(s, 2)["guesses"])
    with pytest.raises(Illegal, match="already"):
        act(s, 2, 6.0, type="guess", text="a wale")
    for text in ("cat, dog", "cat or dog", "one two three four five six", "", "?!", 7, "x" * 50):
        with pytest.raises(Illegal):
            act(s, 2, 6.0, type="guess", text=text)
    with pytest.raises(Illegal, match="drawing"):
        act(s, 0, 6.0, type="guess", text="whale")


def test_giving_up_ends_the_round_when_nobody_is_left():
    s = drawn("whale")
    act(s, 1, 5.0, type="give_up")
    assert s["phase"] == "draw" and act(s, 1, 6.0, type="wait") == []
    act(s, 2, 6.0, type="give_up")
    assert s["phase"] == "reveal" and s["score"] == [0, 0, 0]


def test_everybody_draws_equally_often_and_words_dont_come_twice():
    s, _ = fresh(G, 4, opts={"rounds": 3})
    s, _ = run(G, s, check=False)
    assert [sum(x["by"] == i for x in s["past"]) for i in range(4)] == [3] * 4
    assert len(set(s["used"])) == len(s["used"]) == 36 and len({x["word"] for x in s["past"]}) == 12


def test_two_players_win_or_miss_together():
    for hits, winners in ((0, []), (1, [0, 1]), (2, [0, 1])):
        s, _ = fresh(G, 2, opts={"rounds": 1})
        for i in range(2):
            act(s, i, 1.0, type="choose", word=0)
            act(s, i, 2.0, type="draw", cmds=[DOT])
            act(s, 1 - i, 3.0, **({"type": "guess", "text": s["word"]} if i < hits else {"type": "give_up"}))
            if not s["over"]:
                G.expire(s, R, G.deadline(s))
        r = G.over(s)
        assert r["winners"] == winners and s["score"][0] == s["score"][1] and G.turn(s) == [] and G.deadline(s) is None
        assert len(G.view(s, None)["past"]) == 2 and G.view(s, None)["past"][0]["cmds"] == [DOT]


def test_the_most_points_win_and_nothing_is_a_draw():
    s, _ = fresh(G, 3, opts={"rounds": 1})
    s.update(over=True, score=[10, 30, 30])
    assert G.over(s)["winners"] == [1, 2]
    s["score"] = [0, 0, 0]
    assert G.over(s)["winners"] == []


# ---- the sheet ----
def test_strokes_come_in_pieces_undo_and_clear():
    s = match()
    act(s, 0, 2.0, type="draw", cmds=[DOT, {"k": "stroke", "p": [1, 1], "c": "blue", "w": 2}])
    act(s, 0, 2.2, type="draw", cmds=[{"add": True, "p": [5, 5, 9, 9]}])
    assert G.view(s, 1)["drawing"][-1] == {"k": "stroke", "p": [1, 1, 5, 5, 9, 9], "c": "blue", "f": None, "w": 2}
    act(s, 0, 2.4, type="undo")
    assert s["cmds"] == [DOT]
    with pytest.raises(Illegal):
        act(s, 0, 2.5, type="draw", cmds=[{"add": True, "p": [5, 5]}])
    act(s, 0, 2.6, type="clear")
    assert s["cmds"] == [] and s["began"] == 2.0
    with pytest.raises(Illegal, match="first"):
        act(s, 0, 3.0, type="done")


@pytest.mark.parametrize("bad", [None, [], "x", [5], [{}], [{"k": "text", "p": [1, 2]}], [{"k": "circle", "p": [1, 2]}], [{"k": "circle", "p": [1, 2, True]}], [{"k": "circle", "p": [1, 2, float("nan")]}],
                                 [{**DOT, "c": "#fff"}], [{**DOT, "f": ["red"]}], [{**DOT, "w": "x"}], [{"k": "stroke", "p": [1] * 802}], [DOT] * 61, [{"k": "stroke", "p": []}], [{"k": ["a"], "p": [1, 2]}]])
def test_only_real_drawing_commands(bad):
    s = match()
    with pytest.raises(Illegal):
        act(s, 0, 2.0, type="draw", cmds=bad)


def test_the_sheet_has_an_end_and_only_the_drawer_draws():
    s = match()
    for _ in range(5):
        act(s, 0, 2.0, type="draw", cmds=[DOT] * 60)
    with pytest.raises(Illegal, match="full"):
        act(s, 0, 2.0, type="draw", cmds=[DOT])
    with pytest.raises(Illegal, match="Somebody else"):
        act(s, 1, 2.0, type="draw", cmds=[DOT])
    c = D.command("circle", [1e9, -5e9, 1e9])
    assert c["p"] == [130, -30, 160]


def test_the_picture_is_what_was_drawn():
    img = D.render(D.parse("circle 50 37 20 fill red red\nrect 0 0 20 20 fill blue blue\nline 80 60 95 60 green 4"))
    assert img.size == (512, 384)
    near = lambda x, y, name: all(abs(a - int(D.COLORS[name][i:i + 2], 16)) < 6 for a, i in zip(img.getpixel((round(x * 5.12), round(y * 5.12))), (1, 3, 5)))  # noqa: E731
    assert near(50, 37, "red") and near(10, 10, "blue") and near(88, 60, "green") and near(50, 5, "white") and near(88, 66, "white")
    s = drawn()
    assert G.picture(G.view(s, 1), 1).startswith(b"\x89PNG") and G.picture(G.view(match(), 0), 0) is None


# ---- hidden things ----
@pytest.mark.parametrize("hints", ["letters", "category", "none"])
def test_the_word_is_nowhere_until_it_may_be(hints):
    for seed in range(3):
        s, _ = fresh(G, 4, seed=seed, opts={"hints": hints})
        lines, now, n = [], 0.0, 0
        while not s["over"]:
            n += 1
            rng = random.Random(f"{seed}{n}")
            for seat in (None, 0, 1, 2, 3):
                v = G.view(s, seat)
                knows = seat == s["drawer"] or any(x["seat"] == seat for x in s["solved"])
                if s["phase"] == "choose" and seat != s["drawer"]:
                    assert "offers" not in v and not any(f'"{w}"' in json.dumps(v) for w in s["offers"])
                if s["phase"] == "draw" and not knows:
                    text = json.dumps(v)
                    assert v["word"] is None and s["word"] not in {g["text"] for g in v["guesses"]} and f'"{s["word"]}"' not in text and "offers" not in v
                    if hints != "letters":
                        assert v["pattern"] is None and str(len(s["word"])) not in str(v.get("length", ""))
                    if hints == "none":
                        assert v["category"] is None
                    said = [e for e in lines if e["to"] is None or seat in e["to"]]
                    assert not any(re.search(rf"\b{re.escape(s['word'])}\b", e["text"] + json.dumps(e["data"])) for e in said if e["kind"] not in ("reveal", "guess", "close"))
                    assert all(e["data"]["guess"] != s["word"] for e in said if e["kind"] == "guess")      # "hot dog" for a dog is a wrong guess like any other
                    shown = G.brief(v, seat) + G.how(v, seat) if seat is not None else ""
                    assert not re.search(rf"\b{re.escape(s['word'])}\b", shown.split("Category:")[0].split("Wrong guesses")[0].replace("drawing of a secret word", ""))
            seat = rng.choice(G.turn(s) or [None])
            if seat is not None:
                if s["phase"] == "choose":
                    lines = []
                try:
                    lines += G.play(s, seat, G.bot(G.view(s, seat), seat, "medium", rng), rng, now)
                except Illegal:
                    pass
            now += 1.5
            while (until := G.deadline(s)) is not None and now >= until:
                lines += G.expire(s, rng, now)


def test_a_remark_cant_give_the_word_away():
    s = match("cup of tea")
    assert {"cup of tea", "tea", "cup"} <= set(G.secrets(s, 0)) and "cup of tea" in G.secrets(s, 1)
    s, _ = fresh(G, 3)
    assert G.secrets(s, 0) == s["offers"] and G.secrets(s, 1) == []


# ---- a sister's turn ----
def test_she_draws_with_lines_of_text():
    v = G.view(match(), 0)
    a = G.read("Here you go:\n1. circle(50, 30, 12, fill=yellow, stroke=black, width=2)\n- Ellipse 40 40 300 10 fill Light Blue\nnonsense 5\npoly 1 2 3 4\nrect 10 10 20 20 fill #ff0000 # a box\n"
               "line 10 60, 90 60 brown 2;arc 50 40 8 200 340 red", v, 0)
    assert [c["k"] for c in a["cmds"]] == ["circle", "ellipse", "rect", "line", "arc"]
    assert a["cmds"][0] == {"k": "circle", "p": [50, 30, 12], "c": "black", "f": "yellow", "w": 2} and a["cmds"][1]["f"] == "sky" and a["cmds"][1]["p"][2] == 160 and a["cmds"][2]["f"] == "red"
    assert a["cmds"][3]["w"] == 2 and "hand" not in a
    for bad in ("I'd draw a big whale", 'circle 50 30 12 blue\ntext 50 50 "WHALE"', "circle 5", ""):
        with pytest.raises(Illegal):
            G.read(bad, v, 0)
    s = drawn()
    v = G.view(s, 0)
    assert G.read("done", v, 0) == {"type": "done"} and G.read("clear\ncircle 5 5 5 red", v, 0)["clear"] is True and G.read("circle 5 5 5 red\ndone", v, 0)["hand"] is True
    act(s, 0, 3.0, **G.read("circle 5 5 5 red\ndone", v, 0))
    assert s["done"] and 0 not in G.turn(s)
    assert G.read("I take number 2", G.view(fresh(G, 3)[0], 0), 0) == {"type": "choose", "word": 1}


def test_she_guesses_and_may_wait():
    v = G.view(drawn(), 1)
    assert G.read("It's a big whale!", v, 1) == {"type": "guess", "text": "big whale"} and G.read("wait", v, 1) == {"type": "wait"}
    assert G.read('My guess: "hot dog"', v, 1)["text"] == "hot dog" and G.read("fish, or a whale", v, 1)["text"] == "fish"
    s = drawn()
    assert act(s, 1, 3.0, type="wait") == [] and not G.view(s, 1)["new"] and "Nothing has been drawn" in G.brief(G.view(s, 1), 1)
    act(s, 0, 4.0, type="draw", cmds=[DOT])
    assert G.view(s, 1)["new"]


def test_the_example_is_never_the_word():
    for w, other in (("house", "ice cream"), ("ice cream", "house")):
        b = G.brief(G.view(match(w), 0), 0)
        assert f"a small example, {'an' if other[0] in 'aeiou' else 'a'} {other}" in b.lower() and D.parse(D.SAMPLES[other])


def test_said_out_loud():
    v = G.view(drawn(), 1)
    assert G.heard("is it a whale?", v, 1) == {"type": "guess", "text": "whale"} == G.heard("Whale!", v, 1)
    assert G.heard("it's a hot dog", v, 1)["text"] == "hot dog" and G.heard("I give up on this one", v, 1) == {"type": "give_up"}
    for talk in ("that's nice", "is it raining outside today?", "what's the weather like", "I like whales a lot", "is it my turn?", "it's late"):
        assert G.heard(talk, v, 1) is None, talk
    assert G.heard("whale", G.view(drawn(), 0), 0) is None and G.heard("undo that", G.view(drawn(), 0), 0) == {"type": "undo"}
    assert G.heard("the second one", G.view(fresh(G, 3)[0], 0), 0) == {"type": "choose", "word": 1}


def test_false_remarks():
    s = drawn()
    assert G.false_claim("i got it!", G.view(s, 1), 1) and G.false_claim("i have 90 points", G.view(s, 1), 1) and not G.false_claim("looks like a potato", G.view(s, 1), 1)
    act(s, 1, 3.0, type="guess", text="whale")
    assert not G.false_claim("i got it!", G.view(s, 1), 1) and G.false_claim("nobody got it", G.view(s, 2), 2)


# ---- computer players ----
def test_harder_guesses_better_and_draws_what_it_can():
    got = {"easy": 0, "medium": 0, "hard": 0}
    for seed in range(5):
        s, _ = fresh(G, 4, seed=seed, opts={"rounds": 2})
        s, _ = run(G, s, seed=seed, check=False, who=lambda i: ("easy", "medium", "hard", "medium")[i])
        for x in s["past"]:
            assert x["word"] in D.RECIPE and json.loads(x["cmds"])
            for y in x["solved"]:
                if y["seat"] < 3:
                    got[("easy", "medium", "hard")[y["seat"]]] += y["points"]
    assert got["hard"] > got["medium"] > got["easy"]


def test_it_takes_over_a_drawing_it_doesnt_know():
    s = match("daydreaming")
    a = G.bot(G.view(s, 0), 0, "easy", R)
    act(s, 0, 2.0, **a)
    s = match("daydreaming")
    act(s, 0, 2.0, type="draw", cmds=[DOT])
    assert G.bot(G.view(s, 0), 0, "easy", R) == {"type": "done"}


# ---- the telephone chain ----
def test_a_chain_goes_round_and_only_shows_the_step_before():
    s, _ = fresh(G, 3, opts={"mode": "telephone"})
    for i, t in enumerate(("a purple cow", "seven angry spoons", "my uncle's yacht")):
        act(s, i, 1.0, type="write", text=t)
        assert i == 2 or G.view(s, i)["task"] is None
    assert G.view(s, 1)["task"]["given"] == "a purple cow" and s["k"] == 1
    assert act(s, 1, 2.0, type="write", text="late") == []
    act(s, 1, 2.0, type="draw", cmds=[DOT])
    assert G.view(s, 1)["drawing"] == [DOT] and "purple" not in words_in(G.view(s, 2)) and G.view(s, 2)["drawing"] == [] and "cow" in G.secrets(s, 1)
    for i in (0, 1, 2):
        act(s, i, 3.0, type="draw", cmds=[DOT], hand=True)
    v = G.view(s, 2)
    assert v["task"]["picture"] == [DOT, DOT] and v["task"]["given"] is None and "purple" not in words_in(v) and "purple" not in words_in(G.view(s, None)) and G.picture(v, 2)
    for i, t in enumerate(("spoons", "a boat", "a cow at night")):
        act(s, i, 4.0, type="write", text=t)
    r = G.over(s)
    assert r["winners"] == [] and "2 of the 3" in r["why"] and "purple" in words_in(G.view(s, None)) and G.feats(s, 0) == ["Message received"]


def test_a_chain_goes_on_without_somebody_who_is_away():
    for n in (2, 3, 6):
        s, _ = fresh(G, n, opts={"mode": "telephone", "rounds": 1})
        steps = 0
        while not s["over"]:
            steps += 1
            G.expire(s, R, G.deadline(s))
        assert steps == {2: 2, 3: 3, 6: 5}[n] and len(G.view(s, 0)["chains"]) == n


def test_bots_draw_the_sentence_they_got():
    s, _ = fresh(G, 3, opts={"mode": "telephone"})
    v = {**G.view(s, 0), "kind": "picture", "task": {"given": "a cat next to a volcano", "picture": None}}
    a = G.bot(v, 0, "hard", R)
    assert len(a["cmds"]) == len(D.RECIPE["cat"]) + len(D.RECIPE["volcano"]) and a["hand"]
    assert G.bot({**v, "task": {"given": None, "picture": D.RECIPE["cactus"]}}, 0, "hard", R)["text"] == "a cactus"


# ---- a sister's game brain ----
def test_her_brain_draws_what_it_practised_and_leaves_the_rest_to_her():
    s = match("cow")
    v = G.view(s, 0)
    a = G.pro(v, 0, R)
    assert a["type"] == "draw" and G.glance(v, 0) is None
    s = match("daydreaming")
    assert G.pro(G.view(s, 0), 0, R) is None
    offers = [{"word": w, "category": "", "level": 0, "bonus": b} for w, b in (("cat", 0), ("daydreaming", 20), ("cow", 10))]
    assert G.pro({"mode": "guess", "phase": "choose", "offers": offers}, 0, R) == {"type": "choose", "word": 2}


def test_her_brain_guesses_from_what_her_eyes_say_and_never_twice():
    s = match("cow")
    act(s, 0, 2.0, type="draw", cmds=[DOT] * 4)
    v = G.view(s, 1)
    shot, question = G.glance(v, 1)
    assert shot[:4] == b"\x89PNG" and "cow" in question and "hammer" not in question, "only what the category and the letters allow"
    can = G.fitting(v)
    first, second = can[0], can[1]
    seen = f"{first}, {second}, spaceship"
    assert G.pro(v, 1, R, seen=seen) == {"type": "guess", "text": first}
    assert G.pro({**v, "guesses": [{"seat": 2, "text": first}]}, 1, R, seen=seen) == {"type": "guess", "text": second}
    assert G.pro(v, 1, R, seen="wait") == {"type": "wait"} == G.pro(v, 1, R, seen="a spaceship")


def test_in_a_chain_her_brain_only_draws_what_it_knows():
    v = {"mode": "telephone", "kind": "picture", "drawing": [], "task": {"given": "a cow on the moon", "picture": None}}
    assert G.pro(v, 0, R)["hand"]
    assert G.pro({**v, "task": {"given": "my uncle's taxes", "picture": None}}, 0, R) is None
    assert G.pro({**v, "kind": "words", "task": {"given": None, "picture": [DOT]}}, 0, R) is None and G.glance(v, 0) is None
