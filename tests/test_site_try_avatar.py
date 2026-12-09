"""The browser demo's live Live2D avatar (site/try/live2d.js): every file the model needs is
shipped, the libraries are pinned, and Live2D's Cubism Core is loaded from Live2D, not copied."""

import json
import os
import re

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
TRY = os.path.join(ROOT, "site", "try")
MODEL_DIR = os.path.join(TRY, "avatar", "ariu")


def _read(*parts):
    with open(os.path.join(TRY, *parts), encoding="utf-8") as f:
        return f.read()


def test_every_file_the_model_names_is_shipped():
    with open(os.path.join(MODEL_DIR, "ariu.model3.json"), encoding="utf-8") as f:
        refs = json.load(f)["FileReferences"]
    files = [refs["Moc"], refs["Physics"], refs["DisplayInfo"], *refs["Textures"],
             *(e["File"] for e in refs["Expressions"])]
    missing = [p for p in files if not os.path.isfile(os.path.join(MODEL_DIR, p))]
    assert not missing


def test_the_moods_use_expressions_the_model_has():
    with open(os.path.join(MODEL_DIR, "ariu.model3.json"), encoding="utf-8") as f:
        names = {e["Name"] for e in json.load(f)["FileReferences"]["Expressions"]}
    used = set(re.findall(r"exp: '([^']+)'", _read("live2d.js")))
    assert used and used <= names


def test_cubism_core_comes_from_live2d_and_is_not_shipped():
    src = _read("live2d.js")
    assert "https://cubism.live2d.com/sdk-web/cubismcore/live2dcubismcore.min.js" in src
    for dirpath, _, files in os.walk(TRY):
        assert "live2dcubismcore.min.js" not in files, dirpath


def test_libraries_are_pinned_and_vtube_studio_files_stay_home():
    imports = json.loads(re.search(r'<script type="importmap">(.*?)</script>', _read("index.html"), re.S).group(1))["imports"]
    for name in ("pixi.js", "@pixi/core", "@pixi/display", "@pixi/sound", "pixi-live2d-display-advanced/cubism4"):
        assert re.search(r"@\d+\.\d+\.\d+/", imports[name]), name
    shipped = os.listdir(MODEL_DIR)
    assert not [f for f in shipped if f.endswith((".vtube.json", ".cfg")) or f.startswith(("items_pinned", "ARKit"))]


def test_the_page_falls_back_to_the_picture():
    assert 'id="portrait"' in _read("index.html")
    js = _read("try.js")
    assert "mountAvatar(" in js and "classList.add('live')" in js


def test_atlas_textures_are_drawn_without_mipmaps():
    # Mip levels of the atlas smear the mouth's inside into the closed mouth at page size.
    js = _read("live2d.js")
    assert "PIXI.BaseTexture.defaultOptions.mipmap = PIXI.MIPMAP_MODES.OFF" in js
    assert js.index("MIPMAP_MODES.OFF") < js.index("Live2DModel.from(")
