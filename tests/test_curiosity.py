import random
import sqlite3

import pytest

from modules import curiosity as cu


def test_only_when_idle_long_enough_and_not_gaming():
    assert cu.should_run(idle_s=601, gaming=False) is True
    assert cu.should_run(idle_s=599, gaming=False) is False
    assert cu.should_run(idle_s=9999, gaming=True) is False


def test_only_https_to_public_hosts():
    assert cu.safe_url("https://example.com/page") is True
    assert cu.safe_url("http://example.com") is False
    assert cu.safe_url("https://localhost/x") is False
    assert cu.safe_url("https://192.168.1.10/") is False
    assert cu.safe_url("https://127.0.0.1/") is False
    assert cu.safe_url("https://printer.local/") is False
    assert cu.safe_url("not a url") is False


def test_topics_come_from_the_pool_and_an_empty_pool_gives_none():
    assert cu.pick_topic(["robotics"], random.Random(1)) == "robotics"
    assert cu.pick_topic([], random.Random(1)) is None


def test_a_pass_keeps_only_safe_results_and_caps_the_count(tmp_path):
    store = cu.CuriosityStore(str(tmp_path / "c.db"))
    hits = [{"url": "https://a.example/1", "snippet": "one"},
            {"url": "http://bad.example/", "snippet": "not https"},
            {"url": "https://b.example/2", "snippet": "two"},
            {"url": "https://c.example/3", "snippet": "three"}]
    kept = cu.run_once(store, ["robotics"], lambda q: hits, now=100.0, rng=random.Random(0))
    assert kept == cu.MAX_NOTES_PER_RUN
    rows = store.unsurfaced()
    assert all(r["url"].startswith("https://") for r in rows) and len(rows) == 2


def test_discoveries_are_tagged_and_unsurfaced_until_mentioned(tmp_path):
    store = cu.CuriosityStore(str(tmp_path / "c.db"))
    store.add("chess", "a note", "https://x.example", 5.0)
    rows = store.unsurfaced()
    assert len(rows) == 1
    store.mark_surfaced([rows[0]["id"]])
    assert store.unsurfaced() == []
    raw = store._conn.execute("SELECT source FROM discoveries").fetchone()[0]
    assert raw == "idle_curiosity"


def test_old_schema_db_migrates_rows_to_lumi(tmp_path):
    p = str(tmp_path / "old.db")
    con = sqlite3.connect(p)
    con.execute("CREATE TABLE discoveries (id INTEGER PRIMARY KEY, topic TEXT, note TEXT, url TEXT,"
                " source TEXT NOT NULL DEFAULT 'idle_curiosity', surfaced INTEGER NOT NULL DEFAULT 0,"
                " timestamp REAL NOT NULL)")
    con.execute("INSERT INTO discoveries (topic, note, url, timestamp) VALUES ('t', 'n', 'https://x.example', 1.0)")
    con.commit()
    con.close()
    store = cu.CuriosityStore(p)
    cu.CuriosityStore(p)                       # idempotent second open
    rows = store.unsurfaced()
    assert len(rows) == 1 and rows[0]["persona"] == "lumi"


def test_add_rejects_unknown_persona(tmp_path):
    store = cu.CuriosityStore(str(tmp_path / "c.db"))
    with pytest.raises(ValueError):
        store.add("t", "n", "https://x.example", 1.0, persona="nobody")


def test_unsurfaced_owner_filter_and_none_returns_all(tmp_path):
    store = cu.CuriosityStore(str(tmp_path / "c.db"))
    store.add("a", "lumi note", "https://x.example", 1.0)
    store.add("b", "lux note", "https://y.example", 2.0, persona="lux")
    assert {r["persona"] for r in store.unsurfaced()} == {"lumi", "lux"}
    assert [r["topic"] for r in store.unsurfaced(persona="lux")] == ["b"]
    assert [r["topic"] for r in store.unsurfaced(persona="lumi")] == ["a"]


def test_run_once_passes_persona_and_pending_cue_filters(tmp_path, monkeypatch):
    store = cu.CuriosityStore(str(tmp_path / "c.db"))
    cu.run_once(store, ["x"], lambda q: [{"url": "https://a.example/1", "snippet": "lux fact"}],
                now=1.0, rng=random.Random(0), persona="lux")
    store.add("m", "lumi fact", "https://b.example", 2.0)
    monkeypatch.setattr(cu, "shared_store", lambda: store)
    cue = cu.pending_cue(persona="lux")
    assert "lux fact" in cue and "lumi fact" not in cue
    assert "lumi fact" in cu.pending_cue(persona="lumi")
    assert cu.pending_cue(persona="lux") == ""
