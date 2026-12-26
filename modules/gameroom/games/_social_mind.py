"""The computer players of the Night Ferry. They work from their own view and nothing else.

`beliefs` weighs every way the roles could be dealt (who the snuffers, the purser, the lamplighter and the stowaway are) by how well
it fits what this seat has seen: claims, what people say they found, who voted for or stood up for whom, who was put to sleep.
Hard does this in full, medium with shaky judgement and without reading votes, easy mostly follows its nose and the crowd.
The snuffers use the same sum from an outsider's eyes: whom would an ordinary passenger suspect now? They blame that person.
"""

from __future__ import annotations

import itertools
import math
import random
from typing import Any, Dict, List, Optional, Set

from modules.gameroom.games import _social_talk as talk

NO = -40.0
# log chance that somebody with this role says they have that one, compared with somebody who tells the truth
CLAIM = {"purser": {"purser": 0.0, "snuffer": -1.7, "stowaway": -1.9, "lamplighter": -4.5, "passenger": -4.5},
         "lamplighter": {"lamplighter": 0.0, "snuffer": -1.9, "stowaway": -2.2, "purser": -4.5, "passenger": -4.5},
         "passenger": {"passenger": 0.0, "snuffer": 0.0, "stowaway": -0.4, "purser": -1.0, "lamplighter": -0.8},
         "stowaway": {"stowaway": 0.0, "snuffer": -0.7, "passenger": -4.0, "purser": -4.0, "lamplighter": -4.0},
         "snuffer": {"stowaway": 0.0, "snuffer": -1.0, "passenger": -3.0, "purser": -3.0, "lamplighter": -3.0}}
NOISE = {"easy": 1.3, "medium": 0.85, "hard": 0.0}


def living(v: Dict[str, Any]) -> List[int]:
    return [i for i, a in enumerate(v["alive"]) if a]


def accusers(v: Dict[str, Any], t: int) -> Set[int]:
    """Who pointed at t today."""
    return {x["seat"] for x in v["said"] if x["day"] == v["day"] for m in x["marks"] if m.get("t") == t and (m["k"] == "accuse" or m["k"] == "found" and m["soot"])}


