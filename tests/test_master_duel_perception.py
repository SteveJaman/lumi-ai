"""Future Sight perception. Every picture is drawn here and every card is made up."""

import random
import sys
import time

import pytest
from PIL import Image, ImageDraw, ImageFont

from modules.master_duel.perception import duel_log, ocr, recognize, regions
from modules.master_duel.perception.capture import WindowCapture
from modules.master_duel.perception.reconcile import Reconciler
from modules.master_duel.perception.watcher import LP_AGAIN, Observation, Watcher
from modules.master_duel.perception import watcher as W
from modules.master_duel.state import GameState

windows = pytest.mark.skipif(sys.platform != "win32", reason="Windows only")

CARDS = {i: {"id": i, "name": n} for i, n in [
    ("fox", "Lantern Fox of the Hollow"), ("owl", "Lantern Owl of the Hollow"),
    ("king", "Clockwork Harbor King"), ("twin_a", "Same Name"), ("twin_b", "Same Name")]}


def art(seed, size=(200, 200)):
    rng = random.Random(seed)
    small = Image.frombytes("RGB", (8, 8), bytes(rng.randrange(256) for _ in range(192)))
    return small.resize(size, Image.Resampling.BILINEAR)


def words(text, size=(400, 60)):
    image = Image.new("RGB", size, (20, 20, 30))
    font = ImageFont.load_default(size=36)
    ImageDraw.Draw(image).text((12, 8), text, font=font, fill=(240, 240, 240))
    return image


def paste(frame, name, image, boxes=regions.DEFAULTS):
    left, top, width, height = regions.picture(*frame.size)
    x, y, w, h = boxes[name]
    at = (left + round(x * width), top + round(y * height))
    frame.paste(image.resize((round((x + w) * width) - round(x * width),
                              round((y + h) * height) - round(y * height))), at)


def lp_box(text="8000"):
    """Bright digits on a middling background, as a life point box looks while the field is in plain view."""
    image = Image.new("RGB", (110, 38), (90, 90, 110))
    ImageDraw.Draw(image).text((6, 0), text, font=ImageFont.load_default(size=34), fill=(245, 245, 245),
                              stroke_width=1, stroke_fill=(245, 245, 245))
    return image


class Screen:
    def __init__(self, size=(1280, 720)):
        self.frame, self.grabs = Image.new("RGB", size, (10, 40, 20)), 0
        self.show_lp()

    def show_lp(self):
        for player in (0, 1):
            paste(self.frame, f"lp:{player}", lp_box())

    def grab(self):
        self.grabs += 1
        return self.frame.copy()


class FakeOcr:
    """Answers by what the crop looks like."""
    def __init__(self):
        self.texts, self.reads, self.closed, self.broken = {}, 0, False, False

    def show(self, screen, name, text, seed=0, again=None):
        life = name.startswith("lp:")
        paste(screen.frame, name, lp_box(text) if life else art(seed, (120, 40)))
        crop = regions.crop(screen.frame, regions.DEFAULTS[name])
        self.texts[recognize.thumb(crop)] = text
        if life:                                                    # the second reading
            self.texts[recognize.thumb(crop.convert("L").resize(LP_AGAIN))] = text if again is None else again

    def read(self, image):
        self.reads += 1
        return None if self.broken else self.texts.get(recognize.thumb(image), "")

    def close(self):
        self.closed = True


def watcher(screen, reader, **extra):
    extra.setdefault("prints", recognize.Fingerprints(None))
    return Watcher(CARDS, enabled=True, capture=screen, ocr=reader, regions=dict(regions.DEFAULTS),
                   **extra)


def _box(frame, share):
    x, y, w, h = share
    wide, high = frame.size
    return (round(x * wide), round(y * high), round((x + w) * wide), round((y + h) * high))


def settle(w):
    w.step()
    return w.step()


# ── regions ──

@pytest.mark.parametrize("size", [(1280, 720), (1920, 1080), (2560, 1080), (1280, 1024)])
def test_regions_follow_the_resolution(size):
    screen = Screen(size)
    paste(screen.frame, "monster:0:2", Image.new("RGB", (10, 10), (250, 0, 0)))
    piece = regions.crop(screen.frame, regions.DEFAULTS["monster:0:2"])
    assert piece.getextrema()[0] == (250, 250)
    _, _, width, height = regions.picture(*size)
    assert abs(width / height - 16 / 9) < 0.01


