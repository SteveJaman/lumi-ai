"""Ultimate Tic-Tac-Toe: nine small boards in one big one. Where you play decides which board they must play in.

A small board that's won or full is closed; being sent to a closed one means playing anywhere open. Three small boards in a
row win. If nobody can get three in a row, whoever has more small boards wins; the same number is a draw.
Boards and cells are numbered 1-9 for people, left to right and top to bottom, and 0-8 in the state.
"""

from __future__ import annotations

import math
import random
import re
import time
from typing import Any, Dict, List, Optional

from modules.gameroom import core
from modules.gameroom.core import Game, Illegal, event, number_in, whole
from modules.gameroom.games import _ultimate_fast as fast

LINES = ((0, 1, 2), (3, 4, 5), (6, 7, 8), (0, 3, 6), (1, 4, 7), (2, 5, 8), (0, 4, 8), (2, 4, 6))
WHERE = ("top left", "top middle", "top right", "middle left", "center", "middle right", "bottom left", "bottom middle", "bottom right")
MARK = "XO"


def won(cells: List[Any], who: Any) -> bool:
    return any(all(cells[i] == who for i in line) for line in LINES)


def open_moves(s: Dict[str, Any]) -> List[tuple]:
    boards = [s["next"]] if s["next"] is not None else range(9)
    return [(b, c) for b in boards if s["big"][b] is None for c in range(9) if s["cells"][b][c] is None]


def put(s: Dict[str, Any], b: int, c: int) -> None:
    """The move itself, on the bare position; also used by the computer opponent when it looks ahead."""
    who = s["to"]
    cells = s["cells"][b]
    cells[c] = who
    if won(cells, who):
        s["big"][b] = who
        if won(s["big"], who):
            s["won"] = who
    elif None not in cells:
        s["big"][b] = "full"
    if s["won"] is None and None not in s["big"]:
        a, z = s["big"].count(0), s["big"].count(1)
        s["won"] = "draw" if a == z else 0 if a > z else 1
        s["count"] = True
    s["next"] = c if s["big"][c] is None else None
    s["to"] = 1 - who


