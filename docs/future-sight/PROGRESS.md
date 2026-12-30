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
- [x] Maliss research, knowledge DB + banlist (unverified), rules/state, solver, characters/web/Island
- [x] Benchmark (`scripts/future_sight_bench.py`) and documents; start at README.md.
  Targets missed: replan P95 1.7 s (500 ms), first look 420 to 510 ms (200 ms). Lookup with 13,000 cards: fixed, 1.3 ms (10 ms).
- [x] Untaught zones no longer block lines; they count as unseen.
- [x] Teaching step for zone art (the page's Field card); drawn pictures and saved ones.
- [x] Played a Solo duel to learn the screens; fixed covered fields, misread LP, whose turn it is and the
  opponent's Spell & Trap boxes, checked on 149 saved pictures (VALIDATION_REPORT.md).
- [ ] Teach and read a board live with those fixes.
- [x] Extra Monster Zones: read like the other zones once taught, yours or the opponent's. Boxes measured on
  one field; not tried live.
- [x] Graveyard and banished: not read from the screen. You type them, or add the card read in the detail panel.
- [ ] Read the Graveyard and banished lists themselves (needs saved pictures of the open lists).
- [x] What happened in the duel, from the open duel log, on request: turns, phases, headings and action words.
  Checked on one saved picture, not live. The position is not updated from it yet.
- [x] First look at the real game (one Solo duel, 1920x1080): LP and phase read after fixing the screen boxes
  and change check (VALIDATION_REPORT.md). Full Lumi suite: 6245 passed, 5 skipped, 0 failed, 6 known
  errors (no Minecraft token file in this worktree).
- [ ] Other resolutions, fields, phases and replays; frame rate; the Island menu on screen.
- Master Duel is installed on E: (Steam app 1449850).
- [x] Engine: Set cards, Traps, banishment triggers, mandatory trigger order; Maliss data, White Rabbit
- [x] Screen recognition (synthetic images only) and Opus legality review (5a4b59e)
  line and interruption replanning (branch team/fs-maliss; see MALISS_COMBO_GRAPHS.md). Unconfirmed in game.
