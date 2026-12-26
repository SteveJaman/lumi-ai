"""Puzzle Defusal: an overwound clockwork wonder box will burst into confetti unless its locks are opened in time.

Seat 0, the operator, has the box in front of them. The others, the guides, have the rule book (with two guides each has half of it).
Nobody sees the other's part, so everything goes through messages. The locks and the book are in _defusal_locks.py.

Who acts when: anybody at the table may send a message at any time (free()). turn() holds only the seats that have something new to
answer, so a computer player or a sister is asked exactly then: the guide after the operator's message, the operator after the
guide's answer or after a setting. "wait" means "nothing to add" and hands it back; pace() makes a table that only waits slow down.
"""

from __future__ import annotations

import random
import re
from typing import Any, Dict, List, Optional

from modules.gameroom.core import Game, Illegal, Option, clean_text, event, number_in, whole
from modules.gameroom.games import _defusal_locks as L

PER_LOCK = {"calm": 180, "normal": 110, "tight": 70}
MOST_TEXT, KEEP, IN_A_ROW = 240, 60, 8
SLIPS = {"easy": 0.2, "medium": 0.06, "hard": 0.0}         # how often a computer player mishears


class Defusal(Game):
    id = "defusal"
    name = "Puzzle Defusal"
    blurb = "One of you has the wonder box, the others have the rule book. Talk it calm before it pops."
    category = "Co-op"
    rules = ("A clockwork wonder box is overwound and will burst into confetti and glitter. The operator sees the box and its locks but has no rules. The guides have the rule book "
             "but can't see the box. The operator says what a lock looks like, the guide looks it up and says how to set it, the operator sets it. A wrong setting is a mistake. "
             "Open every lock before the time or the mistakes run out, and you all win. With two guides each has half of the book.")
    seats = (2, 3)
    coop = True
    hidden = True
    options = (Option("locks", "Locks", ((3, "Three"), (5, "Five"), (7, "Seven")), 3),
               Option("time", "Time", (("calm", "Calm, 3 minutes a lock"), ("normal", "Normal, under 2 minutes a lock"), ("tight", "Tight, 70 seconds a lock"), ("off", "No clock")), "normal"),
               Option("mistakes", "It pops at", ((3, "The third mistake"), (1, "The first mistake")), 3))
    assist = "the rule book's index, which works a rule out"
    reply_tokens = 200
    spoken = "tell them: brass moon, copper star, silver leaf"

    # ---- rules ----
    def setup(self, seats, opts, teams, rng):
        book = L.book(rng)
        kinds = rng.sample(L.KINDS, opts["locks"])
        locks = [{"kind": k, "seen": L.make(k, book[k], rng), "open": False, "tried": []} for k in kinds]
        pages: List[List[str]] = [[] for _ in range(seats)]
        if seats == 2:
            pages[1] = list(L.KINDS)
        else:                                                 # deal the locks that are there first, so both guides are needed
            first = rng.randrange(2)
            for i, k in enumerate(kinds + rng.sample([k for k in L.KINDS if k not in kinds], 7 - len(kinds))):
                pages[1 + (i + first) % 2].append(k)
        total = None if opts["time"] == "off" else PER_LOCK[opts["time"]] * opts["locks"]
        return {"book": book, "locks": locks, "pages": [[k for k in L.KINDS if k in p] for p in pages], "msgs": [], "n": 0, "turn": [0], "topic": None, "waits": 0,
                "mistakes": 0, "most": opts["mistakes"], "until": total, "total": total, "end": None, "spare": None}

    def turn(self, s):
        return [] if s["end"] else list(s["turn"])

    def free(self, s) -> List[int]:
        """Anybody may send a message at any time, and the operator may always set a lock."""
        return [] if s["end"] else list(range(len(s["pages"])))

    def _guides(self, s, kind: Optional[str]) -> List[int]:
        return [i for i in range(1, len(s["pages"])) if kind is None or kind in s["pages"][i]]

    def play(self, s, seat, action, rng, now):
        what = action.get("type")
        if s["end"]:
            raise Illegal("It's over.")
        if what == "tell":
            return self._tell(s, seat, clean_text(action.get("text"), MOST_TEXT))
        if what == "wait":
            if seat not in s["turn"]:
                raise Illegal("You're waiting already.")
            s["turn"] = [i for i in s["turn"] if i != seat]
            s["waits"] += 1
            if not s["turn"]:
                s["turn"] = [0] if seat else self._guides(s, s["topic"])
            return []
        if what != "do":
            raise Illegal("You can tell the others something" + (", set a lock, or wait." if seat == 0 else " or wait."))
        if seat != 0:
            raise Illegal("Only the operator can touch the box. Tell them what to do.")
        i = whole(action.get("lock"), 0, len(s["locks"]) - 1, "lock")
        lock = s["locks"][i]
        if lock["open"]:
            raise Illegal(f"The {L.NAMES[lock['kind']].lower()} lock is open already.")
        s["waits"] = 0
        if 0 not in s["turn"]:
            s["turn"].insert(0, 0)
        return self._set(s, i, self._setting(lock, action.get("set")), rng, now)

    def _tell(self, s, seat, text):
        if len(re.sub(r"\W", "", text)) < 2:
            raise Illegal("Say something they can use.")
        mine = [m for m in s["msgs"] if m["seat"] == seat]
        if mine and mine[-1]["text"].lower() == text.lower():
            raise Illegal("You just said exactly that. Say it another way, or wait for an answer.")
        if len(s["msgs"]) >= IN_A_ROW and all(m["seat"] == seat for m in s["msgs"][-IN_A_ROW:]) and s["msgs"][-1]["acts"] == s["n"]:
            raise Illegal("Give the others a chance to answer first.")
        s["msgs"] = (s["msgs"] + [{"seat": seat, "text": text, "acts": s["n"]}])[-KEEP:]
        s["topic"] = L.topic(text) or s["topic"]
        s["waits"] = 0
        rest = [i for i in s["turn"] if i != seat]
        s["turn"] = sorted(set(rest) | (set(self._guides(s, s["topic"])) if seat == 0 else {0}))
        return [event("tell", f"{{{seat}}} sends a message.", seat)]

    @staticmethod
    def _setting(lock, x):
        """The setting, checked for form. Whether it's right comes after."""
        kind, seen = lock["kind"], lock["seen"]
        if kind == "dials":
            if not isinstance(x, list) or len(x) != 3:
                raise Illegal("The flower dials need three numbers.")
            return [whole(n, 1, 6) for n in x]
        if kind == "ribbons":
            there = [r[0] for r in seen["ribbons"]]
            if not isinstance(x, list) or len(x) != 4 or any(c not in there for c in x) or len(set(x)) != 4:
                raise Illegal(f"Pull each of the four ribbons once: {', '.join(there)}.")
            return x
        if kind == "pictures":
            if x == "again":
                return x
            if seen["at"] < 2:
                if x != "next":
                    raise Illegal("The number comes after the third picture. Turn to the next one first.")
                return x
            return whole(x, 1, 10)
        if kind == "levers":
            if not isinstance(x, list) or len(x) != 3 or any(d not in ("up", "down") for d in x):
                raise Illegal("Say up or down for the left, middle and right lever.")
            return x
        if kind == "wheel":
            return whole(x, 1, 8)
        if kind == "garden":
            if not isinstance(x, list) or not 1 <= len(x) <= 8 or any(d not in L.STEPS for d in x):
                raise Illegal("The snail can go up, down, left or right, or stay.")
            return x
        return whole(x, 1, 5, "key")

    def _set(self, s, i, x, rng, now):
        lock = s["locks"][i]
        kind, seen, name = lock["kind"], lock["seen"], L.NAMES[lock["kind"]].lower()
        same = " ".join(map(str, x)) if isinstance(x, list) else str(x)
        if kind not in ("pictures", "garden") and same in lock["tried"]:      # what was wrong stays wrong there, so it costs nothing to hear it
            raise Illegal(f"{same.capitalize()} was wrong for the {name} already. It needs another setting.")
        s["n"] += 1
        if kind == "pictures" and x in ("next", "again"):
            if x == "again":
                lock["seen"] = L.make(kind, s["book"][kind], rng)
            else:
                seen["at"] += 1
            return [event("turned", f"You turn the {name} to picture {lock['seen']['at'] + 1}." if x == "next" else f"You wind the {name} back. It shows new pictures.", 0, to=[0], lock=i)]
        if kind == "garden":
            for step in x:
                right = L.solve(kind, s["book"][kind], seen)
                if step != right:
                    return self._wrong(s, i, f"{step} from the {seen['grid'][seen['snail'][0]][seen['snail'][1]]}", rng)
                if step == "stay":
                    return self._opened(s, i, now)
                seen["snail"] = [seen["snail"][0] + L.STEPS[step][0], seen["snail"][1] + L.STEPS[step][1]]
                seen["steps"] += 1
            return [event("step", f"The snail goes {', '.join(x)}. It likes that.", 0, to=[0], lock=i)]
        if x == L.solve(kind, s["book"][kind], seen):
            return self._opened(s, i, now)
        return self._wrong(s, i, same, rng)

    def _opened(self, s, i, now):
        lock = s["locks"][i]
        lock["open"] = True
        left = sum(not x["open"] for x in s["locks"])
        if s["topic"] == lock["kind"]:                        # the guides have nothing left to answer about it
            s["topic"], s["turn"] = None, [0]
        mine = event("open", f"The {L.NAMES[lock['kind']].lower()} click open.", 0, to=[0], lock=i)
        if left:
            return [mine, event("lock", f"{{0}} opens a lock. {'One is' if left == 1 else f'{left} are'} left.", 0, 1 if left > 1 else 2)]
        s["end"], s["spare"] = "calm", None if s["until"] is None else max(0.0, s["until"] - now)
        return [mine, event("win", "The last lock opens. The wonder box sighs, folds its horn and plays a lullaby.", 0, 2)]

    def _wrong(self, s, i, what, rng):
        lock = s["locks"][i]
        s["mistakes"] += 1
        left = s["most"] - s["mistakes"]
        lock["tried"] = (lock["tried"] + [what])[-6:]
        mine = event("slip", f"That was the wrong setting for the {L.NAMES[lock['kind']].lower()}: {what}.", 0, to=[0], lock=i)
        if lock["kind"] == "pictures":                        # it winds back and shows new ones
            lock["seen"] = L.make("pictures", s["book"]["pictures"], rng)
        if left <= 0:
            s["end"] = "popped"
            return [mine, event("pop", "One wrong setting too many: the wonder box pops, and the whole room is full of confetti.", 0, 2)]
        return [mine, event("wrong", f"The box shudders and coughs glitter: a wrong setting. {'One more and it pops' if left == 1 else f'It pops after {left} more'}.", 0, 2 if left == 1 else 1)]

    def over(self, s):
        if not s["end"]:
            return None
        why = {"calm": "the wonder box is calm", "popped": "a wrong setting too many, and the box popped", "time": "the time ran out and the box popped"}[s["end"]]
        return {"winners": list(range(len(s["pages"]))) if s["end"] == "calm" else [], "why": why, "scores": {}}

    def deadline(self, s):
        return None if s["end"] else s["until"]

    def expire(self, s, rng, now):
        s["end"] = "time"
        return [event("pop", "The spring runs out: the wonder box pops, and it rains glitter.", None, 2)]

    # ---- what a seat knows ----
    def view(self, s, seat):
        left = sum(not x["open"] for x in s["locks"])
        v = {"role": "watching" if seat is None else "guide" if seat else "operator", "left": left, "total": len(s["locks"]), "mistakes": s["mistakes"], "most": s["most"],
             "msgs": s["msgs"], "awaited": self.turn(s), "free": self.free(s), "waits": s["waits"], "end": s["end"], "seconds": s["total"], "guides": len(s["pages"]) - 1}
        if s["end"] or seat == 0:
            v["locks"] = [self._seen(x, bool(s["end"]), s["book"]) for x in s["locks"]]
        if s["end"] or seat:
            have = L.KINDS if s["end"] else s["pages"][seat]
            v["pages"] = {k: {"name": L.NAMES[k], "lines": L.page_lines(k, s["book"][k]), "rules": s["book"][k]} for k in have}
            if not s["end"]:
                v["elsewhere"] = [L.NAMES[k] for k in L.KINDS if k not in have]
        return v

    def _seen(self, lock, all_of_it, book):
        kind, x = lock["kind"], dict(lock["seen"])
        if kind == "pictures":
            x["now"] = x["scenes"][x["at"]]
            if not all_of_it:
                del x["scenes"]                               # what's gone by is gone, what's to come isn't known
        out = {"kind": kind, "name": L.NAMES[kind], "open": lock["open"], "tried": lock["tried"], "seen": x, "say": "" if lock["open"] else L.describe(kind, x)}
        if all_of_it and not (lock["open"] and kind == "garden"):
            a = L.solve(kind, book[kind], lock["seen"])
            out["answer"] = a if kind != "garden" else f"{a} from the {self._pattern(lock)}"
        return out

    # ---- a sister's turn ----
    def _talk(self, view, seat, most=10):
        who = lambda i: "You" if i == seat else "The operator" if i == 0 else "The guide" if view["guides"] == 1 else "Your partner guide" if seat else f"Guide {i}"      # noqa: E731
        return "\n".join(f"- {who(m['seat'])}: \u201c{m['text']}\u201d" for m in view["msgs"][-most:]) or "- nothing yet"

    def brief(self, view, seat):
        out = [f"{view['left']} of {view['total']} locks still shut. {view['mistakes']} mistakes so far; the box pops at mistake {view['most']}."]
        if view["role"] == "operator":
            out[0] = "You're the operator: you see the box, the guide has the rules. " + out[0]
            for x in view["locks"]:
                if x["open"]:
                    continue
                told = self._told(view, x)
                last = told["answers"][-1] if told["answers"] else ""
                state = "you haven't described it yet" if not told["said"] else f"the guide asks you: \u201c{last}\u201d Answer it with TELL, from what you see here; you don't have the rules" \
                    if last.rstrip().endswith("?") else f"the guide answered: \u201c{told['answers'][-1]}\u201d If that's the setting, DO it now, talking takes time" if told["answers"] else "you've described it, no answer yet"
                out.append(f"{x['say']} It takes {L.SETS[x['kind']]}." + (f" Wrong so far: {'; '.join(x['tried'])}." if x["tried"] else "") + f" ({state})")
                if x["kind"] == "pictures":
                    out[-1] += " A picture is gone once you turn on, so tell each one first. Told NEXT, NEXT, 5? Then DO picture box NEXT, and the rest one at a time."
            out.append("Messages:\n" + self._talk(view, seat))
            return "\n".join(out)
        if view["role"] == "watching":
            return out[0] + "\nMessages:\n" + self._talk(view, seat)
        out[0] = "You're a guide: you have the rule book, only the operator sees the box. " + out[0]
        kind = self._topic(view["msgs"])
        if kind in view["pages"]:
            out.append(f"Your page about the {L.NAMES[kind].lower()}: " + L.brief_page(kind, view["pages"][kind]["rules"]))
            out.append(f"To use it you need to know {L.NEEDS[kind]}.")
            told = next((m["text"] for m in reversed(view["msgs"]) if m["seat"] == 0 and L.understand(kind, m["text"])), "")
            if told:
                out.append(f"The operator has told you: \u201c{told}\u201d If that's all you need, don't ask again: go through your page with it and TELL them the setting itself. Only you can work it out.")
        elif kind:
            out.append(f"They're talking about the {L.NAMES[kind].lower()}, and that page is in the other guide's half.")
        else:
            out.append("You don't know yet which lock they mean.")
        out.append("Your pages: " + ", ".join(p["name"].lower() for p in view["pages"].values()) + ".")
        out.append("Messages:\n" + self._talk(view, seat))
        return "\n".join(out)

    def how(self, view, seat):
        if view["role"] == "operator":
            return "TELL and what you want the guide to know, or DO with a lock's name and its setting, like: DO number wheel 7. Or WAIT, if you've asked and need the answer first"
        return "TELL and what the operator should set or what you still need to know, like: TELL Number wheel: which sign is in the middle? Or WAIT, if you've nothing to add"

    def read(self, text, view, seat):
        text = " ".join(text.split()).strip("\"'`<>\u201c\u201d ")
        m = re.match(r"\W*(tell|say|ask|do|set|wait)\b(?: (?:me|us)(?= (?:the|what|which|how|if|whether|where|your)\b)| (?:the |my )?(?:guides?|operator|them|others)\b)?[\s:,\-]*(?:that )?(.*)$", text, re.I)
        word, rest = (m.group(1).lower(), m.group(2).strip().strip("\"\u201c\u201d")) if m else ("", text)
        if word == "wait":
            return {"type": "wait"}
        if word in ("do", "set"):
            if view["role"] != "operator":
                return {"type": "tell", "text": rest[:MOST_TEXT]}
            got = self._do(view, rest, L.topic(rest))
            if not got:
                raise Illegal("Say which lock and its setting, like DO number wheel 7.")
            return got
        if len(re.sub(r"\W", "", rest)) < 2:
            raise Illegal("Write TELL and your message" + (", or DO with a lock and its setting." if seat == 0 else "."))
        return {"type": "tell", "text": rest[:MOST_TEXT]}

    def _do(self, view, text, kind) -> Optional[Dict[str, Any]]:
        """The operator's action in these words."""
        i = next((i for i, x in enumerate(view.get("locks") or []) if x["kind"] == kind and not x["open"]), None)
        if i is None:
            return None
        got = L.take_answer(kind, text, view["locks"][i]["seen"])
        if kind == "garden" and isinstance(got, dict):
            got = None if self._pattern(view["locks"][i]) not in got else [got[self._pattern(view["locks"][i])]]
        return None if got is None else {"type": "do", "lock": i, "set": got}

    @staticmethod
    def _pattern(lock):
        return lock["seen"]["grid"][lock["seen"]["snail"][0]][lock["seen"]["snail"][1]]

    def heard(self, text, view, seat):
        if view["end"]:
            return None
        m = re.match(r"\W*(?:tell|ask) (?:the (?:guides?|operator)|everybody|the others)\b[\s:,]*(?:that )?(.+)$", text, re.I)
        if m:
            return {"type": "tell", "text": m.group(1).strip()[:MOST_TEXT]}
        if any(re.match(rf"\W*(?:the )?{n}\b(?:\W+\w+){{2}}", text, re.I) for n in L.NAMES.values()):
            return {"type": "tell", "text": text.strip()[:MOST_TEXT]}      # "Flower dials: brass moon, ..." is for the others
        if view["role"] != "operator":
            return None
        low = text.lower().strip()
        m = re.match(r"\W*(?:set|turn|pull|take|let go|enter|put|do|go|the snail goes|snail)\b", low)
        kind = L.topic(low)
        if not m:
            return None
        if kind is None:                                      # "pull red, blue, green, white", "let go at five"
            kind = "ribbons" if low.startswith("pull") else "wheel" if low.startswith("let go") else "pictures" if low.startswith("enter") else None
        words = re.sub(r"[^\w\s]", " ", low).split()
        known = set(L.COLOURS + L.LEVERS + tuple(L.STEPS)) | {"set", "turn", "pull", "take", "let", "go", "goes", "enter", "put", "do", "the", "a", "at", "to", "and", "then", "lever", "levers",
                                                             "lamp", "flower", "dial", "dials", "ribbon", "ribbons", "row", "number", "wheel", "snail", "garden", "key", "keys", "ring", "picture",
                                                             "box", "next", "first", "second", "third", "fourth", "fifth", "please", "on"}
        if kind is None or any(w not in known and number_in(w) is None for w in words):
            return None
        return self._do(view, low, kind)

    def hint(self, view, seat, rng):
        a = self.bot(view, seat, "hard", rng)
        return a["text"] if a["type"] == "tell" else "nothing to look up" if a["type"] == "wait" else f"set the {view['locks'][a['lock']]['name'].lower()} to {a['set']}"

    def chance(self, view, seat, rng):
        return {"type": "wait"}

    def pace(self, view, seat):
        return 0.6 if not view["waits"] else min(30.0, 3.0 * 2 ** min(4, view["waits"]))

    def false_claim(self, line, view, seat):
        m = re.search(r"\b(\w+) (?:more )?locks? (?:left|to go|still shut)\b", line)
        n = number_in(m.group(1)) if m else None
        if n is not None and n != view["left"]:
            return True
        m = re.search(r"\b(\w+) mistakes? (?:so far|already)\b", line)
        n = 0 if m and m.group(1) == "no" else number_in(m.group(1)) if m else None
        return n is not None and n != view["mistakes"] or bool(re.search(r"\b(?:all (?:the )?locks are|every lock is) open\b", line)) and view["left"] > 0

    def feats(self, s, seat):
        if s["end"] != "calm":
            return []
        return (["Not one slip"] if s["mistakes"] == 0 else []) + (["Time to spare"] if s["spare"] is not None and s["spare"] > s["total"] / 2 else []) \
            + (["Few words"] if len(s["msgs"]) <= 2 * len(s["locks"]) else []) + (["By a hair"] if s["most"] > 1 and s["mistakes"] == s["most"] - 1 else [])

    # ---- computer players: they read and write the same messages as everybody ----
    @staticmethod
    def _topic(msgs) -> Optional[str]:
        return next((k for m in reversed(msgs) if (k := L.topic(m["text"]))), None)

    def _told(self, view, lock) -> Dict[str, Any]:
        """What has been said about this lock: my last description of it as it looks now, and the guides' answers since."""
        kind, said, answers, now = lock["kind"], False, [], None
        for m in view["msgs"]:
            now = L.topic(m["text"]) or now
            if now != kind:
                continue
            if m["seat"] == 0:
                got = L.understand(kind, m["text"])
                if kind == "garden":                          # what a pattern means stays true
                    said = True
                elif kind == "pictures":
                    said, answers = bool(got) and lock["seen"]["now"] in got.values() and (lock["seen"]["at"] + 1 in got or 0 in got), []
                elif got is not None:
                    said, answers = True, []
            elif said:
                answers.append(m["text"])
        return {"said": said, "answers": answers}

    def _say(self, view, seat, text) -> Dict[str, Any]:
        """The message, a little different when it was the last thing said by this seat."""
        last = next((m["text"] for m in reversed(view["msgs"]) if m["seat"] == seat), "")
        for start in ("", "Once more. ", "Again, slowly. "):
            if (start + text).lower() != last.lower():
                return {"type": "tell", "text": (start + text)[:MOST_TEXT]}
        return {"type": "wait"}

    def bot(self, view, seat, level, rng):
        slip = rng.random() < SLIPS[level]
        return self._operator(view, level, slip, rng) if seat == 0 else self._guide(view, seat, slip, rng)

    def _operator(self, view, level, slip, rng):
        locks = [(i, x) for i, x in enumerate(view["locks"]) if not x["open"]]
        kind = self._topic(view["msgs"])
        locks.sort(key=lambda p: p[1]["kind"] != kind)        # finish the one being talked about
        i, x = locks[0]
        told, kind = self._told(view, x), x["kind"]
        if kind == "garden":
            means: Dict[str, str] = {}
            for t in told["answers"]:
                got = L.take_answer(kind, t, x["seen"])
                if isinstance(got, dict):
                    means.update(got)
                elif got and t is told["answers"][-1] and view["msgs"][-1]["text"] == t:
                    means[self._pattern(x)] = got[0]
            step = means.get(self._pattern(x))
            if step and f"{step} from the {self._pattern(x)}" not in x["tried"]:
                return {"type": "do", "lock": i, "set": [rng.choice(list(L.STEPS)) if slip else step]}
            return self._say(view, 0, x["say"])
        for t in reversed(told["answers"]):
            got = L.take_answer(kind, t, x["seen"])
            if kind == "pictures" and (got in ("next", None) or got == "again" or x["seen"]["at"] < 2):
                got = "next" if got == "next" and x["seen"]["at"] < 2 else None
            if got is None or (" ".join(map(str, got)) if isinstance(got, list) else str(got)) in x["tried"] and kind != "pictures":
                continue
            return {"type": "do", "lock": i, "set": self._slipped(kind, got, rng) if slip else got}
        start = f"{x['tried'][-1]} was wrong. ".capitalize() if x["tried"] and kind != "pictures" and told["said"] else ""
        if told["said"] and not told["answers"] and view["msgs"] and view["msgs"][-1]["seat"] == 0 and not start:
            return {"type": "wait"}
        return self._say(view, 0, x["say"] if len(start + x["say"]) > MOST_TEXT else start + x["say"])

    @staticmethod
    def _slipped(kind, x, rng):
        """The kind of thing that goes wrong when you mishear."""
        if kind == "dials":
            j = rng.randrange(3)
            return [n % 6 + 1 if j == q else n for q, n in enumerate(x)]
        if kind == "ribbons":
            return [x[1], x[0], *x[2:]]
        if kind == "levers":
            j = rng.randrange(3)
            return [({"up": "down", "down": "up"}[d] if j == q else d) for q, d in enumerate(x)]
        if kind == "garden":
            a, b = rng.sample(list(x), 2)
            return {**x, a: x[b], b: x[a]}
        return x if x == "next" else x % 5 + 1

    def _guide(self, view, seat, slip, rng):
        kind = self._topic(view["msgs"])
        if kind is None:
            return self._say(view, seat, "Which lock is it? Tell me its name and what you see.") if any(m["seat"] == 0 for m in view["msgs"]) else {"type": "wait"}
        if kind not in view["pages"]:
            return {"type": "wait"}
        page = view["pages"][kind]["rules"]
        theirs, now = [], None
        for m in view["msgs"]:
            now = L.topic(m["text"]) or now
            if m["seat"] == 0 and now == kind:
                theirs.append(m["text"])
        if not theirs:
            return {"type": "wait"}
        if kind == "garden":
            return self._say(view, seat, L.tell_answer(kind, self._slipped(kind, page, rng) if slip else page))
        if kind == "pictures":
            got: Dict[int, Any] = {}
            newest = 0
            for t in theirs:
                for n, x in (L.understand(kind, t) or {}).items():
                    n = n or newest % 3 + 1                    # they didn't say which: the one after the last
                    got[n], newest = x, n
            last = L.understand(kind, theirs[-1])
            if last and newest == 3 and len(got) == 3:
                a = L.solve(kind, page, {"scenes": [got[1], got[2], got[3]]})
                return self._say(view, seat, L.tell_answer(kind, self._slipped(kind, a, rng) if slip else a))
            if last and newest < 3:
                return self._say(view, seat, f"Picture box: noted, {got[newest][0]} with {got[newest][1]}. Turn to the next picture.")
            return self._say(view, seat, f"Picture box: I need {L.NEEDS[kind]}.")
        seen = L.understand(kind, theirs[-1]) or L.understand(kind, " , ".join(theirs[-4:]))
        if seen is None:
            return self._say(view, seat, f"{L.NAMES[kind]}: tell me {L.NEEDS[kind]}.")
        if kind == "keys" and not seen["keys"]:
            d, p = page[seen["tag"]]
            return self._say(view, seat, f"Key ring: put aside {L.drop_words(d)}, then take {L.pick_words(p)}.")
        a = L.solve(kind, page, seen)
        return self._say(view, seat, L.tell_answer(kind, self._slipped(kind, a, rng) if slip else a))


GAME = Defusal()
