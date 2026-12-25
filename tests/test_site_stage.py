"""The website's live Lumi and Lux (site/stage.js): models complete, faces real, and still pictures
for phones, data savers and reduced motion."""

import json
import os
import re

import pytest

SITE = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "site")


def _read(*rel):
    with open(os.path.join(SITE, *rel), encoding="utf-8") as f:
        return f.read()


def _refs(who):
    return json.loads(_read("try", "avatar", who, f"{who.capitalize()}.model3.json"))["FileReferences"]


@pytest.mark.parametrize("who", ["lumi", "lux"])
def test_every_file_the_live_model_names_is_shipped(who):
    refs = _refs(who)
    files = [refs["Moc"], refs["Physics"], *refs["Textures"], *(e["File"] for e in refs["Expressions"])]
    assert not [f for f in files if not os.path.isfile(os.path.join(SITE, "try", "avatar", who, f))]
    assert f"try/avatar/{who}/{who.capitalize()}.model3.json" in _read("stage.js")


def test_faces_used_on_the_pages_exist_on_that_sister():
    have = {w: {e["Name"] for e in _refs(w)["Expressions"]} for w in ("lumi", "lux")}
    home, models = _read("home.js"), _read("models", "index.html")
    for who in have:
        pokes = re.search(rf"^  {who}: \[(\[.*)\],$", home, re.M).group(1)
        used = set(re.findall(r"', '(\w+)'\]", pokes)) | set(re.findall(rf"\['{who}', '.*?[^\\]', '(\w+)'\]", home))
        shown = re.search(rf"^  {who}: \[(\[.*)\],$", models, re.M).group(1)
        used |= {f for f in re.findall(r"\['(\w*)',", shown) if f}
        assert len(used) >= 6 and used <= have[who], (who, used - have[who])


@pytest.mark.parametrize("js", [("stage.js",), ("try", "live2d.js")])
def test_head_turn_stays_where_the_face_keeps_its_shape(js):
    """Beyond about 6 the rig visibly widens one half of the face (centre bang +50% at 23)."""
    line = re.search(r"set\('ParamAngleX', (.*)\);", _read(*js)).group(1)
    most = sum(float(n) for n in re.findall(r"(?<![\w.])(\d+(?:\.\d+)?)(?= \* Math\.sin)|(?<=look\.x \* )(\d+(?:\.\d+)?)", line) for n in n if n)
    assert 3 <= most <= 6, line


def test_still_pictures_for_phones_data_savers_and_reduced_motion():
    js, css = _read("stage.js"), _read("site.css")
    gate = js[js.index("function wantsStage"):js.index("function loadCore")]
    assert "saveData" in gate and "prefers-reduced-motion" in gate and "min-width" in gate
    calm = css[css.rindex("@media (prefers-reduced-motion: reduce)"):]
    assert "animation: none !important" in calm and "transition: none !important" in calm
    for page in (("index.html",), ("models", "index.html")):
        pics = re.findall(r"<img [^>]*data-live[^>]*>", _read(*page))
        assert len(pics) == 2 and all(re.search(r'alt="[^"]+"', p) and "data-art=" in p for p in pics)


def test_pages_share_the_demos_pinned_libraries():
    maps = [json.loads(re.search(r'<script type="importmap">(.*?)</script>', _read(*p), re.S).group(1))
            for p in (("index.html",), ("models", "index.html"), ("try", "index.html"))]
    assert maps[0] == maps[1] == maps[2]


def test_home_scenes_are_sized_responsive_and_lazy():
    from PIL import Image
    html = _read("index.html")
    pics = re.findall(r"<picture>.*?</picture>", html, re.S)
    assert len(pics) == 4                                   # Lumi, Lux, the rooftop and the app screenshot
    for pic in pics:
        assert 'loading="lazy"' in pic and re.search(r'alt="[^"]{20,}"', pic)
        for tag in re.findall(r"<(?:source|img) [^>]*>", pic):
            w, h = (int(re.search(rf'{k}="(\d+)"', tag).group(1)) for k in ("width", "height"))
            for path, wide in re.findall(r"(art/[\w/-]+\.webp)(?: (\d+)w)?", tag):
                with Image.open(os.path.join(SITE, *path.split("/"))) as im:
                    assert abs(im.width / im.height - w / h) < 0.01, path
                    assert not wide or im.width == int(wide), path


def test_app_screens_are_sized_responsive_and_lazy():
    from PIL import Image
    html = _read("index.html")
    figs = re.findall(r"<figure>.*?</figure>", html, re.S)
    assert len(figs) == 10
    for fig in figs:
        assert 'loading="lazy"' in fig and re.search(r'alt="[^"]{20,}"', fig) and "<h3>" in fig
        w, h = (int(re.search(rf' {k}="(\d+)"', fig).group(1)) for k in ("width", "height"))
        for path, wide in re.findall(r"(art/app/[\w-]+\.webp) (\d+)w", fig):
            with Image.open(os.path.join(SITE, *path.split("/"))) as im:
                assert im.width == int(wide) and abs(im.width / im.height - w / h) < 0.01, path


def test_feature_player_tabs_and_scenes_match():
    html = _read("index.html")
    tabs = dict(re.findall(r'id="(f-\w+)" aria-controls="(s-\w+)"', html))
    assert len(tabs) == 5
    for tab, scene in tabs.items():
        assert f'id="{scene}" aria-labelledby="{tab}"' in html
