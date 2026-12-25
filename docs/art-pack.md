# The Alt Rig art pack

Lumi and Lux each have a 12-picture core pack (24 in all) drawn to match their Alt Rig models, and
two more emotes each (28 pictures). It
feeds the web chat, the Island, the Discord bot and the website. The pictures come in two separate
categories, and the apps keep them apart:

| Category | Shape | Count per sister | Names |
|---|---|---|---|
| **Emotes** | headshot, transparent, white sticker outline | 8 | neutral, happy, laughing, love, sad, angry, surprised, confused |
| **Stickers** | full body, transparent, white sticker outline | 4 | greeting, yes-or-no, working, resting |

**Each sister has ten emotes**: the eight above plus **curious** (head tilted, a question mark beside her)
and **thinking** (finger on her chin, a thought bubble), drawn as matching pairs. They are not the pack's *confused* emote.
The ids are `curious`, `thinking`, `lux-curious` and `lux-thinking` (Discord `lumi_curious`, `lumi_thinking`,
`lux_curious`, `lux_thinking`; `lumi_hmm` is an alias of `lumi_thinking`), the older
ids for those moods, so old messages show the new art. They sit with the other emotes in the picker and on the
website's models page.

Ids: Lumi's are plain (`happy`, `greeting`), Lux's start with `lux-` (`lux-happy`, `lux-greeting`).
`modules/stickers.py` holds the list (`CORE_EMOTES`, `CORE_STICKERS`, `core_names("lux")`); the
copy in `web/app.js` and the one in `island/src/island.js` must match it (`tests/test_alt_rig_pack.py`
checks that).

## Where each surface uses it

- **Web chat.** The sticker picker has two groups, Lumi and Lux, 18 pictures each and every picture once
  (`PICKER` in `web/app.js`). Lumi and Lux each have every core id, so a reply in Lux's voice never falls back to a
  Lumi picture. Mood tags pick the picture: angry, sad, surprised, confused, calm and the soft
  feelings (moved, sympathetic) each have their own, and the older tags still map as before.
- **Island.** The pet's face and chat stickers use the same files (`island/src/stickers/`).
- **Discord.** The bot reacts with the usual emoji and sometimes attaches Lux's picture
  (`modules/discord_extras.py` `_LUX_MOODS` maps a mood tag to `lux_<name>`). See
  [`assets/branding/discord/README.md`](../assets/branding/discord/README.md) for the upload list.
- **Website.** The home page has both sisters in the hero and eight mood buttons for each, curious
  and thinking among them. The models page (`site/models/`) has the emote and sticker gallery
  (thumbnails `site/art/pack/<id>.webp`) and the VTube Studio downloads, which
  `scripts/build_model_packs.py` packs from the Alt Rig runtime files. The same script writes the
  web copies in `site/try/avatar/{lumi,lux}/`, which `site/stage.js` draws live over the still pictures
  (`data-live`, with `data-art` giving the left, top and right edge of the art inside that picture).

## Keeping old things working

Ids and Discord names that already existed keep working: the ones the pack
covers (`wave`, `brb`, `lux-brb`, `lumi_hi`, `lumi_brb`) now show the closest new picture; moods the
pack doesn't cover (smug, annoyed, sleepy, flustered, gaming) keep their earlier art. Five Lux pictures
that existed only in her old design (cold, frustrated, lost, scarf, shocked) are removed; a message that used one shows the
closest current picture (`RETIRED` in `modules/stickers.py`). `assets/branding/discord/manifest.json` lists the pack, the
aliases and the old names that are kept.

## The Project Lumi icon

The brand icon is `assets/branding/Project_Lumi_Logo_Icon.png` (mint halo and ice-blue crystal on navy; never
edited). `scripts/build_alt_rig_art.py --brand` makes every size from it, centred on the mark:

- `web/icons/icon-{16,32,48}.png` and `icon-brand-96.png`: a tighter crop for favicons and the small mark in
  headers, the sidebar and footers.
- `web/icons/icon-{180,192,512}.png`: touch and Home Screen icons, with room for round and maskable crops.
- `assets/branding/discord/server-icon.png`: the Discord server icon, 512 x 512.

The website has no copies of its own in the repo: `.github/workflows/pages.yml` copies `web/icons/icon-*.png` into
`site/` on each deploy. The Island, desktop app and Windows installer still use Lumi's portrait as their icon.

## Rebuilding the files

All four extras build from `alt_model_art/<who>/emotes/<Who>_Alt_Emote_{Curious,Thinking}_Clear.png`. The two Lux ones were drawn on flat green (`alt_model_art/lux/emotes/Lux_Alt_Emote_{Curious,Thinking}_Green.png`,
kept as they are). If one of her `_Clear` files is missing the build falls back to cutting the green one out with a tolerant chroma key (how far green leads red and blue, so the
slightly different greens of the two files both work; edge pixels are blended back to the white outline,
so no green fringe). The extras are saved losslessly, because lossy
WebP tints soft edges.

The sources stay on your machine (about 150 MB; they are not in the repo):

```
assets/branding/alt_model_art/<lumi|lux>/emotes/balanced_pack/
assets/branding/alt_model_art/<lumi|lux>/chibi_stikers/balanced_pack/     (the folder name is spelled that way)
assets/branding/discord/<lumi|lux>/<emotes|chibi_stikers>/alt_rig_sources/balanced_pack/   (full size)
assets/branding/alt_model_art/duo/{scenes,banners}/
```

```powershell
C:/Users/anguy/anaconda3/envs/lumi/python.exe scripts/build_alt_rig_art.py
```

(`scripts/build_art_assets.py` runs the same thing when `alt_model_art/` exists; its old
sheet-based build now needs `--legacy`.) The build writes `web/stickers/*.webp`,
`island/src/stickers/*.webp`, `assets/branding/discord/{stickers,emoji}/*.png`, the manifest, the
website gallery thumbnails, `site/art/scene-duo.webp`, `banner-wide.webp` and `banner-mobile.webp`, and the
home page scenes (`lumi-observatory`, `lux-arcade`, `duo-rooftop`: 1672 px, 1100 px and a full-height phone `-crop`), then
checks every file:
Discord stickers 320 x 320 and at most 512 KB, emoji 128 x 128 and at most 256 KB, a transparent corner,
the outline kept, a small margin. `scripts/build_alt_rig_art.py --check` only verifies.

Pictures for the website's scenes, chibi stickers and character art, and the app portraits, were cut
and sized once from the ChatGPT art and the rig renders; they are plain files in `site/art/` and `web/`.
