"""
Turning a crop or its text into a value. Every function says "don't know" rather than guess.

Card art fingerprints are learned from the user's own screen and kept as numbers only (no picture) in
data/master_duel/fingerprints.json.
"""

from __future__ import annotations

import json
import math
import os
import re
import unicodedata
from collections import Counter
from difflib import SequenceMatcher
from operator import mul
from pathlib import Path

DEFAULT_PATH = Path(__file__).resolve().parents[3] / "data" / "master_duel" / "fingerprints.json"

NAME_MIN = 0.88             # similarity a card name needs
NAME_MARGIN = 0.04          # and its lead over the next card
BITS_MAX = 24               # of 256 hash bits that may differ
COLOUR_MAX = 16             # mean difference per colour value, 0-255
BITS_MARGIN = 16            # another card this much further away is too close to call
EMPTY_COLOUR_MAX = 10       # an empty zone is told by its colours: the field shimmers, so its bits never hold
EMPTY_SHAPE_MAX = 14    # an empty zone under a tint: measured up to 12, a card never under 22
TINT_MAX = 70           # the glow moved a zone by up to 66 grey levels
EMPTY = ""                  # the fingerprint label of a zone with no card in it
THEIRS = "@theirs"          # ends the label of the opponent's card in an Extra Monster Zone
ART = "art"                 # the view that holds card art, matched in every zone
ART_GRID = 8                # art is kept as this many colours a side
ART_FLAT = 8                # colour spread under which a window is not art
ART_PAD = 0.3               # a zone is searched with this share of its width added on each side
ART_SIZES = (0.60, 0.68, 0.77, 0.86, 0.96)  # art side as a share of the zone's width
ART_SHIFT = (-0.18, -0.09, 0.0, 0.09, 0.18)     # where its middle may be, in zone widths off the middle
ART_TRIED = 6               # cards looked at closely after the rough pass
ART_MIN = 0.78              # likeness (correlation, at most 1) a card needs
ART_MARGIN = 0.08           # and its lead over the next card
ART_SAME = 0.97             # this alike is a lesson already held

PHASE_TEXT = {"draw": ("dp", "drawphase"), "standby": ("sp", "standbyphase"),
              "main1": ("m1", "main1", "mainphase1"), "battle": ("bp", "battlephase"),
              "main2": ("m2", "main2", "mainphase2"), "end": ("ep", "endphase")}
_PHASES = {text: phase for phase, texts in PHASE_TEXT.items() for text in texts}


def normalise(text: str) -> str:
    return "".join(c for c in unicodedata.normalize("NFKC", text).casefold() if c.isalnum())


def thumb(image) -> bytes:
    """A small grey copy, to tell whether a region changed; not to identify anything."""
    from PIL import Image

    return image.convert("L").resize((64, 32), Image.Resampling.BOX).tobytes()


def board_showing(lp_boxes) -> bool:
    """Whether the duel field is in plain view, told from the pictures of both life point boxes. They are
    dark, faded or gone behind menus, full-screen animations and the end of a duel, when zones can look
    empty without being so."""
    from PIL import Image

    for image in lp_boxes:
        pixels = list(image.convert("RGB").resize((55, 19), Image.Resampling.BOX).getdata())
        if (sum(min(p) > 190 for p in pixels) < 0.12 * len(pixels)
                or sum(max(p) < 70 for p in pixels) > 0.3 * len(pixels)):
            return False
    return True


def turn_of(button):
    """0 (yours) or 1 (theirs) from the colour of the phase button, None when it is neither."""
    from PIL import Image

    red, _, blue = button.convert("RGB").resize((1, 1), Image.Resampling.BOX).getpixel((0, 0))
    return 0 if red - blue < 5 else 1 if red - blue > 50 else None


def apart(one: bytes, other: bytes) -> float:
    """Mean difference of two thumbs, 0-255."""
    return sum(abs(a - b) for a, b in zip(one, other)) / len(one)


