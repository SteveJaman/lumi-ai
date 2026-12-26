"""How a clue and a word belong together, worked out from the hand-written associations in _word_agents_words.py. Used by the
computer players of Word Agents and by the check of what may be a clue."""

from __future__ import annotations

import difflib
import math
import re
from functools import lru_cache
from typing import Dict, List

from modules.gameroom.games._word_agents_words import WORDS

ODD = {"feet": "foot", "teeth": "tooth", "geese": "goose", "mice": "mouse", "men": "man", "women": "woman", "children": "child", "people": "person",
       "leaves": "leaf", "knives": "knife", "wolves": "wolf", "calves": "calf", "shelves": "shelf", "scarves": "scarf", "loaves": "loaf", "wives": "wife",
       "lives": "life", "halves": "half", "dice": "die", "oxen": "ox", "flew": "fly", "flown": "fly", "flight": "fly", "frozen": "freeze", "froze": "freeze",
       "swam": "swim", "swum": "swim", "sang": "sing", "sung": "sing", "drank": "drink", "drunk": "drink", "ate": "eat", "eaten": "eat", "wrote": "write",
       "written": "write", "drew": "draw", "drawn": "draw", "drove": "drive", "driven": "drive", "rode": "ride", "ridden": "ride", "rang": "ring", "rung": "ring",
       "fell": "fall", "fallen": "fall", "sprang": "spring", "sprung": "spring", "shot": "shoot", "sewn": "sew", "slept": "sleep", "thought": "think",
       "bought": "buy", "caught": "catch", "taught": "teach", "built": "build", "threw": "throw", "thrown": "throw", "grey": "gray", "colour": "color",
       "theatre": "theater", "centre": "center", "armour": "armor", "tyre": "tire", "jewellery": "jewelry", "harbour": "harbor", "doughnut": "donut"}


@lru_cache(8192)
def stem(word: str) -> str:
    """The word without its endings: dances, dancing, dancer -> danc."""
    w = ODD.get(word, word)
    if len(w) > 4 and w.endswith("ies"):
        w = w[:-3] + "y"
    elif len(w) > 4 and re.search(r"(?:s|x|z|ch|sh)es$", w):
        w = w[:-2]
    elif len(w) > 3 and w.endswith("s") and not w.endswith(("ss", "us", "is")):
        w = w[:-1]
    w = ODD.get(w, w)
    for end in ("ing", "ed", "er", "est", "ly"):
        base = w[:-len(end)]
        if w.endswith(end) and len(base) >= 3 and re.search(r"[aeiouy]", base):
            w = base[:-1] if base[-1] == base[-2] and base[-1] not in "ls" else base
            break
    if len(w) > 3 and w.endswith("e"):
        w = w[:-1]
    return w[:-1] + "i" if len(w) > 3 and w.endswith("y") else w


def clash(clue: str, words: List[str]) -> str:
    """The word on the board this clue is too close to, or ""."""
    return next((w for w in words if clue in w or w in clue or stem(clue) == stem(w)), "")


def _place(i: int) -> float:
    return 1.0 if i < 4 else 0.85 if i < 8 else 0.65          # what comes to mind first counts most


LINKS: Dict[str, Dict[str, float]] = {}                       # stem of an idea -> {word: how strongly}
for _w, _tags in WORDS.items():
    for _i, _t in enumerate(_tags):
        LINKS.setdefault(stem(_t), {}).setdefault(_w, _place(_i))
_RARE = {t: math.log(1 + len(WORDS) / len(ws)) for t, ws in LINKS.items()}
_BY_STEM = {stem(w): w for w in WORDS}
SPELLED = {}                                                  # stem -> the clue word as it's written
for _tags in WORDS.values():
    for _t in _tags:
        SPELLED.setdefault(stem(_t), _t)


@lru_cache(2048)
def _ideas(word: str) -> Dict[str, float]:
    """A board word as a bundle of ideas, of length 1."""
    v = {stem(t): _place(i) * _RARE[stem(t)] for i, t in enumerate(WORDS.get(word, ()))}
    size = math.sqrt(sum(x * x for x in v.values())) or 1.0
    return {k: x / size for k, x in v.items()}


@lru_cache(4096)
def _clue_ideas(key: str) -> Dict[str, float]:
    if key in _BY_STEM:
        return _ideas(_BY_STEM[key])
    v: Dict[str, float] = {}
    for w, much in LINKS.get(key, {}).items():
        for t, x in _ideas(w).items():
            v[t] = v.get(t, 0.0) + x * much
    size = math.sqrt(sum(x * x for x in v.values())) or 1.0
    return {k: x / size for k, x in v.items()}


@lru_cache(4096)
def known(clue: str) -> str:
    """The idea a clue stands for, by its stem; a word nobody wrote down here goes by the nearest spelling. "" when there's none."""
    k = stem(clue.lower())
    if k in LINKS or k in _BY_STEM:
        return k
    every = list(LINKS) + [x for x in _BY_STEM if x not in LINKS]
    near = [x for x in every if len(x) >= 4 and (k.startswith(x) or x.startswith(k)) and min(len(k), len(x)) >= 0.6 * max(len(k), len(x))]
    if len(k) >= 4 and near:
        return max(near, key=len)
    return next(iter(difflib.get_close_matches(k, every, 1, 0.84)), "") if len(k) >= 4 else ""


def score(clue: str, word: str) -> float:
    """0 (nothing in common) to about 1.5 (the first thing you'd think of)."""
    k = known(clue)
    if not k:
        return 0.0
    direct = LINKS.get(k, {}).get(word, 0.0)
    if k in _BY_STEM:
        direct = max(direct, LINKS.get(stem(word), {}).get(_BY_STEM[k], 0.0))
    ideas = _clue_ideas(k)
    return direct + 0.6 * sum(x * ideas.get(t, 0.0) for t, x in _ideas(word).items())
