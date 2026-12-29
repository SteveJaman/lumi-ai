# Future Sight: progress (branch dev/future-sight, worktree lumi-future-sight; never push or merge without approval)

## Fixed limits
- Player keeps all control: no clicks, keys, memory reading, packets, game files.
- Lumi/Lux silent unless asked. Optional and fully disableable (off by default). No new LLM.
- Live competitive assistance stays DISABLED (no authorization found). Replay and permitted practice only.
- No card text, card art or card databases committed. Local data lives under data/master_duel/ (gitignored).
- Never copy ProjectIgnis/CardScripts code (AGPL-3.0). Downloads need the user's yes first.

## Sources checked 2026-12-29
- Konami MD Terms of Use (updated 05/26/2025), legal.konami.com/games/yugioh_masterduel/terms/tou/mb_other/en/:
  Sec. 3 forbids "automation software, bots, hacks, mods or any unauthorized third-party software",
  designing/assisting such, scraping/data mining, and databases built by systematically downloading Materials.
  No clause names screen capture. Nothing permits it either.
- YGOPRODeck API (ygoprodeck.com/api-guide/): 20 req/s, store locally, no image hotlinking, no licence grant;
  card text and images are Konami's.

## Status
- [x] Phase 0 rules and sources
- [ ] Repo audit, Maliss research, knowledge DB + banlist, rules/state, solver, perception, characters/web/Island, benchmarks, docs
- Master Duel is installed on E: (Steam app 1449850).
- [x] Engine: Set cards, Traps, banishment triggers, mandatory trigger order; Maliss data, White Rabbit
- [x] Screen recognition (synthetic images only) and Opus legality review (5a4b59e)
  line and interruption replanning (branch team/fs-maliss; see MALISS_COMBO_GRAPHS.md). Unconfirmed in game.