def beliefs(v: Dict[str, Any], me: Optional[int], level: str, rng: random.Random) -> Dict[str, List[float]]:
    """role -> how likely each seat is to have it. me=None: as somebody would see it who only knows what's public."""
    n, mix = v["n"], v["mix"]
    one = {r: [0.0] * n for r in talk.ROLES}                          # log weight of seat i having role r
    pair = [[0.0] * n for _ in range(n)]                              # both snuffers
    against = [[0.0] * n for _ in range(n)]                           # i not a snuffer, j one
    wide = NOISE[level]
    for i in range(n):
        if wide:
            one["snuffer"][i] += rng.gauss(0, wide)
        g = v["gone"].get(str(i))
        if g:
            for r in talk.ROLES:
                if g["role"] and r != g["role"] or g["side"] and talk.SIDE[r] != g["side"] or r == "snuffer" and g["how"] == "asleep":
                    one[r][i] += NO
    if me is not None:
        for r in talk.ROLES:
            if r != v["me"]["role"]:
                one[r][me] += NO
    seen: Dict[tuple, bool] = {}
    said_claim: Dict[int, str] = {}
    for x in v["said"]:
        i = x["seat"]
        for m in x["marks"]:
            k, t = m["k"], m.get("t")
            if k == "claim" and said_claim.get(i) != m["role"]:
                said_claim[i] = m["role"]
                for r in talk.ROLES:
                    one[r][i] += CLAIM[m["role"]][r]
            elif k == "found":
                seen[(i, t)] = m["soot"]
                if said_claim.get(i) != "purser":
                    said_claim[i] = "purser"
                    for r in talk.ROLES:
                        one[r][i] += CLAIM["purser"][r]
            elif k == "accuse" and level != "easy":
                pair[i][t] -= 0.35
                against[i][t] += 0.08
            elif k in ("vouch", "trust") and level != "easy":
                pair[i][t] += 0.15
                against[i][t] -= 0.2
    if level != "easy":
        for x in v["said"]:                                           # accused, and not a word in their own defence: that one may want to go
            if x["phase"] == "defence" and not x["own"] and not any(m["k"] in ("claim", "deny", "found") for m in x["marks"]):
                one["stowaway"][x["seat"]] += 1.2
        for d in v["days"]:
            for votes in d["votes"]:
                for i, t in votes.items():
                    if t is None and d["day"] > 1:
                        one["stowaway"][int(i)] += 0.4
        w = 1.0 if level == "hard" else 0.35
        for d in v["days"]:
            for votes in d["votes"]:
                for i, t in votes.items():
                    if t is not None:
                        pair[int(i)][t] -= 0.9 * w
                        against[int(i)][t] += 0.22 * w
            a = d["ashore"]
            if a is not None and talk.shown_side(v, a) == "snuffer":
                for i, t in d["votes"][-1].items():
                    if t != a:
                        one["snuffer"][int(i)] += 0.45 * w
            if d["asleep"] is not None:                               # they were a danger to somebody
                for x in v["said"]:
                    if x["seat"] == d["asleep"]:
                        for m in x["marks"]:
                            if m["k"] == "accuse":
                                one["snuffer"][m["t"]] += 0.12 * w
        for i, r in said_claim.items():                               # why does nobody put out the purser's lantern?
            if r == "purser" and v["alive"][i]:
                first = next(x["day"] for x in v["said"] if x["seat"] == i and any(m["k"] in ("claim", "found") for m in x["marks"]))
                one["snuffer"][i] += 0.35 * w * max(0, v["day"] - first)
    own = {a["t"]: a["soot"] for a in v["me"]["notes"] if a["act"] == "read"} if me is not None else {}
    alive = set(living(v))
    count = {r: [0.0] * n for r in talk.ROLES}
    total = 0.0
    ratio = {r: [math.exp(max(-60.0, one[r][i] - one["passenger"][i])) if mix.get(r) else 0.0 for i in range(n)] for r in ("purser", "lamplighter", "stowaway")}
    base = [one["passenger"][i] for i in range(n)]
    lie = math.exp(-3.5 if level != "easy" else -1.5)
    for bad in itertools.combinations(range(n), mix["snuffer"]):
        b = set(bad)
        k = len(b & alive)
        if not v["won"] and (k == 0 or k >= len(alive) - k):
            continue
        w = sum(one["snuffer"][i] - base[i] for i in bad)
        w += sum(pair[i][j] for i in bad for j in bad) + sum(against[i][j] for j in bad for i in range(n) if i not in b)
        if w < NO / 2:
            continue
        w = math.exp(w)
        rest = [i for i in range(n) if i not in b]
        got = 0.0
        for stow in rest if mix.get("stowaway") else [None]:          # soot means a snuffer or the stowaway
            if any(soot != (t in b or t == stow) for t, soot in own.items()):
                continue
            x = w * (ratio["stowaway"][stow] if stow is not None else 1.0)
            left = [i for i in rest if i != stow]
            fits = {i: 1.0 for i in left}
            for (i, t), soot in seen.items():
                if i in fits and soot != (t in b or t == stow):
                    fits[i] *= lie
            a = {i: ratio["purser"][i] * fits[i] for i in left} if mix.get("purser") else None
            c = {i: ratio["lamplighter"][i] for i in left} if mix.get("lamplighter") else None
            if a and c:                                               # every pair of two different people, without going through them all
                sa, sc = sum(a.values()), sum(c.values())
                each = sum(max(0.0, a[i] * (sc - c[i])) for i in left)
                for i in left:
                    count["purser"][i] += x * a[i] * max(0.0, sc - c[i])
                    count["lamplighter"][i] += x * c[i] * max(0.0, sa - a[i])
            else:
                each = 1.0
                for r, one_of in (("purser", a), ("lamplighter", c)):
                    if one_of:
                        each = sum(one_of.values())
                        for i in left:
                            count[r][i] += x * one_of[i]
            got += x * each
            if stow is not None:
                count["stowaway"][stow] += x * each
        for i in bad:
            count["snuffer"][i] += got
        total += got
    if total <= 0:                                                    # what people said can't all be: start from nothing but what's certain
        fair = [0.0 if v["gone"].get(str(i)) or i == me or own.get(i) is False else 1.0 for i in range(n)]
        s = sum(fair) or 1.0
        return {**{r: [0.1] * n for r in talk.ROLES}, "snuffer": [f / s for f in fair]}
    return {r: [x / total for x in count[r]] for r in talk.ROLES}


