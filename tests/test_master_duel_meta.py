from datetime import date

import pytest

from modules.master_duel import meta

ASH = "Ash Blossom & Joyous Spring"
DATA = {"source": "my notes", "as_of": "2026-12-20", "decks": [
    {"name": "Pure White Forest", "cards": ["Elzette of the White Forest", "Tales of the White Forest", ASH]},
    {"name": "White Forest Azamina", "cards": ["Elzette of the White Forest", "Azamina Ilia Silvia", ASH]},
    {"name": "Maliss", "main": ["Maliss <P> Dormouse"], "extra": ["Maliss <Q> Red Ransom"]},
]}


def test_the_telling_card_separates_two_variants():
    snap = meta.build(DATA)
    shared = meta.guess(["Elzette of the White Forest"], snap)
    assert {h["name"] for h in shared["hypotheses"]} == {"Pure White Forest", "White Forest Azamina"}
    assert {h["strength"] for h in shared["hypotheses"]} == {"weak"}
    found = meta.guess(["Elzette of the White Forest", "Azamina Ilia Silvia"], snap)
    best = found["hypotheses"][0]
    assert best["name"] == "White Forest Azamina" and best["strength"] == "strong"
    assert best["possible_hand_traps"] == [ASH] and found["engines"] == ["White Forest", "Azamina"]
    assert "score" not in best


def test_a_hand_trap_alone_names_no_deck_and_nothing_seen_guesses_nothing():
    snap = meta.build(DATA)
    assert meta.guess([ASH], snap)["hypotheses"] == []
    assert meta.guess([], snap)["hypotheses"] == []
    assert meta.guess(["Maliss <P> Dormouse"], None) == {
        "confirmed": ["Maliss <P> Dormouse"], "engines": ["Maliss"], "hypotheses": []}


def test_snapshot_is_validated_kept_and_aged(tmp_path):
    with pytest.raises(ValueError):
        meta.build({"decks": []})
    path = tmp_path / "meta.json"
    meta.save(meta.build(DATA), path)
    meta.save(meta.build(dict(DATA, as_of="2026-12-29")), path)
    assert meta.info(meta.load(path), date(2026, 12, 30))["age_days"] == 1
    assert meta.load(path.with_suffix(".previous.json"))["as_of"] == "2026-12-20"
    assert meta.info(meta.load(tmp_path / "none.json"), date.today())["loaded"] is False


def test_the_app_shows_their_seen_cards_and_the_snapshot_age(tmp_path, monkeypatch):
    from modules import master_duel_app as M

    monkeypatch.setattr(meta, "PATH", tmp_path / "meta.json")
    assert M.import_meta(__import__("json").dumps(DATA)).startswith("Meta snapshot of 2026-12-20 saved: 3")
    monkeypatch.setattr(M._now, "events", [{"whose": 1, "card": "", "title": "Azamina Ilia Silvia"}])
    status = M.status()
    assert status["meta"]["loaded"] and status["opponent"]["confirmed"] == ["Azamina Ilia Silvia"]
    assert status["opponent"]["hypotheses"][0]["name"] == "White Forest Azamina"


def test_asking_about_their_deck_gives_seen_cards_and_labelled_guesses(tmp_path, monkeypatch):
    from modules import master_duel_app as M

    monkeypatch.setattr(meta, "PATH", tmp_path / "meta.json")
    meta.save(meta.build(DATA))
    assert M._asked("what is my opponent's deck?", [], False)
    assert M._asked("what are they playing?", [], False)
    assert M._opponent_facts("what's my line?") == []
    monkeypatch.setattr(M._now, "events", [])
    assert "Nothing of their deck" in M._opponent_facts("what are they playing?")[0]
    monkeypatch.setattr(M._now, "events", [{"whose": 1, "card": "", "title": "Azamina Ilia Silvia"}])
    facts = " ".join(M._opponent_facts("what are they playing?"))
    assert "actually seen: Azamina Ilia Silvia" in facts and "Possibly White Forest Azamina" in facts
    assert "none of these has been seen" in facts
