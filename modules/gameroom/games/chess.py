"""Chess, with every rule, a clock if you like, and a look back at the biggest mistakes when it's over.

The rules and the computer opponent are Lumi's own (_chess_engine.py). If you have Stockfish yourself (_chess_uci.py), there's one
more level, "master", and the hints and the look back come from it.
"""

from __future__ import annotations

import functools
import random
import re
from typing import Any, Dict, List, Optional, Tuple

from modules.gameroom import core
from modules.gameroom.core import Game, Illegal, Option, event
from modules.gameroom.games import _chess_uci as uci
from modules.gameroom.games._chess_engine import (FILES, LETTER, MATE, NAME, START, SURE, WORTH, Board, Search, Undone, attackers, book, sq_name)

SIDE = ("White", "Black")
CLOCKS = {"none": None, "3+2": (180, 2), "5+3": (300, 3), "10+5": (600, 5), "15+10": (900, 10)}
OFFER_REST = 20                                   # half-moves before the same player may offer a draw again


def board(v: Dict[str, Any]) -> Board:
    """The board of a state or a view, with the positions it went through."""
    b = Board(v["start"])
    for m in v["moves"]:
        b.push(_number(m))
    return b


def _number(m: str) -> int:
    n = FILES.index(m[0]) + 8 * int(m[1]) - 8 | (FILES.index(m[2]) + 8 * int(m[3]) - 8) << 6
    return n | (" .nbrq".index(m[4]) << 12 if len(m) > 4 else 0)


def fresh(fen: str = START, clock: Optional[Tuple[int, int]] = None) -> Dict[str, Any]:
    return {"start": fen, "fen": fen, "moves": [], "san": [], "taken": [[], []], "to": Board(fen).side, "offer": None, "asked": [-99, -99], "won": None,
            "clock": {"left": [clock[0], clock[0]], "add": clock[1], "since": None} if clock else None, "evals": [list(_glance(fen, core.THINK))], "analysis": None}


# ---- the look back ----
@functools.lru_cache(maxsize=1024)
def _glance(fen: str, think: float) -> Tuple[int, str]:
    """A quick opinion on a position: (score for White, best move). Kept in the state, shown to nobody until the match is over."""
    b = Board(fen)
    got = Search(b).best(0.04 * think, depth=5)
    if not got:
        return (0 if not b.in_check() else MATE if b.side else -MATE), ""
    return (-got[0].score if b.side else got[0].score), b.uci(got[0].move)


def _opinion(b: Board, seconds: float, lines: int = 1) -> List[list]:
    return [[-x.score if b.side else x.score, b.uci(x.move)] for x in Search(b).best(seconds, lines=lines)]


def _loss(evals, i: int, side: int) -> int:
    """What move i cost the side that made it, in hundredths of a pawn. Past nine pawns more or less makes no difference."""
    a, z = (max(-900, min(900, -x[0] if side else x[0])) for x in (evals[i], evals[i + 1]))
    return max(0, a - z)


@functools.lru_cache(maxsize=8)
def look_back(start: str, moves: Tuple[str, ...], quick: Tuple[Tuple[int, str], ...], final: Optional[int], think: float) -> Dict[str, Any]:
    """The whole game with an engine: the graph, and each side's biggest mistakes with the better move. Takes a second or so.
    final: the score of a last position that ended the game by itself, else None."""
    boards = [Board(start)]
    for m in moves:
        boards.append(boards[-1].after(_number(m)))
    evals, by, n = [list(x) for x in quick], "Lumi's own engine", len(moves)
    if final is not None:
        evals[-1] = [final, ""]
    try:
        if uci.command():
            each = min(0.05, 1.6 / (n + 1)) * think
            with uci.Uci(8.0) as e:
                for i, b in enumerate(boards):
                    got = e.best(start, moves[:i], each) if i < n or final is None else []
                    if got:
                        evals[i] = [-got[0][0] if b.side else got[0][0], got[0][1]]
            by = "Stockfish"
    except uci.Trouble:
        evals = [list(x) for x in quick[:-1]] + [evals[-1]]
    if by != "Stockfish":                         # look again, longer, where the quick opinions say something went wrong
        tries = 6
        for i in range(n - 1, -1, -1):            # a forced mate that was carried out was there before too
            sign = -1 if boards[i].side else 1
            if evals[i + 1][0] * sign > SURE and evals[i][0] * sign < SURE:
                evals[i] = [evals[i + 1][0] - sign, moves[i]]
            elif evals[i + 1][0] * sign < -SURE and evals[i][0] * sign > -SURE and tries:
                tries -= 1
                evals[i] = (_opinion(boards[i], 0.12 * think) or [evals[i]])[0]
        doubt = sorted(range(n), key=lambda i: -_loss(evals, i, boards[i].side))[:8]
        for i in [i for i in doubt if _loss(evals, i, boards[i].side) >= 60]:
            sign = -1 if boards[i].side else 1
            if abs(evals[i + 1][0]) < SURE and (i + 1 < n or final is None):
                evals[i + 1] = _opinion(boards[i + 1], 0.06 * think)[0]
            seen = _opinion(boards[i], 0.09 * think, 2)
            if abs(evals[i][0]) < SURE:
                evals[i] = seen[0]
            if len(seen) > 1 and seen[0][1] == moves[i] and (seen[1][0] - evals[i + 1][0]) * sign >= 100:
                evals[i] = seen[1]                # what looked best turned out badly: the next best is the better move
    side = [b.side for b in boards]
    loss = [0 if moves[i] == evals[i][1] else _loss(evals, i, side[i]) for i in range(n)]
    worst = []
    for c in (0, 1):
        for i in sorted((i for i in range(n) if side[i] == c and loss[i] >= 100), key=lambda i: -loss[i])[:3]:
            before, after = (-e[0] if c else e[0] for e in (evals[i], evals[i + 1]))
            try:
                better = boards[i].san(boards[i].from_uci(evals[i][1]))
            except Undone:
                continue
            worst.append({"ply": i, "seat": c, "loss": loss[i], "better": better, "move": evals[i][1],
                          "kind": "missed" if before > SURE else "allowed" if after < -SURE else "blunder" if loss[i] >= 300 else "mistake"})
    each = [[loss[i] for i in range(n) if side[i] == c] for c in (0, 1)]
    each = [[y if y >= 30 else 0 for y in x] for x in each]                   # less than that is only the engine changing its mind
    return {"by": by, "points": [max(-1000, min(1000, e[0])) for e in evals], "worst": sorted(worst, key=lambda x: x["ply"]),
            "average": [round(sum(x) / len(x)) if x else 0 for x in each], "slips": [sum(y >= 100 for y in x) for x in each]}


