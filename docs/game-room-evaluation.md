# The Game Room: what was measured

How the twelve games were tested, how well Lumi and Lux play them, and what isn't good or isn't known. How to use it:
[game-room.md](game-room.md). How it's built: [game-room-architecture.md](game-room-architecture.md).

Two questions are kept apart here: do the **rules** hold (tests, no model), and does she **play** well (real matches with
Gemma 4 12B). A match counts only when it was played to its end by the real model; matches in the test files use made-up
answers and are not counted as play.

## Real matches

Played with `scripts/gameroom_play.py` on an RTX 2080 Ti with `gemma4:12b-it-qat`. "Random" is a move drawn for her after three
answers without a legal one. "Refused" counts answers the rules turned down (she gets to try again). Times are from her turn to
her move, in seconds.

### First and second set

| Game | Players | How it ended | Her moves | Random | Refused | Median | Worst |
|---|---|---|---|---|---|---|---|
| Ultimate Tic-Tac-Toe | Lumi, Lux | Lux won | 59 | 1 | 15 | 3.1 | 9.8 |
| Battleship | Lumi, Biscuit | Biscuit won | 56 | 34 | 115 | 7.1 | 10.7 |
| Word Battle | Lumi, Lux | Lumi won | 10 | 0 | 3 | 3.6 | 7.1 |
| Liar's Dice | Lumi, Lux, Biscuit | Lumi won | 25 | 0 | 0 | 3.7 | 5.0 |
| Trivia Showdown | Lumi, Lux, Rook | Lumi won, 2280 to 2150 | 20 | 0 | 0 | 2.7 | 3.8 |
| Card Chaos | Lumi, Lux, Biscuit | Biscuit won | 19 | 0 | 0 | 3.1 | 5.3 |
| Battleship, again | Lumi, Biscuit | Lumi won | 65 | 5 | 52 | 4.3 | 10.5 |
| Ultimate Tic-Tac-Toe | Lumi, Biscuit | Lumi won | 25 | 0 | 1 | 2.7 | 4.7 |
| Chess | Lumi, Lux | draw, too little left to mate | 91 | 0 | 1 | 3.2 | 6.0 |
| Word Agents | Lumi and Lux, two Biscuits | the Biscuits won | 17 | 0 | 0 | 3.0 | 4.8 |
| Mystery Detective | Lumi with Lux | solved in every part | 13 | 0 | 2 | 3.6 | 9.1 |
| Puzzle Defusal | Lumi with Lux | lost, out of time | 66 | 0 | 22 | 4.2 | 10.4 |
| Wonky Lines | Lumi, Lux, Rook | Rook 259, Lumi 218, Lux 147 | 112 | 1 | 24 | 2.8 | 22.4 |
| Night Ferry | Lumi, Lux, three Rooks | Lumi (stowaway) and a Rook won | 14 | 0 | 2 | 6.0 | 8.2 |

The first Battleship match is why the board is now written out cell by cell, and why a refused shot is answered with the cells
that are still free. Defusal, Word Agents and Wonky Lines had their instructions changed after this set too.

### Third set, after those changes

| Game | Players | How it ended | Her moves | Random | Refused | Median | Worst |
|---|---|---|---|---|---|---|---|
| Puzzle Defusal | Lumi with Lux | lost, three wrong settings | 14 | 0 | 3 | 3.1 | 7.1 |
| Word Agents | Lumi and Lux, two Biscuits | lost, touched the alarm | 10 | 0 | 0 | 1.8 | 3.6 |
| Battleship | Lux, Biscuit | Biscuit won | 53 | 5 | 34 | 2.7 | 7.8 |
| Chess | Lux, Biscuit | Biscuit won, checkmate | 49 | 0 | 2 | 2.1 | 4.1 |
| Chess, assisted | Lumi, Rook | Rook won, checkmate | 15 | 0 | 0 | 3.6 | 4.3 |
| Wonky Lines | Lumi, Lux, Rook | Rook won with 285 | 151 | 9 | 48 | 2.0 | 13.8 |
| Card Chaos | Lumi, Lux | Lux won | 48 | 0 | 0 | 1.7 | 3.1 |
| Liar's Dice | Lumi, Lux, Rook | Rook won | 38 | 0 | 0 | 2.1 | 3.3 |
| Ultimate Tic-Tac-Toe, assisted | Lumi, Vector | Vector won | 18 | 0 | 0 | 2.9 | 3.3 |
| Trivia Showdown | Lumi, Lux, Vector | Lumi won, 2740 to 2680 | 20 | 0 | 0 | 1.6 | 1.9 |
| Mystery Detective | Lux with Lumi | solved in every part | 16 | 0 | 7 | 2.4 | 5.0 |
| Night Ferry | Lumi, Lux, four computers | the passengers won, both sisters among them | 13 | 0 | 1 | 2.5 | 3.1 |
| Word Battle | Lumi, Lux | nobody found FURRY | 12 | 1 | 5 | 1.4 | 3.5 |

