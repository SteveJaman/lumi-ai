# Lumi design system (2026)

One shared look for the web app, coloured by the active theme. The plan and the
interactive mockups were made on a Claude artifact ("Lumi 2026 design system and layout").

## How it fits together

| File | Job |
|---|---|
| `web/themes/ds.css` | The design system: shell grid, sidebar, the notices bell, cards, buttons, inputs, badges, tables, chat bubbles, code blocks, modals. Every rule is scoped to `html[data-ds][data-surface="web"]`, so it does nothing unless the theme opts in. |
| `web/themes/shell.css` | The layout of every theme: columns, type sizes, spacing, page headers, tabs, cards, chat, message box, Settings, phone sizes. Loaded before the theme's sheet; its header lists what a theme may set. |
| `web/themes/<id>/style.css` | The look: tokens for the web (colours, radii, shadows, fonts, background pattern) and, in every theme but Lumi, one `Signature` block of small touches that never move or resize anything; then the theme's Island colours, without sizes. |
| `web/themes/<id>/preview.webp` | Home in that theme, shown in Settings > Appearance. |
| `web/themes/<id>/theme.json` | `"ds": true` opts in. `"defaultMode": "light"` or `"dark"` is the mode a theme starts in (every theme has both). `"mode"` pins it to one and hides the light/dark switch. |
| `web/theme-engine.js` | Sets `data-ds` and `data-mode-fixed` on `<html>` from the manifest. |
| `web/ds_shell.js` | The shell pieces built in the DOM: the sidebar collapse button. |

A theme without `"ds": true` keeps the old look, untouched.

## Tokens

Colours (per theme, per mode): `--bg --bg-elev --bg-inset --bg-hover --border --border-hi
--text --text-dim --text-mute --accent --accent-hi --accent-bg --on-accent --live`.

Shape and type: `--r-sm --r-md --r-lg` (radii), `--ds-bubble` (chat bubble radius),
`--ds-clip` / `--ds-clip-card` (cut corners, Arena), `--ds-shadow`, `--ds-overlay`,
`--ds-glow` (primary buttons), `--ds-pattern` + `--ds-pattern-size` (page background),
`--ds-head-weight --ds-head-case --ds-head-track`, `--font-sans --font-display --font-mono`.
Fonts are local only (the island's CSP blocks web fonts).

Mood colours no longer repaint `--accent` on design-system themes (buttons are drawn on
it); `setAccentForMood` puts the mood colour in `--mood-accent` instead.

## Themes

![All eleven themes on Home, light on the left and dark on the right](../site/art/app/theme-grid-1200.webp)

| id | name | mode | idea |
|---|---|---|---|
| `minimal` | Clean | light and dark | Black ink on white, hairlines and square corners, pictures in black and white. Light or dark. |
| `midnight` | Midnight | light and dark | True black with thin type and moonlight along the edge of every card. For 2 AM. |
| `default` | Lumi | light and dark | mint and ice, her aurora canvas behind the panels |
| `christmas` | Snowy Christmas | light and dark | Snow on every card and falling over the pines, candle gold and a candy-cane edge. Light or dark. |
| `idol` | Idol Stage | light and dark | White cards with a band of stage light, sky blue into pink, round shapes and stars. |
| `arena` | Arena | light and dark | Near black with corners cut and lit red, slanted tabs and condensed capitals. |
| `cyberpunk` | Neon City | light and dark | Violet night over a neon skyline: hot pink buttons, cyan outlines and monospace type. |
| `sakura` | Sakura | light and dark | Blush paper, petal-cut cards, Mincho titles, a petal before each heading and petals falling. |
| `cafe` | Lo-fi Café | light and dark | Warm paper, handwritten titles in coffee brown, folder tabs and pictures in sepia. |
| `pixel` | Pixel | light and dark | Four shades of LCD green, square ink outlines and a hard shadow, like a handheld from 1989. |
| `fog` | Fog | light and dark | Soft grey-blue mist, light type and frosted cards without outlines. |

## Shell

- **Sidebar** (`web/sidebar.js`): your chats. New chat, Search chats, Apps, the apps you pinned, then
  projects and chats, which scroll on their own. **Apps** opens a panel with every page and quick
  tool in named groups; its pin keeps one in the sidebar. A collapse button on the brand row leaves
  a 72 px rail (remembered in `localStorage['lumi-side-collapsed']`). Under 760 px it becomes a top
  bar and the ☰ drawer lists the apps.
- **Quick tools** (Screenshots, Files, Clipboard, Connections) are a group in Apps. The only round
  button in the bottom-right corner is Lumi's notices bell; it steps aside while the Spotify
  library or the Quick access drawer is open. There is no top bar, so pages get the full
  height.
- **Sidebar footer**: the status card, the Spotify player, then you, the mic switch, light/dark and
  sign out. Your name opens your profile; Settings has its own row under Apps.
- **Spotify library**: covers the page area only (not the sidebar), with an X at the top
  right; Esc, the X, or going to any page closes it.
- **Claude replies**: ``` fenced code renders as a highlighted block (`msgNode` in
  `web/claude_ui.js`, text nodes only).

## Island

`island/src/island.css` has one layout for every theme. A theme's `[data-surface="island"]`
block sets the accents (`--teal --ice --pink --ink`), text and line colours, and the `--isl-*`
values listed there: the panel's background and corners, cards, menus, selected tab, bubbles
and message box. The Island stays dark in every theme, because it sits over your desktop.

## Holidays

Seasonal looks sit on top of any theme without changing it ([seasonal-experiences.md](seasonal-experiences.md)).

## Adding a theme

1. Make `web/themes/<id>/theme.json` with `"ds": true` (and `"mode"` if it is one-mode only).
2. Write `style.css` with a token block scoped to
   `html[data-lumi-theme="<id>"][data-surface="web"]`; copy one of the existing ones.
3. Add it to `web/themes/index.json`, run `python scripts/sync_themes.py`, and run
   `tests/test_themes_hybrid_knowledge.py`.
