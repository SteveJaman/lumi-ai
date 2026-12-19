"""Rebuild Lumi's web art, chat stickers and Discord pack from the source art.

Source: assets/branding/Lumi_Separated_Art_Assets/ (the full-size PNGs).
Lux's come from assets/branding/Lux_Separated_Art_Assets/.
Writes:
  web/Lux.png, island/src/lux.png       her chat avatar
  web/Lumi-avatar.png, island/src/lumi-avatar.png   Lumi's, framed the same way
  site/art/*.webp                       website and README pictures
  web/stickers/*.webp                   chat stickers (names match modules/stickers.py)
  assets/branding/discord/stickers/     320 x 320 PNG Discord stickers
  assets/branding/discord/emoji/        128 x 128 PNG Discord emoji

Usage: python scripts/build_art_assets.py
"""
from __future__ import annotations

import os
import sys

from PIL import Image, ImageDraw, ImageFilter

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SRC = os.path.join(ROOT, "assets", "branding", "Lumi_Separated_Art_Assets")

SITE_ART = {
    "Banners/Lumi_Sheet1_02_Banner_Allium_Lounging.png": "banner-wide",
    "Banners/Lumi_Sheet2_08_Banner_Lounging_Chat.png": "banner-chat",
    "FullBody_Sprites/Lumi_Sheet1_01_FullBody_Standing.png": "lumi-standing",
    "FullBody_Sprites/Lumi_Sheet2_01_FullBody_Standing.png": "lumi-standing-2",
    "FullBody_Sprites/Lumi_Sheet2_15_FullBody_Winter_Coat.png": "lumi-winter",
    "Scenes/Lumi_Sheet2_09_Scene_Podcast_Mic.png": "scene-voice",
    "Scenes/Lumi_Sheet2_10_Scene_Hologram_Checklist.png": "scene-agent",
    "Scenes/Lumi_Sheet2_11_Scene_Reading_Photowall.png": "scene-memory",
    "Scenes/Lumi_Sheet1_13_Scene_Gaming_Minecraft.png": "scene-games",
    "Scenes/Lumi_Sheet1_11_Scene_Podcast_Mic.png": "scene-voice-2",
    "Scenes/Lumi_Sheet1_12_Scene_Reading_Book.png": "scene-library",
    "Chibi_Stickers/Lumi_Sheet2_02_Chibi_Happy_Heart.png": "mood-happy",
    "Chibi_Stickers/Lumi_Sheet1_04_Chibi_Sleeping_Zzz.png": "mood-sleepy",
    "Chibi_Stickers/Lumi_Sheet1_05_Chibi_Smug_Sparkle.png": "mood-smug",
    "Chibi_Stickers/Lumi_Sheet2_05_Chibi_Curious_Question.png": "mood-curious",
    "Chibi_Stickers/Lumi_Sheet1_07_Chibi_Annoyed_Grumpy.png": "mood-annoyed",
    "Chibi_Stickers/Lumi_Sheet2_07_Chibi_Thinking_Dots.png": "mood-thinking",
    "Chibi_Stickers/Lumi_Sheet2_06_Chibi_Flustered_Blush.png": "mood-flustered",
    "Chibi_Stickers/Lumi_Sheet1_03_Chibi_Laughing.png": "mood-laughing",
    "Chibi_Stickers/Lumi_Sheet2_16_Chibi_Waving_On_Tablet.png": "chibi-phone",
    "Chibi_Stickers/Lumi_Sheet1_10_Chibi_Giant_Question.png": "chibi-lost",
    "Chibi_Stickers/Lumi_Sheet2_14_Chibi_Check_And_Cross.png": "chibi-approve",
    "Chibi_Stickers/Lumi_Sheet2_13_Chibi_Sleeping_Pod_Zzz.png": "chibi-loading",
}

# chat sticker name -> site art it is copied from
CHAT_STICKERS = {
    "happy": "mood-happy", "laughing": "mood-laughing", "smug": "mood-smug",
    "curious": "mood-curious", "thinking": "mood-thinking", "annoyed": "mood-annoyed",
    "sleepy": "mood-sleepy", "flustered": "mood-flustered", "wave": "chibi-phone",
    "lost": "chibi-lost", "brb": "chibi-loading", "yes-or-no": "chibi-approve",
}

