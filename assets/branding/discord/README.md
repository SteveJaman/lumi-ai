# Lumi stickers and emoji for Discord

Ready to upload to a Discord server. Both folders hold the same 16 pictures, made from
the chibi art in `../Lumi_Separated_Art_Assets/Chibi_Stickers/`.

| Folder | Discord's rule | These files |
|---|---|---|
| `stickers/` | PNG, exactly 320 × 320, 512 KB at most | 320 × 320, 134–174 KB |
| `emoji/` | 128 × 128 recommended, 256 KB at most | 128 × 128, 26–36 KB |

`server-icon.png` (512 × 512) is the server icon: chibi Lumi on a mint glow, made to read as a circle.

## Lux

`lux_<name>.png` in both folders is the same set for Lux, from
`../Lux_Separated_Art_Assets/`: happy, laughing, smug, curious, thinking, annoyed, sleepy,
flustered, lost, angry, frustrated, surprised, shocked, gaming, cold, brb and scarf. Upload the
emoji with their file names: when Lux answers in Discord she reacts with `lux_<mood>` if the
server has it. Her stickers don't need uploading for her to send them (she attaches the picture).

## Upload

1. In Discord, open the server menu, then **Server Settings**.
2. **Stickers**, then **Upload Sticker**: pick a file from `stickers/`, then fill in the name,
   related emoji and description from the table below.
3. **Emoji**, then **Upload Emoji**: select several files from `emoji/` at once. Discord takes
   the file name (`lumi_happy`) as the emoji name, so you type `:lumi_happy:`.

You need the **Create Expressions** (or Manage Expressions) permission. A server without
boosts has 5 sticker slots and 50 emoji slots; boost level 1 gives 15 stickers, level 2
gives 30, level 3 gives 60. The table is in order of use, so upload from the top.

| File | Name | Related emoji | Description |
|---|---|---|---|
| `lumi_happy.png` | Lumi happy | 😊 | Lumi beaming with a little heart |
| `lumi_laugh.png` | Lumi laugh | 😂 | Lumi laughing |
| `lumi_smug.png` | Lumi smug | 😏 | Lumi looking smug with sparkles |
| `lumi_thinking.png` | Lumi thinking | 🤔 | Lumi thinking, typing dots |
| `lumi_hi.png` | Lumi hi | 👋 | Lumi waving from a tablet |
| `lumi_curious.png` | Lumi curious | ❓ | Lumi tilting her head at a question |
| `lumi_grumpy.png` | Lumi grumpy | 😤 | Lumi grumpy with an anger mark |
| `lumi_sleepy.png` | Lumi sleepy | 😴 | Lumi dozing on a pillow |
| `lumi_flustered.png` | Lumi flustered | 😳 | Lumi huffing, eyes shut |
| `lumi_huh.png` | Lumi huh | ⁉️ | Lumi with a flashlight behind a giant question mark |
| `lumi_yes_or_no.png` | Lumi yes or no | ✅ | Lumi holding up a check and a cross |
| `lumi_brb.png` | Lumi brb | 💤 | Lumi asleep in a glowing ring |
| `lumi_texting.png` | Lumi texting | 📱 | Lumi sitting on a phone with a heart |
| `lumi_confused.png` | Lumi confused | 😕 | Lumi hugging a question mark |
| `lumi_glare.png` | Lumi glare | 😒 | Lumi glaring |
| `lumi_hmm.png` | Lumi hmm | 🧐 | Lumi pondering, typing dots |

To rebuild them from the source art (for example after new art arrives), run
`python scripts/build_art_assets.py`. It also rebuilds the website pictures and chat stickers.

## Alt Rig art (Dec 2026)

The Lumi faces (happy, laugh, smug, thinking, hmm, curious, grumpy, glare, sleepy, flustered) and Lux's
happy, smug, annoyed, flustered, gaming and sleepy are now rendered from the Alt Rig models. `lumi_yes_or_no`,
`lumi_brb`, `lumi_texting`, `lumi_confused` and `lumi_huh` come from the new chibi stickers. `lumi_hi` and the
rest of Lux's set are still the old art; the full request list is in `character_design/SITE_ART_PROMPT.md`.
`scripts/build_art_assets.py` regenerates the old set, so don't run it over these files.
