"""
Anytime best-first search for lines of play from a state.

The score measures the resulting board against the caller's goals. It is not a win probability.
After an interruption, apply it with rules.interrupt and call solve() again on the new state.
"""

from __future__ import annotations

import heapq
import time
from collections import Counter
from dataclasses import dataclass
from itertools import count

from . import rules
from .state import GameState

DEADLINE_S = 1.7            # leaves room for the step it is in, inside 2 s
RESOLVE = "resolve"


@dataclass(frozen=True)
class Line:
    steps: tuple            # rules.Action, or RESOLVE after several triggers were chained
    text: tuple
    score: float
    state: GameState
    limits: tuple


def score(cards, s: GameState, goals=()) -> float:
    """goals: [{"filter": {...}, "zone": [...], "weight": n}], each met at most once. {"lethal": True}
    is met by rules.lethal; {"their_field": True} takes its weight off for each card left on their side."""
    total = 0.0
    for goal in goals:
        if goal.get("lethal"):
            total += goal.get("weight", 10) * rules.lethal(cards, s)
            continue
        if goal.get("their_field"):
            total -= goal.get("weight", 10) * len(s.at(rules.FIELD_ZONES, 1))
            continue
        zones = goal.get("zone", ("monster", "emz", "spell", "field"))
        if any(c.card_id and rules.matches(cards, c.card_id, goal.get("filter")) for c in s.at(zones)):
            total += goal.get("weight", 10)
    for c in s.monsters():
        total += 2 if cards.get(c.card_id, {}).get("subtype") in rules.EXTRA_KINDS else 1
    return total + 0.25 * len(s.at("hand"))


def _cut_short(actions: list) -> bool:
    """Whether some effect or summon has as many choices as are ever listed, so more may exist."""
    sizes = Counter((a.kind, a.uid, a.effect_id) for a in actions)
    return max(sizes.values(), default=0) >= rules.MAX_CHOICES


def _effects(cards, s: GameState, known: dict):
    """The effect actions of rules.legal_actions when nothing mandatory waits, one effect at a time.

    Checking a card's rule data is slow and it does not change during a search: known holds the answers."""
    for c in s.cards.values():
        if c.player != 0 or c.zone in ("extra", "overlay"):
            continue
        ok = known.get(c.card_id)
        if ok is None:
            ok = known[c.card_id] = rules.supported(cards, c.card_id)
        if ok:
            for e in cards[c.card_id].get("effects", ()):
                yield rules._effect_actions(cards, s, c, e)


def _actions(cards, s: GameState, known: dict) -> list:
    """rules.legal_actions, in the same order."""
    due = rules.pending_mandatory(cards, s)
    if due:
        return due
    out = rules._normal_summons(cards, s) + rules._extra_summons(cards, s) + rules._sets(cards, s)
    for found in _effects(cards, s, known):
        out += found
    return out


def _can_respond(cards, s: GameState, known: dict) -> bool:
    """Whether an effect can join the open chain. Stops at the first: summons and Sets can't."""
    return bool(rules.pending_mandatory(cards, s)) or any(_effects(cards, s, known))


def _children(cards, s: GameState, actions: list, known: dict):
    """(step, its text, new state). A chain resolves at once unless another trigger can still join it."""
    if s.chain and not rules.pending_mandatory(cards, s):
        yield RESOLVE, "Resolve the chain", rules.resolve_chain(cards, s)
        actions = [a for a in actions if a.kind == "effect"]
    for action in actions:
        after = rules._perform(cards, s, action)
        text = after.log[-1]
        if after.chain and not _can_respond(cards, after, known):
            after = rules.resolve_chain(cards, after)
        yield action, text, after


