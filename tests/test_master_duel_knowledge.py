"""Card database schema 2, format legality and the two-source import. Every card is made up. No network."""

import json
import sqlite3
from datetime import date

import pytest

from modules import master_duel_app as app
from modules.master_duel import formats, knowledge, rules
from scripts import future_sight_import as imp

TODAY = date(2026, 12, 29)


def _entry(password, name, konami_id, in_formats=("TCG", "OCG", "Master Duel"), kind="Effect Monster",
           bans=None, **more):
    entry = {"id": password, "name": name, "type": kind, "desc": f"Invented text of {name}.", "race": "Cyberse",
             "misc_info": [{"konami_id": konami_id, "formats": list(in_formats), "tcg_date": "2025-01-02",
                            "ocg_date": "2024-10-03"}],
             "card_images": [{"image_url": "unused"}], **more}
    if bans:
        entry["banlist_info"] = bans
    return entry


ENTRIES = [
    _entry(11, "Invented Alpha", 101, attribute="DARK", level=4, atk=1, scale=5,
           bans={"ban_tcg": "Forbidden", "ban_ocg": "Semi-Limited"}),
    _entry(12, "Invented Beta", 102, kind="Link Monster", linkval=2, linkmarkers=["Top", "Bottom"]),
    _entry(13, "Invented Paper Only", 103, in_formats=("TCG", "OCG")),
    _entry(14, "Invented Skill", 104, kind="Skill Card"),
]
VECTOR = {"date": "2026-12-10", "regulation": {"101": 1, "102": 0, "999": 0}}


@pytest.fixture
def db():
    db = knowledge.KnowledgeDB(":memory:")
    yield db
    db.close()


@pytest.fixture
def local(tmp_path, monkeypatch):
    path = tmp_path / "knowledge.db"
    monkeypatch.setattr(knowledge, "DEFAULT_PATH", path)
    monkeypatch.setattr(app, "_loaded", (None, None))
    return path


def _old_database(path):
    old = sqlite3.connect(path)
    with old:
        old.execute("CREATE TABLE cards (id TEXT PRIMARY KEY, status TEXT NOT NULL, data TEXT NOT NULL, "
                    "problems TEXT NOT NULL, source TEXT NOT NULL, retrieved TEXT NOT NULL)")
        old.execute("CREATE TABLE banlists (effective TEXT PRIMARY KEY, limits TEXT NOT NULL, "
                    "source TEXT NOT NULL, retrieved TEXT NOT NULL)")
        card = {"id": "old_card", "name": "Invented Old", "kind": "trap", "verified": False}
        old.execute("INSERT INTO cards VALUES ('old_card', 'descriptive', ?, '[]', 'me', '2026-01-01')",
                    (json.dumps(card),))
        old.execute("INSERT INTO banlists VALUES ('2026-01-01', '{\"old_card\": 1}', 'me', '2026-01-01')")
        old.execute("PRAGMA user_version = 1")
    old.close()


def test_schema_1_is_upgraded_in_place(tmp_path):
    path = tmp_path / "old.db"
    _old_database(path)
    for _ in range(2):                  # the second open finds it upgraded
        db = knowledge.KnowledgeDB(path)
        try:
            assert db.db.execute("PRAGMA user_version").fetchone()[0] == knowledge.SCHEMA_VERSION == 2
            assert db.cards()["old_card"]["name"] == "Invented Old"
            assert db.find("invented old") == ["old_card"]
            [ban] = db.banlists("md")
            assert ban.limits == {"old_card": 1} and not db.banlists("tcg")
            assert db.details("old_card") is None
        finally:
            db.close()


def test_name_queries_use_the_index(db):
    plan = db.db.execute("EXPLAIN QUERY PLAN SELECT id FROM cards WHERE name_key = ?", ("x",)).fetchall()
    assert "cards_name" in str(plan)


def test_the_two_sources_fill_every_format(db):
    r = imp.run_sources(db, {"data": ENTRIES}, VECTOR, TODAY)
    alpha, paper = "card_inventedalpha", "card_inventedpaperonly"
    assert set(db.cards()) == {alpha, "card_inventedbeta", paper} and r["skipped"] == 1
    d = db.details(alpha)
    assert (d["konami_id"], d["password"]) == (101, 11)
    assert (d["md"], d["ocg"], d["tcg"]) == (True, True, True)
    assert (d["ocg_date"], d["tcg_date"], d["md_date"]) == ("2024-10-03", "2025-01-02", None)
    assert d["data"]["scale"] == 5 and "card_images" not in d["data"]
    assert db.details(paper)["md"] is False
    beta = db.cards()["card_inventedbeta"]
    assert beta["subtype"] == "link" and beta["link"] == 2 and "arrows" not in beta
    [md] = [b for b in db.banlists("md") if b.effective == date(2026, 12, 10)]
    assert md.limits == {alpha: 1, "card_inventedbeta": 0} and "UNVERIFIED" in md.source
    assert r["unmapped"] == 1
    [tcg], [ocg] = db.banlists("tcg"), db.banlists("ocg")
    assert tcg.effective == ocg.effective == TODAY and tcg.limits == {alpha: 0} and ocg.limits == {alpha: 2}
    assert db.coverage() == {"descriptive": 3, "executable": 0, "md": 2, "ocg": 3, "tcg": 3}


def test_later_built_in_lists_keep_other_cards_restricted(db):
    imp.run_sources(db, {"data": ENTRIES}, VECTOR, TODAY)
    then = formats.banlist_for(db.banlists("md"), date(2027, 1, 8))
    assert then.effective == date(2027, 1, 8)
    assert then.limits["card_inventedbeta"] == 0 and then.limits["maliss_red_ransom"] == 0


