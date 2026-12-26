import json
import random

import pytest

from modules.gameroom.core import Illegal
from modules.gameroom.games import battleship as B
from modules.gameroom.games.battleship import GAME as G
from tests.gameroom_kit import fresh, run

ROWS = (("carrier", "A1"), ("battleship", "C1"), ("cruiser", "E1"), ("submarine", "G1"), ("destroyer", "I1"))      # all across, in the left corner


def fleet(way="across", **moved):
    return [{"name": n, "at": moved.get(n, at), "way": way} for n, at in ROWS]


def ready(**opts):
    s, _ = fresh(G, opts=opts)
    names = [n for n, _ in B.FLEETS[s["size"]]]
    for i in (0, 1):
        act(s, i, type="place", ships=[x for x in fleet(**({'destroyer': 'H7'} if s['size'] == 8 else {})) if x["name"] in names])
    return s


def act(s, seat, **action):
    return G.play(s, seat, action, random.Random(1), 0.0)


def fire(s, *at):
    return act(s, s["to"], type="fire", at=list(at))[0]


def test_both_place_at_the_same_time():
    s, _ = fresh(G)
    assert G.turn(s) == [0, 1]
    assert [e["text"] for e in act(s, 1, type="random")] == ["{1} has hidden the fleet."]
    assert G.turn(s) == [0] and G.view(s, 0)["placed"] == [False, True] and G.view(s, 0)["ships"] == [None, None]
    with pytest.raises(Illegal, match="Place your fleet"):
        act(s, 0, type="fire", at=["A1"])
    act(s, 0, type="place", ships=fleet())
    assert G.turn(s) == [0] and s["phase"] == "fire"


def test_what_is_wrong_with_a_fleet_is_said_at_once():
    s, _ = fresh(G)
    with pytest.raises(Illegal) as e:
        act(s, 0, type="place", ships=[x for x in fleet(carrier="A8", cruiser="C2") if x["name"] != "destroyer"])
    text = str(e.value)
    assert "carrier needs 5 cells and runs off the board from A8 across (the last cell there is A10)" in text
    assert "the destroyer is missing" in text and "the cruiser and the battleship overlap at C2, C3 and C4" in text.replace("the battleship and the cruiser", "the cruiser and the battleship")
    with pytest.raises(Illegal, match="twice"):
        act(s, 0, type="place", ships=fleet() + fleet()[:1])
    with pytest.raises(Illegal, match="isn't on the board"):
        act(s, 0, type="place", ships=fleet(carrier="K1"))
    assert s["ships"] == [None, None]


def test_ships_may_touch_or_not():
    s, _ = fresh(G)
    act(s, 0, type="place", ships=fleet(battleship="B1"))
    s, _ = fresh(G, opts={"touch": False})
    for near in ("B1", "B6"):                             # below it, and at its corner
        with pytest.raises(Illegal, match="battleship touches the carrier|carrier touches the battleship"):
            act(s, 0, type="place", ships=fleet(battleship=near))
    act(s, 0, type="place", ships=fleet())
    for seed in range(30):
        ships = B.scatter(10, False, random.Random(seed))
        for x in ships:
            other = {c for y in ships if y is not x for c in y["cells"]}
            assert not any(n in other for c in x["cells"] for n in B.beside(c, 10, True))


def test_miss_hit_sunk_and_the_end():
    s = ready()
    assert fire(s, "J10")["kind"] == "miss" and G.turn(s) == [1]
    fire(s, "J10")
    assert fire(s, "i1")["text"] == "{0} shoots at I1: a hit!"
    fire(s, "J9")
    e = fire(s, "I2")
    assert e["data"]["ships"] == ["destroyer"] and "{1}'s destroyer is sunk" in e["text"]
    assert [x["name"] for x in G.view(s, None)["sunk"][1]] == ["destroyer"]
    fire(s, "J8")
    with pytest.raises(Illegal, match="already"):
        fire(s, "I1")
    with pytest.raises(Illegal, match="isn't on the board"):
        fire(s, "K3")
    with pytest.raises(Illegal, match="one cell"):
        fire(s, "A1", "A2")
    cells, waste = [c for x in s["ships"][1][:4] for c in x["cells"]], iter(c for c in B.cells(10) if c[0] in "BDF")
    for c in cells:
        e = fire(s, c)
        if G.over(s) is None:
            fire(s, next(waste))
    assert e["big"] == 2 and G.over(s)["winners"] == [0] and G.turn(s) == []
    assert "Not one ship lost" in G.feats(s, 0) and "Sharpshooter" in G.feats(s, 0) and G.feats(s, 1) == []