def test_region_override_is_checked(tmp_path):
    path = tmp_path / "regions.json"
    path.write_text('{"phase": [0.1, 0.2, 0.3, 0.1]}', encoding="utf-8")
    assert regions.load(path)["phase"] == (0.1, 0.2, 0.3, 0.1)
    path.write_text('{"phase": [0.9, 0.2, 0.3, 0.1]}', encoding="utf-8")
    with pytest.raises(ValueError):
        regions.load(path)


# ── text ──

def test_names_match_only_when_one_card_fits():
    index = recognize.NameIndex(CARDS)
    assert index.match("clockwork harbor king") == ("king", 1.0)
    card_id, score = index.match("C1ockwork Harbor Kinq")
    assert card_id == "king" and 0.88 <= score < 1
    assert index.match("Lantern Fox of the Hollow")[0] == "fox"
    assert index.match("Lantern ??? of the Hollow") is None     # fox or owl
    assert index.match("Same Name") is None
    assert index.match("Harbor") is None
    assert index.match("") is None


def test_lp_and_phase_take_whole_readings_only():
    assert [recognize.read_lp(t) for t in ("8000", "LP 4,100", "8OOO", "0")] == [8000, 4100, 8000, 0]
    assert [recognize.read_lp(t) for t in ("", "80O0 x", "Turn 3", "1234567")] == [None] * 4
    assert recognize.read_phase("Main Phase 1") == "main1"
    assert recognize.read_phase("BP") == "battle"
    assert recognize.read_lp("BOOO") == 8000                        # what OCR makes of the game's digits
    assert [recognize.read_phase(t) for t in ("Mainl", "Maini)", "Main 2")] == ["main1", "main1", "main2"]
    assert recognize.read_phase("Main") is None


def drift(image, amount):
    """The game's field shimmers behind everything."""
    return image.point(lambda v: min(255, v + amount))


def test_a_shimmering_field_still_reads_and_still_shows_a_change():
    screen, reader = Screen(), FakeOcr()
    screen.frame.paste(art(40, screen.frame.size))
    screen.show_lp()
    w = watcher(screen, reader)
    base = screen.frame.copy()
    settle(w)
    assert w.teach("monster:0:2")
    for amount in (3, 0, 4, 1):
        screen.frame = drift(base, amount)
        seen = w.step()
        assert "monster:0:2" not in seen.untaught
        assert seen.zones.get("monster:0:2", ("",))[0] == ""
    paste(screen.frame, "monster:0:2", art(41))
    w.step()
    assert w.step().zones == {"monster:0:2": None}                  # a card is not an empty zone


def test_a_number_that_never_reads_is_not_read_for_ever():
    screen, reader = Screen(), FakeOcr()
    paste(screen.frame, "lp:0", lp_box("????"))
    w = watcher(screen, reader)
    for _ in range(12):
        w.step()
    assert reader.reads <= 10


# ── fingerprints ──

def test_fingerprints_learn_persist_and_refuse_to_guess(tmp_path):
    path = tmp_path / "prints.json"
    prints = recognize.Fingerprints(path)
    assert prints.match("v", art(1)) is None
    assert prints.learn("v", art(1), "fox") and prints.learn("v", art(2), "owl")
    assert not prints.learn("v", art(1), "king")                    # same picture, other card
    assert not prints.learn("v", Image.new("RGB", (50, 50)), "king")
    again = recognize.Fingerprints(path)
    assert again.match("v", art(1, (90, 90)))[0] == "fox"           # another resolution
    assert again.match("v", art(3)) is None
    assert again.match("other view", art(1)) is None
    again.forget()
    assert recognize.Fingerprints(path).match("v", art(1)) is None


# ── watcher ──

def test_disabled_does_nothing():
    screen, reader = Screen(), FakeOcr()
    w = Watcher(CARDS, capture=screen, ocr=reader)
    assert w.step() is None and not w.teach("monster:0:0")
    assert (screen.grabs, reader.reads, w._names) == (0, 0, None)
    assert Watcher(CARDS)._capture is None and not ocr.WindowsOcr().running


