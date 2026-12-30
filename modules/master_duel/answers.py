"""Verified answers. The model only phrases them: a reply that drops or changes a fact is replaced by the
sentence built here from the saved guide. No model calls."""

from __future__ import annotations

import re
from dataclasses import dataclass

# Community advice is never called proven.
_PROVEN = re.compile(r"(?<!not )(?<!never )(?<!not been )(?<!never been )\b(validated|verified|guaranteed|proven|always works)\b", re.I)
# A section the model announced and then left empty ("Steps: [Steps omitted]").
_HOLLOW = re.compile(r"\b(steps?|details?|sequence) (are |were |have been )?(omitted|not (included|provided|listed))\b", re.I)


def plain(text: str) -> str:
    """A name as people write it: "Maliss <P> Dormouse" and "Maliss Dormouse" are the same card."""
    return " ".join(re.sub(r"<[^>]{0,3}>", " ", str(text)).casefold().replace('"', " ").split())


def say(text: str) -> str:
    text = re.sub(r"\s*\[([^\]]*)\]", r", \1,", str(text))       # square brackets are read as emotion tags
    return " ".join(re.sub(r"<[^>]{0,3}>", " ", text).split()).rstrip(",").replace(",;", ";")


def forms(name: str, deck: str = "") -> tuple:
    """The ways a reply may carry this card: in full, up to its "&" or ",", or without the deck's name."""
    full = plain(name)
    out = [full, re.split(r" & |, | - ", full)[0]]
    if deck:
        out.append(re.sub(rf"^{re.escape(plain(deck))} (?=\w)", "", full))
    return tuple(dict.fromkeys(f for f in out if len(f) >= 3))


@dataclass(frozen=True)
class Answer:
    kind: str               # facts, or notice (said word for word)
    fallback: str
    required: tuple = ()    # for each fact the reply must carry, the ways it may be written
    ordered: bool = False   # the same cards in another order is another line

    def ok(self, reply: str) -> bool:
        if self.kind == "notice":
            return False                        # nothing to check a rewording against
        said = plain(re.sub(r"\[[^\]]*\]", " ", reply or ""))
        if not said or _PROVEN.search(said) or _HOLLOW.search(reply):
            return False
        at = []
        for ways in self.required:
            found = [said.index(w) for w in ways if w in said]
            if not found:
                return False
            at.append(min(found))
        return not self.ordered or at == sorted(at)

    def choose(self, reply: str) -> str:
        return reply if self.ok(reply) else self.fallback


def notice(text: str) -> Answer:
    return Answer("notice", say(text))


def facts(text: str, cards, deck: str = "", ordered: bool = False) -> Answer:
    return Answer("facts", say(text), tuple(forms(c, deck) for c in cards), ordered)
