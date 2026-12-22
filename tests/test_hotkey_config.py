"""Settings -> Hotkeys: defaults, saved overrides, validation, locked keys, rollback and the host-only guard.
The config file is pointed at a temp folder, so the real data/hotkeys.json is never touched."""

import json
from types import SimpleNamespace

import pytest

from modules import hotkey_config as hc


@pytest.fixture
def cfg(tmp_path, monkeypatch):
    monkeypatch.setattr(hc, "PATH", str(tmp_path / "hotkeys.json"))
    monkeypatch.delenv("LUMI_PUSH_TO_TALK", raising=False)
    return tmp_path / "hotkeys.json"


def test_defaults_when_no_file(cfg):
    eff = hc.load()
    assert eff["bindings"]["mute_and_stop"] == "<ctrl>+<alt>+m"
    assert eff["bindings"]["swap_persona"] == "<ctrl>+<alt>+s"
    assert eff["bindings"]["push_to_talk"] == "<ctrl>+<alt>+p"
    assert eff["bindings"]["mic_toggle"] == "\\"
    assert eff["bindings"]["screen_lasso"] == "<alt>+<shift>+c"


def test_a_broken_file_falls_back_to_defaults(cfg):
    cfg.write_text("{not json", encoding="utf-8")
    assert hc.load()["bindings"]["mute_and_stop"] == "<ctrl>+<alt>+m"


def test_saved_override_is_persisted_and_normalized(cfg):
    ok, problems = hc.save({"mute_and_stop": "Ctrl+Shift+M"})
    assert ok and problems == []
    assert json.loads(cfg.read_text())["mute_and_stop"] == "<ctrl>+<shift>+m"
    assert hc.load()["bindings"]["mute_and_stop"] == "<ctrl>+<shift>+m"


def test_push_to_talk_enabled_flag_persists(cfg):
    hc.save({}, {"push_to_talk": False})
    assert hc.load()["enabled"]["push_to_talk"] is False


def test_normalize_accepts_common_spellings():
    assert hc.normalize("Ctrl+Alt+M") == "<ctrl>+<alt>+m"
    assert hc.normalize("alt+shift+c") == "<alt>+<shift>+c"
    assert hc.normalize("\\") == "\\"
    assert hc.normalize("Ctrl+Ctrl+M") is None
    assert hc.normalize("Ctrl+Hyper+M") is None
    assert hc.normalize("") is None


@pytest.mark.parametrize("bare", ["a", "7", "Space", "Enter", "Tab", "Backspace", "Esc"])
def test_bare_typing_and_navigation_keys_are_refused(cfg, bare):
    ok, problems = hc.save({"mute_and_stop": bare})
    assert not ok
    assert any(p["code"] in ("bare", "invalid") for p in problems)
    assert not cfg.exists()


def test_a_bare_backslash_is_allowed_only_for_mic_toggle(cfg):
    assert hc.save({"mic_toggle": "\\"})[0] is True
    ok, problems = hc.save({"mute_and_stop": "\\"})
    assert not ok and problems[0]["code"] == "bare"


def test_duplicate_combos_are_refused_with_a_409_code(cfg):
    ok, problems = hc.save({"swap_persona": "<ctrl>+<alt>+m"})   # mute_and_stop already has it
    assert not ok
    assert any(p["code"] == "duplicate" for p in problems)


def test_a_duplicate_with_a_read_only_key_is_refused(cfg):
    ok, problems = hc.save({"screen_lasso": "<alt>+<space>"})     # the Island shortcut's key
    assert not ok
    assert any(p["code"] == "duplicate" for p in problems)


def test_emergency_halt_is_locked(cfg):
    ok, problems = hc.save({"double_esc": "<ctrl>+<alt>+x"})
    assert not ok
    assert problems[0]["action"] == "double_esc" and problems[0]["code"] == "locked"
    rows = {r["action"]: r for r in hc.describe()}
    assert rows["double_esc"]["locked"] is True and rows["double_esc"]["readonly"] is True


def test_unknown_action_is_refused(cfg):
    ok, problems = hc.save({"launch_missiles": "<ctrl>+<alt>+x"})
    assert not ok and problems[0]["code"] == "invalid"


def test_reset_one_action_keeps_the_others(cfg):
    hc.save({"mute_and_stop": "<ctrl>+<shift>+m", "swap_persona": "<ctrl>+<shift>+s"})
    hc.reset(["mute_and_stop"])
    eff = hc.load()["bindings"]
    assert eff["mute_and_stop"] == "<ctrl>+<alt>+m"
    assert eff["swap_persona"] == "<ctrl>+<shift>+s"