# ---- words for squares and pieces, the way speech recognition writes them ----
_PIECE = {"pawn": 1, "pawns": 1, "pond": 1, "knight": 2, "night": 2, "nite": 2, "horse": 2, "bishop": 3, "bishops": 3, "rook": 4, "rock": 4, "brook": 4, "ruck": 4, "queen": 5, "king": 6}
_FILE = {"alpha": "a", "ay": "a", "bravo": "b", "bee": "b", "be": "b", "charlie": "c", "see": "c", "sea": "c", "delta": "d", "dee": "d", "echo": "e", "eff": "f", "foxtrot": "f",
         "golf": "g", "gee": "g", "hotel": "h", "aitch": "h", "age": "h", **{f: f for f in FILES}}
_RANK = {"one": "1", "won": "1", "two": "2", "to": "2", "too": "2", "three": "3", "tree": "3", "free": "3", "four": "4", "for": "4", "five": "5", "six": "6", "seven": "7",
         "eight": "8", "ate": "8", **{str(i): str(i) for i in range(1, 9)}}
_TAKES = {"takes", "take", "captures", "capture", "x", "taking", "by"}


def _square(w: List[str], i: int, loose: bool) -> Tuple[Optional[str], int]:
    """(square, words used) at word i. loose: a piece was named, so "see for" may well be c4."""
    if i < len(w) and re.fullmatch(r"[a-h][1-8]", w[i]):
        return w[i], 1
    if i + 1 < len(w) and w[i + 1] in _RANK and w[i] in _FILE and (loose or w[i] in FILES[1:] and w[i + 1] not in ("to", "too", "for", "won", "ate", "free", "tree")):
        return _FILE[w[i]] + _RANK[w[i + 1]], 2
    return None, 0


