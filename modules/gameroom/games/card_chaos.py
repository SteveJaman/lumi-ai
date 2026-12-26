"""Card Chaos: get rid of your cards by matching suit or number, and make trouble for the others on the way.

A card is a short code: the suit's letter and what it does, "e7" is Ember 7, "tg" Tide Gift; "*p" Prism and "*a" Avalanche have
no suit. Two chaos cards make it its own game: Swap trades hands with somebody, Carousel has everybody pick one card and pass it
on. Everything open at the table (what was played, who drew and on which suit) is in every view; cards you know somebody holds,
because you passed them or had them yourself before a swap, are only in yours.
"""

from __future__ import annotations

import random
import re
import time
from typing import Any, Dict, List, Optional, Tuple

from modules.gameroom import core
from modules.gameroom.core import Game, Illegal, Option, event

SUITS = "etmd"
SUIT = {"e": "Ember", "t": "Tide", "m": "Moss", "d": "Dusk"}
COLOUR = {"e": "orange", "t": "blue", "m": "green", "d": "purple"}
KIND = {"z": "Snooze", "b": "Boomerang", "g": "Gift", "s": "Swap", "c": "Carousel", "p": "Prism", "a": "Avalanche"}
ORDER = {c: i for i, c in enumerate(SUITS + "*")}
RANKS = "123456789zbgscpa"
SHOW_S = 9.0
MOST_TURNS = 45                                   # each, in one round
MOST_ROUNDS = 15
SUIT_WORDS = {"ember": "e", "orange": "e", "red": "e", "fire": "e", "tide": "t", "blue": "t", "water": "t", "moss": "m", "green": "m", "dusk": "d", "purple": "d", "violet": "d"}
KIND_WORDS = {"snooze": "z", "skip": "z", "boomerang": "b", "reverse": "b", "gift": "g", "draw two": "g", "plus two": "g", "+2": "g", "swap": "s", "carousel": "c",
              "prism": "p", "wild": "p", "avalanche": "a", "draw four": "a", "plus four": "a", "+4": "a"}


def deck(chaos: bool) -> List[str]:
    one = [x + r for x in SUITS for r in "123456789zbg"]
    return one * 2 + ([x + r for x in SUITS for r in "sc"] if chaos else []) + ["*p"] * 4 + ["*a"] * 4


def title(c: str) -> str:
    return KIND[c[1]] if c[0] == "*" else f"{SUIT[c[0]]} {KIND.get(c[1], c[1])}"


def one_of(suit: str) -> str:
    return f"{'an' if suit == 'e' else 'a'} {SUIT[suit]} card"


def points(c: str) -> int:
    return int(c[1]) if c[1].isdigit() else {"*": 40}.get(c[0], 25 if c[1] in "sc" else 15)


def tidy(hand: List[str]) -> List[str]:
    return sorted(hand, key=lambda c: (ORDER[c[0]], RANKS.index(c[1])))


def cards_word(n: int) -> str:
    return "one card" if n == 1 else f"{('no one two three four five six seven eight nine ten eleven twelve'.split() + [str(n)] * 200)[n]} cards"


def fits(c: str, hand: List[str], suit: str, top: str, pending: Optional[Dict[str, Any]], opts: Dict[str, Any]) -> bool:
    """May this card be played now?"""
    if pending and not (opts["stack"] and c[1] == pending["card"]):
        return False
    if c == "*p":
        return True
    if c == "*a":
        return opts["doubt"] or not any(x[0] == suit for x in hand)
    return bool(pending) or c[0] == suit or c[1] == top[1]


