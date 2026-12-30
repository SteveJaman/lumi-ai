"""Which deck type somebody means: aliases, misspellings and what a microphone makes of a name. Hybrids are
decks of their own, and a name that is also part of other decks' names is asked about, not guessed."""

from __future__ import annotations

import difflib
from functools import lru_cache
import re

from .guides import name_key

# What people say or speech to text writes. Used only when the deck it points to is in the list.
ALIASES = {"malice": "Maliss", "mallis": "Maliss", "malis": "Maliss", "melis": "Maliss", "artmagic": "Artmage",
           "snakeeyes": "Snake-Eye", "tear": "Tearlaments", "tears": "Tearlaments", "yummi": "Yummy",
           "kashtera": "Kashtira", "fiendsmiths": "Fiendsmith"}
_WORD = re.compile(r"[a-z0-9]+(?:['-][a-z0-9]+)*")
_FILLER = frozenset((
    "a an and about against any are at beat beating best board can card cards choke chokepoint chokepoints combo "
    "combos community counter counters countering deck decks do does duel explain for from give gi guide hand have "
    "help how i in interrupt is it its line lines list lumi lux master me my need of oh on one open opener "
    "original or other page play playing please point points saved sheet should show spreadsheet starter stop "
    "stopping tell that the their them there they this to trap traps vs we what where which with works yu yugioh "
    "you your").split())
_indexed: tuple = (None, None)


def words(text: str) -> list:
    return _WORD.findall(str(text or "").casefold())


def _index(names: list) -> tuple:
    """(by joined letters, by set of words), built once per list."""
    global _indexed
    if _indexed[0] is not names:
        keys = {name_key(n): n for n in names}
        bags = {frozenset(words(n)): n for n in names if len(words(n)) > 1}
        _indexed = (names, (keys, bags))
    return _indexed[1]


@lru_cache(maxsize=4096)
def _spaced(name: str) -> str:
    return f" {' '.join(words(name))} "


def variants(name: str, names: list) -> list:
    """The other decks whose name contains this one as whole words: "White Forest Azamina" for "White Forest"."""
    part = _spaced(name)
    return sorted((n for n in names if n != name and part in _spaced(n)), key=lambda n: (len(n), n))


def named(text: str, names: list) -> str:
    """The deck whose whole name is in the text, as written, spaced differently, reordered or aliased; else ""."""
    said = words(text)
    keys, bags = _index(names)
    for size in range(min(len(said), 5), 0, -1):            # the longest name wins: hybrids first
        for at in range(len(said) - size + 1):
            run = said[at:at + size]
            key = name_key("".join(run))
            if key in keys:
                return keys[key]
            alias = ALIASES.get(key)
            if alias and name_key(alias) in keys:
                return keys[name_key(alias)]
            if size > 1 and frozenset(run) in bags:
                return bags[frozenset(run)]
    return ""


def close(text: str, names: list) -> list:
    """Decks spelled nearly like the words that aren't ordinary question words, best first."""
    said = [w for w in words(text) if w not in _FILLER]
    keys, _ = _index(names)
    found: dict = {}
    for size in range(min(len(said), 4), 0, -1):
        for at in range(len(said) - size + 1):
            key = name_key("".join(said[at:at + size]))
            if len(key) < 4:
                continue
            for near in difflib.get_close_matches(key, keys.keys(), 3, 0.78):
                ratio = difflib.SequenceMatcher(None, key, near).ratio()
                found[keys[near]] = max(ratio, found.get(keys[near], 0))
    best = max(found.values(), default=0)
    return sorted((n for n in found if found[n] >= best - 0.03), key=lambda n: (-found[n], len(n)))[:4]


MATCHES = ("exact", "alias", "prefix", "word", "contains", "fuzzy")


@lru_cache(maxsize=4096)
def _shape(name: str) -> tuple:
    """What a deck name is matched on, worked out once: its key, the keys of its words, the aliases meaning it."""
    own = name_key(name)
    return own, tuple(name_key(p) for p in words(name)), tuple(a for a, t in ALIASES.items() if name_key(t) == own)


def _rank(key: str, typed: tuple, name: str, matcher: difflib.SequenceMatcher) -> tuple:
    """(place in MATCHES, closeness) of one name for what has been typed, or ()."""
    own, parts, spoken = _shape(name)
    if own == key:
        return 0, 1.0
    if key in spoken:
        return 1, 1.0
    if own.startswith(key):
        return 2, 1.0
    if len(key) >= 3 and any(alias.startswith(key) for alias in spoken):
        return 1, 1.0
    if typed and all(any(p.startswith(w) for p in parts) for w in typed):
        return 3, 1.0
    if key in own:
        return 4, 1.0
    if len(key) < 3:
        return ()
    ratio = 0.0
    for other in (own, own[:len(key)], *parts):
        if 2 * min(len(key), len(other)) < 0.75 * (len(key) + len(other)):       # too unlike in length to match
            continue
        matcher.set_seq1(other)
        if matcher.real_quick_ratio() >= 0.75 and matcher.quick_ratio() >= 0.75:     # cheap upper bounds first
            ratio = max(ratio, matcher.ratio())
    return (5, ratio) if ratio >= 0.75 else ()


def suggest(text: str, names: list, limit: int = 10) -> list:
    """[(name, how it matched)] for a half-typed or misspelled deck name, best first. Variants stay separate."""
    key, typed = name_key(text), tuple(name_key(w) for w in words(text))
    if not key:
        return []
    matcher = difflib.SequenceMatcher(None, b=key)        # what was typed is indexed once, not once per name
    ranked = [(rank[0], -rank[1], len(name), name) for name in names if (rank := _rank(key, typed, name, matcher))]
    return [(row[3], MATCHES[row[0]]) for row in sorted(ranked)[:limit]]


def resolve(text: str, names: list, current: str = "", nearly: bool = True) -> tuple:
    """(deck, []) when it is clear, ("", choices) to ask about, ("", []) when no deck is meant.
    nearly=False: only a name said as it is, not one merely spelled like a word here."""
    hit = named(text, names)
    if not hit:
        near = close(text, names) if nearly else []
        if len(near) != 1:
            return "", near
        hit = near[0]
    others = variants(hit, names) if hit != current else []
    return ("", [hit, *others[:3]]) if others else (hit, [])
