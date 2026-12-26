"""The seven kinds of lock on the wonder box, for defusal.py: what the operator sees, what the rule book says, and the words for both.

The rule book is made new for every match, so knowing last week's book doesn't help. For each kind there is
    book(rng)            its page, as data          make(rng, page)     a lock, as data
    solve(page, seen)    the one right setting      page_lines(kind, page)   the page in plain sentences
and the sentences the computer players use, with the parsers that read them (and what people and the sisters write).
"""

from __future__ import annotations

import re
from typing import Any, Dict, List, Optional

SYMBOLS = ("moon", "star", "leaf", "fish", "crown", "feather", "cup", "heart")
METALS = ("brass", "copper", "silver")
COLOURS = ("red", "blue", "green", "yellow", "white", "purple", "orange")
ANIMALS = ("fox", "owl", "bear", "rabbit", "cat", "goose")
LAMPS = ("sun", "moon", "star", "cloud")
LEVERS = ("left", "middle", "right")
PATTERNS = ("dots", "stripes", "waves", "rings", "checks")
STEPS = {"up": (-1, 0), "down": (1, 0), "left": (0, -1), "right": (0, 1), "stay": (0, 0)}
HEADS = ("round", "square", "diamond", "clover")
KINDS = ("dials", "ribbons", "pictures", "levers", "wheel", "garden", "keys")
NAMES = {"dials": "Flower dials", "ribbons": "Ribbon row", "pictures": "Picture box", "levers": "Lamp levers", "wheel": "Number wheel", "garden": "Snail garden", "keys": "Key ring"}
NEEDS = {"dials": "the metal and the sign of each of the three dials, from left to right", "ribbons": "the colours of the four ribbons and which ones are spotted",
         "pictures": "the animal and the number of stars in each picture, one after the other", "levers": "which lamps are lit: sun, moon, star, cloud",
         "wheel": "the metal, the sign in the middle and how many bells hang on it", "garden": "the pattern of the stone the snail is on",
         "keys": "the sign on the tag, and for each key the metal, the head and the teeth"}
SETS = {"dials": "three numbers from 1 to 6, left to right", "ribbons": "the four colours in the order to pull them", "pictures": "NEXT for the next picture, or after the third one a number",
        "levers": "up or down for left, middle and right", "wheel": "a number from 1 to 8", "garden": "up, down, left, right or stay", "keys": "the number of one key, 1 to 5"}

_NUM = {w: i for i, w in enumerate("no one two three four five six seven eight nine ten".split())}
_NUM.update({"zero": 0, "none": 0, "first": 1, "second": 2, "third": 3, "fourth": 4, "fifth": 5})
_N = r"(\d{1,2}|" + "|".join(_NUM) + r")"


def number(word: str) -> int:
    return int(word) if word.isdigit() else _NUM[word]


def numbers(text: str) -> List[int]:
    return [number(x) for x in re.findall(rf"\b{_N}\b", text)]


def any_of(words) -> str:
    return "(" + "|".join(sorted(words, key=len, reverse=True)) + ")"


# ---- the pages ----
def book(rng) -> Dict[str, Any]:
    def shuffled(xs):
        return rng.sample(list(xs), len(xs))
    dial = shuffled([1, 2, 3, 4, 5, 6, rng.randint(1, 6), rng.randint(1, 6)])
    wheel = shuffled(range(1, 9))
    one, two = rng.sample(["reverse", "first", "last"], 2)
    levers = []
    for _ in LEVERS:
        a, b = rng.sample(LAMPS, 2)
        levers.append([rng.choice(["and", "or", "one"]), a, rng.random() < 0.6, b, rng.random() < 0.6])
    drops = [["metal", m] for m in METALS] + [["head", h] for h in HEADS] + [["teeth", 5]]
    return {"dials": {"signs": dict(zip(SYMBOLS, dial)), "metals": dict(zip(METALS, shuffled(["as", "more", "seven"])))},
            "ribbons": {"order": shuffled(COLOURS), "spots": [rng.choice(["order", "reverse"]), one, two]},
            "pictures": dict(zip(ANIMALS, shuffled(["1", "2", "3", "1+2", "most", "fewest"]))),
            "levers": levers,
            "wheel": {"signs": dict(zip(SYMBOLS, wheel)), "metals": dict(zip(METALS, shuffled(["add", "less", "none"])))},
            "garden": dict(zip(PATTERNS, shuffled(STEPS))),
            "keys": {s: [d, rng.choice(["most", "fewest", "first", "last"])] for s, d in zip(SYMBOLS, shuffled(drops))}}


