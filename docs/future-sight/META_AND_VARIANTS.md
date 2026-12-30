# Meta snapshot, deck variants and opponent guesses

Nothing is downloaded. You import deck lists yourself (from Master Duel Meta or your own notes) as JSON:

```json
{"source": "where it came from", "as_of": "2026-12-30",
 "decks": [{"name": "White Forest Azamina", "main": ["card name"], "extra": ["card name"]}]}
```

Send it to the Master Duel page's API as `{"meta_import": "<that JSON>"}`. It is kept in
`data/master_duel/meta.json`, with the one before as `meta.previous.json`.

The status then has:

- `meta`: source, `as_of`, age in days and the deck names.
- `opponent` and `own_deck`: the card names confirmed (seen on the board or in the duel log), the engines
  named by those cards, and up to three variants. Each lists its evidence, the seen cards it doesn't
  explain, a strength (`strong`, `possible`, `weak`) and the cards and hand traps it may also run.

A strength is not a probability, and a "possible" card has not been seen. A hand trap alone names no deck.
With no snapshot imported, only the engines are named.
