"""
Folding observations into a GameState.

Only what was recognised is added: no unknown, hidden or "probably there" cards. A card leaves a zone
only when the zone is recognised as empty or as holding another card. When a zone changes into
something unrecognised, its card stays but drops to "inferred" and the zone is listed in `uncertain`;
don't solve from a state while that set is non-empty. A zone that was never taught and holds no card is
unseen rather than uncertain: it is left out, and nothing is said about what is in it.
"""

from __future__ import annotations

from dataclasses import replace

from ..state import PHASES, GameState
from .recognize import EMPTY, THEIRS


def held(state: GameState, region: str):
    """The card in a region's zone, or None. An Extra Monster Zone ("emz:x:slot") may be either player's."""
    zone, player, slot = region.split(":")
    players = (0, 1) if player == "x" else (int(player),)
    return next((c for p in players for c in state.at(zone, p) if c.slot == int(slot)), None)


class Reconciler:
    def __init__(self, state: GameState):
        self.state = state
        self.uncertain: set = set()
        self.turn_of = None         # whose turn it is, 0 yours, once seen
        self._phase_seen = False

    def apply(self, seen) -> list:
        """Take one Observation; returns what changed, as lines also added to the state's log."""
        state, changes = self.state, []
        if seen.turn is not None:
            if self.turn_of is not None and seen.turn != self.turn_of:
                state.new_turn()
                changes.append(f"turn {state.turn}")
            self.turn_of = seen.turn
        if seen.phase and (seen.phase != state.phase or not self._phase_seen):
            # Without the button's colour, a phase earlier than one already observed means a later turn.
            if self.turn_of is None and self._phase_seen and PHASES.index(seen.phase) < PHASES.index(state.phase):
                state.new_turn()
                changes.append(f"turn {state.turn}")
            if seen.phase != state.phase:
                state.set_phase(seen.phase)
                changes.append(f"phase {seen.phase}")
            self._phase_seen = True
        for player, value in seen.lp.items():
            if value is not None and state.lp[player] != value:
                state.lp[player] = value
                changes.append(self._note(f"player {player} LP {value}"))
        for region, match in seen.zones.items():
            self._zone(region, match, changes, region in seen.untaught)
        return changes

    def unsee(self, region: str) -> None:
        """Nothing is known about a zone any more."""
        self.uncertain.discard(region)
        card = held(self.state, region)
        gone = card.uid if card else None
        for uid in [c.uid for c in self.state.cards.values()
                    if card and (c.uid == gone or c.attached_to == gone)]:
            del self.state.cards[uid]

    def _note(self, text: str) -> str:
        self.state.note(text)
        return text

    def _zone(self, region: str, match, changes: list, untaught: bool = False) -> None:
        zone, player, slot = region.split(":")
        slot = int(slot)
        state = self.state
        card = held(state, region)
        if match is None:
            if untaught and not card:
                return
            self.uncertain.add(region)
            if card and card.confidence == "seen":
                state.cards[card.uid] = replace(card, confidence="inferred")
                changes.append(self._note(f"{region} no longer recognised"))
            return
        self.uncertain.discard(region)
        card_id = match[0].removesuffix(THEIRS)
        owner = int(match[0].endswith(THEIRS)) if player == "x" else int(player)
        if card and card.card_id == card_id and card.player == owner:
            state.cards[card.uid] = replace(card, confidence="seen")
            return
        if card:
            # Where it and its materials went was not observed, so they are not placed anywhere.
            for uid in [c.uid for c in state.cards.values() if c.attached_to == card.uid] + [card.uid]:
                del state.cards[uid]
            changes.append(self._note(f"{region} lost {card.card_id or 'a card'}"))
        if card_id != EMPTY:
            state.add(card_id, zone, owner, slot=slot)
            changes.append(self._note(f"{region} shows {card_id}"))