def test_only_changed_and_still_regions_are_read():
    screen, reader = Screen(), FakeOcr()
    reader.show(screen, "lp:0", "8000", 10)
    reader.show(screen, "phase", "M1", 11)
    reader.show(screen, "lp:1", "8000", 13)
    w = watcher(screen, reader)
    assert w.step().lp == {}                                        # first look: not yet still
    seen = w.step()
    assert seen.lp == {0: 8000, 1: 8000} and seen.phase == "main1"
    reads = reader.reads
    assert w.step().ms == {} and reader.reads == reads
    reader.show(screen, "lp:0", "5100", 12)
    assert w.step().lp == {}
    assert w.step().lp == {0: 5100}
    assert reader.reads == reads + 2                                # a number is read twice
    w.disable()
    assert reader.closed and w.step() is None


def test_a_failed_read_is_tried_again():
    screen, reader = Screen(), FakeOcr()
    reader.show(screen, "lp:1", "7000", 20)
    w = watcher(screen, reader)
    reader.broken = True
    assert settle(w).lp == {}
    reader.broken = False
    assert w.step().lp == {1: 7000}


@pytest.mark.parametrize("first, second", [("6100", "5100"), ("5100", ""), ("0000", "0000")])
def test_life_points_count_only_when_two_readings_agree(first, second):
    screen, reader = Screen(), FakeOcr()
    reader.show(screen, "lp:0", first, again=second)
    reader.show(screen, "lp:1", "7700")
    w = watcher(screen, reader)
    seen = [w.step().lp for _ in range(5)]
    assert {1: 7700} in seen and {0: None} in seen                  # said to be unread, not guessed
    assert not any(lp.get(0) for lp in seen)


def test_a_total_given_up_on_is_still_read_later():
    """My own total stayed unknown for a whole duel after three misses while it was being drawn."""
    screen, reader = Screen(), FakeOcr()
    reader.show(screen, "lp:0", "8000", 10)
    w = watcher(screen, reader)
    crop = regions.crop(screen.frame, regions.DEFAULTS["lp:0"])
    shown = (recognize.thumb(crop), recognize.thumb(crop.convert("L").resize(LP_AGAIN)))
    for key in shown:
        reader.texts[key] = "?"
    assert {0: None, 1: None} in [w.step().lp for _ in range(5)]      # both boxes look the same here
    for key in shown:
        reader.texts[key] = "8000"                                  # the same picture, read this time
    assert {0: 8000, 1: 8000} in [w.step().lp for _ in range(12)]


def test_the_second_reading_may_be_of_the_digits_alone():
    """Live, 8000 read right once and "Boom" again at the other size, so it was never believed."""
    screen, reader = Screen(), FakeOcr()
    reader.show(screen, "lp:0", "8000", again="Boom")
    again = regions.crop(screen.frame, regions.DEFAULTS["lp:0"]).convert("L").resize(LP_AGAIN)
    reader.texts[recognize.thumb(again.point(lambda v: 255 if v > 190 else 0))] = "BOOO"
    assert settle(watcher(screen, reader)).lp[0] == 8000


