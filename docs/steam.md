# Steam

**Apps > Steam** in the web app shows the Steam games installed on this PC with artwork, hours and when you
last played, what's running now, a game's news (click its cover), and the store's deals and prices.
**Play** starts a game; a store game opens in Steam, where buying stays with you.

In chat: `!steam` lists your games, `!steam play <game>`, `!steam news <game>`, `!steam price <game>`,
`!steam deals`. In agent mode she can look through your games and prices, and start a game after you allow
it. While a Steam game is open, she knows which one.

There is no sign-in and no key. The library, hours and artwork are read from Steam's own files on this PC;
news and prices come from Steam's public pages, which get only a game's number or your search words.
Friends and achievements aren't shown, because Steam gives those out only with a personal Web API key.

`LUMI_STEAM=0` turns it off; `LUMI_STEAM_DIR` points to Steam when it isn't found.