def make(kind: str, page: Any, rng) -> Dict[str, Any]:
    if kind == "dials":
        return {"dials": [[rng.choice(METALS), s] for s in rng.sample(SYMBOLS, 3)]}
    if kind == "ribbons":
        spots = rng.choice([0, 1, 1, 2, 2])
        return {"ribbons": [[c, i < spots] for i, c in enumerate(rng.sample(COLOURS, 4))][::rng.choice([1, -1])]}
    if kind == "pictures":
        return {"scenes": [[a, rng.randint(1, 5)] for a in rng.sample(ANIMALS, 3)], "at": 0}
    if kind == "levers":
        return {"lamps": {x: rng.random() < 0.5 for x in LAMPS}}
    if kind == "wheel":
        return {"metal": rng.choice(METALS), "sign": rng.choice(SYMBOLS), "bells": rng.randint(1, 3), "numbers": rng.sample(range(1, 9), 8)}
    if kind == "garden":
        by = {v: k for k, v in page.items()}
        while True:                                          # a walk that never crosses itself, then the stones are chosen to fit it
            at = [rng.randrange(4), rng.randrange(4)]
            path, steps = [tuple(at)], []
            for _ in range(rng.randint(3, 6)):
                ways = [(n, (at[0] + d[0], at[1] + d[1])) for n, d in STEPS.items() if n != "stay"]
                ways = [w for w in ways if 0 <= w[1][0] < 4 and 0 <= w[1][1] < 4 and w[1] not in path]
                if not ways:
                    break
                n, at = rng.choice(ways)
                path.append(at)
                steps.append(n)
            if len(steps) >= 3 and len(set(steps)) > 1:
                break
        grid = [[rng.choice(PATTERNS) for _ in range(4)] for _ in range(4)]
        for (r, c), n in zip(path, steps + ["stay"]):
            grid[r][c] = by[n]
        return {"grid": grid, "snail": list(path[0]), "steps": 0}
    while True:
        tag = rng.choice(SYMBOLS)
        keys = [[rng.choice(METALS), rng.choice(HEADS), t] for t in rng.sample(range(1, 9), 5)]
        kept = [k for k in keys if not dropped(page[tag][0], k)]
        if 2 <= len(kept) <= 4:
            return {"tag": tag, "keys": keys}


def dropped(rule: List[Any], key: List[Any]) -> bool:
    what, x = rule
    return key[0] == x if what == "metal" else key[1] == x if what == "head" else key[2] > x


def solve(kind: str, page: Any, seen: Dict[str, Any]) -> Any:
    """The one right setting. For the garden: the next step."""
    if kind == "dials":
        out = []
        for metal, sign in seen["dials"]:
            n, how = page["signs"][sign], page["metals"][metal]
            out.append(n if how == "as" else n % 6 + 1 if how == "more" else 7 - n)
        return out
    if kind == "ribbons":
        plain = sorted((c for c, s in seen["ribbons"] if not s), key=page["order"].index)
        spotted = sorted((c for c, s in seen["ribbons"] if s), key=page["order"].index)
        how = page["spots"][len(spotted)]
        both = sorted(plain + spotted, key=page["order"].index)
        return {"order": both, "reverse": both[::-1], "first": spotted + plain, "last": plain + spotted}[how]
    if kind == "pictures":
        stars = [s[1] for s in seen["scenes"]]
        how = page[seen["scenes"][2][0]]
        return {"1": stars[0], "2": stars[1], "3": stars[2], "1+2": stars[0] + stars[1], "most": max(stars), "fewest": min(stars)}[how]
    if kind == "levers":
        out = []
        for how, a, lit_a, b, lit_b in page:
            x, y = seen["lamps"][a] == lit_a, seen["lamps"][b] == lit_b
            out.append("up" if (x and y if how == "and" else x or y if how == "or" else x != y) else "down")
        return out
    if kind == "wheel":
        how = page["metals"][seen["metal"]]
        return (page["signs"][seen["sign"]] - 1 + {"add": seen["bells"], "less": -seen["bells"], "none": 0}[how]) % 8 + 1
    if kind == "garden":
        return page[seen["grid"][seen["snail"][0]][seen["snail"][1]] if "grid" in seen else seen["pattern"]]
    drop, pick = page[seen["tag"]]
    return pick_key(drop, pick, seen["keys"])


