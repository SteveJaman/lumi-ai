# Lumi design system (2026)

One shared look for the web app, coloured by the active theme. The plan and the
interactive mockups were made on a Claude artifact ("Lumi 2026 design system and layout").

## How it fits together

| File | Job |
|---|---|
| `web/themes/ds.css` | The design system: shell grid, sidebar, the floating Quick tools button, profile menu, cards, buttons, inputs, badges, tables, chat bubbles, code blocks, modals. Every rule is scoped to `html[data-ds][data-surface="web"]`, so it does nothing unless the theme opts in. |
| `web/themes/<id>/style.css` | Tokens only for the web (colours, radii, shadows, fonts, background pattern), plus a few theme touches. Island rules, where a theme has them, stay below. |
| `web/themes/<id>/theme.json` | `"ds": true` opts in. `"mode": "light"` or `"dark"` pins the theme to one mode and hides the light/dark switch. |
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

| id | name | mode | idea |
|---|---|---|---|
| `minimal` | Clean | light or dark | the default; white cards, one teal accent |
| `midnight` | Midnight | dark | Clean at night, faint teal glow |
| `default` | Lumi | light or dark | mint and ice, her aurora canvas kept behind solid panels |
| `idol` | Idol Stage | light | VTuber idol, Hololive-inspired: sky blue, stage pink, pill buttons, stars |
| `arena` | Arena | dark | gaming, Opera GX-inspired: neon red, cut corners, grid, Bahnschrift caps |
| `cyberpunk` | Neon City | dark | navy, cyan and magenta, scanlines, terminal headings |
| `sakura` | Sakura | light | blush and plum on warm white, petal pattern |
| `cafe` | Lo-fi Café | light | oat paper, coffee brown, serif headings |
| `pixel` | Pixel | dark | square everything, chunky shadows, matches the Pipeline office |

## Shell

- **Sidebar**: grouped nav, a collapse button on the brand row (72 px rail; remembered in
  `localStorage['lumi-side-collapsed']`). Under 760 px it becomes a top row with group
  labels hidden.
- **Quick tools**: a round floating button in the bottom-right corner. Hovering widens it
  to show its name; opening turns its sparkle into an x and fans the tools (Ask Claude,
  Screenshots, Files, Clipboard, Connections) up one by one. Lumi's notices bell sits above
  it, the Claude and notices panels open to its left, and it steps aside while the Spotify
  library or the Quick access drawer is open. There is no top bar, so pages get the full
  height.
- **Sidebar footer**: as before: the status pills, the Spotify player and your account
  chip with its buttons, styled with the theme's tokens. In the collapsed rail they shrink
  to three status dots, the cover with play/pause and the library button, and your avatar
  with its buttons stacked.
- **Spotify library**: covers the page area only (not the sidebar), with an X at the top
  right; Esc, the X, or going to any page closes it.
- **Claude replies**: ``` fenced code renders as a highlighted block (`msgNode` in
  `web/claude_ui.js`, text nodes only).

## Adding a theme

1. Make `web/themes/<id>/theme.json` with `"ds": true` (and `"mode"` if it is one-mode only).
2. Write `style.css` with a token block scoped to
   `html[data-lumi-theme="<id>"][data-surface="web"]`; copy one of the existing ones.
3. Add it to `web/themes/index.json`, run `python scripts/sync_themes.py`, and run
   `tests/test_themes_hybrid_knowledge.py`.
