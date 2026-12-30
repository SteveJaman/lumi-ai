"""
One look at the window at a time, reading only the regions that changed and then held still.

There is no thread or timer here: the caller decides when to call step(). Disabled (the default),
step() returns at once: no window search, no picture, no OCR process.
"""

from __future__ import annotations

import time
from dataclasses import dataclass, field
from typing import Optional

from . import recognize, regions as layout
from .capture import WindowCapture
from .ocr import WindowsOcr

# How far a region may drift (recognize.apart) and still count as the same picture. The field behind the
# life points and zones is animated: 0.3 was measured there and up to 7.1 in an empty zone, while a card
# changes a zone by 60 or more.
TEXT_DRIFT = 1.0
ZONE_DRIFT = 8.0
TRIES = 3                   # reads of one unchanged picture that gives no number
LP_AGAIN = (220, 76)        # the size of the second reading of a life point box
LEARN_MIN = 0.95            # how sure the name must be before its art is remembered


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


class Watcher:
    def __init__(self, cards: dict, *, enabled: bool = False, capture=None, ocr=None,
                 prints=None, regions=None):
        self.enabled = False
        self._cards = cards
        self._capture, self._ocr, self._prints, self._regions = capture, ocr, prints, regions
        self._seen: dict = {}       # region -> thumb in the previous frame
        self._done: dict = {}       # region -> thumb last read
        self._tries: dict = {}      # region -> reads in a row that gave no number
        self._crops: dict = {}      # region -> the settled crop of the latest frame, memory only
        self._turn: tuple = (None, None)    # whose turn: in the previous frame, and last settled
        self._names = None
        if enabled:
            self.enable()

    def enable(self) -> None:
        if self.enabled:
            return
        self._capture = self._capture or WindowCapture()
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
        self._turn = (None, None)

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
        self._crops = {}
        for name, box in self._regions.items():
            if name == "turn":
                continue
            crop = layout.crop(frame, box)
            now, before = recognize.thumb(crop), self._seen.get(name)
            self._seen[name] = now
            # The phase button never holds still, and only an exact phase name is believed anyway.
            if before is not None and (name == "phase" or self._same(name, now, before)):
                self._crops[name] = crop
        # Read after every still crop is in hand: the name may need the art beside it.
        for name, crop in self._crops.items():
            done = self._done.get(name)
            if done is not None and (self._seen[name] == done if name == "phase"
                                     else self._same(name, self._seen[name], done)):
                continue
            start = time.perf_counter()
            if self._read(name, crop, found):
                self._done[name] = self._seen[name]
                found.ms[name] = (time.perf_counter() - start) * 1000
        self._learn_inspected(found)
        return found

    @staticmethod
    def _same(name: str, one: bytes, other: bytes) -> bool:
        return recognize.apart(one, other) <= (ZONE_DRIFT if name.startswith(("monster", "spell"))
                                               else TEXT_DRIFT)

    def _read(self, name: str, crop, found: Observation) -> bool:
        """False when the region could not be read, so it is tried again."""
        if name == "detail_art":
            return True             # only used for learning, and as a fallback for the name
        if name.startswith(("monster", "spell")):
            found.zones[name] = self._prints.match(name, crop)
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
        elif text is None:
            return False
        else:
            found.phase = recognize.read_phase(text)
        return text is not None

    def _read_lp(self, name: str, crop, text: str, found: Observation) -> bool:
        """5100 was read as 6100 and as 0 from the real game, so a number counts only when a second
        reading at another size agrees, and 0 never does (the duel is over by then)."""
        value = recognize.read_lp(text)
        if value and recognize.read_lp(self._ocr.read(crop.convert("L").resize(LP_AGAIN)) or "") != value:
            value = None
        if not value:               # half drawn or misread: look again, but not for ever
            self._tries[name] = self._tries.get(name, 0) + 1
            if self._tries[name] < TRIES:
                return False
        found.lp[int(name.split(":")[1])] = value or None
        self._tries.pop(name, None)
        return True

    def _learn_inspected(self, found: Observation) -> None:
        # Only as a pair from one frame: a name just read, beside art that is still.
        art = self._crops.get("detail_art")
        if ("detail_name" in found.ms and art is not None and found.inspected
                and found.inspected[1] >= LEARN_MIN):
            self._prints.learn("detail_art", art, found.inspected[0])

    def again(self) -> None:
        """Read everything once more, changed or not."""
        self._done, self._tries = {}, {}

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
        if card_id != recognize.EMPTY and card_id not in self._cards:
            return False
        learned = self._prints.learn(region, crop, card_id)
        if learned:
            self._done.pop(region, None)
        return learned
