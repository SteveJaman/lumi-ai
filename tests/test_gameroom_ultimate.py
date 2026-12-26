import random

import pytest

from modules.gameroom.core import Illegal
from modules.gameroom.games.ultimate import GAME as G
from tests.gameroom_kit import fresh, run


def go(s, *moves):
    for b, c in moves:
        out = G.play(s, s["to"], {"board": b - 1, "cell": c - 1}, random.Random(1), 0.0)
    return out


def test_your_square_sends_them_to_a_board():
    s, _ = fresh(G)
    go(s, (1, 5))
    with pytest.raises(Illegal, match="board 5"):
        go(s, (1, 1))
    go(s, (5, 5))
    with pytest.raises(Illegal, match="taken"):
        go(s, (5, 5))


def test_a_closed_board_means_play_anywhere():
    s, _ = fresh(G)
    s["big"][4] = 0
    s["next"] = 0
    go(s, (1, 5))
    assert s["next"] is None and {m["board"] for m in G.legal(s, 1)} == {0, 1, 2, 3, 5, 6, 7, 8}


def test_three_boards_in_a_row_win_and_more_boards_when_nobody_can():
    s, _ = fresh(G)
    s["big"] = [0, 0, None, 1, 1, None, None, None, None]
    s["cells"][2] = [0, 0, None] + [None] * 6
    s["next"] = 2
    assert "three boards" in go(s, (3, 3))[0]["text"] and G.over(s)["winners"] == [0]
    s, _ = fresh(G)
    s["big"] = [0, 1, 0, 1, 1, 0, 0, None, 1]
    s["cells"][7] = [1, 0, 1, 1, 0, 0, 0, 1, None]
    s["next"], s["to"] = 7, 0
    go(s, (8, 9))
    assert s["big"][7] == "full" and G.over(s) == {"winners": [], "why": "the same number of small boards", "scores": {}}


def test_said_and_written_moves():
    s, _ = fresh(G)
    v = G.view(s, 0)
    assert G.heard("board five, square one", v, 0) == {"board": 4, "cell": 0} == G.heard("I'll play 5 1", v, 0)
    assert G.heard("we have five of them", v, 0) is None and G.heard("square two", v, 0) is None
    assert G.read("I'll go 7 2", v, 0) == {"board": 6, "cell": 1}


def test_harder_is_stronger():
    wins = [0, 0]
    for n in range(6):
        s, _ = fresh(G, seed=n)
        hard = n % 2
        s, _ = run(G, s, seed=n, check=False, who=lambda seat: "medium" if seat == hard else "easy")
        for w in G.over(s)["winners"]:
            wins[w == hard] += 1
    assert wins[1] > wins[0]


# ---- the fast search of her game brain ----
fast = pytest.importorskip("modules.gameroom.games._ultimate_fast")
quick = pytest.mark.skipif(not fast.ready(wait=True), reason="no Numba here")


@quick
def test_the_fast_search_plays_by_the_same_rules():
    for seed in range(12):
        rng = random.Random(seed)
        s, _ = fresh(G)
        while G.over(s) is None:
            v = G.view(s, s["to"])
            rows, _ = fast.best(v, 0.002, seed)
            assert sorted((b, c) for _, _, b, c, _ in rows) == sorted((x["board"], x["cell"]) for x in G.legal(s, s["to"]))
            b, c = rng.choice(rows)[2:4]
            G.play(s, s["to"], {"board": b, "cell": c}, rng, 0.0)


@quick
def test_it_sees_a_win_and_knows_it_is_one():
    s, _ = fresh(G)
    s["big"][0] = s["big"][1] = 0
    s["cells"][2][0] = s["cells"][2][1] = 0
    s["next"] = 2
    rows, _ = fast.best(G.view(s, 0), 0.2, 1)
    assert rows[0][2:] == (2, 2, 1)
    assert G.pro(G.view(s, 0), 0, random.Random(1)) == {"board": 2, "cell": 2}


def test_without_numba_it_plays_with_its_own_search(monkeypatch):
    monkeypatch.setattr(fast, "best", lambda *a: None)
    s, _ = fresh(G)
    a = G.pro(G.view(s, 0), 0, random.Random(1))
    assert a in G.legal(s, 0)
