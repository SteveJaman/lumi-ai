import json
import os
import random
import sys
import time

import pytest

from modules.gameroom.core import Illegal
from modules.gameroom.games import _chess_uci as uci
from modules.gameroom.games import chess
from modules.gameroom.games._chess_engine import MATE, START, Board, Search, book, perft
from modules.gameroom.games.chess import GAME as G
from tests.gameroom_kit import fresh, run


@pytest.fixture(autouse=True)
def no_stockfish(monkeypatch):
    """The tests are about Lumi's own engine, also on a PC that has Stockfish."""
    monkeypatch.setattr(uci, "command", lambda: None)


def go(s, *moves, now=0.0, **more):
    for m in moves:
        out = G.play(s, s["to"], {"type": "move", "move": m, **more}, random.Random(1), now)
    return out


def at(fen, clock=None):
    return chess.fresh(fen, clock)


@pytest.mark.parametrize("fen, depth, nodes", [
    (START, 4, 197281),
    ("r3k2r/p1ppqpb1/bn2pnp1/3PN3/1p2P3/2N2Q1p/PPPBBPPP/R3K2R w KQkq - 0 1", 3, 97862),
    ("8/2p5/3p4/KP5r/1R3p1k/8/4P1P1/8 w - - 0 1", 4, 43238),
    ("r3k2r/Pppp1ppp/1b3nbN/nP6/BBP1P3/q4N2/Pp1P2PP/R2Q1RK1 w kq - 0 1", 3, 9467),
    ("rnbq1k1r/pp1Pbppp/2p5/8/2B5/8/PPP1NnPP/RNBQK2R w KQ - 1 8", 3, 62379),
    ("r4rk1/1pp1qppp/p1np1n2/2b1p1B1/2B1P1b1/P1NP1N2/1PP1QPPP/R4RK1 w - - 0 10", 3, 89890)])
def test_the_published_move_counts(fen, depth, nodes):
    assert perft(Board(fen), depth) == nodes


def test_positions_and_moves_in_and_out():
    rng = random.Random(4)
    for _ in range(3):
        b = Board()
        while not b.outcome() and b.full < 45:
            assert Board(b.fen()).fen() == b.fen() and Board(b.fen())._place() == b._place()
            names = b.sans()
            assert len(names) == len(b.legal()) and all(b.find(x) == m == b.from_uci(b.uci(m)) for x, m in names.items())
            b.push(rng.choice(b.legal()))
            old = b.key, b.mid, b.end, b.ph
            b._sums()
            assert old == (b.key, b.mid, b.end, b.ph), "the running sums stay right"
    assert set(Board("4k3/8/8/8/8/8/4K3/R6R w - - 0 1").sans()) >= {"Rad1", "Rhd1"}
    assert set(Board("4k3/8/8/R7/8/8/4K3/R7 w - - 0 1").sans()) >= {"R1a3", "R5a3"}
    assert "Qa1b2" in Board("6k1/8/8/8/8/Q7/8/Q1Q1K3 w - - 0 1").sans()
    for bad in ("", "8/8/8/8 w - - 0 1", "8/8/8/8/8/8/8/8 w - - 0 1"):
        with pytest.raises(ValueError):
            Board(bad)


def test_castling_not_out_of_through_or_into_check():
    can = lambda fen: {x for x in Board(fen).sans() if x.startswith("O")}       # noqa: E731
    assert can("4k3/8/8/8/8/8/8/R3K2R w KQ - 0 1") == {"O-O", "O-O-O"}
    assert can("4k3/8/8/8/8/8/4r3/R3K2R w KQ - 0 1") == set()
    assert can("4kr2/8/8/8/8/8/8/R3K2R w KQ - 0 1") == {"O-O-O"}
    assert can("4k1r1/8/8/8/8/8/8/R3K2R w KQ - 0 1") == {"O-O-O"}
    assert can("1r2k3/8/8/8/8/8/8/R3K2R w KQ - 0 1") == {"O-O", "O-O-O"}, "only the rook passes b1"
    s = at("r3k2r/8/8/8/8/8/8/R3K2R w KQkq - 0 1")
    go(s, "h1h8")
    assert s["fen"].split()[2] == "Qq", "a rook that's gone can't castle"
    go(s, "e8d7", "a1a8", "d7c7")
    assert s["fen"].split()[2] == "Q" or s["fen"].split()[2] == "-"


