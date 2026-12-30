"""Which deck type somebody means: aliases, misspellings and what a microphone makes of a name. Hybrids are
decks of their own, and a name that is also part of other decks' names is asked about, not guessed."""

from __future__ import annotations

import difflib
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


def variants(name: str, names: list) -> list:
    """The other decks whose name contains this one as whole words: "White Forest Azamina" for "White Forest"."""
    part = f" {' '.join(words(name))} "
    return sorted((n for n in names if n != name and part in f" {' '.join(words(n))} "), key=lambda n: (len(n), n))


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
