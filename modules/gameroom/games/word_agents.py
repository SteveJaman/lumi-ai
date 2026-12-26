"""Word Agents: twenty-five words on the table, and only the clue givers know whose they are.

A clue is one word and a number. The guessers touch words until they're wrong, have used the number and one more, or stop.
Sides are 0 (the Lanterns) and 1 (the Comets). The secret assignment is a list of 0, 1, "n" (fog: nobody's) and "x" (the alarm).
Played together there is one side: 1 stands for a decoy then, which costs a turn. With two players against each other both give
clues, and a computer guesser that knows only the table does the touching.
"""

from __future__ import annotations

import random
import re
import unicodedata
from typing import Any, Dict, List

from modules.gameroom.core import Game, Illegal, Option, event, number_in, whole
from modules.gameroom.games import _word_agents_links as links
from modules.gameroom.games._word_agents_words import WORDS

SIDES = ("Lanterns", "Comets")
MOST_CLUES = 40                                                # nobody gets anywhere: whoever has fewer words left wins
LEVELS = {                                                     # noise: how muddled; margin: how far a clue stays from other words; most: words per clue
    "easy": {"noise": 0.42, "margin": 0.0, "trap": 0.0, "most": 2, "floor": 0.3},
    "medium": {"noise": 0.2, "margin": 0.04, "trap": 0.1, "most": 3, "floor": 0.5},
    "hard": {"noise": 0.0, "margin": 0.07, "trap": 0.2, "most": 5, "floor": 0.5},
}


def plain_word(text: Any) -> str:
    """A clue as it counts: one word of the letters a to z, accents dropped."""
    if not isinstance(text, str) or len(text) > 60:
        raise Illegal("A clue is one word.")
    word = "".join(c for c in unicodedata.normalize("NFKD", text.strip()) if not unicodedata.combining(c)).lower()
    if not re.fullmatch(r"[a-z]{2,24}", word):
        raise Illegal("A clue is one word, letters only.")
    return word


def checked_clue(text: Any, words: List[str]) -> str:
    word = plain_word(text)
    near = links.clash(word, words)
    if near:
        raise Illegal(f"“{word}” is on the table." if near == word else f"“{word}” is too close to “{near}”, which is on the table.")
    return word


def sorted_words(s: Dict[str, Any]) -> List[str]:
    return s["grid"].split()


