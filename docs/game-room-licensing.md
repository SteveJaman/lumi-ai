# Game Room: where everything comes from

Lumi is MIT-licensed, and so is everything in the Game Room. No package, font, picture, sound, word list or question bank was
added from anybody else.

| Part | Source |
|---|---|
| Rules, boards, dealing, computer opponents, solvers | written for Lumi, Python standard library |
| Chess engine (`_chess_engine.py`) | written for Lumi; no code from python-chess (GPL-3.0) or Stockfish (GPL-3.0) |
| Pictures for the drawing game | drawn by the page as strokes; turned into an image for Lumi's model with Pillow, which Lumi already used (MIT-CMU licence) |
| Game art, chess pieces, cards, dice, box, masks | original line work in `web/gameroom/` |
| Lumi's and Lux's faces | the project's own stickers |
| Sounds | made in the browser with Web Audio; no recordings |
| Words (Word Battle, Word Agents, Wonky Lines), mysteries, roles | written for Lumi |
| 480 trivia questions | written for Lumi from general knowledge; checked twice by a language model, not by an outside source, so a mistake is possible |

## Names and looks

The rules of a game can be used by anybody; names, artwork and texts of commercial editions can't. So the games that resemble a
commercial one have their own name, cards, words and look: Word Battle, Card Chaos, Word Agents, Puzzle Defusal, Wonky Lines and
Night Ferry. You can say "Wordle" to Lumi and she'll understand; the page doesn't use the name.

## Optional: Stockfish

If you have Stockfish installed yourself (on PATH, or `LUMI_STOCKFISH` set to its file), chess offers a fourth, "master" level.
Lumi starts it as a separate program and talks to it over UCI. It isn't bundled, downloaded or linked. When it's there, the sisters' game brain uses it for chess too.

## Looked at and not used

boardgame.io (MIT; a second server with its own state and lobby), python-chess and Stockfish (GPL-3.0; not compatible with
shipping them inside an MIT project), published Wordle and Scrabble word lists (unclear or restrictive terms).
