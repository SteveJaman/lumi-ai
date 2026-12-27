"""The New Year look's pictures: python scripts/build_new_year_art.py

Reads the art the app already ships (web/art, web/stickers, web/office) and writes web/art/seasonal/new-year/:
scenes/ (the same scenes with fireworks behind the sisters and gold confetti) and figures/ (their stickers without the white
edge, holding a sparkler). Nothing is drawn over the originals, and the same input gives the same files.
sparklers.webp and the svgs are the design's own and are not touched. docs/seasonal-experiences.md lists where each one shows."""
import math
import os

import numpy as np
from PIL import Image, ImageDraw, ImageFilter

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
WEB = os.path.join(ROOT, "web")
OUT = os.path.join(WEB, "art", "seasonal", "new-year")
GOLD, MINT, ROSE = (255, 214, 140), (150, 240, 222), (255, 150, 176)

# scene: bursts as (x, y, radius, colour), parts of the width, height and height. They sit where there is sky, glass or a plain
# wall; `_behind` keeps them off anything bright, so they never cross a face.
SCENES = {
    "banner-agents": [(.80, .20, .24, GOLD), (.93, .30, .17, ROSE), (.70, .08, .11, MINT)],
    "banner-home": [(.49, .30, .24, GOLD), (.585, .13, .13, MINT), (.945, .15, .15, ROSE)],
    "banner-studio": [(.17, .20, .22, GOLD), (.845, .44, .12, ROSE), (.785, .10, .13, GOLD), (.965, .30, .14, MINT)],
    "banner-workspace": [(.10, .14, .16, GOLD), (.655, .07, .10, GOLD), (.95, .20, .20, ROSE)],
    "hero-duo": [(.10, .32, .22, GOLD), (.265, .16, .16, ROSE), (.70, .16, .12, GOLD), (.355, .40, .10, MINT)],
    "block-world-duo": [(.50, .13, .14, GOLD), (.41, .27, .08, MINT)],
    "karaoke-duo": [(.05, .30, .13, GOLD), (.95, .28, .13, GOLD), (.50, .10, .09, GOLD)],
    "launch-karaoke": [(.62, .13, .15, GOLD), (.92, .16, .17, ROSE), (.27, .10, .10, MINT)],
    "tile-karaoke": [(.16, .13, .15, GOLD), (.70, .10, .11, ROSE), (.93, .33, .12, GOLD)],
    "tile-memory": [(.28, .10, .11, GOLD), (.74, .11, .12, ROSE), (.80, .52, .09, GOLD)],
    "tile-office": [(.88, .13, .15, GOLD), (.96, .28, .11, ROSE), (.36, .08, .09, GOLD)],
    "card-lumi": [(.14, .28, .20, GOLD), (.87, .24, .17, GOLD), (.96, .60, .10, MINT)],
    "card-lux": [(.13, .26, .18, GOLD), (.88, .22, .19, GOLD), (.05, .60, .10, ROSE)],
}
QUALITY = {"card-lumi": 88, "card-lux": 88}

# figure: (sticker, sparkler as (x, y of the light, x, y where the stick is held), all parts of the sticker)
FIGURES = {
    "lumi": ("happy", (.93, .30, .86, .84)), "lux": ("lux-happy", (.07, .30, .15, .86)),
    "lumi-chibi": ("wave", (.055, .20, .155, .375)), "lux-chibi": ("lux-greeting", (.02, .015, .135, .17)),
    "lumi-working": ("working", (.93, .20, .86, .62)), "lux-working": ("lux-working", (.07, .20, .14, .62)),
    "lumi-list": ("yes-or-no", None), "lux-list": ("lux-yes-or-no", None),
    "lumi-map": ("lost", None), "lumi-curious": ("curious", (.07, .32, .14, .86)), "lux-curious": ("lux-curious", (.06, .32, .13, .86)),
    "lux-gaming": ("lux-gaming", (.94, .24, .88, .84)), "lumi-thinking": ("thinking", (.07, .32, .14, .86)),
    "lux-thinking": ("lux-thinking", (.94, .52, .88, .88)), "lumi-resting": ("resting", None),
    "lumi-love": ("love", (.94, .28, .88, .80)), "lux-laughing": ("lux-laughing", (.94, .28, .88, .84)),
    "lumi-laughing": ("laughing", (.07, .30, .14, .86)), "lumi-smug": ("smug", (.93, .30, .86, .84)), "lux-smug": ("lux-smug", (.07, .30, .14, .86)),
    "lumi-annoyed": ("annoyed", None), "lux-annoyed": ("lux-annoyed", None),
    "lumi-listening": ("pet-lumi-listening", (.10, .30, .24, .70)), "lux-listening": ("pet-lux-listening", (.10, .30, .24, .70)),
}
NO_EDGE = {"pet-lumi-listening", "pet-lux-listening"}       # already without the white edge


