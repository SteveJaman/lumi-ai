"""Deck import without typing: YDK, plain lists, screenshots, and the saved profiles. Made-up data only."""
import asyncio
import base64
import io
import random

import pytest
from PIL import Image, ImageDraw

from modules import master_duel_app as M
from modules import optional_apps as O
from modules.master_duel import knowledge
from modules.master_duel.perception import deck_editor, recognize

DORMOUSE, RABBIT, RANSOM = "maliss_dormouse", "maliss_white_rabbit", "maliss_red_ransom"
PANEL = (22, 26, 40)


@pytest.fixture(autouse=True)
def helper(tmp_path, monkeypatch):
    monkeypatch.delenv("LUMI_OPTIONAL_APPS", raising=False)
    monkeypatch.setattr(O, "STATE", str(tmp_path / "apps.json"))
    monkeypatch.setattr(M, "SETTINGS", str(tmp_path / "md.json"))
    monkeypatch.setattr(M.knowledge, "DEFAULT_PATH", tmp_path / "cards.db")
    monkeypatch.setattr(recognize.Fingerprints.__init__, "__defaults__", (tmp_path / "prints.json",))
    monkeypatch.setattr(M.capture, "steam_client", lambda: None)
    monkeypatch.setattr(M, "_now", M._Session())
    yield
    M.stop()


def cards():
    return M._database()[0]


def parsed(text):
    return M.parse_deck(text, cards())


def test_common_text_shapes():
    text = """\ufeffMain Deck (7)
Monsters (4)
- 3x Maliss <P> Dormouse
x1 Maliss <P> White Rabbit
Spell Cards: 3
Maliss <P> Dormouse ×2
Maliss <P> White Rabbit (x1)
Extra Deck: 1 cards
1 Maliss <Q> Red Ransom
Side Deck
3 Maliss <P> Dormouse
"""
    deck = parsed(text)
    assert deck["main"].count(DORMOUSE) == 5 and deck["main"].count(RABBIT) == 2 and len(deck["main"]) == 7
    assert deck["extra"] == [RANSOM]


def test_a_name_that_starts_with_a_number_is_not_a_count():
    database = {"fish": {"name": "7 Colored Fish"}}
    assert M.parse_deck("7 Colored Fish", database)["main"] == ["fish"]
    assert M.parse_deck("2 7 Colored Fish", database)["main"] == ["fish", "fish"]


def passwords():
    db = knowledge.KnowledgeDB(knowledge.DEFAULT_PATH)
    try:
        db.import_json({"source": "made up", "retrieved": "2026-12-30", "details": [
            {"id": DORMOUSE, "password": 1111111}, {"id": RANSOM, "password": 222222}]})
    finally:
        db.close()


def test_ydk_uses_card_numbers():
    passwords()
    ydk = "#created by someone\n#main\n01111111\n1111111\n9999999\n#extra\n00222222\n!side\n1111111\n"
    assert parsed(ydk) == {"main": [DORMOUSE, DORMOUSE, "password 9999999"], "extra": [RANSOM]}
    assert "1 not recognised" in M.set_deck(ydk, "Ydk")


def test_ydk_without_the_database_or_with_junk_is_refused():
    with pytest.raises(ValueError, match="local card database"):
        parsed("#main\n1111111\n")
    passwords()
    with pytest.raises(ValueError, match="not a YDK"):
        parsed("#main\n1111111\nrm -rf\n")
    knowledge.DEFAULT_PATH.write_bytes(b"not a database" * 20)
    with pytest.raises(ValueError, match="could not be read"):
        parsed("#main\n1111111\n")


@pytest.mark.parametrize("text", ["", "   \n\n", "#main\n#extra\n!side\n", "0 Maliss <P> Dormouse",
                                  "https://www.masterduelmeta.com/top-decks/x", "1\n" * 500])
def test_bad_input_saves_nothing(text):
    M.set_deck("Maliss <P> Dormouse", "Kept")
    with pytest.raises(ValueError):
        M.set_deck(text, "Kept")
    assert M.deck()["main"] == [DORMOUSE]


def test_profiles_keep_tags_and_can_be_deleted():
    M.set_enabled(True)
    M.change({"deck": "Maliss <P> Dormouse", "name": "One", "tags": " Maliss,  Branded  hybrid, Maliss,"})
    M.change({"deck": "Maliss <P> White Rabbit", "name": "Two"})
    M.change({"deck": "Maliss <P> Dormouse", "name": "One"})        # tags not sent: kept
    assert M.status()["deck"]["tags"] == ["Maliss", "Branded hybrid"]
    M.change({"delete_deck": "One"})
    assert M.status()["decks"] == ["Two"] and M.status()["deck"]["name"] == "Two"
    with pytest.raises(ValueError):
        M.change({"delete_deck": "One"})
    M.change({"delete_deck": "Two"})
    assert M.status()["decks"] == ["Default"] and M.deck()["main"] == []


