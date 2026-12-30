# Future Sight backend API (1.12.2)

For the web page and the Island. Code: `modules/master_duel_app.py`. All routes need a signed-in request from this PC
(401 / 403 otherwise). `POST` also needs an allowed Origin and the CSRF token. Every route except `GET /api/masterduel`
answers 400 `{error}` while Future Sight is off (the image route answers 404).

Text from the guide and card sites is untrusted: put it in the page with `textContent`, never as HTML.

## Ids

| Thing | Id |
|---|---|
| deck | slug of its name (`white-forest-azamina`). Requests take the deck **name** |
| card | letters and digits of its name (`pebblepup`) |
| combo | 10 hex characters from title, opening and steps; survives a refresh unless those change |
| step / branch | `<combo>.s3` / `<combo>.a1` |
| counter / choke point | `counter:<card>` / `chokepoint:<card>` |
| pasted spreadsheet | 10 hex characters of its name (changes on rename) |

A **card reference** is `{id, name, label, link}`. `link` joins it to the next card: `arrow`, `plus`, `equals`, `or`
or `""`.

## GET

### `/api/masterduel`
What it returned before (`on, deck, saved, guide, imports, link, source`), plus, while on:
- `library`: `{deck, tab, combos: {deckName: comboId}, favorites: [deckName], bookmarks: [{kind, deck, id, title}],
  searches: [text], viewed: [{deck, at}]}`, newest first.
- `focus`: `null` or `{deck, kind, combo, step, card, at}`, what the last **chat or voice** answer was about. `at` is a
  timestamp; highlight when it changes. `kind`: `combo, steps, counter, card, sheet, guide`.

### `/api/masterduel/suggest?q=&limit=10`
Local, no network, records nothing. Debounce and abort the previous request on the client. `limit` 1-20.
`{query, catalog, suggestions: [{id, name, match, saved, favorite, variants: [name], card: {id, name, image} | null}]}`
- `match`: `exact, alias, prefix, word, contains, fuzzy`, in ranking order.
- `catalog: false`: the deck list isn't saved yet (switching on or a POST `search` gets it).
- `card` (thumbnail) exists only for saved guides with combos. Variants are separate entries; never pick one for the
  user. The source gives no deck tags.

### `/api/masterduel/guide?deck=Name`
One saved guide; selects nothing. No `deck`: the current one. Not saved: 400.
```
{deck: {id, name}, card: ref | null, retrieved, age, age_days, source, link,
 combos: [{id, title, votes, start: [ref], required: [ref], end: [ref], step_count,
           steps: [{id, number, cards: [ref]}],
           alternatives: [{id, after, label, steps: [{number, cards: [ref]}]}],
           vs: [hand trap name], notes, warning}],
 counters:    [{id, card: ref, label, lists, impact: "High|Medium|Low|Backfire|Unrated", backfire}],
 chokepoints: [{id, card: ref, label, lists}],
 submissions: [{id, counters: [ref + impact], targets: [ref], explanation}],
 explanations: [text],
 sheets: [{author, updated, tabs: [{name, sections: [title]}]}]}
```
- `alternatives[].after`: the number of main steps done before the branch (0 = from the start).
- `submissions` is what one player listed together. It does **not** say that a given counter answers a given target:
  draw it as a group, and draw no arrow when `targets` is empty. Empty for guides saved before 1.12.2 until refreshed.
- There is no difficulty, popularity or submission date. `votes` is up minus down.

### `/api/masterduel/cards?q=&deck=`
For filter autocomplete: `{cards: [{id, name, image}]}`, at most 20, only cards saved guides name. No network for the
list (each `image` may fetch when displayed). Hand-trap nicknames work (`ash`).

### `/api/masterduel/card?id=`
Facts, fetched once on demand. Only ids of cards in saved guides.
```
{id, name, found, unavailable, source: "ygoprodeck.com", reason?,
 references: [{deck, where: "combo|counter|chokepoint", item, title}],
 images: {small?, full?, art?},          // local URLs
 type, race, attribute, level, rank, link, scale, atk, def, text, passcode, page}   // only when found
```
Missing facts are `null` or `""`; show nothing for them. `unavailable: true` means offline or the site refused (held
back for 60 s before another try); `found: false` without it means the database doesn't know the name.

