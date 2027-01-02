"""Export the Alt Rig art pack (Lumi and Lux) to the web chat, the Island and Discord.

    python scripts/build_alt_rig_art.py          # everything
    python scripts/build_alt_rig_art.py --check  # only verify what is on disk
    python scripts/build_alt_rig_art.py --brand  # only the Project Lumi brand icon's sizes

Sources (kept local, not in the repo; see docs/art-pack.md):
  assets/branding/alt_model_art/<who>/emotes/balanced_pack/        8 headshot emotes each
  assets/branding/alt_model_art/<who>/chibi_stikers/balanced_pack/ 4 full-body stickers each
  assets/branding/discord/<who>/<kind>/alt_rig_sources/balanced_pack/  the same files, full size

Writes, for the 24 core assets:
  web/stickers/<id>.webp and island/src/stickers/<id>.webp   (chat picker, reactions, pet)
  assets/branding/discord/stickers/<name>.png  320 x 320, <= 512 KB
  assets/branding/discord/emoji/<name>.png     128 x 128, <= 256 KB
  assets/branding/discord/manifest.json        the pack, its aliases and the old names kept

Old ids and Discord names stay: they are re-pointed at the closest new picture (aliases) or keep
their earlier art, so old messages, integrations and servers that already use them keep working.
Missing sources are skipped, so a checkout without the local art folders is left as it is.
"""
from __future__ import annotations

import json
import os
import sys

from PIL import Image

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "scripts"))
import build_art_assets as legacy  # noqa: E402  (clean / stray_pieces)

BRAND = os.path.join(ROOT, "assets", "branding")
ART = os.path.join(BRAND, "alt_model_art")
DISCORD = os.path.join(BRAND, "discord")
WEB_DIRS = (os.path.join(ROOT, "web", "stickers"), os.path.join(ROOT, "island", "src", "stickers"))

STICKER_MAX = 512 * 1024      # Discord: PNG, 320 x 320
EMOJI_MAX = 256 * 1024        # Discord: 128 x 128 recommended
MARGIN = 14                   # transparent margin on web art (keeps the outline off the edge)

# Pack file stem -> (web id suffix, Discord name suffix). Lumi's ids have no prefix, Lux's start "lux-".
EMOTES = [("neutral", "neutral", "neutral"), ("happy", "happy", "happy"), ("laugh", "laughing", "laugh"),
          ("love", "love", "love"), ("sad", "sad", "sad"), ("angry", "angry", "angry"),
          ("surprised", "surprised", "surprised"), ("confused", "confused", "confused")]
STICKERS = [("greeting", "greeting", "greeting"), ("yes_no", "yes-or-no", "yes_or_no"),
            ("working", "working", "working"), ("resting", "resting", "resting")]

# Old ids and names that now show the closest new picture (pack stem), per character.
WEB_ALIASES = {"lumi": {"wave": "greeting", "brb": "resting"}, "lux": {"brb": "resting"}}
DISCORD_ALIASES = {"lumi": {"hi": "greeting", "brb": "resting"}, "lux": {"brb": "resting", "laugh": "laugh"}}   # lux_laugh is the alias of lux_laughing

# Two extras per sister beside the core pack (the selected _Clear.png; Lux's _Green.png originals are kept):
# web id -> (who, file label, Discord names; the first is the main one, the rest are older names for it).
EXTRAS = {"curious": ("lumi", "Curious", ("lumi_curious",)), "thinking": ("lumi", "Thinking", ("lumi_thinking", "lumi_hmm")),
          "lux-curious": ("lux", "Curious", ("lux_curious",)), "lux-thinking": ("lux", "Thinking", ("lux_thinking",))}

# Earlier ChatGPT emotes for moods the 8-emote pack doesn't cover: id -> file (local, optional).
LEGACY_EMOTES = {
    "lumi": {"smug": "Smug", "annoyed": "Annoyed", "sleepy": "Dozing", "flustered": "Flustered"},
    "lux": {"smug": "Smug", "annoyed": "Annoyed", "flustered": "Flustered", "gaming": "Gaming", "sleepy": "Sleepy"},
}
LEGACY_DISCORD = {"lumi": {"grumpy": "annoyed", "glare": "annoyed", "smug": "smug", "sleepy": "sleepy",
                           "flustered": "flustered"},
                  "lux": {"smug": "smug", "annoyed": "annoyed", "flustered": "flustered",
                          "gaming": "gaming", "sleepy": "sleepy"}}


