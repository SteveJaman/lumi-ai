"""Chess for the Game Room, written from scratch in plain Python: the complete rules (Board), and the computer opponent (Search).

Squares are 0-63 from a1, b1 ... h8. A piece is 1-6 for White's pawn, knight, bishop, rook, queen, king, and 9-14 for Black's.
A move is one number: from, to (6 bits each) and what a pawn becomes. A position is copied, never taken back: in Python copying a
list of 64 is cheaper than undoing a move.
"""

from __future__ import annotations

import math
import random
import re
import time
from typing import Any, Dict, List, NamedTuple, Optional, Tuple

START = "rnbqkbnr/pppppppp/8/8/8/8/PPPPPPPP/RNBQKBNR w KQkq - 0 1"
PIECES = " PNBRQK  pnbrqk"
NAME = ("", "pawn", "knight", "bishop", "rook", "queen", "king")
LETTER = " PNBRQK"
WORTH = (0, 1, 3, 3, 5, 9, 0)                     # the way people count
FILES = "abcdefgh"


def sq_name(q: int) -> str:
    return FILES[q & 7] + str((q >> 3) + 1)


def sq_of(text: str) -> int:
    return FILES.index(text[0]) + 8 * (int(text[1]) - 1)


# ---- where pieces go on an empty board ----
def _steps(q: int, steps) -> tuple:
    f, r = q & 7, q >> 3
    return tuple((r + y) * 8 + f + x for x, y in steps if 0 <= f + x < 8 and 0 <= r + y < 8)


def _rays(q: int, dirs) -> tuple:
    out = []
    for x, y in dirs:
        ray = tuple((((q >> 3) + y * n) * 8 + (q & 7) + x * n) for n in range(1, 8) if 0 <= (q & 7) + x * n < 8 and 0 <= (q >> 3) + y * n < 8)
        if ray:
            out.append(ray)
    return tuple(out)


_DIAG, _LINE = ((1, 1), (-1, 1), (1, -1), (-1, -1)), ((1, 0), (-1, 0), (0, 1), (0, -1))
KNIGHT = [_steps(q, ((1, 2), (2, 1), (-1, 2), (-2, 1), (1, -2), (2, -1), (-1, -2), (-2, -1))) for q in range(64)]
KING = [_steps(q, _DIAG + _LINE) for q in range(64)]
BISHOP, ROOK = [_rays(q, _DIAG) for q in range(64)], [_rays(q, _LINE) for q in range(64)]
QUEEN = [ROOK[q] + BISHOP[q] for q in range(64)]
SLIDE = (None, None, None, BISHOP, ROOK, QUEEN, None)
PAWN_TAKES = ([_steps(q, ((-1, 1), (1, 1))) for q in range(64)], [_steps(q, ((-1, -1), (1, -1))) for q in range(64)])
IN_LINE = [[any(t in ray for ray in QUEEN[q]) for t in range(64)] for q in range(64)]      # could a move from t open a line to q?
KEEPS = [15] * 64                                 # castling rights left after something moves from or to a square: 1 K, 2 Q, 4 k, 8 q
for _q, _m in ((4, 12), (7, 14), (0, 13), (60, 3), (63, 11), (56, 7)):
    KEEPS[_q] = _m


# ---- what things are worth to the computer opponent (a pawn is 100): start and middle of the game, endgame ----
def _tables():
    mid, end = [[0] * 64 for _ in range(15)], [[0] * 64 for _ in range(15)]
    worth_mid, worth_end = (0, 88, 325, 338, 490, 965, 0), (0, 112, 300, 318, 530, 960, 0)
    castled = (12, 28, 22, -8, 0, -10, 34, 22)
    for q in range(64):
        f, r = q & 7, q >> 3
        near = 7 - abs(f - 3.5) - abs(r - 3.5)     # 0 in a corner, 6 in the center
        middle = f in (3, 4)
        m = [0.0] * 7
        e = [0.0] * 7
        m[1] = (0, 0, 2, 6, 16, 32, 55, 0)[r] + ((-14, 6, 24, 26, 16, 8)[r - 1] if middle and 0 < r < 7 else 0) + (10 if f in (2, 5) and r == 3 else 0) - (8 if f in (0, 7) and 1 < r < 5 else 0)
        e[1] = (0, 0, 6, 16, 34, 62, 100, 0)[r]
        m[2] = near * 9 - 34 - (6 if r == 0 else 0) + (8 if r in (4, 5) and 1 < f < 6 else 0)
        e[2] = near * 7 - 26
        m[3] = near * 4 - 12 - (12 if r == 0 else 0) + (14 if r == 1 and f in (1, 6) else 0)
        e[3] = near * 3 - 9
        m[4] = (24 if r == 6 else 0) + (10 if middle and r == 0 else 5 if f in (2, 5) and r == 0 else 0) - (6 if 0 < r < 4 else 0)
        e[4] = 18 if r == 6 else 0
        m[5] = near * 2 - 8 - (6 if 1 < r < 5 else 0)
        e[5] = near * 5 - 15
        m[6] = castled[f] if r == 0 else -24 - 12 * r
        e[6] = near * 9 - 30
        for t in range(1, 7):
            mid[t][q], end[t][q] = round(m[t] + worth_mid[t]), round(e[t] + worth_end[t])
            mid[t + 8][q ^ 56], end[t + 8][q ^ 56] = -mid[t][q], -end[t][q]
    return mid, end