def test_island_picks_a_saved_deck():
    M.set_enabled(True)
    M.set_deck("Maliss <P> Dormouse", "One")
    M.set_deck("Maliss <P> White Rabbit", "Two")
    handlers, sent = {}, []

    async def send(ws, message):
        sent.append(message)

    M.install(handlers.__setitem__, send)
    asyncio.run(handlers["md_set"]("pc", {"id": 1, "deck": "One"}))
    assert sent[-1]["deck"] == "One" and sent[-1]["decks"] == ["One", "Two"]
    assert sent[-1]["on"] and M.deck()["main"] == [DORMOUSE]
    asyncio.run(handlers["md_set"]("pc", {"id": 2, "deck": "Nope"}))
    assert sent[-1]["error"] == "Unknown deck."


# ---- screenshots, on drawn pictures ----
def art(seed):
    r = random.Random(seed)
    small = Image.new("RGB", (6, 6))
    small.putdata([(r.randrange(256), r.randrange(256), r.randrange(256)) for _ in range(36)])
    return small.resize((122, 122), Image.Resampling.BICUBIC)


def card(seed):
    image = Image.new("RGB", (152, 222), (190, 110, 60))
    ImageDraw.Draw(image).rectangle((10, 10, 141, 28), fill=(215, 150, 100))
    image.paste(art(seed), (15, 46))
    ImageDraw.Draw(image).rectangle((11, 176, 140, 211), fill=(230, 215, 190))
    return image


def editor(rows, width=76):
    height = round(width * 222 / 152)
    image = Image.new("RGB", (20 + 10 * (width + 6), 20 + len(rows) * (height + 14)), PANEL)
    for y, row in enumerate(rows):
        for x, seed in enumerate(row):
            image.paste(card(seed).resize((width, height), Image.Resampling.LANCZOS),
                        (10 + x * (width + 6), 10 + y * (height + 14)))
    return image


def learned(*pairs):
    prints = recognize.Fingerprints()
    for seed, cid in pairs:
        assert prints.learn_art(art(seed), cid)


def data_url(image):
    buffer = io.BytesIO()
    image.save(buffer, "PNG")
    return "data:image/png;base64," + base64.b64encode(buffer.getvalue()).decode()


@pytest.mark.parametrize("width", [60, 96])
def test_screenshot_counts_known_cards_and_places_unknown_ones(width):
    M.set_enabled(True)
    learned((1, DORMOUSE), (2, RABBIT), (3, RANSOM))
    result = M.read_deck_screenshot(data_url(editor([[1, 1, 1, 2, 9], [3]], width)))
    assert result["recognised"] == 5 and result["unknown"] == 1
    assert result["text"].splitlines() == ["3 Maliss Dormouse", "1 Maliss White Rabbit", "1 Maliss Red Ransom",
                                           "# not recognised: row 1, card 5"]
    assert M.status()["deck"]["main"] == 0          # nothing saved until you import the list
    assert parsed(result["text"])["extra"] == [RANSOM]


def test_screenshot_bad_input():
    with pytest.raises(ValueError, match="on first"):
        M.read_deck_screenshot(data_url(editor([[1]])))
    M.set_enabled(True)
    for bad in (None, "", "data:text/plain;base64,aGk=", "data:image/png;base64,aGk=", "data:image/png;base64,a"):
        with pytest.raises(ValueError):
            M.read_deck_screenshot(bad)
    with pytest.raises(ValueError, match="learned"):
        M.read_deck_screenshot(data_url(editor([[1]])))
    learned((1, DORMOUSE))
    with pytest.raises(ValueError, match="No cards found"):
        M.read_deck_screenshot(data_url(Image.new("RGB", (400, 300), PANEL)))
    with pytest.raises(ValueError, match="No cards found"):
        M.read_deck_screenshot(data_url(Image.new("RGB", (400, 300), (255, 255, 255))))


def test_tiles_are_in_reading_order():
    found = deck_editor.tiles(editor([[1, 2, 3], [4]]))
    assert [(row, place) for _, row, place in found] == [(1, 1), (1, 2), (1, 3), (2, 1)]
