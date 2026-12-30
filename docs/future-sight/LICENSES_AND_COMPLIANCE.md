# Licences and compliance

Not legal advice.

## Game terms

Konami's Terms of Use forbid automation, bots, hacks, mods and unauthorized third-party software, and
scraping ([RESEARCH.md](RESEARCH.md)). No clause names screen capture, and **no authorization was found**.
Using the helper with the game is at your own risk. Therefore: replays and permitted practice only, live
competitive help disabled, off by default.

The limit on live duels relies on what you say (the mode) and on words such as "ranked" or "tournament"
in the question. The code cannot tell what kind of duel is on screen.

## What the code does not do

No clicks or keys, memory reading, network packets or game files, and the app downloads nothing. It reads the
pixels of the one window titled and classed as Master Duel. Pictures are not saved or sent anywhere.

## Card data you fetch yourself

`scripts/future_sight_import.py` downloads the card list from masterduelmeta.com, a third party, only when you
run it. Its `/terms-of-service` page was read on 29 Dec 2026: it has only cookie and advertising text, nothing
on API use or reuse. That is not permission, and none was sought. Konami's Terms also forbid databases built by
systematically downloading its materials. Running it is at your own risk. The result, including card text,
stays in `data/master_duel/` (gitignored).

## Content

No card text, card art or card database is committed. Card names, stats and short paraphrases are in the
repository; names belong to Konami. Art fingerprints are numbers kept locally in `data/master_duel/`
(gitignored). No ProjectIgnis/CardScripts (AGPL-3.0) code was copied.

## Libraries (versions installed here)

| Library | Licence | Use |
|---|---|---|
| Pillow 10.4.0 | HPND | Picture handling |
| pywin32 312 | PSF | Window capture |
| psutil 7.2.2 | BSD-3-Clause | The benchmark only |
| Windows OCR | Part of Windows | Text reading |

Lumi itself is MIT licensed (`LICENSE`).

## Privacy

Kept in `data/tasks/`: your deck and the on/off choice. Kept in `data/master_duel/`: learned art numbers
and any database you import. Mode, hand and board are memory only. A guest, a stream or a shared place
gets no duel notes. When asked, the facts go into that turn's notes for Lumi's configured model.
