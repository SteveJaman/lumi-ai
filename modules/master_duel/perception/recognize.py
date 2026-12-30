"""
Turning a crop or its text into a value. Every function says "don't know" rather than guess.

Card art fingerprints are learned from the user's own screen and kept as numbers only (no picture) in
data/master_duel/fingerprints.json.
"""

from __future__ import annotations

import json
import os
import re
import unicodedata
from collections import Counter
from difflib import SequenceMatcher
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


class Fingerprints:
    """view -> labelled fingerprints. A view is one place on screen, so like is compared with like."""

    def __init__(self, path=DEFAULT_PATH):
        self.path = None if path is None else Path(path)
        self.views: dict = {}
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

    def forget(self, view: str = None) -> None:
        if view is None:
            self.views = {}
        else:
            self.views.pop(view, None)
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
