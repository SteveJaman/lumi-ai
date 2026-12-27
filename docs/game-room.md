# The Game Room

Twelve games you can play with Lumi, Lux, computer opponents and people you invite, or watch them play. Open **Activities**
in the web app. Minecraft is on the shelf too and opens on its own screen.

| Game | Players | Kind |
|---|---|---|
| Chess | 2 | every rule, clocks, a look back at the turning points |
| Word Battle (`wordle`) | 1 to 4 | race, take turns, or solve together; daily word or unlimited |
| Liar's Dice | 2 to 6 | hidden dice, bids and bluffs |
| Card Chaos | 2 to 8 | get rid of your cards; teams possible |
| Wonky Lines (`drawing`) | 2 to 8 | draw, guess, or pass it down the line |
| Puzzle Defusal | 2 to 3 | co-op: one sees the box, the others have the rule book |
| Word Agents | 2 to 8 | one-word clues for your side's secret words |
| Battleship | 2 | hidden fleets |
| Ultimate Tic-Tac-Toe | 2 | nine boards at once |
| Trivia Showdown | 1 to 8 | original questions in twelve categories |
| Mystery Detective | 1 to 4 | a new case each time, always solvable |
| Night Ferry (`social`) | 5 to 9 | secret roles, talk, votes |

A match fills the window: the sidebar steps aside, and the board, cards and text grow or shrink with the window (`fit()` in
`web/gameroom/table.js`). **Hide chat** gives the board more room and **Full screen** hides the browser too. On a phone the page scrolls.

## Starting a match

Pick a game and who plays: you, Lumi, Lux, computers (easy, medium, hard) or a free seat for a guest. You don't have to play:
"Lumi against Lux" is a match to watch, and a sister who isn't playing can watch with you and comment.

Or say it, or type it in the chat:

- "Lumi, play chess with me." "Lux, challenge Lumi to Wordle." "Both of you play against the hardest bot."
- "Pause the game." "Resume the game." "Stop the game." "Start a rematch." "I want to join the next round."
- "Let's have a game night."
- your move, when it's your turn: "knight to f3", "four fives", "B7"
- `!game <any of these>` when you want to be sure it's read as a command

A sentence only counts as a command when every word in it belongs to one, so talking about games stays talking. "Pause" and
"continue" need the word game or match, and giving up a chess game takes "I resign". A guest or somebody watching can't take
over: "I want to join" only gives you a free seat.

## How they play, and you can always tell which

- **To win, with her game brain.** The usual way in chess, Ultimate Tic-Tac-Toe, Battleship, Liar's Dice, Card Chaos, Word
  Battle, Word Agents, Puzzle Defusal, Mystery Detective and Wonky Lines. A program that only plays that game picks the move from what her
  seat can see, and Lumi or Lux does the talking, the way a separate program can play a rhythm game for a streamer's AI. Her seat
  says "game brain", the leaderboard keeps these matches apart, and they earn no achievements. In Wonky Lines it draws the 264 things it
  has practised (`_drawing_art.py`, `_drawing_more.py`) and guesses with her eyes: she looks at the picture and picks from the words that still fit the category and
  the letters. A word it never practised, and the sentences of a telephone chain, are her own. The model isn't asked for moves, so
  she's quick and the match goes on while she looks for words. A puzzle you solve together (Word Battle or Mystery in "together")
  stays with her own thinking, or it would be over before you've read it. In chess it uses Stockfish when you have it
  ([how to add it](game-room-licensing.md#optional-stockfish)); without it, Lumi's own engine, which is a decent club player and no grandmaster.
- **She thinks for herself.** The usual way in trivia and Night Ferry, and everywhere else if you choose it for a match
  or under Settings ("How Lumi and Lux play"). Gemma 4 12B sees what her seat sees and picks a move. She makes mistakes. If she can't find a
  legal move in three tries, one is drawn at random, or, where that's impossible (a drawing), the easy computer moves for her.
  The match says which, and a match with a computer's move in it isn't counted as her own.
- **Assisted.** She also sees advice from an engine or solver, and still decides. You pick this per match; the table, the move
  list and the leaderboard show it. An assisted win never counts for her own record or achievements.
- **Computer opponent.** Biscuit (easy), Rook (medium) and Vector (hard) are ordinary programs. No language model.

A program never plays in her place without you being told.

## Game Night

Pick games, players and the form: everybody at one table, everybody meets everybody, or knock-out. A win is three points, a
draw one. There's a 20-second break between games; start the next at once, pause or end the night whenever you like. In a break
one of them may say what she'd rather play next. It only happens if you press the button. A drawn knock-out match is decided
by lot.

## Inviting somebody

Start a match with a free seat and press **Invite**. The link works for one day, for that table and its rematches. Your guest
gives a name and plays in the browser. They see that table and nothing else: no chat, no memories, no other match, no
settings. Take a link back under **Settings**. People outside this PC can only open it if Lumi has an address outside
([remote-access.md](remote-access.md)); behind Cloudflare Access, `/web/*` and `/api/play` need a bypass rule for guests.

The sisters use the chat's own model, one short call per move. If it isn't loaded yet, the page says "waking up…" (5 to 10 seconds);
a load that hangs, which happens when the graphics card is nearly full, is started over after 20 seconds with a little less on the card. The model gets ready while you make the first move, a move with
no choice (nothing fits, so draw) needs no call, and she thinks while the last line is still being spoken. With a full-screen PC game
in front, Lumi gives the graphics card to that game, so the sisters answer more slowly; the Game Room's own full screen doesn't count.

## What they do by themselves

Both switches are **off** until you turn them on (Settings in the Game Room, on this PC only):

- **They may play by themselves**: matches with each other or the computer, when it's quiet.
- **They may ask you to play**: now and then while you're at the PC. After a no, not again for four hours.

Neither happens in Gaming Mode, a call, Do Not Disturb, while a game has the screen, or when "Talk to each other" is off. A match
they had going then pauses, and goes on when it's quiet again. It also pauses when you turn the switch off. Table
talk (quiet, now and then, a lot) and whether it's spoken are separate settings.

## What they learn from past matches

When a match begins, a sister who plays by herself gets at most two sentences counted from her own finished matches of that
game (`modules/gameroom/lessons.py`): where an opponent's ships were, how often she was right when calling somebody a liar, her
strong and weak trivia subjects, the word she always opens with, the lock that went wrong most, how her chess losses ended. Code
counts them; the model doesn't write them. One match is never enough, matches played by the game brain or with an engine's
advice don't count, and she only hears about what everybody at that table had seen.

What she knows about an opponent is for a match with them, once they have played twice; against anybody else she gets the count over
everybody so far, said that way. Beside it stands what this match has shown ("your 4 shots at the edge hit 0 times"), and the note
says people change their ways: a hint, never an order.

## Records

Every finished match is kept in `data/tasks/gameroom.db`: who played, every move, how it was decided, the result. The
leaderboard, streaks and achievements are worked out from that. Lumi and Lux read it when you talk about games, so "who won last
night?" has a real answer. Stopped matches don't count. Delete one match or everything under **Records**.

After a restart, matches that were going are there again, paused. If you leave the page on your turn, the match waits for you.

`LUMI_GAMEROOM=0` turns the Game Room off.