def _trim(im: Image.Image, pad: int = 0) -> Image.Image:
    im = im.convert("RGBA")
    box = im.getchannel("A").point(lambda v: 255 if v > 8 else 0).getbbox()
    im = im.crop(box) if box else im
    if not pad:
        return im
    out = Image.new("RGBA", (im.width + 2 * pad, im.height + 2 * pad), (0, 0, 0, 0))
    out.alpha_composite(im, (pad, pad))
    return out


def key_green(path: str) -> Image.Image:
    """Cut a picture drawn on flat green (the two Lux extras) out to transparent.

    The green differs a little from file to file, so the key is how far green leads the
    other two channels, not a fixed colour. The white sticker outline and the red art have
    no green lead; a blended edge pixel is un-mixed back to the outline's white (no green fringe).
    """
    import numpy as np
    px = np.asarray(Image.open(path).convert("RGB")).astype(np.float32)
    r, g, b = px[..., 0], px[..., 1], px[..., 2]
    lead = g - np.maximum(r, b)
    bg = np.median(lead[:8, :8]) or 240.0           # the corner is background
    f = np.clip(lead / bg, 0.0, 1.0)                # 1 = pure background
    f = np.where(f < 0.04, 0.0, f)
    f = np.where(f > 0.96, 1.0, f)
    alpha = 1.0 - f
    corner = np.array([np.median(px[:8, :8, c]) for c in range(3)], np.float32)
    colour = (px - f[..., None] * corner) / np.maximum(alpha[..., None], 0.05)
    edge = (f > 0)[..., None] & (alpha[..., None] < 0.98)
    colour = np.where(edge, np.maximum(colour, 235.0), colour)       # edge pixels sit on the white outline
    # despill: nothing left may be greener than it is red or blue
    colour[..., 1] = np.minimum(colour[..., 1], np.maximum(colour[..., 0], colour[..., 2]) + 6)
    colour = np.where(alpha[..., None] < 0.02, 255.0, colour)
    return Image.fromarray(np.dstack([np.clip(colour, 0, 255), alpha * 255]).astype(np.uint8), "RGBA")


def web_picture(im: Image.Image, longest: int) -> Image.Image:
    """Trim, scale to `longest` px, add a transparent margin, drop specks."""
    im = _trim(im)
    im.thumbnail((longest, longest), Image.LANCZOS)
    return legacy.clean(_trim(im, MARGIN))


