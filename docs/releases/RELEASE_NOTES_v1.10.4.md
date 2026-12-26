# Lumi v1.10.4

Lumi and Lux learned to play.

It uses the same model as 1.10.3, so there is nothing new to download.

## They play to win

- **A game brain.** In ten games a program made for that game now picks their moves from what their seat can see, and Lumi or Lux does the
  talking: Chess, Ultimate Tic-Tac-Toe, Battleship, Liar's Dice, Card Chaos, Word Battle, Word Agents, Puzzle Defusal, Mystery Detective
  and Wonky Lines. Her seat says "game brain", and those matches are counted apart and earn no achievements.
- **You choose.** For one match, or for all of them under Settings in the Game Room, they can think for themselves as before.
- **Wonky Lines works now.** The drawing never reached their model, so they guessed blind. Now they look at it, and they know 264
  things to draw by heart.
- **Ultimate Tic-Tac-Toe** got a much faster search. It beat the one before it 20 to 0.
- **Chess** uses Stockfish if you have it ([how to add it](../game-room-licensing.md#optional-stockfish)). Without it, Lumi's own engine plays, which is
  far from a grandmaster.

[How well they play](../game-room-evaluation.md#with-the-game-brain).

## A calmer Game Room

- A match fills the window and grows with it, as one panel with the players, the board and the chat.
- The next move no longer waits for a remark.
- Activities shows the games first. Minecraft has its own screen.

## Fixed

- With the graphics card overfull, answers could hang for minutes. Lumi now makes room first.
- A model that got stuck while loading no longer holds everything up.
- Screen awareness (off by default) described windows without seeing them, for the same reason as in Wonky Lines.

## Good to know

- Their guesses were tested on rough copies of their own drawings, not on drawings by people.
- A word they haven't practised is still drawn by the language model, and that's still weak.
- In Trivia and Night Ferry they always think for themselves.
