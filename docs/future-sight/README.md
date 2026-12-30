# Future Sight (Master Duel helper)

An optional helper that looks over Yu-Gi-Oh! Master Duel **replays and practice duels** when you ask. It
never touches the game, calls no extra model and is off by default. Live competitive help is disabled.

**Development integration for 1.12.0.** Detection checks Steam app 1449850 and the executable that owns
the game window. The reader trusts only taught zones and explicit observations. See
[KNOWN_LIMITATIONS.md](KNOWN_LIMITATIONS.md) and the [takeover handoff](HANDOFF.md).

## Use

1. Open Activities → Master Duel, the Steam game page, or Island → More → Duel. Turn on Future Sight.
2. Select a replay or permitted practice session. Selecting a mode requests a pair of frames. Use Read
   screen for another observation. The mode resets at restart. Only use this with a permitted session.
3. Import or select a named deck, enter the hand and teach visible zones. The card database is optional.
   Reload reads local data again. No network update runs from the app.
4. Ask Lumi for routes and recovery or Lux for risks. The Island ask also requests a new read. In chat
   or voice, try “What line should I play with this hand?” or “Read my board and show a combo.”
5. Check uncertainty and review history. A changed position cancels stale work. Off clears the session
   and stops the reader, retaining saved decks and local fingerprints.

## Documents

| Document | About |
|---|---|
| [ARCHITECTURE.md](ARCHITECTURE.md) | Parts, card data format, flow |
| [RESEARCH.md](RESEARCH.md) | Sources checked and what they allow |
| [MASTER_DUEL_RULES.md](MASTER_DUEL_RULES.md) | The game rules the engine models |
| [MASTER_DUEL_BANLIST.md](MASTER_DUEL_BANLIST.md) | The banlist data (unverified) |
| [CARD_KNOWLEDGE_SCHEMA.md](CARD_KNOWLEDGE_SCHEMA.md) | Card database and rule data |
| [CARD_INTERACTION_REFERENCE.md](CARD_INTERACTION_REFERENCE.md) | What is encoded per card |
| [DUEL_STATE_ENGINE.md](DUEL_STATE_ENGINE.md) | Board state and how it changes |
| [FUTURE_SIGHT_SEARCH_ENGINE.md](FUTURE_SIGHT_SEARCH_ENGINE.md) | The line search |
| [INTERRUPTION_RECOVERY.md](INTERRUPTION_RECOVERY.md) | Replanning after a response |
| [OPPONENT_INTELLIGENCE.md](OPPONENT_INTELLIGENCE.md) | Not built |
| [VISUAL_RECOGNITION.md](VISUAL_RECOGNITION.md) | Reading the game window |
| [MALISS_KNOWLEDGE.md](MALISS_KNOWLEDGE.md), [MALISS_COMBO_GRAPHS.md](MALISS_COMBO_GRAPHS.md) | Maliss research and coverage |
| [IMPLEMENTATION_PLAN.md](IMPLEMENTATION_PLAN.md), [PROGRESS.md](PROGRESS.md) | Done and left |
| [PERFORMANCE_REPORT.md](PERFORMANCE_REPORT.md) | Measured speed and memory |
| [VALIDATION_REPORT.md](VALIDATION_REPORT.md) | What the tests show and do not |
| [LICENSES_AND_COMPLIANCE.md](LICENSES_AND_COMPLIANCE.md) | Terms, licences, privacy |
