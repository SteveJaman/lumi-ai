# Lumi themes

Every theme has the same layout: the menu, the banner, the tabs, the columns and their order come from
`shell.css`, so switching a theme never moves a button. A theme is its colours, type, corner and border style,
background, how it tints the page art, and one small signature:

| Theme | Its look |
|---|---|
| Lumi | mint and ice, with her aurora behind the panels |
| Clean | Black ink on white, hairlines and square corners, pictures in black and white. Light or dark. |
| Midnight | True black with thin type and moonlight along the edge of every card. For 2 AM. |
| Pixel | Four shades of LCD green, square ink outlines and a hard shadow, like a handheld from 1989. |
| Arena | Near black with corners cut and lit red, slanted tabs and condensed capitals. |
| Neon City | Violet night over a neon skyline: hot pink buttons, cyan outlines and monospace type. |
| Idol Stage | White cards with a band of stage light, sky blue into pink, round shapes and stars. |
| Sakura | Blush paper, petal-cut cards, Mincho titles, a petal before each heading and petals falling. |
| Lo-fi Café | Warm paper, handwritten titles in coffee brown, folder tabs and pictures in sepia. |
| Fog | Soft grey-blue mist, light type and frosted cards without outlines. Light or dark. |
| Snowy Christmas | Snow on every card and falling over the pines, candle gold and a candy-cane edge. Light or dark. |

![All eleven themes on Home, light on the left and dark on the right](https://stevejaman.github.io/lumi-ai/art/app/theme-grid-1200.webp)

Every theme has a light and a dark mode.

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
`/* Signature: ... */` block for small touches that take no room (a line on a card, a mark before a heading):
no widths, margins, padding, columns or order there, which `tests/test_themes_hybrid_knowledge.py` checks; then the Island's colours, without sizes; the island's are `--bg`, `--panel`, `--line`, `--teal`, `--pink`, ... in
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

## Light and dark

Every theme has both. `"defaultMode"` in theme.json is how a theme looks until the light/dark button is used; that choice is kept for that
theme alone (`localStorage 'lumi-modes'`). Themes without it (Lumi, Clean, Snowy Christmas) share one choice (`'lumi-theme'`). The other mode is one block
of colours after the theme's own values, `html[data-lumi-theme="<id>"][data-surface="web"][data-theme="dark"]`: colours only, no shapes or sizes.
A light sky is darkened with `--page-art-tint`, a light scene with `--scene-blend: multiply`. `"mode"` still pins a theme to one mode. The Island keeps its own look.

## Motion

Each theme has one moving touch on the page banner, drawn by `shell.css` behind the words: `--fx` (the picture), `--fx-move` (the animation) and
`--fx-at`, `--fx-w`, `--fx-h`, `--fx-on`, `--fx-origin`. Keyframes are named `fx-*` and change only `transform` and `opacity`, so nothing on the page is laid out again
(Pixel's bird also flips its picture). With `prefers-reduced-motion` nothing moves; anything a theme animates besides the banner goes inside
`@media (prefers-reduced-motion: no-preference)`.

## Painted scenes

Pictures are in `web/art/`. `--home-scene` (`theme-<id>.webp`) is Home's picture while both sisters are in the chat, `--home-scene-lumi` and
`--home-scene-lux` (`theme-<id>-lumi.webp`, `theme-<id>-lux.webp`) while one of them is alone, all three from the same place; a season's picture comes first.
The solo pictures are 3.2 to 1 with her face about 71% across, so they share one size in `shell.css`; `--solo-*` changes it for one theme. `--scene-w` is its width at the right edge of the banner (the rest stays plain
for the greeting), `--scene-phone` and `--scene-phone-at` its size and place on a phone. `--page-art` (`bg-<id>.webp`) is the
sky behind the pages, at strength `--page-art-on` and under `--lumi-veil`, which keeps text readable: check contrast after changing either.
