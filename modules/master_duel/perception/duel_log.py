"""
The open duel log panel, read on request: turns, phases, and each entry's heading and action words.

Only what the panel prints is reported. Its card pictures and zone icons are not read, so a "Draw" entry
names no card. A block's colour says whose it is: blue yours, red the opponent's.
"""

from __future__ import annotations

import re

from . import recognize

HEADING = 0.1       # share of the panel's width: headings start left of it (card names, "Draw")
ACTION = 0.25       # and the words of an action right of it, beside the card picture
UNDER = 0.1         # share of the panel's height an action may lie below its heading
EDGE = (0.01, 0.023)    # the strip of a block's colour, left of its text
TINT = 40           # how much bluer or redder than the other that strip must be


def _whose(image, top: float, height: float):
    """0 (yours), 1 (theirs) or None, from the colour beside a line."""
    from PIL import Image

    wide, high = image.size
    strip = image.crop((round(EDGE[0] * wide), max(0, round(top)), round(EDGE[1] * wide),
                        min(high, round(top + height) + 1)))
    red, _, blue = strip.convert("RGB").resize((1, 1), Image.Resampling.BOX).getpixel((0, 0))
    return 0 if blue - red > TINT else 1 if red - blue > TINT else None


def read(image, reader, names):
    """Entries from top to bottom, [] when no open log is seen, None when it could not be read.

    An entry is {"turn", "whose"}, {"phase"}, or {"title", "card" (id, or ""), "action", "whose"}."""
    rows = reader.lines(image)
    if rows is None:
        return None
    wide, high = image.size
    entries, open_log, head = [], False, None       # head: (entry an action may belong to, its top)
    for left, top, height, text in sorted(rows, key=lambda r: (r[1], r[0])):
        key = recognize.normalise(text)
        turn = re.fullmatch(r"turn([0-9]{1,3}|[li])", key)
        phase = re.fullmatch(r"(draw|standby|main[12li]|battle|end)phase", key)
        if turn:
            number = 1 if turn[1] in ("l", "i") else int(turn[1])
            entries.append({"turn": number, "whose": _whose(image, top, height)})
            open_log, head = True, None
        elif phase:
            entries.append({"phase": re.sub(r"^main[li]$", "main1", phase[1])})
            open_log, head = True, None
        elif re.fullmatch(r"(lp)?[0-9ob]*", key):     # the life points under a turn
            continue
        elif left < HEADING * wide and len(key) >= 3:
            match = names.match(text)
            entry = {"title": text, "card": match[0] if match else "", "action": "",
                     "whose": _whose(image, top, height)}
            entries.append(entry)
            open_log = open_log or bool(match) or key == "draw"
            head = (entry, top)
        elif left > ACTION * wide and head and top - head[1] <= UNDER * high:
            head[0]["action"] = f"{head[0]['action']} {text}".strip()
    return entries if open_log else []