def pick_key(drop: Optional[List[Any]], pick: str, keys: List[List[Any]]) -> int:
    left = [i for i, k in enumerate(keys) if not (drop and dropped(drop, k))] or list(range(len(keys)))
    return 1 + {"most": max(left, key=lambda i: keys[i][2]), "fewest": min(left, key=lambda i: keys[i][2]), "first": left[0], "last": left[-1]}[pick]


# ---- the pages in words ----
_WAYS = {"order": "pull them in the book's order", "reverse": "pull them in the book's order backwards", "first": "pull the spotted ones first, then the plain ones, each in the book's order",
         "last": "pull the plain ones first, then the spotted ones, each in the book's order"}
_ASK = {"1": "the stars of picture 1", "2": "the stars of picture 2", "3": "the stars of picture 3", "1+2": "the stars of pictures 1 and 2 added up",
        "most": "the largest number of stars in any of the three", "fewest": "the smallest number of stars in any of the three"}
_STEP = {"up": "go up", "down": "go down", "left": "go left", "right": "go right", "stay": "stay, this is the place"}


def drop_words(d: List[Any]) -> str:
    return f"the {d[1]} keys" if d[0] == "metal" else f"the keys with a {d[1]} head" if d[0] == "head" else f"the keys with more than {d[1]} teeth"


def pick_words(p: str) -> str:
    return {"most": "the one with the most teeth", "fewest": "the one with the fewest teeth", "first": "the first from the left", "last": "the last one on the right"}[p]


def lever_words(rule: List[Any]) -> str:
    how, a, la, b, lb = rule
    x, y = f"the {a} is {'lit' if la else 'dark'}", f"the {b} is {'lit' if lb else 'dark'}"
    return f"up if {x} and {y}" if how == "and" else f"up if {x} or {y} (or both)" if how == "or" else f"up if exactly one of these is true: {x}; {y}"


def page_lines(kind: str, page: Any) -> List[str]:
    if kind == "dials":
        return ["Each dial shows a sign and is made of a metal. Look up the sign: " + ", ".join(f"{s} {n}" for s, n in page["signs"].items()) + ".",
                *(f"A {m} dial: " + {"as": "set the number as it stands.", "more": "set one more (after 6 comes 1).", "seven": "set 7 minus the number."}[h] for m, h in page["metals"].items())]
    if kind == "ribbons":
        return ["The book's order of colours: " + ", ".join(page["order"]) + ". Leave out the ones that aren't there.",
                *(f"{w}: {_WAYS[h]}." for w, h in zip(("No spotted ribbon", "One spotted ribbon", "Two spotted ribbons"), page["spots"]))]
    if kind == "pictures":
        return ["Three pictures come one after the other and don't come back, so note the animal and the stars of each. The animal in picture 3 says which number to enter.",
                *(f"{a.capitalize()}: {_ASK[q]}." for a, q in page.items())]
    if kind == "levers":
        return ["Four lamps are lit or dark. They decide where each lever goes. If its line isn't true, the lever goes down.", *(f"{w.capitalize()} lever: {lever_words(r)}." for w, r in zip(LEVERS, page))]
    if kind == "wheel":
        return ["Look up the sign in the middle: " + ", ".join(f"{s} {n}" for s, n in page["signs"].items()) + ". Let go of the wheel at that number, changed by its metal:",
                *(f"A {m} wheel: " + {"add": "add the number of bells (after 8 comes 1).", "less": "take away the number of bells (before 1 comes 8).", "none": "ignore the bells."}[h]
                  for m, h in page["metals"].items())]
    if kind == "garden":
        return ["The stone under the snail says where it wants to go next.", *(f"{p.capitalize()}: {_STEP[d]}." for p, d in page.items())]
    return ["The sign on the tag says which keys to put aside, and which of the others to take.", *(f"{s.capitalize()}: put aside {drop_words(d)}, then take {pick_words(p)}." for s, (d, p) in page.items())]


