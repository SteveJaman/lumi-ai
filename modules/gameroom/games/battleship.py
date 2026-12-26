"""Battleship: hide a fleet, then find theirs.

Cells are named the way people say them: a letter for the row (A at the top) and a number for the column, "B7". Both players
place their ships at the same time; then they take turns shooting. Where a ship lies is only ever in its owner's view, until it's
sunk or the match is over.
"""

from __future__ import annotations

import random
import re
import time
from typing import Any, Dict, List, Optional, Tuple

from modules.gameroom import core
from modules.gameroom.core import NUMBERS, Game, Illegal, Option, clean_text, event, number_in

FLEETS = {10: (("carrier", 5), ("battleship", 4), ("cruiser", 3), ("submarine", 3), ("destroyer", 2)),
          8: (("battleship", 4), ("cruiser", 3), ("submarine", 3), ("destroyer", 2))}
ACROSS = ("across", "horizontal", "horizontally", "right", "sideways", "h")
DOWN = ("down", "vertical", "vertically", "v")
RADIO = {w: w[0] for w in "alpha bravo charlie delta echo foxtrot golf hotel india juliet".split()} | {"alfa": "a", "juliett": "j"}


def name(r: int, c: int) -> str:
    return f"{chr(65 + r)}{c + 1}"


def spot(cell: str) -> Tuple[int, int]:
    return ord(cell[0]) - 65, int(cell[1:]) - 1


def cell_of(value: Any, size: int) -> str:
    text = clean_text(value, 12).upper().replace(" ", "")
    m = re.fullmatch(r"([A-Z])0?(\d{1,2})", text)
    if not m or ord(m.group(1)) - 65 >= size or not 1 <= int(m.group(2)) <= size:
        raise Illegal(f"{text or 'That'} isn't on the board. Cells go from A1 to {name(size - 1, size - 1)}.")
    return f"{m.group(1)}{int(m.group(2))}"


def line(at: str, way: str, n: int) -> List[Tuple[int, int]]:
    r, c = spot(at)
    return [(r, c + i) if way == "across" else (r + i, c) for i in range(n)]


def beside(cell: str, size: int, corners: bool = False) -> List[str]:
    r, c = spot(cell)
    return [name(a, b) for a in (r - 1, r, r + 1) for b in (c - 1, c, c + 1)
            if (a, b) != (r, c) and 0 <= a < size and 0 <= b < size and (corners or a == r or b == c)]


def cells(size: int) -> List[str]:
    return [name(r, c) for r in range(size) for c in range(size)]


def places(size: int, n: int) -> List[List[str]]:
    """Every way a ship of n cells can lie on an empty board."""
    out = [[name(r, c + i) for i in range(n)] for r in range(size) for c in range(size - n + 1)]
    return out + [[name(r + i, c) for i in range(n)] for r in range(size - n + 1) for c in range(size)]


def scatter(size: int, touch: bool, rng: random.Random) -> List[Dict[str, Any]]:
    """The whole fleet at random."""
    while True:
        out, full = [], set()
        for ship, n in FLEETS[size]:
            free = [p for p in places(size, n) if not full.intersection(p)]
            if not free:
                break
            at = rng.choice(free)
            out.append({"name": ship, "cells": at})
            full.update(at)
            if not touch:
                full.update(x for c in at for x in beside(c, size, True))
        else:
            return out


def _and(items: List[str], word: str = "and") -> str:
    return items[0] if len(items) == 1 else f"{', '.join(items[:-1])} {word} {items[-1]}"


