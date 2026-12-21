"""The voice presence is the desktop pet, not a separate bubble window."""
import json
import os
import re

ISLAND = os.path.join(os.path.dirname(__file__), "..", "island")


def _read(*p):
    with open(os.path.join(ISLAND, *p), encoding="utf-8") as f:
        return f.read()


def test_no_bubble_window_or_files():
    conf = json.loads(_read("src-tauri", "tauri.conf.json"))
    assert all(w["label"] != "bubble" for w in conf["app"]["windows"])
    for n in ("bubble.html", "bubble.js", "bubble.css"):
        assert not os.path.exists(os.path.join(ISLAND, "src", n))
    assert "bubble_show" not in _read("src-tauri", "src", "main.rs")
    assert "bubble" not in _read("src-tauri", "capabilities", "default.json")


def test_pet_js_listens_and_sets_level():
    js = _read("src", "pet.js")
    assert "'pet-voice'" in js
    assert "--lvl" in js
    assert "dataset.voice" in js


def test_pet_css_scale_and_reduced_motion():
    css = _read("src", "pet.css")
    assert re.search(r"scale:\s*calc\([^;]*var\(--lvl", css)
    m = re.search(r"@media \(prefers-reduced-motion: reduce\)\s*\{\s*\.pet\[data-voice\] \.face \{\s*scale: none", css)
    assert m


def test_island_emits_pet_voice():
    js = _read("src", "island.js")
    assert "'pet-voice'" in js
    assert "bubbleSync" not in js
