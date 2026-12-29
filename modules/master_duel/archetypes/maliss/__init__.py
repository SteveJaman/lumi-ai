"""
Maliss: card rule data and banlists, encoded from docs/future-sight/MALISS_KNOWLEDGE.md.

What is covered, and what isn't: docs/future-sight/MALISS_COMBO_GRAPHS.md.
"""

from __future__ import annotations

import json
from pathlib import Path

from ... import rules
from .cards import CARDS, GOALS

__all__ = ["CARDS", "GOALS", "banlist_data", "import_data", "status"]

BANLIST_PATH = Path(__file__).with_name("banlist.json")


def banlist_data() -> dict:
    return json.loads(BANLIST_PATH.read_text(encoding="utf-8"))


def import_data() -> dict:
    """The dict KnowledgeDB.import_json takes."""
    ban = banlist_data()
    return {"source": ban["source"], "retrieved": ban["retrieved"], "cards": list(CARDS.values()),
            "banlists": ban["banlists"]}


def status(card_id: str) -> str:
    """"supported", "partial" (some of the card is left out) or "unsupported" (never acted on)."""
    if not rules.supported(CARDS, card_id):
        return "unsupported"
    return "partial" if CARDS[card_id].get("unmodelled") else "supported"
