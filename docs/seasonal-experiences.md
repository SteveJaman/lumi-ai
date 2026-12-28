# Seasonal looks

Holiday art and colours on top of the theme you use, in the web app; New Year is on the Island and the desktop pet too. Christmas runs December 15 through 30. New Year runs December 31 through January 2 in local time. January 3 restores the usual look unless overridden.
The website never changes, and Christmas stays off the Island.

## New Year

Midnight Celebration follows dark mode. First Sunrise follows light mode. Both use the same New Year selection, with a shared character illustration and a different sky. The calendar and manual selection use the existing seasonal engine.

The optional countdown is visible on Home during the final minute of December 31. The greeting is a separate preference. The browser checks the local status endpoint before the countdown and again at midnight. A browser lock and a per-user, per-year marker prevent repeated celebrations across tabs. The celebration is skipped when those safeguards are unavailable. It also waits while something plays, a dialog is open or you're in a call.

On the web every page but Home has its own full banner (`scenes` in `theme.json`, chosen by `PAGE_SCENE` in `web/seasonal.js`),
which goes away while a video plays. The Island and the desktop pet have their own pictures (`island` and `pet` in `theme.json`),
copied to `island/src/seasonal/` by `scripts/sync_themes.py`. The Island follows the web app, or its own choice under Settings,
Seasonal look. `docs/new-year-artwork.md` lists every page, state and pose, and which files are supplied and must not be rebuilt.

## What you see

| Place | With Christmas on |
|---|---|
| Home | Duo gets the observatory scene; Lumi or Lux alone stands before a winter sky, dark or light like your theme. **Open chat** turns gold |
| Sidebar | The mark with a snowflake |
| Small faces | Lumi and Lux in winter clothes in recent chats, the character cards, the companion panel and a group chat's header |
| An empty chat | A small figure on top of the banner, when the window is tall and wide enough. In Duo the sisters take turns by the day |

Messages, colours of buttons and states, layout, your theme, and your own characters stay as they are.

## Settings

**Settings, Appearance, Seasonal looks.** Changes wait until **Apply**; **Cancel** drops them.

- **Follow the calendar**, or **Always the look I pick**, which stays on every date.
- Dates: move a look's first and last day, or take it out of the calendar.
- Turn off the character art, or the short fade when a look starts (it also never plays when your device asks for less motion).
- **Preview** shows a look until you leave it, saves nothing and never makes Lumi mention it.
- **Restore usual appearance** forgets the seasonal settings only and turns seasonal looks off.
- Regions and a birthday can be set already, but nothing with art uses them yet, and the page says so. A birthday is a month
  and a day, and stays in this browser. February 29 counts as February 28 in other years.

On Home, **Usual art** puts this year's occurrence aside and **Holiday art** brings it back. If you had turned the holiday
art off before this update, Christmas stays off until you press **Holiday art** or turn it on in Settings.

Settings are kept in this browser for each person who signs in (`localStorage`, `lumi-seasonal:v1:<name>`). Another browser or
your phone has its own.

## Which look shows

Off, then a preview, then your own pick, then the calendar. The calendar takes the highest `priority` among the looks that
are finished, not hidden, and on today; a tie goes to the first id. Days are dates on this device, both ends included, so
clock changes and travel can't shift them. It is worked out at start, at the next midnight, when you come back to the tab and
when a setting changes, here or in another tab. There is one timer, and none while the tab is hidden.

## Offline

Everything is in `web/art/seasonal/`: the calendar, the lunar table and the art. Nothing is asked of any other server. Only
the look that shows is loaded. A picture that fails gives way to the usual one, on its own, and an unreadable calendar
leaves the usual look.

## The greeting

Lumi or Lux may mention the holiday once per person per occurrence, in a casual web chat reply. The page sends only the
look's id (`"season": "christmas"`), and only while that look shows on its own date. `modules/seasonal.py` checks the id
against the calendar and today's date, skips commands, stickers, files, agent mode, running tasks, Gaming Mode, anything that
sounds like trouble or a job, your own characters and groups, and adds one line to that turn's notes. Her character prompt
isn't changed and there is no extra model call. She decides whether it fits; once a reply was written with that line, the
chance is used (`data/tasks/seasonal_greetings.json`). In Duo, the exchange the two have on their own doesn't get the line.
`LUMI_SEASONAL=0` turns the greeting off.

## Files

| File | What it does |
|---|---|
| `web/seasonal.js` | The rules: dates, priorities, next occurrence, checking files and settings. No page, clock or storage, so it is tested with dates (`node tests/seasonal.test.mjs`) |
| `web/seasonal_manager.js` | Settings, the midnight timer, `<html data-season>`, `--season-*` colours, faces, the mark, previews |
| `web/seasonal_settings.js` | The settings card |
| `modules/season_sync.py` | What an Island set to "Same as the web app" follows (`data/tasks/season_sync.json`) |
| `web/seasonal.css` | Every seasonal style. Without `data-season` only the settings card uses it |
| `web/art/seasonal/calendar.json` | Every look, finished or not: id, title, priority, dates, two swatches |
| `web/art/seasonal/registry.json` | The finished ones. Only these can show |
| `web/art/seasonal/lunar-new-year.json` | Lunar New Year for Vietnam and China, 2026 to 2038, with sources. They differ in 2030 (February 2 and 3) |

`scripts/build_holiday_art.py` made the Duo scene (`web/art/holiday-duo.webp`), which the bundle points to.

## Adding a look

1. Make `web/art/seasonal/<id>/theme.json` like `christmas/theme.json`: `version`, `id`, `light` and `dark` colours (`accent`,
   `secondary`, `background`, `panel`, `border`, `shadow`), `motion`, and `assets` by role (`homeDuo`, `skyDark`, `skyLight`,
   `lumi`, `lux`, `lumiChibi`, `luxChibi`, `mark`, `frost`). Leave a role out and the usual art stays there. Optional: `scenes` (a file name in
   `web/art/` to this look's version of it, or a banner's key in `PAGE_SCENE` to a whole page's banner), `island` and `pet`. Paths are
   relative `.webp`, `.png` or `.svg` files in that folder; `shared/holiday-duo.webp` is the one shared file.
2. Its entry in `calendar.json` is probably there already; set `"stage": "ready"` and check the dates.
3. Add the id to `registry.json`, and a tile picture to `FACES` in `web/seasonal_settings.js`.
4. Keep what Home loads for one mode under 400 KiB, look at every theme in light and dark, and run `tests/test_seasonal.py`.

`anniversaryOverride` in `calendar.json` moves the anniversary (September 19) with an `"MM-DD"`. The lunar table needs new
years before 2039; a year it doesn't have is skipped.

## Undoing it

Turn seasonal looks off in Settings, or remove `web/art/seasonal/registry.json`'s `"christmas"`, which leaves the usual look
for everyone. The setting from before (`lumi-home-holiday-art`) is still there.
