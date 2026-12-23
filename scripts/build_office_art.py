"""
Cut the illustrated office's art (assets/branding/character_masters/) into the transparent
runtime files the Pipeline draws, and write the room's map beside them:

    office_room.png          -> web/office/room.webp
    lumi_office_3head.png    -> web/office/lumi/<pose>.webp      (magenta key)
    lux_office_3head.png     -> web/office/lux/<pose>.webp       (green key)
    helper_office.png        -> web/office/helper/<pose>.webp    (magenta key)
    props.png                -> web/office/props/<prop>.webp     (magenta key)
    this file's ROOM + poses -> web/office/room.js               (window.LUMI_ROOM, JSON)

    python scripts/build_office_art.py            # rebuild web/office
    python scripts/build_office_art.py --check DIR  # also write contact sheets to look at
    python scripts/sync_themes.py                 # then copy it into the Island

A character sheet is 4 columns x 2 rows, one pose per cell (POSES below). It is not a
directional walk sheet, so it never goes through pixel-office/lumi-sprites.js.
Nothing here is mirrored: Lux keeps her red eye on the viewer's left and the gold on the right.
"""

import argparse
import json
import os

import numpy as np
from PIL import Image, ImageDraw
from scipy import ndimage

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SRC = os.path.join(ROOT, "assets", "branding", "character_masters")
OUT = os.path.join(ROOT, "web", "office")

POSES = ["stand", "walk", "type", "read", "point", "raise", "celebrate", "doze"]   # reading order
PROPS = ["magnifier", "book", "laptop", "pen", "folder"]                           # left to right
MAGENTA, GREEN = (255, 0, 255), (0, 255, 0)
PAD = 3

# Where each pose stands, in sheet pixels. x is her body's axis (so a raised arm or a wide pose
# doesn't push her sideways), y the ground under her feet; for "type" it is the seat under her
# hips instead. "height" is how tall she is standing, halo included: the renderer's unit of size.
SHEETS = {
    "lumi": {
        "file": "lumi_office_3head.png", "key": MAGENTA, "height": 386,
        "anchors": {"stand": (228, 421), "walk": (655, 421), "type": (1106, 352), "read": (1541, 421),
                    "point": (231, 861), "raise": (658, 861), "celebrate": (1100, 861), "doze": (1546, 861)},
    },
    "lux": {
        "file": "lux_office_3head.png", "key": GREEN, "height": 424,
        "anchors": {"stand": (238, 431), "walk": (678, 431), "type": (1104, 362), "read": (1531, 431),
                    "point": (237, 873), "raise": (679, 873), "celebrate": (1094, 873), "doze": (1533, 873)},
    },
    # The helper floats: its anchor is the floor below it, one hover height under its body.
    "helper": {
        "file": "helper_office.png", "key": MAGENTA, "height": 370, "floats": True,
        "anchors": {"stand": (228, 422), "walk": (662, 422), "type": (1088, 405), "read": (1540, 440),
                    "point": (217, 866), "raise": (660, 862), "celebrate": (1106, 866), "doze": (1535, 870)},
    },
}


