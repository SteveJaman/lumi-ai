"""Verified answers for critical duel questions. The model only phrases them: a reply that drops or
changes a fact is replaced by the sentence built here from the engine's own result. No model calls."""

from __future__ import annotations

import re
from dataclasses import dataclass

_CANNOT = re.compile(r"\b(can't|cannot|can not|won't|doesn't|does not|not)\b", re.I)
_UNSURE = re.compile(r"\b(incomplete|missing|unverified|not read|wasn't read|assumed)\b", re.I)
_STOPS = re.compile(r"\b(stops?|ends?|dead|over|no (other )?(line|route|way|recovery))\b", re.I)
_GOES_ON = re.compile(r"(n't|\bnot) (stop|end|over|dead)|\b(still|instead|keep going|you can)\b", re.I)
_GUESS = re.compile(r"\b(guess\w*|maybe|might|may|probably|possibly|likely|not confirmed|could)\b", re.I)


def plain(text: str) -> str:
    """A name as people write it: "Maliss <P> Dormouse" and "Maliss Dormouse" are the same card."""
    text = " ".join(re.sub(r"<[^>]{0,3}>", " ", str(text)).casefold().split())
    return re.sub(r"\bmaliss (?=\w)", "", text)     # "Dormouse" is what people call it


def say(text: str) -> str:
    text = re.sub(r"\s*\[([^\]]*)\]", r", \1,", str(text))       # square brackets are read as emotion tags
    return " ".join(re.sub(r"<[^>]{0,3}>", " ", text).split()).rstrip(",").replace(",;", ";")


_SUMMON = re.compile(r"\b(normal|link|fusion|synchro|xyz|ritual|special) summon", re.I)


def _summons(steps) -> tuple:
    """The kinds of summon the steps make: a reply that leaves one out skipped a move."""
    return tuple(dict.fromkeys(m.group(1).casefold() for step in steps for m in _SUMMON.finditer(step)))


@dataclass(frozen=True)
class Answer:
    kind: str               # line, negate, trap, opponent or notice (said word for word)
    fallback: str
    required: tuple = ()    # names the reply must carry
    forbidden: tuple = ()   # names that would be a different fact
    stops: bool = False     # negate: there is no other route
    summons: tuple = ()     # "normal", "link"...
    misses: bool = False    # the trap they named can't answer the card they named: the reply says so

    def ok(self, reply: str) -> bool:
        if self.kind == "notice" or (self.kind == "opponent" and not self.required):
            return False                        # nothing to check a rewording against
        said = plain(re.sub(r"\[[^\]]*\]", " ", reply or ""))
        if not said or any(plain(n) not in said for n in self.required) \
                or any(plain(n) in said for n in self.forbidden):
            return False
        first = re.split(r"(?<=[.!?])\s", said, maxsplit=1)[0]
        if self.misses and not _CANNOT.search(first):
            return False
        if any(kind not in said for kind in self.summons):
            return False
        at = [said.index(plain(n)) for n in self.required]
        if at != sorted(at):                    # the same cards in another order is another line
            return False
        if _UNSURE.search(first):               # the answer comes first, not the doubts
            return False
        if self.kind == "negate" and self.stops:
            return bool(_STOPS.search(said)) and not _GOES_ON.search(said) and len(said) < 260
        if self.kind == "opponent" and self.required:
            return bool(_GUESS.search(said))
        return True

    def choose(self, reply: str) -> str:
        return reply if self.ok(reply) else self.fallback


def _named(names, texts) -> tuple:
    joined = plain(" ".join(texts))
    return tuple(sorted((n for n in names if plain(n) in joined), key=lambda n: joined.index(plain(n))))


def _others(names, mine) -> tuple:
    have = plain(" ".join(mine))
    return tuple(n for n in names if plain(n) not in have)


def line(steps, names, lux=False, unsure=False) -> Answer:
    used = _named(names, steps)
    text = ("Do this: " if lux else "Here's your line: ") + "; then ".join(say(s) for s in steps) + "."
    if unsure:
        text += " Check your board first, I haven't read all of it."
    return Answer("line", text, used, _others(names, used), summons=_summons(steps))


def negate(step_text, other, names, lux=False, trap="", missed="") -> Answer:
    """What happens when `step_text` is stopped. `trap`: the hand trap they named. `missed`: the card
    they named for it, when it can't answer that card."""
    hit = _named(names, [step_text])
    where = f"\"{say(step_text)}\""
    carried = ("Ash" if trap.startswith("Ash") else trap,) if trap else ()
    if missed:
        carried += (missed,)
        start = f"{trap} can't stop {say(missed)}, but it can hit {where}. If it does, "
    else:
        start = f"If they use {trap} on {where}, " if trap else f"If they negate {where}, "
    if other:
        route = _named(names, other)
        text = (start + "don't stop. " + ("Switch to this: " if lux else "You can still go: ")
                + "; then ".join(say(s) for s in other) + ".")
        used = carried + tuple(n for n in route if plain(n) != plain(missed))
        return Answer("negate", text, used, _others(names, route + hit + carried), summons=_summons(other),
                      misses=bool(missed))
    text = (start + "you're done: the line stops there." if lux else
            start + "the line stops there. I found no other route.")
    return Answer("negate", text, carried, _others(names, hit + carried), stops=True, misses=bool(missed))


def no_window(trap, lux=False) -> Answer:
    text = f"{trap} has nothing to hit on this line." if lux else f"{trap} can't stop anything on this line."
    return Answer("trap", text, (trap,))


def notice(text) -> Answer:
    return Answer("notice", text)


def opponent(seen, guesses, names, lux=False) -> Answer:
    top = tuple(guesses[:1])
    text = ("I've seen " + ", ".join(say(s) for s in seen) + ". " if seen else "I haven't seen their cards yet. ")
    if top:
        text += f"My guess is {say(top[0])}, not confirmed."
    else:
        text += "So I can't tell what they're on."
    return Answer("opponent", text, top, _others(names, tuple(seen) + tuple(guesses)))