def outside(v: Dict[str, Any], level: str, rng: random.Random) -> Dict[str, List[float]]:
    """How it looks to an ordinary passenger."""
    return beliefs(v, None, "medium" if level == "easy" else level, rng)


def best(items: List[int], score, rng: random.Random) -> int:
    return max(rng.sample(items, len(items)), key=score)


def move(v: Dict[str, Any], seat: int, level: str, rng: random.Random) -> Dict[str, Any]:
    if v["phase"] == "night":
        return {"type": "night", "target": night(v, seat, level, rng)}
    if v["phase"] == "vote":
        return {"type": "vote", "target": vote(v, seat, level, rng)}
    marks = speak(v, seat, level, rng)
    return {"type": "say", "marks": marks} if marks else {"type": "say", "pass": True}


# ---- at night ----
def night(v, seat, level, rng) -> int:
    me, can = v["me"], v["me"]["targets"]
    role = me["role"]
    if level == "easy" and rng.random() < 0.6:
        return rng.choice(can)
    if role == "snuffer":
        if me["picks"] and v["day"] > 1:
            return next(iter(me["picks"].values()))                   # agree with your own side
        b = outside(v, level, rng)
        says = talk.claims(v)
        real = {i for i in can if says.get(i) == "purser" and any(m["k"] == "found" and not wrong(v, seat, m) for x in v["said"] if x["seat"] == i for m in x["marks"])}

        def worth(i):                                                 # the purser first, then whoever is trusted and talks sense
            x = 2.2 * b["purser"][i] + 1.6 * (i in real) + 0.8 * b["lamplighter"][i] + 0.6 * (1 - b["snuffer"][i]) + 0.15 * (seat in accusers(v, i))
            return x + (0.25 * rng.random() if level == "hard" else 0.6 * rng.random())
        return best(can, worth, rng)
    b = beliefs(v, seat, level, rng)
    if role == "purser":
        read = {a["t"] for a in me["notes"]}
        fresh = [i for i in can if i not in read] or can
        return best(fresh, lambda i: b["snuffer"][i] * (1 - b["snuffer"][i]) + 0.3 * b["snuffer"][i] + 0.02 * rng.random(), rng)
    if role == "lamplighter":
        return best(can, lambda i: 2 * b["purser"][i] + 0.5 * (1 - b["snuffer"][i]) + 0.25 * (i == seat) + (0.15 if level == "hard" else 0.6) * rng.random(), rng)
    return best(can, lambda i: b["snuffer"][i], rng)


def wrong(v, seat, m) -> bool:
    """For a snuffer, who knows: is this reading made up? (Soot on somebody else could be the stowaway's, but probably isn't.)"""
    return m["soot"] != (m["t"] == seat or m["t"] in v["me"]["partners"])


