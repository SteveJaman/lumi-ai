"""The Project Lumi brand icon: every size exists, the mark is centred and fits a round crop, and pages use it."""
import json
import os
import re

import numpy as np
import pytest
from PIL import Image

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
ICONS = os.path.join(ROOT, "web", "icons")
SIZES = {"icon-16": 16, "icon-32": 32, "icon-48": 48, "icon-brand-96": 96, "icon-180": 180, "icon-192": 192, "icon-512": 512}


def _read(*rel):
    with open(os.path.join(ROOT, *rel), encoding="utf-8") as f:
        return f.read()


@pytest.mark.parametrize("path,n", [(os.path.join(ICONS, f"{k}.png"), n) for k, n in SIZES.items()]
                         + [(os.path.join(ROOT, "assets", "branding", "discord", "server-icon.png"), 512)])
def test_mark_is_centred_and_inside_the_round_crop(path, n):
    im = Image.open(path)
    assert im.size == (n, n) and im.mode == "RGB"                       # no transparent edges
    px = np.asarray(im).astype(int)
    ys, xs = np.where(px[..., 1] > 110)
    mid = (n - 1) / 2
    assert abs((xs.min() + xs.max()) / 2 - mid) <= max(1, n * 0.01)
    assert abs((ys.min() + ys.max()) / 2 - mid) <= max(1, n * 0.01)
    reach = np.hypot(xs - mid, ys - mid).max() / (n / 2)
    assert reach <= (0.80 if n >= 180 else 1.0)                         # 80% is the maskable safe zone
    assert px[0, 0].max() < 60                                          # navy to the corners


def test_manifest_icons_are_the_sizes_they_say():
    for icon in json.loads(_read("web", "manifest.json"))["icons"]:
        w, h = map(int, icon["sizes"].split("x"))
        assert Image.open(os.path.join(ROOT, *icon["src"].strip("/").split("/"))).size == (w, h)


def test_pages_use_icons_the_deploy_copies():
    """site/ has no icons in the repo; pages.yml copies web/icons/icon-*.png next to index.html."""
    assert "cp web/icons/icon-*.png site/" in _read(".github", "workflows", "pages.yml")
    have = {f for f in os.listdir(ICONS) if f.startswith("icon-")}
    for rel, pre in (("index.html", ""), ("models/index.html", "../"), ("try/index.html", "../"), ("404.html", "/lumi-ai/")):
        urls = re.findall(r'(?:src|href)="([^"]*icon-[^"/]+\.png)"', _read("site", *rel.split("/")))
        assert len(urls) >= 5, rel
        assert all(u.startswith(pre) and u[len(pre):] in have for u in urls), (rel, urls)
    for page in ("index.html", "login.html", "setup.html"):
        for u in re.findall(r'/web/icons/([^"]+)"', _read("web", page)):
            assert u in have, (page, u)
