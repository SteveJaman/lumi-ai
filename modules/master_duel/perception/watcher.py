"""
One look at the window at a time, reading only the regions that changed and then held still.

There is no thread or timer here: the caller decides when to call step(). Disabled (the default),
step() returns at once: no window search, no picture, no OCR process.
"""

from __future__ import annotations

import time
from dataclasses import dataclass, field
from typing import Optional

from . import duel_log, recognize, regions as layout
from .capture import WindowCapture
from .ocr import WindowsOcr

# How far a region may drift (recognize.apart) and still count as the same picture. The field behind the
# life points and zones is animated: 0.3 was measured there and up to 7.1 in an empty zone, while a card
# changes a zone by 60 or more.
TEXT_DRIFT = 1.0
ZONE_DRIFT = 8.0
ZONE_KINDS = ("monster", "spell", "emz")        # regions that hold a card
TRIES = 3                   # reads of one unchanged picture that gives no number
LP_WHITE = 190                # grey level above which a pixel is part of a digit
LP_RETRY = 10                 # looks before an unread life total is tried once more
LP_AGAIN = (220, 76)        # the size of the second reading of a life point box
LEARN_MIN = 0.95            # how sure the name must be before its art is remembered
# The bare field between your Spell & Trap Zones, as shares of the picture. A "chain?" window darkens
# all of it and hides your zones behind it.
GAPS = tuple((x / 1280, 540 / 720, 12 / 1280, 40 / 720) for x in (461, 567, 682, 794))
COVERED = 0.4               # covered: every gap under this share of the brightest it has been


@dataclass
class Observation:
    """Only what settled in this step. A value of None means "changed, but not recognised"."""
    board: bool = True                              # False: menu, animation or no duel, so nothing was read
    turn: Optional[int] = None                      # whose turn, by the colour of the phase button
    lp: dict = field(default_factory=dict)          # player -> int
    phase: Optional[str] = None
    inspected: Optional[tuple] = None               # (card_id, score) of the card in the detail panel
    zones: dict = field(default_factory=dict)       # region -> (card_id or "" for empty, score) or None
    untaught: set = field(default_factory=set)      # zones with nothing learned to compare against
    ms: dict = field(default_factory=dict)          # region -> time spent reading it


def _white(value: int) -> int:
    """Keeps the white of the digits, and nothing of what is behind them."""
    return 255 if value > LP_WHITE else 0