DISCORD = {
    "Sheet2_02_Chibi_Happy_Heart": "lumi_happy",
    "Sheet1_03_Chibi_Laughing": "lumi_laugh",
    "Sheet1_05_Chibi_Smug_Sparkle": "lumi_smug",
    "Sheet1_06_Chibi_Curious_Question": "lumi_curious",
    "Sheet1_08_Chibi_Thinking_Dots": "lumi_thinking",
    "Sheet1_07_Chibi_Annoyed_Grumpy": "lumi_grumpy",
    "Sheet1_04_Chibi_Sleeping_Zzz": "lumi_sleepy",
    "Sheet2_06_Chibi_Flustered_Blush": "lumi_flustered",
    "Sheet2_16_Chibi_Waving_On_Tablet": "lumi_hi",
    "Sheet1_10_Chibi_Giant_Question": "lumi_huh",
    "Sheet2_14_Chibi_Check_And_Cross": "lumi_yes_or_no",
    "Sheet2_13_Chibi_Sleeping_Pod_Zzz": "lumi_brb",
    "Sheet1_09_Chibi_Sitting_Phone": "lumi_texting",
    "Sheet2_12_Chibi_Hugging_Question": "lumi_confused",
    "Sheet2_04_Chibi_Annoyed_Glare": "lumi_glare",
    "Sheet2_07_Chibi_Thinking_Dots": "lumi_hmm",
}


# ---- Lux (modules/shadow.py): the same kinds of pictures from her own art ----
LUX_SRC = os.path.join(ROOT, "assets", "branding", "Lux_Separated_Art_Assets")
# sticker name -> chibi; web/stickers/lux-<name>.webp and the Discord lux_<name>.png
LUX_CHIBIS = {
    "happy": "09_Plush_Hug",
    "laughing": "03_Excited",
    "smug": "13_Unimpressed_Chat",
    "curious": "04_Confused",
    "thinking": "16_Thinking_Question",
    "annoyed": "11_Angry_Pout",
    "sleepy": "15_Sleepy_Plush",
    "flustered": "12_Flustered_Hearts",
    "lost": "08_Question",
    "angry": "01_Angry",
    "frustrated": "05_Frustrated",
    "surprised": "06_Surprised",
    "shocked": "14_Shocked",
    "gaming": "07_Gaming",
    "cold": "10_Scarf_Cold",
    "brb": "02_Sleepy_Plush",
    "scarf": "17_Scarf_Standing",
}
LUX_SITE_ART = {
    "full body sprites/Lux_FullBody_Arms_Crossed.png": "lux-standing",
}
LUX_SITE_MOODS = ("happy", "smug", "annoyed", "flustered", "gaming", "sleepy")
AVATAR_FROM = "scene/Lux_Scene_Finger_To_Lip.png"


def _sticker_outline(im: Image.Image, width: int = 9) -> Image.Image:
    """The picture on a clean white sticker border of even width with a thin grey rim, like
    Lumi's. Lux's source cut-outs have a ragged, patchy white edge; this covers it."""
    a = im.getchannel("A").point(lambda v: 255 if v > 100 else 0)
    a = a.filter(ImageFilter.GaussianBlur(2)).point(lambda v: 255 if v > 40 else 0)   # close pinholes

    def grow(mask: Image.Image, r: int) -> Image.Image:
        m = mask.filter(ImageFilter.GaussianBlur(r)).point(lambda v: 255 if v > 30 else 0)
        outside = m.copy()                                   # fill holes: paint the outside, keep the rest
        ImageDraw.floodfill(outside, (0, 0), 128)
        m = outside.point(lambda v: 0 if v == 128 else 255)
        return m.filter(ImageFilter.GaussianBlur(1.5)).point(lambda v: 255 if v > 127 else 0)

    white, rim = grow(a, width), grow(a, width + 2)
    out = Image.new("RGBA", im.size, (0, 0, 0, 0))
    out.paste((206, 212, 226, 255), (0, 0), rim.filter(ImageFilter.GaussianBlur(0.8)))
    out.paste((255, 255, 255, 255), (0, 0), white.filter(ImageFilter.GaussianBlur(0.8)))
    out.alpha_composite(im)
    return out.crop(out.getbbox())