def step(v, a, b):
    t = np.clip((v - a) / (b - a), 0, 1)
    return t * t * (3 - 2 * t)


def burst(layer, x, y, r, colour, seed):
    """One firework on a black picture: tapering rays that end in a bright bead, a second ring inside."""
    rnd = np.random.default_rng(seed)
    d = ImageDraw.Draw(layer)
    for ring, n in ((1.0, 26), (.62, 18)):
        for k in range(n):
            a = 2 * math.pi * (k + rnd.uniform(-.18, .18)) / n
            end = r * ring * rnd.uniform(.86, 1.06)
            for i in range(9):                      # brighter and a little lower toward the end, as sparks fall
                p, q = .22 + i * .085, .22 + (i + .75) * .085
                sag = lambda t: r * .07 * t * t
                k2 = (.25 + .75 * i / 8) * (1 if ring == 1 else .7)
                d.line([(x + math.cos(a) * end * p, y + math.sin(a) * end * p + sag(p)), (x + math.cos(a) * end * q, y + math.sin(a) * end * q + sag(q))],
                       fill=tuple(int(c * k2) for c in colour), width=max(1, round(r / 60)))
            bx, by, b = x + math.cos(a) * end, y + math.sin(a) * end + r * .07, max(1, r / 46)
            d.ellipse([bx - b, by - b, bx + b, by + b], fill=(255, 246, 224))


def confetti(layer, seed, amount):
    rnd = np.random.default_rng(seed)
    w, h = layer.size
    d = ImageDraw.Draw(layer)
    for _ in range(amount):
        x, y, s, a = rnd.uniform(0, w), h * rnd.uniform(0, 1) ** 1.5, h * rnd.uniform(.004, .011), rnd.uniform(0, math.pi)
        c = [GOLD, GOLD, GOLD, MINT, ROSE][rnd.integers(5)]
        dx, dy = math.cos(a) * s, math.sin(a) * s
        d.polygon([(x - dx, y - dy), (x + dy * .5, y - dx * .5), (x + dx, y + dy), (x - dy * .5, y + dx * .5)], fill=c)


def light_up(base, layer, blur, behind=True):
    """Add the light of `layer` (with a soft glow) to `base`, only where `base` is dark enough to be background."""
    b, li = np.asarray(base, np.float32) / 255, np.asarray(layer, np.float32) / 255
    glow = np.asarray(layer.filter(ImageFilter.GaussianBlur(blur)), np.float32) / 255
    lum = b @ np.array([.3, .59, .11], np.float32)
    keep = 1.0
    if behind:
        soft = Image.fromarray((step(lum, .20, .42) * 255).astype(np.uint8)).filter(ImageFilter.MaxFilter(5)).filter(ImageFilter.GaussianBlur(2))
        keep = (1 - np.asarray(soft, np.float32) / 255)[..., None]
    add = np.clip(li + glow * 1.5, 0, 1) * keep
    return Image.fromarray((np.clip(1 - (1 - b) * (1 - add), 0, 1) * 255).astype(np.uint8))