MID, END = _tables()
PHASE = [0, 0, 1, 1, 2, 4, 0, 0, 0, 0, 1, 1, 2, 4, 0]
VALUE = [0, 100, 320, 335, 500, 950, 20000, 0, 0, 100, 320, 335, 500, 950, 20000]
_dice = random.Random(20260117)
KEY = [[_dice.getrandbits(62) for _ in range(64)] for _ in range(15)]
KEY[0] = [0] * 64
KEY_SIDE, KEY_CASTLE, KEY_EP = _dice.getrandbits(62), [_dice.getrandbits(62) for _ in range(16)], [_dice.getrandbits(62) for _ in range(64)] + [0]


# ---- the moves ----
def attacked(bd: List[int], q: int, by: int) -> bool:
    """Does side `by` attack square q?"""
    c = by << 3
    for t in KNIGHT[q]:
        if bd[t] == 2 + c:
            return True
    for ray in ROOK[q]:
        for t in ray:
            p = bd[t]
            if p:
                if p == 4 + c or p == 5 + c:
                    return True
                break
    for ray in BISHOP[q]:
        for t in ray:
            p = bd[t]
            if p:
                if p == 3 + c or p == 5 + c:
                    return True
                break
    for t in PAWN_TAKES[1 - by][q]:
        if bd[t] == 1 + c:
            return True
    for t in KING[q]:
        if bd[t] == 6 + c:
            return True
    return False


def attackers(bd: List[int], q: int, by: int) -> List[int]:
    """The squares of side `by`'s pieces that attack q, the cheapest piece first."""
    c, out = by << 3, [t for t in KNIGHT[q] if bd[t] == 2 + (by << 3)]
    for rays, kind in ((ROOK, 4), (BISHOP, 3)):
        for ray in rays[q]:
            t = next((t for t in ray if bd[t]), None)
            if t is not None and bd[t] in (kind + c, 5 + c):
                out.append(t)
    out += [t for t in PAWN_TAKES[1 - by][q] if bd[t] == 1 + c] + [t for t in KING[q] if bd[t] == 6 + c]
    return sorted(out, key=lambda t: bd[t])


def gen(bd: List[int], side: int, cas: int, ep: int, quiet: bool = True) -> Tuple[List[int], List[int]]:
    """(captures, other moves) that obey how the pieces go; whether the king is left in check is looked at later. Captures carry
    their place in the order above bit 15 (most valuable victim, cheapest attacker). A pawn becoming a queen counts as a capture."""
    caps, still = [], []
    for f, p in enumerate(bd):
        if not p or (p > 8) != side:
            continue
        t = p & 7
        if t == 1:
            to = f - 8 if side else f + 8
            last = to < 8 or to > 55
            if not bd[to]:
                if last:
                    caps.append((158 << 15) + (5 << 12 | to << 6 | f))
                    if quiet:
                        still += [4 << 12 | to << 6 | f, 3 << 12 | to << 6 | f, 2 << 12 | to << 6 | f]
                elif quiet:
                    still.append(to << 6 | f)
                    if (f >> 3) == (6 if side else 1):
                        far = to + to - f
                        if not bd[far]:
                            still.append(far << 6 | f)
            for to in PAWN_TAKES[side][f]:
                x = bd[to]
                if x:
                    if (x > 8) != side:
                        if last:
                            caps.append((160 + ((x & 7) << 5) << 15) + (5 << 12 | to << 6 | f))
                            if quiet:
                                still += [4 << 12 | to << 6 | f, 3 << 12 | to << 6 | f, 2 << 12 | to << 6 | f]
                        else:
                            caps.append((((x & 7) << 5) - 1 << 15) + (to << 6 | f))
                elif to == ep:
                    caps.append((31 << 15) + (to << 6 | f))
        elif t == 2 or t == 6:
            for to in (KNIGHT if t == 2 else KING)[f]:
                x = bd[to]
                if not x:
                    if quiet:
                        still.append(to << 6 | f)
                elif (x > 8) != side:
                    caps.append((((x & 7) << 5) - t << 15) + (to << 6 | f))
            if t == 6 and quiet and cas:
                foe = 1 - side
                if side:
                    if cas & 4 and not bd[61] and not bd[62] and not attacked(bd, 60, foe) and not attacked(bd, 61, foe):
                        still.append(62 << 6 | 60)
                    if cas & 8 and not bd[59] and not bd[58] and not bd[57] and not attacked(bd, 60, foe) and not attacked(bd, 59, foe):
                        still.append(58 << 6 | 60)
                else:
                    if cas & 1 and not bd[5] and not bd[6] and not attacked(bd, 4, foe) and not attacked(bd, 5, foe):
                        still.append(6 << 6 | 4)
                    if cas & 2 and not bd[3] and not bd[2] and not bd[1] and not attacked(bd, 4, foe) and not attacked(bd, 3, foe):
                        still.append(2 << 6 | 4)
        else:
            for ray in SLIDE[t][f]:
                for to in ray:
                    x = bd[to]
                    if x:
                        if (x > 8) != side:
                            caps.append((((x & 7) << 5) - t << 15) + (to << 6 | f))
                        break
                    if quiet:
                        still.append(to << 6 | f)
    return caps, still