def _said(text: str) -> Optional[Dict[str, Any]]:
    """What a spoken or typed move names, or None when the words aren't only a move."""
    text = re.sub(r"[^a-z0-9 ]", " ", text.lower().replace("en passant", "").replace("0-0-0", "castle queenside").replace("0-0", "castle kingside")
                  .replace("o-o-o", "castle queenside").replace("o-o", "castle kingside").replace("=", " equals "))
    w = re.sub(r"^\s*(?:(?:okay|ok|um|uh|so|well|alright|then) )*(?:(?:i(?: ll| will)?|my) )?(?:(?:play|move|go|going|choose|pick) )?(?:(?:is|with|to) )?(?:(?:my|the) )?", "", text).split()
    while w and w[-1] in ("please", "check", "checkmate", "mate", "then", "now"):
        w.pop()
    if not w:
        return None
    if w[0] in ("castle", "castles", "castling"):
        rest = " ".join(x for x in w[1:] if x not in ("on", "the", "to"))
        side = {"": "", "kingside": "K", "king side": "K", "king s side": "K", "short": "K", "queenside": "Q", "queen side": "Q", "queen s side": "Q", "long": "Q"}.get(rest)
        return None if side is None else {"castle": side}
    if " ".join(w) in ("short castle", "long castle"):
        return {"castle": "K" if w[0] == "short" else "Q"}
    out: Dict[str, Any] = {"kind": None, "from": None, "file": None, "rank": None, "takes": False, "victim": None, "to": None, "become": None}
    i = 0
    if w[0] in _PIECE:
        out["kind"], i = _PIECE[w[0]], 1
    elif re.fullmatch(r"[nbrqk][a-h]?[1-8]?x?[a-h][1-8]", w[0]) and len(w) == 1:
        return {"san": w[0]}
    loose = out["kind"] is not None
    skip = ("to", "on", "from", "at", "the", "in", "pawn")
    squares: List[str] = []
    while i < len(w):
        q, n = _square(w, i, loose)
        if q is None and w[i] == "two" and i + 1 < len(w):       # "knight two f3" for "knight to f3"
            q2, n2 = _square(w, i + 1, loose)
            if q2:
                q, n = q2, n2 + 1
        if q:
            squares.append(q)
            i += n
        elif w[i] in _TAKES and not out["takes"]:
            out["takes"], i = True, i + 1
            j = i + 1 if i < len(w) and w[i] in ("the", "your", "his", "her", "their", "that") else i
            if j < len(w) and w[j] in _PIECE:
                out["victim"], i = _PIECE[w[j]], j + 1
        elif w[i] in ("equals", "promote", "promotes", "promoting", "becomes", "becoming", "makes") and squares:
            i += 1
            while i < len(w) and w[i] in ("to", "a", "into"):
                i += 1
            if i != len(w) - 1 or _PIECE.get(w[i]) not in (2, 3, 4, 5):
                return None
            out["become"], i = _PIECE[w[i]], i + 1
        elif squares and i == len(w) - 1 and _PIECE.get(w[i]) in (2, 3, 4, 5) and squares[-1][1] in "18":
            out["become"], i = _PIECE[w[i]], i + 1
        elif loose and w[i] in skip:
            i += 1
        elif not loose and w[i] == "to" and len(squares) == 1:
            i += 1
        elif not squares and w[i] in FILES and (loose or i == 0 and i + 1 < len(w) and w[i + 1] in _TAKES) and out["file"] is None:
            out["file"], i = w[i], i + 1
        elif not squares and loose and w[i] in _RANK and out["rank"] is None:
            out["rank"], i = _RANK[w[i]], i + 1
        else:
            return None
    if len(squares) > 2 or not squares and not (out["takes"] and out["victim"] and loose):
        return None
    out["to"] = squares[-1] if squares else None
    out["from"] = squares[0] if len(squares) == 2 else None
    return out


