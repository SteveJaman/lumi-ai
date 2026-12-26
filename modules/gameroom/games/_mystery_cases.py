"""Cases for mystery.py: a night that really happened, what can be found out about it, and the logic that proves who did it.

A case is a small world: where everybody was at each hour, what they're like, and one deed (who, where, how, and on harder cases
when and why). Everything you can learn is a fact: a sentence, and the same thing for the logic ("says"). The rules of the world:
  - traces and the lab are always right
  - everybody except the culprit tells the truth; the culprit may lie about anything
  - the culprit was alone at the scene at that hour, and nobody tells you who is lying
The solver keeps every combination that fits the facts as one bit of a whole number, so a case can be checked in a blink.
make() only gives a case out when all its facts together leave exactly one combination, and when a detective with this logic gets
there in a known number of steps.
"""

from __future__ import annotations

import functools
import itertools
import math
import random
import re
from typing import Any, Dict, List, Optional, Tuple

from modules.gameroom.games import _mystery_words as W

SIZES = {"easy": (4, 4, 4, 1, 0), "medium": (5, 5, 5, 4, 0), "hard": (6, 6, 6, 5, 5)}      # people, places, things, hours, motives
AXES = ("who", "where", "how", "when", "why")
Fact = Dict[str, Any]


# ---- the logic ----
@functools.lru_cache(maxsize=8)
def masks(dims: Tuple[int, ...]) -> Tuple[int, List[List[int]]]:
    """(every combination, for each axis and value the combinations with it)"""
    out: List[List[int]] = [[0] * d for d in dims]
    for i, combo in enumerate(itertools.product(*(range(d) for d in dims))):
        for a, v in enumerate(combo):
            out[a][v] |= 1 << i
    return (1 << math.prod(dims)) - 1, out


def dims_of(case) -> Tuple[int, ...]:
    return (len(case["people"]), len(case["places"]), len(case["things"]), len(case["hours"]), max(1, len(case["motives"])))


def bit(case, combo) -> int:
    i = 0
    for d, v in zip(dims_of(case), combo):
        i = i * d + v
    return 1 << i


def alone_mask(case, fact: Fact) -> int:
    """What is still possible after this fact by itself."""
    every, m = masks(dims_of(case))
    who, where, how, when, why = m
    keep = every
    for x in fact["says"]:
        k = x[0]
        if k in ("not", "in"):
            axis = m[AXES.index(x[1])]
            got = every & ~axis[x[2]] if k == "not" else functools.reduce(int.__or__, (axis[v] for v in x[2]))
        elif k == "trait":
            got = functools.reduce(int.__or__, (who[i] for i, p in enumerate(case["people"]) if p[x[1]] == x[2]), 0) if x[1] in ("hair", "shoes") else every
        elif k == "at":                                    # nobody who was there with somebody did it there and then
            others = functools.reduce(int.__or__, (who[i] for i in x[3]), 0)
            got = every & ~(when[x[1]] & (where[x[2]] | others))
        elif k == "fine":
            got = every & ~(where[x[1]] & functools.reduce(int.__or__, when[:x[2] + 1]))
        elif k == "odd":
            got = where[x[1]] & functools.reduce(int.__or__, when[:x[2]], 0)
        elif k == "motive":
            got = every & ~who[x[1]] | why[x[2]]
        elif k == "wrong":
            got = every & ~bit(case, x[1])
        else:
            got = every
        keep &= got if fact["by"] is None else got | who[fact["by"]]
    return keep


def _places(fact: Fact) -> Tuple[Dict[Tuple[int, int], int], List[Tuple[Optional[int], Optional[int], int, List[int]]]]:
    """What a fact says about who was where: {(person, hour): place} and (person or None, hour or None, place, but not these) for who wasn't."""
    yes, no = {}, []
    for x in fact["says"]:
        if x[0] == "at":
            for i in [fact["by"], *x[3]]:
                yes[i, x[1]] = x[2]
            no.append((None, x[1], x[2], [fact["by"], *x[3]]))
        elif x[0] in ("fine", "odd"):
            yes[fact["by"], x[2]] = x[1]
        elif x[0] == "never":
            no.append((fact["by"], None, x[1], []))
    return yes, no


