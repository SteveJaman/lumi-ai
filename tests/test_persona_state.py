import json
import os

import pytest

from modules import persona_state as ps


@pytest.fixture(autouse=True)
def paths(tmp_path, monkeypatch):
    monkeypatch.setattr(ps, "STATE_DIR", str(tmp_path / "persona_state"))
    monkeypatch.setattr(ps, "SHADOW_STATE_PATH", str(tmp_path / "shadow_state.json"))
    monkeypatch.setattr(ps, "TEMPORAL_PATH", str(tmp_path / "temporal_buffer.json"))
    return tmp_path


def test_defaults_without_file():
    st = ps.load("lumi")
    assert st["schema_version"] == ps.SCHEMA_VERSION == 1
    assert st["persona"] == "lumi" and st["goals"] == []
    row = st["tom"]["lux"]
    assert (row["trust"], row["annoyance"], row["jealousy"]) == (0.6, 0.2, 0.2)
    assert row["intent"] == "ignore" and "lumi" not in st["tom"]


def test_unknown_persona_raises():
    with pytest.raises(ValueError):
        ps.load("nobody")


def test_save_roundtrip_atomic_and_backup(paths):
    st = ps.load("lux")
    st["mood"] = "smug"
    st["goals"] = ["win"]
    ps.save("lux", st)
    p = ps.path_for("lux")
    assert os.path.exists(p) and not os.path.exists(p + ".bak")
    assert not [f for f in os.listdir(os.path.dirname(p)) if f.endswith(".tmp")]
    st["mood"] = "bored"
    ps.save("lux", st)
    assert json.load(open(p + ".bak"))["mood"] == "smug"
    assert ps.load("lux")["mood"] == "bored"
    assert ps.load("lux")["goals"] == ["win"]


def test_rollback(paths):
    st = ps.load("lux")
    st["mood"] = "a"
    ps.save("lux", st)
    st["mood"] = "b"
    ps.save("lux", st)
    assert ps.rollback("lux") is True
    assert ps.load("lux")["mood"] == "a"
    assert ps.rollback("lumi") is False


def test_corrupt_file_never_fails():
    os.makedirs(ps.STATE_DIR)
    open(ps.path_for("lux"), "w").write("{not json")
    assert ps.load("lux")["tom"]["lumi"]["trust"] == 0.6


def test_clamping_on_load_and_update():
    os.makedirs(ps.STATE_DIR)
    json.dump({"tom": {"lumi": {"trust": 5, "annoyance": -2, "jealousy": "x"}}},
              open(ps.path_for("lux"), "w"))
    row = ps.load("lux")["tom"]["lumi"]
    assert row["trust"] == 1.0 and row["annoyance"] == 0.0 and row["jealousy"] == 0.2
    r = ps.update_tom("lux", "lumi", trust=0.5, annoyance=-0.5)
    assert r["trust"] == 1.0 and r["annoyance"] == 0.0


def test_update_tom_recomputes_intent_and_persists():
    r = ps.update_tom("lumi", "lux", annoyance=0.5, expected_reaction="will gloat")
    assert r["annoyance"] == pytest.approx(0.7) and r["intent"] == "provoke" and r["updated"]
    again = ps.load("lumi")["tom"]["lux"]
    assert again["intent"] == "provoke" and again["expected_reaction"] == "will gloat"


def test_update_tom_rejects_self():
    with pytest.raises(ValueError):
        ps.update_tom("lumi", "lumi", trust=0.1)


def test_intent_thresholds():
    def st(t, a):
        return {"tom": {"lux": {"trust": t, "annoyance": a}}}
    assert ps.intent_for(st(0.5, 0.61), "lux") == "provoke"
    assert ps.intent_for(st(0.5, 0.6), "lux") == "ignore"
    assert ps.intent_for(st(0.71, 0.29), "lux") == "comfort"
    assert ps.intent_for(st(0.7, 0.2), "lux") == "ignore"
    assert ps.intent_for(st(0.9, 0.3), "lux") == "ignore"
    assert ps.intent_for(st(0.9, 0.8), "lux") == "provoke"
    assert ps.intent_for({}, "lux") == "ignore"


def test_turn_bias_shapes():
    b = ps.turn_bias("lumi", "lux")
    assert set(b["turn_type_weights"]) == {"snipe", "backchannel", "monologue", "reply"}
    assert set(b["target_weights"]) == {"User", "Lux"}
    assert b["target_weights"]["User"] > b["target_weights"]["Lux"]       # ignore
    ps.update_tom("lumi", "lux", annoyance=0.6)
    b = ps.turn_bias("lumi", "lux")
    w = b["turn_type_weights"]
    assert w["snipe"] == max(w.values()) and b["target_weights"]["Lux"] > b["target_weights"]["User"]
    ps.update_tom("lumi", "lux", annoyance=-1.0, trust=0.5)
    b = ps.turn_bias("lumi", "lux")
    w = b["turn_type_weights"]
    assert w["reply"] == max(w.values()) and b["target_weights"]["Lux"] > b["target_weights"]["User"]
    assert all(v > 0 for v in w.values())