# ---- by day ----
def speak(v, seat, level, rng) -> List[Dict[str, Any]]:
    me = v["me"]
    role, day = me["role"], v["day"]
    others = [i for i in living(v) if i != seat]
    mine = [m for x in v["said"] if x["seat"] == seat for m in x["marks"]]
    today = [m for x in v["said"] if x["seat"] == seat and x["day"] == day for m in x["marks"]]
    says = talk.claims(v)
    claimed = says.get(seat)
    after = accusers(v, seat)
    danger = v["phase"] == "defence" or len(after) >= 2 or any(m["k"] == "found" and m["soot"] and m["t"] == seat for x in v["said"] if x["day"] == day for m in x["marks"])

    def accuse(t):
        """Point at t, with the best reason there is."""
        facts = [r["why"] for r in v["reasons"].get(str(t), [])]
        if level == "easy" and rng.random() < 0.6:
            facts = []
        used = {(m["t"], m["why"]) for m in mine if m["k"] == "accuse"}
        return {"k": "accuse", "t": t, "why": next((w for w in facts if (t, w) not in used), "")}

    def fresh(k, t):
        return not any(m["k"] == k and m.get("t") == t for m in today)

    # ---- the snuffers ----
    if role == "snuffer":
        b = outside(v, level, rng)
        prey = [i for i in others if i not in me["partners"]]
        fake = claimed == "purser"
        teller = next((x["seat"] for x in reversed(v["said"]) if x["day"] == day and v["alive"][x["seat"]] and x["seat"] in prey for m in x["marks"]
                       if m["k"] == "found" and m["soot"] and (m["t"] == seat or m["t"] in me["partners"])), None)
        rival = any(r == "purser" and i in me["partners"] for i, r in says.items())
        if teller is not None and not rival and claimed in (None, "purser") and rng.random() < {"easy": 0.1, "medium": 0.5, "hard": 0.75}[level] and fresh("found", teller):
            return ([] if fake else [{"k": "claim", "role": "purser"}]) + [{"k": "found", "t": teller, "soot": True}]
        if danger:
            if claimed is None:
                part = {"easy": 0.0, "medium": 0.12, "hard": 0.25}[level]
                as_what = "lamplighter" if v["mix"].get("lamplighter") and rng.random() < part and "lamplighter" not in says.values() else "passenger"
                out = [{"k": "claim", "role": as_what}]
            else:
                out = [{"k": "deny"}]
            back = [i for i in prey if i in after] or prey
            t = best(back, lambda i: b["snuffer"][i], rng)
            return out + ([accuse(t)] if fresh("accuse", t) and level != "easy" else [])
        if teller is not None and level != "easy" and fresh("accuse", teller):
            return [accuse(teller)]
        if level == "easy" and rng.random() < 0.5:
            return rng.choice([[], [{"k": "ask", "t": rng.choice(others)}], [accuse(rng.choice(prey))]])
        lost = [p for p in me["partners"] if v["alive"][p] and b["snuffer"][p] > 0.75 and len(accusers(v, p)) >= 2]
        if lost and level == "hard" and fresh("accuse", lost[0]) and rng.random() < 0.6:
            return [accuse(lost[0])]                                  # a lost friend is worth something at least
        t = best(prey, lambda i: b["snuffer"][i] + 0.12 * len(accusers(v, i)) + 0.05 * rng.random(), rng)
        if fresh("accuse", t):
            return [accuse(t)]
        calm = min(prey, key=lambda i: b["snuffer"][i])
        if level == "hard" and str(seat) not in v["vouch"] and rng.random() < 0.4 and calm != t:
            return [{"k": "vouch", "t": calm}]
        return [{"k": "ask", "t": rng.choice(prey)}] if rng.random() < 0.6 else [{"k": "trust", "t": calm}] if calm != t else []

    b = beliefs(v, seat, level, rng)
    # ---- the stowaway wants to be sent home, but not to be seen wanting it ----
    if role == "stowaway":
        t = best(others, lambda i: b["purser"][i] + (1 - b["snuffer"][i]) + 0.4 * rng.random(), rng)
        if danger:
            return [{"k": "claim", "role": "passenger"}] if claimed is None and rng.random() < 0.5 else [accuse(t)] if fresh("accuse", t) else []
        if claimed is None and day > 1 and rng.random() < {"easy": 0.05, "medium": 0.15, "hard": 0.25}[level] and "purser" not in says.values():
            return [{"k": "claim", "role": "purser"}, {"k": "found", "t": t, "soot": True}]
        r = rng.random()
        return [accuse(t)] if r < 0.55 and fresh("accuse", t) else [{"k": "ask", "t": t}] if r < 0.75 else []

    # ---- the passengers' side ----
    if role == "purser":
        told = {m["t"] for m in mine if m["k"] == "found"}
        news = [a for a in me["notes"] if a["t"] not in told]
        soot = [a for a in news if a["soot"] and v["alive"][a["t"]]]
        clean = [a for a in news if not a["soot"] and (v["alive"][a["t"]] or claimed)]
        show = soot and (level != "easy" or rng.random() < 0.6)
        if level != "easy" and not show and (danger or claimed or "purser" in says.values() or level == "hard" and len(clean) > 1 and day > 2):
            show = bool(news)
        if show or danger and claimed is None:
            return ([] if claimed == "purser" else [{"k": "claim", "role": "purser"}]) + [{"k": "found", "t": a["t"], "soot": a["soot"]} for a in (soot + clean)[:3]]
        sure = next((a["t"] for a in me["notes"] if a["soot"] and v["alive"][a["t"]]), None)
        if sure is not None and fresh("accuse", sure):
            return [accuse(sure)]
    if danger:
        if claimed is None:
            return [{"k": "claim", "role": role}] + ([{"k": "tended", "t": me["notes"][-1]["t"]}] if role == "lamplighter" and me["notes"] else [])
        t = best(others, lambda i: b["snuffer"][i], rng)
        return [{"k": "deny"}] + ([accuse(t)] if fresh("accuse", t) else [])
    if level == "easy" and rng.random() < 0.45:
        t = rng.choice(others)
        return rng.choice([[], [{"k": "ask", "t": t}], [accuse(t)], [{"k": "trust", "t": t}]])
    fair = v["mix"]["snuffer"] / (v["n"] - 1)
    t = best(others, lambda i: b["snuffer"][i] - 0.8 * b["stowaway"][i], rng)
    calm = min(others, key=lambda i: b["snuffer"][i] + 0.01 * rng.random())
    if not any(m["k"] == "accuse" for m in today) and (b["snuffer"][t] > fair * 1.15 or rng.random() < 0.35):
        return [accuse(t)]
    if level != "easy" and str(seat) not in v["vouch"] and b["snuffer"][calm] < 0.05 and rng.random() < 0.5:
        return [{"k": "vouch", "t": calm}]
    r = rng.random()
    if r < 0.45:
        quiet = [i for i in others if not any(x["seat"] == i and x["marks"] for x in v["said"] if x["day"] == day)] or [t]
        return [{"k": "ask", "t": rng.choice(quiet)}]
    if r < 0.75 and calm != t and fresh("trust", calm):
        return [{"k": "trust", "t": calm}]
    return [accuse(t)] if fresh("accuse", t) else []


