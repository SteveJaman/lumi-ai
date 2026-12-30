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

No clicks or keys, memory reading, network packets or game files, and the app downloads nothing by itself (the
one download it offers is a guide you ask for, below). It reads the pixels of the one window titled and classed
as Master Duel. Pictures are not saved or sent anywhere.

## Card data you fetch yourself

`scripts/future_sight_import.py` downloads only when you run it, or reads files you saved
(`--cards-file`, `--banlist-file`). The results, including card text, stay in `data/master_duel/` (gitignored).

| Source | What | Terms as found (30 Dec 2026) |
|---|---|---|
| YGOPRODeck API | Card list, default | Free API; asks callers to store data locally and not to hotlink images. No images are fetched. |
| yaml-yugi-limit-regulation | Master Duel forbidden and limited list | Unofficial list, marked UNVERIFIED in the database. The yaml-yugi code is AGPL-3.0; none is used. |
| masterduelmeta.com (`--masterduelmeta`) | Card list, only when asked for | `/terms-of-service` (read 29 Dec) has only cookie and advertising text. That is not permission, and none was sought. |

None of these is Konami. Konami's Terms forbid databases built by systematically downloading its materials;
running the importer is at your own risk. Deck lists for the meta snapshot are pasted in by you; nothing is
fetched or scraped for it.

Counters and combos: the Master Duel page button, or `python -m modules.master_duel.guides "Maliss"`, asks
masterduelmeta.com's API for one deck type. Only card names, combo titles, short labels and impact ratings are
kept, in `data/master_duel/guides/` (gitignored); card text, authors and their notes are dropped. These are
player submissions, unverified, and given to the model as data, with the site named. The same terms note as
above applies; none of it is committed or shared.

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
any database you import, the guides you fetched and your meta snapshot. Mode, hand and board are memory only. A guest, a stream or a shared place
gets no duel notes. When asked, the facts go into that turn's notes for Lumi's configured model.