def tinted(one: bytes, other: bytes):
    """(mean difference once an even tint is taken out, strength of that tint) of two RGB thumbs.
    The game lays a blue glow over your empty zones on your turn and takes it away on theirs."""
    count = len(one) // 3
    shift = [(sum(one[c::3]) - sum(other[c::3])) / count for c in range(3)]
    left = sum(abs(a - b - shift[i % 3]) for i, (a, b) in enumerate(zip(one, other))) / len(one)
    return left, max(abs(s) for s in shift)


def read_lp(text: str):
    """Life points, only when the whole text is a number."""
    text = re.sub(r"[\s,.]", "", text)
    # In the game's digits OCR takes 0 for O and 8 for B.
    text = re.sub(r"^LP", "", text, flags=re.IGNORECASE).translate(str.maketrans("OoB", "008"))
    return int(text) if re.fullmatch(r"[0-9]{1,5}", text) else None


def read_phase(text: str):
    # The game's 1 is often read as l or i.
    return _PHASES.get(re.sub(r"^(m|main|mainphase)[li]$", r"\g<1>1", normalise(text)))


def _grams(text: str) -> set:
    padded = f"  {text} "
    return {padded[i:i + 3] for i in range(len(padded) - 2)}


class NameIndex:
    def __init__(self, cards: dict):
        """cards is card_id -> definition, as KnowledgeDB.cards() returns."""
        self.names: dict = {}       # normalised name -> ids
        self.grams: dict = {}       # trigram -> normalised names
        for card_id, card in cards.items():
            name = normalise(card.get("name", ""))
            if name:
                self.names.setdefault(name, []).append(card_id)
                for gram in _grams(name):
                    self.grams.setdefault(gram, set()).add(name)

    def match(self, text: str):
        """(card_id, score 0..1), or None when no card or more than one card fits."""
        wanted = normalise(text)
        if not wanted:
            return None
        if wanted in self.names:
            ids = self.names[wanted]
            return (ids[0], 1.0) if len(ids) == 1 else None
        shared = Counter(name for gram in _grams(wanted) for name in self.grams.get(gram, ()))
        scored = sorted(((SequenceMatcher(None, wanted, name, autojunk=False).ratio(), name)
                         for name, _ in shared.most_common(40)), reverse=True)
        if not scored or scored[0][0] < NAME_MIN:
            return None
        score, name = scored[0]
        if len(scored) > 1 and score - scored[1][0] < NAME_MARGIN or len(self.names[name]) != 1:
            return None
        return self.names[name][0], score


def fingerprint(image) -> tuple:
    """(256-bit difference hash, 4x4 colour grid)."""
    from PIL import Image

    grey = image.convert("L").resize((17, 16), Image.Resampling.BOX).tobytes()
    bits = 0
    for row in range(16):
        for col in range(16):
            bits = bits << 1 | (grey[row * 17 + col] > grey[row * 17 + col + 1])
    return bits, image.convert("RGB").resize((4, 4), Image.Resampling.BOX).tobytes()


def is_flat(image) -> bool:
    """Nearly one shade: a blank panel, not art."""
    from PIL import ImageStat

    return ImageStat.Stat(image.convert("L")).stddev[0] < 6


def _vector(image, grid: int, box=None):
    """The picture's colour grid with each colour's mean taken out and unit length, so a tint or a change of
    brightness makes no difference. None when it is nearly one shade."""
    from PIL import Image

    data = image.resize((grid, grid), Image.Resampling.BOX, box=box).tobytes()
    values = []
    for channel in range(3):
        part = data[channel::3]
        mean = sum(part) / len(part)
        values.extend(v - mean for v in part)
    length = math.sqrt(sum(v * v for v in values))
    return None if length < ART_FLAT * math.sqrt(len(values)) else [v / length for v in values]


def _turned(data: bytes, turn: int) -> bytes:
    """The stored ART_GRID colour grid turned counterclockwise by turn * 90 degrees."""
    from PIL import Image

    image = Image.frombytes("RGB", (ART_GRID, ART_GRID), data)
    return image.rotate(90 * turn).tobytes()


