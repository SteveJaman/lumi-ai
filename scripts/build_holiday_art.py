"""Home's holiday banner for the web app: python scripts/build_holiday_art.py path/to/holiday-duo.png

Writes web/art/holiday-duo.webp (1800 px wide, like hero-duo.webp). The dates it is offered on and the button that
goes back to the usual art are in web/shell_revamp.js."""
import os
import sys

from PIL import Image

OUT = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "web", "art", "holiday-duo.webp")

if __name__ == "__main__":
    im = Image.open(sys.argv[1]).convert("RGB")
    im.resize((1800, round(im.height * 1800 / im.width)), Image.LANCZOS).save(OUT, quality=84, method=6)
    print(OUT, os.path.getsize(OUT) // 1024, "KB")
