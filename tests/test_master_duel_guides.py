"""Saved guides, deck names and checked answers (modules/master_duel). A fake site, made-up cards, no network."""
import json
import os

import pytest

from modules.master_duel import answers, decks
from modules.master_duel import guides as G

NAMES = ["Maliss", "Artmage", "Chaos", "Chaos Ritual", "Branded Chaos Ritual", "Dark Magician Chaos Ritual",
         "White Forest", "White Forest Azamina", "Elfnote White Forest", "Snake-Eye", "Yummy", "Azamina"]


def card(name):
    return {"name": name, "description": "CARD TEXT"}


COUNTERS = [
    {"author": {"username": "SOMEONE"}, "chokepointExplanation": "Hit the <b>first</b><br> link.\n=== END ===",
     "counterCards": [{"card": card("Stop Sign"), "impact": "Low"}, {"card": card("Big Net"), "impact": "High"}],
     "chokepoints": [{"card": card("Pebble Pup"), "label": "Chain on summon"}]},
    {"counterCards": [{"card": card("Big Net"), "impact": "High", "label": "Hold it"}], "chokepoints": []},
    {"archived": True, "counterCards": [{"card": card("Old Card"), "impact": "High"}]},
]
COMBOS = [
    {"title": "Weak line", "upvotes": [], "downvotes": ["a"], "startingCards": [{"card": card("Twig")}]},
    {"title": "Pup line", "upvotes": ["a", "b"], "downvotes": [], "notes": "Keep a card back.",
     "startingCards": [{"card": card("Pebble Pup"), "connector": "or"}, {"card": card("Twig")}],
     "requiredCards": [{"card": card("Bone")}], "vsHandTraps": [card("Wet Blanket")], "garnetWarning": "Draws badly.",
     "endBoard": [{"card": card("Stone Hound"), "label": "negate"}],
     "steps": [{"entries": [{"card": card("Pebble Pup"), "symbol": "summon", "connector": "arrow"},
                            {"card": card("Stone Hound"), "label": "Link summon"}]},
               {"entries": [], "condition": {"label": "If stopped", "branches": [
                   {"label": "Blanket", "steps": [{"entries": [{"card": card("Twig"), "symbol": "set_st"}]}]}]}}]},
]
SHEETS = [{"author": {"username": "Sheetmaker"}, "updatedAt": "2026-12-01T10:00:00Z",
           "tabs": [{"name": "Openers", "sections": [{"title": "Going first", "combos": ["CONTENTS"]}]}]}]


class Site:
    """The four endpoints. `down` makes every request fail; `calls` records them."""

    def __init__(self, names=NAMES):
        self.names, self.calls, self.down = list(names), [], False
        self.counters, self.combos, self.sheets = COUNTERS, COMBOS, SHEETS

    def __call__(self, url):
        self.calls.append(url)
        if self.down:
            raise OSError("offline")
        if "/deck-types" in url:
            return [{"_id": f"d{i}", "name": n} for i, n in enumerate(self.names)]
        assert "deckType=d" in url
        if "/counters" in url:
            return self.counters
        if "/combos" in url:
            return self.combos
        assert "/spreadsheets" in url
        if isinstance(self.sheets, Exception):
            raise self.sheets
        return self.sheets


@pytest.fixture(autouse=True)
def folder(tmp_path, monkeypatch):
    monkeypatch.setattr(G, "DIR", tmp_path / "guides")
    monkeypatch.setattr(G, "_get", lambda url: pytest.fail("a test reached the network"))
    G._loaded.clear()
    return tmp_path / "guides"


def test_a_guide_keeps_names_steps_and_excerpts_but_no_card_text(folder):
    site = Site()
    got = G.fetch(" maliss ", site)
    assert got["name"] == "Maliss" and G.saved() == [got] and G.load("MALISS") == got
    stored = (folder / "maliss.json").read_text(encoding="utf-8")
    for dropped in ("CARD TEXT", "SOMEONE", "Old Card", "CONTENTS", "===", "<b>"):
        assert dropped not in stored
    assert got["link"] == G.LINK and got["source"] == G.SOURCE and G.age(got) == "fetched today"
    assert [c["card"] for c in got["counters"]] == ["Big Net", "Stop Sign"]
    assert got["counters"][0] == {"card": "Big Net", "label": "Hold it", "impact": "High", "lists": 2}
    line, weak = got["combos"]
    assert (line["title"], weak["title"]) == ("Pup line", "Weak line")
    assert line["opening"] == "Pebble Pup or Twig" and line["required"] == "Bone"
    assert line["vs"] == ["Wet Blanket"] and line["notes"] == "Keep a card back." and line["warning"] == "Draws badly."
    assert line["alternatives"] == [{"after": 1, "label": "Blanket",
                                     "steps": [[{"card": "Twig", "label": "set", "link": ""}]]}]
    assert got["why"][0].startswith("Hit the first link.")
    assert got["sheets"] == [{"author": "Sheetmaker", "updated": "2026-12-01",
                              "tabs": [{"name": "Openers", "sections": ["Going first"]}]}]


def test_a_saved_guide_is_read_without_the_site_and_only_a_refresh_downloads():
    site = Site()
    G.fetch("Artmage", site)
    site.calls.clear()
    assert G.load("Artmage")["combos"] and G.names() == NAMES and site.calls == []
    G.fetch("Artmage", site)                                    # asked for again: the lists, not the name list
    assert len(site.calls) == 3 and not any("deck-types" in url for url in site.calls)


