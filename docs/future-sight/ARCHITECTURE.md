# Future Sight core: design and limits

The core of `modules/master_duel/` (the files below) is pure standard library and never touches the
game. No part calls a model or imports anything else from Lumi, and nothing uses it yet.
`perception/` reads the game window's picture and needs Pillow and pywin32: see
[VISUAL_RECOGNITION.md](VISUAL_RECOGNITION.md).

| File | Job |
|---|---|
| `knowledge.py` | Versioned SQLite (`data/master_duel/knowledge.db`, gitignored), JSON import, provenance |
| `formats.py` | Dated banlists, deck validation |
| `state.py` | Zones, LP, phase, normal summon, once-per-turn, restrictions, confidence, event log |
| `rules.py` | Card rule data, legal actions, chains, Link/Xyz/Synchro, reported interruptions |
| `solver.py` | Anytime best-first search with a transposition table and a 2 s deadline |

The one rule: a card acts only if it is marked verified and all of its rule data is understood.
Otherwise it is "unsupported": not summoned, activated or used as material by a summon. It can still
be a cost or target where the filter needs nothing unknown about it. Where the game allows more than
is modelled, the code offers less.

## Card data

Import file: `{"source", "retrieved", "cards": [...], "banlists": [{"effective", "limits"}]}`.
`limits` maps card id to 0, 1 or 2.

Card: `id, name, kind` (monster, spell, trap), `subtype, level, rank, link, arrows, tuner, attribute,
race, archetypes, atk, def, text, verified, no_normal_summon, no_special_summon, summon, effects`.

- `summon` (Extra Deck): `min, max, filter, require: [{filter, min}], tuners`.
- Effect: `id, type` (activate, ignition, quick, trigger), `spell_speed, location, when, phases,
  conditions, cost, target {zone, owner, filter, count}, actions, opt, locks`.
- `when`: normal_summoned, special_summoned, summoned, sent_to_gy.
- `opt`: `scope` copy or name; `counts` "use" (spent even if negated) or "activation" (given back
  when the activation is negated).
- `locks` apply on activation and also forbid activating after a summon they would have stopped.
  The `restrict` action applies only when the effect resolves. Both last until the turn ends.

The accepted conditions, costs, actions and filter keys are the tables at the top of `rules.py`.

## Flow

`rules.perform` takes a legal action; an effect becomes a chain link and `resolve_chain` resolves it.
`rules.interrupt(cards, state, kind)` adds an opponent response (negate_activation, negate_effect,
destroy, banish) and resolves. To replan, call `solver.solve` on the result.

## Not modelled

- Opponent's cards and turn: no simulation, no hand-trap prediction, no win probability.
- Setting cards, so no Traps from the hand or set Quick-Play timing.
- Fusion, Ritual and Pendulum summons; Extra Deck summons by card effect; tokens; equip spells.
- Negating a summon; continuous effects; battle and damage beyond a `damage` action.
- "When ... you can" versus "if" timing. Triggers raised together may be chained in either order or
  skipped, including ones the game would make mandatory.
- Link arrows: only the user's own, only into Main Monster Zones; one Extra Monster Zone each.
- Card name changes and alternate names (copy limits count by id).
- At most 64 choices are listed per effect or summon type.
- Once-per-turn and restrictions cover the user only.
- Search: `max_depth` 20 and `max_nodes` 50000 besides the deadline.
