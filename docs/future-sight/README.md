# Future Sight (Master Duel helper)

An optional helper that looks over Yu-Gi-Oh! Master Duel **replays and practice duels** when you ask. It
never touches the game, calls no extra model and is off by default. Live competitive help is disabled.

**State on 29 Dec 2026: tried once on the real game, in one Solo duel at 1920x1080.** It read LP and
phase there. The app cannot yet
learn what field zones look like, so it does not read your board (see
[KNOWN_LIMITATIONS.md](KNOWN_LIMITATIONS.md), first item).

## Use

1. Switch on "Master Duel helper" (Connections page, Master Duel page or Island).
2. Say what you are looking at: replay or practice. This is not remembered after a restart.
3. Import your deck list and type the cards in your hand.
4. Ask Lumi (lines and recovery) or Lux (risks).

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
