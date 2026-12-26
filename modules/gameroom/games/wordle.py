"""Word Battle: find the hidden five-letter word in six guesses.

Marks for a guess are a string of five digits: 2 the letter is in that place, 1 it's in the word but somewhere else, 0 it isn't
(or not that many times). Places are 1-5 for people. Three ways to play: a race (everybody has their own board and the same
word; the others only ever see your colours), taking turns on one board, or together on one board.
The word lists are ours: data/wordle_answers.txt (what can be hidden) and data/wordle_guesses.txt (what else counts as a word).
"""

from __future__ import annotations

import math
import os
import random
import re
import string
import time
from functools import lru_cache
from typing import Any, Dict, List, Optional, Tuple

from modules.gameroom.core import Game, Illegal, Option, clean_text, event, number_in

TRIES, BREAK_S = 6, 9.0
COUNT = ("no", "one", "two", "three", "four", "five")
OPENERS = ("slate", "crane", "trace", "crate", "raise", "arise", "stare", "least", "later", "react")
CASUAL = ("house", "heart", "bread", "music", "plant", "light", "dream", "money", "beach", "story", "water", "train", "smile", "cloud", "party", "queen")


def _load(name: str) -> Tuple[str, ...]:
    with open(os.path.join(os.path.dirname(__file__), "data", name), encoding="utf-8") as f:
        return tuple(w for line in f if not line.startswith("#") for w in line.split())


@lru_cache(maxsize=1)
def answers() -> Tuple[str, ...]:
    return _load("wordle_answers.txt")


@lru_cache(maxsize=1)
def words() -> frozenset:
    return frozenset(answers()) | frozenset(_load("wordle_guesses.txt"))


def marks(guess: str, word: str) -> str:
    """Letters in place first; what's left of the word is then handed out from left to right, so a letter is marked only as often as it's there."""
    if guess == word:
        return "22222"
    left = [w for g, w in zip(guess, word) if g != w]
    out = []
    for g, w in zip(guess, word):
        if g == w:
            out.append("2")
        elif g in left:
            left.remove(g)
            out.append("1")
        else:
            out.append("0")
    return "".join(out)


def daily(date: str) -> str:
    """The same word for everybody on that date."""
    return random.Random(f"word battle {date}").choice(answers())


def facts(rows: List[Dict[str, Any]]) -> Dict[str, Any]:
    """What the rows prove. at: {place: letter}; never: the letters that can't be in each place; least and exact: how many of a letter there are."""
    at, never, least, exact = {}, [set() for _ in range(5)], {}, {}
    for r in rows:
        w, m = r["word"], r["marks"]
        if not w:
            continue
        for i, (c, x) in enumerate(zip(w, m)):
            if x == "2":
                at[i] = c
            else:
                never[i].add(c)
        for c in set(w):
            n = sum(a == c and x != "0" for a, x in zip(w, m))
            least[c] = max(least.get(c, 0), n)
            if any(a == c and x == "0" for a, x in zip(w, m)):
                exact[c] = n
    return {"at": at, "never": never, "least": {c: n for c, n in least.items() if n}, "exact": exact, "out": sorted(c for c, n in exact.items() if n == 0)}


def fits(word: str, rows: List[Dict[str, Any]]) -> bool:
    return all(not r["word"] or marks(r["word"], word) == r["marks"] for r in rows)


def unused(word: str, rows: List[Dict[str, Any]]) -> str:
    """Hard mode: what's wrong with this guess, or ""."""
    f = facts(rows)
    for i, c in sorted(f["at"].items()):
        if word[i] != c:
            return f"Hard mode: letter {i + 1} has to be {c.upper()}."
    for c, n in f["least"].items():
        if word.count(c) < n:
            return f"Hard mode: your guess has to use {c.upper()}{' twice' if n == 2 else f' {n} times' if n > 2 else ''}."
    return ""


def _colours(m: str) -> str:
    here, near = m.count("2"), m.count("1")
    if not here and not near:
        return "nothing"
    return ", ".join(x for x in (f"{COUNT[here]} in place" if here else "", f"{COUNT[near]} in the wrong place" if near else "") if x)


