# Lumi 1.7.0
December 22, 2026

This update makes Lumi answer sooner, use less memory and leave more of the graphics card to your games. The numbers come from one PC with an RTX 2080 Ti.

## Performance
- **First word.** In a long chat it takes 0.6 seconds instead of 2.8.
- **Memory at rest.** Lumi uses about 1 GB instead of 2.5 GB.
- **Games.** In a full-screen game her idle models leave the graphics card. Master Duel ran at 107 frames per second instead of 92. Lumi's replies are slower while you play.
- She starts preparing while you type or talk. Nothing is sent until you send it.
- Models leave the graphics card after 15 minutes away and come back by themselves.
- `!perf` shows the processor, memory and models in use.
- [How this was measured, and how to turn it off](../performance.md)

## Bug fixes
- Lumi makes up fewer answers about your own life.
- Hard questions no longer come back as just "...".
