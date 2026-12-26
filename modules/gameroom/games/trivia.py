"""Trivia Showdown: questions with four choices, at the same time, on the buzzer, or together against a target.

The questions are our own, in data/trivia_*.json: category -> easy, medium, hard -> [question, right choice, three wrong ones,
one sentence about it]. A question goes card (what's coming), read (buzzer only: everybody reads, nobody can answer), ask, reveal.
The right choice is in the state from the start, and in a view only from the reveal on.
"""

from __future__ import annotations

import json
import re
from pathlib import Path
from typing import Any, Dict, List, Optional

from modules.gameroom.core import Game, Illegal, Option, event, number_in, whole

CATEGORIES = (("animals", "Animals"), ("space", "Space"), ("places", "Places"), ("history", "History"), ("science", "Science"), ("body", "The human body"),
              ("food", "Food and drink"), ("music", "Music"), ("art", "Books and art"), ("sports", "Sports and games"), ("numbers", "Numbers and shapes"), ("myths", "Myths and legends"))
NAMES = dict(CATEGORIES)
HARDNESS = ("easy", "medium", "hard")
WORTH = {"easy": 100, "medium": 200, "hard": 300}
NEED = {"easy": 0.8, "medium": 0.7, "hard": 0.5, "mixed": 0.7}       # the share to get right together, or playing alone
CARD_S, READ_S = 2.5, 3.5
LETTERS = "ABCD"
KNOWS = {"easy": {"easy": 0.62, "medium": 0.4, "hard": 0.28}, "medium": {"easy": 0.86, "medium": 0.66, "hard": 0.45}, "hard": {"easy": 0.97, "medium": 0.88, "hard": 0.75}}


def _bank() -> Dict[str, Dict[str, List[List[str]]]]:
    out: Dict[str, Any] = {}
    for path in sorted((Path(__file__).parent / "data").glob("trivia_*.json")):
        out.update(json.loads(path.read_text(encoding="utf-8")))
    return out


BANK = _bank()
STUDIED = {q[0]: q[1] for levels in BANK.values() for qs in levels.values() for q in qs}       # what a computer player may have learnt by heart


def plain(text: str) -> str:
    return " ".join(re.sub(r"[^\w\s.-]", "", text.lower()).split()).strip(". ")


def bare(text: str) -> str:
    return re.sub(r"^(?:the|a|an|by|in) ", "", plain(text))


