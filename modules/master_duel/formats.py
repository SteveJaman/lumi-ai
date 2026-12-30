"""Dated banlists and Master Duel deck validation. OCG and TCG have their own lists and cards."""

from __future__ import annotations

from collections import Counter
from dataclasses import dataclass
from datetime import date

from .rules import EXTRA_KINDS

MAIN_SIZE = (40, 60)
EXTRA_MAX = 15
MAX_COPIES = 3
FORMATS = ("md", "ocg", "tcg")


@dataclass(frozen=True)
class Banlist:
    effective: date
    limits: dict            # card_id -> 0 forbidden, 1 limited, 2 semi-limited
    source: str = ""

    @classmethod
    def make(cls, effective, limits: dict, source: str = "") -> "Banlist":
        day = effective if isinstance(effective, date) else date.fromisoformat(effective)
        if any(v not in (0, 1, 2) for v in limits.values()):
            raise ValueError("a banlist limit is 0, 1 or 2")
        return cls(day, dict(limits), source)


def banlist_for(banlists, on: date):
    """The list in effect on that day, or None when we don't have one."""
    past = [b for b in banlists if b.effective <= on]
    return max(past, key=lambda b: b.effective) if past else None


def validate_deck(main: list, extra: list, cards: dict, banlists: list, on: date) -> dict:
    """{ok, errors, warnings, banlist}. A Master Duel deck. Without a list, or with an unknown card, it
    fails; where `cards` knows availability (CardMap), a card it can't answer for is reported."""
    errors, warnings = [], []
    if not MAIN_SIZE[0] <= len(main) <= MAIN_SIZE[1]:
        errors.append(f"main deck has {len(main)} cards, needs {MAIN_SIZE[0]} to {MAIN_SIZE[1]}")
    if len(extra) > EXTRA_MAX:
        errors.append(f"extra deck has {len(extra)} cards, at most {EXTRA_MAX}")
    current = banlist_for(banlists, on)
    if current is None:
        errors.append(f"no banlist known for {on.isoformat()}: limits not checked")
    for card_id, count in sorted(Counter(list(main) + list(extra)).items()):
        limit = current.limits.get(card_id, MAX_COPIES) if current else MAX_COPIES
        if count > limit:
            errors.append(f"{card_id}: {count} copies, limit {limit}")
    available = getattr(cards, "available", None)
    for where, ids, is_extra in (("main", main, False), ("extra", extra, True)):
        for card_id in sorted(set(ids)):
            d = cards.get(card_id)
            if d is None:
                errors.append(f"{card_id}: unknown card, cannot be validated")
                continue
            in_game = available(card_id, "md") if available else True
            if in_game is False:
                errors.append(f"{card_id}: not available in Master Duel")
            elif in_game is None:
                warnings.append(f"{card_id}: Master Duel availability or limit unknown")
            if (d.get("subtype") in EXTRA_KINDS) != is_extra:
                errors.append(f"{card_id}: does not belong in the {where} deck")
            if not d.get("verified"):
                warnings.append(f"{card_id}: unsupported by the solver")
    return {"ok": not errors, "errors": errors, "warnings": warnings,
            "banlist": current.effective.isoformat() if current else None}
