# Lumi themes

Lumi is the base look. Every other theme arranges the web app its own way, not only in other colours:

| Theme | Its idea |
|---|---|
| Clean | a printed page: black and white, no boxes, headings in the margin |
| Midnight | a full moon in the middle and everything on that one axis; true black |
| Pixel | a handheld from 1989: LCD green, dialogue boxes, menu on the right |
| Arena | a scoreboard: tall slanted banner, the cards joined in one line-up |
| Neon City | a tiled terminal: titles set in window borders, monospace |
| Idol Stage | a curved stage, cards as concert tickets |
| Sakura | a folding screen of five panels, menu on the right |
| Lo-fi Café | a notebook, a photo print and taped index cards on a table |
| Fog | the picture dissolves and one column of frosted glass floats over it |
| Snowy Christmas | parcels with bows, a paned window, a string of lights |

Every theme but Clean has an animated background (`background.js`). Each draws translucent layers
only, at 30 fps at most, and holds one still frame with reduced motion.

Each folder here is a theme for the web app **and** Lumi Island. `web/themes/` is the
source; `python scripts/sync_themes.py` copies it (and `theme-engine.js`,
`pipeline.js`) into `island/src/` so the island bundles the same files.

```
themes/
  index.json            the list the pickers show
  engine.css            canvas placement, loaded before any theme
  ds.css                the shared design system for themes with "ds": true (docs/design-system.md)
  <id>/
    theme.json          manifest (below)
    style.css           the look
    background.js       optional animated canvas
    preview.webp        Home in this theme, 640x400, shown in Settings > Appearance
    assets/             optional images
```

## theme.json

| key | type | meaning |
|---|---|---|
| `id` | string | folder name |
| `name`, `description`, `author`, `version` | string | shown in the pickers |
| `dark` | bool | the theme is designed on a dark base |
| `palette` | object | named colours, set as `--lt-<name>` on `<html>`. Use `primary`, `secondary`, `accent`, `glow`, `bg`, `surface`, `text`, `muted`, `danger` (more are fine) |
| `fonts` | object | `display`, `body`, `mono` CSS font stacks (local fonts only: the island's CSP blocks web fonts) |
| `style` | string | stylesheet file, usually `style.css` (omit for none) |
| `background` | object or null | `{ "script": "background.js", "fps": 30, "maxDpr": 1.5, "options": {...} }`; fps is capped at 30 |
| `cursor` | `"sparkle"` or null | cursor effect |
| `ds` | bool | style the web app with `ds.css` from this theme's tokens; `style.css` then holds tokens only |
| `mode` | `"light"`, `"dark"` or absent | pin the theme to one mode (the light/dark switch hides) |
| `room` | object | Pipeline lighting: `{ "tint": "#ff7ac8", "alpha": 0.16, "blend": "soft-light", "glow": "#ffd1ea" }` |

## style.css

The engine sets `data-lumi-theme="<id>"` and `data-surface="web" | "island"` on `<html>`,
so scope every rule, e.g. `html[data-lumi-theme="sakura"][data-surface="web"] .card { ... }`.
The web app's colours are CSS variables (`--bg`, `--bg-elev`, `--accent`, `--text`, ... in
`web/style.css`), and the rest of the look is the list at the top of `shell.css`. After those comes one
`/* Layout: ... */` block of nested rules with the theme's own arrangement (put a sidebar's place inside
`@media (min-width: 761px)`: phones have a drawer), then the Island's colours, without sizes; the island's are `--bg`, `--panel`, `--line`, `--teal`, `--pink`, ... in
`island/src/island.css`. Map `--lt-*` onto those and most of the UI follows.

## background.js

```js
LumiThemes.registerBackground('<id>', (canvas, ctx, { palette, options, surface }) => ({
  frame(t, dt, w, h) { /* draw; w/h are device pixels */ },
  resize(w, h) {},           // optional
  destroy() {},              // optional
}));
```

The engine calls `frame` at most 30 times a second, never while the window is hidden
or minimised, and once only for `prefers-reduced-motion`.
