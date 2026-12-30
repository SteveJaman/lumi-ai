# Opponent intelligence

**Not built.** There is no prediction of the opponent's hand or deck, no archetype detection, no odds of
a hand trap, no opponent turn and no win probability. No opponent history is stored.

What exists:

- The opponent's LP, and cards in their Monster and Spell/Trap zones if those zones' art was taught.
- Targets on their side for your encoded effects. Their own effects never act.
- Responses that are reported to the engine ([INTERRUPTION_RECOVERY.md](INTERRUPTION_RECOVERY.md)).

Every line says it assumes no opponent response. The notes tell Lumi and Lux to give no odds.