def test_nudge_insult_at_her():
    r = ps.nudge_from_line("lumi", "lux", "You're so stupid and annoying", "lumi")
    assert r["annoyance"] == pytest.approx(0.35) and r["trust"] == pytest.approx(0.5)


def test_nudge_praise_at_her():
    r = ps.nudge_from_line("lumi", "lux", "Thanks, that was great", "Lumi")
    assert r["trust"] == pytest.approx(0.68) and r["annoyance"] == pytest.approx(0.15)


def test_nudge_not_aimed_at_her_ignored():
    r = ps.nudge_from_line("lumi", "lux", "you idiot", "user")
    assert r["annoyance"] == 0.2 and r["trust"] == 0.6


def test_nudge_user_praises_partner_raises_jealousy():
    r = ps.nudge_from_line("lumi", "lux", "Lux, you were amazing today", "lux", speaker="user")
    assert r["jealousy"] == pytest.approx(0.32)
    r2 = ps.nudge_from_line("lumi", "lux", "great job Lumi", "lumi", speaker="user")
    assert r2["jealousy"] == pytest.approx(0.29)


def test_nudge_neutral_line_no_write(paths):
    ps.nudge_from_line("lumi", "lux", "the weather is fine", "lumi")
    assert not os.path.exists(ps.path_for("lumi"))


def test_prompt_line():
    ps.update_tom("lumi", "lux", annoyance=0.5, trust=-0.2)
    line = ps.prompt_line("lumi", "lux")
    assert line == "[How you feel about Lux: annoyed (0.7), trust 0.4; you mean to provoke her]"
    assert "comfort" in (ps.update_tom("lux", "lumi", trust=0.3, annoyance=-0.1) and ps.prompt_line("lux", "lumi"))
    assert ps.prompt_line("lux", "lumi").startswith("[How you feel about Lumi: fond")


def test_legacy_fallback_lux(paths):
    json.dump({"active": True, "voice": "abc"}, open(ps.SHADOW_STATE_PATH, "w"))
    json.dump([{"gist": "old", "her": "bored"}, {"gist": "dinner plans", "her": "annoyance"}],
              open(ps.TEMPORAL_PATH, "w"))
    st = ps.load("lux")
    assert st["mood"] == "annoyance" and st["last_topic"] == "dinner plans"
    assert "voice" in st["legacy"]["keys"]
    assert "abc" not in json.dumps(st)
    assert not os.path.exists(ps.path_for("lux"))
    assert ps.load("lumi")["mood"] == ""
    open(ps.TEMPORAL_PATH, "w").write("garbage")
    assert ps.load("lux")["mood"] == ""     # never fails


def test_migrate_dry_run_writes_nothing(paths):
    json.dump([{"gist": "g", "her": "smug"}], open(ps.TEMPORAL_PATH, "w"))
    rep = ps.migrate(dry_run=True)
    assert set(rep) == {"lumi", "lux"}
    assert rep["lux"]["action"] == "create" and any("mood" in c for c in rep["lux"]["changes"])
    assert not os.path.exists(ps.STATE_DIR)


def test_migrate_writes_and_is_idempotent(paths):
    json.dump([{"gist": "g", "her": "smug"}], open(ps.TEMPORAL_PATH, "w"))
    ps.migrate(dry_run=False)
    assert os.path.exists(ps.path_for("lux")) and os.path.exists(ps.path_for("lumi"))
    assert ps.load("lux")["mood"] == "smug"
    rep = ps.migrate(dry_run=True)
    assert all(r["action"] == "unchanged" for r in rep.values())


def test_migrate_upgrades_old_schema_with_backup(paths):
    os.makedirs(ps.STATE_DIR)
    json.dump({"schema_version": 0, "mood": "x"}, open(ps.path_for("lumi"), "w"))
    assert ps.migrate()["lumi"]["action"] == "update"
    ps.migrate(dry_run=False)
    assert json.load(open(ps.path_for("lumi") + ".bak"))["schema_version"] == 0
    assert json.load(open(ps.path_for("lumi")))["schema_version"] == 1
    assert ps.rollback("lumi") and json.load(open(ps.path_for("lumi")))["schema_version"] == 0
