"""Static checks for the minimized voice bubble (Tauri window, page, commands, island hook)."""
import json
from pathlib import Path

ISL = Path(__file__).resolve().parent.parent / "island"


def _t(p):
    return (ISL / p).read_text(encoding="utf-8")


def test_bubble_window_configured():
    conf = json.loads(_t("src-tauri/tauri.conf.json"))
    win = {w["label"]: w for w in conf["app"]["windows"]}
    assert win["bubble"]["alwaysOnTop"] is True
    assert win["bubble"]["visible"] is False
    assert win["bubble"]["url"] == "bubble.html"


def test_capability_lists_bubble():
    cap = json.loads(_t("src-tauri/capabilities/default.json"))
    assert "bubble" in cap["windows"]
    assert cap["permissions"] == ["core:default"]


def test_bubble_page_files():
    assert (ISL / "src/bubble.html").exists()
    js = _t("src/bubble.js")
    assert "voice_state" in js and "prefers-reduced-motion" in js


def test_main_rs_registers_bubble_commands():
    rs = _t("src-tauri/src/main.rs")
    handler = rs[rs.index("generate_handler!"):]
    for name in ("bubble_show", "bubble_expand", "bubble_drag_begin", "bubble_drag_end"):
        assert f"fn {name}" in rs
        assert name in handler


def test_island_js_hooks_voice_state():
    js = _t("src/island.js")
    assert "IslandState" in js and "'voice_state'" in js
