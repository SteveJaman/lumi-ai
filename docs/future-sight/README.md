# Future Sight

Community combos and counters for Yu-Gi-Oh! Master Duel decks, when you ask. Off until you switch it on. It does not
look at the game: no screen reading, clicks, keys, memory, packets or game files, and no help in a live competitive
duel.

## Using it

- **Master Duel page:** search a deck type or a card as you type ( / jumps to the box), then work from the tabs:
  Overview, Combos (a filterable list beside a step by step walkthrough with its alternative routes), Counters and
  choke points, Spreadsheets (imported rows can be searched, renamed and deleted) and Saved (favorites, bookmarks,
  recent searches and views). A card opens its facts and picture in a side panel (a sheet on a phone), and Ask Lumi or
  Ask Lux answers about what is selected. It also follows what you last asked in chat.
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

## Card facts and pictures

From the [YGOPRODeck API v7](https://ygoprodeck.com/api-guide/), only when a card is shown, one card at a time, and
only for cards a saved guide names (so only public card names are ever sent). Its guide asks users to keep what they
fetch and not to hotlink pictures, and limits requests to 20 a second; Lumi keeps both and sends at most 10. Card
names, text and art belong to Konami: the local copy is for your own screen, is never committed, and is not shipped
with Lumi. No licence to redistribute them was found. These terms were not re-read online for this version.

## What is kept

`data/master_duel/guides/` (not committed): card names, labels, impact, steps and short excerpts of notes, with the
retrieval date. No card text or art. At most 40 decks; the oldest is dropped. If the site is down the last good copy
stays. `data/master_duel/cards/` (not committed): the facts of at most 1,500 cards and at most 800 pictures.
`data/tasks/future_sight.json`: the deck and tab you were on, the combo per deck, favorite decks, bookmarks, recent
searches and recently viewed guides.

Code: `modules/master_duel_app.py`, `modules/master_duel/` (`guides.py`, `decks.py`, `answers.py`, `structured.py`,
`cards.py`, `library.py`), `web/master_duel_page.js`, `web/master_duel_view.js`, `web/future_sight.css`. The routes
and data shapes are in [api.md](api.md).

The earlier rules engine, solver, screen recognition and duel log are kept at the git tag `future-sight-advanced`
for a later project.