def cut_out(im: Image.Image, key) -> np.ndarray:
    """The sheet as straight-alpha RGBA floats with the key colour gone, gaps in the hair and
    halos included. A pixel's share of key colour is judged against the art next to it, so soft
    edges come out as real transparency and the key's tint is taken back out of them."""
    c = np.asarray(im.convert("RGB")).astype(np.float32)
    r, g, b = c[..., 0], c[..., 1], c[..., 2]
    spill = (g - np.maximum(r, b)) if key == GREEN else (np.minimum(r, b) - g)
    k = np.median(c[:8].reshape(-1, 3), axis=0)
    kspill = float((k[1] - max(k[0], k[2])) if key == GREEN else (min(k[0], k[2]) - k[1]))
    back = spill > 0.5 * kspill
    near = ndimage.binary_dilation(back, iterations=3)
    solid = ~near
    # the closest solid art: what an edge pixel would look like without the key in it
    idx = ndimage.distance_transform_edt(~solid, return_distances=False, return_indices=True)
    art = c[idx[0], idx[1]]
    base = np.clip(spill[idx[0], idx[1]], 0, 0.3 * kspill)
    a = np.where(near, 1 - np.clip((spill - base) / (kspill - base), 0, 1), 1.0)
    a = np.where(a < 0.06, 0, np.where(a > 0.96, 1, a))
    safe = np.maximum(a, 0.05)[..., None]
    f = np.clip((c - (1 - a[..., None]) * k) / safe, 0, 255)
    trust = np.clip((a - 0.25) / 0.5, 0, 1)[..., None]
    f = np.where(near[..., None], f * trust + art * (1 - trust), f)
    # The key also tinted some art a few pixels in (hair tips, between fingers). Neither sister has
    # anything that green or that magenta near her outline, so cap it there. Lux's gold eye is far inside.
    rim = ndimage.distance_transform_edt(~back) < 14
    if key == GREEN:
        f[..., 1] = np.where(rim, np.minimum(f[..., 1], f[..., 2] * 1.12 + 6), f[..., 1])
        # Further in, nothing of Lux's is greener than it is red and blue (her gold eye is redder).
        f[..., 1] = np.minimum(f[..., 1], np.maximum(f[..., 0], f[..., 2]))
    else:
        over = np.minimum(f[..., 0], f[..., 2]) - f[..., 1] - 42
        for ch in (0, 2):
            f[..., ch] = np.where(rim & (over > 0), f[..., ch] - over, f[..., ch])
    return np.dstack([np.clip(f, 0, 255), a * 255]).astype(np.float32)


def pieces(rgba: np.ndarray, cell_of) -> dict:
    """Which cell every separate piece of art belongs to (by its middle), specks dropped, so a
    halo or a sleep bubble stays whole and with its owner."""
    lab, n = ndimage.label(rgba[..., 3] > 12, structure=np.ones((3, 3)))
    area = ndimage.sum_labels(np.ones_like(lab), lab, range(1, n + 1))
    top = ndimage.maximum(rgba[..., 3], lab, range(1, n + 1))          # a faint line along the sheet's edge isn't art
    mid = ndimage.center_of_mass(np.ones_like(lab), lab, range(1, n + 1))
    owner = np.full(n + 1, -1)
    for i in range(n):
        if area[i] >= 24 and top[i] > 100:
            owner[i + 1] = cell_of(mid[i][1], mid[i][0])
    return owner[lab]


def crop(rgba: np.ndarray, mask: np.ndarray):
    ys, xs = np.nonzero(mask)
    x0, y0, x1, y1 = xs.min() - PAD, ys.min() - PAD, xs.max() + 1 + PAD, ys.max() + 1 + PAD
    out = np.zeros((y1 - y0, x1 - x0, 4), np.float32)
    sx0, sy0, sx1, sy1 = max(x0, 0), max(y0, 0), min(x1, rgba.shape[1]), min(y1, rgba.shape[0])
    part = rgba[sy0:sy1, sx0:sx1].copy()
    part[~mask[sy0:sy1, sx0:sx1]] = 0
    out[sy0 - y0:sy1 - y0, sx0 - x0:sx1 - x0] = part
    return Image.fromarray(np.round(out).astype(np.uint8), "RGBA"), (int(x0), int(y0))


def save(im: Image.Image, *path):
    p = os.path.join(OUT, *path)
    os.makedirs(os.path.dirname(p), exist_ok=True)
    im.save(p, "WEBP", quality=92, alpha_quality=100, method=6)