def test_another_shot_after_a_hit():
    s = ready(again=True)
    fire(s, "A1")
    assert G.turn(s) == [0]
    fire(s, "B1")
    assert G.turn(s) == [1]


def test_a_salvo_has_a_shot_for_every_ship_left():
    s = ready(salvo=True)
    assert G.view(s, 0)["due"] == 5
    with pytest.raises(Illegal, match="5 different"):
        fire(s, "A1")
    with pytest.raises(Illegal, match="somewhere else"):
        fire(s, "A1", "A1", "A2", "A3", "A4")
    e = fire(s, "I1", "I2", "J1", "J2", "J3")
    assert "I1 and I2 hit" in e["text"] and "destroyer is sunk" in e["text"]
    assert G.view(s, 1)["due"] == 4


def test_the_small_sea():
    s = ready(size=8)
    assert len(s["ships"][0]) == 4 and G.view(s, 0)["fleet"][0]["name"] == "battleship"
    with pytest.raises(Illegal, match="A1 to H8"):
        fire(s, "J9")


@pytest.mark.parametrize("opts", ({}, {"salvo": True}, {"touch": False, "again": True}))
def test_where_ships_lie_stays_hidden(opts):
    for seed in range(3):
        s, _ = fresh(G, seed=seed, opts=opts)
        n = 0
        while G.over(s) is None:
            n += 1
            seat = G.turn(s)[0]
            out = G.play(s, seat, G.bot(G.view(s, seat), seat, "medium", random.Random(n)), random.Random(n), 0.0)
            if G.over(s):
                break
            shot = [{x["at"] for x in s["shots"][1 - i]} for i in (0, 1)]
            for eyes in (None, 0, 1):
                v = G.view(s, eyes)
                for i in (0, 1):
                    if i == eyes or not s["ships"][i]:
                        continue
                    assert v["ships"][i] is None
                    dark = [c for x in s["ships"][i] for c in x["cells"] if c not in shot[i]]
                    about = json.dumps({**v, "ships": v["ships"][i], "sunk": v["sunk"][i], "shots": v["shots"][1 - i], "last": None})      # all it says of that sea
                    assert not any(f'"{c}"' in about for c in dark)
                    # a hit says it's a hit, never of which ship
                    assert all(set(x) == {"at", "hit"} for x in v["shots"][1 - i])
                    assert [x["name"] for x in v["sunk"][i]] == [x["name"] for x in s["ships"][i] if shot[i].issuperset(x["cells"])]
            assert not any("cells" in json.dumps(e) for e in out)
        assert all(G.view(s, None)["ships"])


def test_a_view_does_not_change_with_where_the_other_fleet_is():
    s = ready()
    fire(s, "J10")
    before = [G.view(s, 0), G.view(s, None)]
    s["ships"][1] = [{"name": n, "cells": [B.name(r, 9 - c) for c in range(k)]} for r, (n, k) in enumerate(B.FLEETS[10])]
    assert before[0] == G.view(s, 0) and before[1] == G.view(s, None) and G.brief(before[0], 0) == G.brief(G.view(s, 0), 0)


def test_she_cannot_give_her_own_ships_away():
    s = ready()
    assert "I1" in G.secrets(s, 0) and "J1" not in G.secrets(s, 0)
    fire(s, "J10")
    fire(s, "I1")
    assert "I1" not in G.secrets(s, 0)


def test_what_she_reads():
    s = ready()
    for a, b in (("C2", "J1"), ("C3", "J2"), ("I1", "J3"), ("I2", "J4"), ("F2", "J5")):
        fire(s, a)
        fire(s, b)
    text = G.brief(G.view(s, 0), 0)
    assert "C2 and C3 (in line across); free at the ends of that line: C1, C4; free beside it: B2, B3, D2, D3" in text
    assert "You sank: destroyer." in text and "submarine (3 cells)" in text and "\nC  . x x . ." in text and "\nI  # # . ." in text
    assert "destroyer" not in G.brief(G.view(s, 1), 1).split("You sank")[1].split("Still")[0]