def test_en_passant_only_at_once_and_never_into_check():
    s, _ = fresh(G)
    go(s, "e4", "a6", "e5", "d5")
    assert s["fen"].split()[3] == "d6" and "e5d6" in G.view(s, 0)["legal"]
    e = go(s, "exd6")[0]
    assert "en passant" in e["text"] and "on d5" in e["text"] and s["taken"][0] == ["P"]
    s, _ = fresh(G)
    go(s, "e4", "a6", "e5", "d5", "h3", "h6")
    with pytest.raises(Illegal):
        go(s, "exd6")
    assert "exd6" not in Board("8/8/8/KPp4r/8/8/8/6k1 w - c6 0 1").sans() and "bxc6" not in Board("8/8/8/KPp4r/8/8/8/6k1 w - c6 0 1").sans()


def test_a_pawn_becomes_any_piece():
    s = at("1n5k/P7/8/8/8/8/6K1/8 w - - 0 1")
    assert {m[4] for m in G.view(s, 0)["legal"] if m.startswith("a7b8")} == set("qrbn")
    go(s, "a7b8n")
    assert s["san"] == ["axb8=N"]
    assert G.heard("e8 knight", G.view(at("7k/4P3/8/8/8/8/8/K7 w - - 0 1"), 0), 0)["move"] == "e7e8n"


def test_mate_stalemate_and_dead_positions():
    s, _ = fresh(G)
    assert go(s, "f3", "e5", "g4", "Qh4#")[0]["big"] == 2
    assert G.over(s)["winners"] == [1] and G.over(s)["why"] == "checkmate" and G.turn(s) == []
    s = at("7k/8/6K1/8/8/8/8/5Q2 w - - 0 1")
    go(s, "Qf7")
    assert G.over(s) == {"winners": [], "why": "stalemate", "scores": {}}
    dead = lambda f: Board(f).dead()          # noqa: E731
    assert dead("4k3/8/8/8/8/8/8/4K3 w - - 0 1") and dead("4k3/8/8/8/8/8/8/4KN2 w - - 0 1") and dead("4kb2/8/8/8/8/8/8/2B1K3 w - - 0 1")
    assert not dead("2b1k3/8/8/8/8/8/8/2B1K3 w - - 0 1") and not dead("4k3/8/8/8/8/8/8/3NKN2 w - - 0 1") and not dead("4k3/8/8/8/8/8/P7/4K3 w - - 0 1")


def test_three_times_the_same_and_fifty_moves():
    s, _ = fresh(G)
    go(s, *["Nf3", "Nf6", "Ng1", "Ng8"] * 2)
    assert "three times" in G.over(s)["why"]
    s = at("4k3/8/8/8/8/8/8/R3K3 w Q - 0 1")
    go(s, "Ra2", "Kd8", "Ra1", "Ke8", "Ra2", "Kd8", "Ra1", "Ke8")
    assert G.over(s) is None, "with castling rights it was another position"
    s = at("4k3/8/8/8/8/8/8/R3K3 w - - 98 80")
    go(s, "Ra2", "Kd7")
    assert "fifty" in G.over(s)["why"]
    s = at("7k/8/5K2/8/8/8/8/R7 w - - 99 80")
    go(s, "Rh1")
    assert "fifty" in G.over(s)["why"]
    s = at("6k1/5ppp/8/8/8/8/8/R3K3 w - - 99 80")
    go(s, "Ra8")
    assert G.over(s)["why"] == "checkmate", "mate counts before the fifty moves"


def test_resigning_and_draws_by_agreement():
    s, _ = fresh(G)
    with pytest.raises(Illegal, match="offered"):
        G.play(s, 0, {"type": "accept"}, random.Random(1), 0.0)
    assert [e["kind"] for e in go(s, "e4", draw=True)] == ["move", "offer"]
    G.play(s, 1, {"type": "decline"}, random.Random(1), 0.0)
    assert s["offer"] is None and G.turn(s) == [1]
    go(s, "e5")
    with pytest.raises(Illegal, match="not long ago"):
        go(s, "Nf3", draw=True)
    go(s, "Nf3")
    go(s, "Nc6", draw=True)
    assert G.read("I accept the draw", G.view(s, 0), 0) == {"type": "accept"} == G.heard("I accept the draw", G.view(s, 0), 0)
    t = json.loads(json.dumps(s))
    go(t, "Bb5")
    assert t["offer"] is None, "making a move turns it down"
    G.play(s, 0, {"type": "accept"}, random.Random(1), 0.0)
    assert G.over(s)["winners"] == []
    G.play(t, 1, {"type": "resign"}, random.Random(1), 0.0)
    assert G.over(t)["winners"] == [0] and t["analysis"]


