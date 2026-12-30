"""Card art learned once is found in every zone. Pictures are drawn here and every card is made up;
the last test also looks at a picture saved from the game, when this PC has one."""

import json
import os
from pathlib import Path

import pytest
from PIL import Image, ImageDraw

from modules.master_duel.perception import recognize, regions
from modules.master_duel.perception.reconcile import Reconciler
from modules.master_duel.state import GameState
from tests.test_master_duel_perception import FakeOcr, Screen, art, paste, settle, watcher

ZONES = [f"{kind}:{player}:{slot}" for kind in ("monster", "spell") for player in (0, 1) for slot in range(5)]
ZONES += ["emz:x:0", "emz:x:1"]
FIELD = (10, 40, 20)


def card(seed):
    """A face-up card as the field draws it: a frame, its name, the art a little above the middle, text."""
    image = Image.new("RGB", (152, 208), (190, 110, 60))
    draw = ImageDraw.Draw(image)
    draw.rectangle((10, 10, 141, 28), fill=(215, 150, 100))
    image.paste(art(seed, (122, 122)), (15, 36))
    draw.rectangle((11, 164, 140, 197), fill=(230, 215, 190))
    return image


def put(screen, zone, image, turn=0):
    """A card lying in a zone, turned counterclockwise by quarters, at the size that side draws it."""
    x, y, w, h = regions.DEFAULTS[zone]
    width = round(w * 1280 * (1.05 if zone.split(":")[1] == "1" else 1.15))
    piece = image.resize((width, round(width * 208 / 152)), Image.Resampling.LANCZOS)
    piece = piece.rotate(90 * turn, expand=True)
    screen.frame.paste(piece, (round((x + w / 2) * 1280 - piece.width / 2),
                               round((y + h / 2) * 720 - piece.height / 2)))


def seen_in(prints, zone, image, turn=0, **options):
    screen = Screen()
    put(screen, zone, image, turn)
    w = watcher(screen, FakeOcr(), prints=prints)
    w._frame = screen.grab()
    return prints.match_art(w._around(zone), **options)


def known(*seeds):
    prints = recognize.Fingerprints(None)
    for seed in seeds:
        assert prints.learn_art(art(seed, (85, 85)), f"card{seed}")
    return prints


def test_art_learned_once_is_found_in_every_zone_and_turn():
    prints = known(*range(1, 13))
    wrong, missed = [], []
    for n, zone in enumerate(ZONES):
        for turn in range(4):
            seed = 1 + (n + turn) % 12
            got = seen_in(prints, zone, card(seed), turn)
            if got is None:
                missed.append((zone, turn))
            elif got[0] != f"card{seed}":
                wrong.append((zone, turn, got))
    assert not wrong and not missed


def test_a_card_never_learned_is_not_taken_for_another():
    prints = known(*range(1, 13))
    found = [seen_in(prints, zone, card(seed), turn)
             for seed in (101, 102, 103) for zone in ZONES[::3] for turn in (0, 1)]
    found += [seen_in(prints, zone, Image.new("RGB", (152, 208), FIELD)) for zone in ZONES]
    assert found == [None] * len(found)


def test_two_cards_alike_stay_unknown_unless_one_is_in_the_deck(monkeypatch):
    def lone(label, picture):
        prints = recognize.Fingerprints(None)
        assert prints.learn_art(picture, label)
        return prints.views[recognize.ART]

    twin = Image.blend(art(1, (85, 85)), art(2, (85, 85)), 0.3)
    prints = known(1)
    prints.views[recognize.ART] += lone("twin", twin)
    monkeypatch.setattr(recognize, "ART_MIN", 0.0)
    ahead = (seen_in(known(1), "monster:0:1", card(1))[1]
             - seen_in(recognize_only(lone("twin", twin)), "monster:0:1", card(1))[1])
    assert ahead > 0.01
    monkeypatch.setattr(recognize, "ART_MARGIN", ahead * 1.5)        # ahead, but not by enough
    assert seen_in(prints, "monster:0:1", card(1)) is None
    assert seen_in(prints, "monster:0:1", card(1), preferred={"card1"})[0] == "card1"
    assert seen_in(prints, "monster:0:1", card(1), preferred={"card1", "twin"}) is None
    assert seen_in(prints, "monster:0:1", card(1), preferred={"twin"}) is None      # never the card behind


def recognize_only(rows):
    prints = recognize.Fingerprints(None)
    prints.views[recognize.ART] = list(rows)
    return prints


def test_art_another_card_already_has_and_a_card_back_are_not_learned():
    prints = known(1)
    assert not prints.learn_art(art(1, (60, 60)), "twin")
    back = Image.new("RGB", (60, 60), (160, 90, 30))
    ImageDraw.Draw(back).ellipse((12, 12, 48, 48), fill=(20, 8, 4))
    ImageDraw.Draw(back).line((0, 6, 59, 6), fill=(230, 150, 60), width=5)
    assert recognize.is_card_back(back) and not prints.learn_art(back, "card2")
    assert not prints.learn_art(Image.new("RGB", (60, 60), FIELD), "card3")
    assert [row[0] for row in prints.views[recognize.ART]] == ["card1"]