class Ultimate(Game):
    id = "ultimate"
    keeps_plan = False
    name = "Ultimate Tic-Tac-Toe"
    blurb = "Nine boards at once: your square decides where they must play next."
    category = "Strategy"
    rules = ("Nine small tic-tac-toe boards make one big one. The square you pick in a small board is the small board the other player must play in next. "
             "If that board is won or full, they may play in any open one. Win a small board with three in a row; win the match with three small boards in a row. "
             "If the big board fills up without that, more small boards wins.")
    assist = "a search engine for this game"
    spoken = "board five, square one"

    def setup(self, seats, opts, teams, rng):
        fast.ready()                                       # compiled on the side, for a sister's first move
        return {"cells": [[None] * 9 for _ in range(9)], "big": [None] * 9, "next": None, "to": 0, "won": None, "last": None, "moves": 0}

    def turn(self, s):
        return [] if s["won"] is not None else [s["to"]]

    def legal(self, s, seat):
        return [{"board": b, "cell": c} for b, c in open_moves(s)] if seat in self.turn(s) else []

    def play(self, s, seat, action, rng, now):
        b, c = whole(action.get("board"), 0, 8, "board"), whole(action.get("cell"), 0, 8, "square")
        if s["next"] is not None and b != s["next"]:
            raise Illegal(f"You have to play in board {s['next'] + 1} ({WHERE[s['next']]}).")
        if s["big"][b] is not None:
            raise Illegal(f"Board {b + 1} is closed.")
        if s["cells"][b][c] is not None:
            raise Illegal(f"Square {c + 1} of board {b + 1} is taken.")
        put(s, b, c)
        s["last"], s["moves"] = [b, c], s["moves"] + 1
        text = f"{{{seat}}} plays board {b + 1}, square {c + 1}"
        if s["won"] in (0, 1):
            return [event("win", text + (" and has more small boards." if s.get("count") else " and has three boards in a row!"), seat, 2)]
        if s["big"][b] == seat:
            mine = s["big"].count(seat)
            return [event("board", text + f" and wins the {WHERE[b]} board.", seat, 2 if mine > 1 else 1)]
        free = s["next"] is None and s["won"] is None
        return [event("move", text + (f", which lets {{{1 - seat}}} play anywhere." if free else "."), seat, 1 if free and s["moves"] > 8 else 0)]

    def over(self, s):
        if s["won"] is None:
            return None
        if s["won"] == "draw":
            return {"winners": [], "why": "the same number of small boards", "scores": {}}
        return {"winners": [s["won"]], "why": "more small boards" if s.get("count") else "three small boards in a row", "scores": {}}

    def view(self, s, seat):
        return {k: s[k] for k in ("cells", "big", "next", "to", "won", "last", "moves")}

    # ---- a sister's turn ----
    def brief(self, view, seat):
        me, foe = seat, 1 - seat
        sign = {None: ".", me: "X", foe: "O", "full": "#"}
        row = lambda cells, r: "".join(sign[x] for x in cells[r * 3:r * 3 + 3])       # noqa: E731
        boards = [view["next"]] if view["next"] is not None else [b for b in range(9) if view["big"][b] is None]
        out = ["You are X, they are O. Big board (# = drawn): " + " / ".join(row(view["big"], r) for r in range(3)) + "."]

        def threats(cells, who):
            return [i for i in range(9) if cells[i] is None and won([who if j == i else x for j, x in enumerate(cells)], who)]
        for b in range(9):
            if view["big"][b] is None and (b in boards or any(x is not None for x in view["cells"][b])):
                cells = view["cells"][b]
                bits = [f"you'd win it with {', '.join(str(i + 1) for i in threats(cells, me))}" if threats(cells, me) else "",
                        f"they'd win it with {', '.join(str(i + 1) for i in threats(cells, foe))}" if threats(cells, foe) else ""]
                bits = "; ".join(x for x in bits if x)
                out.append(f"Board {b + 1}: {' / '.join(row(cells, r) for r in range(3))}" + (f" ({bits})" if bits else ""))
        if view["next"] is None:
            out.append(f"You may play in any open board: {', '.join(str(b + 1) for b in boards)}.")
        else:
            free = [str(i + 1) for i in range(9) if view["cells"][view["next"]][i] is None]
            shut = [x for x in free if view["big"][int(x) - 1] is not None or int(x) - 1 == view["next"] and len(free) == 1]
            out.append(f"You must play in board {view['next'] + 1}. Free squares there: {', '.join(free)}. The square you pick is the board they play in next"
                       + (f" ({', '.join(shut)} would let them play anywhere)." if shut else "."))
        out.append("Squares and boards are numbered 1 2 3 / 4 5 6 / 7 8 9.")
        return "\n".join(out)

    def how(self, view, seat):
        if view["next"] is None:
            return "board number and square number, like 7 2"
        free = [str(i + 1) for i in range(9) if view["cells"][view["next"]][i] is None]
        return f"{view['next'] + 1} and then one of the free squares {', '.join(free)}: like {view['next'] + 1} {free[-1]}"

    def read(self, text, view, seat):
        n = [int(x) for x in re.findall(r"(?<!\d)[1-9](?!\d)", text)]
        if len(n) == 1 and view["next"] is not None:
            n = [view["next"] + 1] + n
        if len(n) < 2:
            raise Illegal("Give a board number and a square number, like 7 2.")
        return {"board": n[0] - 1, "cell": n[1] - 1}

    def heard(self, text, view, seat):
        m = re.fullmatch(r"\W*(?:(?:i(?:'ll)? )?(?:play|take|put it in|go|go for) )?(?:board )?(\w+)\W+(?:(?:square|cell|spot|position) )?(\w+)\W*", text.lower())
        if m and (a := number_in(m.group(1))) and (b := number_in(m.group(2))) and a < 10 and b < 10 and (m.group(1).isdigit() or "board" in text.lower()):
            return {"board": a - 1, "cell": b - 1}
        m = re.fullmatch(r"\W*(?:square|cell|spot) (\w+)\W*", text.lower())
        if m and view["next"] is not None and (a := number_in(m.group(1))) and a < 10:
            return {"board": view["next"], "cell": a - 1}
        return None

    # ---- computer opponent: Monte Carlo tree search on the open position ----
    THINK = {"easy": 0.02, "medium": 0.25, "hard": 1.6, "pro": 3.0}

    def search(self, view, seconds: float, rng: random.Random) -> List[tuple]:
        """[(share of wins for the player to move, tries, board, cell)], best first."""
        root = {"cells": [list(x) for x in view["cells"]], "big": list(view["big"]), "next": view["next"], "to": view["to"], "won": view["won"]}
        me, tree, until = root["to"], {}, time.perf_counter() + seconds * core.THINK

        def copy(s):
            return {"cells": [list(x) for x in s["cells"]], "big": list(s["big"]), "next": s["next"], "to": s["to"], "won": s["won"]}
        tries = 0
        while tries < 40 or time.perf_counter() < until:
            tries += 1
            s, path, key = copy(root), [], ()
            while s["won"] is None:
                kids = tree.get(key)
                if kids is None:
                    kids = tree[key] = {m: [0, 0.0] for m in open_moves(s)}
                new = [m for m, x in kids.items() if x[0] == 0]
                if new:
                    m = rng.choice(new)
                else:
                    total = math.log(sum(x[0] for x in kids.values()))
                    m = max(kids, key=lambda k: kids[k][1] / kids[k][0] + 0.9 * math.sqrt(total / kids[k][0]))
                path.append((kids[m], s["to"]))
                put(s, *m)
                key += (m,)
                if new:
                    break
            while s["won"] is None:                       # play it out: win a board when it's there, else anything
                ms = open_moves(s)
                pick = next((m for m in rng.sample(ms, min(4, len(ms))) if won([s["to"] if i == m[1] else x for i, x in enumerate(s["cells"][m[0]])], s["to"])), None)
                put(s, *(pick or rng.choice(ms)))
            for node, who in path:
                node[0] += 1
                node[1] += 0.5 if s["won"] == "draw" else float(s["won"] == who)
        return sorted(((x[1] / x[0], x[0], *m) for m, x in tree[()].items() if x[0]), key=lambda x: (-x[1], -x[0])) if me is not None else []

    def bot(self, view, seat, level, rng):
        if level == "easy" and rng.random() < 0.35:
            b, c = rng.choice(open_moves(view))
        else:
            _, _, b, c = self.search(view, self.THINK[level], rng)[0]
        return {"board": b, "cell": c}

    def pro(self, view, seat, rng):
        got = fast.best(view, 2.0 * core.THINK, rng.getrandbits(40))
        if got is None:                                    # still being compiled, or no Numba here
            return self.bot(view, seat, "pro", rng)
        return {"board": got[0][0][2], "cell": got[0][0][3]}

    def hint(self, view, seat, rng):
        return "; ".join(f"{b + 1} {c + 1} wins {round(100 * p)}% of its tries" for p, _, b, c in self.search(view, 1.2, rng)[:3]) + "."

    def feats(self, s, seat):
        return ["Shut out"] if s["won"] == seat and s["big"].count(1 - seat) == 0 else []

    def false_claim(self, line, view, seat):
        m = re.search(r"\bi (?:have|got|own|won|'ve got) (\w+) boards?\b", line)
        n = number_in(m.group(1)) if m else None
        return n is not None and seat is not None and n != view["big"].count(seat)


GAME = Ultimate()