def test_the_clock():
    s, _ = fresh(G, opts={"clock": "3+2"})
    go(s, "e4", now=50.0)
    assert G.deadline(s) is None, "it starts when both have moved"
    go(s, "e5", now=60.0)
    assert G.deadline(s) == 240.0
    go(s, "Nf3", now=70.0)
    assert s["clock"]["left"] == [172.0, 180.0] and G.deadline(s) == 250.0
    assert "runs out" in G.expire(s, random.Random(1), 250.0)[0]["text"]
    assert G.over(s)["winners"] == [0] and G.deadline(s) is None
    s = at("4k3/7p/8/8/8/8/8/4KB2 b - - 0 1", (180, 2))
    go(s, "h6", "Ke2")
    G.expire(s, random.Random(1), 400.0)
    assert G.over(s)["winners"] == [0], "with a pawn in the king's way a bishop could still mate"
    s = at("3qk3/8/8/8/8/8/8/4KN2 b - - 0 1", (180, 2))
    go(s, "Qd7", "Ke2")
    G.expire(s, random.Random(1), 400.0)
    assert G.over(s)["winners"] == [] and "couldn't give mate" in G.over(s)["why"]


def test_nobody_sees_an_evaluation_before_the_end():
    s, _ = fresh(G, seed=2)
    n = 0
    while G.over(s) is None and n < 60:
        for seat in (0, 1, None):
            v = G.view(s, seat)
            assert not {"evals", "analysis"} & set(v) and "eval" not in json.dumps(v)
        s = json.loads(json.dumps(s))
        _, n = go(s, random.Random(n).choice(G.view(s, 0)["legal"])), n + 1
    if G.over(s) is None:
        G.play(s, s["to"], {"type": "resign"}, random.Random(1), 0.0)
    a = G.view(s, None)["analysis"]
    assert len(a["points"]) == len(s["moves"]) + 1 and all(abs(p) <= 1000 for p in a["points"])


def test_the_look_back_finds_the_blunder():
    s, _ = fresh(G)
    go(s, "e4", "e5", "Qh5", "Nc6", "Bc4", "Nf6", "Qxf7#")
    w = G.view(s, 0)["analysis"]["worst"]
    assert any(x["ply"] == 5 and x["seat"] == 1 and x["kind"] == "allowed" and x["better"] != "Nf6" for x in w)
    assert G.feats(s, 0) == ["Miniature"] and G.feats(s, 1) == []


def test_what_she_sees():
    s = at("r1bqk2r/ppp2ppp/2np1n2/2b1p1N1/2B1P3/3P4/PPP2PPP/RNBQ1RK1 b kq - 1 6")
    v = G.view(s, 1)
    text = G.brief(v, 1)
    assert "You are Black" in text and "pawn f7 by knight g5, bishop c4 (defended by king e8)" in text and "Bxf2+ takes a pawn" in text
    moves = text.split("All your legal moves:")[1]
    assert all(x in moves for x in Board(s["fen"]).sans()) and len(text) < 1900
    assert not any(x in Board(s["fen"]).sans() for x in G.how(v, 1).split("like ")[1].split(" or "))
    assert "give mate now with Qxf7#" in G.brief(G.view(at("r1bqkbnr/pppp1ppp/2n5/4p2Q/2B1P3/8/PPPP1PPP/RNB1K1NR b KQkq - 3 3"), 1), 1)
    assert G.hint(v, 1, random.Random(1)).count("(") == 3


def test_reading_what_she_wrote():
    v = G.view(at("r1bqk2r/ppp2ppp/2np1n2/2b1p1N1/2B1P3/3P4/PPP2PPP/RNBQ1RK1 b kq - 1 6"), 1)
    for text, m in (("O-O", "e8g8"), ("0-0", "e8g8"), ("castle kingside", "e8g8"), ("Bg4", "c8g4"), ("**Bg4!**", "c8g4"), ("I'll play knight to d4", "c6d4"), ("c6d4", "c6d4"), ("c6-d4", "c6d4"),
                    ("6... Nxe4 wins a pawn", "f6e4"), ("Bxf2+", "c5f2"), ("Bf2", "c5f2"), ("h6, to chase the knight", "h7h6")):
        assert G.read(text, v, 1) == {"type": "move", "move": m}, text
    assert G.read("Bg4 and I offer a draw", v, 1)["draw"] is True
    assert G.read("I resign", v, 1) == {"type": "resign"} and G.read("I won't resign: h6", v, 1)["move"] == "h7h6"
    with pytest.raises(Illegal, match="Your knight moves"):
        G.read("Nf3", v, 1)
    with pytest.raises(Illegal, match="could be"):
        G.read("Rd1", G.view(at("4k3/8/8/8/8/8/4K3/R6R w - - 0 1"), 0), 0)