def test_reset_all_returns_to_defaults(cfg):
    hc.save({"mute_and_stop": "<ctrl>+<shift>+m"})
    hc.reset(None)
    assert hc.load()["bindings"] == hc.defaults()


def test_a_rejected_save_writes_nothing(cfg):
    hc.save({"mute_and_stop": "<ctrl>+<shift>+m"})
    before = cfg.read_text()
    hc.save({"mute_and_stop": "a"})
    assert cfg.read_text() == before


# ---- live reload and rollback -----------------------------------------------------------------
def test_ctrl_alt_reload_rolls_back_when_the_new_keys_do_not_register(cfg, monkeypatch):
    from modules import voice_hotkey as vh
    pytest.importorskip("pynput", reason="keys need pynput to build")
    hc.save({"mute_and_stop": "<ctrl>+<shift>+m"})
    old = vh.CtrlAltHotkeys(None, bindings=hc.load())
    monkeypatch.setattr(vh, "_ctrl_alt", old)
    calls = []

    def fake_start(self):
        calls.append(self)
        return False          # the new listener refuses; the old one is restarted

    monkeypatch.setattr(vh.CtrlAltHotkeys, "start", fake_start)
    msg = vh.reload_ctrl_alt()
    assert "old ones are back" in msg
    assert vh._ctrl_alt is old


# ---- host-only guard on the routes ----------------------------------------------------------
def _fake_server(is_local, origin_ok=True, user=True):
    from modules import socketIO
    srv = SimpleNamespace(
        _is_local=lambda req: is_local,
        _origin_ok=lambda req: origin_ok,
        _current_user=lambda req: user,
    )
    srv._hotkeys_guard = lambda req: socketIO.SocketIOServer._hotkeys_guard(srv, req)
    return srv


def test_remote_callers_are_refused(cfg):
    srv = _fake_server(is_local=False)
    resp = srv._hotkeys_guard(object())
    assert resp is not None and resp.status == 403


def test_bad_origin_is_refused(cfg):
    srv = _fake_server(is_local=True, origin_ok=False)
    assert srv._hotkeys_guard(object()).status == 403


def test_signed_out_is_refused(cfg):
    srv = _fake_server(is_local=True, user=None)
    assert srv._hotkeys_guard(object()).status == 401


def test_the_owner_on_this_pc_passes(cfg):
    srv = _fake_server(is_local=True)
    assert srv._hotkeys_guard(object()) is None


def test_the_mic_key_is_written_the_way_its_listener_reads_it():
    """Saved combos look like "<ctrl>+<alt>+k"; the keyboard module refuses the angle brackets."""
    from modules import mic_input
    seen = []
    mic = SimpleNamespace(_listener_key=mic_input.MicInput._listener_key, toggle_mic=lambda: None)
    fake = SimpleNamespace(add_hotkey=lambda key, fn: seen.append(key) or key, remove_hotkey=lambda h: None)
    real, mic_input.keyboard = mic_input.keyboard, fake
    try:
        for combo in ("<ctrl>+<alt>+k", "<ctrl>+<f8>", "\\"):
            assert mic_input.MicInput.reload_mute_key(mic, combo) == "applied"
    finally:
        mic_input.keyboard = real
    assert seen == ["ctrl+alt+k", "ctrl+f8", "\\"]


def test_the_page_lists_every_shortcut_once():
    """web/hotkeys_page.js groups the changeable ones by name; the rest land in "Fixed shortcuts"."""
    import re
    from pathlib import Path
    src = (Path(__file__).resolve().parent.parent / "web" / "hotkeys_page.js").read_text(encoding="utf-8")
    groups = src.split("const GROUPS = [", 1)[1].split("\n];", 1)[0]
    listed = re.findall(r"'([a-z]+_[a-z_]+)'", groups)
    assert sorted(listed) == sorted(a for a, m in hc.ACTIONS.items() if not m.get("readonly"))


def test_changing_a_shortcut_keeps_the_push_to_talk_switch(cfg):
    assert hc.save({}, {"push_to_talk": True})[0]
    assert hc.save({"mute_and_stop": "<ctrl>+<alt>+<f8>"})[0]
    assert hc.load()["enabled"]["push_to_talk"] is True
    assert hc.save({}, {"push_to_talk": False})[0]
    assert hc.load()["enabled"]["push_to_talk"] is False
