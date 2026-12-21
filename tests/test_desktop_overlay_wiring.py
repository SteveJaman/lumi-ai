"""Desktop overlay wiring (LUMI_DESKTOP_OVERLAY, off by default): events reach Island only when on, and the
Tauri side is registered without touching Cargo.toml. The window itself is checked by a Windows build,
not here."""

import re
from pathlib import Path

import pytest

from modules import desktop_overlay as dov

ROOT = Path(__file__).resolve().parents[1]
TAURI = ROOT / "island" / "src-tauri"


@pytest.fixture(autouse=True)
def _env(monkeypatch):
    monkeypatch.delenv("LUMI_DESKTOP_OVERLAY", raising=False)


def test_off_by_default_and_nothing_is_sent():
    sent = []
    assert dov.enabled() is False
    ov = dov.Overlay(clock=lambda: 0.0)
    assert dov.attach_to_island(overlay=ov, send=sent.append) is False
    ov.box(1, 2, 3, 4, label="x")
    assert sent == []                # no listener attached to Island, so nothing leaves the process


def test_on_sends_boxes_and_clears_to_island(monkeypatch):
    monkeypatch.setenv("LUMI_DESKTOP_OVERLAY", "1")
    sent = []
    ov = dov.Overlay(clock=lambda: 0.0)
    assert dov.attach_to_island(overlay=ov, send=sent.append) is True
    box = ov.box(10, 20, 30, 40, label="Save")
    assert sent[-1]["type"] == "overlay_annotation"
    assert (sent[-1]["x"], sent[-1]["y"], sent[-1]["w"], sent[-1]["h"]) == (10, 20, 30, 40)
    ov.remove(box)
    assert sent[-1] == {"type": "overlay_annotation_clear", "id": box}


def test_expired_annotations_are_cleared_on_island():
    t = {"now": 0.0}
    sent = []
    ov = dov.Overlay(clock=lambda: t["now"])
    import os
    os.environ["LUMI_DESKTOP_OVERLAY"] = "1"
    try:
        assert dov.attach_to_island(overlay=ov, send=sent.append) is True
        aid = ov.status("Working", ttl_s=5)
        t["now"] = 6.0
        assert ov.sweep() == [aid]
        assert sent[-1] == {"type": "overlay_annotation_clear", "id": aid}
    finally:
        os.environ.pop("LUMI_DESKTOP_OVERLAY", None)


def test_the_rust_overlay_is_registered_and_env_gated():
    src = (TAURI / "src" / "main.rs").read_text(encoding="utf-8")
    assert 'env::var("LUMI_DESKTOP_OVERLAY")' in src
    assert "fn overlay_show(" in src and "overlay_show\n" in src
    assert "WS_EX_NOACTIVATE" in src and "0x0800_0000" in src
    assert "WebviewUrl::App(\"overlay.html\"" in src
    # the window is only built when the switch is set
    assert re.search(r"if overlay_enabled\(\)\s*\{\s*open_overlay\(app\);", src)


def test_cargo_toml_has_no_new_dependency():
    cargo = (TAURI / "Cargo.toml").read_text(encoding="utf-8")
    deps = re.findall(r"^([a-z0-9_-]+)\s*=", cargo.split("[dependencies]", 1)[1].split("\n[", 1)[0], re.M)
    assert set(deps) == {"tauri", "tauri-plugin-global-shortcut"}


def test_island_forwards_overlay_events_and_the_page_exists():
    js = (ROOT / "island" / "src" / "island.js").read_text(encoding="utf-8")
    assert "case 'overlay_annotation':" in js and "invoke('overlay_show'" in js
    assert (ROOT / "island" / "src" / "overlay.html").exists()
    ov = (ROOT / "island" / "src" / "overlay.js").read_text(encoding="utf-8")
    assert "overlay-annotation" in ov and "overlay_annotation_clear" in ov


def test_the_overlay_is_not_focusable_through_tao():
    # Found live: tao rebuilds the extended style on show(), dropping WS_EX_NOACTIVATE set only by FFI.
    import pathlib
    rs = (pathlib.Path(__file__).resolve().parents[1] / "island" / "src-tauri" / "src" / "main.rs").read_text(encoding="utf-8")
    assert ".focusable(false)" in rs
    assert rs.index("win.show()") < rs.index("overlay_win::no_activate(&title)")
