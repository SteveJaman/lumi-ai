"""
Board state. Cards are immutable, so copying a state is cheap and the solver can branch freely.

Confidence says how a card's identity is known: "seen" (observed), "inferred" (worked out, e.g. the
rest of a registered deck list) or "unknown" (card_id is None). Nothing here guesses an identity.
"""

from __future__ import annotations

from dataclasses import dataclass, field, replace
from functools import cached_property
from typing import Optional

PHASES = ("draw", "standby", "main1", "battle", "main2", "end")
MAIN_PHASES = ("main1", "main2")
CONFIDENCE = ("seen", "inferred", "unknown")
ZONES = ("deck", "extra", "hand", "monster", "emz", "spell", "field", "gy", "banished", "overlay")
FIELD_ZONES = ("monster", "emz", "spell", "field")
ZONE_SIZE = {"monster": 5, "spell": 5, "emz": 2, "field": 1}


@dataclass(frozen=True)
class Card:
    uid: int
    card_id: Optional[str]
    zone: str
    player: int = 0                 # 0 is the user, 1 the opponent
    slot: int = -1                  # field zones only
    position: str = "faceup"
    confidence: str = "seen"
    attached_to: Optional[int] = None   # overlay materials
    used: frozenset = frozenset()   # once-per-turn effects of this copy, gone when it moves
    proper: bool = False            # Extra Deck monster that was properly summoned
    fresh: bool = False             # Set this turn
    negated: bool = False           # effects negated for as long as it stays on the field
    silent: bool = False            # effects negated, or barred from activating, only this turn
    banish_on_leave: bool = False   # banished when it leaves the field
    from_extra: bool = False        # this stay on the field began with a summon from the Extra Deck
    token: bool = False             # gone when it leaves the field
    defense: bool = False           # Special Summoned in Defense Position: it cannot attack this turn

    @cached_property
    def facts(self) -> tuple:
        """This card's part of GameState.key, worked out once: a Card never changes."""
        return (self.card_id or "", self.zone, self.player, self.slot, self.position, self.confidence,
                tuple(sorted(self.used)), self.proper, self.fresh, self.negated, self.silent,
                self.banish_on_leave, self.from_extra, self.token, self.defense)


@dataclass(frozen=True)
class Link:
    """One chain link."""
    player: int
    source: Optional[int]           # uid, None for a reported opponent card we don't know
    effect_id: str
    speed: int
    actions: tuple                  # rule data, as (action dict, picked uids) pairs
    targets: tuple = ()             # (uid, zone at activation)
    is_trigger: bool = False
    is_card: bool = False           # activation of the Spell/Trap card itself
    origin: str = ""                # the source's zone at activation
    opt_refund: str = ""            # OPT key given back if the activation is negated
    activation_negated: bool = False
    effect_negated: bool = False


@dataclass
class GameState:
    cards: dict = field(default_factory=dict)       # uid -> Card
    lp: list = field(default_factory=lambda: [8000, 8000])
    turn: int = 1
    phase: str = "main1"
    normal_summon_used: bool = False
    opt: frozenset = frozenset()                    # once-per-turn keys by card name
    restrictions: tuple = ()                        # (frozen) restriction data, until the turn ends
    special_log: tuple = ()                         # (card_id, from_extra) Special Summons this turn
    chain: tuple = ()
    ready: tuple = ()                               # (uid, effect_id) triggers that may start now
    queued: tuple = ()                              # triggers raised while a chain is open
    deck_known: bool = False                        # True when the deck contents were confirmed
    drawn: int = 0                                  # unknown draws: that many "deck" cards are in the hand
    guessed: bool = False                           # a deck card was used after such a draw
    log: tuple = ()
    added: bool = False                             # a card went from the deck to your hand this turn
    their_used: frozenset = frozenset()             # opponent hand traps spent this turn

    def copy(self) -> "GameState":
        return replace(self, cards=dict(self.cards), lp=list(self.lp))

    def add(self, card_id: Optional[str], zone: str, player: int = 0, **extra) -> int:
        if zone not in ZONES:
            raise ValueError(f"unknown zone {zone!r}")
        uid = max(self.cards, default=0) + 1
        if card_id is None:
            extra.setdefault("confidence", "unknown")
        if zone in ZONE_SIZE and extra.get("slot", -1) < 0:
            free = self.free_slots(zone, player)
            if not free:
                raise ValueError(f"no free {zone} zone")
            extra["slot"] = free[0]
        self.cards[uid] = Card(uid, card_id, zone, player, **extra)
        return uid

    def at(self, zone, player: int = 0) -> list:
        zones = (zone,) if isinstance(zone, str) else tuple(zone)
        return [c for c in self.cards.values() if c.zone in zones and c.player == player]

    def monsters(self, player: int = 0) -> list:
        return self.at(("monster", "emz"), player)

    def free_slots(self, zone: str, player: int = 0) -> list:
        # The two Extra Monster Zones are shared by both players.
        taken = {c.slot for c in self.cards.values()
                 if c.zone == zone and (zone == "emz" or c.player == player)}
        return [i for i in range(ZONE_SIZE[zone]) if i not in taken]

    def note(self, text: str) -> None:
        self.log = self.log + (text,)

    def set_phase(self, phase: str) -> None:
        if phase not in PHASES:
            raise ValueError(f"unknown phase {phase!r}")
        self.phase = phase
        self.ready = ()
        self.note(f"phase {phase}")

    def new_turn(self) -> None:
        self.turn += 1
        self.phase = "draw"
        self.normal_summon_used = False
        self.opt = self.their_used = frozenset()
        self.added = False
        self.restrictions = self.special_log = self.chain = self.ready = self.queued = ()
        for uid, card in list(self.cards.items()):
            if card.used or card.fresh or card.silent or card.defense:
                self.cards[uid] = replace(card, used=frozenset(), fresh=False, silent=False, defense=False)
        self.note(f"turn {self.turn}")

    def key(self) -> tuple:
        """What makes two positions the same. The event log and uids of loose cards don't."""
        attached: dict = {}                             # uid -> names of its materials
        for m in self.cards.values():
            if m.attached_to is not None:
                attached.setdefault(m.attached_to, []).append(m.card_id or "")

        def one(c: Card) -> tuple:
            return c.facts + (tuple(sorted(attached.get(c.uid, ()))),)

        def who(uid) -> tuple:
            return one(self.cards[uid]) if uid in self.cards else ()

        return (tuple(sorted(one(c) for c in self.cards.values())), tuple(self.lp), self.turn,
                self.phase, self.drawn, self.guessed, self.normal_summon_used, self.opt, tuple(sorted(map(repr, self.restrictions))),
                tuple(sorted(self.special_log)), self.added, tuple(sorted(self.their_used)),
                tuple((who(l.source), l.origin, l.effect_id, repr(l.actions), repr(l.targets)) for l in self.chain),
                tuple(sorted((who(u), e) for u, e in self.ready)),
                tuple(sorted((who(u), e) for u, e in self.queued)))
