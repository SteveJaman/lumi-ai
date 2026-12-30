"""
Cards in a screenshot of the Master Duel deck editor, cropped by the user to their Main and Extra Deck.

A card is known only if its art was learned from their screen before (recognize.Fingerprints); the rest are
reported with their place. Card tiles are found as blocks standing out from the dark panel behind them.
Tried on made-up pictures only, never on a picture from the game.
"""

from __future__ import annotations

from statistics import median

from . import recognize

SHAPE = (0.60, 0.78)        # a card's width over its height (59 x 86 mm is 0.69)
MIN_WIDTH = 30              # pixels; art is not told apart below this
APART = 30                  # colour difference from the background, any channel
FILLED = 0.15               # share of a row or column that must stand out to belong to a card
MAX_TILES = 90


def _runs(flags) -> list:
    """(start, end) of each unbroken run of True."""
    out, start = [], None
    for i, on in enumerate([*flags, False]):
        if on and start is None:
            start = i
        elif not on and start is not None:
            out.append((start, i))
            start = None
    return out


def tiles(image) -> list:
    """Card boxes (left, top, right, bottom) with their (row, place), in reading order."""
    import numpy as np

    pixels = np.asarray(image.convert("RGB"), dtype=np.int16)
    dark = pixels[pixels.max(axis=2) < 90]
    if not len(dark):
        return []
    values, counts = np.unique(dark // 8, axis=0, return_counts=True)
    background = values[counts.argmax()] * 8 + 4
    stands = np.abs(pixels - background).max(axis=2) > APART
    boxes = []
    for top, bottom in _runs(stands.mean(axis=1) > 0.04):
        for left, right in _runs(stands[top:bottom].mean(axis=0) > FILLED):
            width, height = right - left, bottom - top
            if width >= MIN_WIDTH and SHAPE[0] <= width / height <= SHAPE[1]:
                boxes.append((left, top, right, bottom))
    if not boxes:
        return []
    usual = median(b[2] - b[0] for b in boxes)
    boxes = [b for b in boxes if abs(b[2] - b[0] - usual) <= 0.15 * usual]
    out, row, place, last = [], 0, 0, None
    for box in boxes:                   # already by row, then left to right
        if box[1] != last:
            row, place, last = row + 1, 0, box[1]
        place += 1
        out.append((box, row, place))
    return out


def read(image, prints) -> list:
    """[(card id or None, row, place)] for every card tile."""
    image = image.convert("RGB")
    found = tiles(image)
    if len(found) > MAX_TILES:
        raise ValueError("Too many cards in the picture. Crop it to your Main and Extra Deck only.")
    out = []
    for (left, top, right, bottom), row, place in found:
        width = right - left
        x, y, half = (left + right) / 2, (top + bottom) / 2, width * (0.5 + recognize.ART_PAD)
        match = prints.match_art(image.crop((round(x - half), round(y - half), round(x + half), round(y + half))))
        out.append((match[0] if match else None, row, place))
    return out