class Watcher:
    def __init__(self, cards: dict, *, enabled: bool = False, capture=None, ocr=None,
                 prints=None, regions=None):
        self.enabled = False
        self._cards = cards
        self._capture, self._ocr, self._prints, self._regions = capture, ocr, prints, regions
        self._seen: dict = {}       # region -> thumb in the previous frame
        self._done: dict = {}       # region -> thumb last read
        self._tries: dict = {}      # region -> reads in a row that gave no number
        self._retry: dict = {}      # life total given up on -> looks left before another try
        self._moved = 0             # looks in a row on which the card name had changed
        self._crops: dict = {}      # region -> the settled crop of the latest frame, memory only
        self._frame = None          # the latest frame, memory only
        self._unknown: set = set()  # zones last read as nothing known, read again when art is learned
        self.deck: frozenset = frozenset()  # your deck's card ids, preferred for your own zones
        self._turn: tuple = (None, None)    # whose turn: in the previous frame, and last settled
        self._lit = [0.0] * len(GAPS)       # the brightest each gap has been
        self._names = None
        self.cancelled = None
        if enabled:
            self.enable()

    def enable(self) -> None:
        if self.enabled:
            return
        self._capture = self._capture or WindowCapture(steam_only=True)
        self._ocr = self._ocr or WindowsOcr()
        self._prints = recognize.Fingerprints() if self._prints is None else self._prints
        self._regions = self._regions or layout.load()
        self._names = recognize.NameIndex(self._cards)
        self.enabled = True

    def disable(self) -> None:
        self.enabled = False
        if self._ocr is not None:
            self._ocr.close()
        self._seen, self._done, self._tries, self._crops = {}, {}, {}, {}
        self._retry, self._frame, self._unknown = {}, None, set()
        self._turn = (None, None)
        self._lit = [0.0] * len(GAPS)

    def step(self) -> Optional[Observation]:
        if not self.enabled:
            return None
        frame = self._capture.grab()
        if frame is None:
            self._seen, self._crops = {}, {}
            return None
        if not recognize.board_showing(layout.crop(frame, self._regions[f"lp:{p}"]) for p in (0, 1)):
            self._seen, self._crops = {}, {}
            return Observation(board=False)
        found = Observation()
        turn, (before, settled) = recognize.turn_of(layout.crop(frame, self._regions["turn"])), self._turn
        if turn is not None and turn == before:
            if turn != settled:
                self._done.pop("phase", None)       # the same phase of another turn is news
            found.turn = settled = turn
        self._turn = (turn, settled)
        self._crops, self._frame = {}, frame
        for name in list(self._retry):
            self._retry[name] -= 1
            if not self._retry[name]:   # a total that hasn't moved is otherwise never read again
                del self._retry[name]
                self._done.pop(name, None)
        covered = self._covered(frame)
        for name, box in self._regions.items():
            if name in ("turn", "duel_log") or (covered and name.startswith(("monster:0", "spell:0", "emz:"))):
                continue
            crop = layout.crop(frame, box)
            now, before = recognize.thumb(crop), self._seen.get(name)
            self._seen[name] = now
            if before is None:
                continue
            same = self._same(name, now, before)
            if name == "detail_name":       # a long card name scrolls, so it never holds still
                self._moved = 0 if same else self._moved + 1
                same = same or self._moved > 1
            # The phase button never holds still either. Only an exact phase, or a name that fits
            # one card, is believed anyway.
            if same or name == "phase":
                self._crops[name] = crop
        # Read after every still crop is in hand: the name may need the art beside it. Zones come last,
        # so art learned from the detail panel is used on them at once.
        for name, crop in sorted(self._crops.items(), key=lambda item: item[0].startswith(ZONE_KINDS)):
            if self.cancelled and self.cancelled():
                return None
            done = self._done.get(name)
            if done is not None and (self._seen[name] == done if name == "phase"
                                     else self._same(name, self._seen[name], done)):
                continue
            start = time.perf_counter()
            if self._read(name, crop, found):
                self._done[name] = self._seen[name]
                found.ms[name] = (time.perf_counter() - start) * 1000
        if self.cancelled and self.cancelled():
            return None
        return found

    def read_log(self) -> Optional[list]:
        """The open duel log (see duel_log.read), [] when none is seen, None when it couldn't be read."""
        frame = self._capture.grab() if self.enabled else None
        if frame is None:
            return None
        return duel_log.read(layout.crop(frame, self._regions["duel_log"]), self._ocr, self._names)

    def _covered(self, frame) -> bool:
        """Whether a window lies over your half of the field."""
        now = [sum(recognize.thumb(layout.crop(frame, box))) / (64 * 32) for box in GAPS]
        covered = all(light < COVERED * lit for light, lit in zip(now, self._lit))
        self._lit = [max(light, lit) for light, lit in zip(now, self._lit)]
        return covered

    @staticmethod
    def _same(name: str, one: bytes, other: bytes) -> bool:
        return recognize.apart(one, other) <= (ZONE_DRIFT if name.startswith(ZONE_KINDS)
                                               else TEXT_DRIFT)

    def _read(self, name: str, crop, found: Observation) -> bool:
        """False when the region could not be read, so it is tried again."""
        if name == "detail_art":
            return True             # only used for learning, and as a fallback for the name
        if name.startswith(ZONE_KINDS):
            match = self._prints.match(name, crop)
            if match is None and not recognize.is_flat(crop):
                match = self._prints.match_art(self._around(name), self.deck if ":0:" in name else frozenset(),
                                               owner=name.startswith("emz"))
            found.zones[name] = match
            self._unknown.discard(name)
            if match is None:
                self._unknown.add(name)
            if not self._prints.views.get(name):
                found.untaught.add(name)
            return True
        text = self._ocr.read(crop)
        if text is not None and name.startswith("lp:"):
            return self._read_lp(name, crop, text, found)
        if name == "detail_name":
            match = None if text is None else self._names.match(text)
            if match is None and "detail_art" in self._crops:
                match = self._prints.match("detail_art", self._crops["detail_art"])
            found.inspected = match
            # Only as a pair from one frame: a name just read, beside art that is still.
            art = self._crops.get("detail_art")
            if art is not None and match and match[1] >= LEARN_MIN:
                self._prints.learn("detail_art", art, match[0])
                self._learn_art(art, match[0])
        elif text is None:
            return False
        else:
            found.phase = recognize.read_phase(text)
        return text is not None

    def _read_lp(self, name: str, crop, text: str, found: Observation) -> bool:
        """5100 was read as 6100 and as 0 from the real game, so a number counts only when a second
        reading at another size agrees, and 0 never does (the duel is over by then)."""
        value = recognize.read_lp(text)
        if value:
            # The second reading is of the digits alone too: on one field the 00 of 8000 kept coming
            # out as "m" until the background was taken away.
            again = crop.convert("L").resize(LP_AGAIN)
            if not any(recognize.read_lp(self._ocr.read(look) or "") == value
                       for look in (again, again.point(_white))):
                value = None
        if not value:               # half drawn or misread: look again, but not for ever
            self._tries[name] = self._tries.get(name, 0) + 1
            if self._tries[name] < TRIES:
                return False
        found.lp[int(name.split(":")[1])] = value or None
        if value:
            self._tries.pop(name, None)
            self._retry.pop(name, None)
        else:                       # one look each time from here on
            self._tries[name], self._retry[name] = TRIES - 1, LP_RETRY
        return True

    def _around(self, name: str):
        """A zone with room round it, where its card's art is looked for."""
        x, y, w, h = self._regions[name]
        pad = recognize.ART_PAD * w
        return layout.crop(self._frame, (x - pad, y - pad * layout.ASPECT, w * (1 + 2 * recognize.ART_PAD),
                                         h + 2 * pad * layout.ASPECT))

    def _learn_art(self, art, card_id: str, upright: bool = True) -> None:
        before = len(self._prints.views.get(recognize.ART, ()))
        self._prints.learn_art(art, card_id, upright)
        if len(self._prints.views.get(recognize.ART, ())) != before:
            for name in self._unknown:      # what was unknown may be this card
                self._done.pop(name, None)

    def again(self) -> None:
        """Read everything once more, changed or not."""
        self._done, self._tries, self._retry = {}, {}, {}

    def still(self) -> set:
        """The regions that held still in the latest look, so can be taught."""
        return set(self._crops)

    def unteach(self, region: str) -> None:
        """Forget what was taught for a zone."""
        self._prints.forget(region)
        self._done.pop(region, None)

    def teach(self, region: str, card_id: str = recognize.EMPTY) -> bool:
        """The user says what a zone shows now (nothing given: it is empty)."""
        crop = self._crops.get(region)
        if not self.enabled or crop is None or region not in self._regions:
            return False
        if card_id != recognize.EMPTY and card_id.removesuffix(recognize.THEIRS) not in self._cards:
            return False
        learned = self._prints.learn(region, crop, card_id)
        if learned:
            self._done.pop(region, None)
            if card_id != recognize.EMPTY:
                # The middle of the card, inside its art however the card is turned.
                around = self._around(region)
                unit = around.width / (1 + 2 * recognize.ART_PAD)
                x, y, half = around.width / 2 + 0.05 * unit, around.height / 2 - 0.07 * unit, 0.39 * unit
                self._learn_art(around.crop((round(x - half), round(y - half),
                                             round(x + half), round(y + half))), card_id, upright=False)
        return learned
