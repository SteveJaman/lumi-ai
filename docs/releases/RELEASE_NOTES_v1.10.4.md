# Lumi 1.10.4
December 26, 2026

This update makes Lumi and Lux much stronger in the Game Room, lets them see your drawings and gives matches a cleaner layout. There are no new models to download.

![The end of an Ultimate Tic-Tac-Toe match: Lumi beat Lux, and both seats say game brain](../../site/art/app/ultimate-1200.webp)
![The end of a Wonky Lines match with a fried egg, a spider web and a magic wand](../../site/art/app/wonky-1200.webp)

## Game Room
- **Game brain.** In ten of the twelve games, a small program made for that game now picks their moves while Lumi or Lux does the talking. It sees only what her seat can see. Trivia and Night Ferry are unchanged.
- Seats that use it say "game brain". Those matches are counted separately and earn no achievements.
- To let them think for themselves again, change it for one match or for all of them under Settings in the Game Room.
- **Chess.** Uses Stockfish if you have it installed ([guide](../game-room-licensing.md#optional-stockfish)). Without it, Lumi's own weaker engine plays.
- **Ultimate Tic-Tac-Toe.** A new, faster search beat the previous version 20 games to 0.
- **Wonky Lines.** Lumi and Lux now look at the drawing when they guess. They can also draw 264 things from memory.
- [Test results for every game](../game-room-evaluation.md#with-the-game-brain)

## Game Room layout
- A match fills the window as one panel with the players, the board and the chat.
- The next move no longer waits for a sister to finish a remark.
- Activities opens on the games. Minecraft has its own screen.

## Bug fixes
- Wonky Lines drawings never reached the model, so guesses were made blind.
- Screen awareness, which is off by default, had the same problem.
- Answers could hang for minutes when the graphics card was full.
- A model stuck while loading no longer blocks everything else.

## Known issues
- Guessing was tested on rough copies of the sisters' own drawings, not on drawings by people.
- Words they have not practised are still drawn poorly.