def _limits(cards, start: GameState, end: GameState, steps: tuple) -> tuple:
    out = ["assumes no opponent response; replan if one happens"]
    mine = [c for c in start.cards.values() if c.player == 0]
    unsupported = sorted({c.card_id for c in mine if c.card_id and not rules.supported(cards, c.card_id)})
    if unsupported:
        out.append("unsupported cards, not used: " + ", ".join(unsupported))
    played = {start.cards[a.uid].card_id for a in steps if a != RESOLVE and a.uid in start.cards}
    if any(cards.get(i, {}).get("confirmed_in_game") is False for i in played):
        out.append("card rules are unconfirmed in the game")
    partial = sorted(i for i in played if i and cards.get(i, {}).get("unmodelled"))
    if partial:
        out.append("some effects are not modelled for: " + ", ".join(partial))
    if any(c.card_id is None for c in mine):
        out.append("some of your cards are unknown and are not used")
    if any(c.player == 1 for c in start.cards.values()):
        out.append("the opponent's cards and effects are not simulated")
    used = {u for a in steps if a != RESOLVE for group in a.picks for u in group}
    if end.guessed or (not start.deck_known
                       and any(u in start.cards and start.cards[u].zone == "deck" for u in used)):
        out.append("assumes the chosen cards are still in your deck")
    touched = used | {u for a in steps if a != RESOLVE for u in (a.uid, *a.materials, *a.paid, *a.targets)}
    if any(c.card_id and c.confidence != "seen" and c.zone != "deck"
           for c in map(start.cards.get, touched) if c):
        out.append("relies on cards that were inferred, not seen")
    if len(end.at("hand")) and any(c.card_id is None for c in end.at("hand")):
        out.append("stops short of using drawn cards: their identity is unknown")
    return tuple(out)


def solve(cards, state: GameState, goals=(), deadline_s: float = DEADLINE_S, max_depth: int = 20,
          max_nodes: int = 50000, top: int = 3, cancelled=None, deep: bool = False) -> dict:
    """{lines (best first), stopped, nodes, seconds}.

    deep follows combos to their end first. With a short deadline that finds better lines after an
    interruption and worse ones from a full opening hand, so it is off unless you are replanning.

    stopped: "complete", "deadline", "nodes", "depth" (lines were cut at max_depth) or "choices" (an
    effect had more choices than are listed)."""
    began = time.monotonic()
    end_by = began + deadline_s
    cards = rules.checked(cards)
    tick = count()
    start_score = score(cards, state, goals)
    frontier = [(-start_score, 0, next(tick), state, (), ())]
    seen = {state.key(): 0}             # transposition table: position -> shortest depth reached
    found: dict = {}                    # settled position -> (score, depth, steps, text, state)
    nodes, stopped, cut = 0, "complete", set()
    known = cards.known                 # card_id -> rules.supported
    while frontier and stopped == "complete":
        if cancelled and cancelled():
            return {"lines": [], "stopped": "cancelled", "nodes": nodes, "seconds": time.monotonic() - began}
        _, _, _, current, steps, said = heapq.heappop(frontier)
        depth = len(steps)          # the queue's second field is negative when deep
        actions = _actions(cards, current, known)
        if depth >= max_depth:
            if actions or current.chain:
                cut.add("depth")
            if time.monotonic() >= end_by:
                stopped = "deadline"
            continue
        if _cut_short(actions):
            cut.add("choices")
        for step, line, after in _children(cards, current, actions, known):
            if cancelled and cancelled():
                return {"lines": [], "stopped": "cancelled", "nodes": nodes, "seconds": time.monotonic() - began}
            nodes += 1
            key = after.key()
            if depth + 1 < seen.get(key, max_depth + 1):
                seen[key] = depth + 1
                value = score(cards, after, goals)
                path, text = steps + (step,), said + (line,)
                if not after.chain and not rules.pending_mandatory(cards, after):
                    found[key] = (value, depth + 1, path, text, after)
                # deep: a waiting trigger counts half a point and the longer line goes first among equals.
                order = (-value - 0.5 * len(after.ready), -(depth + 1)) if deep else (-value, depth + 1)
                heapq.heappush(frontier, (*order, next(tick), after, path, text))
            if time.monotonic() >= end_by:
                stopped = "deadline"
                break
            if nodes >= max_nodes:
                stopped = "nodes"
                break
    if stopped == "complete" and cut:
        stopped = "depth" if "depth" in cut else "choices"
    best = sorted(found.values(), key=lambda f: (-f[0], f[1]))
    lines = []
    for value, _, steps, text, after in best:
        if value <= start_score or len(lines) >= top:
            break
        limits = _limits(cards, state, after, steps)
        if stopped != "complete":
            limits += (f"search stopped early ({stopped}); a better line may exist",)
        lines.append(Line(steps, text, value, after, limits))
    return {"lines": lines, "stopped": stopped, "nodes": nodes, "seconds": time.monotonic() - began}