class Battleship(Game):
    id = "battleship"
    keeps_plan = False
    name = "Battleship"
    blurb = "Hide your fleet, then hunt theirs down shot by shot."
    category = "Strategy"
    rules = ("Each player hides a fleet on their own sea: ships lie across or down, never diagonally, and don't overlap. Then you take turns naming a cell of the other sea, like B7. "
             "You're told whether it's a hit or a miss, and when every cell of a ship has been hit it's sunk and you're told which one it was. Whoever sinks the whole fleet first wins. "
             "The fleet: carrier 5 cells, battleship 4, cruiser 3, submarine 3, destroyer 2 (the small sea has no carrier).")
    options = (
        Option("size", "Sea", ((10, "10 by 10, five ships"), (8, "8 by 8, four ships (quick)")), 10),
        Option("touch", "Ships may touch", ((True, "Yes"), (False, "No, not even at the corners")), True),
        Option("salvo", "Shots", ((False, "One a turn"), (True, "Salvo: one for every ship you have left")), False),
        Option("again", "After a hit", ((False, "The other player's turn"), (True, "You shoot again")), False),
    )
    assist = "a calculator that counts where their ships can still be"
    hidden = True
    reply_tokens = 260
    spoken = "fire at B7"

    # ---- rules ----
    def setup(self, seats, opts, teams, rng):
        return {"size": opts["size"], "touch": opts["touch"], "salvo": opts["salvo"], "again": opts["again"], "phase": "place", "to": 0, "won": None,
                "ships": [None, None], "shots": [[], []], "last": None, "turns": 0}

    def turn(self, s):
        return [i for i in (0, 1) if s["ships"][i] is None] if s["phase"] == "place" else [s["to"]] if s["won"] is None else []

    @staticmethod
    def _sunk(s, seat) -> List[str]:
        """Which of this seat's ships are gone."""
        hit = {x["at"] for x in s["shots"][1 - seat] if x["hit"]}
        return [x["name"] for x in s["ships"][seat] or [] if hit.issuperset(x["cells"])]

    def _afloat(self, s, seat) -> int:
        return len(FLEETS[s["size"]]) - len(self._sunk(s, seat))

    def legal(self, s, seat):
        if seat not in self.turn(s):
            return []
        if s["phase"] == "place" or s["salvo"]:
            return None
        done = {x["at"] for x in s["shots"][seat]}
        return [{"type": "fire", "at": [c]} for c in cells(s["size"]) if c not in done]

    def play(self, s, seat, action, rng, now):
        kind = action["type"]
        if s["phase"] == "place":
            if kind == "random":
                ships = scatter(s["size"], s["touch"], rng)
            elif kind == "place":
                ships = self._placed(s, action["ships"])
            else:
                raise Illegal("Place your fleet first.")
            s["ships"][seat] = ships
            out = [event("placed", f"{{{seat}}} has hidden the fleet.", seat)]
            if None not in s["ships"]:
                s["phase"] = "fire"
                out.append(event("start", f"Both fleets are at sea. {{{s['to']}}} shoots first."))
            return out
        if kind != "fire":
            raise Illegal("The fleets are placed. Name a cell to shoot at.")
        return self._fire(s, seat, action["at"])

    @staticmethod
    def _placed(s, given) -> List[Dict[str, Any]]:
        """The fleet as it was asked for, or everything that's wrong with it at once."""
        size, fleet = s["size"], dict(FLEETS[s["size"]])
        if not isinstance(given, list) or len(given) > 12:
            raise Illegal("I can't read that fleet.")
        out, wrong, where = {}, [], {}
        for x in given:
            ship, way = x["name"], x["way"]
            if ship not in fleet or way not in ("across", "down"):
                raise Illegal("I can't read that fleet.")
            if ship in out:
                raise Illegal(f"The {ship} is there twice.")
            at = cell_of(x["at"], size)
            spots = line(at, way, fleet[ship])
            if max(max(p) for p in spots) >= size:
                last = name(size - 1, spot(at)[1]) if way == "down" else name(spot(at)[0], size - 1)
                wrong.append(f"the {ship} needs {fleet[ship]} cells and runs off the board from {at} {way} (the last cell there is {last})")
                out[ship] = []
                continue
            out[ship] = [name(*p) for p in spots]
        if missing := [n for n in fleet if n not in out]:
            wrong.append(f"the {_and(missing)} {'is' if len(missing) == 1 else 'are'} missing")
        for ship, at in out.items():
            for other in dict.fromkeys(where[c] for c in at if c in where):
                wrong.append(f"the {ship} and the {other} overlap at {_and([c for c in at if where.get(c) == other])}")
            if not s["touch"]:
                for other in dict.fromkeys(where[n] for c in at if c not in where for n in beside(c, size, True) if n in where):
                    if not any(where.get(c) == other for c in at):
                        wrong.append(f"the {ship} touches the {other}, and ships may not touch")
            where.update({c: ship for c in at if c not in where})
        if wrong:
            text = "; ".join(wrong)
            raise Illegal(text[0].upper() + text[1:] + ".")
        return [{"name": n, "cells": out[n]} for n in fleet]

    def shots_due(self, s, seat) -> int:
        left = s["size"] ** 2 - len(s["shots"][seat])
        return min(left, self._afloat(s, seat)) if s["salvo"] else 1

    def _fire(self, s, seat, at):
        at = [at] if isinstance(at, str) else at
        due, foe, done = self.shots_due(s, seat), 1 - seat, {x["at"] for x in s["shots"][seat]}
        if not isinstance(at, list) or len(at) != due:
            raise Illegal(f"You have {due} shots this turn: name {due} different cells." if due > 1 else "Name one cell to shoot at.")
        at = [cell_of(c, s["size"]) for c in at]
        for c in at:
            if c in done:
                raise Illegal(f"You've shot at {c} already.")
        if len(set(at)) < len(at):
            raise Illegal("Every shot has to go somewhere else.")
        before, had = self._sunk(s, foe), any(x["hit"] for x in s["shots"][seat])
        hits, sunk = [], []
        for c in at:
            ship = next((x["name"] for x in s["ships"][foe] if c in x["cells"]), "")
            s["shots"][seat].append({"at": c, "hit": bool(ship)})
            if ship:
                hits.append(c)
                gone = [n for n in self._sunk(s, foe) if n not in before and n not in sunk]
                sunk += gone
        s["last"], s["turns"] = {"seat": seat, "at": at}, s["turns"] + 1
        left = self._afloat(s, foe)
        missed = [c for c in at if c not in hits]
        text = f"{{{seat}}} shoots at {_and(at)}: " + ("a miss" if not hits else "a hit" if due == 1 else f"{_and(hits)} hit" if missed else "all hits" if len(hits) > 1 else "a hit")
        text += f", and {{{foe}}}'s {_and(sunk)} {'is' if len(sunk) == 1 else 'are'} sunk!" if sunk else "." if not hits else "!"
        big = 0
        if left == 0:
            s["won"], big = seat, 2
            text += " That was the last ship."
        elif sunk:
            big = 2 if left == 1 else 1
            text += " One ship left." if left == 1 else ""
        elif hits and not had:
            big = 1
        if s["won"] is None and not (s["again"] and hits):
            s["to"] = foe
        return [event("sunk" if sunk else "hit" if hits else "miss", text, seat, big, at=at, hits=hits, ships=sunk)]

    def over(self, s):
        if s["won"] is None:
            return None
        left = self._afloat(s, s["won"])
        return {"winners": [s["won"]], "why": f"the whole fleet sunk with {len(s['shots'][s['won']])} shots", "scores": {str(s["won"]): left, str(1 - s["won"]): 0}}

    def view(self, s, seat):
        end = s["won"] is not None
        sunk = [[x for x in s["ships"][i] or [] if x["name"] in self._sunk(s, i)] for i in (0, 1)]
        return {**{k: s[k] for k in ("size", "touch", "salvo", "again", "phase", "to", "won", "shots", "last", "turns")},
                "fleet": [{"name": n, "size": k} for n, k in FLEETS[s["size"]]], "placed": [x is not None for x in s["ships"]], "sunk": sunk,
                "due": self.shots_due(s, s["to"]) if s["phase"] == "fire" and not end else 0,
                "ships": [s["ships"][i] if end or i == seat else None for i in (0, 1)]}

    def chance(self, view, seat, rng):
        if view["phase"] == "place":
            return {"type": "random"}
        done = {x["at"] for x in view["shots"][seat]}
        return {"type": "fire", "at": rng.sample([c for c in cells(view["size"]) if c not in done], view["due"])}

    def secrets(self, s, seat):
        """Where her ships are, as long as they haven't been hit there."""
        if not s["ships"][seat] or s["won"] is not None:
            return []
        hit = {x["at"] for x in s["shots"][1 - seat]}
        return [c for x in s["ships"][seat] for c in x["cells"] if c not in hit]

    # ---- what can be worked out from the shots ----
    @staticmethod
    def _open(view, seat) -> List[str]:
        """Hits on ships that aren't sunk yet."""
        gone = {c for x in view["sunk"][1 - seat] for c in x["cells"]}
        return [x["at"] for x in view["shots"][seat] if x["hit"] and x["at"] not in gone]

    @staticmethod
    def _empty(view, seat) -> set:
        """Cells where no ship that's still afloat can be: misses, sunk ships, and their neighbours when ships may not touch."""
        gone = {c for x in view["sunk"][1 - seat] for c in x["cells"]}
        out = {x["at"] for x in view["shots"][seat] if not x["hit"]} | gone
        if not view["touch"]:
            out |= {n for c in gone for n in beside(c, view["size"], True)}
            for c in Battleship._open(view, seat):                                # a hit has no other ship at its corners, and its own can't be there
                r, k = spot(c)
                out |= {n for n in beside(c, view["size"], True) if spot(n)[0] != r and spot(n)[1] != k}
        return out

    def possible(self, view, seat) -> List[Tuple[str, List[str]]]:
        """Every place a ship that's afloat could still lie."""
        gone, empty = {x["name"] for x in view["sunk"][1 - seat]}, self._empty(view, seat)
        return [(f["name"], p) for f in view["fleet"] if f["name"] not in gone for p in places(view["size"], f["size"]) if not empty.intersection(p)]

    def _rows(self, view, seat) -> List[str]:
        """Open hits in one line, for her: "B4 and B5 (in a row); next to them B3, B6"."""
        size, hits, out = view["size"], set(self._open(view, seat)), []
        done = {x["at"] for x in view["shots"][seat]}
        free = lambda cs: [c for c in cs if c not in done]                               # noqa: E731
        left = sorted(hits, key=spot)
        while left:
            group, todo = [], [left[0]]
            while todo:
                c = todo.pop()
                if c in left:
                    left.remove(c)
                    group.append(c)
                    todo += [n for n in beside(c, size) if n in left]
            group.sort(key=spot)
            rows, cols = {spot(c)[0] for c in group}, {spot(c)[1] for c in group}
            around = sorted({n for c in group for n in free(beside(c, size))}, key=spot)
            text = _and(group)
            if len(group) > 1 and (len(rows) == 1 or len(cols) == 1):
                ends = [n for n in around if (spot(n)[0] in rows if len(rows) == 1 else spot(n)[1] in cols)]
                rest = [n for n in around if n not in ends]
                text += f" (in line {'across' if len(rows) == 1 else 'down'}); free at the ends of that line: {', '.join(ends) or 'none'}; free beside it: {', '.join(rest) or 'none'}"
            else:
                text += f"; free cells next to {'it' if len(group) == 1 else 'them'}: {', '.join(around) or 'none'}"
            out.append(text)
        return out

    # ---- a sister's turn ----
    def brief(self, view, seat):
        size, end = view["size"], name(view["size"] - 1, view["size"] - 1)
        grid = f"The sea is {size} by {size}: rows A to {end[0]} from top to bottom, columns 1 to {size} from left to right."
        if view["phase"] == "place":
            if view["placed"][seat]:
                return "Your fleet is hidden. The other player is still placing theirs."
            late = {k: (chr(65 + size - k), size - k + 1) for k in sorted({f["size"] for f in view["fleet"]})}
            return "\n".join([grid, "Hide your fleet. A ship lies across (to the right from its first cell) or down (from its first cell).",
                              "Ships: " + ", ".join(f"{f['name']} {f['size']} cells" for f in view["fleet"]) + ".",
                              "To fit: " + "; ".join(f"a ship of {k} going across starts at column {c} at most, going down at row {r} at most" for k, (r, c) in late.items()) + ".",
                              "Ships may touch, but not overlap." if view["touch"] else "Ships may not overlap or touch, not even at the corners.",
                              "You may also write: random"])
        foe, mine = 1 - seat, view["ships"][seat]
        hit = {x["at"] for x in view["shots"][foe]}
        state = [f"{x['name']} " + ("sunk" if x["name"] in [y["name"] for y in view["sunk"][seat]] else f"hit {n} of {len(x['cells'])}" if (n := len(hit.intersection(x["cells"]))) else "untouched") for x in mine]
        gone = view["sunk"][foe]
        left = [f for f in view["fleet"] if f["name"] not in [x["name"] for x in gone]]
        afloat = [f"{f['name']} ({f['size']} cells)" for f in left]
        shots = {x["at"]: "x" if x["hit"] else "o" for x in view["shots"][seat]}
        shots.update({c: "#" for x in gone for c in x["cells"]})
        out = [grid, f"Your own fleet: {', '.join(state)}. They have shot {len(hit)} times.",
               f"Your shots so far: {len(view['shots'][seat])}. You sank: {', '.join(x['name'] for x in gone) or 'nothing yet'}. Still afloat over there: {', '.join(afloat)}."]
        if rows := self._rows(view, seat):
            out.append("Hits on ships that aren't sunk: " + ". ".join(rows) + ".")
        elif view["shots"][seat]:
            out.append("There's no hit left to follow up: every ship you hit is sunk, so look for a new one.")
        if view["shots"][seat]:
            out.append("Their sea (x hit, # sunk, o miss, . not shot at):\n   " + " ".join(str(c + 1) for c in range(size)) + "\n"
                       + "\n".join(f"{chr(65 + r)}  " + " ".join(shots.get(name(r, c), ".") for c in range(size)) for r in range(size)))
        fits = {c for _, p in self.possible(view, seat) for c in p}
        if dead := [c for c in cells(size) if c not in fits and c not in shots]:
            out.append(f"No ship fits any more at: {', '.join(dead[:40])}.")
            fits_not = set(dead)
        else:
            fits_not = set()
        if view["shots"][seat]:                             # a 12B model reads a list better than a grid
            free = [" ".join(name(r, c) for c in range(size) if name(r, c) not in shots and name(r, c) not in fits_not) for r in range(size)]
            out.append("Cells you can still shoot at: " + "; ".join(x for x in free if x) + ".")
        if not view["touch"]:
            out.append("Ships never touch each other.")
        if view["to"] == seat and view["due"] > 1:
            out.append(f"You have {view['due']} shots now, one for every ship you have left.")
        return "\n".join(out)

    def instead(self, view, seat):
        if view["phase"] != "fire" or not view["shots"][seat]:
            return ""
        done, near = {x["at"] for x in view["shots"][seat]}, self._rows(view, seat)
        rows = [" ".join(c for c in (name(r, k) for k in range(view["size"])) if c not in done) for r in range(view["size"])]
        return (f"Your open hits: {'. '.join(near)}. " if near else "") + f"Only these cells are left: {'; '.join(x for x in rows if x)}. "

    def how(self, view, seat):
        if view["phase"] == "place":
            return "one ship per line with its name, first cell and across or down, for all " + str(len(view["fleet"])) + " ships, like: cruiser C2 down"
        return f"{view['due']} different cells you haven't shot at, like: " + ", ".join(("B7", "E3", "H8", "C1", "G5")[:view["due"]]) if view["due"] > 1 else "one cell from the list of cells you can still shoot at"

    def read(self, text, view, seat):
        text = str(text)[:1500]
        if view["phase"] == "place":
            ships = self._fleet_in(text, view)
            if not ships:
                if re.search(r"\brandom(?:ly)?\b", text, re.I):
                    return {"type": "random"}
                raise Illegal("Write one line for each ship: its name, its first cell, and across or down.")
            return {"type": "place", "ships": ships}
        found = [f"{a.upper()}{int(n)}" for a, n in re.findall(r"(?<![A-Za-z])([A-Za-z])[ \-]?(\d{1,2})(?!\d)", text)]
        if not found:
            raise Illegal("Name a cell by its letter and number, like B7.")
        return {"type": "fire", "at": list(dict.fromkeys(found))[:max(1, view["due"])]}

    @staticmethod
    def _fleet_in(text: str, view) -> List[Dict[str, str]]:
        names = [f["name"] for f in view["fleet"]]
        size = {f["name"]: f["size"] for f in view["fleet"]}
        marks = list(re.finditer(rf"\b({'|'.join(names)})\b", text, re.I))
        out: Dict[str, Dict[str, str]] = {}
        for m, end in zip(marks, [x.start() for x in marks[1:]] + [len(text)]):
            ship, bit = m.group(1).lower(), text[m.end():end]
            at = re.findall(r"(?<![A-Za-z])([A-Za-z])[ \-]?(\d{1,2})(?!\d)", bit)
            way = next((w for w in re.findall(r"[a-z]+", bit.lower()) if w in ACROSS + DOWN), "")
            if not at or ship in out:
                continue
            first = f"{at[0][0].upper()}{int(at[0][1])}"
            if len(at) > 1:                                                             # "C2 to C4", or every cell written out
                a, b = sorted(((ord(x.upper()) - 65, int(n) - 1) for x, n in (at[0], at[-1])))
                if (a[0] == b[0]) == (a[1] == b[1]) or max(b[0] - a[0], b[1] - a[1]) + 1 != size[ship]:
                    raise Illegal(f"The {ship} has {size[ship]} cells in a straight line, and {name(*a)} to {name(*b)} isn't that.")
                first, way = name(*a), "across" if a[0] == b[0] else "down"
            if not way:
                raise Illegal(f"Say whether the {ship} lies across or down from {first}.")
            out[ship] = {"name": ship, "at": first, "way": "across" if way in ACROSS else "down"}
        return list(out.values())

    def heard(self, text, view, seat):
        low = text.lower().strip(" .,!?\"'")
        if view["phase"] == "place":
            return {"type": "random"} if re.fullmatch(r"(?:please )?(?:place|put|hide|set up) (?:my |the |all my )?(?:ships|fleet)(?: down)? (?:at random|randomly|anywhere)", low) else None
        if view["won"] is not None:
            return None
        verb = re.match(r"(?:(?:ok(?:ay)?|um|well|then|now),? )*(?:(?:i'?ll |i |let'?s |i'?m going to )?(?:fire|shoot|shot|aim|target|bomb|attack)(?: at| on)?(?: cell| square)?|(?:i'?ll )?(?:go|try)(?: for| with)?)[:,]? ", low)
        rest = low[verb.end():] if verb else low
        out = []
        for bit in re.split(r"\s*,\s*(?:and )?|\s+and\s+", rest):
            m = re.fullmatch(r"([a-z]+)[ \-]?(\d{1,2}|[a-z]+)", bit)
            if not m or not bit:
                return None
            a, n = m.groups()
            if n.isalpha():                                                             # "to" and "for" could be anything
                n = "" if " " not in bit and "-" not in bit or n in ("to", "too", "for", "won", "ate") else str(NUMBERS.get(n, ""))
            row = a if len(a) == 1 else RADIO.get(a, "")
            if not n or not row or (len(a) == 1 and not verb and (" " in bit and a in "ai" or not m.group(2).isdigit())):
                return None
            r, c = ord(row) - 97, int(n)
            if r >= view["size"] or not 1 <= c <= view["size"]:
                return None
            out.append(name(r, c - 1))
        return {"type": "fire", "at": out} if out and len(set(out)) == len(out) == max(1, view["due"]) else None

    # ---- computer opponent: only its own view ----
    def chances(self, view, seat) -> Dict[str, float]:
        """How many ways of placing the ships that are afloat cover each free cell. With open hits, only ways through them count, the more hits the better."""
        hits, out = set(self._open(view, seat)), {}
        for _, p in self.possible(view, seat):
            n = sum(c in hits for c in p)
            if hits and not n:
                continue
            for c in p:
                if c not in hits:
                    out[c] = out.get(c, 0.0) + (20.0 ** (n - 1) if n else 1.0)
        return out

    def _aim(self, view, seat, rng, sharp: bool, n: int) -> List[str]:
        """The best n cells to shoot at. sharp: count every possible place; else follow up hits and search on a checkerboard."""
        size, done = view["size"], {x["at"] for x in view["shots"][seat]}
        free = [c for c in cells(size) if c not in done]
        hits, odds = set(self._open(view, seat)), self.chances(view, seat)
        everywhere: Dict[str, float] = {}
        for _, p in self.possible(view, seat):
            for c in p:
                everywhere[c] = everywhere.get(c, 0.0) + 1.0
        least = min((f["size"] for f in view["fleet"] if f["name"] not in [x["name"] for x in view["sunk"][1 - seat]]), default=2)
        if sharp:
            score = {c: (odds.get(c, 0.0) * 1000 if hits else 0.0) + everywhere.get(c, 0.0) for c in free}
        else:
            score = {}
            for c in free:
                r, k = spot(c)
                near = [h for h in beside(c, size) if h in hits]
                inline = any(name(2 * spot(h)[0] - r, 2 * spot(h)[1] - k) in hits for h in near if min(2 * spot(h)[0] - r, 2 * spot(h)[1] - k) >= 0)
                score[c] = (100.0 if near else 0.0) + (100.0 if inline else 0.0) + (10.0 if (r + k) % least == 0 else 0.0) + (5.0 if c in everywhere else 0.0)
        out: List[str] = []
        while len(out) < n:
            best = max(score[c] for c in free if c not in out)
            pick = rng.choice([c for c in free if c not in out and score[c] >= best * (0.97 if sharp and not hits else 1)])
            out.append(pick)
            if n > 1:                                                                   # a salvo is spread out: the cells beside a shot tell less
                for c in beside(pick, size):
                    if c in score:
                        score[c] *= 0.75
        return out

    def whole_fleets(self, view, seat, rng, seconds: float) -> Dict[str, float]:
        """How likely each free cell is a hit, from many whole fleets that fit everything seen so far. chances() looks at one ship at a
        time; here no two ships share a cell and every open hit belongs to one of them. A fleet drawn step by step counts for as many
        as there were choices on the way, so every fleet that's possible weighs the same."""
        size = view["size"]
        bit = {c: 1 << i for i, c in enumerate(cells(size))}
        mask = lambda cs: sum(bit[c] for c in cs)                                        # noqa: E731
        hits = mask(self._open(view, seat))
        ships: Dict[str, List[Tuple[int, int]]] = {}
        for ship, p in self.possible(view, seat):
            m = mask(p)
            if m & ~hits:                                                               # hit from end to end, it would have been called sunk
                ships.setdefault(ship, []).append((m, m if view["touch"] else m | mask({n for c in p for n in beside(c, size, True)})))
        score: Dict[int, float] = {}
        drawn, until = 0, time.perf_counter() + seconds * core.THINK
        while drawn < 150 or time.perf_counter() < until:
            drawn += 1
            todo, open_, full, near, weight = dict(ships), hits, 0, 0, 1.0
            while todo:
                if open_:
                    one = open_ & -open_                                                # exactly one of the ships lies on this hit
                    can = [(k, x) for k, xs in todo.items() for x in xs if x[0] & one and not x[0] & near]
                else:
                    k = next(iter(todo))
                    can = [(k, x) for x in todo[k] if not x[0] & near]
                if not can:
                    weight = 0.0
                    break
                k, (m, wide) = can[int(rng.random() * len(can))]
                weight *= len(can)
                full, near, open_ = full | m, near | wide, open_ & ~m
                del todo[k]
            if weight and not open_:
                score[full] = score.get(full, 0.0) + weight
        done, all_ = {x["at"] for x in view["shots"][seat]}, sum(score.values())
        return {c: sum(w for m, w in score.items() if m & b) / all_ for c, b in bit.items() if c not in done} if all_ else {}

    def pro(self, view, seat, rng):
        if view["phase"] == "place":
            return self.bot(view, seat, "hard", rng)
        odds = self.whole_fleets(view, seat, rng, 1.0)
        if not odds:
            return self.bot(view, seat, "hard", rng)
        return {"type": "fire", "at": sorted(odds, key=lambda c: -odds[c])[:max(1, view["due"])]}

    def bot(self, view, seat, level, rng):
        size = view["size"]
        if view["phase"] == "place":
            fleets = [scatter(size, view["touch"], rng) for _ in range(12 if level == "hard" else 1)]
            if level == "hard":                                                         # most people start in the middle, so not there, and not in one heap
                blank = {**view, "shots": [[], []], "sunk": [[], []]}
                odds = self.chances(blank, seat)
                heap = lambda f: sum(n in {c for y in f if y is not x for c in y["cells"]} for x in f for c in x["cells"] for n in beside(c, size))        # noqa: E731
                fleets.sort(key=lambda f: sum(odds[c] for x in f for c in x["cells"]) + 12 * heap(f))
            return {"type": "place", "ships": [{"name": x["name"], "at": x["cells"][0], "way": "across" if x["cells"][0][0] == x["cells"][1][0] else "down"}
                                               for x in rng.choice(fleets[:3])]}
        n, done = max(1, view["due"]), {x["at"] for x in view["shots"][seat]}
        if level != "easy":
            return {"type": "fire", "at": self._aim(view, seat, rng, level == "hard", n)}
        free = [c for c in cells(size) if c not in done]
        near = [c for c in free if any(h in self._open(view, seat) for h in beside(c, size))]
        out: List[str] = []
        while len(out) < n:
            pool = [c for c in (near if near and rng.random() < 0.7 else free) if c not in out] or [c for c in free if c not in out]
            out.append(rng.choice(pool))
        return {"type": "fire", "at": out}

    def hint(self, view, seat, rng):
        if view["phase"] == "place":
            return "it only helps with shooting."
        hits, odds = self._open(view, seat), self.chances(view, seat)
        best = sorted(odds, key=lambda c: (-odds[c], c))[:6]
        if hits:
            top = odds[best[0]] if best else 1
            return "likeliest to hit next to what you've found: " + ", ".join(f"{c} (weight {round(100 * odds[c] / top)})" for c in best) + "."
        return "ways a ship could still lie over a cell: " + ", ".join(f"{c} {round(odds[c])}" for c in best) + "."

    # ---- the rest ----
    def feats(self, s, seat):
        if s["won"] != seat:
            return []
        shots, need = s["shots"][seat], sum(n for _, n in FLEETS[s["size"]])
        out = ["Not one ship lost"] if not self._sunk(s, seat) else []
        if need / len(shots) >= 0.5:
            out.append("Sharpshooter")
        if self._afloat(s, seat) == 1:
            hit = {x["at"] for x in s["shots"][1 - seat]}
            if sum(c not in hit for x in s["ships"][seat] for c in x["cells"]) == 1:
                out.append("Last plank")
        first = s["shots"][seat][0]
        if first["hit"]:
            out.append("First shot, first hit")
        return out

    def false_claim(self, line, view, seat):
        if seat is None or view["phase"] == "place" or view["won"] is not None or "?" in line or re.search(r"\b(?:if|when|once|until|almost|nearly|haven't|not|didn't|never|gonna|going to|will|think|bet|about to|soon|next|wish|hope)\b|'ll", line):
            return False
        ships = "|".join(f["name"] for f in view["fleet"])
        gone = [[x["name"] for x in view["sunk"][i]] for i in (seat, 1 - seat)]
        if (m := re.search(rf"\b(?:sank|sunk|got|destroyed|took out) your ({ships})\b", line) or re.search(rf"\byour ({ships}) (?:is|has) (?:sunk|gone|down|been sunk)\b(?! (?:quiet|silent|to|there|in|for|somewhere|here))", line)) and m.group(1) not in gone[1]:
            return True
        if (m := re.search(rf"\b(?:sank|sunk|got|destroyed|took out) my ({ships})\b", line) or re.search(rf"\bmy ({ships}) (?:is|has) (?:sunk|gone|down|been sunk)\b(?! (?:quiet|silent|to|there|in|for|somewhere|here))", line)) and m.group(1) not in gone[0]:
            return True
        for who, i in (("your", 1), ("my", 0)):
            if re.search(rf"\ball (?:of )?{who} ships are (?:gone|sunk|down)\b|\b{who} (?:whole |entire )?fleet is (?:gone|sunk|down)\b", line) and len(gone[i]) < len(view["fleet"]):
                return True
        m = re.search(rf"\byou (?:just )?hit my ({ships})\b", line)
        if m:
            at = {x for y in view["ships"][seat] or [] if y["name"] == m.group(1) for x in y["cells"]}
            return not at & {x["at"] for x in view["shots"][1 - seat]}
        if m := re.search(r"\b(i|you)(?:'ve| have|'ve got| have got| still have| only have)? (?:got |only |still )*(\w+) ships? (?:left|afloat)\b", line):
            n = number_in(m.group(2))
            return n is not None and n != len(view["fleet"]) - len(gone[0 if m.group(1) == "i" else 1])
        if view["last"] and re.search(r"\b(?:that's a|direct) hit\b", line):
            return not any(x["hit"] for i in (0, 1) for x in view["shots"][i][-max(1, len(view["last"]["at"])):])
        return False


GAME = Battleship()