def _lux_chibi(stem: str, side: int = 360) -> Image.Image:
    """A Lux chibi, cleaned, on an even sticker border and at most `side` px. Her cut-outs are
    tight, so it gets a margin first; without it `clean` would take the hearts and "!!" at the
    edges for leftovers of a neighbouring picture."""
    im = Image.open(os.path.join(LUX_SRC, "chibi stickers", f"Lux_Chibi_{stem}.png")).convert("RGBA")
    room = Image.new("RGBA", (im.width + 80, im.height + 80), (0, 0, 0, 0))
    room.alpha_composite(im, (40, 40))
    out = _sticker_outline(clean(room), width=max(5, round(max(im.size) / 85)))
    out.thumbnail((side, side), Image.LANCZOS)
    pad = Image.new("RGBA", (out.width + 8, out.height + 8), (0, 0, 0, 0))
    pad.alpha_composite(out, (4, 4))
    return pad


# Lumi's chat avatar, framed like Lux's: a close-up of her face from one of her scenes.
LUMI_AVATAR_FROM = ("Scenes/Lumi_Sheet2_10_Scene_Hologram_Checklist.png", (122, 12, 302, 192))


def build_lumi_avatar() -> None:
    rel, box = LUMI_AVATAR_FROM
    face = Image.open(os.path.join(SRC, rel)).convert("RGBA").crop(box).resize((256, 256), Image.LANCZOS)
    for out in (os.path.join(ROOT, "web", "Lumi-avatar.png"), os.path.join(ROOT, "island", "src", "lumi-avatar.png")):
        face.save(out, optimize=True)


def build_lux(site: str, chat: str, disc: str) -> int:
    for name, stem in LUX_CHIBIS.items():
        im = _lux_chibi(stem)
        im.save(os.path.join(chat, f"lux-{name}.webp"), "WEBP", quality=90, method=6)
        _fit(im, 320, 6).save(os.path.join(disc, "stickers", f"lux_{name}.png"), optimize=True)
        _fit(im, 128, 2).save(os.path.join(disc, "emoji", f"lux_{name}.png"), optimize=True)
    for rel, name in LUX_SITE_ART.items():
        clean(Image.open(os.path.join(LUX_SRC, rel))).save(os.path.join(site, f"{name}.webp"), "WEBP", quality=90, method=6)
    for name in LUX_SITE_MOODS:
        _lux_chibi(LUX_CHIBIS[name]).save(os.path.join(site, f"lux-mood-{name}.webp"), "WEBP", quality=90, method=6)
    face = Image.open(os.path.join(LUX_SRC, AVATAR_FROM)).convert("RGBA")
    side = int(min(face.size) * 0.82)
    left, top = (face.width - side) // 2, int(face.height * 0.08)
    face = face.crop((left, top, left + side, top + side)).resize((256, 256), Image.LANCZOS)
    for out in (os.path.join(ROOT, "web", "Lux.png"), os.path.join(ROOT, "island", "src", "lux.png")):
        face.save(out, optimize=True)
    return len(LUX_CHIBIS)


def _pieces(alpha: Image.Image) -> list[list[tuple[int, int, int]]]:
    """Separate pieces of a 0/255 mask (8-neighbour), each as (row, x0, x1) runs."""
    w, h = alpha.size
    data = alpha.tobytes()
    parent: list[int] = []

    def find(i: int) -> int:
        while parent[i] != i:
            parent[i] = parent[parent[i]]
            i = parent[i]
        return i

    runs: list[tuple[int, int, int]] = []
    prev: list[int] = []  # run ids on the row above
    for y in range(h):
        row = data[y * w:(y + 1) * w]
        cur: list[int] = []
        x = row.find(255)
        while x != -1:
            end = row.find(0, x)
            end = w if end == -1 else end
            rid = len(runs)
            runs.append((y, x, end))
            parent.append(rid)
            for pid in prev:  # touching, corners included
                _, px0, px1 = runs[pid]
                if px0 <= end and px1 >= x:
                    ra, rb = find(rid), find(pid)
                    if ra != rb:
                        parent[ra] = rb
            cur.append(rid)
            x = row.find(255, end)
        prev = cur
    groups: dict[int, list[tuple[int, int, int]]] = {}
    for rid, run in enumerate(runs):
        groups.setdefault(find(rid), []).append(run)
    return list(groups.values())