def discord_square(im: Image.Image, n: int, pad: float = 0.03) -> Image.Image:
    """The picture centred on an n x n canvas with a small margin, outline and alpha kept."""
    im = _trim(im)
    side = max(im.size)
    sq = Image.new("RGBA", (side, side), (0, 0, 0, 0))
    sq.alpha_composite(im, ((side - im.width) // 2, (side - im.height) // 2))
    inner = round(n * (1 - 2 * pad))
    sq = sq.resize((inner, inner), Image.LANCZOS)
    out = Image.new("RGBA", (n, n), (0, 0, 0, 0))
    out.alpha_composite(sq, ((n - inner) // 2, (n - inner) // 2))
    return out


def _pack_file(who: str, kind: str, stem: str) -> str | None:
    """The pack picture for a stem ("neutral", "yes_no"), full size from the Discord sources first."""
    folder = "emotes" if kind == "emote" else "chibi_stikers"
    for base in (os.path.join(DISCORD, who, folder, "alt_rig_sources", "balanced_pack"),
                 os.path.join(ART, who, folder, "balanced_pack")):
        for f in sorted(os.listdir(base)) if os.path.isdir(base) else []:
            if f.lower().endswith(".png") and f[len(who) + 4:-4] == stem:    # lumi_01_neutral.png
                return os.path.join(base, f)
    return None


def web_id(who: str, suffix: str) -> str:
    return suffix if who == "lumi" else f"lux-{suffix}"


def mood_file(wid: str) -> str:
    """The website's mood picture for a web id: mood-curious.webp, lux-mood-curious.webp."""
    return wid.replace("lux-", "lux-mood-") + ".webp" if wid.startswith("lux-") else f"mood-{wid}.webp"


def discord_name(who: str, suffix: str) -> str:
    if who == "lux" and suffix == "laugh":      # her old Discord name is lux_laughing
        suffix = "laughing"
    return f"{who}_{suffix}"


def _save_web(name: str, im: Image.Image, lossless: bool = False) -> None:
    for d in WEB_DIRS:
        os.makedirs(d, exist_ok=True)
        if lossless:        # the keyed extras: lossy WebP tints the soft edge pixels
            im.save(os.path.join(d, f"{name}.webp"), lossless=True, method=4)
        else:
            im.save(os.path.join(d, f"{name}.webp"), quality=88, method=4)


def _save_discord(name: str, im: Image.Image) -> None:
    for kind, n in (("stickers", 320), ("emoji", 128)):
        d = os.path.join(DISCORD, kind)
        os.makedirs(d, exist_ok=True)
        discord_square(im, n).save(os.path.join(d, f"{name}.png"), optimize=True)


def build() -> dict:
    manifest: dict = {"core": {}, "web_aliases": {}, "discord_aliases": {}, "extras": {}, "kept_old_names": []}
    for who in ("lumi", "lux"):
        core = {"emotes": [], "stickers": []}
        loaded: dict[str, Image.Image] = {}
        for kind, table, key in (("emote", EMOTES, "emotes"), ("sticker", STICKERS, "stickers")):
            for stem, wid, dname in table:
                src = _pack_file(who, kind, stem)
                if not src:
                    print(f"  missing {who} {kind} {stem}: skipped")
                    continue
                im = Image.open(src).convert("RGBA")
                loaded[stem] = im
                _save_web(web_id(who, wid), web_picture(im, 320 if kind == "emote" else 400))
                _save_discord(discord_name(who, dname), im)
                core[key].append({"web_id": web_id(who, wid), "discord": discord_name(who, dname),
                                  "source": os.path.relpath(src, ROOT).replace(os.sep, "/")})
        manifest["core"][who] = core
        for old, stem in WEB_ALIASES[who].items():
            if stem in loaded:
                _save_web(web_id(who, old), web_picture(loaded[stem], 400))
                manifest["web_aliases"][web_id(who, old)] = web_id(who, {s: w for s, w, _ in EMOTES + STICKERS}[stem])
        for old, stem in DISCORD_ALIASES[who].items():
            if stem in loaded:
                _save_discord(f"{who}_{old}", loaded[stem])
                target = {s: d for s, _, d in EMOTES + STICKERS}[stem]
                manifest["discord_aliases"][f"{who}_{old}"] = discord_name(who, target)
        # moods the pack does not cover keep their earlier ChatGPT emote (when the local file is there)
        legacy_imgs: dict[str, Image.Image] = {}
        for mood, label in LEGACY_EMOTES[who].items():
            p = os.path.join(ART, who, "emotes", f"{who.capitalize()}_Alt_Emote_{label}_Transparent.png")
            if os.path.isfile(p):
                legacy_imgs[mood] = Image.open(p).convert("RGBA")
                _save_web(web_id(who, mood), web_picture(legacy_imgs[mood], 320))
        for dname, mood in LEGACY_DISCORD[who].items():
            if mood in legacy_imgs:
                _save_discord(discord_name(who, dname), legacy_imgs[mood])
        for wid, (owner, label, dnames) in EXTRAS.items():
            if owner != who:
                continue
            base = os.path.join(ART, who, "emotes", f"{who.capitalize()}_Alt_Emote_{label}")
            if os.path.isfile(base + "_Clear.png"):              # the selected transparent version
                src = base + "_Clear.png"
                cut = Image.open(src).convert("RGBA")
            elif who == "lux" and os.path.isfile(base + "_Green.png"):   # fallback: key the green original
                src = base + "_Green.png"
                cut = key_green(src)
            else:
                continue
            _save_web(wid, web_picture(cut, 320), lossless=True)
            for dname in dnames:
                _save_discord(dname, cut)
                if dname != dnames[0]:
                    manifest["discord_aliases"][dname] = dnames[0]
            manifest["extras"][wid] = {"discord": dnames[0], "source": os.path.relpath(src, ROOT).replace(os.sep, "/")}
        manifest["kept_old_names"].append(who)
    path = os.path.join(DISCORD, "manifest.json")
    with open(path, "w", encoding="utf-8", newline="\n") as f:
        json.dump(manifest, f, indent=2)
        f.write("\n")
    return manifest


# Website scenes: source, name, and the phone crop as (left, right) in source pixels. Crops keep the full
# height, so the halo and the boots stay in.
WEB_SCENES = (
    ("lumi/banners/Lumi_Web_Observatory.png", "lumi-observatory", (900, 1653)),
    ("lux/banners/Lux_Web_Arcade.png", "lux-arcade", (833, 1586)),
    ("duo/banners/Lumi_Lux_Web_Rooftop.png", "duo-rooftop", (376, 1317)),
)


def build_web_scenes() -> None:
    """The full-body website scenes: site/art/<name>-1672.webp, -1100.webp and the phone crop -crop.webp."""
    out = os.path.join(ROOT, "site", "art")
    for rel, name, (left, right) in WEB_SCENES:
        src = os.path.join(ART, *rel.split("/"))
        if not os.path.isfile(src):
            continue
        im = Image.open(src).convert("RGB")
        im.save(os.path.join(out, f"{name}-1672.webp"), quality=84, method=6)
        im.resize((1100, round(im.height * 1100 / im.width)), Image.LANCZOS).save(
            os.path.join(out, f"{name}-1100.webp"), quality=84, method=6)
        im.crop((left, 0, right, im.height)).save(os.path.join(out, f"{name}-crop.webp"), quality=84, method=6)


def build_site() -> None:
    """Website art from the shared pictures: the Duo scene and the skyline banner with a phone crop."""
    scene = os.path.join(ART, "duo", "scenes", "Lumi_Lux_Scene_Shared_Monitor_Wide.png")
    banner = os.path.join(ART, "duo", "banners", "Lumi_Lux_Banner_Night_Skyline.png")
    out = os.path.join(ROOT, "site", "art")
    if os.path.isfile(scene):
        im = Image.open(scene).convert("RGB")
        im.resize((1100, round(im.height * 1100 / im.width)), Image.LANCZOS).save(
            os.path.join(out, "scene-duo.webp"), quality=84, method=4)
    if os.path.isfile(banner):
        im = Image.open(banner).convert("RGB")
        im.resize((1800, round(im.height * 1800 / im.width)), Image.LANCZOS).save(
            os.path.join(out, "banner-wide.webp"), quality=84, method=4)
        # Phones get a tighter crop (about 2:1) that keeps Lumi's face, her halo and Lux, not a squeezed 3:1.
        crop = im.crop((round(im.width * 0.32), 0, im.width, im.height))
        crop.resize((1000, round(crop.height * 1000 / crop.width)), Image.LANCZOS).save(
            os.path.join(out, "banner-mobile.webp"), quality=84, method=4)


def build_readme_picture() -> None:
    """site/art/readme-lumi.webp: Lumi at her laptop, on top of the README (the sticker's loading mark cut off)."""
    im = Image.open(os.path.join(ART, "lumi", "chibi_stikers", "balanced_pack", "lumi_03_working.png")).convert("RGBA")
    im = im.crop((0, round(im.height * 0.118), im.width, im.height))
    im = im.crop(im.getbbox())
    im.thumbnail((560, 560), Image.LANCZOS)
    im = legacy.clean(im)
    im.save(os.path.join(ROOT, "site", "art", "readme-lumi.webp"), "WEBP", quality=90, method=6)


# The Project Lumi brand icon (halo and crystal on navy): the crop's centre is the mark's own centre.
LOGO = os.path.join(BRAND, "Project_Lumi_Logo_Icon.png")
LOGO_CENTRE = (626.5, 614.0)
LOGO_FULL, LOGO_TIGHT = 1228, 960      # crop sides: room for round and maskable crops; small sizes fill more


def _logo(side: int, n: int) -> Image.Image:
    cx, cy = LOGO_CENTRE
    box = (cx - side / 2, cy - side / 2, cx + side / 2, cy + side / 2)
    return Image.open(LOGO).convert("RGB").resize((n, n), Image.LANCZOS, box=box, reducing_gap=3.0)


def build_brand_icons() -> None:
    """The brand icon's sizes: web/icons/ (the web app; the website's deploy copies them into site/)
    and the Discord server icon. The original PNG is only read."""
    if not os.path.isfile(LOGO):
        return
    folder = os.path.join(ROOT, "web", "icons")
    for name, side, n in (("icon-16", LOGO_TIGHT, 16), ("icon-32", LOGO_TIGHT, 32), ("icon-48", LOGO_TIGHT, 48),
                          ("icon-brand-96", LOGO_TIGHT, 96), ("icon-180", LOGO_FULL, 180),
                          ("icon-192", LOGO_FULL, 192), ("icon-512", LOGO_FULL, 512)):
        _logo(side, n).save(os.path.join(folder, f"{name}.png"), optimize=True)
    _logo(LOGO_FULL, 512).save(os.path.join(DISCORD, "server-icon.png"), optimize=True)


def build_app_icons() -> None:
    """The Island's and desktop app's portraits and icons, from the web app's own pictures
    (web/Lumi-avatar.png, web/Lux.png), so every app shows one face. The icon files keep Lumi's portrait
    (island/src-tauri/icons/icon.png is the original); the brand icon is build_brand_icons."""
    for src, outs in (("web/Lumi-avatar.png", ("island/src/lumi-avatar.png", "island/src/lumi.png", "desktop/src/lumi.png")),
                      ("web/Lux.png", ("island/src/lux.png",))):
        for out in outs:
            path = os.path.join(ROOT, *out.split("/"))
            with Image.open(path) as old:
                size = old.size
            Image.open(os.path.join(ROOT, *src.split("/"))).convert("RGBA").resize(size, Image.LANCZOS).save(path, optimize=True)
    icon = Image.open(os.path.join(ROOT, "island", "src-tauri", "icons", "icon.png")).convert("RGBA")
    for app in ("island", "desktop"):
        folder = os.path.join(ROOT, app, "src-tauri", "icons")
        for name, n in (("32x32.png", 32), ("128x128.png", 128), ("128x128@2x.png", 256), ("icon.png", 512)):
            icon.resize((n, n), Image.LANCZOS).save(os.path.join(folder, name), optimize=True)
        icon.save(os.path.join(folder, "icon.ico"), sizes=[(n, n) for n in (16, 24, 32, 48, 64, 128, 256)])
        icon.save(os.path.join(folder, "icon.icns"))


def build_card_chibis() -> None:
    """The chibi faces on Home's greeting card (web/art/chibi-*.webp): Lumi, Lux, or both."""
    import numpy as np
    from scipy import ndimage

    def head(*parts: str) -> Image.Image:
        """The sticker without its separate marks (only the largest shape is kept)."""
        px = np.array(Image.open(os.path.join(BRAND, *parts)).convert("RGBA"))
        labels, _ = ndimage.label(px[..., 3] > 16)
        sizes = np.bincount(labels.ravel())
        sizes[0] = 0
        px[..., 3] = np.where(ndimage.binary_dilation(labels == sizes.argmax(), iterations=2), px[..., 3], 0)
        out = Image.fromarray(px)
        return out.crop(out.getchannel("A").point(lambda v: 255 if v > 16 else 0).getbbox())

    def square(art: Image.Image, name: str) -> None:
        side = round(max(art.size) * 1.08)
        out = Image.new("RGBA", (side, side), (0, 0, 0, 0))
        out.alpha_composite(art, ((side - art.width) // 2, (side - art.height) // 2))
        out.resize((192, 192), Image.LANCZOS).save(os.path.join(ROOT, "web", "art", f"chibi-{name}.webp"), "WEBP", quality=92)

    lumi = head("Lumi_Separated_Art_Assets", "Chibi_Stickers", "Lumi_Sheet1_03_Chibi_Laughing.png")
    lux = head("Lux_Separated_Art_Assets", "chibi stickers", "Lux_Chibi_03_Excited.png")
    # Heads only (the top of each sticker), so the face reads inside a small circle.
    lumi, lux = (im.crop((0, 0, im.width, round(im.height * 0.82))) for im in (lumi, lux))
    square(lumi, "lumi")
    square(lux, "lux")
    h = 600
    lumi, lux = (im.resize((round(im.width * h / im.height), h), Image.LANCZOS) for im in (lumi, lux))
    x, dy = round(lumi.width * 0.5), 300
    both = Image.new("RGBA", (x + lux.width, h + dy), (0, 0, 0, 0))
    both.alpha_composite(lux, (x, 0))
    both.alpha_composite(lumi, (0, dy))
    square(both.crop(both.getbbox()), "duo")


def build_gallery() -> None:
    """Small pictures for the website's emote and sticker gallery: site/art/pack/<id>.webp."""
    out = os.path.join(ROOT, "site", "art", "pack")
    os.makedirs(out, exist_ok=True)
    for src in (os.path.join(ROOT, "web", "stickers"),):
        ids = []
        for who in ("lumi", "lux"):
            ids += [web_id(who, w) for _s, w, _d in EMOTES + STICKERS]
        ids += list(EXTRAS)
        for wid in ids:
            p = os.path.join(src, f"{wid}.webp")
            if not os.path.isfile(p):
                continue
            im = Image.open(p).convert("RGBA")
            full_body = wid.split("-")[-1] in ("greeting", "working", "resting") or wid.endswith("yes-or-no")
            im.thumbnail((200, 260) if full_body else (220, 220), Image.LANCZOS)
            if wid in EXTRAS:
                im.save(os.path.join(out, f"{wid}.webp"), lossless=True, method=4)
            else:
                im.save(os.path.join(out, f"{wid}.webp"), quality=86, method=4)
    for wid in EXTRAS:                        # the website's mood buttons (40 px shown, 200 px stored)
        p = os.path.join(WEB_DIRS[0], f"{wid}.webp")
        if os.path.isfile(p):
            im = Image.open(p).convert("RGBA")
            im.thumbnail((200, 200), Image.LANCZOS)
            im.save(os.path.join(ROOT, "site", "art", mood_file(wid)), lossless=True, method=4)


def check() -> list[str]:
    """Problems with the exported pack (empty when it is all there and inside Discord's limits)."""
    problems: list[str] = []
    for who in ("lumi", "lux"):
        for table in (EMOTES, STICKERS):
            for _s, wid, dname in table:
                for d in WEB_DIRS:
                    if not os.path.isfile(os.path.join(d, f"{web_id(who, wid)}.webp")):
                        problems.append(f"missing {os.path.relpath(d, ROOT)}/{web_id(who, wid)}.webp")
                for kind, n, cap in (("stickers", 320, STICKER_MAX), ("emoji", 128, EMOJI_MAX)):
                    p = os.path.join(DISCORD, kind, f"{discord_name(who, dname)}.png")
                    if not os.path.isfile(p):
                        problems.append(f"missing {kind}/{discord_name(who, dname)}.png")
                        continue
                    im = Image.open(p)
                    if im.size != (n, n):
                        problems.append(f"{kind}/{os.path.basename(p)} is {im.size}, not {n}x{n}")
                    if os.path.getsize(p) > cap:
                        problems.append(f"{kind}/{os.path.basename(p)} is over {cap // 1024} KB")
                    if im.mode != "RGBA" or im.getchannel("A").getpixel((0, 0)) != 0:
                        problems.append(f"{kind}/{os.path.basename(p)} has no transparent corner")
    return problems


def main() -> None:
    if "--brand" in sys.argv:          # only the Project Lumi brand icon
        return build_brand_icons()
    if "--check" not in sys.argv:
        build_brand_icons()
        if not os.path.isdir(ART):
            print("alt_model_art/ not found: skipping the Alt Rig pack")
        else:
            build()
            build_site()
            build_web_scenes()
            build_app_icons()
            build_readme_picture()
            build_gallery()
            build_card_chibis()
    bad = check()
    for line in bad:
        print("PROBLEM:", line)
    print("Alt Rig pack OK" if not bad else f"{len(bad)} problem(s)")
    if bad:
        sys.exit(1)


if __name__ == "__main__":
    main()
