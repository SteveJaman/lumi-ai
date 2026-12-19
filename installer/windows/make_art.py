"""
Make the Setup wizard's pictures from Lumi's art (run again after changing her picture):

    python installer/windows/make_art.py

    wizard.bmp, wizard@2x.bmp   the tall picture on the welcome and finish pages (164x314)
    small.bmp, small@2x.bmp     the picture in the top corner of the other pages (55x55)
    lumi.ico                    the Setup, Start menu and uninstaller icon
"""

import os

from PIL import Image, ImageDraw, ImageFilter

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(os.path.dirname(HERE))
ART = os.path.join(ROOT, "web", "Lumi.png")
ICON = os.path.join(ROOT, "island", "src-tauri", "icons", "icon.png")      # Lumi's portrait icon
NIGHT, DEEP, MINT, ICE, PINK = (6, 9, 19), (11, 17, 34), (92, 242, 210), (185, 241, 250), (255, 113, 196)


def circle(img, size):
    img = img.convert("RGBA").resize((size, size), Image.LANCZOS)
    mask = Image.new("L", (size, size), 0)
    ImageDraw.Draw(mask).ellipse((0, 0, size - 1, size - 1), fill=255)
    img.putalpha(mask)
    return img


def wizard(scale):
    w, h = 164 * scale, 314 * scale
    bg = Image.new("RGB", (w, h), NIGHT)
    d = ImageDraw.Draw(bg)
    for y in range(h):                                   # night-blue gradient
        t = y / h
        d.line([(0, y), (w, y)], fill=tuple(int(NIGHT[i] + (DEEP[i] - NIGHT[i]) * t) for i in range(3)))
    glow = Image.new("RGBA", (w, h), (0, 0, 0, 0))
    gd = ImageDraw.Draw(glow)
    r = int(w * 0.62)
    cx, cy = w // 2, int(h * 0.40)
    gd.ellipse((cx - r, cy - r, cx + r, cy + r), fill=MINT + (90,))
    gd.ellipse((cx - r // 2, cy + r // 3, cx + r, cy + r + r // 2), fill=PINK + (40,))
    glow = glow.filter(ImageFilter.GaussianBlur(22 * scale))
    bg = Image.alpha_composite(bg.convert("RGBA"), glow)
    size = int(w * 0.84)
    face = circle(Image.open(ART), size)
    ring = Image.new("RGBA", (size + 8 * scale, size + 8 * scale), (0, 0, 0, 0))
    ImageDraw.Draw(ring).ellipse((0, 0, ring.width - 1, ring.height - 1), fill=ICE + (230,))
    bg.alpha_composite(ring, (cx - ring.width // 2, cy - ring.height // 2))
    bg.alpha_composite(face, (cx - size // 2, cy - size // 2))
    return bg.convert("RGB")


def small(scale):
    s = 55 * scale
    bg = Image.new("RGBA", (s, s), (255, 255, 255, 255))
    face = circle(Image.open(ART), s - 4 * scale)
    bg.alpha_composite(face, (2 * scale, 2 * scale))
    return bg.convert("RGB")


def main():
    wizard(1).save(os.path.join(HERE, "wizard.bmp"))
    wizard(2).save(os.path.join(HERE, "wizard@2x.bmp"))
    small(1).save(os.path.join(HERE, "small.bmp"))
    small(2).save(os.path.join(HERE, "small@2x.bmp"))
    Image.open(ICON).convert("RGBA").save(os.path.join(HERE, "lumi.ico"),
                                         sizes=[(16, 16), (24, 24), (32, 32), (48, 48), (64, 64), (128, 128), (256, 256)])
    print("wrote the wizard pictures and lumi.ico into", HERE)


if __name__ == "__main__":
    main()
