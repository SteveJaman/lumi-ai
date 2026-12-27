# New Year artwork: every page and Island state

Local development only, on `dev/new-year-art`. Nothing here is merged, pushed or released before December 31, 2026 at
12:00 AM Eastern **and** Steve's explicit approval. The startup animation isn't touched; it waits for its own review.

`scripts/build_new_year_art.py` makes the pictures from art already in the repository (`web/art/`, `web/stickers/`,
`web/office/`): fireworks in the skies and windows, string lights in the office, and Lumi and Lux from their own stickers
without the white edge, holding a sparkler. Nobody is redrawn or mirrored. Paths below are in `web/art/seasonal/new-year/`.
Checked means looked at in a screenshot with made-up data; D is desktop, P phone, both in dark and light.

## Web

Every fallback is the usual picture of that place, or nothing where there usually is none.

| Page | Source | New Year file | Checked |
|---|---|---|---|
| Home, Duo | greeting stickers (supplied) | `sparklers.webp` over `midnight.svg` or `sunrise.svg` | D P (dark) |
| Home, Lumi or Lux | happy stickers | `figures/lumi.webp`, `figures/lux.webp` over the same skies | D, P for Lumi |
| Home, Watch and Steam cards | supplied | `spark.svg` by the heading | D |
| Chat, chats, groups, empty chat | `hero-duo.webp`, wave stickers | `scenes/hero-duo.webp`, `figures/*-chibi.webp`, small faces | D P with Lumi |
| Projects | working sticker | `figures/lumi-working.webp` | D P |
| Workspace (agenda, inbox) | `banner-workspace.webp` | `scenes/banner-workspace.webp` | D P |
| Tasks | yes or no sticker | `figures/lumi-list.webp` | D P |
| Office | `web/office/room.webp` | `scenes/office-room.webp`, `figures/lux-working.webp` | D P |
| Live browser, PC control | curious, yes or no stickers | `figures/lumi-curious.webp`, `figures/lux-list.webp` | D P, PC control D |
| Memory, Diary | resting sticker | `figures/lumi-resting.webp`; the entries stay plain | D P, without entries |
| Code (Claude, Codex, agents) | working sticker | `figures/lux-working.webp`; editor and terminal stay clear | D P, Claude tab |
| Studio, karaoke, launch cards | `banner-studio`, `card-*`, `karaoke-duo` | the same names in `scenes/` | D P |
| Characters, Voices | wave sticker | `figures/lumi-chibi.webp`; profile portraits stay | D P, every tab D |
| Stream | pet listening | `figures/lux-listening.webp` | no |
| Watch, YouTube, Twitch, Holodex | listening, laughing, love | `figures/lumi-listening`, `lux-laughing`, `lumi-love` | D P |
| While something plays, Theater, Cinema, full screen | none | none: the figure and its sky go away | D |
| Game Room, Activities | `banner-home`, `hero-duo`, `block-world-duo` | the same names in `scenes/`; boards and lyrics untouched | D P, lobby |
| Steam | gaming sticker | `figures/lux-gaming.webp` | D, with Steam off |
| Settings | `banner-agents.webp` | `scenes/banner-agents.webp`, `spark.svg` | D P, 4 tabs D |
| Models, Connections, Hotkeys, Instant control | thinking, lost, curious stickers | `figures/lumi-thinking`, `lumi-map`, `lux-curious`, `lux-thinking` | D P |

## Island and pet

The Island is dark in every theme, so it uses the midnight sky. Each state was checked for Lumi and Lux in Clean and Lo-fi Café.

| State | New Year file | Usual |
|---|---|---|
| Tucked away | a small gold light | the line |
| Collapsed, thinking, speaking, open header | `figures/lumi`, `lux`, `*-thinking` (also listening, and gaming for Lux) over `midnight.svg` | her looping clip |
| Chat, empty chat, typing | `figures/lumi`, `lux`, `*-chibi` | `lumi-avatar.png`, `lux.png` |
| Home, Hub, Tasks, Calendar | small figure or `spark.svg` | nothing |
| Office | `scenes/office-room.webp` | `office/room.webp` |
| Settings | small figure, and the Seasonal look choice | nothing |
| Notice | small figure | text alone |
| Approval | one spark by the heading. Words, preview and buttons are unchanged | the same |
| Karaoke | `figures/*-listening` beside the lyrics | nothing |
| Pet: idle, thinking, curious, smug, annoyed, laughing, waving, listening | the matching `figures/` | her sticker; any other mood keeps it |

Media, Assistants and Quick Capture keep their own look under the seasonal header. Chat stickers never change.

## Remaining gaps

- The Island was checked in a browser with made-up data, not as the installed app. It needs a rebuild to show any of this.
- Not looked at: the Stream page (its switch is off in the preview), a full memory list or diary, a game in progress, Steam
  with a library, the group chat header, Island chat with your own character, and the phone installed as an app.
- The Island keeps its own choice (Settings, Seasonal look). It doesn't follow a choice made in the web app; by the calendar
  both change on the same days. Christmas has no Island look, as before.
- The countdown and greeting are on the web Home page only.
- Page scenes stay night scenes in light mode; Home and the page headers use the sunrise.
