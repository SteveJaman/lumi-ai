"""Liar's Dice: everybody rolls in secret, and the bids about all the dice on the table have to keep rising until somebody
says "liar".

A bid is a number of dice and a face. The next bid needs more dice, or the same number of a higher face. With wild ones, a one
counts as any face; a bid on ones themselves takes half as many dice (rounded up), and coming back from ones takes twice as
many and one more. Nobody may open on ones then: that would leave the next player hardly any raise.
After a call all dice lie open for a few seconds (stage "show"), and then the clock starts the next round.
"""

from __future__ import annotations

import math
import random
import re
import time
from collections import Counter
from functools import lru_cache
from typing import Any, Dict, List, Optional, Tuple

from modules.gameroom import core
from modules.gameroom.core import Game, Illegal, Option, event, whole

WORDS = ("no one two three four five six seven eight nine ten eleven twelve thirteen fourteen fifteen sixteen seventeen eighteen nineteen twenty "
         "twenty-one twenty-two twenty-three twenty-four twenty-five twenty-six twenty-seven twenty-eight twenty-nine thirty").split()
FACES = {"one": 1, "ones": 1, "ace": 1, "aces": 1, "two": 2, "twos": 2, "three": 3, "threes": 3, "four": 4, "fours": 4, "five": 5, "fives": 5, "six": 6, "sixes": 6}
COUNTS = {**{w: i for i, w in enumerate(WORDS) if i}, "a": 1, "won": 1, "to": 2, "too": 2, "for": 4, "ate": 8}


def said(q: int, f: int) -> str:
    """five 4s: the number as a word and the face as a figure, so they can't be mixed up."""
    return f"{WORDS[q] if q < len(WORDS) else q} {f}{'' if q == 1 else 's'}"


def dice_word(n: int) -> str:
    return "a die" if n == 1 else f"{WORDS[n]} dice"


def matching(dice: List[int], f: int, wild: bool) -> int:
    return sum(d == f or (wild and d == 1) for d in dice)


def lowest(bid: Optional[List[int]], f: int, total: int, wild: bool) -> Optional[int]:
    """The fewest dice of this face that beat the bid, or None when it can't be bid."""
    if bid is None:
        return None if wild and f == 1 else 1
    n, g = bid[0], bid[1]
    if wild and f == 1:
        q = n + 1 if g == 1 else (n + 1) // 2
    elif wild and g == 1:
        q = 2 * n + 1
    else:
        q = n if f > g else n + 1
    return q if q <= total else None


@lru_cache(maxsize=None)
def tail(k: int, n: int, third: bool) -> float:
    """The chance of k or more hits among n dice, each 1 in 3 (wild ones help) or 1 in 6."""
    if k <= 0:
        return 1.0
    p = 1 / 3 if third else 1 / 6
    return sum(math.comb(n, i) * p ** i * (1 - p) ** (n - i) for i in range(k, n + 1))


def holds(q: int, f: int, mine: List[int], hidden: int, wild: bool) -> float:
    """The chance that a bid is true. mine[f]: how many of my dice count for face f."""
    return tail(q - mine[f], hidden, wild and f != 1)


def exactly(q: int, f: int, mine: List[int], hidden: int, wild: bool) -> float:
    return holds(q, f, mine, hidden, wild) - holds(q + 1, f, mine, hidden, wild) if q >= mine[f] else 0.0


def tally(dice: List[int], wild: bool) -> List[int]:
    ones = dice.count(1)
    return [0, ones] + [dice.count(f) + (ones if wild else 0) for f in range(2, 7)]


def steady(bid, mine: List[int], hidden: int, total: int, wild: bool, rng: random.Random) -> Any:
    """What a sensible player does: raise while that's safer than calling, on what they hold, with a bluff now and then.
    A (number, face), or None to call. Also plays everybody's part when the hard one thinks ahead."""
    if bid is None:
        f = max(range(2 if wild else 1, 7), key=lambda x: mine[x] + rng.random() * (2.2 if rng.random() < 0.15 else 0.6))
        return max(1, min(total, int(mine[f] + rng.uniform(0.25, 0.9) * hidden * (1 / 3 if wild and f != 1 else 1 / 6) + 0.5))), f
    best, sure = None, -1.0
    bluff = rng.random() < 0.12
    for f in range(1, 7):
        q = lowest(bid, f, total, wild)
        if q is not None:
            p = holds(q, f, mine, hidden, wild)
            x = rng.random() * 0.6 + p * 0.4 if bluff and p > 0.12 else p + rng.random() * 0.08
            if x > sure:
                best, sure, real = (q, f), x, p
    if best is None:
        return None
    if bluff:
        real = max(real, 0.45)
    if (1 - real) * 0.6 > holds(bid[0], bid[1], mine, hidden, wild) + rng.uniform(-0.06, 0.06):
        return None
    if real > 0.85 and best[0] < total and rng.random() < 0.4 and holds(best[0] + 1, best[1], mine, hidden, wild) > 0.6:
        return best[0] + 1, best[1]
    return best