def test_said_moves():
    v = G.view(fresh(G)[0], 0)
    for text, m in (("knight f3", "g1f3"), ("Night to F3.", "g1f3"), ("knight to f three", "g1f3"), ("knight two f3", "g1f3"), ("e4", "e2e4"), ("E four", "e2e4"), ("pawn to see for", "c2c4"),
                    ("I'll play e4", "e2e4"), ("e2 to e4", "e2e4"), ("move to d4 please", "d2d4"), ("nf3", "g1f3")):
        assert G.heard(text, v, 0) == {"type": "move", "move": m}, text
    assert G.heard("I resign", v, 0) == {"type": "resign"}
    for text in ("before we go", "I see", "be for", "one to four", "take a break", "my knight", "queen", "draw", "I give up on this level", "that knight is great", "e4 was a good move", "check", "ok", "see you at 5",
                 "a one", "the queen takes it easy", "castle rock", "I accept"):
        assert G.heard(text, v, 0) is None, text
    s = at("r3k3/8/8/3p4/4P3/2N5/8/R3K2R w KQ - 0 1")
    v = G.view(s, 0)
    assert G.heard("pawn takes d5", v, 0)["move"] == "e4d5" and G.heard("knight takes pawn", v, 0)["move"] == "c3d5" and G.heard("castle kingside", v, 0)["move"] == "e1g1"
    assert G.heard("rook takes a8", v, 0)["move"] == "a1a8" and G.heard("castle", v, 0)["move"] in ("O-O", "e1g1")
    with pytest.raises(Illegal, match="Your knight moves"):
        G.play(s, 0, G.heard("knight h8", v, 0), random.Random(1), 0.0)
    assert G.heard("rook a d1", v, 0)["move"] == "a1d1"


def test_false_claims():
    s, _ = fresh(G)
    go(s, "e4", "d5", "exd5", "Qxd5", "Nc3", "a6", "Nxd5")
    v = G.view(s, 0)
    assert not G.false_claim("i took your queen!", v, 0) and G.false_claim("i took your rook!", v, 0)
    assert G.false_claim("check!", v, 0) and G.false_claim("checkmate!", v, 0) and not G.false_claim("i'm up a queen", v, 0) and G.false_claim("i'm up a queen", v, 1)
    assert not G.false_claim("let me check something", v, 0) and not G.false_claim("check this out", v, 0) and not G.false_claim("soon it's checkmate", v, 0)
    go(s, "h6", "Nxc7+")
    assert not G.false_claim("check!", G.view(s, 0), 0) and G.false_claim("that's checkmate", G.view(s, 0), 0)
    v = G.view(at("6k1/5ppp/8/8/8/8/8/R3K3 w - - 0 1"), 0)
    assert not G.false_claim("checkmate!", v, 0), "said together with the move that does it"


def test_the_engine_sees_tactics_and_can_finish():
    for fen, best in (("2rr3k/pp3pp1/1nnqbN1p/3pN3/2pP4/2P3Q1/PPB4P/R4RK1 w - - 0 1", "Qg6"), ("r1bq2rk/pp3pbp/2p1p1pQ/7P/3P4/2PB1N2/PP3PPR/2KR4 w - - 0 1", "Qxh7+"),
                      ("rnbqkb1r/pppp1ppp/8/4P3/6n1/7P/PPPNPPP1/R1BQKBNR b KQkq - 0 1", "Ne3")):
        b = Board(fen)
        assert b.san(Search(b).best(20, depth=7)[0].move) == best
    b = Board("8/8/8/4k3/8/8/3QK3/8 w - - 0 1")
    while not b.outcome():
        b.push(Search(b).best(0.08)[0].move)
    assert b.outcome() == (0, "checkmate")
    assert Search(Board("6k1/5ppp/8/8/8/8/5PPP/3R2K1 w - - 0 1")).best(0.1)[0].score == MATE - 1
    assert len(set(book(Board()))) >= 4