def clash(a: Fact, b: Fact) -> bool:
    """Can't both be true."""
    if a["by"] is None or b["by"] is None:
        return False
    (ya, na), (yb, nb) = _places(a), _places(b)
    if any(yb.get(k, p) != p for k, p in ya.items()):
        return True
    for yes, no in ((ya, nb), (yb, na)):
        for (i, t), p in yes.items():
            if any(p == q and (j is None and i not in but or i == j) and (h is None or h == t) for j, h, q, but in no):
                return True
    has = {(x[1], x[2]): x[3] for x in a["says"] if x[0] == "has"}
    return any(x[0] == "has" and has.get((x[1], x[2]), x[3]) != x[3] for x in b["says"])


def pair_mask(case, a: Fact, b: Fact) -> int:
    """What two facts rule out only together."""
    every, m = masks(dims_of(case))
    if clash(a, b):
        return m[0][a["by"]] | m[0][b["by"]]                 # one of these two is lying
    keep = every
    for x, y in ((a, b), (b, a)):
        if x["by"] is None and y["by"] is not None:
            for t in x["says"]:
                if t[0] == "trait":
                    for h in y["says"]:
                        if h[0] == "has" and h[2] == t[1] and h[3] != t[2]:
                            keep &= ~m[0][h[1]]
    return keep


def possible(case, facts: List[Fact]) -> int:
    keep = masks(dims_of(case))[0]
    for i, f in enumerate(facts):
        keep &= alone_mask(case, f)
        for g in facts[:i]:
            if f["by"] is not None or g["by"] is not None:
                keep &= pair_mask(case, f, g)
    return keep


def left(case, keep: int) -> List[List[int]]:
    """For each axis the values that are still possible."""
    return [[v for v, x in enumerate(axis) if x & keep] for axis in masks(dims_of(case))[1]]


def combos(case, keep: int, most: int = 5000) -> List[List[int]]:
    dims, out = dims_of(case), []
    while keep and len(out) < most:
        low = keep & -keep
        i, combo = low.bit_length() - 1, []
        for d in reversed(dims):
            i, v = divmod(i, d)
            combo.append(v)
        out.append(combo[::-1])
        keep ^= low
    return out