class Trivia(Game):
    id = "trivia"
    keeps_plan = False
    name = "Trivia Showdown"
    blurb = "Quick questions, four answers each: all at once, on the buzzer, or together against a target."
    category = "Party"
    rules = ("Every question has four answers, and one is right. An easy question is worth 100 points, a medium one 200, a hard one 300. "
             "All at once: everybody answers in secret, and a right answer earns up to half as much again for speed. "
             "Buzzer: after a moment to read, the first right answer takes the points; a wrong one costs half of them and locks you out of that question. "
             "Together: a question counts when at least half of you get it right, and you win by reaching the target; playing alone works the same way. "
             "With teams, the points of a side are added up. Computer opponents have studied the questions: easy ones remember few of the answers, hard ones most.")
    seats = (1, 8)
    team_sizes = (2, 3, 4)
    options = (Option("mode", "How to play", (("showdown", "All at once"), ("buzzer", "Buzzer"), ("together", "Together")), "showdown"),
               Option("topic", "Category", (("all", "All of them"),) + CATEGORIES, "all"),
               Option("difficulty", "Difficulty", (("mixed", "Mixed, getting harder"), ("easy", "Easy"), ("medium", "Medium"), ("hard", "Hard")), "mixed"),
               Option("questions", "Questions", ((5, "5"), (10, "10"), (15, "15")), 10),
               Option("time", "Time for a question", ((15, "15 seconds"), (25, "25 seconds"), (40, "40 seconds")), 25),
               Option("explain", "Explanations", ((True, "On"), (False, "Off")), True))
    hidden = True
    reply_tokens = 90
    spoken = "answer B"

    def is_coop(self, opts):
        return opts.get("mode") == "together"

    # ---- rules ----
    @staticmethod
    def pick(topic, difficulty, count, rng):
        """[(category, level, question)]: categories take turns, mixed gets harder; a category that runs out of a level goes on with the nearest."""
        topics = [topic] * count
        if topic != "all":
            order = [topic]
        else:
            order = rng.sample(list(BANK), len(BANK))
            topics = [order[i % len(order)] for i in range(count)]
        piles = {(c, lv): rng.sample(BANK[c][lv], len(BANK[c][lv])) for c in order for lv in HARDNESS}
        out = []
        for i, c in enumerate(topics):
            want = HARDNESS[i * 3 // count] if difficulty == "mixed" else difficulty
            near = sorted(HARDNESS, key=lambda lv: (abs(HARDNESS.index(lv) - HARDNESS.index(want)), HARDNESS.index(lv)))
            lv = next(x for x in near if piles[c, x])
            out.append((c, lv, piles[c, lv].pop()))
        return out

    def setup(self, seats, opts, teams, rng):
        qs = []
        for c, lv, (q, right, *wrong, why) in self.pick(opts["topic"], opts["difficulty"], opts["questions"], rng):
            choices = [right] + wrong
            rng.shuffle(choices)
            qs.append({"category": c, "level": lv, "q": q, "choices": choices, "right": choices.index(right), "why": why})
        count = len(qs)
        need = -int(-round(NEED[opts["difficulty"]] * count, 6) // 1) if self.is_coop(opts) or seats == 1 else None
        return {"mode": opts["mode"], "qs": qs, "n": 0, "stage": "card", "until": CARD_S, "span": CARD_S, "time": opts["time"], "explain": opts["explain"],
                "sides": list(teams), "scores": [0] * seats, "answers": {}, "waits": {}, "gained": [0] * seats, "marks": [], "firsts": [0] * seats,
                "need": need, "reached": 0, "behind": [], "done": False}

    def turn(self, s):
        return [i for i in range(len(s["scores"])) if str(i) not in s["answers"]] if s["stage"] == "ask" and not s["done"] else []

    def play(self, s, seat, action, rng, now):
        if s["done"]:
            raise Illegal("The match is over.")
        if s["stage"] != "ask":
            raise Illegal("Nobody can answer right now.")
        if str(seat) in s["answers"]:
            raise Illegal("You've answered this one already.")
        what = action.get("type")
        if what == "wait":                                       # a computer player taking its time to read: changes nothing that matters
            n = s["waits"].get(str(seat), 0)
            if n >= 4:
                raise Illegal("You've waited long enough.")
            s["waits"][str(seat)] = n + 1
            return []
        if what != "answer":
            raise Illegal("Pick one of the four answers.")
        c = whole(action.get("choice"), 0, 3, "answer")
        q = s["qs"][s["n"]]
        if s["mode"] == "buzzer" and any(a["choice"] == c for a in s["answers"].values()):
            raise Illegal("That answer was wrong already.")
        s["answers"][str(seat)] = {"choice": c, "at": round(now, 2)}
        worth = WORTH[q["level"]]
        if s["mode"] == "buzzer":
            said = q["choices"][c]
            if c == q["right"]:
                s["gained"][seat] = worth
                s["firsts"][seat] += 1
                return [event("buzz", f"{{{seat}}} buzzes: {said}. Right, {worth} points.", seat, 0, choice=c, right=True)] + self.reveal(s, now, quiet=True)
            s["gained"][seat] = -(worth // 2)
            out = [event("buzz", f"{{{seat}}} buzzes: {said}. Wrong, and {worth // 2} points gone.", seat, 0, choice=c, right=False)]
        else:
            if c == q["right"]:
                left = max(0.0, min(1.0, (s["until"] - now) / s["time"]))
                s["gained"][seat] = worth + (int(worth / 2 * left / 10) * 10 if s["mode"] == "showdown" else 0)
                if s["mode"] == "showdown" and not any(a["choice"] == c for i, a in s["answers"].items() if i != str(seat)):
                    s["firsts"][seat] += 1
            out = [event("answer", f"{{{seat}}} has answered.", seat)]
        return out if self.turn(s) else out + self.reveal(s, now)

    def reveal(self, s, now, quiet=False):
        q, last = s["qs"][s["n"]], s["n"] == len(s["qs"]) - 1
        right = [i for i in range(len(s["scores"])) if s["answers"].get(str(i), {}).get("choice") == q["right"]]
        before = self.leaders(s)
        s["scores"] = [a + b for a, b in zip(s["scores"], s["gained"])]
        s["marks"].append([i in right for i in range(len(s["scores"]))])
        if len(right) * 2 >= len(s["scores"]):
            s["reached"] += 1
        after = self.leaders(s)
        s["stage"], s["span"] = "reveal", 9.0 if s["explain"] else 4.5
        s["until"] = now + s["span"]
        half = (len(s["qs"]) + 1) // 2
        if s["n"] + 1 == half:
            totals = self.totals(s)
            s["behind"] = [t for t in totals if totals[t] == min(totals.values()) < max(totals.values())]
        names = " and ".join(f"{{{i}}}" for i in right)
        text = f"The answer was {q['choices'][q['right']]}."
        if not quiet:
            text += " Nobody had it." if not right else " Everybody had it." if len(right) == len(s["scores"]) > 1 else f" {names} had it."
        big = 0
        if len(after) == 1 and after != before and s["n"] and s["need"] is None:
            who = [i for i, t in enumerate(s["sides"]) if t == after[0]]
            text += f" {' and '.join(f'{{{i}}}' for i in who)} {'takes' if len(who) == 1 else 'take'} the lead."
            big = 1
        elif s["need"] is not None and right and s["reached"] == s["need"] and len(right) * 2 >= len(s["scores"]):
            text, big = text + " That's the target reached.", 2
        elif not right and q["level"] == "easy" and len(s["scores"]) > 1:
            big = 1
        return [event("reveal", text, None, 2 if last else big, right=q["right"], who=right)]

    @staticmethod
    def totals(s) -> Dict[int, int]:
        out: Dict[int, int] = {}
        for t, x in zip(s["sides"], s["scores"]):
            out[t] = out.get(t, 0) + x
        return out

    def leaders(self, s) -> List[int]:
        totals = self.totals(s)
        return sorted(t for t, x in totals.items() if x == max(totals.values()))

    def deadline(self, s):
        return None if s["done"] else s["until"]

    def expire(self, s, rng, now):
        if s["stage"] == "card":
            s["stage"], s["span"] = ("read", READ_S) if s["mode"] == "buzzer" else ("ask", float(s["time"]))
        elif s["stage"] == "read":
            s["stage"], s["span"] = "ask", float(s["time"])
        elif s["stage"] == "ask":
            return self.reveal(s, now)
        elif s["n"] + 1 == len(s["qs"]):
            s["done"], s["stage"], s["until"] = True, "over", None
            return [event("end", "That was the last question.", None, 0)]
        else:
            s["n"] += 1
            s["stage"], s["span"], s["answers"], s["waits"], s["gained"] = "card", CARD_S, {}, {}, [0] * len(s["scores"])
            q = s["qs"][s["n"]]
            s["until"] = now + s["span"]
            return [event("card", f"Question {s['n'] + 1} of {len(s['qs'])}: {NAMES[q['category']]}, {q['level']}.", None, 0, category=q["category"])]
        s["until"] = now + s["span"]
        return []

    def over(self, s):
        if not s["done"]:
            return None
        scores = {str(i): x for i, x in enumerate(s["scores"])}
        if s["need"] is not None:
            return {"winners": list(range(len(s["scores"]))) if s["reached"] >= s["need"] else [], "why": f"{s['reached']} of {len(s['qs'])} right, {s['need']} needed",
                    "scores": scores}
        top, totals = self.leaders(s), self.totals(s)
        if len(top) == len(totals):
            return {"winners": [], "why": f"{totals[top[0]]} points each", "scores": scores}
        second = max(x for t, x in totals.items() if t not in top)
        return {"winners": [i for i, t in enumerate(s["sides"]) if t in top], "why": f"{totals[top[0]]} points to {second}", "scores": scores}

    # ---- what a seat knows ----
    def view(self, s, seat):
        q, shown, me = s["qs"][s["n"]], s["stage"] in ("read", "ask", "reveal"), str(seat)
        open_now = s["stage"] in ("reveal", "over")
        mine = s["answers"].get(me)
        v = {"mode": s["mode"], "stage": s["stage"], "n": s["n"] + 1, "of": len(s["qs"]), "category": q["category"], "topic": NAMES[q["category"]], "level": q["level"], "worth": WORTH[q["level"]],
             "q": q["q"] if shown else None, "choices": q["choices"] if shown else None, "answered": sorted(int(i) for i in s["answers"]), "mine": mine["choice"] if mine and shown else None,
             "waits": s["waits"].get(me, 0), "out": [{"seat": int(i), "choice": a["choice"]} for i, a in s["answers"].items()] if s["mode"] == "buzzer" and s["stage"] == "ask" else [],
             "scores": s["scores"], "sides": s["sides"], "marks": s["marks"], "need": s["need"], "reached": s["reached"], "span": s["span"], "result": None, "review": None}
        if open_now:
            v["result"] = {"right": q["right"], "picks": {i: a["choice"] for i, a in s["answers"].items()}, "gained": s["gained"], "why": q["why"] if s["explain"] else ""}
        if s["done"]:
            v["review"] = [{"q": x["q"], "right": x["choices"][x["right"]], "category": x["category"], "level": x["level"]} for x in s["qs"]]
        return v

    def secrets(self, s, seat):
        """While others are still thinking, none of the four answers is said out loud."""
        return list(s["qs"][s["n"]]["choices"]) if s["stage"] in ("read", "ask") and seat is not None else []

    # ---- a sister's turn ----
    def brief(self, view, seat):
        me = seat if seat is not None else 0
        out = [f"Question {view['n']} of {view['of']}, {view['topic']}, {view['level']}, worth {view['worth']} points."]
        if view["need"] is not None:
            out.append(f"Right so far: {view['reached']}, and you need {view['need']} of {view['of']}.")
        elif len(view["scores"]) > 1:
            out.append(f"You have {view['scores'][me]} points; the others: {', '.join(str(x) for i, x in enumerate(view['scores']) if i != me)}.")
        if view["choices"]:
            gone = {x["choice"] for x in view["out"]}
            out.append(view["q"])
            out += [f"{LETTERS[i]}: {c}" + (" (somebody said this: wrong)" if i in gone else "") for i, c in enumerate(view["choices"])]
        if view["stage"] == "ask":
            if view["mine"] is not None:
                out.append(f"You've answered {LETTERS[view['mine']]}. Whether it's right shows when everybody has answered.")
            elif view["mode"] == "buzzer":
                out.append("The first right answer takes the points; a wrong one costs you half of them.")
        if view["result"] and view["choices"]:
            r = view["result"]
            pick = r["picks"].get(str(me))
            out.append(f"The right answer was {view['choices'][r['right']]}. " + ("You gave no answer." if pick is None else "You had it right." if pick == r["right"] else f"You said {view['choices'][pick]}, which was wrong."))
        return "\n".join(out)

    def how(self, view, seat):
        return "one letter: A, B, C or D"

    @staticmethod
    def _named(text, choices) -> Optional[int]:
        """The one choice whose words are in the text; a choice inside a longer one that's also there doesn't count."""
        low = f" {plain(text)} "
        hits = [i for i, c in enumerate(choices) if re.search(rf"(?<![\w.]){re.escape(bare(c))}(?![\w.]*\w)", low)]
        hits = [i for i in hits if not any(j != i and bare(choices[i]) in bare(choices[j]) for j in hits)]
        return hits[0] if len(hits) == 1 else None

    def read(self, text, view, seat):
        text = (text or "").strip()
        i = self._named(text, view["choices"] or [])
        if i is None:
            m = re.match(r"\W*([a-dA-D])(?![\w'])", text) or re.search(r"\b([A-D])\b", text)
            if not m:
                raise Illegal("Answer with one letter: A, B, C or D.")
            i = LETTERS.index(m.group(1).upper())
        return {"type": "answer", "choice": i}

    def heard(self, text, view, seat):
        if view["stage"] != "ask" or view["mine"] is not None or not view["choices"] or seat is None:
            return None
        low = plain(text)
        lead = r"(?:(?:the |my |my final )?answer(?: is)?|option|letter|i(?:'ll|ll)? (?:say|pick|choose|take|go with)|it's|its)"
        m = re.fullmatch(rf"(?:{lead} )?([bcd]|bee|cee|dee)|{lead} (a|ay|be|see|sea)", low)
        if m and not (low.startswith("it") and m.group(2)):
            return {"type": "answer", "choice": LETTERS.index({"ay": "a", "be": "b", "bee": "b", "see": "c", "sea": "c", "cee": "c", "dee": "d"}.get(m.group(1) or m.group(2), m.group(1) or m.group(2)).upper())}
        if low == "a":
            return {"type": "answer", "choice": 0}
        said = bare(re.sub(rf"^{lead} ", "", low))
        n = number_in(said) if said else None
        for i, c in enumerate(view["choices"]):
            if said and (said == bare(c) or n is not None and said.isalpha() and said not in ("to", "too", "for", "won", "ate") and bare(c).isdigit() and int(bare(c)) == n):
                return {"type": "answer", "choice": i}
        return None

    # ---- computer players: they've studied the question bank, more or less well ----
    def bot(self, view, seat, level, rng):
        n = len(view["scores"])
        waits = max(0, {"easy": 3, "medium": 2, "hard": 1}[level] - (0 if n < 3 else 1 if n < 5 else 3))      # a big table takes turns to think as it is
        if view["waits"] < waits:
            return {"type": "wait"}
        gone = {x["choice"] for x in view["out"]}
        knows = STUDIED.get(view["q"])
        right = view["choices"].index(knows) if knows in view["choices"] else None
        if right is not None and rng.random() < KNOWS[level][view["level"]]:
            return {"type": "answer", "choice": right}
        rest = [i for i in range(4) if i not in gone and i != right]
        return {"type": "answer", "choice": rng.choice(rest or [i for i in range(4) if i not in gone])}

    def chance(self, view, seat, rng):
        gone = {x["choice"] for x in view["out"]}
        return {"type": "answer", "choice": rng.choice([i for i in range(4) if i not in gone])}

    def pace(self, view, seat):
        return 1.2 if view["stage"] == "ask" and view["mine"] is None else 0.0

    # ---- the rest ----
    def feats(self, s, seat):
        right = [m[seat] for m in s["marks"]]
        out = ["Every answer right"] if right and all(right) else []
        if sum(ok and q["level"] == "hard" for ok, q in zip(right, s["qs"])) >= 3:
            out.append("Three hard ones")
        if len(s["scores"]) > 1 and s["mode"] != "together" and s["firsts"][seat] * 2 >= len(s["qs"]):
            out.append("Fastest finger")
        if s["need"] is None and s["sides"][seat] in s["behind"] and self.leaders(s) == [s["sides"][seat]]:
            out.append("From last to first")
        return out

    def false_claim(self, line, view, seat):
        if seat is None:
            return False
        proud = re.search(r"\b(?:i (?:knew|got) (?:it|that|this)(?: one)?(?: right)?\b(?! wrong)|i was right|i had (?:it|that)(?: right)?\b|nailed it|told you so|correct\b|got it right|easy points)", line)
        sorry = re.search(r"\b(?:i got (?:it|that) wrong|i was wrong|i missed (?:it|that)|i didn't know (?:it|that))\b", line)
        waiting = view["stage"] in ("read", "ask")
        if (proud or sorry) and not re.search(r"\b(?:if|you|hope|think|wish|almost|nearly|should have|should've|thought|not)\b", line):
            if view["result"] is not None:
                ok = view["result"]["picks"].get(str(seat)) == view["result"]["right"]
            else:
                if waiting and view["mine"] is not None or not view["marks"]:
                    return True                                  # nobody knows yet
                ok = view["marks"][-1][seat]
            if ok != bool(proud):
                return True
        if view["need"] is None and len(view["scores"]) > 1 and re.search(r"\b(?:i'm|i am|we're|we are) (?:in the lead|ahead|winning|in first)\b", line):
            totals = self.totals(view)
            mine = totals[view["sides"][seat]]
            return any(x >= mine for t, x in totals.items() if t != view["sides"][seat])
        return False


GAME = Trivia()