def cut_sheet(name: str) -> dict:
    spec = SHEETS[name]
    im = Image.open(os.path.join(SRC, spec["file"]))
    rgba = cut_out(im, spec["key"])
    w, h = im.size
    owner = pieces(rgba, lambda x, y: int(x * 4 // w) + 4 * int(y * 2 // h))
    poses = {}
    for i, pose in enumerate(POSES):
        art, (x0, y0) = crop(rgba, owner == i)
        save(art, name, f"{pose}.webp")
        ax, ay = spec["anchors"][pose]
        poses[pose] = {"src": f"{name}/{pose}.webp", "w": art.width, "h": art.height, "ax": ax - x0, "ay": ay - y0}
    return {"height": spec["height"], "floats": bool(spec.get("floats")), "poses": poses}


def cut_props() -> dict:
    im = Image.open(os.path.join(SRC, "props.png"))
    # the lens is see-through: everything that isn't solid art keeps its share of the key as glass
    rgba = cut_out(im, MAGENTA)
    c = np.asarray(im.convert("RGB")).astype(np.float32)
    lens = np.zeros(c.shape[:2], bool)
    yy, xx = np.mgrid[:im.height, :im.width]
    lens[((xx - 151) / 74.0) ** 2 + ((yy - 332) / 54.0) ** 2 < 1] = True
    share = np.clip((np.minimum(c[..., 0], c[..., 2]) - c[..., 1]) / 251.0, 0, 1)
    glass = lens & (share > 0.04)
    rgba[glass, 3] = 255 * np.clip(1 - share[glass] * 2.2, 0.28, 1)
    rgba[glass, 0] = np.minimum(rgba[glass, 0], c[glass, 1] + 60)
    rgba[glass, 1] = np.clip(c[glass, 1] + 70, 0, 255)
    rgba[glass, 2] = np.clip(c[glass, 1] + 85, 0, 255)
    solid = pieces(rgba, lambda x, y: 0) == 0
    lab, n = ndimage.label(ndimage.binary_dilation(solid.any(axis=0), iterations=6))   # one run of columns each
    assert n == len(PROPS), f"expected {len(PROPS)} props, found {n}"
    out = {}
    for i, prop in enumerate(PROPS, 1):
        art, _ = crop(rgba, solid & (lab == i)[None, :])
        art.thumbnail((160, 160), Image.LANCZOS)
        save(art, "props", f"{prop}.webp")
        out[prop] = {"src": f"props/{prop}.webp", "w": art.width, "h": art.height}
    return out


def contact(folder: str):
    """Every cut-out on dark, light and mid-grey, to look for fringes."""
    os.makedirs(folder, exist_ok=True)
    for name in [*SHEETS, "props"]:
        files = [f"{p}.webp" for p in (PROPS if name == "props" else POSES)]
        ims = [Image.open(os.path.join(OUT, name, f)).convert("RGBA") for f in files]
        cw, ch = max(i.width for i in ims) + 10, max(i.height for i in ims) + 10
        sheet = Image.new("RGBA", (cw * len(ims), ch * 3))
        for r, bg in enumerate(((12, 14, 22, 255), (250, 250, 250, 255), (120, 120, 120, 255))):
            sheet.paste(bg, (0, r * ch, sheet.width, (r + 1) * ch))
            for c, im in enumerate(ims):
                sheet.alpha_composite(im, (c * cw + 5, r * ch + 5))
        sheet.convert("RGB").save(os.path.join(folder, f"{name}.png"))


# ── The room ──────────────────────────────────────────────────────
# Everything here is in office_room.png pixels; room.js holds it at half size (836 x 470 units).
UNIT, TILE = 2, 16
ROOM_PX = (1672, 940)

# Where feet may go. The strip behind the lead desk and the one behind the review chairs are part of it.
FLOOR = [
    [(450, 418), (606, 418), (606, 548), (1088, 548), (1088, 418), (1232, 418), (1206, 474), (1492, 474),
     (1492, 500), (1262, 500), (1222, 560), (1206, 590), (1212, 740), (1300, 925), (520, 925), (520, 690),
     (496, 592), (236, 592), (236, 548), (330, 512), (452, 480)],
    [(450, 418), (830, 418), (830, 450), (450, 450)],
    [(950, 418), (1230, 418), (1230, 450), (950, 450)],
    [(290, 482), (470, 482), (470, 530), (290, 530)],              # to the research chair
    [(350, 895), (540, 895), (540, 925), (350, 925)],              # to the writing chair
]

# Furniture someone can walk behind, cut out of the room along its outline. z is where it
# touches the floor: whoever stands further back than that is drawn first, then the furniture.
FURNITURE = {
    "lead desk": {"z": 515, "outline": [
        (627, 390), (639, 375), (662, 359), (688, 362), (708, 372), (696, 326), (791, 326), (797, 384), (807, 385),
        (813, 377), (826, 377), (828, 386), (900, 386), (928, 362), (970, 359), (954, 385), (977, 386), (977, 332),
        (906, 332), (906, 323), (973, 323), (988, 323), (988, 329), (983, 330), (983, 387), (1002, 387), (1003, 367),
        (1033, 367), (1034, 385), (1069, 402), (1069, 410), (1063, 413), (1063, 510), (963, 513), (700, 519),
        (630, 516), (630, 417), (624, 416), (625, 404)]},
    "writing desk": {"z": 890, "outline": [
        (0, 660), (21, 665), (22, 611), (35, 582), (66, 580), (77, 605), (77, 640), (87, 643), (88, 561), (108, 549),
        (127, 547), (151, 555), (152, 622), (169, 624), (166, 576), (210, 576), (205, 625), (379, 627), (384, 633),
        (379, 652), (377, 712), (404, 649), (431, 626), (465, 606), (480, 610), (485, 626), (442, 803), (415, 845),
        (397, 861), (399, 892), (388, 895), (370, 890), (431, 926), (431, 940), (0, 940)]},
    "review table": {"z": 640, "outline": [
        (1291, 564), (1290, 523), (1299, 517), (1376, 516), (1386, 526), (1395, 556), (1440, 552), (1440, 511),
        (1453, 504), (1518, 503), (1534, 512), (1545, 548), (1553, 548), (1554, 540), (1570, 533), (1588, 542),
        (1592, 552), (1605, 551), (1605, 533), (1570, 518), (1607, 470), (1672, 471), (1672, 640), (1400, 672),
        (1385, 672), (1232, 592), (1229, 572)]},
}

# A screen or surface that lights up while that role works.
GLOWS = {
    "chat": [[(773, 419), (960, 417), (960, 422), (773, 424)], [(773, 502), (960, 500), (960, 505), (773, 507)]],
    "plan": [[(590, 130), (1118, 130), (1118, 354), (590, 354)]],
    "research": [[(143, 296), (212, 294), (212, 361), (143, 364)], [(217, 293), (320, 291), (320, 354), (217, 359)]],
    "browser": [[(1312, 582), (1512, 565), (1620, 612), (1410, 632)]],
    "build": [[(1360, 281), (1458, 282), (1458, 343), (1360, 338)], [(1463, 282), (1563, 282), (1563, 348), (1463, 344)]],
    "operate": [[(90, 566), (148, 562), (148, 634), (92, 638)]],
}

# work/rest: the floor under them. seat: where their hips are when they sit there.
SEATS = {
    "chat": {"work": {"at": (848, 440), "seat": (848, 408)}, "rest": {"at": (850, 606)}},
    "plan": {"work": {"at": (556, 478)}, "rest": {"at": (650, 690)}},
    "research": {"work": {"at": (276, 498), "seat": (272, 440)}, "rest": {"at": (410, 566)}},
    "browser": {"work": {"at": (1176, 716)}, "rest": {"at": (1090, 800)}},
    "build": {"work": {"at": (1416, 476), "seat": (1412, 418)}, "rest": {"at": (1190, 540)}},
    "operate": {"work": {"at": (356, 914), "seat": (338, 838)}, "rest": {"at": (790, 850)}},
}
PARTNER = {"at": (1010, 590)}                      # in Duo the other sister stands beside the lead desk
SPOTS = {"window": [(1206, 440)], "books": [(476, 436)]}
FIGURE_AT = ((430, 206), (930, 330))               # (floor y, how tall a sister is there): perspective
FIGURE_SIZE = {"lumi": 1.0, "lux": 1.0, "helper": 0.72}


def _inside(poly, x, y) -> bool:
    hit = False
    for (x1, y1), (x2, y2) in zip(poly, poly[1:] + poly[:1]):
        if (y1 > y) != (y2 > y) and x < (x2 - x1) * (y - y1) / (y2 - y1) + x1:
            hit = not hit
    return hit


def room_data(figures: dict, props: dict) -> dict:
    office = open(os.path.join(ROOT, "web", "pixel-office", "office.js"), encoding="utf-8").read()
    team = json.loads(office[office.index("=") + 1:].strip().rstrip(";"))["agents"]     # names, accents, order
    u = lambda p: [round(p[0] / UNIT, 1), round(p[1] / UNIT, 1)]
    w, h = ROOM_PX[0] // UNIT, ROOM_PX[1] // UNIT
    cols, rows = w // TILE, h // TILE
    mid = lambda i: (i * TILE + TILE / 2) * UNIT
    walk = ["".join("1" if any(_inside(p, mid(c), mid(r)) for p in FLOOR) else "0" for c in range(cols))
            for r in range(rows)]

    def spot(s):
        x, y = u(s["at"])
        out = {"col": int(x // TILE), "row": int(y // TILE), "x": x, "y": y, "face": "down", "sit": "seat" in s}
        if "seat" in s:
            out["seat"] = u(s["seat"])
        return out

    agents = {a: {"name": m["name"], "accent": m["accent"], "order": m["order"], "work": spot(SEATS[a]["work"]),
                  "rest": spot(SEATS[a]["rest"]), "glow": [[u(p) for p in q] for q in GLOWS[a]]}
              for a, m in team.items()}
    (y0, s0), (y1, s1) = FIGURE_AT
    for name, fig in figures.items():
        fig["size"] = FIGURE_SIZE[name]
    return {
        "W": w, "H": h, "tile": TILE, "cols": cols, "rows": rows, "room": "room.webp", "walk": walk,
        "agents": agents, "partner": spot(PARTNER),
        "spots": {k: [spot({"at": p}) for p in v] for k, v in SPOTS.items()},
        "furniture": [{"name": k, "z": f["z"] / UNIT, "outline": [u(p) for p in f["outline"]]}
                      for k, f in FURNITURE.items()],
        "figureAt": [[y0 / UNIT, s0 / UNIT], [y1 / UNIT, s1 / UNIT]],
        "timing": {"walk_px_s": 62, "walk_frame_s": 0.15, "type_frame_s": 0.4},
        "figures": figures, "props": props,
    }


def main():
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("--check", metavar="DIR", help="also write contact sheets on dark, light and grey")
    args = ap.parse_args()
    figures = {name: cut_sheet(name) for name in SHEETS}
    props = cut_props()
    save(Image.open(os.path.join(SRC, "office_room.png")).convert("RGB").crop((0, 0, *ROOM_PX)), "room.webp")
    with open(os.path.join(OUT, "room.js"), "w", encoding="utf-8", newline="\n") as f:
        f.write("// Generated by scripts/build_office_art.py: the illustrated office's map, poses and props.\n")
        f.write("window.LUMI_ROOM = " + json.dumps(room_data(figures, props), separators=(",", ":")) + ";\n")
    if args.check:
        contact(args.check)
    size = sum(os.path.getsize(os.path.join(d, x)) for d, _, fs in os.walk(OUT) for x in fs)
    print(f"wrote web/office ({size // 1024} KB). Now run scripts/sync_themes.py.")


if __name__ == "__main__":
    main()