def scene(name, bursts):
    base = Image.open(os.path.join(WEB, "art", name + ".webp")).convert("RGB")
    big = (base.width * 2, base.height * 2)
    layer = Image.new("RGB", big)
    for i, (x, y, r, c) in enumerate(bursts):
        burst(layer, x * big[0], y * big[1], r * big[1], c, 7 * i + 3)
    layer = layer.resize(base.size, Image.LANCZOS)
    im = light_up(base, layer, base.height / 60)
    bits = Image.new("RGB", big)
    confetti(bits, len(name), 46 if base.width > 900 else 26)
    return light_up(im, bits.resize(base.size, Image.LANCZOS), 1.2)


def without_edge(im):
    """A sticker without its white die-cut edge: near-white pixels are taken away inward from the outside, up to the drawn outline."""
    a = np.asarray(im.convert("RGBA")).astype(np.int16)
    alpha, lo, hi = a[..., 3], a[..., :3].min(-1), a[..., :3].max(-1)
    pale = (lo > 205) & (hi - lo < 30)
    out = alpha < 40
    for _ in range(14):                             # the edge is at most 12 px wide; hair and fur further in stay
        near = out.copy()
        near[1:] |= out[:-1]; near[:-1] |= out[1:]; near[:, 1:] |= out[:, :-1]; near[:, :-1] |= out[:, 1:]
        new = near & (pale | (alpha < 250)) & ~out
        if not new.any():
            break
        out |= new
    keep = Image.fromarray(((~out) * 255).astype(np.uint8)).filter(ImageFilter.GaussianBlur(.7))
    k = np.minimum(np.clip(np.asarray(keep, np.float32) * 1.25 - 40, 0, 255), alpha)
    r = a.copy()
    r[..., 3] = k
    return Image.fromarray(r.astype(np.uint8), "RGBA")


