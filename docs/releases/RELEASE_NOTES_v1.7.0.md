# Lumi v1.7.0

Lumi answers sooner, uses less memory and makes more room for your games. Nothing is removed and her personality is the same.

The numbers come from one PC (RTX 2080 Ti, 11 GB) and will differ on yours.

## Changed

- **Sooner first word.** In a long chat with her model loaded, the first word took 0.6 s instead of 2.8 s.
- **She gets ready while you talk or type**, so there is less waiting when her model isn't loaded yet. Nothing is said,
  saved or done until you send it. Not in games or agent mode.
- **Less memory at rest.** Lumi herself uses about 1.0 GB instead of 2.5 GB. The desktop Island adds about 0.6 GB.
- **Steadier games.** In a full-screen game her idle models leave the graphics card. While she writes, part of her model
  runs on the processor: in Master Duel, 107 frames a second instead of 92 and about a quarter of the stutters. That
  takes more processor time, and replies are about half as fast in Gaming Mode when no game is busy. PCs with fewer
  than 6 cores keep the old way.
- **Models leave the graphics card** after you've been away for 15 minutes, and come back by themselves.
- Memory work in the background no longer holds up a reply.
- The desktop pet no longer keeps the graphics card busy.

## New

- `!perf` shows the processor, memory and models Lumi is using right now.

## Fixed

- She makes things up less often when you ask about your own life and never told her. She can still get it wrong.
- Hard questions no longer come back as just "...".

## Switches

`LUMI_GOVERNOR=0`, `LUMI_GAME_SHARE=1`, `LUMI_GET_READY=0` and `LUMI_PROMPT_CACHE=0` bring back the old behaviour one by
one. How it was measured, and what isn't tested yet: [performance.md](../performance.md).

Full list: [CHANGELOG.md](../../CHANGELOG.md).