class CardChaos(Game):
    id = "card_chaos"
    keeps_plan = False
    name = "Card Chaos"
    blurb = "Match suit or number, empty your hand, and send the trouble to somebody else."
    category = "Cards and dice"
    rules = ("Play a card with the suit or the number (or picture) of the top card; the first one without cards wins the round. Can't or won't? Draw one: if it fits you may play it at once. "
             "The suits are Ember (orange), Tide (blue), Moss (green) and Dusk (purple). Snooze: the next player misses a turn. Boomerang: play goes the other way (with two players the other one misses a turn). "
             "Gift: the next player draws two and misses a turn. Prism fits on anything and you name the suit. Avalanche does too and the next player draws four and misses a turn, but it's only for when you have "
             "no card of the current suit. If doubting is on you may play it anyway: the next player can doubt you. Caught, you draw the cards; if you were honest, the doubter draws two more. "
             "Swap: you trade hands with a player you choose. Carousel: everybody picks a card and passes it to the next player. "
             "With stacking on, a Gift can be answered with a Gift and an Avalanche with an Avalanche, and the cards add up for whoever is next. "
             "In a match for points the winner of a round scores the cards the others still hold: numbers count as they are, pictures 15, Swap and Carousel 25, Prism and Avalanche 40.")
    seats = (2, 8)
    team_sizes = (2,)
    options = (Option("hand", "Cards to start with", ((5, "5"), (7, "7")), 7),
               Option("goal", "Play to", ((0, "One win"), (100, "100 points"), (200, "200 points")), 0),
               Option("chaos", "Chaos cards", ((True, "With Swap and Carousel"), (False, "Without")), True),
               Option("stack", "Stacking", ((True, "Gifts and Avalanches can be passed on"), (False, "Off")), False),
               Option("doubt", "Doubting an Avalanche", ((True, "On: you may bluff with it, and be caught"), (False, "Off: it can't be played against the rule")), True),
               Option("call", "Last-card call", ((True, "Automatic"), (False, "You have to say it, or the next player can catch you")), True))
    assist = "a card counter that plays the round out many times"
    hidden = True
    spoken = "play the blue seven"

    # ---- rules ----
    def setup(self, seats, opts, teams, rng):
        sides: Dict[int, List[int]] = {}
        for i, t in enumerate(teams):
            sides.setdefault(t, []).append(i)
        rows = list(sides.values())
        order = [r[k] for k in range(max(map(len, rows))) for r in rows if k < len(r)]     # partners sit opposite each other
        s = {"opts": dict(opts), "teams": list(teams), "order": order, "score": [0] * seats, "round": 0, "stage": "", "until": None, "since": 0.0, "winners": [], "last": None,
             "stat": {k: [0] * seats for k in ("caught", "drawn", "avalanches", "most", "wins")}}
        self._deal(s, rng)
        return s

    def _deal(self, s, rng):
        n, pile = len(s["order"]), deck(s["opts"]["chaos"])
        rng.shuffle(pile)
        first = next(i for i in range(len(pile) - 1, -1, -1) if pile[i][1].isdigit())      # a round starts on a number
        top = pile.pop(first)
        s["round"] += 1
        s.update(stage="turn", hands=[tidy([pile.pop() for _ in range(s["opts"]["hand"])]) for _ in range(n)], pile=pile, played=[top], suit=top[0], dir=1,
                 to=s["order"][(s["round"] - 1) % n], pending=None, drawn=None, uncalled=None, picks={}, turns=0, until=None, last=None, trail=[[top, None]],
                 known=[{} for _ in range(n)], lacks=[{} for _ in range(n)])

    def _next(self, s, seat, steps=1):
        o = s["order"]
        return o[(o.index(seat) + s["dir"] * steps) % len(o)]

    def _friends(self, s, seat):
        return [i for i, t in enumerate(s["teams"]) if t == s["teams"][seat]]

    def turn(self, s):
        if s["stage"] == "pass":
            return [i for i in s["order"] if str(i) not in s["picks"]]
        return [s["to"]] if s["stage"] in ("turn", "drawn") else []

    def free(self, s):
        return list(range(len(s["order"]))) if s["stage"] == "show" else []

    def _playable(self, hand, v) -> List[str]:
        """v: the state or a view, they use the same names."""
        if v["stage"] == "drawn":
            return [v["drawn"]] if v["drawn"] else []
        return [c for c in dict.fromkeys(hand) if fits(c, hand, v["suit"], v["top"] if "top" in v else v["played"][-1], v["pending"], v["opts"])]

    def _actions(self, hand, v, seat) -> List[Dict[str, Any]]:
        if v["stage"] == "pass":
            return [{"type": "pass", "card": c} for c in dict.fromkeys(hand)]
        out = []
        for c in self._playable(hand, v):
            more = [{"suit": x} for x in SUITS] if c[0] == "*" else [{"with": i} for i in v["order"] if i != seat] if c[1] == "s" and len(hand) > 1 else [{}]
            calls = [{"call": True}, {"call": False}] if len(hand) == 2 and not v["opts"]["call"] and c[1] != "s" else [{}]
            out += [{"type": "play", "card": c, **m, **k} for m in more for k in calls]
        if v["pending"]:
            out += [{"type": "take"}] + ([{"type": "doubt"}] if v["opts"]["doubt"] and v["pending"]["card"] == "a" else [])
        else:
            out.append({"type": "keep" if v["stage"] == "drawn" else "draw"})
        if v["uncalled"] is not None and v["uncalled"] != seat and v["stage"] == "turn":
            out.append({"type": "catch"})
        return out

    def legal(self, s, seat):
        return self._actions(s["hands"][seat], s, seat) if seat in self.turn(s) else []

    def _give(self, s, seat, n, rng) -> List[str]:
        """Draw n cards; the played ones are shuffled back in when the pile runs out."""
        got = []
        for _ in range(n):
            if not s["pile"] and len(s["played"]) > 1:
                s["pile"], s["played"] = s["played"][:-1], s["played"][-1:]
                rng.shuffle(s["pile"])
            if not s["pile"]:
                break
            got.append(s["pile"].pop())
        s["hands"][seat] = tidy(s["hands"][seat] + got)
        s["stat"]["drawn"][seat] += len(got)
        s["stat"]["most"][seat] = max(s["stat"]["most"][seat], len(s["hands"][seat]))
        s["lacks"][seat] = {k: v + len(got) for k, v in s["lacks"][seat].items()}
        return got

    def play(self, s, seat, action, rng, now):
        kind = action.get("type")
        if s["stage"] == "show" and kind == "next":
            if now - s["since"] < 2.5:
                raise Illegal("Let the others look for a moment.")
            return self.expire(s, rng, now)
        if seat not in self.turn(s):
            raise Illegal("It isn't your turn.")
        hand = s["hands"][seat]
        card = action.get("card")
        if kind in ("play", "pass") and (not isinstance(card, str) or card not in hand):
            raise Illegal("You don't have that card.")
        if s["stage"] == "pass":
            if kind != "pass":
                raise Illegal("Pick a card to pass on.")
            s["picks"][str(seat)] = card
            return [] if self.turn(s) else self._carousel(s)     # who has picked is in the view; a line for everybody would only fill the log
        if kind == "catch":
            x = s["uncalled"]
            if x is None or x == seat or s["stage"] != "turn":
                raise Illegal("There's nobody to catch.")
            s["uncalled"] = None
            s["stat"]["caught"][seat] += 1
            n = len(self._give(s, x, 2, rng))
            return [event("catch", f"{{{seat}}} catches {{{x}}}, who forgot to say it was the last card: {{{x}}} draws {cards_word(n)}.", seat, 1, who=x, n=n)]
        p = s["pending"]
        if kind == "take" and p:
            s["uncalled"] = None
            s["pending"] = None
            n = len(self._give(s, seat, p["n"], rng))
            return [event("draw", f"{{{seat}}} draws {cards_word(n)} and misses a turn.", seat, 1 if n >= 4 else 0, n=n)] + self._pass_turn(s, seat, now)
        if kind == "doubt":
            if not p or p["card"] != "a" or not s["opts"]["doubt"]:
                raise Illegal("There's no Avalanche to doubt.")
            s["uncalled"] = s["pending"] = None
            by = p["by"]
            if p["bluff"]:
                s["stat"]["caught"][seat] += 1
                n = len(self._give(s, by, p["n"], rng))
                return [event("doubt", f"{{{seat}}} doubts it, and {{{by}}} did have {one_of(p['suit'])}: {{{by}}} draws {cards_word(n)}, and it's still {{{seat}}}'s turn.", seat, 2, who=by, n=n, right=True)]
            n = len(self._give(s, seat, p["n"] + 2, rng))
            return [event("doubt", f"{{{seat}}} doubts it, but {{{by}}} had no {SUIT[p['suit']]} card: {{{seat}}} draws {cards_word(n)} and misses a turn.", seat, 2, who=seat, n=n, right=False)] + self._pass_turn(s, seat, now)
        if kind == "draw" and s["stage"] == "turn":
            if p:
                raise Illegal(f"You have to take the {p['n']} cards" + (" or answer with the same card." if s["opts"]["stack"] else "."))
            s["uncalled"] = None
            s["lacks"][seat][s["suit"]] = 0
            got = self._give(s, seat, 1, rng)
            if not got:
                return [event("draw", f"{{{seat}}} can't draw: there are no cards left.", seat, 0, n=0)] + self._pass_turn(s, seat, now)
            out = [event("draw", f"{{{seat}}} draws a card.", seat, 0, n=1), event("drew", f"{{{seat}}} drew {title(got[0])}.", seat, 0, [seat], card=got[0])]
            if fits(got[0], s["hands"][seat], s["suit"], s["played"][-1], None, s["opts"]):
                s["stage"], s["drawn"] = "drawn", got[0]
                return out
            return out + self._pass_turn(s, seat, now)
        if kind == "keep" and s["stage"] == "drawn":
            return [event("keep", f"{{{seat}}} keeps it.", seat, 0)] + self._pass_turn(s, seat, now)
        if kind != "play":
            raise Illegal("You can play the card you drew or keep it." if s["stage"] == "drawn" else "Play a card or draw one.")
        return self._play_card(s, seat, card, action, now, rng)

    def _play_card(self, s, seat, card, action, now, rng):
        hand, top, p = s["hands"][seat], s["played"][-1], s["pending"]
        if s["stage"] == "drawn" and card != s["drawn"]:
            raise Illegal(f"You can only play the card you just drew, {title(s['drawn'])}, or keep it.")
        if not fits(card, hand, s["suit"], top, p, s["opts"]):
            if p:
                raise Illegal(f"You have to take the {p['n']} cards" + (f" or answer with {'a Gift' if p['card'] == 'g' else 'an Avalanche'}." if s["opts"]["stack"] else "."))
            if card == "*a":
                raise Illegal(f"An Avalanche is only for when you have no {SUIT[s['suit']]} card, and you have one.")
            raise Illegal(f"{title(card)} doesn't fit: it takes {one_of(s['suit'])}" + (f" or a {KIND.get(top[1], top[1])}." if top[0] != "*" else "."))
        suit, other = action.get("suit"), action.get("with")
        done = len(hand) == 1
        if card[0] == "*" and suit not in tuple(SUITS):
            if not done:
                raise Illegal("Say which suit it becomes: Ember, Tide, Moss or Dusk.")
            suit = s["suit"]
        if card[1] == "s" and not done and (type(other) is not int or other == seat or other not in s["order"]):
            raise Illegal("Say who you swap hands with.")
        bluff = card == "*a" and any(x[0] == s["suit"] for x in hand)
        was = s["suit"]
        hand.remove(card)
        s["played"].append(card)
        s["trail"] = (s["trail"] + [[card, seat]])[-5:]
        s["suit"] = suit if card[0] == "*" else card[0]
        for k in s["known"]:
            if card in k.get(str(seat), []):
                k[str(seat)].remove(card)
        s["lacks"][seat].pop(card[0], None)
        s["uncalled"], s["drawn"], s["stage"] = None, None, "turn"
        text = f"{{{seat}}} plays {title(card)}" + (f" and makes it {SUIT[s['suit']]}" if card[0] == "*" and not done else "")
        data = {"card": card, "suit": s["suit"], "left": len(hand)}
        if done:
            return [event("play", text + ".", seat, 0, **data)] + self._round_over(s, [seat], f"{{{seat}}} is out of cards", now)
        called = len(hand) == 1 and card[1] != "s"
        if called:
            if s["opts"]["call"] or action.get("call") is True:
                text += ", last card"
            else:
                s["uncalled"] = seat
        big = 1 if called and s["uncalled"] is None else 0
        nxt = self._next(s, seat)
        steps = 1
        if card[1] == "z":
            text, steps = text + f": {{{nxt}}} misses a turn", 2
        elif card[1] == "b":
            s["dir"] = -s["dir"]
            if len(s["order"]) == 2:
                text, steps = text + f": {{{nxt}}} misses a turn", 2
            else:
                text += ": now it goes the other way round"
        elif card[1] in "ga":
            s["pending"] = {"n": (p["n"] if p else 0) + (2 if card[1] == "g" else 4), "card": card[1], "by": seat, "suit": was, "bluff": bluff}
            n = s["pending"]["n"]
            big = max(big, 1 if card[1] == "a" or n >= 4 else 0)
            s["stat"]["avalanches"][seat] += card[1] == "a"
            choice = s["opts"]["doubt"] and card[1] == "a" or s["opts"]["stack"] and any(fits(c, s["hands"][nxt], s["suit"], card, s["pending"], s["opts"]) for c in s["hands"][nxt])
            if not choice:                                 # nothing to decide: the cards are drawn at once
                s["pending"] = None
                got = len(self._give(s, nxt, n, rng))
                out = [event("play", f"{text}: {{{nxt}}} draws {cards_word(got)} and misses a turn.", seat, big, **data, who=nxt, n=got)]
                return out + self._pass_turn(s, seat, now, 2)
            text += f": {cards_word(n)} for {{{nxt}}}"
        elif card[1] == "s":
            h, kn = s["hands"], s["known"]
            h[seat], h[other] = h[other], h[seat]
            s["lacks"][seat], s["lacks"][other] = s["lacks"][other], s["lacks"][seat]
            for k in kn:
                a, b = k.pop(str(seat), []), k.pop(str(other), [])
                k.update({x: y for x, y in ((str(seat), b), (str(other), a)) if y})
            kn[seat].pop(str(seat), None)
            kn[other].pop(str(other), None)
            kn[seat][str(other)], kn[other][str(seat)] = list(h[other]), list(h[seat])
            text += f" and trades hands with {{{other}}}: {{{seat}}} now has {cards_word(len(h[seat]))}, {{{other}}} {cards_word(len(h[other]))}"
            data.update(who=other)
            big = 2 if abs(len(h[seat]) - len(h[other])) >= 4 else 1
        elif card[1] == "c":
            s["stage"], s["picks"] = "pass", {}
            text += ": everybody passes a card on"
        out = [event("play", text + ".", seat, big, **data)]
        return out if s["stage"] == "pass" else out + self._pass_turn(s, seat, now, steps)

    def _carousel(self, s):
        """All picked cards change hands at once. Whoever gave a card knows who has it now."""
        o, moves = s["order"], []
        for i in o:
            c = s["picks"][str(i)]
            s["hands"][i].remove(c)
            moves.append((i, self._next(s, i), c))
        s["known"] = [{} for _ in o]
        out = [event("carousel", "The cards go round: everybody passes one to the next player.", None, 0, dir=s["dir"])]
        for a, b, c in moves:
            s["hands"][b] = tidy(s["hands"][b] + [c])
            s["known"][a].setdefault(str(b), []).append(c)
            s["lacks"][b] = {k: v + 1 for k, v in s["lacks"][b].items()}
            out.append(event("got", f"{{{b}}} gets {title(c)} from {{{a}}}.", b, 0, [b], card=c, who=a))
        s["stage"], s["picks"] = "turn", {}
        s["to"] = self._next(s, s["to"])
        return out

    def _pass_turn(self, s, seat, now, steps=1):
        """The next player's turn; also where a round that won't end is ended."""
        s["stage"], s["drawn"] = "turn", None
        s["to"] = self._next(s, seat, steps)
        s["turns"] += 1
        if s["turns"] < MOST_TURNS * len(s["order"]):
            return []
        worth = lambda i: sum(points(c) for j in self._friends(s, i) for c in s["hands"][j])      # noqa: E731
        low = min(worth(i) for i in s["order"])
        best = [i for i in s["order"] if worth(i) == low]
        return self._round_over(s, best, "nobody got rid of their cards in time, so the fewest points in hand count", now)

    def _round_over(self, s, firsts, why, now):
        mine = sorted({j for i in firsts for j in self._friends(s, i)})
        gain = sum(points(c) for i in s["order"] if i not in mine for c in s["hands"][i])
        for i in mine:
            s["score"][i] += gain
            s["stat"]["wins"][i] += 1
        s["last"] = {"winners": mine, "gain": gain, "round": s["round"]}
        s["pending"], s["drawn"], s["uncalled"] = None, None, None
        goal = s["opts"]["goal"]
        if goal:
            end = max(s["score"]) >= goal or s["round"] >= MOST_ROUNDS
            text = f"{why[0].upper() + why[1:]}: " + " and ".join(f"{{{i}}}" for i in mine) + f" score{'s' if len(mine) == 1 else ''} {gain} points."
            if end:
                s["winners"] = [i for i in s["order"] if s["score"][i] == max(s["score"])]
                s["why"] = f"{max(s['score'])} points after {'one round' if s['round'] == 1 else str(s['round']) + ' rounds'}"
        else:
            end, text = True, f"{why[0].upper() + why[1:]}."
            s["winners"], s["why"] = mine, "out of cards first" if len(firsts) == 1 and not s["hands"][firsts[0]] else "the fewest points in hand when time was up"
        s["since"] = now
        s["stage"], s["until"] = ("over", None) if end else ("show", now + SHOW_S)
        return [event("round", text, firsts[0], 2, gain=gain)]

    def deadline(self, s):
        return s["until"]

    def expire(self, s, rng, now):
        if s["stage"] != "show":
            return []
        self._deal(s, rng)
        return [event("deal", f"Round {s['round']}: new cards for everybody, {{{s['to']}}} starts.", None, 0)]

    def over(self, s):
        if s["stage"] != "over":
            return None
        return {"winners": sorted(s["winners"]), "why": s["why"], "scores": {str(i): x for i, x in enumerate(s["score"])} if s["opts"]["goal"] else {}}

    def view(self, s, seat):
        shown = s["stage"] in ("show", "over")
        p = s["pending"]
        pub = {k: s[k] for k in ("opts", "teams", "order", "score", "round", "stage", "suit", "dir", "to", "uncalled", "last", "trail", "lacks", "winners")}
        discard: Dict[str, int] = {}
        for c in s["played"]:
            discard[c] = discard.get(c, 0) + 1
        mine = s["hands"][seat] if seat is not None else []
        out = {**pub, "counts": [len(h) for h in s["hands"]], "top": s["played"][-1], "pile": len(s["pile"]), "discard": discard, "picked": sorted(int(k) for k in s["picks"]),
               "pending": {k: p[k] for k in ("n", "card", "by", "suit")} if p else None, "hand": list(mine), "drawn": s["drawn"] if seat == s["to"] else None,
               "pick": s["picks"].get(str(seat)) if seat is not None else None, "known": s["known"][seat] if seat is not None else {}, "can": []}
        if seat is not None and seat in self.turn(s) and s["stage"] != "pass":
            out["can"] = self._playable(mine, s)
        if shown:
            out["hands"] = s["hands"]
        return out

    # ---- a sister's turn ----
    @staticmethod
    def _who(view, i, seat=None):
        names = view.get("names") or []
        return "you" if i == seat else names[i] if i < len(names) else f"player {i + 1}"

    @staticmethod
    def _step(view, seat, steps=1):
        o = view["order"]
        return o[(o.index(seat) + view["dir"] * steps) % len(o)]

    def brief(self, view, seat):
        who, hand = (lambda i: self._who(view, i, seat)), view["hand"]
        o, n = view["order"], len(view["order"])
        nxt, after = self._step(view, seat), self._step(view, seat, 2)
        if view["stage"] in ("show", "over"):
            left = "; ".join(f"{who(i)} {', '.join(map(title, h)) or 'nothing'}" for i, h in enumerate(view["hands"]))
            return f"The round is over. Still in hand: {left}." + (" Points: " + ", ".join(f"{who(i)} {x}" for i, x in enumerate(view["score"])) + "." if view["opts"]["goal"] else "")
        top = view["top"]
        out = [f"Top card: {title(top)}. The suit to match is {SUIT[view['suit']]}."]
        ahead = [self._step(view, seat, k) for k in range(1, n)]
        pals = [i for i in ahead if view["teams"][i] == view["teams"][seat]]
        out.append("Cards left, in the order they play after you: " + ", ".join(f"{who(i)} {view['counts'][i]}" + (" (your partner)" if i in pals else "") for i in ahead) + f". You {len(hand)}.")
        if view["opts"]["goal"]:
            out.append("Points: " + ", ".join(f"{who(i)} {view['score'][i]}" for i in o) + f"; it's played to {view['opts']['goal']}.")
        groups: Dict[str, List[str]] = {}
        for i, c in enumerate(hand):
            groups.setdefault(c[0], []).append(f"{i + 1}={title(c)}")
        out.append("Your hand, by number: " + "; ".join(", ".join(g) for g in groups.values()) + ".")
        for i, cards in view["known"].items():
            if cards and int(i) != seat:
                out.append(f"You know that {who(int(i))} holds {', '.join(map(title, cards[:12]))}.")
        for i in ahead:
            none = [SUIT[x] for x, k in view["lacks"][i].items() if k <= 1 and x in SUITS]
            if none:
                out.append(f"{who(i)[0].upper() + who(i)[1:]} drew instead of playing {' and '.join(none)} lately.")
        if view["stage"] == "pass":
            out.append(f"Carousel: everybody passes a card on. Yours goes to {who(nxt)}, and you get one from {who(self._step(view, seat, -1))}. Pick any card of your hand.")
            return "\n".join(out)
        if view["to"] != seat:
            out.append(f"It's {who(view['to'])}'s turn.")
            return "\n".join(out)
        p = view["pending"]
        if p:
            out.append(f"{who(p['by'])} played {KIND[p['card']]} on you: take {p['n']} cards and miss your turn"
                       + (f", or doubt it: if they did have {one_of(p['suit'])} they draw the {p['n']} and you play on, if not you draw {p['n'] + 2}" if p["card"] == "a" and view["opts"]["doubt"] else "") + ".")
        if view["uncalled"] is not None and view["uncalled"] != seat:
            out.append(f"{who(view['uncalled'])} has one card left and didn't say so: \"catch\" makes them draw two, and then you still play.")
        if view["stage"] == "drawn":
            out.append(f"You just drew {title(view['drawn'])} and it fits: play it or keep it.")
        rows = []
        effect = {"z": f"{who(nxt)} misses a turn, then {who(after)}", "g": f"{who(nxt)} draws {2 + (p['n'] if p else 0)} and misses a turn", "p": "you name the suit",
                  "b": f"{who(nxt)} misses a turn, you go again" if n == 2 else f"the direction turns, {who(self._step(view, seat, -1))} is next", "s": "you trade hands with a player you name",
                  "c": "everybody passes a card on", "a": f"you name the suit, {who(nxt)} draws {4 + (p['n'] if p else 0)} and misses a turn"
                  + (f"; it's a bluff, you do have {SUIT[view['suit']]}, and {who(nxt)} may doubt it" if any(c[0] == view["suit"] for c in hand) else "")}
        for i, c in enumerate(hand):
            if c in view["can"] and c not in hand[:i]:
                note = effect.get(c[1], "" if c[0] == view["suit"] or c[0] == "*" else f"the suit becomes {SUIT[c[0]]}")
                rows.append(f"{i + 1} {title(c)}" + (f" ({note})" if note else ""))
        if rows:
            out.append("You can play: " + "; ".join(rows) + ("." if p or view["stage"] == "drawn" else ". Or draw a card."))
        elif not p:
            out.append("None of your cards fits, so you have to draw.")
        if rows and len(hand) == 2 and not view["opts"]["call"]:
            out.append("If you play now you have one card left: add \"last card\" to your move, or the next player can catch you.")
        elif rows and len(hand) == 1:
            out.append("It's your last card: playing it wins the round.")
        return "\n".join(out)

    def how(self, view, seat):
        if view["stage"] == "pass":
            return "the number of the card you pass on, like 2"
        can, forms = view["can"], []
        if can:
            forms.append("the number of the card in your hand" + ("; with a Prism or an Avalanche add the suit, like 9 Moss" if any(c[0] == "*" for c in can) else ", like 9")
                         + ("; with a Swap add the player's name" if any(c[1] == "s" for c in can) else ""))
        if view["pending"]:
            forms += ["take"] + (["doubt"] if view["pending"]["card"] == "a" and view["opts"]["doubt"] else [])
        else:
            forms.append("keep" if view["stage"] == "drawn" else "draw")
        return "; or ".join(forms)

    def _named(self, low, view, seat) -> Optional[int]:
        """Which other player a text names."""
        for i in view["order"]:
            if i != seat and re.search(rf"(?<!\w){re.escape(self._who(view, i).lower())}(?!\w)", low):
                return i
        others = [i for i in view["order"] if i != seat]
        return others[0] if len(others) == 1 else None

    def _card(self, low, hand) -> Tuple[Optional[str], Optional[str]]:
        """(the card a text names, the suit it names for a wild one)"""
        from modules.gameroom.core import NUMBERS
        suits = [SUIT_WORDS[w] for w in re.findall(r"[a-z]+", low) if w in SUIT_WORDS]
        kind = next((KIND_WORDS[k] for k in sorted(KIND_WORDS, key=len, reverse=True) if re.search(rf"(?<!\w){re.escape(k)}s?(?!\w)", low)), None)
        if kind in ("p", "a"):
            return "*" + kind, suits[-1] if suits else None
        rank = kind or next((str(n) for w in re.findall(r"[a-z]+|\d+", low) if (n := int(w) if w.isdigit() else NUMBERS.get(w) if w not in ("to", "too", "for", "won", "ate") else None) and 1 <= n <= 9), None)
        if not rank:
            return None, suits[-1] if suits else None
        if suits:
            return suits[0] + rank, None
        have = [c for c in dict.fromkeys(hand) if c[1] == rank]
        return (have[0] if len(have) == 1 else None), None

    def _full(self, card, suit, low, view, seat) -> Dict[str, Any]:
        out: Dict[str, Any] = {"type": "play", "card": card}
        if card[0] == "*":
            if suit is None and len(view["hand"]) > 1:
                raise Illegal(f"Say which suit {title(card)} makes it, like {title(card)} Moss.")
            out["suit"] = suit or view["suit"]
        elif card[1] == "s" and len(view["hand"]) > 1:
            other = self._named(low, view, seat)
            if other is None:
                raise Illegal("Say who you swap hands with, like Swap with " + self._who(view, next(i for i in view["order"] if i != seat)) + ".")
            out["with"] = other
        if len(view["hand"]) == 2 and not view["opts"]["call"] and card[1] != "s":
            out["call"] = bool(re.search(r"last card|last one|one card|one left", low))
        return out

    def read(self, text, view, seat):
        low, hand = text.lower().replace("’", "'").strip(), view["hand"]
        plain = re.sub(r"last card|last one|one card left|one left", " ", low)
        word = re.search(r"\b(draw|keep|take|doubt|challenge|catch)\b(?! (?:two|four))", plain)
        m = re.search(r"(?<![\w+])(\d{1,2})(?!\w)", plain)
        n = int(m[1]) if m else 0
        named, suit = self._card(plain, hand)
        card = None
        if named in hand and (named[0] != "*" or not n) and (any(w in plain for w in SUIT_WORDS) or not n):
            card = named                                   # "tide 7", "gift"
            if n and 1 <= n <= len(hand) and named[1] == str(n) and hand[n - 1][0] == "*":
                card, suit = hand[n - 1], named[0]         # "7 moss" when card 7 is a Prism
        if n and card is None and 1 <= n <= len(hand):
            card = hand[n - 1]                             # its number in her list
            words = [SUIT_WORDS[w] for w in re.findall(r"[a-z]+", plain) if w in SUIT_WORDS]
            suit = words[-1] if words else None
        if word and card is None or word and re.match(r"\W*(?:i(?:'ll)? )?(?:just )?" + word[1], plain):
            return {"type": {"challenge": "doubt"}.get(word[1], word[1])}
        if card is None:
            raise Illegal(f"You don't have {title(named)}." if named and named[1] in RANKS else "Give the number of a card in your hand" + ("." if view["stage"] == "pass" else ", or say draw."))
        if view["stage"] == "pass":
            return {"type": "pass", "card": card}
        return self._full(card, suit, low, view, seat)

    def heard(self, text, view, seat):
        low = " ".join(re.sub(r"[.,!?]", " ", text.lower().replace("’", "'")).split())
        me = r"(?:i(?:'ll| will)? )?(?:just )?"
        if view["stage"] in ("show", "over") or seat not in ([view["to"]] if view["stage"] != "pass" else view["order"]):
            return None
        if view["stage"] == "drawn" and re.fullmatch(me + r"keep(?: it| that| the card)?", low):
            return {"type": "keep"}
        if view["pending"]:
            if re.fullmatch(me + r"(?:(?:take|draw) (?:them|the cards|two|four|cards)|draw)", low):
                return {"type": "take"}
            if view["pending"]["card"] == "a" and re.fullmatch(me + r"(?:doubt|challenge)(?: that| you| the avalanche)?", low):
                return {"type": "doubt"}
        elif view["stage"] == "turn" and re.fullmatch(me + r"(?:(?:draw|take|pick up) (?:a|one) card|draw(?: one)?)", low):
            return {"type": "draw"}
        if view["uncalled"] not in (None, seat) and re.fullmatch(r"(?:i )?(?:catch|caught) (?:you|them|\w+)", low):
            return {"type": "catch"}
        suits, kinds = "|".join(SUIT_WORDS), "|".join(re.escape(k) for k in KIND_WORDS)
        num = r"one|two|three|four|five|six|seven|eight|nine|[1-9]"
        body = rf"(?:(?:{suits}) (?:{num}|{kinds})|(?:{num}) of (?:{suits})|(?:{kinds})(?: (?:and |to |make it |choose |on )*(?:{suits}))?|swap(?: hands)? with .{{1,40}}|(?:{suits}) swap with .{{1,40}})"
        m = re.fullmatch(rf"((?:i(?:'ll)? )?(?:play|pass|put down|throw|go with) )?(?:my |the |a |an )?({body})(?: (?:and )?(last card))?", low)
        if not m or not (m[1] or re.search(rf"\b(?:{suits})\b", m[2]) or m[2].startswith("swap")):
            return None
        card, suit = self._card(re.sub(r" with .*", "", m[2]), view["hand"])
        if card is None and m[2].startswith("swap"):
            card = next((c for c in view["can"] if c[1] == "s"), None)
        if card is None or card not in view["hand"]:
            return None
        if view["stage"] == "pass":
            return {"type": "pass", "card": card}
        try:
            return self._full(card, suit, low, view, seat)
        except Illegal:
            return None                                    # a Prism without a suit: the page asks

    # ---- computer opponent ----
    def _unseen(self, view, seat) -> List[str]:
        """Every card this seat can't place: in the pile or in somebody's hand."""
        left = deck(view["opts"]["chaos"])
        for c, n in view["discard"].items():
            for _ in range(n):
                left.remove(c)
        for c in view["hand"]:
            left.remove(c)
        for cards in view["known"].values():
            for c in cards:
                left.remove(c)
        return left

    def _guess(self, view, seat, pool, rng) -> Dict[int, List[str]]:
        """One way the hidden cards could lie: what is known stays, and who drew on a suit probably hasn't got it."""
        pool = list(pool)
        rng.shuffle(pool)
        hands = {}
        for i in view["order"]:
            if i == seat:
                continue
            h = list(view["known"].get(str(i), []))
            avoid = {x for x, k in view["lacks"][i].items() if k <= 2}
            for _ in range(view["counts"][i] - len(h)):
                if not pool:
                    break
                c = pool.pop()
                if c[0] in avoid and rng.random() < 0.8:
                    k = next((k for k in range(len(pool) - 1, max(-1, len(pool) - 12), -1) if pool[k][0] not in avoid), None)
                    if k is not None:
                        c, pool[k] = pool[k], c
                h.append(c)
            hands[i] = h
        hands[-1] = pool
        return hands

    @staticmethod
    def _best_suit(hand) -> str:
        n = {x: 0 for x in SUITS}
        for c in hand:
            if c[0] != "*":
                n[c[0]] += 1
        return max(SUITS, key=n.get)

    def _taste(self, c, hand, v, seat) -> float:
        """How much a sensible player likes to play this card now."""
        nxt = self._step(v, seat)
        foe = v["teams"][nxt] != v["teams"][seat]
        threat = min((v["counts"][i] for i in v["order"] if v["teams"][i] != v["teams"][seat]), default=9)
        near = v["counts"][nxt]
        rest = sum(x[0] == c[0] for x in hand) - 1
        x = 2.0 + 0.5 * rest + points(c) / 30
        if c[0] == "*":
            x = -1.5 + (3.0 if threat <= 2 else 0) + (2.0 if len(hand) <= 3 else 0) + (1.5 if c == "*a" and foe else -2 if c == "*a" else 0)
            if c == "*a" and any(y[0] == v["suit"] for y in hand):
                x -= 3.0
        elif c[1] in "zgb":
            x += (2.5 if near <= 2 else 0.6) if foe else -2.0
        elif c[1] == "s":
            low = min((v["counts"][i] for i in v["order"] if i != seat), default=9)
            x = 1.5 * (len(hand) - 1 - low) - 1.0
        elif c[1] == "c":
            x += 0.3
        return x

    def _swap_with(self, v, seat) -> int:
        foes = [i for i in v["order"] if i != seat and v["teams"][i] != v["teams"][seat]]
        return min(foes, key=lambda i: v["counts"][i])

    def _worst(self, hand, rng) -> str:
        """The card to pass on: heavy and alone in its suit, never a Prism."""
        n = {x: sum(c[0] == x for c in hand) for x in SUITS}
        return min(hand, key=lambda c: (9 if c[0] == "*" else n[c[0]] + (1.5 if c[1] in "zgbs" else 0) - points(c) / 20) + rng.random() * 0.5)

    def bot(self, view, seat, level, rng):
        acts = self._actions(view["hand"], view, seat)
        hand, kinds = view["hand"], {a["type"] for a in acts}
        sharp = {"easy": 0.4, "medium": 0.85, "hard": 1.0}[level]
        if view["stage"] == "pass":
            return {"type": "pass", "card": rng.choice(hand) if level == "easy" else self._worst(hand, rng)}
        if "catch" in kinds and rng.random() < sharp and view["teams"][view["uncalled"]] != view["teams"][seat]:
            return {"type": "catch"}
        if level == "easy":
            plays = [a for a in acts if a["type"] == "play"]
            if not plays or rng.random() < 0.08:
                return rng.choice([a for a in acts if a["type"] in ("draw", "take", "keep") or a["type"] == "doubt" and rng.random() < 0.5])
            a = rng.choice([p for p in plays if p["card"] == rng.choice(plays)["card"]] or plays)
            return {**a, "call": rng.random() < 0.65} if "call" in a else a
        finish = lambda c, suit=None: self._finish(c, suit, hand, view, seat, rng.random() < {"medium": 0.95}.get(level, 1.0))      # noqa: E731
        cards = view["can"]
        if view["pending"]:
            if cards:
                return finish(cards[0])
            if "doubt" in kinds and rng.random() < self._doubts(view, seat, level):
                return {"type": "doubt"}
            return {"type": "take"}
        if not cards:
            return {"type": "draw"}
        if level == "hard" and (len(cards) > 1 or cards[0][0] == "*" or cards[0][1] == "s"):
            return self._think(view, seat, 0.9, rng)[0][1]
        best = max(cards, key=lambda c: self._taste(c, hand, view, seat) + rng.random() * 0.8)
        if self._taste(best, hand, view, seat) < -2.0:       # a wild one worth keeping, a swap that would hurt
            return {"type": "keep" if view["stage"] == "drawn" else "draw"}
        return finish(best)

    def _doubts(self, view, seat, level) -> float:
        """How likely it is worth doubting an Avalanche: many cards in hand make a bluff likelier."""
        p = view["pending"]
        if level == "medium":
            return 0.15 if view["counts"][p["by"]] < 5 else 0.3
        if p["suit"] in view["lacks"][p["by"]]:
            return 0.02
        have = 1 - (0.78 ** (view["counts"][p["by"]] + 1))      # that many cards and none of the suit is rare
        return min(0.6, have * 0.45)

    def _finish(self, card, suit, hand, view, seat, call) -> Dict[str, Any]:
        out: Dict[str, Any] = {"type": "play", "card": card}
        rest = list(hand)
        rest.remove(card)
        if card[0] == "*":
            out["suit"] = suit or self._best_suit(rest)
        if card[1] == "s" and rest:
            out["with"] = self._swap_with(view, seat)
        if len(hand) == 2 and not view["opts"]["call"] and card[1] != "s":
            out["call"] = bool(call)
        return out

    def _think(self, view, seat, seconds, rng) -> List[Tuple[float, Dict[str, Any]]]:
        """[(share of rounds won, action)], best first: every choice tried on many ways the hidden cards could lie."""
        hand, moves = view["hand"], []
        for c in view["can"]:
            if c[0] == "*":
                rest = [x for x in hand if x != c]
                moves += [self._finish(c, x, hand, view, seat, True) for x in (sorted({x[0] for x in rest if x[0] != "*"}) or [view["suit"]])]
            elif c[1] == "s" and len(hand) > 1:
                moves += [{**self._finish(c, None, hand, view, seat, True), "with": i} for i in view["order"] if i != seat]
            else:
                moves.append(self._finish(c, None, hand, view, seat, True))
        moves.append({"type": "keep" if view["stage"] == "drawn" else "draw"})
        pool, score, tries = self._unseen(view, seat), [0.0] * len(moves), 0
        until = time.perf_counter() + seconds * core.THINK
        while tries < 12 or time.perf_counter() < until:
            tries += 1
            world, luck = self._guess(view, seat, pool, rng), rng.random()
            for k, m in enumerate(moves):
                score[k] += _playout(view, seat, hand, world, m, random.Random(luck))
        rows = [(x / tries + 0.004 * (self._taste(m["card"], hand, view, seat) if "card" in m else 0.0), m) for x, m in zip(score, moves)]
        return sorted(rows, key=lambda r: -r[0])

    def hint(self, view, seat, rng):
        if view["stage"] == "pass":
            return f"the card you'd miss least is {title(self._worst(view['hand'], rng))}."
        if view["pending"] and not view["can"]:
            return f"the chance that it was a bluff looks like {round(100 * self._doubts(view, seat, 'hard'))}%." if view["pending"]["card"] == "a" and view["opts"]["doubt"] else "you can only take the cards."
        if not view["can"]:
            return "you can only draw."
        say = lambda m: title(m["card"]) + (f" to {SUIT[m['suit']]}" if "suit" in m else f" with {self._who(view, m['with'])}" if "with" in m else "") if "card" in m else m["type"]      # noqa: E731
        return "; ".join(f"{say(m)} wins about {max(0, min(100, round(100 * x)))}% of the rounds tried" for x, m in self._think(view, seat, 0.9, rng)[:3]) + "."

    # ---- the rest ----
    def feats(self, s, seat):
        out, st = [], s["stat"]
        won = seat in s["winners"]
        if won and st["drawn"][seat] == 0:
            out.append("Never drew a card")
        if won and st["most"][seat] >= 14:
            out.append("Out of the avalanche")
        if st["caught"][seat] >= 1:
            out.append("Sharp eyes")
        if st["avalanches"][seat] >= 3:
            out.append("Avalanche season")
        if won and s["opts"]["goal"] and st["wins"][seat] == s["round"] and s["round"] >= 2:
            out.append("Clean sweep")
        return out

    def false_claim(self, line, view, seat):
        """How many cards somebody has, which suit it is, whose turn: open facts. What's in your hand you may lie about."""
        line = line.lower().replace("’", "'")
        if view["stage"] in ("show", "over") or re.search(r"\b(?:if|when|once|until|would|could|will|soon|had|after|need|want|draw|take|started)\b", line):
            return False
        words = "no one two three four five six seven eight nine ten eleven twelve".split()
        num = lambda w: int(w) if w.isdigit() else words.index(w) if w in words else None      # noqa: E731
        n_of = r"(\d+|" + "|".join(words[1:]) + r")"
        counts = view["counts"]
        if seat is not None:
            m = re.search(rf"\bi(?:'ve| have|'m down to|'m left with)(?: only| still| just| got)* {n_of} cards?\b(?! (?:of|that|for|you|i|to|in mind))", line)
            if m and num(m[1]) != counts[seat]:
                return True
            if re.search(r"\bi(?:'ve| have)(?: got)? no (?:more )?cards(?: left)?\b", line) and counts[seat]:
                return True
            names = {str(x).lower(): i for i, x in enumerate(view.get("names") or [])}
            others = [i for i in view["order"] if i != seat]
            m = re.search(rf"\b(you|{'|'.join(map(re.escape, names)) or 'you'})(?:'ve| have| has|'s|'re down to| are down to| is down to)(?: only| still| just| got)* {n_of} cards?\b(?! (?:of|that|for))", line)
            if m and all(counts[i] != num(m[2]) for i in ([names[m[1]]] if m[1] in names else others)):
                return True
            if re.search(r"^(?:that's my |my )?last card\b", line) and counts[seat] != 1:
                return True
        m = re.search(r"\bthe suit is(?: now| still)? (\w+)", line)
        return bool(m and m[1] in SUIT_WORDS and SUIT_WORDS[m[1]] != view["suit"])