def test_a_fleet_written_by_hand():
    s, _ = fresh(G)
    v = G.view(s, 0)
    text = "carrier A1 across\nBattleship: C1, across\n- cruiser at E1 horizontal\nsubmarine G1 to G3\ndestroyer I1-J1"
    want = fleet()
    want[4]["way"] = "down"
    assert G.read(text, v, 0) == {"type": "place", "ships": want}
    assert G.read("random", v, 0) == {"type": "random"}
    with pytest.raises(Illegal, match="across or down"):
        G.read("carrier A1", v, 0)
    with pytest.raises(Illegal, match="submarine has 3 cells"):
        G.read("submarine G1 to G4", v, 0)


def test_written_and_said_shots():
    s = ready()
    v = G.view(s, 0)
    assert G.read("I'll shoot at **b 7**", v, 0) == G.read("B7", v, 0) == {"type": "fire", "at": ["B7"]}
    for said, at in (("B7", "B7"), ("fire at B 7", "B7"), ("charlie four", "C4"), ("shoot at j10!", "J10"), ("I'll go for D five", "D5"), ("a1", "A1")):
        assert G.heard(said, v, 0) == {"type": "fire", "at": [at]}, said
    for said in ("bee seven", "before", "b for", "a 5", "I 8", "go for it", "z9", "a11", "B7 is a vitamin", "what about B7?", "charlie for", "B7 and B8", "try again", "be four"):
        assert G.heard(said, v, 0) is None, said
    v = G.view(ready(salvo=True), 0)
    assert G.heard("fire at a1, b2, c3, d4 and e5", v, 0) == {"type": "fire", "at": ["A1", "B2", "C3", "D4", "E5"]} and G.heard("a1 and b2", v, 0) is None
    v = G.view(fresh(G)[0], 0)
    assert G.heard("place my ships at random", v, 0) == {"type": "random"} and G.heard("B7", v, 0) is None


def test_claims_that_are_not_so():
    s = ready()
    fire(s, "J10")
    v = G.view(s, 0)
    assert G.false_claim("i sank your carrier", v, 0) and not G.false_claim("i'll sink your carrier next", v, 0)
    assert G.false_claim("you have 2 ships left", v, 0) and not G.false_claim("i still have five ships left", v, 0) and G.false_claim("that's a hit", v, 0)


def test_the_computer_only_shoots_where_a_ship_can_be():
    for level in ("medium", "hard"):
        s = ready(touch=False)
        for c in ("I1", "J10", "I2", "J9"):
            fire(s, c)
        for seed in range(20):
            at = G.bot(G.view(s, 0), 0, level, random.Random(seed))["at"][0]
            assert at not in ("H1", "H2", "H3", "I3", "J1", "J2", "J3") or level == "medium"
        fire(s, "C2")
        fire(s, "J8")
        assert G.bot(G.view(s, 0), 0, level, random.Random(1))["at"][0] in ("C1", "C3", "B2", "D2")


@pytest.mark.parametrize("better, worse", (("medium", "easy"), ("hard", "easy")))
def test_harder_is_stronger(better, worse):
    wins = 0
    for seed in range(16):
        s, _ = fresh(G, seed=seed)
        s, _ = run(G, s, seed=seed, check=False, who=lambda seat: better if seat == seed % 2 else worse)
        wins += s["won"] == seed % 2
    assert wins >= 10


def test_whole_fleets_only_count_what_can_still_be():
    from modules.gameroom import core
    from modules.gameroom.games import battleship as B
    g = core.game("battleship")
    fleet = [{"name": n, "size": k} for n, k in B.FLEETS[8]]
    v = {"size": 8, "touch": True, "salvo": False, "phase": "fire", "to": 0, "won": None, "due": 1, "fleet": fleet,
         "sunk": [[], [{"name": "battleship", "cells": ["A1", "A2", "A3", "A4"]}]],
         "shots": [[{"at": c, "hit": True} for c in ("A1", "A2", "A3", "A4", "E4")] + [{"at": c, "hit": False} for c in ("E3", "D4", "F4")], []]}
    odds = g.whole_fleets(v, 0, random.Random(1), 1.0)
    assert odds["E5"] == pytest.approx(1.0), "the only way that hit can go on"
    assert not {"A1", "E4", "D4"} & set(odds)
    assert g.pro(v, 0, random.Random(1)) == {"type": "fire", "at": ["E5"]}
