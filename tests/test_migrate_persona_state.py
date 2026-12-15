import importlib.util
import json
import os

import pytest

from modules import persona_registry, persona_state

_SCRIPT = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))),
                       "scripts", "migrate_persona_state.py")
_spec = importlib.util.spec_from_file_location("migrate_persona_state_cli", _SCRIPT)
cli = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(cli)


@pytest.fixture(autouse=True)
def paths(tmp_path, monkeypatch):
    monkeypatch.setattr(persona_state, "STATE_DIR", str(tmp_path / "persona_state"))
    monkeypatch.setattr(persona_state, "SHADOW_STATE_PATH", str(tmp_path / "shadow.json"))
    monkeypatch.setattr(persona_state, "TEMPORAL_PATH", str(tmp_path / "temporal.json"))
    return tmp_path


def _files():
    d = persona_state.STATE_DIR
    return sorted(os.listdir(d)) if os.path.isdir(d) else []


def test_dry_run_writes_nothing_lists_personas(capsys):
    assert cli.main([]) == 0
    out = capsys.readouterr().out
    assert "DRY RUN" in out
    for pid in persona_registry.ids():
        assert f"{pid}: create" in out
    assert _files() == []


def test_apply_creates_files(capsys):
    assert cli.main(["--apply"]) == 0
    for pid in persona_registry.ids():
        assert os.path.exists(persona_state.path_for(pid))


def test_second_dry_run_unchanged(capsys):
    cli.main(["--apply"])
    capsys.readouterr()
    assert cli.main(["--json"]) == 0
    data = json.loads(capsys.readouterr().out)
    assert all(r["action"] == "unchanged" for r in data["report"].values())


def test_backup_and_rollback_lux(capsys):
    cli.main(["--apply"])
    path = persona_state.path_for("lux")
    with open(path, encoding="utf-8") as fh:
        original = fh.read()
    st = persona_state.load("lux")
    st["mood"] = "changed"
    persona_state.save("lux", st)
    assert os.path.exists(path + ".bak")
    capsys.readouterr()
    assert cli.main(["--rollback", "lux"]) == 0
    assert "lux: restored" in capsys.readouterr().out
    with open(path, encoding="utf-8") as fh:
        assert fh.read() == original


def test_rollback_all_without_backups(capsys):
    assert cli.main(["--rollback", "all"]) == 0
    out = capsys.readouterr().out
    for pid in persona_registry.ids():
        assert f"{pid}: no backup" in out


def test_json_parses(capsys):
    assert cli.main(["--json"]) == 0
    data = json.loads(capsys.readouterr().out)
    assert data["mode"] == "dry-run"
    assert set(data["report"]) == set(persona_registry.ids())


def test_bad_arguments_return_2(capsys):
    assert cli.main(["--bogus"]) == 2
    assert cli.main(["--apply", "--rollback", "lux"]) == 2
    assert cli.main(["--rollback", "nobody"]) == 2
