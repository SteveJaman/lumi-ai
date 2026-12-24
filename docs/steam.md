# Steam

**Home** in the web app shows the games you played last, with Play buttons; **Open Steam** there (or a game's cover)
opens the Steam page: your Steam in one place, on this PC only. YouTube and Twitch are on Home too
([home-channels.md](home-channels.md)).

- **Library**: the game you're playing or played last, news from your games, and every game you've played, installed
  or not. Search, filter (installed, not installed, updates, kind of game), sort (last played, most played,
  achievements, size, name), or let **Pick one for me** choose from what's shown. **Play** starts a game; downloads show how far
  they are.
- **A game's page** (click its cover): hours, achievements with how many players have each one, news and your
  screenshots. **More** has the store page, community page, guides, checking the files and uninstalling.
- **Store**: deals, new releases, coming soon, best sellers and most played, each on its own or together, with filters for
  discount, price, genre and games you've played or installed, and search. Adult-only games are left out. Each view has its
  own address (`#/steam/specials`, `#/steam/store/620`), and the page opens where you left it. A store page has trailers,
  screenshots, reviews, players right now, price and what your PC needs. **Watch the price** keeps a game on top
  of the Store tab and says how much cheaper it is than when you added it.
- **Screenshots**: the ones you took with Steam, by game.
- **Friends**, **Downloads** and **Big Picture** open those windows in Steam.

Buying, installing and uninstalling happen in Steam, which asks you first. Lumi never buys anything.

In chat: `!steam` lists your games, `!steam play <game>`, `!steam achievements <game>`, `!steam news <game>`,
`!steam price <game>`, `!steam deals`. In agent mode she can look through your games, achievements and prices, and
start a game after you allow it. While a Steam game is open, she knows which one.

There is no sign-in and no key. Your library, hours, achievements, screenshots and artwork are read from Steam's
own files on this PC, for the account signed in to Steam. Names of games you removed, news and prices come from
Steam's public pages, which get only game numbers or your search words, never your account. Prices are in US dollars.
Names are kept in `data/tasks/steam_names.json`, the price watch in `data/tasks/steam_watch.json`.

What isn't there: friends and chat (Steam gives those out only with a personal Web API key), and games you own
but have never played. Some browsers can't play Steam's trailers; there the trailer opens in Steam.

`LUMI_STEAM=0` turns it off; `LUMI_STEAM_DIR` points to Steam when it isn't found.