def brief_page(kind: str, page: Any) -> str:
    """The page for a sister, with the small sums already looked up: a table instead of two steps."""
    if kind in ("dials", "wheel"):
        rows = []
        for s in SYMBOLS:
            if kind == "dials":
                rows.append(f"{s}: " + ", ".join(f"{m} {solve(kind, page, {'dials': [[m, s]]})[0]}" for m in METALS))
            else:
                rows.append(f"{s}: " + ", ".join(f"{m} " + ("/".join(str(solve(kind, page, {'metal': m, 'sign': s, 'bells': b})) for b in (1, 2, 3))) for m in METALS))
        return ("What to set for each sign and metal. " if kind == "dials" else "The number to let go at, for each sign and metal, with 1/2/3 bells. ") + "; ".join(rows) + "."
    return " ".join(page_lines(kind, page))


# ---- the operator's words ----
def describe(kind: str, seen: Dict[str, Any]) -> str:
    n = NAMES[kind]
    if kind == "dials":
        return f"{n}: " + ", ".join(f"{m} {s}" for m, s in seen["dials"]) + "."
    if kind == "ribbons":
        return f"{n}: " + ", ".join(f"{'spotted' if s else 'plain'} {c}" for c, s in seen["ribbons"]) + "."
    if kind == "pictures":
        a, k = seen["now"]
        return f"{n}, picture {seen['at'] + 1}: {'an' if a[0] in 'aeiou' else 'a'} {a} with {k} star{'' if k == 1 else 's'}."
    if kind == "levers":
        return f"{n}: " + ", ".join(f"{x} {'lit' if on else 'dark'}" for x, on in seen["lamps"].items()) + "."
    if kind == "wheel":
        return f"{n}: a {seen['metal']} wheel with a {seen['sign']} and {seen['bells']} bell{'' if seen['bells'] == 1 else 's'}."
    if kind == "garden":
        return f"{n}: the snail is on {seen['grid'][seen['snail'][0]][seen['snail'][1]]}."
    return f"{n}: the tag shows a {seen['tag']}. " + "; ".join(f"key {i + 1} {m}, {h}, {t} teeth" for i, (m, h, t) in enumerate(seen["keys"])) + "."


_TOPIC = (("dials", r"\bflower|\bdials?\b"), ("ribbons", r"\bribbons?\b"), ("pictures", r"\bpicture box\b|\bpictures?\b|\bscenes?\b"), ("levers", r"\blevers?\b|\blamps?\b"),
          ("wheel", r"\bwheel\b|\bbells?\b"), ("garden", r"\bsnail|\bgarden\b|\bstones?\b"), ("keys", r"\bkeys?\b|\btag\b"))


def topic(text: str) -> Optional[str]:
    """Which lock is meant: its name, else a word only that lock has, else None."""
    low = text.lower()
    named = [(low.find(n.lower()), k) for k, n in NAMES.items() if n.lower() in low]
    if named:
        return min(named)[1]
    hits = [(m.start(), k) for k, rx in _TOPIC if (m := re.search(rx, low))]
    if hits:
        return min(hits)[1]
    if re.search(rf"\b(?:{'|'.join(ANIMALS)})\b", low):
        return "pictures"
    if re.search(r"\bspotted\b", low):
        return "ribbons"
    if len(re.findall(any_of(METALS), low)) >= 2:
        return "dials"
    return "garden" if re.search(r"\b(?:stripes|waves|rings|checks)\b", low) else None


def _parts(text: str) -> List[str]:
    return [x for x in re.split(r"[,;.:/]|\band\b|\bthen\b", text.lower()) if x.strip()]


