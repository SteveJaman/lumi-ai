# Interruption recovery

## In the engine

`rules.interrupt(cards, state, kind, uid=None)` puts the response on the chain and resolves it; then
`solver.solve` on the new state gives the recovery.

| `kind` | Stands for |
|---|---|
| `negate_activation`, `negate_effect` | A counter, Ash Blossom |
| `destroy`, `banish` | Removal of one card |
| `negate_monster` | Effect Veiler, Infinite Impermanence (not its column) |
| `droll` | No search or draw for the turn |
| `nibiru` | Field wiped, a Token left (needs 5 summons) |
| `lancea` | No card can be banished for the turn |

## The opponent's hand traps

`rules.HAND_TRAPS` says for each what it answers and what it does; `rules.responses` lists when it can be used,
`rules.respond` uses it. **Written from paraphrases, never checked in the game.** Your own copies of these
cards stay unsupported.

| Trap | Used when | Not modelled |
|---|---|---|
| `ash_blossom` | The top effect takes from the Deck to the hand or field or Graveyard, or draws | |
| `ghost_belle` | The top activation moves a card out of a Graveyard | |
| `ghost_ogre` | A monster, or a card already on the field, activates there: it is destroyed, the effect goes on | |
| `effect_veiler` | Main Phase, against your face-up monster | |
| `infinite_impermanence` | Against your face-up monster | Its column |
| `droll_and_lock_bird` | After a card was added from your Deck to your hand | |
| `nibiru` | Your fifth summon or later | The Token's stats |
| `artifact_lancea` | Any time | Where it can be used from. Not in `MALISS_KNOWLEDGE.md`: general knowledge |
| `mulcharmy_fuwalos`, `_purulia` | They have no cards on the field | Nothing is negated; summons are counted as draws |

Each once-per-turn trap is used once. Negating a Summon is not modelled.

`archetypes/maliss/analysis.py` (`analyse`) plays out the best line going first or second, then applies the
chosen traps, each at its first chance (or a later one asked for) and searches again with 0.45 s. That is not
their best timing. It also takes an unexpected card or a missing copy, reports what goals stay met, direct
damage and lethal, and for Mulcharmy the weaker boards that give fewer draws.

Costs stay paid. A response on an empty chain means your waiting triggers were declined.
Tested points: [MALISS_COMBO_GRAPHS.md](MALISS_COMBO_GRAPHS.md#interruptions).

## In the running helper

Much less. With its answer it tries **one** thing ahead of time: the first effect of the best line is
negated, and it says which line remains. `analyse` is **not wired into the helper**, the page or chat.

**Not built:** a way to tell the helper that something happened. The page, Island and chat cannot report
a response or a play already made (the page can note Graveyard and banished cards), so it cannot fully
replan from the real position.
