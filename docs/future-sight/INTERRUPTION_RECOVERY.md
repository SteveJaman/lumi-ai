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

Costs stay paid. A response on an empty chain means your waiting triggers were declined.
Tested points: [MALISS_COMBO_GRAPHS.md](MALISS_COMBO_GRAPHS.md#interruptions).

## In the running helper

Much less. With its answer it tries **one** thing ahead of time: the first effect of the best line is
negated, and it says which line remains.

**Not built:** a way to tell the helper that something happened. The page, Island and chat cannot report
a response or a play already made (the page can note Graveyard and banished cards), so it cannot fully
replan from the real position.
