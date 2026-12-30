"""
Where to look, as fractions (x, y, width, height) of the game's 16:9 picture, so any resolution works.

The defaults were measured on the Steam client at 1920x1080 on one duel field (29 December 2026). Other
fields and resolutions are unchecked. Measured values in data/master_duel/regions.json
({"name": [x, y, w, h]}) replace them one by one.

Zone regions are named "zone:player:slot", player 0 being the user. The two Extra Monster Zones are
"emz:x:slot", slot 0 on the left: their position doesn't say whose card it is, the lesson does.
"""

from __future__ import annotations

import json
from pathlib import Path

DEFAULT_PATH = Path(__file__).resolve().parents[3] / "data" / "master_duel" / "regions.json"
ASPECT = 16 / 9


def _measured(x, y, w, h) -> tuple:
    """Pixels in a 1280x720 picture, as fractions."""
    return x / 1280, y / 720, w / 1280, h / 720


# The far side of the field is drawn in perspective, so each zone has its own centre: (row y, slot x's).
_ZONES = {("monster", 0): (450, (405, 522, 634, 750, 870)), ("spell", 0): (567, (404, 520, 634, 751, 875)),
          ("monster", 1): (223, (855, 748, 640, 532, 420)), ("spell", 1): (123, (852, 747, 639, 534, 427))}
_ZONE_SIZE = {("monster", 0): (66, 84), ("spell", 0): (66, 84), ("monster", 1): (58, 64),
              # shorter: the ATK and DEF of the monster in front reach into the bottom of the zone
              ("spell", 1): (58, 50)}

_EMZ = (328, (527, 752))      # measured on one field, one monster in the left zone and the right one bare

DEFAULTS = {
    **{f"emz:x:{slot}": _measured(x - 33, _EMZ[0] - 42, 66, 84) for slot, x in enumerate(_EMZ[1])},
    "detail_name": _measured(24, 101, 214, 27),
    "detail_art": _measured(37, 175, 85, 85),
    "lp:0": _measured(146, 667, 110, 38),
    "lp:1": _measured(1064, 41, 110, 38),
    "phase": _measured(950, 316, 80, 22),
    "turn": _measured(950, 300, 80, 38),        # the phase button: its colour tells whose turn it is
    "duel_log": _measured(1048, 97, 204, 550),  # the log panel when open; read only on request
    **{f"{zone}:{player}:{slot}": _measured(x - w // 2, y - h // 2, w, h)
       for (zone, player), (y, centres) in _ZONES.items() for w, h in (_ZONE_SIZE[zone, player],)
       for slot, x in enumerate(centres)},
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