def sparkler(size, hold, seed):
    """A lit sparkler as a transparent picture, four times over."""
    w, h = size[0] * 4, size[1] * 4
    x, y, hx, hy = hold[0] * w, hold[1] * h, hold[2] * w, hold[3] * h
    stick, light = Image.new("RGBA", (w, h)), Image.new("RGBA", (w, h))
    ImageDraw.Draw(stick).line([(hx, hy), (x, y)], fill=(112, 84, 62, 255), width=max(6, h // 110))
    rnd = np.random.default_rng(seed)
    d = ImageDraw.Draw(light)
    R = h * .105
    for k in range(30):
        a, r = 2 * math.pi * (k + rnd.uniform(-.3, .3)) / 30, R * rnd.uniform(.45, 1.1)
        p0, p1 = (x + math.cos(a) * R * .12, y + math.sin(a) * R * .12), (x + math.cos(a) * r, y + math.sin(a) * r)
        d.line([p0, p1], fill=(242, 176, 70, 255), width=max(3, h // 260))
        if k % 3 == 0:
            s = R * .06
            d.ellipse([p1[0] - s, p1[1] - s, p1[0] + s, p1[1] + s], fill=(255, 205, 110, 255))
    s = R * .2
    d.ellipse([x - s, y - s, x + s, y + s], fill=(255, 247, 220, 255))
    glow = Image.new("RGBA", (w, h), (255, 200, 105, 0))
    g = Image.new("L", (w, h))
    ImageDraw.Draw(g).ellipse([x - R * .7, y - R * .7, x + R * .7, y + R * .7], fill=120)
    glow.putalpha(g.filter(ImageFilter.GaussianBlur(R * .35)))
    return stick.resize(size, Image.LANCZOS), Image.alpha_composite(glow, light).resize(size, Image.LANCZOS)


def figure(name, sticker, hold):
    im = Image.open(os.path.join(WEB, "stickers", sticker + ".webp")).convert("RGBA")
    if sticker not in NO_EDGE:
        im = without_edge(im)
    pad = round(im.height * .13)                    # room for the light and the confetti
    canvas = Image.new("RGBA", (im.width + pad * 2, im.height + (pad if hold and hold[1] < .1 else pad // 2)))
    at = (pad, canvas.height - im.height)
    if hold:
        h = [at[0] / canvas.width + hold[0] * im.width / canvas.width, at[1] / canvas.height + hold[1] * im.height / canvas.height,
             at[0] / canvas.width + hold[2] * im.width / canvas.width, at[1] / canvas.height + hold[3] * im.height / canvas.height]
        stick, light = sparkler(canvas.size, h, len(name))
        canvas = Image.alpha_composite(canvas, stick)
    front = Image.new("RGBA", canvas.size)
    front.alpha_composite(im, at)
    canvas = Image.alpha_composite(canvas, front)
    if hold:
        canvas = Image.alpha_composite(canvas, light)
    bits = Image.new("RGBA", (canvas.width * 4, canvas.height * 4))
    rnd, d = np.random.default_rng(len(name) * 5 + 1), ImageDraw.Draw(bits)
    for _ in range(18):                             # confetti beside her, never on her
        x, y, s, a = rnd.uniform(.02, .98) * bits.width, rnd.uniform(.03, .9) * bits.height, bits.height * rnd.uniform(.007, .013), rnd.uniform(0, 3.1)
        dx, dy = math.cos(a) * s, math.sin(a) * s
        d.polygon([(x - dx, y - dy), (x + dy * .5, y - dx * .5), (x + dx, y + dy), (x - dy * .5, y + dx * .5)],
                  fill=((224, 160, 62), (224, 160, 62), (70, 178, 164), (226, 96, 126))[rnd.integers(4)] + (255,))
    bits = bits.resize(canvas.size, Image.LANCZOS)
    canvas = Image.alpha_composite(bits, canvas)
    tall = 300 if name in ("lumi", "lux") else 260
    canvas = canvas.crop(canvas.getbbox())
    return canvas.resize((round(canvas.width * tall / canvas.height), tall), Image.LANCZOS)


def office():
    """The illustrated office at midnight: fireworks in its windows and a string of gold lights under the ceiling."""
    base = Image.open(os.path.join(WEB, "office", "room.webp")).convert("RGB")
    w, h = base.size
    layer = Image.new("RGB", (w * 2, h * 2))
    for i, (x, y, r, c) in enumerate([(.755, .12, .075, GOLD), (.835, .10, .085, ROSE), (.935, .13, .095, GOLD), (.885, .25, .05, MINT)]):
        burst(layer, x * w * 2, y * h * 2, r * h * 2, c, i + 20)
    im = light_up(base, layer.resize((w, h), Image.LANCZOS), 9)
    bulbs = Image.new("RGB", (w * 2, h * 2))
    d = ImageDraw.Draw(bulbs)
    swags = [(0, .25), (.25, .5), (.5, .75), (.75, 1)]
    for a, b in swags:
        pts = [(w * 2 * (a + (b - a) * t / 24), h * 2 * (.035 + .05 * (1 - (2 * t / 24 - 1) ** 2))) for t in range(25)]
        d.line(pts, fill=(70, 56, 40), width=3)
        for k, (x, y) in enumerate(pts[1::3]):
            d.ellipse([x - 6, y - 2, x + 6, y + 13], fill=GOLD if k % 3 else MINT)
    return light_up(im, bulbs.resize((w, h), Image.LANCZOS), 8, behind=False)


def save(im, folder, name, quality):
    path = os.path.join(OUT, folder, name + ".webp")
    os.makedirs(os.path.dirname(path), exist_ok=True)
    im.save(path, quality=quality, method=6)
    return os.path.getsize(path)


if __name__ == "__main__":
    total = 0
    for n, bursts in SCENES.items():
        im = scene(n, bursts)
        total += save(im, "scenes", n, QUALITY.get(n, 80))
        if n == "block-world-duo":
            total += save(im.resize((320, 180), Image.LANCZOS), "scenes", "block-world-duo-thumb", 82)
    total += save(office(), "scenes", "office-room", 76)
    for n, (sticker, hold) in FIGURES.items():
        total += save(figure(n, sticker, hold), "figures", n, 84)
    print("New Year art:", len(SCENES) + 2, "scenes,", len(FIGURES), "figures,", total // 1024, "KB")