def vote(v, seat, level, rng) -> Optional[int]:
    me, can = v["me"], v["me"]["targets"]
    if not can:
        return None
    role, alive = me["role"], living(v)
    crowd = {i: len(accusers(v, i) - {seat}) for i in can}
    if level == "easy" and rng.random() < 0.3:
        return rng.choice(can)
    if role == "snuffer":
        b = outside(v, level, rng)
        prey = [i for i in can if i not in me["partners"]]
        pals = [i for i in can if i in me["partners"]]
        close = len(alive) - 1 <= 2 * (1 + sum(v["alive"][p] for p in me["partners"])) + 1
        if pals and not close and level != "easy" and crowd[pals[0]] >= (len(alive) - 1) / 2 and rng.random() < 0.75:
            return pals[0]
        if not prey:
            return None
        return best(prey, lambda i: crowd[i] * 0.3 + b["snuffer"][i] + 0.05 * rng.random(), rng)
    b = beliefs(v, seat, level, rng)
    if role == "stowaway":
        return None if rng.random() < 0.3 else best(can, lambda i: rng.random() - 0.3 * crowd[i], rng)
    bond = v["vouch"].get(str(seat))
    t = best(can, lambda i: b["snuffer"][i] - 0.8 * b["stowaway"][i] + 0.05 * crowd[i] - 0.15 * (bond == i), rng)
    left = sum(b["snuffer"][i] for i in alive if i != seat) / max(1, len(alive) - 1)
    if level != "easy" and b["snuffer"][t] < left * 1.05 and not v["ballot"] and v["day"] == 1:
        return None
    return t
