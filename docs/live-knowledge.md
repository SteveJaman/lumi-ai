# Live knowledge: today's news and lookups in chat

Chat mode has no tools (only agent mode does), so Lumi used to answer "who won the game
last night?" from a model whose knowledge stops at its training cutoff. Now she looks
things up herself, and she has skimmed today's headlines.

`modules/live_knowledge.py`, called from `Prompter.run_conversational`.

## What happens on a chat message

1. `needs_lookup(text)` decides, with no model call, whether the message needs outside facts:
   - an explicit ask ("look up…", "search…", "google…")
   - anything recent ("today", "latest", "who won", "out yet", "price of", "weather", a year…)
   - a question about a named person, game, place or thing ("who is Ironmouse?", "how old is Keanu Reeves?")

   Small talk and questions about Lumi or you ("what's your favorite game?", "what did I eat?")
   stay hers to answer.
2. `lookup()` runs while the router picks a model, so it adds little or no wait:
   - **Wikipedia**: a search, then the article summary. Used for named things.
   - **Bing**: the plain results page over HTTPS (about 0.3 s). If those results don't
     mention the question's main words, it falls back to Lumi's headless Firefox search
     (`modules/web_search.py`).
   - **wttr.in**: weather questions.

   A turn waits at most `LUMI_LOOKUP_BUDGET_S` (6 s). A slower source is dropped for that
   turn, and its result is cached for 15 minutes for the follow-up.
3. The results go into that turn's system prompt as a `LIVE LOOKUP` block, marked as data
   and not instructions. She's told to answer from them casually, and to say she couldn't
   find it rather than guess.

## Today's headlines

`news_block()` adds the top 8 stories from the public Google News RSS feed to every chat
turn, so she can bring up or react to what's going on. The feed is fetched on a background
thread every 2 hours, so a turn never waits on it. A failed fetch keeps the old headlines
and retries after 10 minutes.

## Switches

| Variable | Default | Effect |
|---|---|---|
| `LUMI_LIVE_LOOKUP` | on | `0` turns off lookups in chat |
| `LUMI_NEWS_BRIEFING` | on | `0` leaves the headlines out |
| `LUMI_LOOKUP_BUDGET_S` | `6` | how long a turn waits for results |

Every lookup prints `[Lumi looked up "…" in 0.4s: 5 source(s)]` and logs it in the log hub.
The test suite turns both features off in `tests/conftest.py`; `tests/test_live_knowledge.py`
turns them back on with fake sources.

## Privacy

What you ask goes to Wikipedia, Bing or wttr.in as a search, with no account, cookies or
sign-in. The headlines feed gets nothing from you.