def understand(kind: str, text: str) -> Optional[Dict[str, Any]]:
    """What the operator's words say about this lock, or None when something is missing. Pictures: {number: [animal, stars]}."""
    low = text.lower().replace(NAMES[kind].lower(), " ")
    if kind == "dials":
        m, s = re.findall(rf"\b{any_of(METALS)}\b", low), re.findall(rf"\b{any_of(SYMBOLS)}s?\b", low)
        return {"dials": [list(x) for x in zip(m[-3:], s[-3:])]} if len(m) >= 3 and len(s) >= 3 else None
    if kind == "ribbons":
        out: Dict[str, bool] = {}
        for part in _parts(low):
            cs = re.findall(rf"\b{any_of(COLOURS)}\b", part)
            spots = bool(re.search(r"spot|dotted", part)) and not re.search(r"\b(?:no|not|without|un)\W*spot", part)
            for i, c in enumerate(cs):
                if len(cs) == 1:
                    out[c] = spots
                else:
                    out[c] = bool(re.search(rf"(?:spotted|dotted) {c}\b", part))
        return {"ribbons": [[c, s] for c, s in out.items()]} if len(out) == 4 and sum(out.values()) <= 2 else None
    if kind == "pictures":
        got = {}
        chunks = re.split(r"\b(?:picture|scene)\b", low)
        for i, chunk in enumerate(chunks):
            a, k = re.search(rf"\b{any_of(ANIMALS)}\b", chunk), re.search(rf"\b{_N}\W+(?:\w+\W+)?stars?\b", chunk)
            if a and k:
                n = re.match(rf"\W*(?:number )?{_N}\b", chunk) if i else None
                before = re.search(rf"\b{_N}\W*$", chunks[i - 1]) if i else None
                which = number(n.group(1)) if n else number(before.group(1)) if before else 0
                got[which if 1 <= which <= 3 else 0] = [a.group(1), number(k.group(1))]
        return got or None
    if kind == "levers":
        lamps: Dict[str, bool] = {}
        wait: List[str] = []
        state = None
        for w in re.findall(r"\b(?:sun|moon|star|cloud|lit|on|glowing|dark|off|out|unlit|only|rest|others?|all)\b", low):
            if w in LAMPS:
                wait.append(w)
            elif w in ("only", "rest", "other", "others", "all"):
                wait.append(w)
            else:
                state = w in ("lit", "on", "glowing")
                if wait:
                    only = "only" in wait
                    for x in wait:
                        if x in LAMPS:
                            lamps[x] = state
                    if only:
                        lamps.update({x: not state for x in LAMPS if x not in wait})
                    elif {"rest", "other", "others", "all"} & set(wait):
                        lamps.update({x: state for x in LAMPS if x not in lamps})
                    wait = []
        if state is not None:                                # "lit: sun, moon"
            lamps.update({x: state for x in wait if x in LAMPS and x not in lamps})
        return {"lamps": lamps} if len(lamps) == 4 else None
    if kind == "wheel":
        m, s = re.search(rf"\b{any_of(METALS)}\b", low), re.search(rf"\b{any_of(SYMBOLS)}\b", low)
        b = re.search(rf"\b(?:{_N}|a|an) (?:little |small )?bells?\b", low)
        n = None if not b else number(b.group(1)) if b.group(1) else 1
        return {"metal": m.group(1), "sign": s.group(1), "bells": n} if m and s and n in (0, 1, 2, 3) else None
    if kind == "garden":
        p = re.findall(rf"\b(dot|stripe|wave|ring|check)(?:s|d|y|ed)?\b", low)
        return {"pattern": p[-1] + "s"} if p else None
    tag = re.search(rf"\btag\W+(?:\w+\W+){{0,3}}?{any_of(SYMBOLS)}\b", low) or re.search(rf"\b{any_of(SYMBOLS)} (?:on the |on its )?tag\b", low)
    m, h = re.findall(rf"\b{any_of(METALS)}\b", low), re.findall(rf"\b{any_of(HEADS)}\b", low)
    t = re.findall(rf"\b{_N} (?:teeth|tooth)\b", low)
    if not tag:
        return None
    full = len(m) == len(h) == len(t) == 5
    return {"tag": tag.group(1), "keys": [[a, b, number(c)] for a, b, c in zip(m, h, t)] if full else None}