def make(bd, side, cas, ep, m, key, mid, end, ph):
    """The position after move m: board, castling, en passant square (64: none), key, score sums, how much material is left."""
    f, to, become = m & 63, m >> 6 & 63, m >> 12 & 7
    p, x = bd[f], bd[to]
    b = bd[:]
    b[f] = 0
    kp = KEY[p]
    key ^= KEY_SIDE ^ kp[f] ^ KEY_EP[ep]
    mid -= MID[p][f]
    end -= END[p][f]
    if x:
        key ^= KEY[x][to]
        mid -= MID[x][to]
        end -= END[x][to]
        ph -= PHASE[x]
    new = 64
    t = p & 7
    if t == 1:
        d = to - f
        if to == ep and d & 7:                    # en passant: the pawn that goes isn't on the square
            q = to + 8 if side else to - 8
            y = b[q]
            b[q] = 0
            key ^= KEY[y][q]
            mid -= MID[y][q]
            end -= END[y][q]
        elif d == 16 or d == -16:
            foe = 1 if side else 9
            if (to & 7 and bd[to - 1] == foe) or ((to & 7) < 7 and bd[to + 1] == foe):
                new = (f + to) >> 1
        elif become:
            p = become + (side << 3)
            ph += PHASE[p]
    elif t == 6 and (to - f == 2 or f - to == 2):
        rf, rt = (to + 1, to - 1) if to > f else (to - 2, to + 1)
        y = b[rf]
        b[rf], b[rt] = 0, y
        key ^= KEY[y][rf] ^ KEY[y][rt]
        mid += MID[y][rt] - MID[y][rf]
        end += END[y][rt] - END[y][rf]
    b[to] = p
    key ^= KEY[p][to] ^ KEY_EP[new]
    if cas:
        c = cas & KEEPS[f] & KEEPS[to]
        if c != cas:
            key ^= KEY_CASTLE[cas] ^ KEY_CASTLE[c]
            cas = c
    return b, cas, new, key, mid + MID[p][to], end + END[p][to], ph


class Undone(ValueError):
    """Not a move, or not one that can be played. The text says why."""


