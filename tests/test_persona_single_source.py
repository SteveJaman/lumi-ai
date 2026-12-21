"""/api/status chat_mode resolves through personas.mode_for_status (one source)."""
import json

import pytest

from modules import personas, shadow, socketIO


@pytest.fixture
def store(tmp_path, monkeypatch):
    monkeypatch.setattr(personas, "STORE_PATH", str(tmp_path / "personas.json"))
    monkeypatch.setattr(shadow, "STATE_PATH", str(tmp_path / "shadow_state.json"))
    monkeypatch.setenv("LUMI_SHADOW", "1")
    monkeypatch.setenv("LUMI_PERSONAS", "1")
    monkeypatch.setattr(shadow, "_apply_look", lambda on: None)
    return tmp_path


def _custom(tmp_path, active="nova"):
    (tmp_path / "personas.json").write_text(
        json.dumps({"active": active, "custom": [{"id": "nova", "name": "Nova"}]}), encoding="utf-8")


def test_no_custom_shadow_off_unchanged(store):
    assert socketIO._chat_mode() == "lumi" == shadow.mode()


def test_custom_active_reported(store):
    _custom(store)
    assert shadow.mode() == "lumi"
    assert socketIO._chat_mode() == "nova" == personas.mode_for_status()


def test_lux_on_unchanged(store):
    _custom(store)
    (store / "shadow_state.json").write_text(json.dumps({"active": True}), encoding="utf-8")
    assert socketIO._chat_mode() == "shadow" == shadow.mode()


def test_duo_unchanged(store):
    _custom(store)
    (store / "shadow_state.json").write_text(json.dumps({"duo": True}), encoding="utf-8")
    assert socketIO._chat_mode() == "duo" == shadow.mode()