def test_art_is_kept_beside_the_old_lessons(tmp_path):
    path = tmp_path / "prints.json"
    old = recognize.Fingerprints(path)
    assert old.learn("monster:0:0", art(20), "fox")
    before = json.loads(path.read_text(encoding="utf-8"))
    again = recognize.Fingerprints(path)
    assert again.learn_art(art(1), "card1")
    saved = json.loads(path.read_text(encoding="utf-8"))
    assert saved["monster:0:0"] == before["monster:0:0"]
    assert all(len(row) == 3 and int(row[1], 16) in (0, 1) and bytes.fromhex(row[2])
               for row in saved[recognize.ART])
    both = recognize.Fingerprints(path)
    assert both.match("monster:0:0", art(20))[0] == "fox"
    assert seen_in(both, "monster:1:2", card(1))[0] == "card1"


def test_the_extra_monster_zone_says_whose_only_when_the_art_shows_it():
    prints = known(1)
    assert seen_in(prints, "emz:x:0", card(1), 0, owner=True)[0] == "card1"
    assert seen_in(prints, "emz:x:0", card(1), 2, owner=True)[0] == "card1" + recognize.THEIRS
    assert seen_in(prints, "emz:x:0", card(1), 1, owner=True) is None


def test_reading_the_detail_panel_names_the_card_in_any_zone():
    screen, reader = Screen(), FakeOcr()
    put(screen, "monster:0:3", card(31))
    put(screen, "monster:1:1", card(31), 2)
    put(screen, "spell:0:0", card(31), 1)
    w = watcher(screen, reader)
    first = settle(w)
    assert first.zones["monster:0:3"] is None
    reader.show(screen, "detail_name", "Clockwork Harbor King", 30)
    paste(screen.frame, "detail_art", art(31))
    seen = settle(w)        # the zones have not changed, yet are read again with the new art
    assert {z: m[0] for z, m in seen.zones.items() if m} == dict.fromkeys(
        ("monster:0:3", "monster:1:1", "spell:0:0"), "king")
    state = GameState()
    Reconciler(state).apply(seen)
    assert sorted((c.zone, c.player, c.slot) for c in state.cards.values()) == [
        ("monster", 0, 3), ("monster", 1, 1), ("spell", 0, 0)]


def test_one_lesson_in_one_zone_serves_the_others_until_forgotten():
    screen = Screen()
    put(screen, "monster:0:2", card(31))
    w = watcher(screen, FakeOcr())
    settle(w)
    assert w.teach("monster:0:2", "fox")
    put(screen, "spell:1:4", card(31), 2)
    put(screen, "monster:0:0", card(31), 1)
    seen = settle(w)
    assert seen.zones["spell:1:4"][0] == "fox" and seen.zones["monster:0:0"][0] == "fox"
    w.unteach("monster:0:2")
    w.again()
    assert set(w.step().zones.values()) == {None}


SHOTS = Path(os.environ.get("MASTER_DUEL_SHOTS")
             or Path(__file__).resolve().parents[1] / "data" / "master_duel" / "shots")


@pytest.mark.skipif(not (SHOTS / "duel_log_1.png").is_file(), reason="no saved game picture on this PC")
def test_saved_game_art_is_found_at_another_size():
    """One 1920x1080 picture: cards in the hand and field are large, the same ones in the log small."""
    shot = Image.open(SHOTS / "duel_log_1.png").convert("RGB")
    large = {"soleret": (914, 619, 1006, 708), "ash": (835, 954, 935, 1065),
             "typhoon": (963, 953, 1065, 1065), "magnamhut": (1090, 955, 1202, 1075)}
    small = {"maxx": (1595, 212, 1641, 281), "soleret": (1649, 212, 1696, 281), "ash": (1704, 211, 1750, 281),
             "typhoon": (1758, 211, 1805, 281), "magnamhut": (1813, 212, 1860, 281)}
    prints = recognize.Fingerprints(None)
    for name, box in {"maxx": (1600, 224, 1636, 261), **large}.items():
        assert prints.learn_art(shot.crop(box), name)
    screen = Screen()
    screen.frame = shot.resize((1280, 720), Image.Resampling.LANCZOS)
    w = watcher(screen, FakeOcr(), prints=prints)
    w._frame = screen.frame
    assert prints.match_art(w._around("monster:0:2"))[0] == "soleret"       # where it really lies
    assert all(prints.match_art(w._around(z)) is None for z in ZONES if z != "monster:0:2")
    for name, box in small.items():
        for turn in range(4):
            piece = shot.crop(box).rotate(90 * turn, expand=True)
            ground = Image.new("RGB", (round(piece.width * 1.6 / 1.15), round(piece.width * 1.9 / 1.15)), FIELD)
            if turn % 2:
                ground = Image.new("RGB", (round(piece.height * 1.6 / 1.15), round(piece.height * 1.9 / 1.15)),
                                   FIELD)
            ground.paste(piece, ((ground.width - piece.width) // 2, (ground.height - piece.height) // 2))
            assert prints.match_art(ground)[0] == name, (name, turn)