### `/api/masterduel/card-image?id=&size=small|full|art`
The picture (cached on disk, `Cache-Control: private, max-age=86400`), or 404. Use it as `<img src>` with
`loading="lazy"` and a text fallback on `error`.

### `/api/masterduel/sheets`
`{imports: [{id, deck, document, date, rows: [[cell]], columns}], listed: [{deck, author, updated, tabs}], link}`.
`listed` is the site's own spreadsheets (no title or URL of their own; link `link`). Search and filter rows client side.

## POST `/api/masterduel`
One action per body. Reply: `{ok, message, status, result}` (`status` as `GET /api/masterduel`).

| Body | Effect / `result` |
|---|---|
| `{enabled: bool}` | switch |
| `{search: text}` | as before, `{matches: [name]}`; may fetch the deck list; records the search |
| `{open: name}` / `{refresh: name}` | selects the deck, fetches if needed, records it as viewed |
| `{remove: name}` | removes the saved guide |
| `{sheet: {deck, name, text}}` | keeps pasted text or CSV (same name replaces) |
| `{sheet_rename: {deck, id, name}}` | |
| `{sheet_delete: {deck, id, confirm: true}}` | ask the user first |
| `{filter: {deck, combos: {...}, counters: {...}}}` | see below |
| `{favorite: {deck, on}}` | `on` defaults to true |
| `{bookmark: {kind: "combo"\|"counter", deck, id, on}}` | counter ids may be choke point ids |
| `{selection: {deck?, tab?, combo?}}` | `combo` needs `deck`. Tabs: `overview, combos, counters, spreadsheets, saved`. A `deck` also becomes the chat's deck and combo |
| `{clear_history: true}` | empties searches and viewed |
| `{migrate: {bookmarks: [deck], recent: [text]}}` | the old `localStorage` keys `fs-bookmarks` (become favorites) and `fs-recent`. Only adds, safe to send again; keep the browser copy |
| `{ask: "lumi"\|"lux", deck, combo?, step?, counter?, question?}` | see below |

### Filter
`combos`: `{start: [], exclude_start: [], end: [], exclude: [], tags: [], title}`; card names or ids, at most 20 each.
`counters`: `{impacts: ["High", ...], cards: []}`. Filter deck variants by choosing the deck.
`result`: `{deck, total, combos: [{id, match, have: [name], missing: [text]}], counters: [id]}`, closest first.
`match`: `exact` (every documented start and required card is in `start`), `partial`, `none`, or `""` without `start`.
Label it as matching the documented requirements; it does not say a line is playable. Empty `combos` = no documented
combo matches.

### Ask
Send what is selected on screen with every request; the server keeps no page context. No model is used.
`result`: `{answer, speaker, deck, kind, combo, step, counter, card, choices: [name]}`.
- `kind`: `combo, steps, step, start, final, alternative, counter, card, impact, sheet, guide, choose, unknown, live`.
- Show what it names: `deck` differs from the one sent when the question switched decks (load it); highlight `combo`
  and `step`; open the card panel for `card`; `choices` are variants to pick from.
- A combo or counter id that is no longer in the guide, or an unsaved deck, is a 400.

Drop a reply that arrives after a newer request, or whose deck is no longer the one on screen.

## Island (websocket, this PC only)
Replies are `{type: "masterduel", id, ...summary}` as before.
- `md_get {}`, or with `suggest: text` -> `suggestions` (6), `guide: deckName` -> `guide` (as above), `card: id` ->
  `card` (as `/card`, plus `picture`: a `data:` URL of the small image, or `""`).
- `md_set` {choice} / {search} / {deck}, unchanged.
- `md_ask {who, deck?, combo?, step?, counter?, question?}` -> `answer` and `context` (the ask `result`).