class Board:
    """A game of chess: a position, how it came about, and every rule that needs it."""

    def __init__(self, fen: str = START):
        parts = fen.split()
        if len(parts) < 4:
            raise ValueError("That isn't a position.")
        bd: List[int] = []
        for row in reversed(parts[0].split("/")):
            for c in row:
                bd += [0] * int(c) if c.isdigit() else [PIECES.index(c)]
        if len(bd) != 64 or bd.count(6) != 1 or bd.count(14) != 1 or parts[1] not in "wb":
            raise ValueError("That isn't a position.")
        self.bd, self.side = bd, int(parts[1] == "b")
        self.cas = sum(b for c, b in zip("KQkq", (1, 2, 4, 8)) if c in parts[2])
        self.ep = 64 if parts[3] == "-" else sq_of(parts[3])
        if self.ep < 64 and not any(bd[t] == 1 + 8 * self.side for t in PAWN_TAKES[1 - self.side][self.ep]):
            self.ep = 64
        self.half = int(parts[4]) if len(parts) > 4 else 0
        self.full = int(parts[5]) if len(parts) > 5 else 1
        self._sums()
        self.keys = [self._place()]               # every position since the last capture or pawn move, for repetition

    def _sums(self) -> None:
        self.mid = sum(MID[p][q] for q, p in enumerate(self.bd) if p)
        self.end = sum(END[p][q] for q, p in enumerate(self.bd) if p)
        self.ph = sum(PHASE[p] for p in self.bd)
        self.key = KEY_CASTLE[self.cas] ^ KEY_EP[self.ep] ^ (KEY_SIDE if self.side else 0)
        for q, p in enumerate(self.bd):
            self.key ^= KEY[p][q]

    def _place(self) -> int:
        """The key of this position for repetition: en passant only counts when it can really be played."""
        return self.key if self.ep == 64 or any(self._is_ep(m) for m in self.legal()) else self.key ^ KEY_EP[self.ep]

    def _is_ep(self, m: int) -> bool:
        return self.bd[m & 63] & 7 == 1 and m >> 6 & 63 == self.ep

    def copy(self) -> "Board":
        b = Board.__new__(Board)
        b.__dict__.update(self.__dict__)
        b.bd, b.keys = self.bd[:], self.keys[:]
        return b

    def king(self, side: int) -> int:
        return self.bd.index(6 + 8 * side)

    def in_check(self, side: Optional[int] = None) -> bool:
        side = self.side if side is None else side
        return attacked(self.bd, self.king(side), 1 - side)

    def legal(self) -> List[int]:
        side, bd = self.side, self.bd
        k, check, out = self.king(side), self.in_check(), []
        caps, still = gen(bd, side, self.cas, self.ep)
        for m in caps + still:
            m &= 0x7FFF
            f, to = m & 63, m >> 6 & 63
            if check or f == k or IN_LINE[k][f] or to == self.ep:
                b = bd[:]
                if to == self.ep and bd[f] & 7 == 1:
                    b[to + 8 if side else to - 8] = 0
                b[to], b[f] = b[f], 0
                if attacked(b, to if f == k else k, 1 - side):
                    continue
            out.append(m)
        return out

    def push(self, m: int) -> None:
        pawn, x = self.bd[m & 63] & 7 == 1, self.bd[m >> 6 & 63]
        self.bd, self.cas, self.ep, self.key, self.mid, self.end, self.ph = make(self.bd, self.side, self.cas, self.ep, m, self.key, self.mid, self.end, self.ph)
        self.full += self.side
        self.side ^= 1
        self.half = 0 if pawn or x else self.half + 1
        if not self.half:
            self.keys = []
        self.keys.append(self._place())

    def after(self, m: int) -> "Board":
        b = self.copy()
        b.push(m)
        return b

    # ---- how it can end ----
    def can_mate(self, side: int) -> bool:
        """Could this side still give mate if the other one helped? (When it can't, the other side's clock running out is a draw.)"""
        mine = [(p & 7, q) for q, p in enumerate(self.bd) if p and (p > 8) == side and p & 7 != 6]
        foes = [(p & 7, q) for q, p in enumerate(self.bd) if p and (p > 8) != side and p & 7 != 6]
        if any(t in (1, 4, 5) for t, _ in mine):
            return True
        if not mine:
            return False
        if [t for t, _ in mine] == [2]:
            return any(t != 5 for t, _ in foes)
        if any(t == 2 for t, _ in mine):
            return True
        if any(t in (1, 2) for t, _ in foes):
            return True
        return len({((q >> 3) + q) & 1 for t, q in mine + foes if t == 3}) > 1

    def dead(self) -> bool:
        return not self.can_mate(0) and not self.can_mate(1)

    def outcome(self) -> Optional[Tuple[Optional[int], str]]:
        """(winner or None, why) when the position ends the game."""
        if not self.legal():
            return (1 - self.side, "checkmate") if self.in_check() else (None, "stalemate")
        if self.dead():
            return None, "neither side has enough left to give mate"
        if self.keys.count(self.keys[-1]) >= 3:
            return None, "the same position came up three times"
        if self.half >= 100:
            return None, "fifty moves each without a capture or a pawn move"
        return None

    # ---- in and out ----
    def fen(self) -> str:
        rows = []
        for r in range(7, -1, -1):
            row = "".join(PIECES[p] if p else "1" for p in self.bd[r * 8:r * 8 + 8])
            rows.append(re.sub(r"1+", lambda m: str(len(m.group())), row))
        ep = sq_name(self.ep) if self.ep < 64 and any(self._is_ep(m) for m in self.legal()) else "-"
        return f"{'/'.join(rows)} {'wb'[self.side]} {''.join(c for c, b in zip('KQkq', (1, 2, 4, 8)) if self.cas & b) or '-'} {ep} {self.half} {self.full}"

    @staticmethod
    def uci(m: int) -> str:
        return sq_name(m & 63) + sq_name(m >> 6 & 63) + (" .nbrq"[m >> 12 & 7] if m >> 12 & 7 else "")

    def from_uci(self, text: str) -> int:
        m = next((m for m in self.legal() if self.uci(m) == text), None)
        if m is None:
            raise Undone("That move isn't possible.")
        return m

    def san(self, m: int, legal: Optional[List[int]] = None) -> str:
        f, to = m & 63, m >> 6 & 63
        t = self.bd[f] & 7
        if t == 6 and abs(to - f) == 2:
            out = "O-O" if to > f else "O-O-O"
        else:
            takes = "x" if self.bd[to] or (t == 1 and to == self.ep) else ""
            if t == 1:
                out = (FILES[f & 7] + "x" if takes else "") + sq_name(to) + ("=" + LETTER[m >> 12 & 7] if m >> 12 & 7 else "")
            else:
                same = [x & 63 for x in (legal or self.legal()) if x >> 6 & 63 == to and x & 63 != f and self.bd[x & 63] == self.bd[f]]
                where = "" if not same else FILES[f & 7] if all(x & 7 != f & 7 for x in same) else str((f >> 3) + 1) if all(x >> 3 != f >> 3 for x in same) else sq_name(f)
                out = LETTER[t] + where + takes + sq_name(to)
        b = self.after(m)
        return out + (("+" if b.legal() else "#") if b.in_check() else "")

    def sans(self) -> Dict[str, int]:
        """Every legal move by its short name."""
        ms = self.legal()
        return {self.san(m, ms): m for m in ms}

    def find(self, text: str) -> int:
        """The move somebody wrote: SAN in any sloppy form, or from and to squares. Undone says what's wrong with it."""
        t = text.strip().replace("0", "O").rstrip("+#!?. ")
        ms = self.legal()
        if re.fullmatch(r"[Oo]-?[Oo](-?[Oo])?", t):
            far = t.lower().count("o") == 3
            hit = [m for m in ms if self.bd[m & 63] & 7 == 6 and (m >> 6 & 63) - (m & 63) == (-2 if far else 2)]
            if not hit:
                raise Undone(f"You can't castle {'queenside' if far else 'kingside'} now.")
            return hit[0]
        m = re.fullmatch(r"([a-h][1-8])[-x]?([a-h][1-8])=?\(?([nbrqNBRQ]?)\)?", t)
        if m:
            f, to, become = sq_of(m.group(1)), sq_of(m.group(2)), m.group(3)
            what = f"{m.group(1)} to {m.group(2)}"
            hit = [x for x in ms if x & 63 == f and x >> 6 & 63 == to]
        else:
            m = re.fullmatch(r"([KQRBNP]?)([a-h]?)([1-8]?)[-x:]?([a-h][1-8])=?\(?([nbrqNBRQ]?)\)?(?:e\.?p\.?)?", t) or re.fullmatch(r"([kqrnp])([a-h]?)([1-8]?)[-x:]?([a-h][1-8])()", t)
            if not m:
                raise Undone("I can't read a move in that.")
            kind, to, become, what = LETTER.index(m.group(1).upper() or "P"), sq_of(m.group(4)), m.group(5), t
            hit = [x for x in ms if x >> 6 & 63 == to and self.bd[x & 63] & 7 == kind and (not m.group(2) or FILES[x & 7] == m.group(2)) and (not m.group(3) or (x >> 3 & 7) + 1 == int(m.group(3)))]
        if any(x >> 12 for x in hit):
            hit = [x for x in hit if x >> 12 == LETTER.index((become or "q").upper())]
        if len(hit) == 1:
            return hit[0]
        if hit:
            raise Undone(f"{what} could be {' or '.join(self.san(x, ms) for x in hit)}. Say which.")
        raise Undone(f"{what} isn't possible.{self._why(m, ms)}")

    def _why(self, m, ms: List[int]) -> str:
        if self.in_check() and ms:
            return f" You're in check; what gets you out: {', '.join(self.san(x, ms) for x in ms[:12])}."
        if len(m.groups()) == 5:
            kind = LETTER.index(m.group(1).upper() or "P")
            can = [self.san(x, ms) for x in ms if self.bd[x & 63] & 7 == kind]
            return f" Your {NAME[kind]} moves: {', '.join(can[:14])}." if can else f" No {NAME[kind]} of yours can move."
        return ""

    def points(self) -> int:
        """Material, White minus Black, the way people count it."""
        return sum(WORTH[p & 7] * (-1 if p > 8 else 1) for p in self.bd)