class Chess(Game):
    id = "chess"
    name = "Chess"
    blurb = "The classic, with every rule, a clock if you like and a look back at the turning points."
    category = "Strategy"
    rules = ("White moves first. Attack the enemy king so that it can't get away: that's checkmate, and it wins. A king may never be left in check. "
             "Castling moves the king two squares towards a rook if neither has moved, nothing is between them, and the king isn't in, through or into check. "
             "A pawn that just went two squares can be taken en passant by a pawn beside it. A pawn on the last row becomes a queen, rook, bishop or knight. "
             "It's a draw by stalemate (no legal move, not in check), when the same position comes up three times, after fifty moves each without a capture or pawn move, "
             "when neither side has enough pieces left, or when both agree. A draw is offered together with a move. On the clock, running out loses, unless the other side could never give mate.")
    options = (Option("clock", "Clock", (("none", "No clock"), ("3+2", "3 minutes, 2 seconds a move"), ("5+3", "5 minutes, 3 seconds a move"),
                                         ("10+5", "10 minutes, 5 seconds a move"), ("15+10", "15 minutes, 10 seconds a move")), "none"),)
    spoken = "knight f3"

    @property
    def levels(self):
        if uci.command() is None:
            return ("easy", "medium", "hard")
        from modules.gameroom import room
        room.BOTS.setdefault("master", "Stockfish")          # the name it plays under
        return ("easy", "medium", "hard", "master")

    @property
    def assist(self):
        return "your Stockfish" if uci.command() else "the built-in chess engine"

    # ---- rules ----
    def setup(self, seats, opts, teams, rng):
        return fresh(clock=CLOCKS[opts.get("clock", "none")])

    def turn(self, s):
        return [] if s["won"] is not None else [s["to"]]

    def legal(self, s, seat):
        """The moves. Giving up or taking a draw isn't in here: a move drawn at random for somebody must never be one of those."""
        if seat not in self.turn(s):
            return []
        b = board(s)
        return [{"type": "move", "move": b.uci(m)} for m in b.legal()]

    def play(self, s, seat, action, rng, now):
        what = action.get("type")
        if what == "resign":
            self._end(s, [1 - seat], "resignation")
            return [event("resign", f"{{{seat}}} resigns.", seat, 2)]
        if what in ("accept", "decline"):
            if s["offer"] != 1 - seat:
                raise Illegal("Nobody has offered you a draw.")
            if what == "accept":
                self._end(s, [], "both agreed")
                return [event("draw", f"{{{seat}}} accepts the draw.", seat, 2)]
            s["offer"] = None
            return [event("decline", f"{{{seat}}} turns the draw down.", seat)]
        if what != "move" or not isinstance(action.get("move"), str) or len(action["move"]) > 12 or not isinstance(action.get("draw", False), bool):
            raise Illegal("Give a move, like e2e4 or Nf3.")
        if action.get("draw") and len(s["moves"]) - s["asked"][seat] < OFFER_REST:
            raise Illegal("You offered a draw not long ago. Play on for a while first.")
        b = board(s)
        try:
            m = b.find(action["move"])
        except Undone as e:
            raise Illegal(str(e)) from e
        return self._move(s, seat, b, m, bool(action.get("draw")), now)

    def _move(self, s, seat, b: Board, m: int, draw: bool, now: float):
        f, to = m & 63, m >> 6 & 63
        san, kind, become = b.san(m), b.bd[f] & 7, m >> 12 & 7
        victim = b.bd[to] & 7 or (1 if kind == 1 and to == b.ep else 0)
        passing = bool(victim and not b.bd[to])
        nb = b.after(m)
        check = nb.in_check()
        back = [x for x in nb.legal() if x >> 6 & 63 == to]
        s["moves"].append(b.uci(m))
        s["san"].append(san)
        s["fen"], s["to"] = nb.fen(), nb.side
        if victim:
            s["taken"][seat].append(LETTER[victim])
        s["offer"] = seat if draw else None
        if draw:
            s["asked"][seat] = len(s["moves"]) - 1
        c = s["clock"]
        if c:                                     # it starts once both have made a move
            if c["since"] is not None:
                c["left"][seat] = max(0.0, c["left"][seat] - max(0.0, now - c["since"])) + c["add"]
            c["since"] = now if len(s["moves"]) >= 2 else None
        # ---- what to tell ----
        won = WORTH[victim] - (WORTH[become or kind] if back and (victim or become) else 0) + (WORTH[become] - 1 if become else 0)
        if san.startswith("O-O"):
            text = f"{{{seat}}} castles {'queenside' if san.startswith('O-O-O') else 'kingside'}"
        elif victim:
            text = f"{{{seat}}} takes the {NAME[victim]} on {sq_name(to - 8 if passing and not seat else to + 8 if passing else to)} with the {NAME[kind]}{' en passant' if passing else ''} ({san})"
        else:
            text = f"{{{seat}}} moves the {NAME[kind]} to {sq_name(to)} ({san})"
        if become:
            text += f" and gets a {NAME[become]}"
        end = nb.outcome()
        big = 2 if won >= 4 else 1 if won >= 2 or victim > 1 or check or draw else 0
        data = {"move": b.uci(m), "san": san, "check": check, "takes": LETTER[victim] if victim else ""}
        if end:
            s["evals"].append([0 if end[0] is None else MATE if end[0] == 0 else -MATE, ""])
            self._end(s, [] if end[0] is None else [end[0]], end[1], final=s["evals"][-1][0])
            return [event("mate" if end[0] is not None else "draw", text + (": checkmate!" if end[0] is not None else "."), seat, 2, **data)]
        s["evals"].append(list(_glance(s["fen"], core.THINK)))
        out = [event("take" if victim else "move", text + (", check." if check else "."), seat, big, **data)]
        if draw:
            out.append(event("offer", f"{{{seat}}} offers a draw.", seat, 1))
        return out

    def _end(self, s, winners: List[int], why: str, final: Optional[int] = None) -> None:
        s["won"] = {"winners": winners, "why": why}
        s["offer"] = None
        if s["moves"]:
            s["analysis"] = look_back(s["start"], tuple(s["moves"]), tuple((int(a), z) for a, z in s["evals"]), final, core.THINK)

    def over(self, s):
        return None if s["won"] is None else {**s["won"], "scores": {}}

    def deadline(self, s):
        c = s["clock"]
        return c["since"] + c["left"][s["to"]] if c and c["since"] is not None and s["won"] is None else None

    def expire(self, s, rng, now):
        late = s["to"]
        s["clock"]["left"][late] = 0
        s["clock"]["since"] = None
        if Board(s["fen"]).can_mate(1 - late):
            self._end(s, [1 - late], "time ran out")
            return [event("flag", f"{{{late}}} runs out of time.", late, 2)]
        self._end(s, [], "time ran out, but the other side couldn't give mate")
        return [event("flag", f"{{{late}}} runs out of time, but {{{1 - late}}} has too little left to give mate.", late, 2)]

    def view(self, s, seat):
        b = Board(s["fen"])
        n, done = len(s["moves"]), s["won"] is not None
        out = {k: s[k] for k in ("start", "fen", "moves", "san", "taken", "to", "offer", "won")}
        out.update(check=b.in_check(), points=b.points(), legal=[] if done else [b.uci(m) for m in b.legal()],
                   may_offer=[n - x >= OFFER_REST for x in s["asked"]], clock={"left": s["clock"]["left"], "add": s["clock"]["add"], "on": s["clock"]["since"] is not None} if s["clock"] else None)
        if done:
            out["analysis"] = s["analysis"]
        return out

    # ---- a sister's turn ----
    def brief(self, view, seat):
        b, me, foe = board(view), seat, 1 - seat
        mine = b.side == me
        out = [f"You are {SIDE[me]}. Move {b.full}, {'your' if mine else 'their'} turn." + (" You're in check." if mine and view["check"] else " They're in check." if view["check"] else "")]
        if view["san"]:
            n, first = len(view["san"]), Board(view["start"])
            k = max(0, n - 8)
            shown = []
            for i in range(k, n):
                j = i + first.side
                num = first.full + j // 2
                shown.append((f"{num}." if j % 2 == 0 else f"{num}..." if i == k else "") + view["san"][i])
            out.append("Last moves: " + " ".join(shown))
        out.append("Board (" + ("CAPITALS are yours" if me == 0 else "small letters are yours") + "):")
        for r in range(7, -1, -1):
            out.append(f"{r + 1} " + " ".join(" PNBRQK  pnbrqk"[p] if p else "." for p in b.bd[r * 8:r * 8 + 8]))
        out.append("  a b c d e f g h")
        for c, who in ((me, "Your pieces"), (foe, "Their pieces")):
            rest = [LETTER[p & 7] + sq_name(q) for p, q in sorted(((p, q) for q, p in enumerate(b.bd) if p > 1 and p != 9 and (p > 8) == c), key=lambda x: -x[0])]
            pawns = [sq_name(q) for q, p in enumerate(b.bd) if p == 1 + 8 * c]
            out.append(f"{who}: {' '.join(rest)}; {'pawns ' + ' '.join(pawns) if pawns else 'no pawns'}")
        p = view["points"] * (-1 if me else 1)
        out.append("Material: even." if not p else f"Material: you're {abs(p)} {'ahead' if p > 0 else 'behind'} (pawn 1, knight and bishop 3, rook 5, queen 9).")
        out += self._hanging(b, me, "Your pieces under attack") + self._hanging(b, foe, "Their pieces you attack")
        if mine:
            out += self._choices(b, me)
        if b.keys.count(b.keys[-1]) == 2:
            out.append("This position has come up twice. A third time is a draw.")
        if b.half >= 60:
            out.append(f"{b.half // 2} moves each without a capture or pawn move; at 50 it's a draw.")
        c = view["clock"]
        if c:
            out.append(f"Clock: you {_time(c['left'][me])}, they {_time(c['left'][foe])}.")
        if view["offer"] == foe:
            out.append("They offer a draw. Accept it, or just make your move to turn it down.")
        return "\n".join(out)

    @staticmethod
    def _hanging(b: Board, side: int, title: str) -> List[str]:
        bits = []
        for q, p in sorted(enumerate(b.bd), key=lambda x: -WORTH[x[1] & 7]):
            if p and (p > 8) == side and p & 7 != 6 and (hit := attackers(b.bd, q, 1 - side)):
                say = lambda qs: ", ".join(NAME[b.bd[t] & 7] + " " + sq_name(t) for t in qs)       # noqa: E731
                kept = attackers(b.bd, q, side)
                bits.append(f"{NAME[p & 7]} {sq_name(q)} by {say(hit)} ({'defended by ' + say(kept) if kept else 'not defended'})")
        return [f"{title}: {'; '.join(bits)}."] if bits else []

    @staticmethod
    def _choices(b: Board, me: int) -> List[str]:
        ms = b.legal()
        names = {m: b.san(m, ms) for m in ms if m >> 12 & 7 in (0, 5)}
        takes, risky, checks, groups = [], [], [], {}
        for m, san in names.items():
            to, kind = m >> 6 & 63, b.bd[m & 63] & 7
            nb = b.after(m)
            replies = nb.legal()
            back = [nb.san(x, replies) for x in replies if x >> 6 & 63 == to and x >> 12 & 7 in (0, 5)]
            victim = b.bd[to] & 7 or (1 if kind == 1 and to == b.ep else 0)
            if victim:
                takes.append(f"{san} takes a {NAME[victim]}" + (f", then {' or '.join(back[:3])} can take back: {'your queen' if kind == 5 else f'your {NAME[kind]}'} for a {NAME[victim]}" if back else ", nothing can take back"))
            elif back:
                risky.append((WORTH[kind], f"{san} ({' or '.join(back[:2])})"))
            if san[-1] in "+#":
                checks.append(san)
            groups.setdefault("castling" if san.startswith("O") else NAME[kind], []).append(san)
        out = []
        if not b.in_check():
            t = b.copy()
            t.side, t.key, t.ep = 1 - b.side, 0, 64
            theirs = t.legal()
            mates = [x for x in (t.san(m, theirs) for m in theirs) if x.endswith("#")]
            if mates:
                out.append(f"If it were their move, they could give mate now with {' or '.join(mates[:3])}.")
        if checks:
            out.append(f"Checks you can give: {', '.join(checks)}.")
        out.append("Captures you can make: " + ("; ".join(takes) + "." if takes else "none."))
        if risky:
            for worth, what in ((9, "queen"), (5, "rook"), (3, "bishop or knight"), (1, "pawn")):
                here = [x for w, x in risky if w == worth]
                if here:
                    out.append(f"Moves where your {what} can be taken: " + ", ".join(here) + ".")
        out.append("All your legal moves: " + "; ".join(f"{k} {' '.join(v)}" for k, v in sorted(groups.items(), key=lambda x: x[0] != "pawn"))
                   + (". A pawn may also become a rook, bishop or knight, like =N." if len(names) < len(ms) else "."))
        return out

    def how(self, view, seat):
        now = set(board(view).sans()) if view["to"] == seat else set()
        ex = [x for x in ("Rxd7", "Qg3", "Nb6", "Bh5", "Ka4", "cxb6", "Rh6") if x not in now and x + "+" not in now and x + "#" not in now][:2]
        extra = ["or: accept the draw"] if view["offer"] == 1 - seat else []
        if view["may_offer"][seat] and len(view["moves"]) >= 40:
            extra.append("add \"offer draw\" after the move to offer one")
        if view["points"] * (-1 if seat else 1) <= -7:
            extra.append("or: resign")
        return f"one move from your legal moves, written the way it is there; the form is like {' or '.join(ex)}" + "".join("; " + x for x in extra)

    def read(self, text, view, seat):
        b = board(view)
        text = text.strip()
        draw = bool(re.search(r"\boffer(?:ing|s)?\b.{0,12}\bdraw\b|\bdraw\?", text, re.I))
        wrong = None
        tokens = re.findall(r"[Oo0]\s?-\s?[Oo0](?:\s?-\s?[Oo0])?|(?<![A-Za-z0-9])(?:[a-h][1-8]\s?(?:-|x|to)?\s?[a-h][1-8](?:=?[nbrqNBRQ])?|[KQRBNPkqrnp]?[a-h]?[1-8]?[x:-]?[a-h][1-8](?:=?\(?[NBRQnbrq]\)?)?)(?![A-Za-z0-9])", text)
        for t in tokens:
            t = re.sub(r"\s|to(?=\s?[a-h][1-8])", "", t)
            try:
                m = b.find(t)
            except Undone as e:
                wrong = wrong or str(e)
                continue
            before = text[:text.find(t)].lower().split()[-2:] if t in text else []
            named = next((_PIECE[w] for w in reversed(before) if w in _PIECE), None)
            if named and len(t) == 2 and named != 1:
                break                             # "knight to f3" isn't the pawn move f3
            return self._as_action(b, m, draw)
        for line in (text, re.split(r"[.;\n(]|, ", text)[0]):
            said = _said(line)
            got = self._meant(b, said) if said else []
            if len(got) == 1:
                return self._as_action(b, got[0], draw)
            if len(got) > 1:
                raise Illegal(f"That could be {' or '.join(b.san(m) for m in got[:4])}. Say which.")
        low = text.lower()
        if view["offer"] == 1 - seat and re.search(r"\b(?:accept|agree|take the draw|yes)\b", low) and not re.search(r"\b(?:not|don't|won't|never)\b", low):
            return {"type": "accept"}
        if re.fullmatch(r"\W*(?:i |i'll )?resign\W*(?:this (?:game|match|one)\W*)?", low):
            return {"type": "resign"}
        raise Illegal(wrong or ("There's no such move now. Pick one from the list of legal moves." if re.search(r"[a-h][1-8]", low) else "There's no move in that. Write one from the list of legal moves."))

    @staticmethod
    def _as_action(b: Board, m: int, draw: bool = False) -> Dict[str, Any]:
        return {"type": "move", "move": b.uci(m), **({"draw": True} if draw else {})}

    @staticmethod
    def _meant(b: Board, x: Dict[str, Any]) -> List[int]:
        """The legal moves that fit what was said."""
        ms = b.legal()
        if "castle" in x:
            return [m for m in ms if b.bd[m & 63] & 7 == 6 and abs(d := (m >> 6 & 63) - (m & 63)) == 2 and (not x["castle"] or (d > 0) == (x["castle"] == "K"))]
        if "san" in x:
            try:
                return [b.find(x["san"][0].upper() + x["san"][1:])]
            except Undone:
                return []
        out = []
        for m in ms:
            f, to = m & 63, m >> 6 & 63
            kind = b.bd[f] & 7
            victim = b.bd[to] & 7 or (1 if kind == 1 and to == b.ep else 0)
            if (x["to"] and sq_name(to) != x["to"]) or (x["from"] and sq_name(f) != x["from"]) or (x["kind"] or (0 if x["from"] or x["takes"] and not x["file"] else 1)) not in (0, kind):
                continue
            if (x["file"] and FILES[f & 7] != x["file"]) or (x["rank"] and (f >> 3) + 1 != int(x["rank"])) or (x["takes"] and not victim) or (x["victim"] and victim != x["victim"]):
                continue
            if m >> 12 and m >> 12 != (x["become"] or 5) or x["become"] and not m >> 12:
                continue
            out.append(m)
        return out

    def hint(self, view, seat, rng):
        b = board(view)
        got = self._stockfish(view, 0.9, 3)
        if got:
            best = [(s, _number(m)) for s, m in got]
        else:
            best = [(x.score, x.move) for x in Search(b).best(1.3 * core.THINK, lines=3)]
        ms = b.legal()

        def score(s):
            return f"mate in {(MATE - abs(s) + 1) // 2}" if s > SURE else f"gets mated in {(MATE - abs(s) + 1) // 2}" if s < -SURE else f"{s / 100:+.1f}"
        return ", ".join(f"{b.san(m, ms)} ({score(s)})" for s, m in best) + ". Scores are in pawns, plus is good for you."

    # ---- computer opponent ----
    @staticmethod
    def _stockfish(view, seconds: float, lines: int = 1) -> List[tuple]:
        if uci.command() is None:
            return []
        try:
            with uci.Uci(seconds + 6) as e:
                got = e.best(view["start"], view["moves"], seconds * core.THINK, lines)
        except uci.Trouble as e:
            print(f"[GameRoom] Stockfish: {e}; the built-in engine takes this one")
            return []
        return [x for x in got if x[1] in view["legal"]]

    def bot(self, view, seat, level, rng):
        b = board(view)
        if view["offer"] == 1 - seat and self._takes_draw(b, view, seat, level, rng):
            return {"type": "accept"}
        return {"type": "move", "move": b.uci(self._pick(b, view, seat, level, rng))}

    def pro(self, view, seat, rng):
        return self.bot(view, seat, "pro", rng)

    def _pick(self, b: Board, view, seat: int, level: str, rng) -> int:
        most = 9.0
        c = view["clock"]
        if c:                                     # moving takes a second or so by itself
            most = max(0.05, c["left"][seat] / 28 + c["add"] * 0.7 - 1.1)
        known = book(b)
        if known and rng.random() < {"easy": 0.6, "medium": 0.9}.get(level, 1.0):
            return rng.choice(known)
        if level in ("master", "pro"):
            got = self._stockfish(view, min(1.5, most))
            if got:
                return _number(got[0][1])
        if level in ("hard", "master", "pro"):
            return Search(b).best(min(3.0 if level == "pro" else 1.75, most) * core.THINK)[0].move
        if level == "medium" and rng.random() > 0.05:
            # looks a few moves ahead, and isn't sure which of two good moves is better
            got = Search(b).best(min(0.45, most) * core.THINK, lines=5, depth=4)
            if got[0].score > SURE:
                return got[0].move
            return max(got, key=lambda x: x.score + rng.gauss(0, 20)).move
        return self._careless(b, rng, 75 if level == "easy" else 35, 0.3 if level == "easy" else 0.15)

    @staticmethod
    def _careless(b: Board, rng, unsure: float, blind: float) -> int:
        """The way a beginner plays: sees what a move takes, usually but not always what can be taken back, and misjudges the rest."""
        best, pick = -10 ** 9, 0
        for m in b.legal():
            nb = b.after(m)
            if nb.in_check() and not nb.legal() and rng.random() < 0.75:
                return m
            s = Search(nb)
            s.until = 1e18
            args = nb.bd, nb.side
            if rng.random() < blind:
                x = -s.value(*args, nb.mid, nb.end, nb.ph)
            else:
                x = -s._quiet(*args, nb.cas, nb.ep, nb.key, nb.mid, nb.end, nb.ph, -MATE, MATE)
            x += rng.gauss(0, unsure)
            if x > best:
                best, pick = x, m
        return pick

    @staticmethod
    def _takes_draw(b: Board, view, seat: int, level: str, rng) -> bool:
        if level == "easy":
            points = view["points"] * (-1 if seat else 1)
            return points <= -3 or b.full > 25 and points <= 0 and rng.random() < 0.6
        score = Search(b).best(0.4 * core.THINK)[0].score
        return score < -60 or b.full > 45 and score < 25

    # ---- the rest ----
    def heard(self, text, view, seat):
        low = re.sub(r"[.!?,]+", " ", text.lower()).strip()
        low = " ".join(low.split())
        if re.fullmatch(r"(?:okay |ok |alright )?(?:i |i'll |i will )resign(?: this (?:game|match|one))?(?: now)?|resign", low):
            return {"type": "resign"}
        if view["offer"] == 1 - seat:
            if re.fullmatch(r"(?:okay |ok |yes |sure |alright )?(?:i |i'll |i will )?(?:accept|take)(?: (?:the|your|a))? draw|draw accepted|i accept|(?:yes|okay|ok) (?:it's )?a draw", low):
                return {"type": "accept"}
            if re.fullmatch(r"(?:no )?(?:i |i'll |i will )?(?:decline|refuse|reject)(?: (?:the|your))?(?: draw)?|no draw", low):
                return {"type": "decline"}
        said = _said(text)
        if said is None:
            return None
        b = board(view)
        got = self._meant(b, said)
        if len(got) == 1:
            return self._as_action(b, got[0])
        if said.get("kind") and said["to"]:       # clearly a move, only not one that works: the rules say why
            return {"type": "move", "move": ("" if said["kind"] == 1 else LETTER[said["kind"]]) + (said["from"] or (said["file"] or "") + (said["rank"] or "")) + said["to"]}
        if "castle" in said:
            return {"type": "move", "move": "O-O-O" if said["castle"] == "Q" else "O-O"}
        return None

    def feats(self, s, seat):
        won = s["won"]
        if not won or won["winners"] != [seat]:
            return []
        b, out, mine = Board(s["fen"]), [], [(i, x) for i, x in enumerate(s["san"]) if (i + Board(s["start"]).side) % 2 == seat]
        if won["why"] == "checkmate":
            if len(mine) <= 20:
                out.append("Miniature")
            if b.points() * (-1 if seat else 1) <= -3:
                out.append("Against the odds")
            if s["san"][-1][0] in "abcdefgh":
                out.append("Pawn mate")
        if any(re.search(r"=[RBN]", x) for _, x in mine):
            out.append("Underpromotion")
        a = s["analysis"]
        if a and len(mine) >= 20 and a["slips"][seat] == 0:
            out.append("Not one slip")
        return out[:5]

    def false_claim(self, line, view, seat):
        line = line.replace("’", "'")
        if re.search(r"\b(?:if|when|once|before|until|unless|almost|nearly|could|would|might|will|going to|gonna|next|soon|not|no|isn't|careful|threat\w*)\b|'ll\b|\?", line):
            return False
        now = seat is not None and view["to"] == seat and view["won"] is None        # said together with a move that isn't on the board yet
        mated = bool(view["won"]) and view["won"]["why"] == "checkmate"
        b = Board(view["fen"])
        if re.search(r"\b(?:check ?mate|that's mate|mate!)", line):
            return not (mated or now and any(b.after(m).outcome() == (seat, "checkmate") for m in b.legal()))
        if re.search(r"\bstalemate\b", line):
            return not (view["won"] and view["won"]["why"] == "stalemate")
        if re.search(r"^\W*(?:and )?check\W*$|(?<!me )(?<!to )\bcheck[!.]|\b(?:that's|it's|is|in) check\b(?! ?(?:out|this|that|it))|\bcheck,? (?:on|to) (?:your|the|his|her) king\b", line):
            return not (view["check"] or now and any(b.after(m).in_check() for m in b.legal()))
        names = "|".join(NAME[1:6])
        m = re.search(rf"\b(your|my) ({names}) (?:is|are|has) (?:gone|off the board|taken|history)\b", line)
        if m and seat is not None:                         # taken holds what each side took
            who = seat if m.group(1) == "your" else 1 - seat
            kind = LETTER[NAME.index(m.group(2))]
            return not (kind in view["taken"][who] or now and who == seat and any(LETTER[b.bd[x >> 6 & 63] & 7] == kind for x in b.legal()))
        m = re.search(rf"\b(?:i|i've|i just) (?:just )?(?:took|captured|got|grabbed|won|snagged|stole|ate|have|taken)(?: \w+)? (?:your|his|her|their|{SIDE[0].lower()}'s|{SIDE[1].lower()}'s) (?:\w+ )?({names})s?\b", line)
        if m and seat is not None:
            kind = LETTER[NAME.index(m.group(1))]
            return not (kind in view["taken"][seat] or now and any(LETTER[b.bd[x >> 6 & 63] & 7] == kind for x in b.legal()))
        m = re.search(rf"\b(?:i|i've|i just) (?:just )?(?:lost|dropped|hung|blundered) (?:my|a|the) (?:\w+ )?({names})\b|\byou (?:just )?(?:took|captured|got|grabbed) my (?:\w+ )?({names})\b", line)
        if m and seat is not None:
            return LETTER[NAME.index(m.group(1) or m.group(2))] not in view["taken"][1 - seat]
        line = re.sub(r"\b(a|an|one|two|three) (?:whole |full )?(queen|rook|bishop|knight|piece|pieces|pawns?|points?) (up|ahead|down|behind)\b", r"\3 \1 \2", line)
        m = re.search(r"\bi'm (?:\w+ )?(up|ahead|down|behind)(?: by)? (?:a |an |one |two |three |some |in |on )?(?:whole |full |clean )?(?:queen|rook|bishop|knight|piece|pieces|pawns?|material|points?)\b", line)
        if m and seat is not None:
            mine = view["points"] * (-1 if seat else 1)
            if now and m.group(1) in ("up", "ahead"):
                mine += max((WORTH[b.bd[x >> 6 & 63] & 7] for x in b.legal()), default=0)
            return mine <= 0 if m.group(1) in ("up", "ahead") else mine >= 0
        m = re.search(r"\byou(?:'re| are) (?:\w+ )?(up|ahead|down|behind)(?: by)? (?:a |an |one |two |three |some |in |on )?(?:whole |full |clean )?(?:queen|rook|bishop|knight|piece|pieces|pawns?|material|points?)\b", line)
        if m and seat is not None:
            mine = view["points"] * (-1 if seat else 1)
            if now and m.group(1) in ("down", "behind"):
                mine += max((WORTH[b.bd[x >> 6 & 63] & 7] for x in b.legal()), default=0)
            return mine <= 0 if m.group(1) in ("down", "behind") else mine >= 0
        return False


def _time(t: float) -> str:
    return f"{int(t) // 60}:{int(t) % 60:02d}"


GAME = Chess()
