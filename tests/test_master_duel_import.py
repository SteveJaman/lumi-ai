"""The card importer, on made-up records. No network."""

from datetime import date

import pytest

from modules import master_duel_app as app
from modules.master_duel import formats, knowledge
from scripts import future_sight_import as imp

TODAY = date(2026, 12, 29)


def _record(i, name, kind="Monster", ban=None, **more):
    return {"_id": str(i), "name": name, "type": kind, "banStatus": ban, **more}


RECORDS = [
    _record(1, "Maliss P White Rabbit", ban="Limited 1", race="Cyberse", attribute="DARK", level=3, atk=1,
            monsterType=["Effect"]),
    _record(2, "Maliss P White Rabbit"),                                # alternate art, no status
    _record(3, "Invented Link", race="Cyberse", attribute="LIGHT", linkRating=2, monsterType=["Link"],
            ban="Forbidden"),
    _record(4, "Invented Trap", "Trap", race="Counter", ban="Limited 2"),
]


@pytest.fixture
def db():
    db = knowledge.KnowledgeDB(":memory:")
    yield db
    db.close()


def test_import_matches_ids_and_keeps_the_strictest_limit(db):
    r = imp.run(db, RECORDS, TODAY)
    cards = db.cards()
    assert set(cards) == {"maliss_white_rabbit", "mdm_inventedlink", "mdm_inventedtrap"}
    assert not any(c["verified"] for c in cards.values())
    assert cards["mdm_inventedlink"]["subtype"] == "link" and cards["mdm_inventedlink"]["link"] == 2
    assert cards["mdm_inventedtrap"]["subtype"] == "counter"
    ban = formats.banlist_for(db.banlists(), TODAY)
    assert ban.effective == TODAY and "UNVERIFIED" in ban.source and "masterduelmeta" in ban.source
    assert {cid: v for cid, v in ban.limits.items() if cid.startswith("mdm_")} == {
        "mdm_inventedlink": 0, "mdm_inventedtrap": 2}
    assert ban.limits["maliss_white_rabbit"] == 1
    assert r["matched"] == 1 and "Maliss White Rabbit" not in r["unmatched"]
    assert ("Maliss Red Ransom", 0, 3) in r["differences"]
    assert not any(name == "Maliss White Rabbit" for name, _, _ in r["differences"])


def test_built_in_names_are_the_full_card_names(db):
    imp.run(db, [_record(1, "Cherubini, Ebon Angel of the Burning Abyss", ban="Limited 1",
                         monsterType=["Link"], linkRating=2)], TODAY)
    assert set(db.cards()) == {"cherubini"}


def test_a_verified_card_is_not_replaced_and_keeps_its_own_id(db):
    db.import_json({"source": "me", "retrieved": "2026-12-01", "cards": [
        {"id": "my_trap", "name": "Invented Trap", "kind": "trap", "subtype": "counter", "verified": True}]})
    r = imp.run(db, RECORDS, TODAY)
    assert r["kept"] == 1 and db.cards()["my_trap"]["verified"]
    assert "mdm_inventedtrap" not in db.cards()
    assert formats.banlist_for(db.banlists(), TODAY).limits["my_trap"] == 2


def _app_lists(tmp_path, monkeypatch, records):
    """The banlists the app works with after an import into its database."""
    path = tmp_path / "knowledge.db"
    monkeypatch.setattr(knowledge, "DEFAULT_PATH", path)
    db = knowledge.KnowledgeDB(path)
    try:
        imp.run(db, records, TODAY)
    finally:
        db.close()
    _, bans, info = app._database()
    assert info["local"] and not info["error"]
    return bans


def test_today_keeps_the_stricter_built_in_limit(tmp_path, monkeypatch):
    # The site already shows the next list: Eldam free, and Rabbit (made up) forbidden.
    bans = _app_lists(tmp_path, monkeypatch, [
        _record(1, "Radiant Typhoon Eldam"), _record(2, "Maliss P White Rabbit", ban="Forbidden")])
    now = formats.banlist_for(bans, TODAY)
    assert now.limits["eldam"] == 2 and now.limits["maliss_white_rabbit"] == 0
    assert now.limits["maliss_red_ransom"] == 0 and "UNVERIFIED" in now.source


def test_the_next_built_in_date_keeps_other_cards_restricted(tmp_path, monkeypatch):
    bans = _app_lists(tmp_path, monkeypatch, RECORDS)
    then = formats.banlist_for(bans, date(2027, 1, 8))
    assert then.effective == date(2027, 1, 8) and "UNVERIFIED" in then.source
    assert then.limits["mdm_inventedlink"] == 0 and then.limits["mdm_inventedtrap"] == 2
    assert then.limits["maliss_red_ransom"] == 0 and "eldam" not in then.limits


@pytest.mark.parametrize("records", [[_record(1, "Invented")], [_record(1, "Invented", ban="Banned?")]])
def test_a_reply_it_does_not_understand_imports_nothing(db, records):
    with pytest.raises(ValueError):
        imp.run(db, records, TODAY)
    assert not db.cards() and not db.banlists()


def test_fetch_reads_to_the_empty_page_and_waits_between_requests():
    pages, waits = [RECORDS[:2], RECORDS[2:], []], []
    assert imp.fetch(lambda url: pages.pop(0), waits.append) == RECORDS
    assert waits == [imp.SECONDS_BETWEEN] * 2 and imp.SECONDS_BETWEEN >= 1


def test_fetch_refuses_a_server_that_repeats_itself():
    with pytest.raises(ValueError):
        imp.fetch(lambda url: RECORDS, lambda s: None)