# ---- the night ----
def build(level: str, rng: random.Random) -> Dict[str, Any]:
    n, np, nm, nt, nw = SIZES[level]
    sid = rng.choice(list(W.SETTINGS))
    st = W.SETTINGS[sid]
    deed = rng.randrange(len(st["deeds"]))
    people = []
    for name, role in zip(rng.sample(W.NAMES, n), rng.sample(st["roles"], n)):
        people.append({"name": name.split()[0], "full": name, "role": role, "hair": rng.choice(W.HAIR), "shoes": rng.choice(W.SHOES), "look": 0})
        while not (look := rng.randrange(10 ** 6)) or (look // 210 % 6 in (2, 3) and people[-1]["name"] not in W.BEARDS):      # web/gameroom/games/mystery.js draws 2 and 3 as beards
            pass
        people[-1]["look"] = look
    start = 1 if nt == 1 else 0
    case = {"setting": sid, "deed": deed, "level": level, "people": people, "places": [p[0] for p in rng.sample(st["places"], np)], "things": rng.sample(st["deeds"][deed]["things"], nm),
            "hours": W.HOURS[start:start + nt], "motives": rng.sample(W.MOTIVES, nw)}
    who, where, how, when, why = rng.randrange(n), rng.randrange(np), rng.randrange(nm), rng.randrange(nt), rng.randrange(nw) if nw else 0
    spots = [[None] * nt for _ in range(n)]
    for t in range(nt):
        free = [p for p in range(np) if t != when or p != where]
        for i in range(n):
            spots[i][t] = where if i == who and t == when else rng.choice(free)
    others = [p for p in range(np) if p != where]
    lie = rng.choice([spots[i][when] for i in range(n) if i != who] if rng.random() < 0.6 else others)
    marks = rng.sample(others, len(others))
    hidden = {"truth": [who, where, how, when, why], "spots": spots, "lie": lie, "seed": rng.randrange(10 ** 9), "decoy": marks[0],
              "hands": [rng.choice(W.HANDS) for _ in range(n)], "habits": [rng.choice(W.HABITS) for _ in range(n)], "reasons": [rng.randrange(nw) if nw else 0 for _ in range(n)],
              "trace": rng.choice(["hair", "shoes"]), "touch": rng.choice(["hands", "habits"]), "lies": [rng.random() < 0.4 for _ in range(n)],
              "spot": [rng.randrange(np) for _ in range(nm)], "clock": marks[1 % len(marks)] if nt > 1 else None, "note": marks[2 % len(marks)] if nw else None}
    hidden["reasons"][who] = why
    hidden["hours"] = sorted([when, *rng.sample([t for t in range(nt) if t != when], 1 if nt > 2 else 0)])
    hidden["whys"] = sorted([why, *rng.sample([w for w in range(nw) if w != why], 1)]) if nw else []
    return {"case": case, "hidden": hidden}


def actions(case) -> List[Dict[str, Any]]:
    """Everything that can be looked into, whoever has the time."""
    out = [{"type": "examine", "place": p} for p in range(len(case["places"]))] + [{"type": "lab", "item": m} for m in range(len(case["things"]))]
    n = range(len(case["people"]))
    for a in n:
        out += [{"type": "ask", "who": a, "topic": "time", "about": t} for t in range(len(case["hours"]))]
        out += [{"type": "ask", "who": a, "topic": "person", "about": y} for y in n if y != a]
        if len(case["hours"]) > 1:
            out += [{"type": "ask", "who": a, "topic": "place", "about": p} for p in range(len(case["places"]))]
    return out


def key(a: Dict[str, Any]) -> str:
    return f"place{a['place']}" if a["type"] == "examine" else f"lab{a['item']}" if a["type"] == "lab" else f"ask{a['who']}{a['topic']}{a['about']}"


def join(xs: List[str], word: str = "and") -> str:
    return xs[0] if len(xs) == 1 else ", ".join(xs[:-1]) + f" {word} {xs[-1]}"


def on(text: str) -> str:
    """"in the balcony" -> "on the balcony"."""
    return re.sub(r"\b([Ii])n (the (?:roof terrace|balcony|spiral stairs))\b", lambda m: ("O" if m.group(1) == "I" else "o") + "n " + m.group(2), text)


def cap(t: str) -> str:
    return t[:1].upper() + t[1:]


def find(world, a: Dict[str, Any]) -> Fact:
    """What this action brings to light."""
    fact = _find(world, a)
    fact["text"] = on(fact["text"])
    return fact


def _find(world, a: Dict[str, Any]) -> Fact:
    case, h = world["case"], world["hidden"]
    who, where, how, when, why = h["truth"]
    k = key(a)
    rng = random.Random(f"{h['seed']}:{k}")
    people, places, things, hours = case["people"], case["places"], case["things"], case["hours"]
    says: List[Any] = []
    if a["type"] == "examine":
        p, text = a["place"], []
        text.append(dict(W.SETTINGS[case["setting"]]["places"])[places[p]])
        if p == where:
            text.append(rng.choice(W.SCENE).format(q=places[h["decoy"]]))
            says.append(["in", "where", sorted([p, h["decoy"]])])
            v = people[who][h["trace"]]
            text.append((W.HAIR_TRACE.format(v=v) if h["trace"] == "hair" else W.SHOE_TRACE[v]) + ", left by whoever did it.")
            says.append(["trait", h["trace"], v])
        else:
            text.append(rng.choice(W.CALM))
            says.append(["not", "where", p])
        if p == h["clock"]:
            text.append(rng.choice(W.TIME_TRACE).format(t=join([hours[t] for t in h["hours"]], "or")))
            says.append(["in", "when", h["hours"]])
        if p == h["note"]:
            ws = [case["motives"][w] for w in h["whys"]]
            text.append(f"The culprit dropped {W.WHY_TRACE[ws[0]]} and {W.WHY_TRACE[ws[1]]}: the reason was {ws[0]} or {ws[1]}.")
            says.append(["in", "why", h["whys"]])
        found = [i for i, x in enumerate(h["spot"]) if x == p]
        if found:
            text.append(f"You also find {join([things[i] for i in found])}, which could go to the lab.")
            says.append(["found", found])
        return {"key": k, "by": None, "says": says, "text": f"{cap(places[p])}: " + " ".join(text)}
    if a["type"] == "lab":
        m = a["item"]
        if m != how:
            return {"key": k, "by": None, "says": [["not", "how", m]], "text": rng.choice(W.UNUSED).format(m=things[m])}
        v = h[h["touch"]][who]
        return {"key": k, "by": None, "says": [["in", "how", [m]], ["trait", h["touch"], v]],
                "text": rng.choice(W.USED).format(m=things[m]) + " " + (W.HAND_TRACE if h["touch"] == "hands" else W.HABIT_TRACE)[v] + ", and only the culprit touched it."}
    i, about = a["who"], a["about"]
    spots = list(h["spots"][i])
    if i == who:
        spots[when] = h["lie"]
    if a["topic"] == "time":
        p = spots[about]
        with_ = [] if i == who and about == when else [j for j in range(len(people)) if j != i and h["spots"][j][about] == p]
        names = [people[j]["name"] for j in with_]
        text = rng.choice(W.WAS_WITH if with_ else W.WAS_ALONE).format(t=hours[about], p=places[p], w=join(names) if names else "", s=f"{'was' if len(names) == 1 else 'were'} {join(names)}" if names else "")
        says.append(["at", about, p, with_])
    elif a["topic"] == "place":
        ts = [t for t, p in enumerate(spots) if p == about]
        after = [t for t in ts if about == where and t > when and i != who]
        if not ts:
            text = rng.choice(W.NEVER).format(p=places[about])
            says.append(["never", about])
        elif after:
            text = rng.choice(W.ODD).format(p=places[about], t=hours[after[0]])
            says.append(["odd", about, after[0]])
        else:
            text = rng.choice(W.FINE).format(p=places[about], t=hours[ts[-1]])
            says.append(["fine", about, ts[-1]])
    else:
        y = people[about]["name"]
        hand, habit = h["hands"][about], h["habits"][about]
        if i == who and h["lies"][about]:                   # frames somebody
            if h["touch"] == "hands":
                hand = h["hands"][who]
            else:
                habit = h["habits"][who]
        text = rng.choice(W.HANDED).format(y=y, h=hand) + f", and {W.SCENTED[habit]}."
        says += [["has", about, "hands", hand], ["has", about, "habits", habit]]
        if case["motives"]:
            m = h["reasons"][about]
            text += " " + rng.choice(W.GOSSIP[case["motives"][m]]).format(y=y) + f" If {y} did it, it was over {case['motives'][m]}."
            says.append(["motive", about, m])
    return {"key": k, "by": i, "says": says, "text": f"{people[i]['name']}: \u201c{cap(text)}\u201d"}


# ---- a detective with this logic: the computer players, and the measure of a case ----
def choices(case, facts: List[Fact]) -> List[Dict[str, Any]]:
    """What can be done now that hasn't been done yet."""
    done = {f["key"] for f in facts}
    found = {i for f in facts for x in f["says"] if x[0] == "found" for i in x[1]}
    return [a for a in actions(case) if key(a) not in done and (a["type"] != "lab" or a["item"] in found)]


def worth(case, facts: List[Fact], keep: int) -> List[Tuple[float, Dict[str, Any]]]:
    """How much each action is likely to narrow it down, judged only by what is known."""
    m = masks(dims_of(case))[1]
    who, where, how, when, why = m
    n = keep.bit_count()
    if n <= 1:
        return [(0.0, a) for a in choices(case, facts)]
    size = math.log2(n)

    def gain(*outcomes) -> float:                            # (chance, what's left)
        return sum(w * (size - math.log2(max(1, (keep & x).bit_count()))) for w, x in outcomes if w > 0)
    found = {i for f in facts for x in f["says"] if x[0] == "found" for i in x[1]}
    things = sum(bool(x & keep) for x in how)
    traits = {x[1]: x[2] for f in facts if f["by"] is None for x in f["says"] if x[0] == "trait"}
    every = masks(dims_of(case))[0]
    out = []
    for a in choices(case, facts):
        if a["type"] == "examine":
            p = where[a["place"]]
            w = (keep & p).bit_count() / n
            v = gain((w, p), (1 - w, every & ~p)) + w * 0.7 + (0.45 if things > 1 and len(found) < len(how) else 0) + (0.3 if len(when) > 1 else 0) + (0.3 if len(why) > 1 else 0)
        elif a["type"] == "lab":
            x = how[a["item"]]
            w = (keep & x).bit_count() / n
            v = gain((w, x), (1 - w, every & ~x)) + w * 0.9
        else:
            i, about = a["who"], a["about"]
            if a["topic"] == "time":
                v = 0.0
                if when[about] & keep:
                    seen = [every & ~(when[about] & q) | who[i] for q in where]
                    v = gain(*((1 / len(seen), x) for x in seen)) * 1.15
                    told = sum(any(x[0] == "at" and x[1] == about for x in f["says"]) for f in facts)
                    v += 0.08 * told                        # two stories about the same hour can clash
            elif a["topic"] == "place":
                mid = (len(when) - 1) // 2
                x = every & ~(where[about] & functools.reduce(int.__or__, when[:mid + 1])) | who[i]
                v = 0.55 * gain((1.0, x)) + (0.05 if where[about] & keep else 0)
            else:
                y, v = who[about], 0.0
                if y & keep:
                    known = {x[2] for f in facts if f["by"] is not None for x in f["says"] if x[0] == "has" and x[1] == about}
                    if traits.keys() & {"hands", "habits"} and not known:
                        v += 0.55 * gain((1.0, every & ~y))
                    elif not known:
                        v += 0.06
                    if len(why) > 1 and not any(x[0] == "motive" and x[1] == about for f in facts for x in f["says"]):
                        v += gain(*((1 / len(why), every & ~y | z | who[i]) for z in why))
        out.append((v, a))
    return out


def next_step(case, facts, keep, rng, noise: float = 0.0) -> Optional[Dict[str, Any]]:
    got = worth(case, facts, keep)
    return max(got, key=lambda x: (x[0] + rng.gauss(0, noise) if noise else x[0]) + rng.random() * 1e-3)[1] if got else None


def steps_needed(world, rng, most: int = 60) -> Optional[int]:
    case, facts = world["case"], []
    for n in range(most):
        keep = possible(case, facts)
        if keep.bit_count() == 1:
            return n
        a = next_step(case, facts, keep, rng)
        if a is None:
            return None
        facts.append(find(world, a))
    return None


RANGE = {"easy": (4, 13), "medium": (7, 20), "hard": (10, 30)}


def make(level: str, rng: random.Random) -> Dict[str, Any]:
    """A case with exactly one answer. world["par"]: the steps a careful detective needs."""
    while True:
        world = build(level, rng)
        case, truth = world["case"], world["hidden"]["truth"]
        if len({tuple(p[k] for k in ("hair", "shoes")) for p in case["people"]}) < len(case["people"]) - 1:
            continue
        trace, touch = world["hidden"]["trace"], world["hidden"]["touch"]
        if sum(p[trace] == case["people"][truth[0]][trace] for p in case["people"]) < 2 or len(set(world["hidden"][touch])) < 2:
            continue                                        # one look at the scene must not be enough
        everything = [find(world, a) for a in actions(case)]
        if possible(case, everything) != bit(case, truth):
            continue
        par = steps_needed(world, rng)
        if par is not None and RANGE[level][0] <= par <= RANGE[level][1]:
            world["par"] = par
            return world


# ---- the end: how it follows ----
def label(case, axis: int, v: int) -> str:
    return case["people"][v]["name"] if axis == 0 else (case["places"], case["things"], case["hours"], case["motives"])[axis - 1][v]


def explain(world, known: List[Fact]) -> List[Dict[str, Any]]:
    """A short proof: facts in an order where each one rules something out, from what was found where that's enough."""
    case, truth = world["case"], bit(world["case"], world["hidden"]["truth"])
    mine = [f for f in known if f["says"]]
    have = {f["key"] for f in mine}
    facts = mine if possible(case, mine) == truth else mine + [f for a in actions(case) if key(a) not in have for f in [find(world, a)]]
    alone = [alone_mask(case, f) for f in facts]
    every = masks(dims_of(case))[0]
    pairs = [(i, j, x) for i in range(len(facts)) for j in range(i) if (x := pair_mask(case, facts[i], facts[j])) != every]

    def total(kept) -> int:
        keep = every
        for i in kept:
            keep &= alone[i]
        for i, j, x in pairs:
            if i in kept and j in kept:
                keep &= x
        return keep
    kept = set(range(len(facts)))
    who = world["hidden"]["truth"][0]
    for i in sorted(kept, key=lambda i: (facts[i]["key"] in have, facts[i]["by"] != who, -i)):      # drop what the proof can do without: first unfound things, then the culprit's own words
        if total(kept - {i}) == truth:
            kept.discard(i)
    out, used, keep = [], set(), every
    while kept - used:
        i = min(kept - used, key=lambda i: (total(used | {i}).bit_count(), i))
        used.add(i)
        now = total(used)
        before, after = left(case, keep), left(case, now)
        gone = [[label(case, a, v) for v in before[a] if v not in after[a]] for a in range(5)]
        out.append({"text": facts[i]["text"], "found": facts[i]["key"] in have, "out": [g for g in gone if g],
                    "against": [facts[j if i2 == i else i2]["by"] for i2, j, _ in pairs if i in (i2, j) and {i2, j} <= used and clash(facts[i2], facts[j])]})
        keep = now
    for x in out:
        x["against"] = sorted({case["people"][b]["name"] for b in x["against"]})
    return out
