# Research: sources and what they allow

All checked on 29 Dec 2026 unless said otherwise. Nothing was downloaded into the repository.

| Source | What it says or gave | Used for |
|---|---|---|
| Konami Master Duel Terms of Use (updated 26 May 2025), `legal.konami.com/games/yugioh_masterduel/terms/tou/mb_other/en/` | Sec. 3 forbids automation software, bots, hacks, mods, unauthorized third-party software, designing or assisting such, scraping or data mining, and databases built by systematically downloading Materials. No clause names screen capture; nothing permits it | The fixed limits in PROGRESS.md |
| YGOPRODeck API guide, `ygoprodeck.com/api-guide/` | 20 requests a second, store locally, no image hotlinking, no licence grant; card text and images are Konami's | Archetype list; the local card import (30 Dec), no database bundled |
| `dawnbrandbots.github.io/yaml-yugi-limit-regulation/`, checked 30 Dec from a saved copy | A dated Master Duel list by Konami id (2026-12-04, 214 entries). Its licence was not checked | The local Master Duel list, unverified |
| masterduelmeta (card API, decklists, banlist articles) | Card statuses, lists, 8 January 2027 changes | Paraphrased card notes, the unverified banlist |
| roadoftheking.com (OCG reports), ygolab.net (TCG guide) | Reported Maliss lines | The replayed line; neither is a Master Duel source |
| metaduelist.com | Different banlist totals | Cross-check only; disagreement left open |
| Yugipedia | Refused automated access | Not used |
| ProjectIgnis/CardScripts | AGPL-3.0 | Not copied |

Details and links: [MALISS_KNOWLEDGE.md](MALISS_KNOWLEDGE.md). Much of it is marked UNVERIFIED there.

## Open questions

- Whether Konami allows an external tool that only reads its own window. **No authorization was found**,
  which is why live competitive help is disabled.
- No official Konami banlist notice and no current Master Duel Maliss step-by-step guide was read.
