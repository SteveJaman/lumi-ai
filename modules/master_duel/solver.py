"""
Anytime best-first search for lines of play from a state.

The score measures the resulting board against the caller's goals. It is not a win probability.
After an interruption, apply it with rules.interrupt and call solve() again on the new state.
"""

from __future__ import annotations

import heapq
import time
from dataclasses import dataclass
from itertools import count

from . import rules
from .state import GameState

DEADLINE_S = 1.7            # leaves room to write the lines out inside 2 s
RESOLVE = "resolve"


@dataclass(frozen=True)
class Line:
    steps: tuple            # rules.Action, or RESOLVE after several triggers were chained
    text: tuple
    score: float
    state: GameState
    limits: tuple


def score(cards, s: GameState, goals=()) -> float:
    """goals: [{"filter": {...}, "zone": [...], "weight": n}], each met at most once."""
    total = 0.0
    for goal in goals:
        zones = goal.get("zone", ("monster", "emz", "spell", "field"))
        if any(c.card_id and rules.matches(cards, c.card_id, goal.get("filter")) for c in s.at(zones)):
            total += goal.get("weight", 10)
    for c in s.monsters():
        total += 2 if cards.get(c.card_id, {}).get("subtype") in rules.EXTRA_KINDS else 1
    return total + 0.25 * len(s.at("hand"))


def _children(cards, s: GameState):
    """(step, new state). A chain resolves at once unless another trigger can still join it."""
    actions = rules.legal_actions(cards, s)
    if s.chain and not rules.pending_mandatory(cards, s):
        yield RESOLVE, rules.resolve_chain(cards, s)
        actions = [a for a in actions if a.kind == "effect"]
    for action in actions:
        after = rules._perform(cards, s, action)
        if after.chain and not any(a.kind == "effect" for a in rules.legal_actions(cards, after)):
            after = rules.resolve_chain(cards, after)
        yield action, after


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
    if not start.deck_known and any(u in start.cards and start.cards[u].zone == "deck" for u in used):
        out.append("assumes the chosen cards are still in your deck")
    if any(start.cards[a.uid].confidence != "seen" for a in steps if a != RESOLVE and a.uid in start.cards
           and start.cards[a.uid].zone != "deck"):
        out.append("relies on cards that were inferred, not seen")
    if len(end.at("hand")) and any(c.card_id is None for c in end.at("hand")):
        out.append("stops short of using drawn cards: their identity is unknown")
    return tuple(out)


def solve(cards, state: GameState, goals=(), deadline_s: float = DEADLINE_S, max_depth: int = 20,
          max_nodes: int = 50000, top: int = 3) -> dict:
    """{lines (best first), stopped ("complete", "deadline" or "nodes"), nodes, seconds}."""
    began = time.monotonic()
    end_by = began + deadline_s
    tick = count()
    start_score = score(cards, state, goals)
    frontier = [(-start_score, 0, next(tick), state, ())]
    seen = {state.key(): 0}             # transposition table: position -> shortest depth reached
    found: dict = {}                    # settled position -> (score, depth, steps, state)
    nodes, stopped = 0, "complete"
    while frontier and stopped == "complete":
        _, depth, _, current, steps = heapq.heappop(frontier)
        if depth >= max_depth:
            continue
        for step, after in _children(cards, current):
            nodes += 1
            key = after.key()
            if depth + 1 < seen.get(key, max_depth + 1):
                seen[key] = depth + 1
                value = score(cards, after, goals)
                path = steps + (step,)
                if not after.chain:
                    found[key] = (value, depth + 1, path, after)
                heapq.heappush(frontier, (-value, depth + 1, next(tick), after, path))
            if time.monotonic() >= end_by:
                stopped = "deadline"
                break
            if nodes >= max_nodes:
                stopped = "nodes"
                break
    best = sorted(found.values(), key=lambda f: (-f[0], f[1]))
    lines = []
    for value, _, steps, after in best:
        if value <= start_score or len(lines) >= top:
            break
        limits = _limits(cards, state, after, steps)
        if stopped != "complete":
            limits += (f"search stopped early ({stopped}); a better line may exist",)
        walk, text = state, []
        for step in steps:
            if step == RESOLVE:
                text.append("Resolve the chain")
                walk = rules.resolve_chain(cards, walk)
                continue
            text.append(rules.describe(cards, walk, step))
            walk = rules._perform(cards, walk, step)
            if walk.chain and not any(a.kind == "effect" for a in rules.legal_actions(cards, walk)):
                walk = rules.resolve_chain(cards, walk)
        lines.append(Line(steps, tuple(text), value, after, limits))
    return {"lines": lines, "stopped": stopped, "nodes": nodes, "seconds": time.monotonic() - began}
