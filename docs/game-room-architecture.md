# Game Room: how it's built

`modules/gameroom/` and `web/gameroom/`. No framework was added. boardgame.io was considered: it's a Node server with its own
state, lobby and storage, and wouldn't know Lumi's models, voice, logins or permissions. The rules, players and computer
opponents are plain Python with the standard library; pictures for the drawing game use Pillow, already installed.

```
page, guest page, voice, sister, computer
                 |
          Match.act(seat, action)        room.py: the only place a move becomes real
                 |  rules check it on a copy
        Game.play(state, ...)            games/<id>.py: pure rules, state is plain JSON
                 |
     store.py (SQLite)  ->  Game.view(state, seat)  ->  whoever sits there
```

| File | What it does |
|---|---|
| `core.py` | the contract of a game (`Game`), options, events, the registry |
| `games/` | the twelve games, their engines, word lists, questions and cases |
| `room.py` | matches: turns, clocks, pausing, saving, rematches, leaving, talk |
| `mind.py` | a sister's move, her remarks, her own ideas for a match: every model call |
| `store.py` | matches, moves, lines; leaderboard, achievements and `facts()` from the rows |
| `night.py` | Game Night, league, knock-out |
| `auto.py` | what they start themselves; off unless allowed |
| `voice.py` | spoken and typed commands and moves, by rules |
| `recall.py` | what the chat knows about matches |
| `guests.py`, `routes.py` | invitations and the web API |
| `web/gameroom/table.js` | the table; `games/<id>.js` draws one game; `page.js` the lobby; `play.html` the guest page |

## Hidden information

`Game.view(state, seat)` is all that ever leaves the state, for people, sisters, computers and people watching alike. Events
can be meant for certain seats only (`to`). Tests walk through whole matches and look for hidden things in every seat's view.
A sister's prompt is built from her view, so she can't know what she shouldn't; what she says is dropped if it has one of
`Game.secrets()` in it, before or after her move (the word she's drawing, or the one she's just guessing in a race). When Lumi plays Lux and nobody at the table is a person, you may look into
their hands; the setting is on the match, and only this PC gets it.

Computer opponents get the same view. One exception, and the rules say so: in Trivia they look the question up in the bank
and "know" it with a chance that depends on the level.

## A sister's turn

One call: her character, the rules, what's happened lately, what she sees (`brief`, worked out in plain facts because a 12B
model is bad at counting and geometry), her own plan from last time, and maybe room for a remark. She answers WHY, MOVE, SAY.
The rules check the move; a refused one is explained, twice at most. How each move came about is stored with it: `own`,
`helped`, `fumble` (drawn blindly from the legal moves), `lent` (the easy computer moved for her; not her own record then), `bot`, `hand`, `voice`, `time`.

Remarks and reactions are rolled for by code (how big was the moment, how long since the last one) and written by her. Nothing is
scripted. A remark is dropped when it claims an end that hasn't come, a false fact the game can check, a secret, or what was
just said. There's no model call while it's a person's turn, and none for a computer opponent.

The calls go through `resource_governor.in_background`: your conversation comes first. If Ollama doesn't answer, the match
pauses and says why.

## Security

- `/api/gameroom*` needs your login; changes need the CSRF token and an allowed origin. From your phone you can play; settings,
  deleting, looking into hands and invitations only work on this PC.
- `/api/play` is for guests: a key with 192 random bits, kept only as a hash, sent in a header, carried behind the `#` of the
  link so it isn't in server logs. It opens one table. A guest can sit, act, say something and leave.
- Everything from outside is checked by the rules for type, size and turn; the score is never sent by a page. Each person has a
  budget of bytes and lines per match, and one answer to table talk is pending at a time.
- A guest's name can't be, or look like, Lumi, Lux, you or somebody already at the table, and is fixed once they sit.
- Game Night can only be steered from this PC or by whoever started it; invitations to you are answered on this PC.
- What people write at the table is quoted to a sister as talk. She has no tools at the table and none of your memories.
- Only your own messages are read as commands: not Discord, viewers, web pages or game events.
- In-game lies stay in the match. The chat is told results from the records, never bluffs, plans, hidden hands or anything written at a table.
- Nothing can be bet or bought.

## Adding a game

Write `games/<id>.py` with a `Game` subclass and `GAME = ...`, `web/gameroom/games/<id>.js` and `.css`, and tests.
`tests/test_gameroom_games.py` picks it up by itself. `scripts/gameroom_dev.py` runs the real page and rules without Lumi;
`scripts/gameroom_play.py` plays matches with the real model.

## For v1.10.3

`store.facts(player, game, against)` returns what happened as sentences; `Room.on_over` is called after every finished match.
Character memory should read these and not keep its own copy.
