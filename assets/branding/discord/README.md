# Lumi stickers and emoji for Discord

Ready to upload to a Discord server. Both folders hold the same pictures (the older set came from
the chibi art in `../Lumi_Separated_Art_Assets/Chibi_Stickers/`; the current art is the pack below).

| Folder | Discord's rule | These files |
|---|---|---|
| `stickers/` | PNG, exactly 320 × 320, 512 KB at most | 320 × 320, 112–195 KB |
| `emoji/` | 128 × 128 recommended, 256 KB at most | 128 × 128, 21–38 KB |

`server-icon.png` (512 × 512) is the server icon: the Project Lumi mark (mint halo, ice-blue crystal) on navy, with room for
Discord's round crop. It comes from `../Project_Lumi_Logo_Icon.png`.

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
| `lumi_smug.png` | Lumi smug | 😏 | Lumi looking smug |
| `lumi_thinking.png` | Lumi thinking | 🤔 | Lumi thinking, finger on her chin, with a thought bubble |
| `lumi_hi.png` | Lumi hi | 👋 | Lumi waving hello |
| `lumi_curious.png` | Lumi curious | ❓ | Lumi tilting her head, a question mark beside her |
| `lumi_grumpy.png` | Lumi grumpy | 😤 | Lumi annoyed |
| `lumi_sleepy.png` | Lumi sleepy | 😴 | Lumi dozing on a cushion |
| `lumi_flustered.png` | Lumi flustered | 😳 | Lumi flustered, hands on her cheeks |
| `lumi_huh.png` | Lumi huh | ⁉️ | Lumi reading a map, question marks around her |
| `lumi_yes_or_no.png` | Lumi yes or no | ✅ | Lumi holding up a check and a cross |
| `lumi_brb.png` | Lumi brb | 💤 | Lumi curled up on a cushion |
| `lumi_texting.png` | Lumi texting | 📱 | Lumi lying down with her phone |
| `lumi_confused.png` | Lumi confused | 😕 | Lumi puzzled, hand to her mouth |
| `lumi_glare.png` | Lumi glare | 😒 | Lumi glaring |
| `lumi_hmm.png` | Lumi hmm | 🧐 | Lumi thinking, finger on her chin |

## The Alt Rig pack (current art)

The current Lumi and Lux art is the 24-asset Alt Rig pack ([docs/art-pack.md](../../../docs/art-pack.md)):
eight **emotes** (headshots) and four **stickers** (full body) for each of them. The files are in
`emoji/` (128 x 128, at most 256 KB; all well under) and `stickers/` (320 x 320, at most 512 KB), both
with a transparent background and the white outline kept. `manifest.json` lists them.

| Category | Lumi (upload from `emoji/`) | Lux (upload from `emoji/`) |
|---|---|---|
| Emotes | `lumi_neutral` `lumi_happy` `lumi_laugh` `lumi_love` `lumi_sad` `lumi_angry` `lumi_surprised` `lumi_confused` | `lux_neutral` `lux_happy` `lux_laughing` `lux_love` `lux_sad` `lux_angry` `lux_surprised` `lux_confused` |

| Category | Lumi (upload from `stickers/`) | Lux (upload from `stickers/`) |
|---|---|---|
| Stickers | `lumi_greeting` `lumi_yes_or_no` `lumi_working` `lumi_resting` | `lux_greeting` `lux_yes_or_no` `lux_working` `lux_resting` |

Upload the emotes as server **emoji** (Discord uses the file name, so type `:lux_angry:`), and the
stickers as server **stickers**. Server slots are limited (see above), so start with the ones you
want most; nothing is uploaded for you, and the bot never uploads anything.

**Two more emotes each.** `lumi_curious`, `lumi_thinking`, `lux_curious` and `lux_thinking` (in both folders) are
matching curious and thinking emotes, separate from the pack's confused ones. Upload them as emoji with the rest if you want them.

**What the bot sends.** Lumi answers with a normal Unicode reaction (`MOOD_EMOJI`) and no picture.
When Lux speaks, about one tagged reply in three gets her picture attached, `stickers/lux_<mood>.png`.
Her mood-to-picture map (`modules/discord_extras.py` `_LUX_MOODS`) now has angry, sad, love
(moved, sympathetic, compassionate, empathetic), surprised, confused and neutral (calm,
indifferent) beside the older happy, laughing, smug, curious, thinking, annoyed, sleepy and flustered.
Attachments need no upload, and the bot sends them as files, so her greeting, yes/no, working and
resting stickers are only for you to use in the server. If the server has emoji named
`lux_<mood>`, she also reacts with those.

**Names that were already in use keep working.** The new aliases are `lux_laugh` (same picture as
`lux_laughing`) and `lumi_hmm` (same as `lumi_thinking`); the curious and thinking names show the new extras.
`lumi_hi` and `lumi_brb`, and `lux_brb`, now
show the greeting and resting pictures; `lux_laugh` is the same picture as `lux_laughing`;
`lumi_texting`, `lumi_huh`, `lumi_curious`, `lumi_smug`, `lumi_thinking`, `lumi_hmm`, `lumi_grumpy`,
`lumi_glare`, `lumi_sleepy`, `lumi_flustered`, and Lux's older gaming, smug, annoyed, flustered and
sleepy files show the new design too. Lux's cold, frustrated, lost, scarf and shocked
pictures existed only in the old design and are gone. Anything already
uploaded to a server is unchanged until someone replaces it there.

**Rebuild.** `python scripts/build_alt_rig_art.py` (also what `python scripts/build_art_assets.py`
runs when `assets/branding/alt_model_art/` exists; the old sheet build needs `--legacy`). It
re-checks the sizes and the transparent corner. The full-size sources stay local.