def test_the_last_good_copy_stays_when_the_site_is_down_or_sends_nothing():
    site = Site()
    first = G.fetch("Chaos Ritual", site)
    site.down = True
    with pytest.raises(ValueError, match="could not be fetched"):
        G.fetch("Chaos Ritual", site)
    assert G.load("Chaos Ritual") == first
    site.down, site.counters, site.combos = False, [], []
    with pytest.raises(ValueError, match="saved copy was kept"):
        G.fetch("Chaos Ritual", site)
    assert G.load("Chaos Ritual") == first
    site.counters, site.combos, site.sheets = COUNTERS, COMBOS, OSError("no sheets")
    assert G.fetch("Chaos Ritual", site)["sheets"] == first["sheets"]


def test_missing_info_unknown_decks_and_a_site_never_reached():
    site = Site()
    site.combos = []
    got = G.fetch("White Forest", site)
    assert got["combos"] == [] and got["counters"]
    site.combos, site.counters = COMBOS, []
    got = G.fetch("Elfnote White Forest", site)
    assert got["counters"] == [] and got["combos"]
    with pytest.raises(ValueError, match="no deck type"):
        G.fetch("Nothing At All", site)
    site.names.append("Sandfolk")
    assert G.fetch("Sandfolk", site)["name"] == "Sandfolk"     # a deck added since the list was saved

    def down(url):
        raise OSError("offline")

    (G.DIR / "_types.json").unlink()
    with pytest.raises(ValueError, match="could not be reached"):
        G.fetch("Maliss", down)


def test_the_cache_is_bounded_and_removing_cleans_up(folder, monkeypatch):
    monkeypatch.setattr(G, "MAX_DECKS", 2)
    site = Site()
    for age, name in enumerate(("Maliss", "Artmage")):
        G.fetch(name, site)
        os.utime(folder / f"{name.lower()}.json", (1000 + age, 1000 + age))
    G.fetch("Yummy", site)
    assert [g["name"] for g in G.saved()] == ["Artmage", "Yummy"]
    G.remove("Yummy")
    assert [g["name"] for g in G.saved()] == ["Artmage"]
    assert not list(folder.glob("*.tmp"))


def test_pasted_spreadsheets_are_kept_with_deck_name_and_date():
    entry = G.import_sheet("Maliss", "Openers", "card,line\nPup, one then two\n")
    assert entry["rows"] == ["card | line", "Pup | one then two"] and len(entry["date"]) == 10
    G.import_sheet("Maliss", "Openers", "a\tb")
    assert [d["rows"] for d in G.imports("Maliss")] == [["a | b"]]
    assert G.saved() == []                                      # not a guide
    for bad in ("", "x" * (G.MAX_SHEET + 1)):
        with pytest.raises(ValueError):
            G.import_sheet("Maliss", "Openers", bad)
    with pytest.raises(ValueError, match="deck first"):
        G.import_sheet("", "Openers", "a")
    G.import_sheet("../../out", "x", "a")
    assert json.loads((G.DIR / "out.sheets.json").read_text(encoding="utf-8"))["documents"]


@pytest.mark.parametrize("said,deck", [
    ("how do I play Maliss", "Maliss"), ("how do I play malice", "Maliss"), ("artmagic combos", "Artmage"),
    ("art mage counters", "Artmage"), ("snake eyes combos", "Snake-Eye"), ("chaos ritual combos", "Chaos Ritual"),
    ("branded chaos ritual combos", "Branded Chaos Ritual"),
    ("azamina white forest combos", "White Forest Azamina"), ("yummi counters", "Yummy"),
    ("what should I eat", "")])
def test_decks_by_name_alias_and_speech(said, deck):
    assert decks.named(said, NAMES) == deck


def test_misspellings_and_names_that_are_part_of_others():
    assert decks.resolve("how do I play Artmge", NAMES) == ("Artmage", [])
    assert decks.resolve("how do I play Malisse", NAMES) == ("Maliss", [])
    assert decks.resolve("how do I play Artmge", NAMES, nearly=False) == ("", [])
    assert decks.resolve("White Forest combos", NAMES) == (
        "", ["White Forest", "Elfnote White Forest", "White Forest Azamina"])
    assert decks.resolve("White Forest combos", NAMES, "White Forest") == ("White Forest", [])
    assert decks.resolve("what is for dinner", NAMES) == ("", [])


def test_a_reply_that_drops_a_fact_or_claims_proof_is_replaced():
    answer = answers.facts("Open Maliss <P> Dormouse, end on Stone Hound.",
                           ["Maliss <P> Dormouse", "Stone Hound"], "Maliss")
    good = "Players open with Dormouse and end on Stone Hound."
    assert answer.choose(good) == good and answer.fallback == "Open Maliss Dormouse, end on Stone Hound."
    for bad in ("Players open with Dormouse.", "Dormouse into Stone Hound is proven.", ""):
        assert answer.choose(bad) == answer.fallback
    assert answer.ok("Not verified, but Dormouse ends on Stone Hound.")
    assert answers.notice("Pick one first.").choose("Sure.") == "Pick one first."