class WordBattle(Game):
    id = "wordle"
    keeps_plan = False
    name = "Word Battle"
    blurb = "Find the hidden five-letter word in six guesses: race, take turns or work together."
    category = "Words"
    rules = ("A five-letter word is hidden and you have six guesses. After a guess every letter gets a mark: in place (green), in the word but somewhere else (yellow), "
             "or not in the word (grey). A letter is only marked as often as it's really there. "
             "Race: everybody guesses the same word at the same time on their own board and sees only the colours of the others; fewest guesses wins the round, then the shorter time. "
             "Taking turns: one board for all, and whoever finds the word wins the round. Together: one board, and you win if you find most of the words. "
             "A guess that isn't in the word list doesn't cost anything.")
    seats = (1, 4)
    options = (
        Option("mode", "How to play", (("race", "Race"), ("turns", "Taking turns"), ("together", "Together")), "race"),
        Option("rounds", "Words", ((1, "One"), (3, "Three"), (5, "Five")), 1),
        Option("puzzle", "Word", (("unlimited", "A new one every time"), ("daily", "Today's word (one round)")), "unlimited"),
        Option("hard", "Hard mode", ((False, "Off"), (True, "On: letters you've found must be used")), False),
        Option("timer", "Clock", ((0, "Off"), (60, "60 seconds"), (120, "120 seconds")), 0),
    )
    assist = "a solver that knows the word list"
    hidden = True
    reply_tokens = 130
    spoken = "my guess is house"

    def is_coop(self, opts):
        return opts.get("mode") == "together"

    # ---- rules ----
    def setup(self, seats, opts, teams, rng):
        day = time.strftime("%Y-%m-%d", time.localtime()) if opts["puzzle"] == "daily" else ""
        s = {"mode": opts["mode"], "rounds": 1 if day else opts["rounds"], "day": day, "hard": opts["hard"], "timer": opts["timer"], "seats": seats,
             "round": 0, "points": [0] * seats, "past": [], "phase": "guess"}
        self._deal(s, rng, 0.0)
        return s

    @staticmethod
    def _shared(s) -> bool:
        return s["mode"] != "race"

    def _deal(self, s, rng, now):
        s["round"] += 1
        old = {p["word"] for p in s["past"]}
        s["word"] = daily(s["day"]) if s["day"] else rng.choice([w for w in answers() if w not in old])
        s["boards"] = [{"rows": [], "done": "", "time": 0.0} for _ in range(1 if self._shared(s) else s["seats"])]
        s["phase"], s["start"], s["to"] = "guess", now, (s["round"] - 1) % s["seats"]
        s["until"] = now + s["timer"] if s["timer"] else None

    def turn(self, s):
        if s["phase"] != "guess":
            return []
        return [s["to"]] if self._shared(s) else [i for i, b in enumerate(s["boards"]) if not b["done"]]

    def play(self, s, seat, action, rng, now):
        w = clean_text(action["word"], 40).lower()
        if not re.fullmatch(r"[a-z]{5}", w):
            raise Illegal("A guess is one word of five letters.")
        board = s["boards"][0 if self._shared(s) else seat]
        if w not in words():
            raise Illegal(f"{w.upper()} isn't in the word list. It didn't cost a guess.")
        if any(r["word"] == w for r in board["rows"]):
            raise Illegal(f"{w.upper()} has been tried already.")
        if s["hard"] and (why := unused(w, board["rows"])):
            raise Illegal(why)
        m = marks(w, s["word"])
        board["rows"].append({"word": w, "marks": m, "seat": seat})
        n = len(board["rows"])
        if m == "22222":
            board["done"], board["time"] = "solved", round(max(0.0, now - s["start"]), 1)
        elif n == TRIES:
            board["done"] = "failed"
        if self._shared(s):
            text = f"{{{seat}}} guesses {w.upper()}" + (", and that's the word!" if board["done"] == "solved" else f": {_colours(m)}.")
        elif board["done"] == "solved":
            text = f"{{{seat}}} has found the word with {COUNT[n]} {'guess' if n == 1 else 'guesses'}!" if n < TRIES else f"{{{seat}}} has found the word with the last guess!"
        else:
            text = f"{{{seat}}}, guess {n}: {_colours(m)}." + (" No guesses left." if board["done"] else "")
        out = [event("solved" if board["done"] == "solved" else "failed" if board["done"] else "guess", text, seat,
                     (2 if n <= 2 else 1) if board["done"] == "solved" else 1 if board["done"] else 0, board=0 if self._shared(s) else seat, row=n - 1, marks=m)]
        if self._shared(s) and not board["done"]:
            s["to"] = (seat + 1) % s["seats"]
            s["until"] = now + s["timer"] if s["timer"] else None
        return out + self._round_over(s, now)

    def _round_over(self, s, now):
        if not all(b["done"] for b in s["boards"]):
            return []
        solved = [i for i, b in enumerate(s["boards"]) if b["done"] == "solved"]
        if not solved:
            by = []
        elif s["mode"] == "together":
            by = list(range(s["seats"]))
        elif s["mode"] == "turns":
            by = [s["boards"][0]["rows"][-1]["seat"]]
        else:
            key = lambda i: (len(s["boards"][i]["rows"]), s["boards"][i]["time"])       # noqa: E731
            by = [i for i in solved if key(i) == min(map(key, solved))]
        for i in by:
            s["points"][i] += 1
        s["past"].append({"word": s["word"], "by": by, "tries": [len(b["rows"]) if b["done"] == "solved" else 0 for b in s["boards"]], "times": [b["time"] for b in s["boards"]]})
        last = s["round"] >= s["rounds"]
        s["phase"], s["until"] = ("over", None) if last else ("break", now + BREAK_S)
        text = f"The word was {s['word'].upper()}."
        if s["seats"] > 1 and s["mode"] != "together":
            text += f" {' and '.join(f'{{{i}}}' for i in by)} {'wins' if len(by) == 1 else 'share'} the round." if by else " Nobody found it."
        return [event("round", text, by[0] if len(by) == 1 else None, 2 if last else 1, word=s["word"], by=by)]

    def deadline(self, s):
        return s["until"]

    def expire(self, s, rng, now):
        if s["phase"] == "break":
            self._deal(s, rng, now)
            return [event("deal", f"Word {s['round']} of {s['rounds']} is ready.")]
        if s["phase"] != "guess":
            return []
        out = []
        if self._shared(s):
            b, seat = s["boards"][0], s["to"]
            b["rows"].append({"word": "", "marks": "", "seat": seat})
            out.append(event("late", f"{{{seat}}} ran out of time, and that guess is gone.", seat, 1))
            if len(b["rows"]) >= TRIES:
                b["done"] = "failed"
            else:
                s["to"], s["until"] = (seat + 1) % s["seats"], now + s["timer"]
        else:
            for i, b in enumerate(s["boards"]):
                if not b["done"]:
                    b["done"] = "failed"
                    out.append(event("late", f"{{{i}}} ran out of time.", i, 1))
        return out + self._round_over(s, now)

    def over(self, s):
        if s["phase"] != "over":
            return None
        n, one = s["seats"], s["rounds"] == 1
        last = s["past"][-1]
        scores = {} if one else {str(i): p for i, p in enumerate(s["points"])}
        if n == 1 or s["mode"] == "together":
            k = s["points"][0]
            why = (f"{last['word'].upper()} in {last['tries'][0]}" if k else f"the word was {last['word'].upper()}") if one else f"{k} of {s['rounds']} words found"
            return {"winners": list(range(n)) if k * 2 > s["rounds"] else [], "why": why, "scores": scores, "coop": True}     # alone counts as won or lost too, never as a draw
        top = [i for i in range(n) if s["points"][i] == max(s["points"])]
        why = f"the word was {last['word'].upper()}" if one else f"{max(s['points'])} of {s['rounds']} words"
        if len(top) > 1 and s["mode"] == "race" and max(s["points"]):
            used = {i: (sum(p["tries"][i] or TRIES + 1 for p in s["past"]), sum(p["times"][i] for p in s["past"])) for i in top}
            best = min(used.values())
            if any(u != best for u in used.values()):
                top, why = [i for i in top if used[i] == best], why + ", with fewer guesses or less time"
        return {"winners": top if len(top) < n else [], "why": why if len(top) < n or one else "the same number of words", "scores": scores}

    def view(self, s, seat):
        shown, race = s["phase"] != "guess", not self._shared(s)
        boards = [{"rows": [{**r, "word": r["word"] if shown or not race or i == seat else None} for r in b["rows"]], "done": b["done"], "time": b["time"]}
                  for i, b in enumerate(s["boards"])]
        v = {k: s[k] for k in ("mode", "rounds", "day", "hard", "timer", "seats", "round", "points", "past", "phase", "to")}
        return {**v, "boards": boards, "mine": (seat if race else 0) if seat is not None else None, "word": s["word"] if shown else None}

    def secrets(self, s, seat):
        """In a race the others mustn't hear what your letters were."""
        return [r["word"] for r in s["boards"][seat]["rows"] if r["word"]] if s["phase"] == "guess" and not self._shared(s) else []

    # ---- a sister's turn ----
    def brief(self, view, seat):
        out, names = [], view.get("names")
        if view["rounds"] > 1:
            others = ", ".join(str(p) for i, p in enumerate(view["points"]) if i != seat)
            out.append(f"Word {view['round']} of {view['rounds']}. " + (f"Found so far: {view['points'][seat]}." if view["mode"] == "together" or not others else f"Rounds won: you {view['points'][seat]}, the others {others}."))
        if view["phase"] != "guess":
            return "\n".join(out + [f"The word was {view['word'].upper()}."])
        b = view["boards"][view["mine"]]
        rows = b["rows"]
        if view["mode"] == "race":
            for i, o in enumerate(view["boards"]):
                if i != seat:
                    n = len(o["rows"])
                    out.append(f"{names[i] if names else 'The other player' if view['seats'] == 2 else f'Player {i + 1}'} " + (f"found it with {n}." if o["done"] == "solved" else "didn't find it." if o["done"]
                               else f"has made {n} {'guess' if n == 1 else 'guesses'}" + (f", the last one with {_colours(o['rows'][-1]['marks'])}." if n else ".")))
            if b["done"]:
                return "\n".join(out + [f"You found the word with {len(rows)}." if b["done"] == "solved" else "You're out of guesses and haven't found it."])
        for n, r in enumerate(rows, 1):
            who = "" if view["mode"] == "race" else " (you)" if r["seat"] == seat else f" ({names[r['seat']]})" if names else " (somebody else)"
            out.append(f"Guess {n}{who}: " + (" ".join(f"{c.upper()}={('no', 'elsewhere', 'in place')[int(x)]}" for c, x in zip(r["word"], r["marks"])) if r["word"] else "lost, out of time"))
        left = TRIES - len(rows)
        if not any(r["word"] for r in rows):
            return "\n".join(out + [f"Nothing is known about the word yet. {left} guesses left. Any five-letter word will do."])
        f = facts(rows)
        out.append("The word looks like this: " + " ".join(f["at"].get(i, "_").upper() for i in range(5)))
        for c, n in sorted(f["least"].items()):
            sure = [i for i, x in f["at"].items() if x == c]
            if len(sure) < n:
                can = [str(i + 1) for i in range(5) if i not in f["at"] and c not in f["never"][i]]
                out.append(f"It has {COUNT[n - len(sure)]} {'more ' if sure else ''}{c.upper()}, only possible as letter {' or '.join(can)}.")
            if f["exact"].get(c) == n:
                out.append(f"It has exactly {COUNT[n]} {c.upper()}.")
        tried = {c for r in rows for c in r["word"]}
        out.append("Not in the word: " + (" ".join(c.upper() for c in f["out"]) or "nothing ruled out yet") + ".")
        out.append("Letters nobody has tried: " + " ".join(c.upper() for c in string.ascii_lowercase if c not in tried) + ".")
        out.append(f"{left} {'guess' if left == 1 else 'guesses'} left.{' Hard mode: every letter found so far has to be in your guess.' if view['hard'] else ''} The hidden word is a common one, never a plural with S.")
        if view["mode"] == "turns":
            out.append("What your guess shows, the next player sees too.")
        return "\n".join(out)

    def how(self, view, seat):
        return "one real five-letter word, like WORDS"

    def read(self, text, view, seat):
        text = str(text)[:400]
        if m := re.search(r"(?<![A-Za-z])([A-Za-z])((?:[\s\-.,]+[A-Za-z]){4})(?![A-Za-z])", text):
            return {"word": re.sub(r"[^a-z]", "", m.group(0).lower())}
        found = re.findall(r"(?<![A-Za-z'])[A-Za-z]{5}(?![A-Za-z'])", text)
        if not found:
            one = re.fullmatch(r"\W*([A-Za-z]+)\W*", text)
            raise Illegal(f"{one.group(1).upper()} has {len(one.group(1))} letters, and it has to be five." if one and len(one.group(1)) < 20 else "Write one word of five letters.")
        real = [w for w in found if w.lower() in words()]
        return {"word": (next((w for w in found if w.isupper()), None) or (real or found)[0]).lower()}

    def heard(self, text, view, seat):
        low = text.lower().strip(" .,!?\"'")
        if view["phase"] != "guess":
            return None
        m = re.fullmatch(r"(?:(?:(?:ok(?:ay)?|um|so|well|then|now),? )*)(my (?:next |first |last )?guess is|(?:i'?ll |let'?s |let me |i want to |i'?m going to )?(?:guess|try|go with|enter)|(?:is|play|try|guess) the word|the word is)(?: the word)?[:,]? ([a-z](?:[ \-.]*[a-z]){4})", low)
        if not m:
            return None
        spelled = re.fullmatch(r"[a-z](?:[ \-.]+[a-z]){4}", m.group(2))
        w = re.sub(r"[^a-z]", "", m.group(2))
        if not spelled and not re.fullmatch(r"[a-z]{5}", m.group(2)):
            return None                                                                # "try to be nice" isn't a guess
        if w not in words() or (not spelled and "the word" not in low and w in ("again", "later", "those", "these", "their", "there", "first", "other", "maybe", "wrong", "right", "never", "sleep", "sushi", "music", "video", "lunch", "night", "today", "ready", "party", "water", "pizza", "games", "after")):
            return {"word": w} if m.group(1).startswith("my ") else None
        return {"word": w}

    def pace(self, view, seat):
        """In a race a computer player thinks about as long as a person would, and longer as it gets tricky."""
        if view["mode"] != "race" or view["phase"] != "guess" or view["seats"] == 1:
            return 0.0
        rows = view["boards"][seat]["rows"]
        t = 5.0 + 1.5 * len(rows) + random.Random(f"{seat}{view['round']}{[r['word'] for r in rows]}").random() * 5
        t *= 0.5 if any(b["done"] for b in view["boards"]) else 1.0                 # somebody is waiting
        return min(t, view["timer"] / 9) if view["timer"] else t

    # ---- computer opponent: only the rows it can see ----
    @staticmethod
    def candidates(rows: List[Dict[str, Any]]) -> List[str]:
        tried = {r["word"] for r in rows}
        return [w for w in answers() if w not in tried and fits(w, rows)] or [w for w in sorted(words()) if w not in tried and fits(w, rows)]

    @staticmethod
    def _split(guess: str, pool: List[str]) -> Dict[str, int]:
        out: Dict[str, int] = {}
        for w in pool:
            m = marks(guess, w)
            out[m] = out.get(m, 0) + 1
        return out

    def ranked(self, view, seat, rng) -> Tuple[List[Tuple[float, str, float]], int]:
        """([(how good, guess, words left after it on average)], how many words fit), best first."""
        rows = view["boards"][view["mine"]]["rows"]
        fit = self.candidates(rows)
        n, left = len(fit), TRIES - len(rows)
        pool = fit if n <= 260 else rng.sample(fit, 260)
        tries = list(fit if n <= 90 else rng.sample(fit, 90))
        inside = set(tries)
        if n > 2 and left > 1:
            tried = {r["word"] for r in rows}
            more = [w for w in answers() if w not in inside and w not in tried and not (view["hard"] and unused(w, rows))]
            tries += rng.sample(more, min(len(more), max(0, 90_000 // len(pool) - len(tries)), 700))
        win = lambda k: 1.0 if k == 1 else 0.5 if k == 2 else 0.55              # noqa: E731  the next player's chance with k words left
        out = []
        for g in tries:
            split = self._split(g, pool)
            total, hit = len(pool), split.get("22222", 0)
            rest = [k for m, k in split.items() if m != "22222"]
            if view["mode"] == "turns" and view["seats"] > 1:                     # finding it matters, and so does what it leaves for the next player
                good = (hit + sum(k * (1 - win(k)) for k in rest) * (left > 1)) / total
            else:
                good = -sum(k / total * math.log2(k / total) for k in split.values()) + (0.6 if left > 1 else 99) * (g in inside) / n ** 0.5
            out.append((good, g, sum(k * k for k in rest) / total * n / total))
        return sorted(out, key=lambda x: (-x[0], x[1])), n

    def bot(self, view, seat, level, rng):
        rows = view["boards"][view["mine"]]["rows"]
        tried = {r["word"] for r in rows}
        if level == "hard":
            return {"word": rng.choice(OPENERS) if not tried - {""} and view["mode"] != "turns" else self.ranked(view, seat, rng)[0][0][1]}
        if level == "medium":
            return {"word": rng.choice([w for w in OPENERS + CASUAL if w not in tried] if not tried - {""} else self.candidates(rows))}
        if not tried - {""}:
            return {"word": rng.choice(CASUAL)}
        f = facts([r for r in rows if r["word"]][-3:])                              # easy looks at letters, forgets some, and doesn't count
        skip = {c for c in f["out"] if rng.random() < 0.3}
        at = {i: c for i, c in f["at"].items() if rng.random() < 0.93}
        need = [c for c in f["least"] if rng.random() < 0.8]
        minds = [rng.random() < 0.6 for _ in range(5)]
        ok = [w for w in answers() if w not in tried and all(w[i] == c for i, c in at.items()) and all(c in w for c in need) and not any(c in w for c in f["out"] if c not in skip)
              and not any(minds[i] and w[i] in f["never"][i] for i in range(5)) and not (view["hard"] and unused(w, rows))]
        return {"word": rng.choice(ok or self.candidates(rows))}

    def chance(self, view, seat, rng):
        return {"word": rng.choice(answers())}

    def hint(self, view, seat, rng):
        best, n = self.ranked(view, seat, rng)
        rows = view["boards"][view["mine"]]["rows"]
        said = [f"{w.upper()} ({'could be it' if fits(w, rows) else 'can not be it, but it tells a lot'}, about {max(0.0, left):.1f} left after it)" for _, w, left in best[:4]]
        return f"{n} {'word fits' if n == 1 else 'words fit'}. Good guesses: {', '.join(said)}."

    # ---- the rest ----
    def feats(self, s, seat):
        out, race = [], not self._shared(s)
        mine = [p["tries"][seat if race else 0] if race or s["mode"] == "together" or seat in p["by"] else 0 for p in s["past"]]
        if 1 in mine:
            out.append("First guess")
        if 2 in mine:
            out.append("Solved in two")
        if TRIES in mine:
            out.append("Last guess")
        if s["rounds"] > 1 and len(s["past"]) == s["rounds"] and all(mine) and all(seat in p["by"] for p in s["past"]):
            out.append("Every single word")
        if s["hard"] and s["rounds"] > 1 and all(mine) and race:
            out.append("Hard as nails")
        return out

    def false_claim(self, line, view, seat):
        if view["phase"] != "guess":
            return False
        b = view["boards"][view["mine"]] if seat is not None else None
        soon = re.search(r"\b(?:if|when|once|until|almost|nearly|haven't|not|didn't|never|gonna|going to|will|think|bet|before|about to|who|has|you|they)\b|'ll|\?", line)
        if (b is None or b["done"] != "solved") and re.search(r"\b(?:(?:got|solved|found|nailed|cracked) it\b(?! (?:from|in|on|at|this|wrong|right|thanks|for)|, (?:thanks|thank))|figured it out|that's the word|i know the word|i've got the word|i(?:'ve)? (?:solved|found|got|guessed) the word|all greens?\b)", line) and not soon:
            return True
        rows = [r for r in b["rows"] if r["word"]] if b else []
        if m := re.search(r"\b(\w+) greens?\b", line):
            n = {"a": 1, "no": 0}.get(m.group(1), number_in(m.group(1)))
            shown = {r["marks"].count("2") for r in rows} | {r["marks"].count("2") for x in view["boards"] for r in x["rows"]}
            if n is not None and n not in shown | {len(facts(rows)["at"])} and not soon:
                return True
        if b and (m := re.search(r"\b(\w+) (?:guess|guesses|tries|try) left\b", line)):
            n = number_in(m.group(1))
            return n is not None and n not in {TRIES - len(x["rows"]) for x in view["boards"]} | {TRIES - len(b["rows"]) - 1}
        return False


GAME = WordBattle()