class WordAgents(Game):
    id = "word_agents"
    name = "Word Agents"
    blurb = "One word and a number: lead your side to its secret words before the others find theirs."
    category = "Words"
    trained = True
    rules = ("Twenty-five words lie on the table. Only the clue givers know which belong to the Lanterns, which to the Comets, which are fog (nobody's) and which one is the alarm. "
             "On your side's turn the clue giver gives one word and a number: how many words it fits. It may not be a word on the table or a form or part of one. "
             "The guesser then touches words one at a time. A word of your own side lets you go on, up to the number plus one more; you may stop at any time. "
             "Fog or a word of the other side ends the turn (and theirs counts for them). Touching the alarm loses the match at once. The side that starts has nine words to find, the other eight. "
             "With more guessers on a side they take turns, one clue each. Two players against each other both give clues, and a computer guesser does the touching for each. "
             "Playing together, everybody is on one side against a limit of turns, and touching a decoy costs an extra turn.")
    seats = (2, 8)
    team_sizes = (2, 3, 4)
    needs_teams = True
    options = (Option("play", "Sides", (("teams", "Two sides"), ("together", "Together against the turn limit")), "teams"),
               Option("giver", "Who gives the clues", (("first", "The first player of each side"), ("last", "The last player of each side")), "first"),
               Option("clock", "Clock", ((0, "No clock"), (90, "90 seconds for a clue, and for guessing")), 0),
               Option("turns", "Turns when playing together", ((5, "5, hard"), (6, "6"), (8, "8, relaxed")), 6))
    hidden = True
    reply_tokens = 120
    spoken = "touch apple"

    def is_coop(self, opts):
        return opts.get("play") == "together"

    # ---- rules ----
    def setup(self, seats, opts, teams, rng):
        together = self.is_coop(opts)
        if not together:
            sizes = [teams.count(t) for t in sorted(set(teams))]
            if len(sizes) != 2 or sizes[0] != sizes[1]:
                raise Illegal("Two sides need the same number of players: 2, 4, 6 or 8 in all. With any other number, play together.")
        words: List[str] = []
        for w in rng.sample(list(WORDS), len(WORDS)):          # no two words on the table that contain or resemble each other
            if not links.clash(w, words):
                words.append(w)
                if len(words) == 25:
                    break
        start = 0 if together else teams[0]
        key = [start] * 9 + ([1] * 7 + ["n"] * 8 if together else [1 - start] * 8 + ["n"] * 7) + ["x"]
        rng.shuffle(key)
        sides = [0] * seats if together else list(teams)
        crew = [[i for i in range(seats) if sides[i] == t] for t in ((0,) if together else (0, 1))]
        at = 0 if opts["giver"] == "first" else -1
        givers = [c[at] for c in crew]
        return {"grid": " ".join(words), "key": key, "shown": [False] * 25, "sides": sides, "givers": givers,
                "guessers": [[i for i in c if i != g] for c, g in zip(crew, givers)], "lead": [0] * len(crew), "start": start, "side": start, "stage": "clue",
                "clue": None, "log": [], "together": together, "turns": opts["turns"] if together else None, "clock": opts["clock"],
                "until": opts["clock"] or None, "won": None, "why": ""}

    def lead(self, s):
        g = s["guessers"][s["side"]]
        return g[s["lead"][s["side"]] % len(g)] if g else None

    def turn(self, s):
        if s["won"] is not None:
            return []
        return [s["givers"][s["side"]] if s["stage"] == "clue" else self.lead(s)]

    def legal(self, s, seat):
        if seat not in self.turn(s):
            return []
        return None if s["stage"] == "clue" else [{"type": "touch", "word": i} for i in range(25) if not s["shown"][i]] + [{"type": "stop"}]

    def left(self, s, side):
        return sum(k == side and not shown for k, shown in zip(s["key"], s["shown"]))

    def play(self, s, seat, action, rng, now):
        what = action.get("type")
        if s["stage"] == "clue" and what in ("touch", "stop"):
            raise Illegal("It's time for a clue, not for a guess.")
        if s["stage"] == "guess" and what == "clue":
            raise Illegal("The clue has been given already.")
        if what == "clue":
            word, number = checked_clue(action.get("word"), sorted_words(s)), whole(action.get("number"), 0, 9)
            if any(c["word"] == word and c["side"] == s["side"] for c in s["log"]):
                raise Illegal(f"“{word}” was a clue already.")
            s["clue"] = {"word": word, "number": number}
            s["log"].append({"side": s["side"], "seat": seat, "word": word, "number": number, "picks": []})
            s["stage"], s["until"] = "guess", now + s["clock"] if s["clock"] else None
            out = [event("clue", f"{{{seat}}} gives the clue “{word}” for {number}.", seat, 1 if number > 3 else 0, word=word, number=number)]
            while s["stage"] == "guess" and s["won"] is None and self.lead(s) is None:      # two givers against each other: the computer guesser touches
                view = self.view(s, None)
                a = self.guess(view, "medium", rng)
                out += self.touch(s, None, a["word"], now) if a["type"] == "touch" else self.stop(s, None, now)
            return out
        if what == "touch":
            return self.touch(s, seat, whole(action.get("word"), 0, 24, "word"), now)
        if what == "stop":
            return self.stop(s, seat, now)
        raise Illegal("Give a clue, touch a word or stop.")

    def stop(self, s, seat, now):
        who = f"{{{seat}}}" if seat is not None else f"The computer guesser of the {SIDES[s['side']]}"
        text = f"{who} stops there." if s["log"][-1]["picks"] else f"{who} passes."
        return [event("stop", text, seat)] + self.pass_on(s, now)

    def touch(self, s, seat, i, now):
        word, side = sorted_words(s)[i], s["side"]
        if s["shown"][i]:
            raise Illegal(f"“{word}” is turned over already.")
        s["shown"][i] = True
        log = s["log"][-1]
        log["picks"].append(i)
        kind = s["key"][i]
        who = f"{{{seat}}}" if seat is not None else f"The computer guesser of the {SIDES[side]}"
        own = SIDES[side]
        say = f"{who} touches “{word}”: "
        data = {"word": i, "side": side}
        if kind == "x":
            self.end(s, [] if s["together"] else [1 - side], "the alarm went off" if s["together"] else f"the {own} touched the alarm")
            return [event("alarm", say + "the alarm!", seat, 2, **data)]
        for t in (0,) if s["together"] else (0, 1):
            if self.left(s, t) == 0:
                self.end(s, [t], "every word found" if s["together"] else f"the {SIDES[t]} found all their words")
                text = "the last word!" if t == side else f"the last word the {SIDES[t]} needed!"
                return [event("last", say + text, seat, 2, **data)]
        if kind == side:
            left, done = self.left(s, side), len(log["picks"])
            text = "right." + (" One word to go." if left == 1 else "")
            out = [event("right", say + text, seat, 1 if done >= 3 or left == 1 else 0, **data)]
            return out + (self.pass_on(s, now) if done >= log["number"] + 1 else [])
        if kind == "n":
            return [event("fog", say + "only fog.", seat, 0, **data)] + self.pass_on(s, now)
        if s["together"]:
            return [event("decoy", say + "a decoy, and that costs a turn.", seat, 1, **data)] + self.pass_on(s, now, 2)
        return [event("theirs", say + f"that one belongs to the {SIDES[1 - side]}.", seat, 1, **data)] + self.pass_on(s, now)

    def pass_on(self, s, now, cost=1):
        """The turn is over."""
        side = s["side"]
        s["lead"][side] += 1
        s["clue"], s["stage"], s["until"] = None, "clue", now + s["clock"] if s["clock"] else None
        if s["together"]:
            s["turns"] = max(0, s["turns"] - cost)
            if s["turns"] == 0:
                n = self.left(s, 0)
                self.end(s, [], f"out of turns with {n} word{'' if n == 1 else 's'} to go")
                return [event("late", "That was the last turn.", None, 2)]
            return [event("turns", "One turn left.", None, 1)] if s["turns"] == 1 else []
        s["side"] = 1 - side
        if len(s["log"]) >= MOST_CLUES:
            a, b = self.left(s, 0), self.left(s, 1)
            self.end(s, [] if a == b else [0 if a < b else 1], f"{MOST_CLUES} clues given, and " + ("both sides have as many words left" if a == b else "fewer words left"))
            return [event("late", f"That was clue number {MOST_CLUES}, the last one.", None, 2)]
        return []

    def end(self, s, sides, why):
        s["won"], s["why"], s["until"] = sides, why, None

    def over(self, s):
        if s["won"] is None:
            return None
        found = [self.key_count(s, t) - self.left(s, t) for t in (0, 1)]
        return {"winners": [i for i, t in enumerate(s["sides"]) if t in s["won"]], "why": s["why"], "scores": {str(i): found[t] for i, t in enumerate(s["sides"])}}

    @staticmethod
    def key_count(s, side):
        return s["key"].count(side)

    def deadline(self, s):
        return s["until"]

    def expire(self, s, rng, now):
        text = "gave no clue in time." if s["stage"] == "clue" else "ran out of time."
        if s["stage"] == "clue":
            s["log"].append({"side": s["side"], "seat": s["givers"][s["side"]], "word": "", "number": 0, "picks": []})
        seat = self.turn(s)[0]
        return [event("time", f"{{{seat}}} {text}", seat, 1)] + self.pass_on(s, now)

    # ---- what a seat knows ----
    def view(self, s, seat):
        over = s["won"] is not None
        giver = seat in s["givers"]
        return {"grid": s["grid"], "shown": [k if shown else None for k, shown in zip(s["key"], s["shown"])], "key": list(s["key"]) if giver or over else None,
                "role": "clue" if giver else "guess" if seat is not None else None, "mine": s["sides"][seat] if seat is not None else None,
                "sides": s["sides"], "givers": s["givers"], "guessers": s["guessers"], "side": s["side"], "start": s["start"], "stage": "over" if over else s["stage"],
                "lead": self.lead(s) if s["stage"] == "guess" and not over else None, "clue": s["clue"], "log": s["log"], "together": s["together"], "turns": s["turns"],
                "left": [self.left(s, 0), self.left(s, 1)], "clock": s["clock"], "won": s["won"]}

    def secrets(self, s, seat):
        if seat not in s["givers"] or s["won"] is not None:
            return []
        return [w for w, shown in zip(sorted_words(s), s["shown"]) if not shown]

    # ---- a sister's turn ----
    @staticmethod
    def _words(view, kind=None):
        """The words still open; with the assignment also only those of one kind."""
        return [w for i, w in enumerate(view["grid"].split()) if view["shown"][i] is None and (kind is None or view["key"][i] == kind)]

    def _clues(self, view, side):
        out, words = [], view["grid"].split()
        for c in view["log"]:
            if c["side"] == side and c["word"]:
                hit = [words[i] for i in c["picks"] if view["shown"][i] == side]
                miss = [words[i] for i in c["picks"] if view["shown"][i] != side]
                out.append(f"{c['word'].upper()} {c['number']} (found {', '.join(hit) or 'nothing'}{'; wrong: ' + ', '.join(miss) if miss else ''})")
        return "; ".join(out)

    def brief(self, view, seat):
        me = view["mine"] if view["mine"] is not None else view["side"]
        foe, together, out = 1 - me, view["together"], []
        if view["stage"] == "over":
            return "The match is over. " + ("Everything is turned over." if view["won"] else "Nobody won.")
        state = f"Your side has {view['left'][me]} words to go" + (f" and {view['turns']} turns left." if together else f", the other side {view['left'][foe]}.")
        if view["key"] is not None:
            out += [f"You {'give the clues' if together else f'give the clues for the {SIDES[me]}'}. {state}", f"Your words still open: {', '.join(self._words(view, me))}.",
                    f"{'Decoys, which cost a turn' if together else 'Words of the other side'}: {', '.join(self._words(view, foe)) or 'none'}.",
                    f"Fog, which ends the turn: {', '.join(self._words(view, 'n')) or 'none'}.", f"The alarm, which loses the match at once: {', '.join(self._words(view, 'x'))}."]
            if not view["guessers"][me]:
                out.append("Your guesser is a computer that only knows everyday associations: plain, common clue words work best with it.")
            mine = self._clues(view, me)
            if mine:
                out.append(f"Your clues so far: {mine}.")
            if view["stage"] == "clue" and view["side"] == me:
                out.append("Give a clue that fits some of your words and none of the others. A clue for one word is safe but slow: with one for two or three you get ahead. It can't be a word on the table, or a part or a form of one.")
            return "\n".join(out)
        out += [f"You guess for {'your side' if together else f'the {SIDES[me]}'}. {state}", f"Words still open: {', '.join(self._words(view))}."]
        c = view["clue"]
        if c and view["side"] == me:
            log = view["log"][-1]
            words = view["grid"].split()
            can = c["number"] + 1 - len(log["picks"])
            out.append(f"The clue is {c['word'].upper()} for {c['number']}." + (f" Found with it so far: {', '.join(words[i] for i in log['picks'])}." if log["picks"] else "")
                       + f" You may touch up to {can} more; a wrong one ends the turn, and one of the open words is the alarm.")
            if len(log["picks"]) >= c["number"] > 0:
                due = any(x["side"] == me and x["word"] and sum(view["shown"][i] == me for i in x["picks"]) < x["number"] for x in view["log"][:-1])
                out.append("The number is used up: this is the extra touch, for a word an earlier clue meant. " + ("Take it only if you're sure of one; otherwise stop." if due else
                           "No earlier clue has a word missing, so anything you touch now is a blind guess: stop."))
        old = [x for x in view["log"][:-1] if x["side"] == me and x["word"] and sum(view["shown"][i] == me for i in x["picks"]) < x["number"]]
        if old:
            short = "; ".join(f"{x['word'].upper()} {x['number']} (found {sum(view['shown'][i] == me for i in x['picks'])})" for x in old)
            out.append(f"Earlier clues of your side with words still missing: {short}.")
        theirs = "" if together else self._clues(view, foe)
        if theirs:
            out.append(f"The other side's clues: {theirs}.")
        return "\n".join(out)

    def how(self, view, seat):
        if view["role"] == "clue":
            return f"CLUE NUMBER, like {'MUSIC' if 'river' in view['grid'] else 'RIVER'} 2"
        return "one of the open words, or stop"

    def read(self, text, view, seat):
        text = text or ""
        if view["role"] == "clue":
            t = re.sub(r"\b(?:my |the )?clue(?: is)?\b\W*", " ", text, flags=re.I)
            for m in re.finditer(r"([^\W\d_]{2,}(?:-[^\W\d_]+)?)[\s\"'*:,.(\u2013-]*(?:for )?(\d|zero|one|two|three|four|five|six|seven|eight|nine)\b", t, re.I):
                return {"type": "clue", "word": m.group(1), "number": number_in(m.group(2))}
            raise Illegal("Give one word and a number, like RIVER 2.")
        low, open_words = text.lower(), self._words(view)
        found = [(m.start(), w) for w in open_words if (m := re.search(rf"\b{w}\b", low))]
        halt = re.search(r"\b(?:stop|pass)\b", low)
        if halt and not any(at < halt.start() for at, _ in found):
            return {"type": "stop"}
        if found:
            return {"type": "touch", "word": view["grid"].split().index(min(found)[1])}
        gone = next((w for i, w in enumerate(view["grid"].split()) if view["shown"][i] is not None and re.search(rf"\b{w}\b", low)), None)
        raise Illegal(f"“{gone}” is turned over already." if gone else "Name one of the open words, or say stop.")

    def heard(self, text, view, seat):
        low = text.lower().strip()
        if view["role"] == "clue" and view["stage"] == "clue" and view["side"] == view["mine"]:
            m = re.fullmatch(r"\W*(?:(?:my|the|our) )?clue(?: is)?\W+([a-z]+)\W+(?:for )?(\w+)\W*", low)
            n = number_in(m.group(2)) if m else None
            return {"type": "clue", "word": m.group(1), "number": n} if n is not None and n < 10 else None
        if view["role"] == "guess" and view["lead"] == seat and view["stage"] == "guess":
            m = re.fullmatch(r"\W*(?:(?:i|we)(?:'ll)? |let's |i'd say )?(?:touch|guess|pick|tap)(?: the word| on)?\W+([a-z]+)\W*", low)
            words = view["grid"].split()
            if m and m.group(1) in words and view["shown"][words.index(m.group(1))] is None:
                return {"type": "touch", "word": words.index(m.group(1))}
            if re.fullmatch(r"\W*(?:(?:i|we)(?:'ll)? |let's )?(?:stop guessing|stop here|end (?:the|my|our) turn|pass the turn)\W*", low):
                return {"type": "stop"}
        return None

    # ---- computer players: hand-written associations, no language model ----
    def bot(self, view, seat, level, rng):
        return self.find_clue(view, level, rng) if view["role"] == "clue" else self.guess(view, level, rng)

    def find_clue(self, view, level, rng):
        """The idea that covers the most own words and stays furthest from everything else."""
        how, me, words = LEVELS[level], view["mine"], view["grid"].split()
        own, foe, fog, trap = (self._words(view, k) for k in (me, 1 - me, "n", "x"))
        used = {c["word"] for c in view["log"] if c["side"] == me}
        margin, floor = how["margin"], how["floor"]
        if level == "hard" and (view["left"][1 - me] <= 2 and not view["together"] or view["together"] and view["left"][0] > 2 * view["turns"]):
            margin, floor = margin / 2, floor - 0.1               # no time left to be careful
        best, covers = [], {}
        for key in dict.fromkeys(links.stem(t) for w in own for t in WORDS[w]):
            clue = links.SPELLED[key]
            if len(clue) < 3 or clue in used or links.clash(clue, words):
                continue
            def fits(w):
                return links.score(clue, w) + (rng.gauss(0, how["noise"]) if how["noise"] else 0.0)
            risk = max([fits(w) for w in foe] + ([fits(w) - 0.05 for w in fog] if level != "easy" else []) + [fits(w) + how["trap"] for w in trap] + [0.0])
            good = sorted(((x, w) for x, w in ((fits(w), w) for w in own) if x > max(risk + margin, floor)), reverse=True)[:how["most"]]
            if good:
                best.append((len(good) + 0.45 * good[-1][0] - 0.35 * risk + 0.15 * good[0][0], len(good), clue))
                covers[clue] = {w for _, w in good}
        if not best:                                              # nothing is safe: the strongest single hint there is
            for w in own:
                for t in WORDS[w]:
                    if t not in used and len(t) > 2 and not links.clash(t, words):
                        best.append((links.score(t, w) - max(links.score(t, x) for x in foe + fog + trap), 1, t))
        if not best:
            clue = next(t for t in rng.sample(list(links.SPELLED.values()), len(links.SPELLED)) if len(t) > 2 and t not in used and not links.clash(t, words))
            return {"type": "clue", "word": clue, "number": 0}
        best.sort(reverse=True)
        if level == "hard" and covers:                            # which clue leaves the fewest turns to go after it?
            def rest(clue):
                open_words, turns = set(own) - covers[clue], 0
                while open_words and (take := max(covers.values(), key=lambda c: len(c & open_words)) & open_words):
                    open_words, turns = open_words - take, turns + 1
                return turns + 1.2 * len(open_words)
            best = sorted(((-rest(c) + 0.5 * much, n, c) for much, n, c in best[:40]), reverse=True)
        _, n, clue = rng.choice(best[:6]) if level == "easy" else best[0]
        return {"type": "clue", "word": clue, "number": n}

    def guess(self, view, level, rng):
        how, me, log = LEVELS[level], view["side"], view["log"][-1]
        words = view["grid"].split()

        def ranked(clue, noise):
            return sorted(((links.score(clue, w) + (rng.gauss(0, noise) if noise else 0.0), w) for w in self._words(view)), reverse=True)

        def touch(w):
            return {"type": "touch", "word": words.index(w)}
        done = len(log["picks"])
        if done < log["number"] or log["number"] == 0 and done == 0:
            much, w = ranked(log["word"], how["noise"])[0]
            if level == "easy" or much > (0.12 if done == 0 else 0.3):
                return touch(w)
            return {"type": "stop"}
        if level == "hard":                                       # the extra touch: a word an earlier clue clearly meant
            for c in reversed(view["log"][:-1]):
                if c["side"] == me and c["word"] and sum(view["shown"][i] == me for i in c["picks"]) < c["number"]:
                    top = ranked(c["word"], 0.0)
                    if top[0][0] > 0.6 and (len(top) == 1 or top[0][0] - top[1][0] > 0.15):
                        return touch(top[0][1])
        return {"type": "stop"}

    # ---- the rest ----
    def feats(self, s, seat):
        side = s["sides"][seat]
        if s["won"] is None or side not in s["won"]:
            return []
        mine = [c for c in s["log"] if c["side"] == side]
        hits = [sum(s["key"][i] == side for i in c["picks"]) for c in mine]
        out = ["Three with one word"] if seat in s["givers"] and any(c["number"] >= 3 and h >= c["number"] for c, h in zip(mine, hits)) else []
        if all(s["key"][i] == side for c in mine for i in c["picks"]):
            out.append("Not one wrong touch")
        if any(h >= 4 for h in hits):
            out.append("Four in one turn")
        if s["together"] and s["turns"] >= 3:
            out.append("Time to spare")
        if not s["together"] and self.left(s, 1 - side) == 1:
            out.append("By a single word")
        return out

    def false_claim(self, line, view, seat):
        me = view["mine"]
        if me is None:
            return False
        ours, theirs = view["left"][me], view["left"][1 - me]
        for who, left in ((r"(?:we|i|we've|we have|we've got|we need|just|only)", ours), (r"(?:you|they|you've|they've|you have|they have|you need|they need)", theirs)):
            m = re.search(rf"\b{who}(?: \w+){{0,3}}? (\w+)(?: more)?(?: words?| cards?)? (?:left|to go|to find)\b", line)
            n = number_in(m.group(1)) if m else None
            if n is not None and n != left:
                return True
        if view["together"]:
            return False
        if re.search(r"\bwe(?:'re| are) (?:ahead|winning|in the lead)\b", line):
            return ours >= theirs
        return bool(re.search(r"\bwe(?:'re| are) (?:behind|losing)\b", line)) and ours <= theirs


GAME = WordAgents()
