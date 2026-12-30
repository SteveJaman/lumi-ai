# Future Sight core: design and limits

The core of `modules/master_duel/` (the files below) is pure standard library and never touches the
game. No part calls a model or imports anything else from Lumi. `modules/master_duel_app.py` joins it
to Lumi (see "In Lumi" below).
`perception/` reads the game window's picture and needs Pillow and pywin32: see
[VISUAL_RECOGNITION.md](VISUAL_RECOGNITION.md).

| File | Job |
|---|---|
| `knowledge.py` | Versioned SQLite (`data/master_duel/knowledge.db`, gitignored), JSON import, provenance |
| `formats.py` | Dated banlists, deck validation |
| `state.py` | Zones, LP, phase, normal summon, once-per-turn, restrictions, confidence, event log |
| `rules.py` | Card rule data, legal actions, chains, Link/Xyz/Synchro, reported interruptions |
| `solver.py` | Anytime best-first search with a transposition table, inside 2 s |
| `archetypes/maliss/` | Maliss rule data and banlists; see `MALISS_COMBO_GRAPHS.md` |

The one rule: a card acts only if it is marked verified and all of its rule data is understood.
Otherwise it is "unsupported": not summoned, activated or used as material by a summon. It can still
be a cost or target where the filter needs nothing unknown about it. Where the game allows more than
is modelled, the code offers less.

## In Lumi

`modules/master_duel_app.py`: the "Master Duel helper" switch (Connections, the Master Duel page or the
Island; off by default), a mode you state each run (replay or practice; live help is disabled), a worker
that reads a pair of frames on mode selection, reset or request, your named decks (`data/tasks/master_duel.json`) and hand,
and `turn_note`, which `Prompter.gather_injections` adds only when your own message asks about a duel.

The reader sleeps between requests. The shared review path serializes lines and recovery for the web
and Island, with the most recent 20 results held in memory. The live result is cleared when the
position changes. Each read or solve checks a cancellation event before publishing. The optional apps
switch and `main.stop_games` stop and join the reader and close the OCR subprocess. The governor's
game mode shortens the first search to 500 ms, with a separate 400 ms recovery budget.
The authenticated host-only HTTP route is `/api/masterduel`. Use GET for status, POST with one action
(`read`, `analyse`, `cancel`, `lookup`, `refresh`, `deck`, `select_deck`, `hand`, `mode`, `enabled`,
`reset`, `teach`, `unteach`). The local Island uses `md_get`, `md_set`, `md_ask` and `md_cancel`.

## Card data

Import file: `{"source", "retrieved", "cards": [...], "banlists": [{"effective", "limits"}]}`.
`limits` maps card id to 0, 1 or 2.

Card: `id, name, kind` (monster, spell, trap), `subtype, level, rank, link, arrows, tuner, attribute,
race, archetypes, atk, def, text, verified, no_normal_summon, no_special_summon, summon, effects`,
plus two notes no rule reads: `confirmed_in_game, unmodelled`.

- `summon` (Extra Deck): `min, max, filter, require: [{filter, min}], tuners, different_names`.
- Effect: `id, type` (activate, ignition, quick, trigger), `spell_speed, location, when, phases,
  conditions, cost, early, target {zone, owner, filter, count, max, self_ok}, actions, opt, locks,
  mandatory, material_for`.
- `when`: normal_summoned, special_summoned, summoned, link_summoned, link_material,
  pointed_summoned, sent_to_gy, banished.
- Set cards are face-down in the Spell/Trap zone. A Trap Set this turn needs `early` costs.
- A waiting `mandatory` trigger is all that is offered, and the chain won't resolve without it.
- Actions may be `optional` ("you may") or carry `if` conditions checked as they resolve.
- `special_summon` flags: `negated` lasts while the monster stays on the field, `silent` bars its
  effects this turn only, `fill` repeats a summon until nothing more can be summoned.
- A `controls` condition with `from_extra` counts only monsters whose current stay on the field began
  with a summon from the Extra Deck. One read off the screen in a Main Monster Zone does not count
  unless the caller sets `Card.from_extra`; one in an Extra Monster Zone does.
- `opt`: `scope` copy or name; `counts` "use" (spent even if negated) or "activation" (given back
  when the activation is negated).
- `locks` apply on activation and also forbid activating after a summon they would have stopped.
  The `restrict` action applies when the effect resolves, even if an earlier part of it could not be
  done. Both last until the turn ends. `no_deck_add` can't be a lock: earlier adds are not recorded.
- A card that summons itself must still be where it was at activation. A resolving Spell or Trap is no
  choice for its own effect, and a filter never picks a face-down card.

The accepted conditions, costs, actions and filter keys are the tables at the top of `rules.py`.

## Flow

`rules.perform` takes a legal action; an effect becomes a chain link and `resolve_chain` resolves it.
`rules.interrupt(cards, state, kind)` adds an opponent response (negate_activation, negate_effect,
destroy, banish, negate_monster, droll, nibiru) and resolves. To replan, call `solver.solve` on the result.
Chain your own waiting triggers before reporting a response to them: reported on an empty chain, the
response means they were declined.

`solve` returns `stopped`: "complete", "deadline", "nodes", "depth" (lines cut at `max_depth`) or
"choices" (an effect had 64 choices, so more may exist). A deck card used after an unknown draw is said
in the line's limits, since it may be the card that was drawn.

## Not modelled

- Opponent's cards and turn: no simulation, no hand-trap prediction, no win probability.
- Traps activated from the hand. Only Traps and Quick-Plays are Set from the hand.
- Fusion, Ritual and Pendulum summons; Extra Deck summons by card effect; equip spells. The only
  token is the unusable one Nibiru leaves.
- Negating a summon; continuous effects; battle and damage beyond a `damage` action.
- "When ... you can" versus "if" timing (no missed timing). Triggers raised together may be chained
  in any order, mandatory ones first.
- Link arrows: only the user's own, only into Main Monster Zones; one Extra Monster Zone each.
- Card name changes and alternate names (copy limits count by id).
- At most 64 choices are listed per effect or summon type.
- Once-per-turn and restrictions cover the user only.
- Search: `max_depth` 20 and `max_nodes` 50000 besides the deadline.
