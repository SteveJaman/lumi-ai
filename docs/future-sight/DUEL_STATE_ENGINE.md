# Duel state engine

`state.py`, `rules.py` and `perception/reconcile.py`.

## State

`GameState`: cards (id or unknown, zone, player, slot, position, confidence, flags), LP, turn, phase,
normal summon used, once-per-turn keys, restrictions, Special Summon record, chain, waiting triggers, an
event log. Cards are immutable, so branching copies are cheap. `key()` identifies equal positions.

Confidence is "seen", "inferred" or "unknown". An unknown card is never given an identity.

## Changes

- `rules.legal_actions`, `perform`, `resolve_chain` for your plays; `interrupt` for a reported response.
  Inputs are not changed; a new state is returned.
- `Reconciler.apply` for screen observations: adds only what was recognised, removes a card only on
  evidence (empty or another card), marks a zone that changed into something unrecognised. While any zone
  is marked, no line is worked out. A zone never taught and holding no card is unseen, not marked.

## What the running helper knows

| Source | Gives | Does not give |
|---|---|---|
| Screen | LP, phase, turn owner, field zones (Extra Monster Zones included) whose art was taught | Hand, deck, Graveyard and banished lists |
| You | Deck list, hand, your Graveyard and banished cards | Plays already made |

The duel log, read on request, is turned into events (`events.py`). Your Normal Summon, Special Summons, used
once-per-turn effects and locks from this turn are applied before the search; lines that can't be applied and
incomplete reads are listed as missing information. A line doesn't say which effect was used, so all of that
card's once-per-turn effects count as used. Chains, costs, negations and card movement are not rebuilt from it.

`master_duel_app` builds each question's state from the screen part, the cards you gave, and the rest of your deck.
It does not track once-per-turn, Normal Summon use or restrictions of plays you already made, and
it knows only the zones you taught on the page's Field card ([KNOWN_LIMITATIONS.md](KNOWN_LIMITATIONS.md)).