Part of this set shared the graphics card with another short test, so its times are not the best case.

### A Game Night

Three games in a row, Lumi, Lux and Rook, nobody at the keyboard: Rook won Word Battle (SPOIL), Lux won Trivia (2,690 to 2,600) and Liar's
Dice, and the night: Lux 6 points, Rook 3, Lumi 0. 72 moves by the sisters, none random, 4 refused.

### Games of their own

Half an hour with both of their own switches on and time pretending to pass faster: ten matches, all chosen by them. Lumi won three rounds of Card
Chaos against Lux; Lux beat Biscuit, the easy bot, at Word Battle twice and lost once; together they solved a mystery; Lux and Rook, the medium bot, drew for
each other (2 of 4 and 3 of 4 guessed) and were on a third round when the time was up. They said no as well: Lumi turned Lux down twice, so Lux
played a computer, and three rematches were declined. 3 of 403 moves were random, 25 refused. With the switches off, no match started in 33 pretend hours.

What it showed: in Card Chaos Lux keeps coming back to the same two complaints (a fluke, cheating). One remark ended in a stage direction ("*I look down
at..."); those are cut off now.

### Fourth set: advice taken more seriously

The note she gets with an engine's list now says that the list is best first and that anything not on it is worse.

| Game | Players | How it ended | Her moves | Random | Refused | Median | Worst |
|---|---|---|---|---|---|---|---|
| Chess, assisted | Lumi, Rook | Rook won, she resigned | 48 | 0 | 0 | 4.5 | 5.3 |
| Ultimate Tic-Tac-Toe, assisted | Lumi, Vector | Vector won | 23 | 0 | 0 | 3.9 | 4.9 |
| Puzzle Defusal | Lumi with Lux | lost, the same wrong setting three times | 49 | 1 | 24 | 4.0 | 7.7 |

In chess she played the first suggestion 26 times, another one from the list 14 times and her own idea 8 times. She was 2.3 pawns ahead at
move 17; three of her own ideas in a row took that to 5.3 behind.

Defusal showed three faults. Lux had the right page and everything Lumi had told her, and still asked back what the setting was; both then waited for
each other; and Lumi set the key ring to 5 three times. Now each of them is told when it's her turn to answer, and a setting that was already
wrong is refused without costing anything, for everybody.

Two more boxes after that change were lost as well. In the first, Lumi and Lux talked past each other about the order of the ribbons and used up all
three mistakes in half a minute. In the second they opened two of three locks, then lost count of the pictures that go by. The waiting is gone
(35 moves in 80 seconds, no random one). Working out a rule from somebody else's description is still too hard for this model.

## How well do they play?

Honestly: like a friend who knows the rules, not like a strong player.

- **Good:** Trivia (beat the hard computer), Mystery Detective (both cases right in every part), Liar's Dice, Card Chaos and
  Night Ferry. These are the best to play or watch with them.
- **Middling:** Word Battle, Ultimate Tic-Tac-Toe and Battleship. They win some against the easy computer.
- **Weak:** Chess. The moves are legal and have a reason, but they lose pieces to simple threats, and the easy computer beat Lux.
- **Weak together:** Puzzle Defusal has not been won yet, and Word Agents was lost twice to easy computers. They give clues that
  also fit the other side's words, and they touch one word too many.
- **Wonky Lines** drawings are simple and often recognisable, never pretty.

**Assisted play helps only as much as she listens.** In the first assisted chess match the engine's list was in front of her each turn
and she still played her own idea at two important moments ("the engine suggests a queen trade, but I'd rather keep my pieces on
the board"), and lost. Told more plainly what the list means she followed it more, was ahead for a while, and lost again after three ideas of her own. That is the point of the mode (she decides), but don't expect an assisted sister to play like the engine.

### With the game brain

Played on the rules alone, against the computer opponents, each side starting half the time. Small samples; except in chess, the
brain had a tenth to a fifth of its real thinking time.

| Game | Against | Won | Lost |
|---|---|---|---|
| Chess (Lumi's own engine) | medium | 4 | 0 |
| Chess (Stockfish 19) | medium | 2 | 0 |
| Chess (Stockfish 19) | hard | 3 | 0 |
| Ultimate Tic-Tac-Toe | medium | 12 | 0 |
| Ultimate Tic-Tac-Toe | hard | 5 | 0 |
| Battleship | medium | 16 | 5 |
| Card Chaos | medium | 23 | 7 |
| Liar's Dice | medium | 94 | 66 |

Ultimate Tic-Tac-Toe's brain has since become a compiled search (`_ultimate_fast.py`, about 139,000 games played out a second): it beat
the one in the table 20 to 0, both at a fiftieth to a fifth of their thinking time.

**Wonky Lines.** Until 26 December 2026 the picture never reached the model (it was sent in a shape Lumi's Ollama client drops), so the
sisters guessed blind and every result above for this game is from then. On rough black pen sketches made from the practised drawings, first guess right:

| | Blind | Seeing, on her own | Game brain | Game brain, half the sketch |
|---|---|---|---|---|
| Category and word length known | 3 of 37 | 30 of 36 | 35 of 36 | 29 of 36 |
| Only the category known | 1 of 32 | 23 of 30 | 25 of 30 | 19 of 30 |

A look takes about half a second. People's own drawings weren't part of this test.

In Battleship it needs 42.9 shots on average for a random fleet; hard needs 44.3 for the same fleets, medium 49.8. Dice and cards
keep the last three from being one-sided. The chess engine has no measured rating and isn't a grandmaster; Stockfish is.

## What they say

They speak in about one of ten turns, more in Trivia and Liar's Dice. From these matches:

> **Trivia.** Lux: "I'm about to blow past you, Lumi!" Lumi won, 2280 to 2150.
>
> **Liar's Dice.** Lux bid nine 4s, and there were nine. Later Lumi: "Nice going, Lux. You were dreaming a bit too big."
>
> **Chess.** Lux: "Too slow, Lumi! My king's going for a snack."
>
> **Mystery Detective.** Lumi: "Let's see if the lab can give us the final piece of the puzzle, Lux."

A remark is checked against the match before it's said: claiming a win, a move or a score that isn't so is dropped. The check
looks for patterns, so an odd phrasing can get past it. In the first set some remarks carried a stray sign or half a thought
about the next move; that is filtered now. They still like the words "bold" and "aggressive" too much.

## The computer opponents

From matches between programs, no model.

| Game | Result |
|---|---|
| Chess | each level beat the one below it in every test match |
| Battleship | hard beats medium in 75% |
| Liar's Dice | medium beats easy in 82% |
| Card Chaos | the stronger of two levels wins about 70% |
| Trivia | hard against easy 76 to 4 |
| Word Agents | hard against easy 57 to 3 |
| Word Battle | finds the word in 84% (easy), 99.3% (medium), 100% (hard) |
| Mystery Detective | hard solves 19 to 20 of 20 |
| Puzzle Defusal | of 40 boxes with three locks: easy 29, medium 39, hard 40; with seven: 9, 32, 40 |
| Night Ferry | snuffers win 46 to 54% between medium computers; hard snuffers are no better than medium ones |
| Wonky Lines | guess 34%, 54% and 87%. They go by the letters and hints shown; they can't see the picture |

## Rules and secrets

- 11,767 states in which only a hidden thing was changed (cards, dice, roles, fleets, words): what the other seats see never
  changed.
- Chess move counts match the published numbers on six positions; Word Battle colours agree with a second implementation on 20,000
  pairs; the dice odds are within 0.005.
- About 18,300 pieces of junk sent as moves: none accepted, none crashed a match.
- Saving, restoring, pausing, leaving and coming back, time-outs, voice commands and the invitation keys have tests of their own.

## What it costs

| | Measured |
|---|---|
| Video memory in use on the whole card during matches | 9.5 to 10.5 GB of 11 (the model is loaded for chat anyway) |
| Memory of the process that runs the matches | 49 to 72 MB |
| Processor time per match | 0.1 to 6 s; assisted chess 20 to 63 s, assisted Ultimate 50 to 63 s |
| Her time to move, median | 1.4 to 4.3 s in most games, 6 s in one Night Ferry match |

The model isn't asked anything while a match waits for you, and matches she starts herself don't start in Gaming Mode, a call or
Do not disturb.

## The test suite

The whole suite on v1.10.3, in a clean copy: 5,574 passed, 4 skipped (optional installs), 0 failed. v1.10.2 before it: 4,783 passed, 4 skipped.

## Not tested, and known limits

- Frame rates of a real game running beside a match were not measured.
- Drawing and dragging were tried with a mouse and with a phone-sized window, not with a finger on a real phone.
- Spoken moves were tested as text and through the command reader, not with a real microphone and accent.
- An invited guest was tested from this PC, not over the internet.
- Stockfish support was only tested with a stand-in program. Without Stockfish the built-in engine advises.
- The trivia questions were written for this and 110 of 480 were checked by a second review, which found no mistake. They
  weren't checked against an outside source, and they repeat after a while.
- Battleship squares are about 29 pixels wide on a phone, and Card Chaos with a very large hand scrolls sideways there.
- In Card Chaos with stacking, whether a player answers a "draw two" shows if they had one, as at a real table.
- Her thinking time runs on her own chess clock.
- Free text in Night Ferry and Defusal is only simply understood by the computer opponents.
- One evening of matches per game is a small sample. "Good" and "weak" above are impressions from it, not a rating.