def _playout(view, seat, hand, world, move, rng) -> float:
    """One round played on quickly from here with everybody playing sensibly: 1 if this seat's side gets out first, else 0 (a bit
    more for few cards when it drags on). The rules in short: only your own bluff is ever doubted, and a Carousel passes on the least useful card."""
    order, teams, stack = view["order"], view["teams"], view["opts"]["stack"]
    n, hands = len(order), {i: list(h) for i, h in world.items() if i >= 0}
    hands[seat], pile = list(hand), list(world[-1])
    at, way, suit, rank = order.index(seat), view["dir"], view["suit"], view["top"][1]
    due, due_kind = (view["pending"]["n"], view["pending"]["card"]) if view["pending"] else (0, "")

    def longest(h):
        c = [0, 0, 0, 0]
        for x in h:
            if x[0] != "*":
                c[SUITS.index(x[0])] += 1
        return SUITS[c.index(max(c))]

    def draw(h, k):
        for _ in range(min(k, len(pile))):
            h.append(pile.pop())
    first = True
    for _ in range(14 * n):
        me = order[at]
        h = hands[me]
        card = target = None
        if first:
            card, target = move.get("card"), move.get("with")
            if card is None and move["type"] == "draw":
                draw(h, 1)
                if h and (h[-1][0] == suit or h[-1][1] == rank):
                    card = h[-1]
        elif due:
            card = next((c for c in h if c[1] == due_kind), None) if stack else None
            if card is None:
                draw(h, due)
                due = 0
                at = (at + way) % n
                continue
        else:
            nxt = order[(at + way) % n]
            hot = len(hands[nxt]) <= 2 and teams[nxt] != teams[me]
            best = -9.0
            wild = None
            for c in h:
                if c[0] == "*":
                    wild = c
                elif c[0] == suit or c[1] == rank:
                    x = rng.random() * 2 + (2.0 if hot and c[1] in "zgb" else 0.5 if not c[1].isdigit() else 0.0)
                    if c[1] == "s":
                        x -= 3 if min(len(z) for z in hands.values()) >= len(h) - 1 else -3
                    if x > best:
                        best, card = x, c
            if card is None and wild and not (wild == "*a" and any(c[0] == suit for c in h)):
                card = wild
            if card is None:
                draw(h, 1)
                if h and pile and (h[-1][0] == suit or h[-1][1] == rank):
                    card = h[-1]
        if card is None:
            first = False
            at = (at + way) % n
            continue
        h.remove(card)
        if not h:
            return 1.0 if teams[me] == teams[seat] else 0.0
        caught = first and card == "*a" and view["opts"]["doubt"] and any(c[0] == suit for c in h) and rng.random() < 0.35
        suit, rank = card[0], card[1]
        if suit == "*":
            suit = first and move.get("suit") or longest(h)
        first = False
        if caught:                                         # a bluff that is doubted
            draw(h, due + 4)
            due = 0
            at = (at + way) % n
            continue
        steps = 1
        if rank == "z":
            steps = 2
        elif rank == "b":
            way = -way
            steps = 2 if n == 2 else 1
        elif rank in "ga":
            due, due_kind = due + (2 if rank == "g" else 4), rank
        elif rank == "s":
            if target is None:
                target = min((i for i in order if teams[i] != teams[me]), key=lambda i: len(hands[i]))
            hands[me], hands[target] = hands[target], hands[me]
        elif rank == "c":
            out = [(order[(k + way) % n], hands[i].pop(rng.randrange(len(hands[i])))) for k, i in enumerate(order) if hands[i]]
            for i, c in out:
                hands[i].append(c)
        at = (at + way * steps) % n
    size = sum(len(hands[i]) for i in order)
    return max(0.0, 0.5 - len(hands[seat]) / (size + 1))


GAME = CardChaos()
