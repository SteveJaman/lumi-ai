"""What a sister learns from matches that are over (modules/gameroom/lessons.py): counted, never guessed."""

import copy
import json
import random

import pytest

from modules.gameroom import core, lessons, store
from tests.gameroom_kit import fresh


@pytest.fixture(autouse=True)
def _book(tmp_path, monkeypatch):
    store.close()
    monkeypatch.setattr(store, "PATH", str(tmp_path / "g.db"))
    yield
    store.close()


def _played(gid, mid, seed, mode="own", status="over"):
    """A whole match between two computer players, written down the way the room does it, with Lumi's name on seat 0."""
    g = core.game(gid)
    s, o = fresh(g, 2, seed)
    now = 0.0
    for n in range(1, 4000):
        if g.over(s) is not None:
            break
        rng, turn = random.Random(f"{seed}:{n}"), g.turn(s)
        if turn:
            action = json.loads(json.dumps(g.bot(copy.deepcopy(g.view(s, turn[0])), turn[0], "easy", rng)))
            try:
                g.play(s, turn[0], action, rng, now)
                store.add_move(mid, n, turn[0], "own", action)
            except core.Illegal:
                pass
        now += 2.0
        until = g.deadline(s) if g.over(s) is None else None
        if until is not None and (not turn or now >= until):
            now = max(now, until)
            g.expire(s, rng, now)
    r = g.over(s)
    store.save_match({"id": mid, "game": gid, "status": status, "opts": o, "seats": [
        {"pid": "lumi", "name": "Lumi", "kind": "sister", "mode": mode}, {"pid": "bot:easy", "name": "Biscuit", "kind": "bot"}],
        "state": s, "extra": {}, "result": {**r, "coop": g.is_coop(o)}, "night": None, "created": seed, "ended": 1000.0 + seed})
    return s


@pytest.mark.parametrize("gid", sorted(lessons.GAMES))
def test_every_game_reads_its_own_records(gid, capsys):
    for i in range(3):
        _played(gid, f"m{i}", i + 1)
    got = lessons.of("lumi", gid)
    assert isinstance(got, list) and all(isinstance(x, str) and x.endswith(".") for x in got)
    assert "no lessons" not in capsys.readouterr().out
    assert lessons.of("lux", gid) == []                      # she wasn't there


def test_the_count_is_right_for_the_boats():
    states = [_played("battleship", f"m{i}", i + 1) for i in range(3)]
    edge = 0
    for s in states:
        for b in s["ships"][1]:
            rows, cols = {c[0] for c in b["cells"]}, {int(c[1:]) for c in b["cells"]}
            edge += rows in ({"A"}, {"J"}) or cols in ({1}, {10})
    n = sum(len(s["ships"][1]) for s in states)
    assert lessons.of("lumi", "battleship") == [f"In your last 3 sea battles Biscuit had {edge} of {n} ships lying along the edge of the board."]


def test_once_is_no_habit_and_a_brains_match_teaches_her_nothing():
    _played("battleship", "a", 1)
    assert lessons.of("lumi", "battleship") == []
    _played("battleship", "b", 2, mode="pro")
    _played("battleship", "c", 3, mode="assist")
    _played("battleship", "d", 4, status="stopped")
    assert lessons.of("lumi", "battleship") == []


def test_a_strange_old_record_is_let_go(capsys):
    for i in range(2):
        s = _played("trivia", f"m{i}", i + 1)
        s.pop("marks")
        m = store.match(f"m{i}")
        m["state"] = s
        store.save_match(m)
    assert lessons.of("lumi", "trivia") == []
    assert "no lessons from trivia" in capsys.readouterr().out


def test_the_lesson_is_there_when_she_decides(monkeypatch):
    import types
    from modules.gameroom import mind
    from tests.gameroom_kit import fresh as new
    g = core.game("liars_dice")
    s, _ = new(g, 2, 3)
    seat, asked = g.turn(s)[0], []
    monkeypatch.setattr(mind, "wake", lambda m: None)
    monkeypatch.setattr(mind, "ask", lambda messages, *a, **k: asked.append(messages[1]["content"]) or "MOVE: nonsense")
    m = types.SimpleNamespace(game=g, state=s, seats=[{"pid": p, "mode": "own", "name": p} for p in ("lumi", "lux")], names=lambda: ["Lumi", "Lux"],
                              view=lambda q: {**g.view(s, q), "names": ["Lumi", "Lux"]}, visible=lambda q: [], lines=[], plans={}, stats={}, facts={},
                              teams=[0, 1], coop=False, status="playing", lessons={"lumi": ["Counted for Lumi."], "lux": ["Counted for Lux."]})
    mind.decide(m, seat, lambda a: None, False, random.Random(1))
    assert ("Counted for Lumi." in asked[0]) == (seat == 0) and ("Counted for Lux." in asked[0]) == (seat == 1)