def perft(b: Board, depth: int) -> int:
    ms = b.legal()
    return len(ms) if depth == 1 else sum(perft(b.after(m), depth - 1) for m in ms)


# ---- openings: ordinary well-known first moves, so that games don't all start the same ----
LINES = """e4 e5 Nf3 Nc6 Bb5 a6 Ba4 Nf6 O-O Be7 Re1 b5 Bb3 d6 c3 O-O
e4 e5 Nf3 Nc6 Bb5 Nf6 O-O Nxe4 d4 Nd6
e4 e5 Nf3 Nc6 Bc4 Bc5 c3 Nf6 d3 d6 O-O O-O
e4 e5 Nf3 Nc6 Bc4 Nf6 d3 Be7 O-O O-O
e4 e5 Nf3 Nc6 d4 exd4 Nxd4 Nf6 Nxc6 bxc6
e4 e5 Nf3 Nc6 d4 exd4 Nxd4 Bc5 Be3 Qf6 c3 Nge7
e4 e5 Nf3 Nf6 Nxe5 d6 Nf3 Nxe4 d4 d5 Bd3
e4 e5 Nc3 Nf6 Bc4 Nc6 d3 Bb4
e4 c5 Nf3 d6 d4 cxd4 Nxd4 Nf6 Nc3 a6 Be2 e5 Nb3 Be7
e4 c5 Nf3 d6 d4 cxd4 Nxd4 Nf6 Nc3 g6 Be3 Bg7 f3 O-O Qd2 Nc6
e4 c5 Nf3 Nc6 d4 cxd4 Nxd4 Nf6 Nc3 d6 Bg5 e6 Qd2
e4 c5 Nf3 e6 d4 cxd4 Nxd4 Nc6 Nc3 Qc7 Be3 a6
e4 c5 c3 Nf6 e5 Nd5 d4 cxd4 Nf3 Nc6
e4 c5 Nc3 Nc6 g3 g6 Bg2 Bg7 d3 d6
e4 e6 d4 d5 Nc3 Nf6 Bg5 Be7 e5 Nfd7 Bxe7 Qxe7
e4 e6 d4 d5 e5 c5 c3 Nc6 Nf3 Qb6
e4 e6 d4 d5 Nd2 c5 exd5 exd5 Ngf3 Nc6
e4 c6 d4 d5 Nc3 dxe4 Nxe4 Bf5 Ng3 Bg6 h4 h6 Nf3 Nd7
e4 c6 d4 d5 e5 Bf5 Nf3 e6 Be2 c5
e4 c6 d4 d5 exd5 cxd5 Bd3 Nc6 c3 Nf6
e4 d5 exd5 Qxd5 Nc3 Qa5 d4 Nf6 Nf3 c6
e4 d6 d4 Nf6 Nc3 g6 Nf3 Bg7 Be2 O-O O-O
e4 Nf6 e5 Nd5 d4 d6 Nf3 g6
d4 d5 c4 e6 Nc3 Nf6 Bg5 Be7 e3 O-O Nf3 h6 Bh4
d4 d5 c4 e6 Nc3 Nf6 cxd5 exd5 Bg5 c6 e3 Be7
d4 d5 c4 c6 Nf3 Nf6 Nc3 dxc4 a4 Bf5 e3 e6 Bxc4 Bb4
d4 d5 c4 c6 Nf3 Nf6 Nc3 e6 e3 Nbd7 Bd3 dxc4 Bxc4 b5
d4 d5 c4 dxc4 Nf3 Nf6 e3 e6 Bxc4 c5 O-O a6
d4 d5 Bf4 Nf6 e3 c5 c3 Nc6 Nd2 e6 Ngf3
d4 d5 Nf3 Nf6 Bf4 e6 e3 Bd6 Bg3 O-O
d4 Nf6 c4 g6 Nc3 Bg7 e4 d6 Nf3 O-O Be2 e5 O-O Nc6
d4 Nf6 c4 g6 Nc3 d5 cxd5 Nxd5 e4 Nxc3 bxc3 Bg7
d4 Nf6 c4 e6 Nc3 Bb4 e3 O-O Bd3 d5 Nf3 c5 O-O
d4 Nf6 c4 e6 Nc3 Bb4 Qc2 O-O a3 Bxc3 Qxc3 b6
d4 Nf6 c4 e6 Nf3 b6 g3 Bb7 Bg2 Be7 O-O O-O
d4 Nf6 c4 e6 g3 d5 Bg2 Be7 Nf3 O-O O-O dxc4
d4 Nf6 c4 c5 d5 e6 Nc3 exd5 cxd5 d6
d4 f5 g3 Nf6 Bg2 e6 Nf3 Be7 O-O O-O
c4 e5 Nc3 Nf6 Nf3 Nc6 g3 d5 cxd5 Nxd5
c4 c5 Nf3 Nf6 Nc3 Nc6 g3 g6
c4 Nf6 Nc3 e6 e4 d5 e5 d4
Nf3 d5 g3 Nf6 Bg2 e6 O-O Be7 d3 O-O
Nf3 Nf6 c4 g6 g3 Bg7 Bg2 O-O O-O d6
Nf3 d5 c4 e6 g3 Nf6 Bg2 Be7
b3 e5 Bb2 Nc6 e3 Nf6 Bb5 Bd6""".splitlines()
_book: Dict[int, List[int]] = {}