def _score(one, other) -> float:
    return sum(map(mul, one, other))


def is_card_back(image) -> bool:
    """A face-down card: a dark middle in orange-brown swirls. Never learned as any card's art."""
    from PIL import Image

    pixels = list(image.convert("RGB").resize((8, 8), Image.Resampling.BOX).getdata())
    middle = [pixels[y * 8 + x] for y in (3, 4) for x in (3, 4)]
    brown = sum(r > g > b and r - b > 30 for r, g, b in pixels)
    return sum(map(sum, middle)) / 12 < 70 and brown > 0.6 * len(pixels)


class Fingerprints:
    """view -> labelled fingerprints. A view is one place on screen, so like is compared with like.

    The view ART is different: a card's artwork, looked for at any place, size and quarter turn in any
    zone. Its "bits" say whether the art is known to be upright (1, from the detail panel) or not (0)."""

    def __init__(self, path=DEFAULT_PATH):
        self.path = None if path is None else Path(path)
        self.views: dict = {}
        self._art = None            # (rows, their vectors), worked out when first needed
        if self.path and self.path.is_file():
            data = json.loads(self.path.read_text(encoding="utf-8"))
            self.views = {view: [(label, int(bits, 16), bytes.fromhex(colour))
                                 for label, bits, colour in rows] for view, rows in data.items()}

    def _near(self, view: str, image) -> list:
        """(bits apart, label) of every stored print that resembles the image, closest first."""
        bits, colour = fingerprint(image)
        near = []
        for label, other, other_colour in self.views.get(view, ()):
            shade = apart(colour, other_colour)
            distance = round(shade) if label == EMPTY else bin(bits ^ other).count("1")
            limit = EMPTY_COLOUR_MAX if label == EMPTY else COLOUR_MAX
            if label == EMPTY and shade > limit:
                left, shift = tinted(colour, other_colour)
                if left <= EMPTY_SHAPE_MAX and shift <= TINT_MAX:
                    distance, shade = round(left), 0
            if distance <= BITS_MAX + BITS_MARGIN and shade <= limit:
                near.append((distance, label))
        return sorted(near)

    def match(self, view: str, image):
        """(card_id or EMPTY, score 0..1), or None."""
        near = self._near(view, image)
        if not near or near[0][0] > BITS_MAX:
            return None
        distance, label = near[0]
        if any(other != label and d - distance < BITS_MARGIN for d, other in near):
            return None
        return label, 1 - distance / 256

    def learn(self, view: str, image, label: str) -> bool:
        """Remember what this looks like. False when it can't tell the label from another one."""
        if label != EMPTY and is_flat(image):
            return False
        near = self._near(view, image)
        if any(other != label and d <= BITS_MARGIN for d, other in near):
            return False
        if near and near[0] == (0, label):
            return True
        bits, colour = fingerprint(image)
        self.views.setdefault(view, []).append((label, bits, colour))
        self.save()
        return True

    def _library(self) -> list:
        """(label, upright, turn, rough vector, close vector) of all art in each quarter turn."""
        rows = self.views.get(ART, [])
        if self._art is None or self._art[0] != len(rows):
            from PIL import Image

            out = []
            for label, upright, data in rows:
                for turn in range(4):
                    image = Image.frombytes("RGB", (ART_GRID, ART_GRID), _turned(data, turn))
                    rough, close = _vector(image, ART_GRID // 2), _vector(image, ART_GRID)
                    if rough and close:
                        out.append((label, upright, turn, rough, close))
            self._art = len(rows), out
        return self._art[1]

    def match_art(self, image, preferred=frozenset(), owner: bool = False):
        """(card_id, score) of the one learned art found in a picture of a zone with ART_PAD around it,
        or None. A preferred card (your deck) needs less lead over other cards. owner: whose card it is
        matters (an Extra Monster Zone), so only upright art the right way up or upside down counts."""
        library = self._library()
        if not library:
            return None
        image = image.convert("RGB")
        unit = image.width / (1 + 2 * ART_PAD)
        middle = image.width / 2, image.height / 2

        def window(size, dx, dy):
            x, y, half = middle[0] + dx * unit, middle[1] + dy * unit, size * unit / 2
            box = (x - half, y - half, x + half, y + half)
            inside = box[0] >= 0 and box[1] >= 0 and box[2] <= image.width and box[3] <= image.height
            return box if inside else None

        rough: dict = {}        # label -> (score, row, size, dx, dy)
        for size in ART_SIZES:
            for dx in ART_SHIFT:
                for dy in ART_SHIFT:
                    box = window(size, dx, dy)
                    seen = box and _vector(image, ART_GRID // 2, box)
                    if not seen:
                        continue
                    for row in library:
                        score = _score(seen, row[3])
                        if score > rough.get(row[0], (-2,))[0]:
                            rough[row[0]] = score, row, size, dx, dy
        scored = []
        for _, row, size, dx, dy in sorted(rough.values(), key=lambda r: r[0], reverse=True)[:ART_TRIED]:
            label = row[0]
            turns = [r for r in library if r[0] == label]
            best = (-2.0, row, size, dx, dy)
            for step in (0.045, 0.022, 0.011):
                _, _, size, dx, dy = best
                for bigger in (1 - step, 1, 1 + step):
                    for x in (dx - step, dx, dx + step):
                        for y in (dy - step, dy, dy + step):
                            box = window(size * bigger, x, y)
                            seen = box and _vector(image, ART_GRID, box)
                            if not seen:
                                continue
                            for turned in turns:
                                score = _score(seen, turned[4])
                                if score > best[0]:
                                    best = score, turned, size * bigger, x, y
            scored.append((best[0], label, best[1]))
        if not scored:
            return None
        score, label, row = max(scored, key=lambda s: s[0])
        if score < ART_MIN:
            return None
        for other_score, other, _ in scored:
            margin = ART_MARGIN / 2 if label in preferred and other not in preferred else ART_MARGIN
            if other != label and score - other_score < margin:
                return None
        if owner:
            _, upright, turn, _, _ = row
            if not upright or turn % 2:
                return None
            label += THEIRS if turn == 2 else ""
        return label, score

    def learn_art(self, image, label: str, upright: bool = True) -> bool:
        """Remember a card's art. False when it is blank, a card back or too like another card's."""
        label = label.removesuffix(THEIRS)
        if label == EMPTY or is_flat(image) or is_card_back(image):
            return False
        small = image.convert("RGB")
        seen = _vector(small, ART_GRID)
        if seen is None:
            return False
        held = [(_score(seen, row[4]), row[0], row[1]) for row in self._library()]
        if any(other != label and score >= ART_MIN for score, other, _ in held):
            return False
        if any(other == label and score >= ART_SAME and known >= upright for score, other, known in held):
            return True
        from PIL import Image

        data = small.resize((ART_GRID, ART_GRID), Image.Resampling.BOX).tobytes()
        self.views.setdefault(ART, []).append((label, int(upright), data))
        self.save()
        return True

    def forget(self, view: str = None) -> None:
        if view is None:
            self.views = {}
        else:
            # What was learned from this zone goes too, or it would be recognised again at once.
            taught = {row[0].removesuffix(THEIRS) for row in self.views.pop(view, ())}
            if ART in self.views:
                self.views[ART] = [r for r in self.views[ART] if r[1] or r[0] not in taught]
        self._art = None
        self.save()

    def save(self) -> None:
        if not self.path:
            return
        self.path.parent.mkdir(parents=True, exist_ok=True)
        data = {view: [[label, f"{bits:064x}", colour.hex()] for label, bits, colour in rows]
                for view, rows in self.views.items()}
        temporary = self.path.with_suffix(".tmp")
        temporary.write_text(json.dumps(data), encoding="utf-8")
        os.replace(temporary, self.path)