def test_history_is_kept(db):
    imp.run_sources(db, {"data": ENTRIES}, VECTOR, TODAY)
    imp.run_sources(db, {"data": ENTRIES}, {"date": "2027-02-01", "regulation": {"101": 2}}, date(2027, 2, 2))
    md = {b.effective.isoformat(): b.limits for b in db.banlists("md")}
    assert md["2026-12-10"]["card_inventedbeta"] == 0 and md["2027-02-01"] == {"card_inventedalpha": 2}
    assert len(db.banlists("tcg")) == 2


def test_a_verified_card_keeps_its_rules_and_gets_the_details(db):
    db.import_json({"source": "me", "retrieved": "2026-12-01", "cards": [
        {"id": "mine", "name": "Invented Alpha", "kind": "monster", "level": 4, "verified": True}]})
    imp.run_sources(db, {"data": ENTRIES}, VECTOR, TODAY)
    assert db.cards()["mine"]["verified"] and db.details("mine")["konami_id"] == 101
    assert db.coverage()["executable"] == 1 and db.coverage()["descriptive"] == 2


@pytest.mark.parametrize("cards, vector", [
    ({"data": []}, VECTOR),
    ({"error": "no"}, VECTOR),
    ({"data": [_entry(1, "Invented", 101, in_formats=("TCG",))]}, VECTOR),
    ({"data": ENTRIES}, {"date": "2026-12-10", "regulation": {}}),
    ({"data": ENTRIES}, {"date": "soon", "regulation": {"101": 1}}),
    ({"data": ENTRIES}, {"date": "2026-12-10", "regulation": {"101": 3}}),
    ({"data": ENTRIES}, {"date": "2026-12-10", "regulation": {"999": 0}}),
    ({"data": [_entry(1, "Invented", 101, bans={"ban_tcg": "Gone"})]}, VECTOR),
])
def test_a_bad_reply_keeps_the_last_snapshot(db, cards, vector):
    imp.run_sources(db, {"data": ENTRIES}, VECTOR, TODAY)
    before = (db.cards(), db.banlists("md"), db.banlists("tcg"), db.coverage())
    with pytest.raises(ValueError):
        imp.run_sources(db, cards, vector, TODAY)
    assert (db.cards(), db.banlists("md"), db.banlists("tcg"), db.coverage()) == before


def test_fetch_sources_asks_twice_and_waits_between():
    asked, waits = [], []
    replies = [{"data": ENTRIES}, VECTOR]
    got = imp.fetch_sources(lambda url: asked.append(url) or replies.pop(0), waits.append)
    assert got == ({"data": ENTRIES}, VECTOR)
    assert asked == [imp.CARDS_URL, imp.MD_LIST_URL] and waits == [imp.SECONDS_BETWEEN]


def test_saved_files_can_be_imported_without_the_network(tmp_path, monkeypatch, capsys):
    def no_network(*a, **k):
        raise AssertionError("asked the network")

    monkeypatch.setattr(imp.urllib.request, "urlopen", no_network)
    cards, ban, path = tmp_path / "cards.json", tmp_path / "ban.json", tmp_path / "out.db"
    cards.write_text(json.dumps({"data": ENTRIES}), encoding="utf-8")
    ban.write_text(json.dumps(VECTOR), encoding="utf-8")
    imp.main(["--db", str(path), "--cards-file", str(cards), "--banlist-file", str(ban)])
    assert "3 cards" in capsys.readouterr().out
    db = knowledge.KnowledgeDB(path)
    try:
        assert db.coverage()["md"] == 2
    finally:
        db.close()
    with pytest.raises(SystemExit):
        imp.main(["--db", str(path), "--cards-file", str(cards)])


def _imported(path):
    db = knowledge.KnowledgeDB(path)
    try:
        imp.run_sources(db, {"data": ENTRIES}, VECTOR, TODAY)
    finally:
        db.close()


def test_the_app_looks_cards_up_without_loading_them_all(local):
    _imported(local)
    cards, _, info = app._database()
    assert not info["error"] and info["schema"] == 2
    assert app._find(cards, "Invented Beta") == "card_inventedbeta"
    assert app._find(cards, "Nothing Like It") is None
    assert not cards.loaded("card_inventedalpha")
    assert cards["card_inventedalpha"]["name"] == "Invented Alpha" and cards.loaded("card_inventedalpha")
    assert "card_inventedbeta" in cards and cards.get("nothing") is None
    asked = []
    read, cards._read = cards._read, lambda *a: asked.append(a) or read(*a)
    assert cards.get("nothing") is None and not asked       # a miss is remembered
    cards._read = read
    assert len(cards) == len(list(cards)) == info["cards"]
    assert {c["name"] for _, c in cards.items()} >= {"Invented Alpha", "Invented Paper Only"}
    assert info["coverage"]["descriptive"] == info["cards"] - info["verified"]
    assert info["coverage"]["executable"] == info["verified"] > 0
    assert rules.supported(cards, "maliss_white_rabbit")


def test_master_duel_validation_rejects_unavailable_and_reports_unknown(local):
    _imported(local)
    cards = app._database()[0]
    lists = [formats.Banlist.make("2026-12-10", {"card_inventedbeta": 0})]
    main = ["card_inventedpaperonly", "maliss_white_rabbit"]
    r = formats.validate_deck(main, ["card_inventedbeta"], cards, lists, TODAY)
    assert "card_inventedpaperonly: not available in Master Duel" in r["errors"]
    assert "card_inventedbeta: 1 copies, limit 0" in r["errors"]
    assert "maliss_white_rabbit: Master Duel availability or limit unknown" in r["warnings"]
    assert not any("maliss_white_rabbit" in e for e in r["errors"])
    assert not any(e.startswith("card_inventedbeta: Master Duel") for e in r["warnings"] + r["errors"])
