"""Mystery Detective: a new case every time, with exactly one answer that follows from what can be found out.

Together the detectives share one notebook, one supply of steps and a few accusations. As rivals each has their own, sees only
their own findings, and the first right accusation wins. The cases, the logic and the proof are in _mystery_cases.py.
"""

from __future__ import annotations

import random
import re
from typing import Any, Dict, List, Optional

from modules.gameroom.core import Game, Illegal, Option, clean_text, event, number_in, whole
from modules.gameroom.games import _mystery_cases as C
from modules.gameroom.games import _mystery_words as W

STEPS = {"relaxed": 2.0, "normal": 1.5, "tight": 1.15}
CLOCK = {"9 pm": "nine", "10 pm": "ten", "11 pm": "eleven", "midnight": "twelve", "1 am": "one"}
PART = {"where": ("places", "place"), "how": ("things", "thing"), "when": ("hours", "hour"), "why": ("motives", "reason")}


def parts(case) -> List[str]:
    """What an accusation has to name."""
    return ["who", "where", "how"] + (["when"] if len(case["hours"]) > 1 else []) + (["why"] if case["motives"] else [])


class Mystery(Game):
    id = "mystery"
    name = "Mystery Detective"
    blurb = "A new case every time, and exactly one answer. Look, ask, compare, accuse."
    category = "Co-op"
    rules = ("Something was done last night, by one of the people here. Each step you examine a place, ask somebody about an hour, a person or a place, or send a thing you found to the lab. "
             "Traces and the lab are always right. Everybody tells the truth, and tells all they know, except the culprit, who may lie about anything. The culprit was alone at the scene when it happened. "
             "Steps are limited. Accuse when you're sure: all parts must be right, and accusations are few. Together you share the notebook, the steps and the accusations; as rivals everybody has "
             "their own, and the first right accusation wins.")
    seats = (1, 4)
    hidden = True
    options = (Option("mode", "How you play", (("together", "Together, one notebook"), ("rivals", "Rivals, the first to solve it wins")), "together"),
               Option("case", "Case", (("easy", "Short: who, where and how"), ("medium", "Tricky: also when"), ("hard", "Deep: also when and why")), "easy"),
               Option("steps", "Steps", (("relaxed", "Plenty"), ("normal", "Enough"), ("tight", "Barely enough")), "normal"),
               Option("tries", "Accusations", ((1, "One"), (2, "Two"), (3, "Three")), 2))
    assist = "a logic solver that knows only your notebook"
    reply_tokens = 200
    spoken = "ask Clara about ten o'clock"

    def is_coop(self, opts):
        return opts.get("mode") == "together"

    # ---- rules ----
    def setup(self, seats, opts, teams, rng):
        world = C.make(opts["case"], rng)
        books = 1 if opts["mode"] == "together" else seats
        steps = max(world["par"] + 1, round(world["par"] * STEPS[opts["steps"]]))
        return {"world": world, "mode": opts["mode"], "seats": seats, "to": 0, "steps": [steps] * books, "all": steps, "tries": [opts["tries"]] * books, "out": [False] * books, "notes": [[] for _ in range(books)],
                "shares": [], "said": [-1] * seats, "moves": 0, "wrong": 0, "end": None, "by": None, "sure": None, "proof": None}

    @staticmethod
    def _book(s, seat) -> int:
        return 0 if s["mode"] == "together" else seat

    def turn(self, s):
        return [] if s["end"] else [s["to"]]

    def free(self, s) -> List[int]:
        """Together, a deduction can be shared at any time."""
        return [] if s["end"] or s["mode"] != "together" or s["seats"] < 2 else list(range(s["seats"]))

    def _next(self, s) -> None:
        s["moves"] += 1
        for _ in range(s["seats"]):
            s["to"] = (s["to"] + 1) % s["seats"]
            if not s["out"][self._book(s, s["to"])]:
                return

    def play(self, s, seat, action, rng, now):
        what = action.get("type")
        if s["end"]:
            raise Illegal("The case is closed.")
        if what == "share":
            return self._share(s, seat, clean_text(action.get("text"), 200))
        if seat != s["to"]:
            raise Illegal("It isn't your turn. You can share a thought meanwhile." if s["mode"] == "together" else "It isn't your turn.")
        b, case = self._book(s, seat), s["world"]["case"]
        if what == "accuse":
            return self._accuse(s, seat, b, action)
        if what == "give_up":
            if s["steps"][b] > 0:
                raise Illegal("There are steps left. Use them first, or accuse somebody.")
            s["out"][b] = True
            self._after_loss(s)
            return [event("gave_up", f"{{{seat}}} gives the case up.", seat, 1)]
        a = self._look(case, what, action)
        if s["steps"][b] <= 0:
            raise Illegal("No steps left. Accuse somebody, or give up.")
        k = C.key(a)
        if any(f["key"] == k for f in s["notes"][b]):
            raise Illegal("That's in the notebook already.")
        if a["type"] == "lab" and a["item"] not in self._found(s["notes"][b]):
            raise Illegal(f"Nobody has found {case['things'][a['item']]} yet. Examine the places first.")
        fact = C.find(s["world"], a)
        s["steps"][b] -= 1
        s["notes"][b].append({**fact, "seat": seat})
        self._next(s)
        did = self._did(case, a)
        big = 1 if a["type"] == "lab" and fact["says"][0][0] == "in" or a["type"] == "examine" and fact["says"][0][0] == "in" else 0
        if s["mode"] == "together" or s["seats"] == 1:
            return [event(a["type"], f"{{{seat}}} {did}. {fact['text']}", seat, big, note=len(s["notes"][b]) - 1)]
        return [event(a["type"], f"You: {did}. {fact['text']}", seat, 0, to=[seat], note=len(s["notes"][b]) - 1),
                event("lead", f"{{{seat}}} follows a lead.", seat, 0, to=[i for i in range(s["seats"]) if i != seat])]

    @staticmethod
    def _look(case, what, action) -> Dict[str, Any]:
        """The action, checked and with nothing else in it."""
        if what == "examine":
            return {"type": what, "place": whole(action.get("place"), 0, len(case["places"]) - 1, "place")}
        if what == "lab":
            return {"type": what, "item": whole(action.get("item"), 0, len(case["things"]) - 1, "thing")}
        if what == "ask":
            who, topic = whole(action.get("who"), 0, len(case["people"]) - 1, "person"), action.get("topic")
            if topic not in ("time", "person", "place") or topic == "place" and len(case["hours"]) == 1:
                raise Illegal("Ask about an hour" + (", a place" if len(case["hours"]) > 1 else "") + " or another person.")
            about = whole(action.get("about"), 0, len(case[{"time": "hours", "person": "people", "place": "places"}[topic]]) - 1, topic)
            if topic == "person" and about == who:
                raise Illegal("Ask somebody else about them.")
            return {"type": what, "who": who, "topic": topic, "about": about}
        raise Illegal("You can examine a place, ask somebody, send something to the lab, or accuse.")

    @staticmethod
    def _found(notes) -> List[int]:
        return sorted({i for f in notes for x in f["says"] if x[0] == "found" for i in x[1]})

    @staticmethod
    def _did(case, a) -> str:
        if a["type"] == "examine":
            return f"examines {case['places'][a['place']]}"
        if a["type"] == "lab":
            return f"sends {case['things'][a['item']]} to the lab"
        about = {"time": case["hours"], "place": case["places"], "person": [p["name"] for p in case["people"]]}[a["topic"]][a["about"]]
        return f"asks {case['people'][a['who']]['name']} about {about}"

    def _share(self, s, seat, text):
        if s["mode"] != "together":
            raise Illegal("You're rivals. Keep it to yourself.")
        if len(re.sub(r"\W", "", text)) < 3:
            raise Illegal("Write down a thought first.")
        if s["said"][seat] == s["moves"]:
            raise Illegal("One thought at a time. Wait until somebody has made a move.")
        s["said"][seat] = s["moves"]
        s["shares"] = (s["shares"] + [{"seat": seat, "text": text, "at": len(s["notes"][0])}])[-30:]
        return [event("share", f"{{{seat}}} pins a thought to the board.", seat)]

    def _accuse(self, s, seat, b, action):
        world = s["world"]
        case, truth = world["case"], world["hidden"]["truth"]
        need, combo = parts(case), [0, 0, 0, 0, 0]
        for i, axis in enumerate(C.AXES):
            if axis in need:
                size = len(case["people"]) if axis == "who" else len(case[PART[axis][0]])
                combo[i] = whole(action.get(axis), 0, size - 1, "person" if axis == "who" else PART[axis][1])
        words = self._words(case, combo)
        if combo == truth:
            s["end"], s["by"] = "solved", seat
            s["sure"] = C.possible(case, s["notes"][b]).bit_count()
            self._close(s)
            return [event("solved", f"{{{seat}}} accuses {words}. It's right in every part!", seat, 2)]
        s["tries"][b] -= 1
        s["wrong"] += 1
        fact = {"key": f"wrong{len(s['notes'][b])}", "by": None, "says": [["wrong", combo]], "text": f"Not right: {words}. At least one part of it is wrong.", "seat": seat}
        s["notes"][b].append(fact)
        if s["tries"][b] <= 0:
            s["out"][b] = True
            self._after_loss(s)
        else:
            self._next(s)
        end = " That was the last accusation." if s["out"][b] else ""
        if s["mode"] == "together" or s["seats"] == 1:
            return [event("wrong", f"{{{seat}}} accuses {words}. At least one part of that is wrong.{end}", seat, 2)]
        return [event("wrong", f"You accuse {words}. At least one part of that is wrong.{end}", seat, 0, to=[seat]),
                event("wrong", f"{{{seat}}} accuses somebody, and it isn't right.{' They are out of it.' if end else ''}", seat, 1)]

    @staticmethod
    def _words(case, combo) -> str:
        need = parts(case)
        t = C.on(f"{case['people'][combo[0]]['name']}, in {case['places'][combo[1]]}") + f", with {case['things'][combo[2]]}"
        return t + (f", at {case['hours'][combo[3]]}" if "when" in need else "") + (f", over {case['motives'][combo[4]]}" if "why" in need else "")

    def _after_loss(self, s):
        if all(s["out"]):
            s["end"] = "unsolved"
            self._close(s)
        else:
            self._next(s)

    def _close(self, s):
        known = {f["key"]: f for b in ([s["notes"][self._book(s, s["by"])]] if s["by"] is not None else s["notes"]) for f in b if f["says"][0][0] != "wrong"}
        s["proof"] = C.explain(s["world"], list(known.values()))

    def over(self, s):
        if not s["end"]:
            return None
        case = s["world"]["case"]
        words = self._words(case, s["world"]["hidden"]["truth"])
        if s["end"] == "solved":
            return {"winners": list(range(s["seats"])) if s["mode"] == "together" else [s["by"]], "why": f"it was {words}", "scores": {}}
        return {"winners": [], "why": f"the case stays open. It was {words}", "scores": {}}

    # ---- what a seat knows ----
    def view(self, s, seat):
        world, together = s["world"], s["mode"] == "together" or s["seats"] == 1
        case = world["case"]
        st = W.SETTINGS[case["setting"]]
        deed = st["deeds"][case["deed"]]
        b = 0 if together else seat
        v = {"case": {**case, "title": deed["title"], "what": deed["what"], "where": deed["where"], "how": deed["how"], "did": deed["did"], "place": st["title"], "stuck": st["stuck"], "limit": st["limit"]},
             "parts": parts(case), "mode": s["mode"], "to": s["to"], "all": s["all"], "steps_of": s["steps"], "tries_of": s["tries"], "out": s["out"], "count": [len(n) for n in s["notes"]],
             "steps": None if b is None else s["steps"][b], "tries": None if b is None else s["tries"][b], "notes": [] if b is None else s["notes"][b], "found": [] if b is None else self._found(s["notes"][b]),
             "shares": s["shares"], "free": self.free(s), "moves": s["moves"], "end": s["end"]}
        if s["end"]:
            h = world["hidden"]
            v["solution"] = {"combo": h["truth"], "words": self._words(case, h["truth"]), "by": s["by"], "proof": s["proof"], "lie": case["places"][h["lie"]], "hour": case["hours"][h["truth"][3]], "par": world["par"]}
            if not together:
                v["books"] = s["notes"]
                if seat is None:
                    v["notes"] = s["notes"][s["by"] or 0]
                    v["found"] = self._found(v["notes"])
        return v

    # ---- a sister's turn ----
    def brief(self, view, seat):
        case = view["case"]
        notes = view["notes"]
        out = [f"{case['title']}, on {case['place']}. {case['what']} You need: {', '.join(view['parts'])}." if case["setting"] == "train" else f"{case['title']}, at {case['place']}. {case['what']} You need: {', '.join(view['parts'])}."]
        if len(case["hours"]) == 1:
            out.append(f"It happened at {case['hours'][0]}.")
        told: Dict[int, List[str]] = {}
        seen = [f"{x[2]} {'hair' if x[1] == 'hair' else '' if x[1] == 'shoes' else '-handed' if x[1] == 'hands' else 'smell'}".strip().replace(" -", "-") for f in notes if f["by"] is None for x in f["says"] if x[0] == "trait"]
        for i, p in enumerate(case["people"]):
            told[i] = [f"{case['people'][f['by']]['name']} says {x[3]}{'-handed' if x[2] == 'hands' else ''}" for f in notes if f["by"] is not None for x in f["says"] if x[0] == "has" and x[1] == i]
        out.append("People: " + "; ".join(f"{i + 1} {p['name']}, {p['role']}, {p['hair']} hair, {p['shoes']}" + (f" ({', '.join(told[i])})" if told[i] else "") for i, p in enumerate(case["people"])) + ".")
        gone = self._gone(case, notes)
        for axis, name in (("where", "Places"), ("how", "Things"), ("when", "Hours"), ("why", "Reasons")):
            if axis in view["parts"]:
                a = C.AXES.index(axis)
                found = view["found"] if axis == "how" else None
                out.append(f"{name}: " + "; ".join((f"{i + 1} " if axis in ("where", "how") else "") + x + (" (ruled out)" if i in gone[a] else " (not found yet)" if found is not None and i not in found else "")
                                                  for i, x in enumerate(case[PART[axis][0]])) + ".")
        if seen:
            fits = [p["name"] for i, p in enumerate(case["people"]) if i not in gone[0]]
            out.append(f"Traces of the culprit: {', '.join(seen)}. By hair and shoes it can only be: {', '.join(fits)}.")
        said = []
        for i, p in enumerate(case["people"]):
            bits = []
            for f in notes:
                if f["by"] == i:
                    for x in f["says"]:
                        if x[0] == "at":
                            bits.append(f"at {case['hours'][x[1]]} in {case['places'][x[2]]} " + (f"with {C.join([case['people'][j]['name'] for j in x[3]])}" if x[3] else "alone"))
                        elif x[0] == "never":
                            bits.append(f"never in {case['places'][x[1]]}")
                        elif x[0] in ("fine", "odd"):
                            bits.append(f"in {case['places'][x[1]]} at {case['hours'][x[2]]}, " + ("nothing had happened there up to then" if x[0] == "fine" else "it had already happened there"))
                        elif x[0] == "motive":
                            bits.append(f"{case['people'][x[1]]['name']}'s reason would be {case['motives'][x[2]]}")
            if bits:
                said.append(f"{p['name']} says: {'; '.join(bits)}.")
        out += map(C.on, said)
        pairs = [f"{case['people'][f['by']]['name']} and {case['people'][g['by']]['name']}" for i, f in enumerate(notes) for g in notes[:i] if f["by"] != g["by"] and C.clash(f, g)]
        if pairs:
            out.append(f"Can't both be true, so one of the two lies: {', '.join(dict.fromkeys(pairs))}.")
        out += [f["text"] for f in notes if f["says"][0][0] == "wrong"]
        if view["shares"]:
            out.append("Thoughts on the board: " + " ".join(f"\u201c{x['text']}\u201d" for x in view["shares"][-3:]))
        if seat is None or view["steps"] is None:
            return "\n".join(out)
        out.append(f"{view['steps']} steps and {view['tries']} accusation{'' if view['tries'] == 1 else 's'} left{' for all of you' if view['mode'] == 'together' else ' for you'}.")
        if view["steps"] > 0:
            todo = C.choices(case, notes)
            places = [case["places"][a["place"]] for a in todo if a["type"] == "examine"]
            things = [case["things"][a["item"]] for a in todo if a["type"] == "lab"]
            out.append("Open now: " + "; ".join(x for x in (f"EXAMINE {', '.join(places)}" if places else "", f"LAB {', '.join(things)}" if things else "",
                                                            f"ASK a person about an hour ({', '.join(case['hours'])}), another person" + (" or a place" if len(case["hours"]) > 1 else "")) if x) + "; ACCUSE.")
            asked = [f"{case['people'][a['who']]['name']} about " + {"time": case["hours"], "place": case["places"], "person": [p["name"] for p in case["people"]]}[a["topic"]][a["about"]]
                     for a in C.actions(case) if a["type"] == "ask" and any(f["key"] == C.key(a) for f in notes)]
            if asked:
                out.append(f"Asked already: {', '.join(asked)}.")
        else:
            out.append("No steps left: accuse now, or give up.")
        return "\n".join(out)

    @staticmethod
    def _gone(case, notes) -> List[List[int]]:
        """What single findings rule out by themselves, without any talk."""
        rest = C.left(case, C.possible(case, [f for f in notes if f["by"] is None and f["says"][0][0] != "wrong"]))
        return [[v for v in range(d) if v not in rest[a]] for a, d in enumerate(C.dims_of(case))]

    def how(self, view, seat):
        full = "ACCUSE person, place, thing" + (", hour" if "when" in view["parts"] else "") + (", reason" if "why" in view["parts"] else "")
        if view["steps"] == 0:
            return f"{full}. Or GIVE UP"
        case = view["case"]
        return f"one of: EXAMINE place; ASK person ABOUT topic; LAB thing; {full}. For example: ASK {case['people'][-1]['name']} ABOUT {case['people'][0]['name']}"

    # ---- reading words ----
    @staticmethod
    def _which(text: str, names: List[str]) -> Optional[int]:
        """The one of these that's named first in the text: by its whole name, else by a word only it has."""
        low = text.lower()
        plain = [n.lower().removeprefix("the ").removeprefix("a ") for n in names]
        hits = [(m.start(), -len(n), i) for i, n in enumerate(plain) if (m := re.search(rf"\b{re.escape(n)}\b", low))]
        if hits:
            return min(hits)[2]
        words = [set(n.split()) - {"room", "van", "car", "of"} for n in plain]
        for i, ws in enumerate(words):
            if any(len(w) > 3 and re.search(rf"\b{re.escape(w)}\b", low) and sum(w in x for x in words) == 1 for w in ws):
                return i
        return None

    @staticmethod
    def _hour(text: str, hours: List[str]) -> Optional[int]:
        low = text.lower()
        for i, h in enumerate(hours):
            n = h.split()[0]
            if re.search(rf"\b{h}\b" if h == "midnight" else rf"\b(?:{n}|{CLOCK[h]})(?:\s?(?:p\.?m|a\.?m|o'?clock)\b|(?= at night))", low) or h == "midnight" and re.search(r"\b(?:12|twelve)\b(?: o'?clock|\s?a\.?m)?", low):
                return i
        return None

    def _parse(self, text: str, view, strict: bool = False) -> Optional[Dict[str, Any]]:
        case = view["case"]
        names = [p["name"] for p in case["people"]]
        low = " ".join(text.lower().split())
        m = re.search(r"\b(examine|search|look (?:at|around|in|into)|inspect|ask|question|lab|analy[sz]e|accuse|give up)\b", low)
        if not m:
            return None
        verb, rest = m.group(1), low[m.end():]
        if verb == "give up":
            return {"type": "give_up"}
        if verb == "accuse":
            got = {"type": "accuse", "who": self._which(rest, names), "where": self._which(rest, case["places"]), "how": self._which(rest, case["things"])}
            if "when" in view["parts"]:
                got["when"] = self._hour(rest, case["hours"])
            if "why" in view["parts"]:
                got["why"] = self._which(rest, case["motives"])
            lacks = [k for k, v in got.items() if v is None]
            if lacks:
                if strict:
                    return None
                raise Illegal(f"An accusation needs {', '.join(view['parts'])}. I couldn't read: {', '.join(lacks)}.")
            return got
        if verb in ("lab", "analyze", "analyse"):
            i = self._which(low, case["things"])
            n = None if i is not None or strict else number_in((re.findall(r"\d+", rest) or ["x"])[0])
            return {"type": "lab", "item": i} if i is not None else {"type": "lab", "item": n - 1} if n else None
        if verb in ("ask", "question"):
            a, _, b = rest.partition(" about ")
            who = self._which(a, names)
            if who is None or not b:
                return None
            hour = self._hour(b, case["hours"])
            y, p = self._which(b, names), self._which(b, case["places"])
            if hour is not None:
                return {"type": "ask", "who": who, "topic": "time", "about": hour}
            if y is not None:
                return {"type": "ask", "who": who, "topic": "person", "about": y}
            return {"type": "ask", "who": who, "topic": "place", "about": p} if p is not None else None
        i = self._which(rest, case["places"])
        if i is None:
            thing = self._which(rest, case["things"])
            if thing is not None:
                return {"type": "lab", "item": thing}
            n = None if strict else number_in((re.findall(r"\d+", rest) or ["x"])[0])
            return {"type": "examine", "place": n - 1} if n else None
        return {"type": "examine", "place": i}

    def read(self, text, view, seat):
        got = self._parse(text.split("\n")[0] if "\n" in text.strip() else text, view)
        if not got:
            raise Illegal("Write one action, like EXAMINE and a place, ASK somebody ABOUT something, LAB and a thing, or ACCUSE with every part.")
        return got

    def heard(self, text, view, seat):
        low = text.lower().strip()
        if view["end"] or not re.match(r"\W*(?:(?:let's|let us|please|i(?:'d like to|'ll| want to)?|we(?:'ll| should)?) )?(?:examine|search|look (?:around|in|into)|inspect|ask|question|send|analy[sz]e|accuse)\b", low):
            return None
        if re.match(r"\W*(?:\S+ ){0,4}?send\b", low) and not re.search(r"\blab\b", low):
            return None
        return self._parse(low, view, strict=True)

    def hint(self, view, seat, rng):
        case, notes = view["case"], view["notes"]
        keep = C.possible(case, notes)
        n = keep.bit_count()
        if n == 1:
            return f"only one answer fits the notebook: {self._words(case, C.combos(case, keep)[0])}."
        a = C.next_step(case, notes, keep, rng) if view["steps"] else None
        rest = C.left(case, keep)
        return f"{n} answers still fit. Still possible: {', '.join(case['people'][i]['name'] for i in rest[0])}; {', '.join(case['places'][i] for i in rest[1])}." + (f" Most would be learned if somebody {self._did(case, a)}." if a else "")

    def false_claim(self, line, view, seat):
        for word, have in (("steps?", view["steps"]), ("accusations?", view["tries"])):
            m = re.search(rf"\b(\w+) (?:more )?{word} (?:left|to go)\b", line)
            n = number_in(m.group(1)) if m else None
            if n is not None and have is not None and n != have:
                return True
        for p in view["case"]["people"]:
            m = re.search(rf"\b{p['name'].lower()}(?:'s| has| with)?(?: got)? (?:the |that |a )?(dark|fair|red|grey|gray|blond|blonde) hair", line)
            if m and {"gray": "grey", "blond": "fair", "blonde": "fair"}.get(m.group(1), m.group(1)) != p["hair"]:
                return True
        return False

    def feats(self, s, seat):
        if s["end"] != "solved" or s["mode"] != "together" and s["by"] != seat:
            return []
        b = self._book(s, seat)
        return (["No guesswork"] if s["sure"] == 1 else ["Lucky hunch"] if s["sure"] >= 6 else []) + (["Quick study"] if s["steps"][b] * 3 >= s["all"] else []) \
            + (["Last chance"] if s["tries"][b] == 1 and s["wrong"] else [])

    # ---- computer detectives ----
    def bot(self, view, seat, level, rng):
        case, notes, need = view["case"], view["notes"], view["parts"]
        if level == "easy":                                  # takes everything one by one and doesn't compare stories
            keep = C.masks(C.dims_of(case))[0]
            for f in notes:
                keep &= C.alone_mask(case, f)
        else:
            keep = C.possible(case, notes)
        n, steps = keep.bit_count(), view["steps"]
        hunch = level == "easy" and (n <= 4 or n <= 12 and rng.random() < 0.15) or level == "medium" and n <= 2 and view["tries"] > 1 \
            or level == "hard" and n == 2 and view["tries"] > 1 and view["mode"] == "rivals"
        if n > 1 and steps > 0 and not hunch:
            if level == "easy":
                todo = C.choices(case, notes)
                a = max(rng.sample(todo, min(2, len(todo))), key=lambda a: {"lab": 2, "examine": 1}.get(a["type"], 0)) if todo else None
            else:
                a = C.next_step(case, notes, keep, rng, 0.9 if level == "medium" else 0.0)
            if a:
                return a
        combo = rng.choice(C.combos(case, keep)) if n else [rng.randrange(d) for d in C.dims_of(case)]
        return {"type": "accuse", **{axis: combo[i] for i, axis in enumerate(C.AXES) if axis in need}}


GAME = Mystery()
