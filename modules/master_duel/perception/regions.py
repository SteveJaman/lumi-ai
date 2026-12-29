"""
Where to look, as fractions (x, y, width, height) of the game's 16:9 picture, so any resolution works.

THE DEFAULTS ARE ESTIMATES that were never checked against the real game. Put measured values in
data/master_duel/regions.json ({"name": [x, y, w, h]}) to replace them one by one.

Zone regions are named "zone:player:slot", player 0 being the user. The Extra Monster Zones are left
out: their position doesn't say whose card it is.
"""

from __future__ import annotations

import json
from pathlib import Path

DEFAULT_PATH = Path(__file__).resolve().parents[3] / "data" / "master_duel" / "regions.json"
ASPECT = 16 / 9

DEFAULTS = {
    "detail_name": (0.015, 0.120, 0.215, 0.045),
    "detail_art": (0.030, 0.185, 0.090, 0.210),
    "lp:0": (0.085, 0.900, 0.090, 0.055),
    "lp:1": (0.825, 0.045, 0.090, 0.055),
    "phase": (0.775, 0.455, 0.070, 0.060),
    **{f"{zone}:{player}:{slot}": (0.325 + 0.0725 * (slot if player == 0 else 4 - slot), y, 0.060, 0.105)
       for zone, rows in (("monster", (0.545, 0.300)), ("spell", (0.680, 0.165)))
       for player, y in enumerate(rows) for slot in range(5)},
}


def load(path=DEFAULT_PATH) -> dict:
    regions = dict(DEFAULTS)
    if Path(path).is_file():
        for name, box in json.loads(Path(path).read_text(encoding="utf-8")).items():
            x, y, w, h = box
            if name not in regions or not (0 <= x < x + w <= 1 and 0 <= y < y + h <= 1):
                raise ValueError(f"bad region {name!r}: {box}")
            regions[name] = (x, y, w, h)
    return regions


def picture(width: int, height: int) -> tuple:
    """The 16:9 area centred in the window: (left, top, width, height)."""
    if width / height > ASPECT:
        inner = round(height * ASPECT)
        return (width - inner) // 2, 0, inner, height
    inner = round(width / ASPECT)
    return 0, (height - inner) // 2, width, inner


def crop(image, box):
    left, top, width, height = picture(*image.size)
    x, y, w, h = box
    return image.crop((left + round(x * width), top + round(y * height),
                       left + round((x + w) * width), top + round((y + h) * height)))