def _strays(im: Image.Image, margin: int = 12, share: float = 0.03,
            speck: int = 4) -> list[tuple[tuple[int, int, int, int], list]]:
    """(box, runs) of each leftover from neighbouring art on the source sheets.

    A leftover is a separate piece of the picture that is small (under `share`
    of the main piece) and sits within `margin` px of the edge, where the sheet
    was cut, or is a speck of `speck` px or less anywhere. A "?", "zzz" or
    sparkle drawn beside Lumi is bigger than that, so it stays.
    """
    alpha = im.getchannel("A").point(lambda v: 255 if v > 8 else 0)
    w, h = alpha.size
    pieces = _pieces(alpha)
    if len(pieces) < 2:
        return []
    sizes = [sum(x1 - x0 for _, x0, x1 in p) for p in pieces]
    main = max(sizes)
    out = []
    for size, runs in zip(sizes, pieces):
        if size == main:
            continue
        box = (min(r[1] for r in runs), min(r[0] for r in runs),
               max(r[2] for r in runs), max(r[0] for r in runs) + 1)
        x0, y0, x1, y1 = box
        near_edge = x0 <= margin or y0 <= margin or x1 >= w - margin or y1 >= h - margin
        if size <= speck or (size < main * share and near_edge):
            out.append((box, runs))
    return out


def stray_pieces(im: Image.Image) -> list[tuple[int, int, int, int]]:
    """Boxes of the leftovers `clean` would clear (empty when the picture is clean)."""
    return [box for box, _ in _strays(im.convert("RGBA"))]


def clean(im: Image.Image) -> Image.Image:
    """Clear leftovers from neighbouring art, keeping the canvas size."""
    im = im.convert("RGBA")
    strays = _strays(im)
    if strays:
        drop = Image.new("L", im.size, 0)
        draw = ImageDraw.Draw(drop)
        for _box, runs in strays:
            for y, x0, x1 in runs:
                draw.line([(x0, y), (x1 - 1, y)], fill=255)
        # and the faint fringe around each piece
        drop = drop.filter(ImageFilter.MaxFilter(3))
        alpha = im.getchannel("A")
        alpha.paste(0, (0, 0), drop)
        im.putalpha(alpha)
    return im


def _fit(im: Image.Image, size: int, pad: int) -> Image.Image:
    """Trim transparent edges, scale to fit a square canvas with padding, centre it."""
    im = clean(im)
    im = im.crop(im.getbbox())
    box = size - 2 * pad
    scale = min(box / im.width, box / im.height)
    im = im.resize((max(1, round(im.width * scale)), max(1, round(im.height * scale))), Image.LANCZOS)
    canvas = Image.new("RGBA", (size, size), (0, 0, 0, 0))
    canvas.alpha_composite(im, ((size - im.width) // 2, (size - im.height) // 2))
    return canvas


def main() -> None:
    alt = os.path.join(ROOT, "assets", "branding", "alt_model_art")
    if os.path.isdir(alt) and "--legacy" not in sys.argv:
        # The Alt Rig art replaced these pictures; this old build would put the old ones back.
        print("alt_model_art/ found: building the Alt Rig pack (pass --legacy for the old sheets)")
        import build_alt_rig_art
        build_alt_rig_art.main()
        return
    site = os.path.join(ROOT, "site", "art")
    chat = os.path.join(ROOT, "web", "stickers")
    disc = os.path.join(ROOT, "assets", "branding", "discord")
    for d in (site, chat, os.path.join(disc, "stickers"), os.path.join(disc, "emoji")):
        os.makedirs(d, exist_ok=True)

    for rel, name in SITE_ART.items():
        im = clean(Image.open(os.path.join(SRC, rel)))
        im.save(os.path.join(site, f"{name}.webp"), "WEBP", quality=90, method=6)
    for name, art in CHAT_STICKERS.items():
        Image.open(os.path.join(site, f"{art}.webp")).save(
            os.path.join(chat, f"{name}.webp"), "WEBP", quality=90, method=6)
    for stem, name in DISCORD.items():
        im = Image.open(os.path.join(SRC, "Chibi_Stickers", f"Lumi_{stem}.png")).convert("RGBA")
        _fit(im, 320, 6).save(os.path.join(disc, "stickers", f"{name}.png"), optimize=True)
        _fit(im, 128, 2).save(os.path.join(disc, "emoji", f"{name}.png"), optimize=True)
    lux = build_lux(site, chat, disc)
    build_lumi_avatar()
    print(f"{len(SITE_ART)} site pictures, {len(CHAT_STICKERS)} chat stickers, "
          f"{len(DISCORD)} Discord stickers and emoji; {lux} of each for Lux")


if __name__ == "__main__":
    main()