# ---- the guides' words ----
def tell_answer(kind: str, answer: Any) -> str:
    n = NAMES[kind]
    if kind == "dials":
        return f"{n}: set {', '.join(map(str, answer))}."
    if kind == "ribbons":
        return f"{n}: pull {', '.join(answer)}."
    if kind == "pictures":
        return f"{n}: enter {answer}."
    if kind == "levers":
        return f"{n}: " + ", ".join(f"{w} {x}" for w, x in zip(LEVERS, answer)) + "."
    if kind == "wheel":
        return f"{n}: let go at {answer}."
    if kind == "garden":
        return f"{n}: " + ", ".join(f"{p} {d}" for p, d in answer.items()) + "."
    return f"{n}: take key {answer}."


def take_answer(kind: str, text: str, seen: Dict[str, Any]) -> Any:
    """The setting in somebody's words, or None. For the garden a dict of what the patterns mean, or a list of steps."""
    low = text.lower().replace(NAMES[kind].lower(), " ")
    if kind == "dials":
        n = [x for x in numbers(re.sub(r"\b(?:first|second|third|three (?:numbers|dials))\b", " ", low)) if 1 <= x <= 6]
        return n if len(n) == 3 else None
    if kind == "ribbons":
        there = [r[0] for r in seen["ribbons"]]
        got = list(dict.fromkeys(c for c in re.findall(rf"\b{any_of(COLOURS)}\b", low) if c in there))
        return got if len(got) == 4 else None
    if kind == "pictures":
        n = [x for x in numbers(re.sub(rf"\b(?:picture|pictures) {_N}\b", " ", low)) if 1 <= x <= 10]
        if len(n) == 1 and re.search(r"\b(?:enter|press|type|number|answer|set|is)\b|^\W*\w+\W*$", low):
            return n[0]
        if re.search(r"\bagain\b|\bback\b", low) and not re.search(r"\bnext\b", low):
            return "again"
        return "next" if re.search(r"\bnext\b|\bturn\b|\bgo on\b|\bnoted\b|\bgot it\b", low) else None
    if kind == "levers":
        by = {}
        for part in _parts(low):
            d = re.search(r"\b(up|down)\b", part)
            for w in re.findall(r"\b(left|middle|center|centre|right|all)\b", part):
                if d:
                    by.update({x: d.group(1) for x in LEVERS} if w == "all" else {"middle" if w.startswith("cent") else w: d.group(1)})
        if len(by) == 3:
            return [by[x] for x in LEVERS]
        d = re.findall(r"\b(up|down)\b", low)
        return d if len(d) == 3 and not by else None
    if kind == "wheel":
        n = [x for x in numbers(low) if 1 <= x <= 8]
        return n[0] if len(n) == 1 else None
    if kind == "garden":
        means, bare = {}, []
        for part in re.split(r"[,;.]|\bthen\b", low):
            ps = [p + "s" for p in re.findall(r"\b(dot|stripe|wave|ring|check)(?:s|d|y|ed)?\b", part)]
            ds = [{"stop": "stay", "here": "stay"}.get(d, d) for d in re.findall(r"\b(up|down|left|right|stay|stop)\b", part)]
            if ps and len(ds) == 1:
                means.update({p: ds[0] for p in ps})
            elif ps and len(ps) == len(ds):
                means.update(zip(ps, ds))
            elif not ps:
                bare += ds
        return means or (bare[:8] or None)
    m = re.search(rf"\bkey (?:number )?{_N}\b|\b(first|second|third|fourth|fifth) key\b|^\W*(?:\w+ )?{_N}\W*$", low)
    if m and not re.search(r"\baside\b|\bteeth\b|\bleave out\b", low):
        n = number(next(g for g in m.groups() if g))
        return n if 1 <= n <= 5 else None
    pick = re.search(r"\b(most|fewest|least|first|last)\b", low)
    if not pick:
        return None
    cut = re.search(r"\b(?:aside|leave out|without|drop|ignore|not|no|except)\b", low) and re.search(rf"\b(?:{any_of(METALS)}|{any_of(HEADS)}|more than {_N} teeth)", low)
    if cut:
        metal, head, teeth = cut.groups()
        drop = ["metal", metal] if metal else ["head", head] if head else ["teeth", number(teeth)]
    else:
        drop = None
    return pick_key(drop, {"least": "fewest"}.get(pick.group(1), pick.group(1)), seen["keys"])
