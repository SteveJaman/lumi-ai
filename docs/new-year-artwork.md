# New Year artwork: every page, Island state and pet pose

Local development only, on `dev/new-year-art`. Nothing here is merged, pushed or released before December 31, 2026 at
12:00 AM Eastern **and** Steve's explicit approval. The startup animation isn't touched; it waits for its own review.

The pictures are Steve's, from `assets/branding/new-year-banners/` (source files kept there, unchanged; `manifest.json` lists
them). Here they are in `web/art/seasonal/new-year/`: `scenes/` (22 page banners and `scenes/manifest.json`), `island/` (24) and
`pet/` (15). No script may write over them: `scripts/build_new_year_art.py` stops when a name is in `scenes/manifest.json`. That
script still makes the 15 New Year versions of scenes the app already had, and four small figures.

Eight files use the recommended review alternative under the usual name: `chat-empty`, `projects`, `workspace`, `tasks`,
`characters`, `watch`, `island-header` and `lux-pet-smug`. **Left out:** Lumi waving as the pet. Her wing is in the wrong place,
so she keeps her usual wave sticker. To add the corrected one: put it at `pet/lumi-pet-waving.png`, add `"lumi-waving"` to `pet`
in `theme.json`, run `scripts/sync_themes.py`, and change the count in `tests/test_seasonal.py`.

## Web

`PAGE_SCENE` in `web/seasonal.js` maps an address to a banner; `theme.json` `scenes` maps the banner to its file. A banner that
is missing or doesn't load gives that page its usual header back.

| Page | Banner |
|---|---|
| Chat, empty chat, groups; with Lux | `chat-empty` |
| Chat, Duo | `chat-duo` |
| Projects, Workspace, Tasks, Code, Steam, Stream, Settings, Models, Hotkeys | the same name |
| Office | `office`; the room itself is `office-room` |
| Live browser, PC control | `browser`, `pc-control` |
| Memory; its Diary filter | `memory`; `diary` |
| Activities and the Game Room | `activities`; the lobby and cards keep their own scenes |
| Studio; Characters and all its tabs, Voices | `studio`; `characters` |
| Connections, Instant control | `connections`, `instant-control` |
| For you, YouTube, Twitch, Holodex | `watch` |
| While something plays, Theater, Cinema, full screen | none |
| Home | not among the supplied banners: `sparklers.webp` for Duo, `figures/lumi` or `lux` alone, over `midnight.svg` or `sunrise.svg` |

The banners are midnight scenes in light mode too. On a computer the words stand on a dark shade at the left, in light text, and
the picture fades into the page. On a phone the picture is on top and the words are below it in the page's own colours. On
Watch, the tabs and the search have a solid panel under the sisters.

## Island and pet

The Island is dark in every theme. The pictures are standing figures, so small round places show head and shoulders.

| State | New Year file | Usual, and when the file is missing |
|---|---|---|
| Tucked away | a small gold light | the line |
| Header, small and open | the sky from the middle of `island-header`, and her face: `idle`, `thinking`, `curious` (using a tool), `speaking`, `listening`, `gaming` (Lux), or how she feels: `happy`, `laughing`, `curious`, `annoyed`, `smug` | her looping clip |
| Home, Pipeline | `island-header`, `island-office` as a banner above the page | nothing |
| The office itself | `scenes/office-room.webp`; the room and its buttons work as before | `office/room.webp` |
| Chat | `lumi-chibi` and the head of `lux-idle` | `lumi-avatar.png`, `lux.png` |
| Empty chat, Hub | `waving` | nothing |
| Brief and notices; Tasks; Settings; karaoke | `happy`; `curious`; `thinking`; `listening` | nothing |
| Approval | one spark by the heading. Words, preview and buttons are unchanged | the same |
| Pet | `idle`, `thinking`, `curious`, `smug`, `annoyed`, `laughing`, `listening`, and `waving` for Lux | her sticker |

Your own characters keep their pictures, and chat stickers never change. Media, Assistants, Calendar and Quick Capture keep
their own look under the seasonal header.

**Whose choice.** Settings, Seasonal look: *Same as the web app* (the start), *On its days*, *New Year now* or *Off*. The web app
tells Lumi what you chose on this PC (`PUT /api/ui/season`, this PC only; `modules/season_sync.py`), and Lumi tells the Island.
It holds the look, its days and whether to show the sisters, never a birthday or a region. The Island keeps the last
choice, so it's right after a restart and without Lumi. Christmas has no Island look, as before.

## Not checked

- The Island and pet were checked in a browser with made-up data, not as the installed app. It needs a rebuild to show any of this.
- A live OBS stream, a game in progress, Steam with a library, a group chat's header, and the phone installed as an app.