def test_harder_is_stronger():
    for weak, strong, most, games in (("easy", "medium", 40, 3), ("medium", "hard", 26, 2)):
        won = 0.0
        for n in range(games):
            b, rng, side = Board(), random.Random(n), n % 2
            while not b.outcome() and b.full < most:
                b.push(G._pick(b, {"clock": None}, b.side, strong if b.side == side else weak, rng))
            r = b.outcome()
            p = b.points() * (-1 if side else 1)
            won += (0.5 if r[0] is None else float(r[0] == side)) if r else 0.5 + 0.5 * (p > 2) - 0.5 * (p < -2)
        assert won > games / 2, (weak, strong, won)


def test_a_hurried_computer_moves_fast():
    s = at("r1bqk2r/ppp2ppp/2np1n2/2b1p1N1/2B1P3/3P4/PPP2PPP/RNBQ1RK1 b kq - 1 6", (180, 2))
    s["clock"]["left"][1] = 2.0
    t = time.perf_counter()
    G.bot(G.view(s, 1), 1, "hard", random.Random(1))
    assert time.perf_counter() - t < 0.5


FAKE = '''
import sys, time
mode, n = sys.argv[1], 1
for line in sys.stdin:
    w = line.split()
    if w[0] == "uci":
        print("id name Fake"); print("uciok", flush=True)
    elif w[0] == "isready": print("readyok", flush=True)
    elif w[:3] == ["setoption", "name", "MultiPV"]: n = int(w[-1])
    elif w[0] == "position": last = w[-1]
    elif w[0] == "go":
        if mode == "hang": time.sleep(60)
        if mode == "die": sys.exit(1)
        for i, m in enumerate(["d2d4", "e2e4", "a2a3"][:n]):
            print(f"info depth 9 multipv {i + 1} score " + ("mate 2" if mode == "mate" and not i else f"cp {30 - i * 10}") + f" nodes 5 pv {m} e7e5")
        print("bestmove d2d4", flush=True)
    elif w[0] == "quit": break
'''


def test_your_own_stockfish(monkeypatch, tmp_path):
    assert G.levels == ("easy", "medium", "hard")
    path = tmp_path / "fake.py"
    path.write_text(FAKE)
    mode, started = ["ok"], []
    monkeypatch.setattr(uci, "command", lambda: [sys.executable, str(path), mode[0]])
    real = uci.subprocess.Popen
    monkeypatch.setattr(uci.subprocess, "Popen", lambda *a, **k: started.append(real(*a, **k)) or started[-1])
    assert G.levels[-1] == "master" and "Stockfish" in G.assist
    from modules.gameroom import room
    assert room.Room().seat({"who": "bot", "level": "master"}, None, [], G)["name"] == "Stockfish"
    s, _ = fresh(G)
    v = G.view(s, 0)
    monkeypatch.setattr(chess, "book", lambda b: [])
    assert G.bot(v, 0, "master", random.Random(1)) == {"type": "move", "move": "d2d4"}
    assert G.hint(v, 0, random.Random(1)).startswith("d4 (+0.3), e4 (+0.2), a3 (+0.1)")
    mode[0] = "mate"
    assert "d4 (mate in 2)" in G.hint(v, 0, random.Random(1))
    mode[0] = "die"
    assert G.bot(v, 0, "master", random.Random(1))["move"] in v["legal"], "its own engine takes over"
    mode[0] = "hang"
    t = time.monotonic()
    with pytest.raises(uci.Trouble):
        with uci.Uci(1.0) as e:
            e.best(START, [], 0.01)
    assert time.monotonic() - t < 4
    mode[0] = "ok"
    go(s, "a4", "e5")
    G.play(s, 0, {"type": "resign"}, random.Random(1), 0.0)
    assert s["analysis"]["by"] == "Stockfish"
    assert started and all(p.poll() is not None for p in started), "none of them is left running"


def test_where_stockfish_is_looked_for(monkeypatch, tmp_path):
    monkeypatch.undo()
    monkeypatch.setenv("PATH", "")
    monkeypatch.setenv("LUMI_STOCKFISH", str(tmp_path / "nothing"))
    assert uci.command() is None
    exe = tmp_path / "engine"
    exe.write_text("")
    monkeypatch.setenv("LUMI_STOCKFISH", str(exe))
    assert uci.command() == [os.path.abspath(str(exe))]


def test_a_match_saved_halfway_goes_on():
    s, _ = fresh(G, seed=3, opts={"clock": "5+3"})
    s, events = run(G, s, seed=3, level="easy")
    assert G.over(s) and len(s["san"]) == len(s["moves"]) and events
