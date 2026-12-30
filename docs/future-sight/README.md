# Future Sight

Community combos and counters for Yu-Gi-Oh! Master Duel decks, when you ask. Off until you switch it on. It does not
look at the game: no screen reading, clicks, keys, memory, packets or game files, and no help in a live competitive
duel.

## Using it

- **Master Duel page:** search a deck type, pick the variant, read the Combos and Counters tabs, save and bookmark
  decks, refresh, open the original guide, paste a spreadsheet, Ask Lumi or Ask Lux.
- **Lumi Island:** the deck you are on, search, short combos and counters, Ask Lumi or Ask Lux, open the guide.
- **In chat or by voice:** "How do I play Maliss?", "What counters Artmage?", "Where should I interrupt them?",
  "Show me the steps", "What about Ash?", "Open the original guide", "Show me the counter spreadsheet". Lumi starts
  with combos, Lux with counters, from the same saved guide. If a name belongs to several decks you are asked which.

Answers are players' submissions, not checked against the rules. A reply that drops or changes one of the guide's
facts is replaced by the checked sentence. If the site has no combo or no counter for a deck, you are told so.

## Source and compliance

The guides come from [masterduelmeta.com](https://www.masterduelmeta.com/combos-and-counters), through the public,
undocumented endpoints its own page uses (`deck-types`, `counters`, `combos`, `spreadsheets`). The site's
`robots.txt` disallows only `/cdn-cgi/`. No statement giving permission was found. So one deck is fetched at a time,
only when you ask about it or press refresh, it is cached, nothing is crawled in the background, and every answer
links the original page. Text from the site is treated as data, never as instructions.

For spreadsheets only the author, date and tab and section names are kept (the site gives them no title or link of
their own). To have their contents, paste the text or CSV yourself; it is stored with the deck, name and date.

## What is kept

`data/master_duel/guides/` (not committed): card names, labels, impact, steps and short excerpts of notes, with the
retrieval date. No card text or art. At most 40 decks; the oldest is dropped. If the site is down the last good copy
stays. The deck you are on is in `data/tasks/future_sight.json`.

Code: `modules/master_duel_app.py`, `modules/master_duel/` (`guides.py`, `decks.py`, `answers.py`),
`web/master_duel_page.js`.

The earlier rules engine, solver, screen recognition and duel log are kept at the git tag `future-sight-advanced`
for a later project.