def book(b: Board) -> List[int]:
    """The moves played here in the lines above, one entry per line."""
    if not _book:
        found: Dict[int, List[int]] = {}
        for line in LINES:
            x = Board()
            for w in line.split():
                m = x.find(w)
                found.setdefault(x.key, []).append(m)
                x.push(m)
        _book.update(found)
    return _book.get(b.key, [])


# ---- the computer opponent ----
MATE = 30000
SURE = 29000                                      # from here on it's a mate that has been seen to the end


class Line(NamedTuple):
    score: int                                    # in hundredths of a pawn, for the side to move
    move: int
    depth: int


class _Stop(Exception):
    pass


class Search:
    """Alpha-beta with iterative deepening: hash table, quiet search of captures, null move, reductions, killers and history.
    One object per question; nothing is shared, so matches can think side by side."""

    def __init__(self, b: Board):
        self.b = b
        self.table: Dict[int, tuple] = {}
        self.pawns: Dict[int, tuple] = {}
        self.good = [[0] * 64 for _ in range(15)]
        self.killers = [[0, 0] for _ in range(130)]
        self.nodes, self.until = 0, 0.0
        self.path = {k: 1 for k in b.keys[:-1]}   # coming back to a position of the game counts as a draw

    # what a position is worth, for the side to move
    def value(self, bd, side, mid, end, ph) -> int:
        pawns = ([], [])
        rooks, bishops = [], [0, 0]
        for q, p in enumerate(bd):
            if p:
                t = p & 7
                if t == 1:
                    pawns[p >> 3].append(q)
                elif t == 4:
                    rooks.append((q, p >> 3))
                elif t == 3:
                    bishops[p >> 3] += 1
        shape = (tuple(pawns[0]), tuple(pawns[1]))
        got = self.pawns.get(shape)
        if got is None:
            got = self.pawns[shape] = _pawns(shape)
        m, e, white, black = got
        mid += m
        end += e
        if bishops[0] > 1:
            mid += 28
            end += 45
        if bishops[1] > 1:
            mid -= 28
            end -= 45
        for q, c in rooks:
            f = q & 7
            mine, theirs = (black, white) if c else (white, black)
            if not mine[f]:
                x = 26 if not theirs[f] else 12
                mid += -x if c else x
        if ph > 8:                                # pawns in front of a king that has gone to the side
            for c, k in ((0, bd.index(6)), (1, bd.index(14))):
                f = k & 7
                if f < 3 or f > 4:
                    mine = black if c else white
                    x = sum((14 if mine[g] == 1 else 7 if mine[g] == 2 else -14) for g in range(max(0, f - 1), min(8, f + 2)))
                    mid += -x if c else x
        elif not pawns[0] and not pawns[1] or abs(end) > 400 and ph < 8:      # drive the bare king to the edge
            strong = end > 0
            if abs(end) > 250:
                a, z = bd.index(6), bd.index(14)
                lone = z if strong else a
                x = int(12 * (abs((lone & 7) - 3.5) + abs((lone >> 3) - 3.5))) + 8 * (14 - abs((a & 7) - (z & 7)) - abs((a >> 3) - (z >> 3)))
                end += x if strong else -x
        if ph > 24:
            ph = 24
        s = (mid * ph + end * (24 - ph)) // 24
        if ph < 2 and not pawns[0] and not pawns[1]:               # a lone minor piece can't win
            s = 0
        elif abs(s) < 700 and not pawns[0 if s > 0 else 1] and ph < 7:        # ahead, but without a pawn it's hard to win
            s //= 3 if abs(end) < 420 else 1
        return (-s if side else s) + 10

    def _quiet(self, bd, side, cas, ep, key, mid, end, ph, alpha, beta):
        """Only captures, until it's calm."""
        self.nodes += 1
        if not self.nodes & 255 and time.perf_counter() > self.until:
            raise _Stop
        rough = (mid * ph + end * (24 - ph)) // 24
        if side:
            rough = -rough
        if rough - 180 >= beta:
            return rough - 180
        best = rough + 180 if rough + 180 + 950 < alpha else self.value(bd, side, mid, end, ph)
        if best >= beta:
            return best
        if best > alpha:
            alpha = best
        stand, foe = best, 1 - side
        caps, _ = gen(bd, side, cas, ep, False)
        caps.sort(reverse=True)
        k = bd.index(14 if side else 6)
        for m in caps:
            m &= 0x7FFF
            f, to = m & 63, m >> 6 & 63
            win = VALUE[bd[to]] or (100 if not m >> 12 else 0)
            if m >> 12:
                win += 850
            if stand + win + 160 <= alpha:
                continue
            nb, ncas, nep, nkey, nmid, nend, nph = make(bd, side, cas, ep, m, key, mid, end, ph)
            mine = VALUE[bd[f]]
            if mine > win + 40 and f != k and attacked(nb, to, foe):
                continue                          # a big piece for a small one that's defended
            if attacked(nb, to if f == k else k, foe):
                continue
            s = -self._quiet(nb, foe, ncas, nep, nkey, nmid, nend, nph, -beta, -alpha)
            if s > best:
                best = s
                if s > alpha:
                    alpha = s
                    if s >= beta:
                        break
        return best

    def _look(self, bd, side, cas, ep, half, key, mid, end, ph, depth, alpha, beta, ply, null):
        foe = 1 - side
        if key in self.path or half >= 100:
            return 0
        k = bd.index(14 if side else 6)
        check = attacked(bd, k, foe)
        if check:
            depth += 1
        if depth <= 0 or ply > 90:
            return self._quiet(bd, side, cas, ep, key, mid, end, ph, alpha, beta)
        self.nodes += 1
        if not self.nodes & 127 and time.perf_counter() > self.until:
            raise _Stop
        first = 0
        hit = self.table.get(key)
        if hit is not None:
            d, kind, s, first = hit
            if d >= depth:
                if s > SURE:
                    s -= ply
                elif s < -SURE:
                    s += ply
                if kind == 0 or (kind == 1 and s >= beta) or (kind == 2 and s <= alpha):
                    return s
        wide = beta - alpha > 1
        now = None
        if not check and not wide and -SURE < beta < SURE:
            now = self.value(bd, side, mid, end, ph)
            if depth <= 4 and now - 85 * depth >= beta:
                return now
            if null and depth >= 3 and now >= beta and ph > 2:
                self.path[key] = 1
                s = -self._look(bd, foe, cas, 64, half + 1, key ^ KEY_SIDE ^ KEY_EP[ep], mid, end, ph, depth - 3 - depth // 4, -beta, 1 - beta, ply + 1, False)
                del self.path[key]
                if s >= beta:
                    return beta if s > SURE else s
        elif depth >= 5 and not first:
            depth -= 1                            # nothing known here yet: a little less deep first
        caps, still = gen(bd, side, cas, ep)
        a, z = self.killers[ply]
        good = self.good
        order = [(m + (1 << 40)) for m in caps]
        for m in still:
            x = 900000 if m == a else 800000 if m == z else good[bd[m & 63]][m >> 6 & 63] + (1 if not m >> 12 else -100000)
            order.append((x + 200000 << 15) + m)
        order.sort(reverse=True)
        if first:
            for i, m in enumerate(order):
                if m & 0x7FFF == first:
                    order.insert(0, order.pop(i))
                    break
        self.path[key] = 1
        best, pick, floor, n, tried = -MATE, 0, alpha, 0, []
        near = IN_LINE[k]
        for x in order:
            m = x & 0x7FFF
            f, to = m & 63, m >> 6 & 63
            calm = x < 1 << 40
            if calm and n > 3 and not check and best > -SURE and not wide:
                if depth <= 3 and n > 6 + 5 * depth:
                    continue
                if depth <= 2 and now is not None and now + 110 * depth + 60 <= alpha:
                    continue
            nb, ncas, nep, nkey, nmid, nend, nph = make(bd, side, cas, ep, m, key, mid, end, ph)
            if check or f == k or near[f] or to == ep:
                if attacked(nb, to if f == k else k, foe):
                    continue
            n += 1
            nhalf = half + 1 if calm and bd[f] & 7 != 1 else 0
            if n == 1:
                s = -self._look(nb, foe, ncas, nep, nhalf, nkey, nmid, nend, nph, depth - 1, -beta, -alpha, ply + 1, True)
            else:
                less = 0
                if depth >= 3 and calm and n > 3 and not check:
                    less = 1 + (n > 10) + (depth > 5 and n > 5)
                    if wide or m == a or m == z:
                        less -= 1
                s = -self._look(nb, foe, ncas, nep, nhalf, nkey, nmid, nend, nph, depth - 1 - less, -alpha - 1, -alpha, ply + 1, True)
                if less and s > alpha:
                    s = -self._look(nb, foe, ncas, nep, nhalf, nkey, nmid, nend, nph, depth - 1, -alpha - 1, -alpha, ply + 1, True)
                if alpha < s < beta:
                    s = -self._look(nb, foe, ncas, nep, nhalf, nkey, nmid, nend, nph, depth - 1, -beta, -alpha, ply + 1, True)
            if s > best:
                best, pick = s, m
                if s > alpha:
                    alpha = s
                    if s >= beta:
                        if calm:
                            if m != a:
                                self.killers[ply] = [m, a]
                            g = good[bd[f]]
                            g[to] = min(700000, g[to] + depth * depth)
                            for y in tried:
                                g = good[bd[y & 63]]
                                g[y >> 6 & 63] = max(-90000, g[y >> 6 & 63] - depth * depth)
                        break
            if calm:
                tried.append(m)
        del self.path[key]
        if not n:
            return ply - MATE if check else 0
        keep = best + ply if best > SURE else best - ply if best < -SURE else best
        self.table[key] = (depth, 1 if best >= beta else 0 if best > floor else 2, keep, pick if best > floor else first or pick)
        return best

    def best(self, seconds: float, lines: int = 1, depth: int = 64) -> List[Line]:
        """The best `lines` moves, best first, after thinking for so long (one look ahead is always finished)."""
        b = self.b
        moves = b.legal()
        if not moves:
            return []
        start = time.perf_counter()
        lines = min(lines, len(moves))
        order = sorted(moves, key=lambda m: -(VALUE[b.bd[m >> 6 & 63]] * 10 - VALUE[b.bd[m & 63]] if b.bd[m >> 6 & 63] else 0))
        done: List[Line] = []
        self.path[b.key] = 1
        for d in range(1, depth + 1):
            self.until = math.inf if d == 1 else start + seconds
            got: List[Line] = []
            try:
                for m in order:
                    floor = got[lines - 1].score if len(got) >= lines else -MATE
                    nb, cas, ep, key, mid, end, ph = make(b.bd, b.side, b.cas, b.ep, m, b.key, b.mid, b.end, b.ph)
                    half = 0 if b.bd[m & 63] & 7 == 1 or b.bd[m >> 6 & 63] else b.half + 1
                    a = (nb, 1 - b.side, cas, ep, half, key, mid, end, ph, d - 1)
                    if floor > -MATE:
                        s = -self._look(*a, -floor - 1, -floor, 1, True)
                        if s <= floor:
                            continue
                    s = -self._look(*a, -MATE, -floor, 1, True)
                    if s > floor or len(got) < lines:
                        got = sorted(got + [Line(s, m, d)], key=lambda x: -x.score)[:lines]
            except _Stop:
                if got and lines == 1 and got[0].move != done[0].move and order[0] == done[0].move:
                    done = got                    # the last look wasn't finished, but it had already found something better
                self.path = {}
                break
            done = got
            order.sort(key=lambda m: next((i for i, x in enumerate(got) if x.move == m), 99))
            if len(moves) == 1 or abs(done[0].score) > SURE and d > 2 * (MATE - abs(done[0].score)) or time.perf_counter() - start > seconds * 0.6:
                break
        return done


def _pawns(shape) -> tuple:
    """Doubled, alone and free pawns: (middle game, endgame, White's pawns per file, Black's)."""
    count = [[0] * 8, [0] * 8]
    far = [[-1] * 8, [-1] * 8]                    # how far back each side's rearmost guard on a file stands, seen from the other side
    for c in (0, 1):
        for q in shape[c]:
            f, r = q & 7, q >> 3
            count[c][f] += 1
            r = 7 - r if c else r
            far[c][f] = max(far[c][f], 7 - r)
    mid = end = 0
    for c in (0, 1):
        m = e = 0
        for q in shape[c]:
            f, r = q & 7, q >> 3
            r = 7 - r if c else r
            if count[c][f] > 1:
                m -= 7
                e -= 14
            if not (f and count[c][f - 1]) and not (f < 7 and count[c][f + 1]):
                m -= 13
                e -= 12
            if all(far[1 - c][g] <= r for g in range(max(0, f - 1), min(8, f + 2))):
                m += (0, 2, 4, 10, 24, 48, 80, 0)[r]
                e += (0, 10, 16, 30, 55, 95, 150, 0)[r]
        mid += -m if c else m
        end += -e if c else e
    return mid, end, count[0], count[1]