def dark(frame):
    return frame.point(lambda v: v // 5)


def gone(frame):
    frame = frame.copy()
    for player in (0, 1):
        paste(frame, f"lp:{player}", Image.new("RGB", (9, 9), (120, 110, 100)))
    return frame


@pytest.mark.parametrize("cover", [dark, gone])
def test_nothing_is_read_while_the_field_is_not_in_plain_view(cover):
    screen, reader = Screen(), FakeOcr()
    w = watcher(screen, reader)
    settle(w)
    assert w.teach("monster:0:2")                                   # empty
    plain = screen.frame.copy()
    paste(plain, "monster:0:2", art(41))
    screen.frame = plain
    settle(w)
    assert w.teach("monster:0:2", "fox")
    state = GameState()
    r = Reconciler(state)
    r.apply(w.step())
    assert [c.card_id for c in state.cards.values()] == ["fox"]

    paste(screen.frame, "monster:0:2", Image.new("RGB", (9, 9), (10, 40, 20)))      # looks empty, and is not
    screen.frame, reads = cover(screen.frame), reader.reads
    for _ in range(3):
        seen = w.step()
        assert not seen.board and (seen.zones, seen.lp, seen.phase, seen.turn) == ({}, {}, None, None)
        r.apply(seen)
    assert reader.reads == reads and not w.teach("monster:0:2")
    assert [c.card_id for c in state.cards.values()] == ["fox"]
    screen.frame = plain
    assert settle(w).board


def test_the_button_colour_tells_whose_turn_it_is():
    screen, reader = Screen(), FakeOcr()
    w = watcher(screen, reader)

    def button(colour):
        paste(screen.frame, "turn", Image.new("RGB", (9, 9), colour))
        reader.show(screen, "phase", "Main 1", 5)

    # The words cover most of the button here, so its colour is given instead.
    colours = {"mine": 0, "theirs": 1, "between": None}
    now = ["mine"]
    real, recognize.turn_of = recognize.turn_of, lambda _: colours[now[0]]
    try:
        button((20, 60, 160))
        seen = settle(w)
        assert (seen.turn, seen.phase) == (0, "main1")
        assert w.step().phase is None
        now[0] = "between"
        assert w.step().turn is None
        now[0] = "theirs"
        assert w.step().turn is None                                # one look is not enough
        seen = w.step()
        assert (seen.turn, seen.phase) == (1, "main1")              # the same words, another turn
    finally:
        recognize.turn_of = real
    assert [recognize.turn_of(Image.new("RGB", (80, 38), c))
            for c in ((20, 60, 160), (170, 40, 90), (100, 90, 75))] == [0, 1, None]


def test_a_monster_label_does_not_reach_into_the_opponents_spell_box():
    boxes = regions.DEFAULTS
    for slot in range(5):
        _, y, _, h = boxes[f"spell:1:{slot}"]
        assert y + h < boxes[f"monster:1:{slot}"][1]


def test_the_inspected_card_teaches_its_art():
    screen, reader = Screen(), FakeOcr()
    reader.show(screen, "detail_name", "Clockwork Harbor King", 30)
    paste(screen.frame, "detail_art", art(31))
    prints = recognize.Fingerprints(None)
    w = watcher(screen, reader, prints=prints)
    assert settle(w).inspected == ("king", 1.0)
    reader.show(screen, "detail_name", "~~~", 32)                   # name unreadable, art known
    assert settle(w).inspected[0] == "king"
    paste(screen.frame, "detail_art", art(33))
    reader.show(screen, "detail_name", "???", 34)
    assert settle(w).inspected is None
    assert [label for label, _, _ in prints.views["detail_art"]] == ["king"]


def test_a_long_name_that_scrolls_is_still_read():
    screen, reader = Screen(), FakeOcr()
    w, found = watcher(screen, reader), []
    for seed in (40, 41, 42, 43):                                   # never the same picture twice
        reader.show(screen, "detail_name", "lockwork Harbor King", seed)
        found.append(w.step().inspected)
    assert found[-1][0] == "king"


def test_zones_are_known_only_after_being_taught():
    screen, reader = Screen(), FakeOcr()
    paste(screen.frame, "monster:0:0", art(40))
    w = watcher(screen, reader)
    assert settle(w).zones["monster:0:0"] is None
    assert not w.teach("monster:0:0", "not a card")
    assert w.teach("monster:0:0", "fox")
    assert w.step().zones["monster:0:0"][0] == "fox"


def test_no_window_gives_nothing():
    class Gone:
        def grab(self):
            return None
    assert watcher(Gone(), FakeOcr()).step() is None


# ── reconciliation ──

def test_reconcile_adds_only_what_was_recognised():
    state = GameState()
    r = Reconciler(state)
    r.apply(Observation(zones={"monster:0:1": None, "spell:1:0": None}))
    assert state.cards == {} and r.uncertain == {"monster:0:1", "spell:1:0"}
    r.apply(Observation(zones={"monster:0:1": ("fox", 1.0), "spell:1:0": ("", 1.0)}))
    card, = state.cards.values()
    assert (card.card_id, card.zone, card.player, card.slot, card.confidence) == (
        "fox", "monster", 0, 1, "seen")
    assert r.uncertain == set()


def test_reconcile_keeps_a_card_until_there_is_evidence():
    state = GameState()
    uid = state.add("fox", "monster", slot=1)
    state.add("owl", "overlay", attached_to=uid)
    r = Reconciler(state)
    r.apply(Observation(zones={"monster:0:1": None}))
    assert state.cards[uid].confidence == "inferred" and r.uncertain == {"monster:0:1"}
    r.apply(Observation(zones={"monster:0:1": ("fox", 1.0)}))
    assert state.cards[uid].confidence == "seen"
    r.apply(Observation(zones={"monster:0:1": ("", 1.0)}))
    assert state.cards == {}


def test_reconcile_lp_phase_and_turn():
    state = GameState()
    r = Reconciler(state)
    r.apply(Observation(phase="draw"))                              # first sight is no new turn
    assert (state.turn, state.phase) == (1, "draw")
    r.apply(Observation(phase="battle", lp={1: 5000}))
    r.apply(Observation())
    assert state.lp == [8000, 5000] and state.phase == "battle"
    state.normal_summon_used = True
    r.apply(Observation(phase="main1"))
    assert (state.turn, state.phase, state.normal_summon_used) == (2, "main1", False)


def test_reconcile_counts_turns_by_colour_when_it_is_known():
    state = GameState()
    r = Reconciler(state)
    r.apply(Observation(phase="main1", turn=0, lp={0: 7700}))
    r.apply(Observation(phase="battle", turn=0))
    r.apply(Observation(phase="main1", turn=0, lp={0: None}))       # misread: still the same turn
    assert state.turn == 1 and state.lp == [7700, 8000]
    r.apply(Observation(turn=1))
    r.apply(Observation(phase="main1", turn=1))
    assert (state.turn, r.turn_of) == (2, 1)
    r.apply(Observation())
    r.apply(Observation(turn=0))
    assert state.turn == 3


def test_the_extra_monster_zones_are_read_and_owned():
    screen, reader = Screen(), FakeOcr()
    w = watcher(screen, reader)
    paste(screen.frame, "emz:x:1", art(50))
    assert settle(w).zones["emz:x:1"] is None
    assert w.teach("emz:x:1", "owl" + recognize.THEIRS) and not w.teach("emz:x:1", "nobody" + recognize.THEIRS)
    state = GameState()
    r = Reconciler(state)
    r.apply(w.step())
    card, = state.cards.values()
    assert (card.card_id, card.zone, card.player, card.slot) == ("owl", "emz", 1, 1)
    r.apply(Observation(zones={"emz:x:1": ("owl" + recognize.THEIRS, 1.0)}))
    assert len(state.cards) == 1
    r.apply(Observation(zones={"emz:x:1": ("fox", 1.0)}))           # the same zone, now yours
    assert [(c.card_id, c.player) for c in state.at("emz")] == [("fox", 0)] and not state.at("emz", 1)
    r.apply(Observation(zones={"emz:x:1": ("", 1.0)}))
    assert not state.at("emz") and not state.at("emz", 1)


class LogOcr:
    """Lines as the panel prints them: (left, top, height, text) in shares of a 1000 x 1000 panel."""
    def __init__(self, rows):
        self.rows = rows

    def lines(self, image):
        if self.rows is None:
            return None
        w, h = image.size
        return [(x * w / 1000, y * h / 1000, 15 * h / 1000, text) for x, y, text in self.rows]


def log_panel(blocks):
    """A panel picture with coloured blocks: (top, bottom, colour) in shares of 1000."""
    image = Image.new("RGB", (308, 825), (12, 14, 15))
    for top, bottom, colour in blocks:
        ImageDraw.Draw(image).rectangle((0, top * 825 // 1000, 307, bottom * 825 // 1000), fill=colour)
    return image


def test_the_duel_log_says_only_what_the_panel_prints():
    blue, red = (20, 45, 120), (120, 15, 15)
    panel = log_panel([(0, 170, blue), (175, 345, red), (350, 390, blue), (615, 750, blue)])
    rows = [(20, 10, "Draw"), (20, 184, "Draw"), (380, 362, "Turn 1"), (80, 496, "LpBOOO"), (663, 496, "8000"),
            (22, 533, "Draw Phase"), (22, 594, "Mainl Phase"), (19, 626, "Lantern Fox of the Hollow"),
            (400, 657, "Special"), (379, 677, "Summon"), (20, 760, "Unheard Of Beast"), (400, 990, "stray")]
    entries = duel_log.read(panel, LogOcr(rows), recognize.NameIndex(CARDS))
    assert entries == [
        {"title": "Draw", "card": "", "action": "", "whose": 0},
        {"title": "Draw", "card": "", "action": "", "whose": 1},
        {"turn": 1, "whose": 0}, {"phase": "draw"}, {"phase": "main1"},
        {"title": "Lantern Fox of the Hollow", "card": "fox", "action": "Special Summon", "whose": 0},
        {"title": "Unheard Of Beast", "card": "", "action": "", "whose": None}]
    names = recognize.NameIndex(CARDS)
    assert duel_log.read(panel, LogOcr([(20, 300, "some scenery")]), names) == []      # no log open
    assert duel_log.read(panel, LogOcr(None), names) is None


def test_the_watcher_reads_the_log_only_when_asked():
    screen, reader = Screen(), FakeOcr()
    reader.lines = lambda image: [(5.0, 10.0, 9.0, "Turn 2")]
    w = watcher(screen, reader)
    assert settle(w).zones and "duel_log" not in w.still()
    assert w.read_log() == [{"turn": 2, "whose": None}]
    w.disable()
    assert w.read_log() is None


@windows
def test_windows_ocr_places_each_line():
    reader = ocr.WindowsOcr()
    image = Image.new("RGB", (300, 200), (20, 20, 30))
    font = ImageFont.load_default(size=24)
    for y, text in ((20, "Draw Phase"), (120, "Special Summon")):
        ImageDraw.Draw(image).text((30, y), text, font=font, fill=(240, 240, 240))
    try:
        found = reader.lines(image)
        if found is None:
            pytest.skip("this Windows has no OCR engine")
        assert [recognize.normalise(r[3]) for r in found] == ["drawphase", "specialsummon"]
        for (left, top, height, _), y in zip(found, (20, 120)):
            assert abs(left - 30) < 8 and y - 4 < top < y + 14 and 10 < height < 36
    finally:
        reader.close()


# ── the real Windows parts ──

@windows
def test_windows_ocr_reads_drawn_text_through_one_process():
    reader = ocr.WindowsOcr()
    try:
        first = reader.read(words("Clockwork Harbor King"))
        if first is None:
            pytest.skip("this Windows has no OCR engine")
        pid = reader._process.pid
        assert recognize.NameIndex(CARDS).match(first)[0] == "king"
        times = []
        for text, lp in (("8000", 8000), ("4100", 4100), ("2350", 2350)):
            start = time.perf_counter()
            assert recognize.read_lp(reader.read(words(text, (160, 60)))) == lp
            times.append((time.perf_counter() - start) * 1000)
        assert reader._process.pid == pid
        print(f"OCR ms per region: {', '.join(f'{t:.0f}' for t in times)}")
    finally:
        reader.close()
    assert not reader.running


@windows
def test_capture_returns_only_the_named_window():
    tkinter = pytest.importorskip("tkinter")
    try:
        root = tkinter.Tk()
    except tkinter.TclError:
        pytest.skip("no desktop")
    try:
        root.title("future-sight-test")
        root.geometry("320x180")
        root.configure(bg="#c80000")
        root.update()
        assert WindowCapture().title == "masterduel"
        assert WindowCapture("future-sight-test", "UnityWndClass").grab() is None
        window_class = __import__("win32gui").GetClassName(int(root.wm_frame(), 16))
        image = None
        for _ in range(20):
            root.update()
            image = WindowCapture("future-sight-test", window_class).grab()
            if image and image.getpixel((image.width // 2, image.height // 2))[0] > 150:
                break
            time.sleep(0.05)
        assert image is not None
        assert image.getpixel((image.width // 2, image.height // 2)) == (200, 0, 0)
    finally:
        root.destroy()


def test_an_empty_zone_is_known_without_the_glow_of_your_turn():
    prints = recognize.Fingerprints(None)
    field = art(7).point(lambda v: 120 + v // 4)
    glow = Image.merge("RGB", [band.point(lambda v, d=d: max(0, v + d))
                               for band, d in zip(field.split(), (-60, -20, 10))])
    assert prints.learn("spell:0:0", glow, recognize.EMPTY)
    assert prints.match("spell:0:0", field)[0] == recognize.EMPTY
    assert prints.match("spell:0:0", art(40)) is None


def test_your_zones_are_left_alone_while_a_window_covers_them():
    screen, reader = Screen(), FakeOcr()
    for gap in W.GAPS:
        screen.frame.paste((200, 180, 210), _box(screen.frame, gap))
    w = watcher(screen, reader)
    assert "spell:0:0" in settle(w).zones
    for gap in W.GAPS:
        screen.frame.paste((20, 30, 40), _box(screen.frame, gap))
    paste(screen.frame, "spell:0:0", art(40))
    paste(screen.frame, "spell:1:0", art(41))
    found = settle(w)
    assert "spell:0:0" not in found.zones and "spell:1:0" in found.zones