class LiarsDice(Game):
    id = "liars_dice"
    name = "Liar's Dice"
    blurb = "Hidden dice, rising bids, and somebody is lying about what's under the cups."
    category = "Cards and dice"
    rules = ("Everybody rolls in secret and sees only their own dice. In turn you bid how many dice of one face there are under all the cups together, like five 4s. "
             "Each bid must be higher: more dice, or as many dice of a higher face. Or you call the last bid a lie. Then all dice are shown: if there are at least as many as "
             "were bid, the caller loses a die, otherwise the bidder does. Without dice you're out; the last one with dice wins. "
             "If ones are wild, a one counts as every face. A bid on ones themselves then needs only half as many dice (rounded up), after a bid on ones the next bid on another face "
             "needs twice as many and one more, and you can't open a round on ones. "
             "If spot on is allowed, you can also say that the last bid is exactly right: if so, everybody else loses a die, if not, you do. Bluffing about your dice is part of the game.")
    seats = (2, 6)
    options = (Option("dice", "Dice each", ((3, "3, a short match"), (5, "5")), 5),
               Option("wild", "Ones", ((True, "Wild: they count as any face"), (False, "Just ones")), True),
               Option("spot", "Spot on", ((True, "Allowed: if exactly right, everybody else loses a die"), (False, "Not allowed")), True),
               Option("lose", "A lost call costs", (("one", "One die"), ("difference", "As many dice as the bid was off, at least one")), "one"),
               Option("timer", "Time for a turn", ((0, "No limit"), (45, "45 seconds, then you have to call")), 0))
    assist = "an odds engine that also reads the bids"
    hidden = True
    spoken = "four fives"

    # ---- rules ----
    def setup(self, seats, opts, teams, rng):
        s = {"opts": dict(opts), "left": [opts["dice"]] * seats, "dice": [], "stage": "bid", "to": 0, "bid": None, "bids": [], "round": 0, "last": None,
             "until": None, "since": 0.0, "start": 0, "winner": None, "lost": [0] * seats, "spots": [0] * seats, "caught": [0] * seats, "low": [None] * seats}
        self._roll(s, 0, rng, 0.0)
        return s

    def _clock(self, s, now):
        s["until"] = now + s["opts"]["timer"] if s["opts"]["timer"] else None

    def _roll(self, s, first, rng, now):
        s["dice"] = [sorted(rng.randint(1, 6) for _ in range(n)) for n in s["left"]]
        s.update(stage="bid", to=first, bid=None, bids=[], round=s["round"] + 1)
        self._clock(s, now)

    @staticmethod
    def _after(s, seat):
        n = len(s["left"])
        return next((x % n for x in range(seat + 1, seat + n) if s["left"][x % n]), seat)

    def turn(self, s):
        return [s["to"]] if s["stage"] == "bid" else []

    def free(self, s):
        return [i for i in range(len(s["left"]))] if s["stage"] == "show" else []

    def legal(self, s, seat):
        if seat not in self.turn(s):
            return []
        total, wild = sum(s["left"]), s["opts"]["wild"]
        out = [{"type": "bid", "n": q, "face": f} for f in range(1, 7) if (low := lowest(s["bid"], f, total, wild)) for q in range(low, total + 1)]
        if s["bid"]:
            out += [{"type": "liar"}] + ([{"type": "spot"}] if s["opts"]["spot"] else [])
        return out

    def play(self, s, seat, action, rng, now):
        kind = action.get("type")
        if s["stage"] == "show" and kind == "next":
            if now - s["since"] < 2.5:
                raise Illegal("Let the others look for a moment.")
            return self.expire(s, rng, now)
        if seat not in self.turn(s):
            raise Illegal("It isn't your turn.")
        if kind in ("liar", "spot"):
            if s["bid"] is None:
                raise Illegal("There's no bid yet: you open the round.")
            if kind == "spot" and not s["opts"]["spot"]:
                raise Illegal("Spot on isn't allowed in this match.")
            return self._show(s, seat, kind, now)
        if kind != "bid":
            raise Illegal("Bid a number of dice and a face, like five 4s, or call liar.")
        total, wild = sum(s["left"]), s["opts"]["wild"]
        q, f = whole(action.get("n"), 1, 99, "number of dice"), whole(action.get("face"), 1, 6, "face")
        if q > total:
            raise Illegal(f"There are only {total} dice in play.")
        low = lowest(s["bid"], f, total, wild)
        if low is None:
            raise Illegal("You can't open on ones when they're wild." if s["bid"] is None else f"Nobody can bid {f}s any higher now.")
        if q < low:
            raise Illegal(f"That isn't higher than {said(*s['bid'][:2])}. On {f}s it has to be at least {said(low, f)}.")
        bold = tail(q, total, wild and f != 1) < 0.1
        s["bid"] = [q, f, seat]
        s["bids"].append([q, f, seat])
        s["to"] = self._after(s, seat)
        self._clock(s, now)
        return [event("bid", f"{{{seat}}} bids {said(q, f)}.", seat, 1 if bold else 0, n=q, face=f)]

    def _show(self, s, seat, kind, now, late=False):
        q, f, by = s["bid"]
        wild = s["opts"]["wild"]
        count = sum(matching(d, f, wild) for d in s["dice"])
        cost = max(1, abs(count - q)) if s["opts"]["lose"] == "difference" else 1
        if kind == "spot":
            right = count == q
            lost = {i: 1 for i, n in enumerate(s["left"]) if n and i != seat} if right else {seat: cost}
        else:
            right = count < q
            s.setdefault("calls", [0] * len(s["left"]))[seat] += 1
            lost = {by if right else seat: cost}
        s["spots" if kind == "spot" else "caught"][seat] += right
        before = list(s["left"])
        for i, n in lost.items():
            s["left"][i] = max(0, before[i] - n)
            s["lost"][i] += before[i] - s["left"][i]
        alive = [i for i, n in enumerate(s["left"]) if n]
        for i in alive:                                    # the smallest hand against the biggest: how far behind somebody has been
            gap = [s["left"][i], max(s["left"])]
            if s["low"][i] is None or gap[0] - gap[1] < s["low"][i][0] - s["low"][i][1]:
                s["low"][i] = gap
        out = [i for i in lost if not s["left"][i]]
        s["last"] = {"kind": kind, "by": seat, "bid": [q, f, by], "count": count, "right": right, "lost": {str(i): before[i] - s["left"][i] for i in lost},
                     "out": out, "round": s["round"], "before": before}
        s["bid"], s["to"] = None, None
        if kind == "spot" and right:
            s["start"] = seat
        else:
            one = next(iter(lost))
            s["start"] = one if s["left"][one] else self._after(s, one)
        ones = sum(d.count(1) for d in s["dice"]) if wild and f != 1 else 0
        there = f"There {'is' if count == 1 else 'are'} {said(count, f)}" + (", counting the wild ones" if ones else "")
        if kind == "spot":
            first = event("spot", f"{{{seat}}} says that {{{by}}}'s bid of {said(q, f)} is spot on.", seat, 1)
            then = f"{there}. " + ("Exactly right: everybody else loses a die." if right else f"Not quite: {{{seat}}} loses {dice_word(before[seat] - s['left'][seat])}.")
        else:
            first = event("liar", (f"{{{seat}}} runs out of time and has to call {{{by}}}'s bid of {said(q, f)}." if late else f"{{{seat}}} calls {{{by}}} a liar over {said(q, f)}."), seat, 0)
            one = next(iter(lost))
            then = f"{there}. " + ("It was a lie" if right else "The bid is true") + f": {{{one}}} loses {dice_word(before[one] - s['left'][one])}."
        for i in out:
            then += f" {{{i}}} is out."
        hero = seat if right else by if kind == "liar" else None
        near = any(s["left"][i] == 1 for i in lost)
        s["since"] = now
        if len(alive) == 1:
            s["stage"], s["winner"], s["until"] = "over", alive[0], None
        else:
            s["stage"], s["until"] = "show", now + 5.5 + 0.18 * sum(before)
        return [first, event("reveal", then, hero, 2 if out or kind == "spot" and right else 1 if near or abs(count - q) >= 3 else 0, count=count, n=q, face=f, right=right)]

    def deadline(self, s):
        return s["until"]

    def expire(self, s, rng, now):
        if s["stage"] == "show":
            self._roll(s, s["start"], rng, now)
            return [event("roll", f"Round {s['round']}: everybody rolls, {{{s['to']}}} opens with {sum(s['left'])} dice in play.", None, 0)]
        if s["stage"] != "bid":
            return []
        seat = s["to"]
        if s["bid"]:
            return self._show(s, seat, "liar", now, late=True)
        f = 2 if s["opts"]["wild"] else 1
        got = self.play(s, seat, {"type": "bid", "n": 1, "face": f}, rng, now)
        got[0]["text"] = f"{{{seat}}} runs out of time and opens with {said(1, f)}."
        return got

    def over(self, s):
        if s["winner"] is None:
            return None
        n = s["left"][s["winner"]]
        return {"winners": [s["winner"]], "why": f"the last one with dice, {WORDS[n]} left", "scores": {}}

    def view(self, s, seat):
        shown = s["stage"] != "bid"
        return {"dice": [d if shown or i == seat else None for i, d in enumerate(s["dice"])],
                **{k: s[k] for k in ("opts", "left", "stage", "to", "bid", "bids", "round", "last", "winner", "start")}}

    # ---- a sister's turn ----
    @staticmethod
    def _who(view, i, seat=None):
        names = view.get("names") or []
        return "you" if i == seat else names[i] if i < len(names) else f"player {i + 1}"

    def brief(self, view, seat):
        who, left, wild = (lambda i: self._who(view, i, seat)), view["left"], view["opts"]["wild"]
        out = []
        if view["stage"] != "bid":
            x = view["last"]
            q, f, by = x["bid"]
            out.append(f"The dice are on the table. The bid was {said(q, f)} by {who(by)}, called by {who(x['by'])}; there were {said(x['count'], f)}.")
            out.append("What everybody had: " + "; ".join(f"{who(i)} {' '.join(map(str, d))}" for i, d in enumerate(view["dice"]) if d) + ".")
            out.append("Dice left now: " + ", ".join(f"{who(i)} {n}" for i, n in enumerate(left)) + ".")
            return "\n".join(out)
        mine, total = view["dice"][seat] or [], sum(left)
        rest = total - len(mine)
        out.append("Dice in play: " + f"{total} (" + ", ".join(f"{who(i)} {n}" for i, n in enumerate(left) if n) + ")." + (" Ones are wild." if wild else " Ones aren't wild."))
        if mine:
            have = tally(mine, wild)
            out.append(f"Your dice, only you see them: {' '.join(map(str, mine))}. " + ("With the wild ones you" if wild and have[1] else "You") + " hold "
                       + ", ".join(said(have[f], f) for f in range(1, 7) if have[f]) + ".")
        if view["bids"]:
            out.append("Bids this round: " + "; ".join(f"{who(b)} {said(q, f)}" for q, f, b in view["bids"][-10:]) + ".")
        else:
            out.append(f"No bids yet this round; {who(view['to'])} open{'' if view['to'] == seat else 's'} it.")
        if not mine:
            return "\n".join(out)
        pct = lambda p: "certain" if p > 0.9999 else "impossible" if p <= 0 else "under 1%" if p < 0.01 else f"{min(99, round(100 * p))}%"      # noqa: E731
        if view["bid"]:
            q, f, by = view["bid"]
            need = q - have[f]
            chance = holds(q, f, have, rest, wild)
            out.append(f"The bid to beat is {said(q, f)} by {who(by)}. " + (f"You hold {have[f] or 'none'} of those, so it needs {need} more among the {rest} dice you can't see: " if need > 0 else "Your own dice already make it true: ")
                       + f"the chance that it's true is {pct(chance)}" + (f", that it's exactly right {pct(exactly(q, f, have, rest, wild))}" if view["opts"]["spot"] else "") + ".")
        rows = []
        for f in range(1, 7):
            low = lowest(view["bid"], f, total, wild)
            if low:
                steps = [low] + ([low + 1] if low < total and (have[f] >= 1 or view["bid"] is None) else [])
                rows.append(", ".join(f"{said(q, f)} {pct(holds(q, f, have, rest, wild))}" for q in steps))
        if rows:
            out.append(("Lowest raises" if view["bid"] else "Possible opening bids") + " and the chance that each is true: " + "; ".join(rows) + ". Higher numbers are allowed too.")
        else:
            out.append("There's no higher bid left: you can only call.")
        out.append("These chances count only your own dice; what the others bid may say more.")
        return "\n".join(out)

    def how(self, view, seat):
        if view["bid"] is None:
            return "your bid, a number of dice and a face, in the form: seven 3s"
        return "a higher bid in the form: seven 3s, or liar to call the last bid a lie" + (", or spot on if you think it's exactly right" if view["opts"]["spot"] else "")

    _BID = re.compile(r"(?<![\w-])(\d{1,2}|" + "|".join(sorted(COUNTS, key=len, reverse=True)) + r")\s*(?:x|×|\*|dice of|dice showing|dice with|of|times|,|-)?\s*(?:the |a )?(?:([1-6])(?:'?s|es)?|(" + "|".join(sorted(FACES, key=len, reverse=True)) + r"))(?!\w)")

    def _bids(self, text) -> List[Tuple[int, int]]:
        return [(int(m[1]) if m[1].isdigit() else COUNTS[m[1]], int(m[2]) if m[2] else FACES[m[3]]) for m in self._BID.finditer(text)]

    def read(self, text, view, seat):
        low = text.lower().replace("’", "'").strip()
        bids = [b for b in self._bids(re.sub(r"\b(?:to|too|for|a)\b", ";", low)) if b[0]]      # written, "to" is no number
        now = tuple(view["bid"][:2]) if view["bid"] else None
        new = next((b for b in bids if b != now), None)
        spot = re.search(r"\b(?:spot[ -]?on|exact(?:ly)?)\b", low)
        liar = re.search(r"\b(?:liar|lie|lying|challenge|doubt|bluff(?:ing)?|call)\b", low)
        starts = re.match(r"\W*(?:i(?:'m| am| will|'ll)? )?(?:say |call(?:ing)? |shout )?(?:that's |it's |you're )?(?:a |the )?(?:(liar|lie|lying|challenge|doubt|call it|call(?=\W*$)|bluff)|(spot[ -]?on|exact))", low)
        if starts:
            return {"type": "spot" if starts[2] else "liar"}
        if new:
            return {"type": "bid", "n": new[0], "face": new[1]}
        if spot:
            return {"type": "spot"}
        if liar:
            return {"type": "liar"}
        if bids:
            return {"type": "bid", "n": bids[0][0], "face": bids[0][1]}
        raise Illegal("Give a number of dice and a face, like seven 3s" + (", or say liar." if view["bid"] else "."))

    def heard(self, text, view, seat):
        low = " ".join(re.sub(r"[.,!?]", " ", text.lower().replace("’", "'")).split())
        if view["bid"]:
            if re.fullmatch(r"(?:you(?:'re| are) (?:a )?)?(?:liar|lying)|(?:that's|it's) a lie|i call(?: you| it| liar| that| your bluff| bluff| the bluff)?|call(?: it| liar| bluff)|(?:i )?challenge(?: you| it| that)?|i doubt (?:it|that)", low):
                return {"type": "liar"}
            if view["opts"]["spot"] and re.fullmatch(r"(?:i (?:say|call) )?(?:(?:that's|it's) )?spot on|i (?:say|call) exact", low):
                return {"type": "spot"}
        m = re.fullmatch(r"((?:i(?:'ll)? )?(?:say|bid|raise to|raise it to|go with)|make it|i(?:'ll)? raise(?: it)? to|raise(?: it)? to|let's say)?\s*(.+)", low)
        got = self._BID.fullmatch(m[2].strip()) if m else None
        if not got:
            return None
        n = int(got[1]) if got[1].isdigit() else COUNTS[got[1]]
        many = low.endswith("s") or low.endswith("x")
        if not n or got[1] == "a" or not (many or m[1]):       # "one five" could be anything; "four fives" can't
            return None
        return {"type": "bid", "n": n, "face": int(got[2]) if got[2] else FACES[got[3]]}

    # ---- computer opponent ----
    def _worlds(self, view, seat, rng):
        """The others' dice as they could be, made likelier when they fit what each of them has bid."""
        wild, left = view["opts"]["wild"], view["left"]
        told = {}
        for q, f, by in view["bids"]:
            if by != seat:
                told.setdefault(by, []).append(f)
        pool = {}
        for i, n in enumerate(left):
            if i != seat and n:
                hands, weights = [], []
                for _ in range(90 if i in told else 40):
                    t = tally([rng.randint(1, 6) for _ in range(n)], wild)
                    w = 1.0
                    for f in told.get(i, ())[-3:]:
                        e = [math.exp(1.3 * x) for x in t[1:]]
                        w *= 0.05 + 0.7 * e[f - 1] / sum(e)
                    hands.append(t)
                    weights.append(w)
                pool[i] = (hands, weights)
        return pool

    def weigh(self, view, seat, seconds, rng) -> List[Tuple[float, Any]]:
        """[(dice won or lost on average, move)], best first: each move tried on many possible tables, played on by steady()."""
        wild, left, total, bid = view["opts"]["wild"], view["left"], sum(view["left"]), view["bid"]
        mine, rest = tally(view["dice"][seat], wild), total - left[seat]
        alive = [i for i, n in enumerate(left) if n]
        after = {a: alive[(k + 1) % len(alive)] for k, a in enumerate(alive)}
        off = view["opts"]["lose"] == "difference"
        moves: List[Any] = []
        for f in range(1, 7):
            low = lowest(bid, f, total, wild)
            if low:
                if bid is None:
                    guess = mine[f] + rest * (1 / 3 if wild and f != 1 else 1 / 6)
                    moves += [(q, f) for q in sorted({max(1, int(guess * x)) for x in (0.45, 0.7, 0.95, 1.2)}) if q <= total]
                else:
                    moves += [(q, f) for q in (low, low + 1) if q <= total and (q == low or holds(q, f, mine, rest, wild) > 0.25)]
        if bid:
            moves += ["liar"] + (["spot"] if view["opts"]["spot"] else [])
        pool = self._worlds(view, seat, rng)
        score, tries, until = [0.0] * len(moves), 0, time.perf_counter() + seconds * core.THINK
        share = 1.0 / (len(alive) - 1)

        def worth(who, n):                                # my die counts whole, somebody else's by how many share the gain
            return -float(n) if who == seat else share * n
        while tries < 60 or time.perf_counter() < until:
            tries += 1
            hand = {i: rng.choices(h, w)[0] for i, (h, w) in pool.items()}
            hand[seat] = mine
            real = [sum(t[f] for t in hand.values()) for f in range(7)]
            for k, m in enumerate(moves):
                if m == "spot":
                    d = real[bid[1]] - bid[0]
                    score[k] += 1.0 if d == 0 else -float(min(left[seat], abs(d)) if off else 1)
                    continue
                now, by, at = (bid, None, seat) if m == "liar" else (m, seat, after[seat])
                by = bid[2] if m == "liar" else by
                nxt = None if m == "liar" else steady(now, hand[at], total - left[at], total, wild, rng)
                while nxt is not None:
                    now, by, at = nxt, at, after[at]
                    nxt = steady(now, hand[at], total - left[at], total, wild, rng)
                d = real[now[1]] - now[0]
                loser = at if d >= 0 else by
                score[k] += worth(loser, min(left[loser], max(1, abs(d))) if off else 1)
        return sorted(((x / tries, m) for x, m in zip(score, moves)), key=lambda x: -x[0])

    def bot(self, view, seat, level, rng):
        wild, total, bid = view["opts"]["wild"], sum(view["left"]), view["bid"]
        dice = view["dice"][seat]
        mine, rest = tally(dice, wild), total - len(dice)
        if level == "easy":                               # goes by feeling: forgets the wild ones, trusts too long or calls too soon
            mine = tally(dice, wild and rng.random() < 0.5)
            if bid:
                p = holds(bid[0], bid[1], mine, rest, wild and rng.random() < 0.6) + rng.gauss(0, 0.28)
                rows = [(q, f) for f in range(1, 7) if (q := lowest(bid, f, total, wild))]
                if p < 0.35 or not rows:
                    return {"type": "liar"}
                q, f = max(rows, key=lambda r: mine[r[1]] + 1.6 * rng.random() - 0.5 * (r[0] - bid[0]))
            else:
                f = max(range(2 if wild else 1, 7), key=lambda x: mine[x] + 1.5 * rng.random())
                q = max(1, min(total, mine[f] + rng.choice((-1, 0, 0, 1, 2))))
            return {"type": "bid", "n": q, "face": f}
        if level == "medium":
            if bid and view["opts"]["spot"] and exactly(bid[0], bid[1], mine, rest, wild) > (0.5 if view["left"].count(0) == len(view["left"]) - 2 else 0.42):
                return {"type": "spot"}
            m: Any = steady(bid, mine, rest, total, wild, rng) or "liar"
        else:
            rows = self.weigh(view, seat, 0.9, rng)
            near = [r for r in rows if r[0] > rows[0][0] - 0.035]      # about as good: any of them, so that a bid gives nothing away
            m = rng.choice(near)[1]
        return {"type": m} if isinstance(m, str) else {"type": "bid", "n": m[0], "face": m[1]}

    def hint(self, view, seat, rng):
        rows = self.weigh(view, seat, 0.8, rng)[:3]
        return "; ".join(f"{ {'liar': 'calling liar', 'spot': 'spot on'}.get(m) if isinstance(m, str) else said(*m)} {x:+.2f} dice on average" for x, m in rows) + "."

    # ---- the rest ----
    def feats(self, s, seat):
        out = []
        if s["winner"] == seat:
            if s["lost"][seat] == 0:
                out.append("Never lost a die")
            if s["low"][seat] and s["low"][seat][0] == 1 and s["low"][seat][1] >= 3:
                out.append("Back from one die")
        if s["spots"][seat]:
            out.append("Spot on")
        if s["caught"][seat] >= 4:
            out.append("Lie detector")
        return out

    def false_claim(self, line, view, seat):
        """Only the open facts: how many dice somebody has, how many there are, what the bid is. What's under your own cup you may lie about."""
        line, left = line.lower().replace("’", "'"), view["left"]
        num = lambda w: int(w) if w.isdigit() else COUNTS.get(w)      # noqa: E731
        n_of = r"(\d+|" + "|".join(WORDS[1:13]) + r")"
        if re.search(r"\b(?:if|when|once|until|would|could|will|soon|had|used to|started)\b", line):
            return False
        if seat is not None:
            m = re.search(rf"\bi(?:'ve| have| have got|'ve got|'m down to|'m left with| still have| only have)(?: only| still| just| got)* {n_of} (?:dice|die)\b(?! (?:of|with|showing|that))", line)
            if m and num(m[1]) != left[seat]:
                return True
            if re.search(r"\bi'm out\b(?=\W*$| (?:now|already|of (?:dice|the (?:game|match|round))))", line) and left[seat]:
                return True
            others = [i for i in range(len(left)) if i != seat]
            named = {str(x).lower(): i for i, x in enumerate(view.get("names") or [])}
            m = re.search(rf"\b(you|{'|'.join(map(re.escape, named)) or 'you'})(?:'ve| have| has|'s|'re down to| are down to| is down to)(?: only| still| just| got)* {n_of} (?:dice|die)\b(?! (?:of|with|showing|that))", line)
            if m:
                about = [named[m[1]]] if m[1] in named else others
                if all(left[i] != num(m[2]) for i in about):
                    return True
            if re.search(r"\bi(?:'ve| have)(?: got)? no (?:more )?dice(?: left)?\b", line) and left[seat] or re.search(r"\byou(?:'ve| have)(?: got)? no (?:more )?dice(?: left)?\b", line) and all(left[i] for i in others):
                return True
            if re.search(r"\bi(?:'ve| have)(?: got)? (?:the )?(?:more|most) dice\b", line) and left[seat] <= min((left[i] for i in others if left[i]), default=0):
                return True
        m = re.search(rf"\b(?:there are|there're|that leaves|with)(?: only| still| just)* {n_of} dice (?:left|in play|on the table|in total)\b", line)
        if m and num(m[1]) != sum(left):
            return True
        m = re.search(r"\bthe (?:last |current )?bid(?:'s| is| stands at) (.+)", line)
        got = self._bids(m[1]) if m else []
        return bool(got and view["bid"] and got[0] != tuple(view["bid"][:2]))


GAME = LiarsDice()
