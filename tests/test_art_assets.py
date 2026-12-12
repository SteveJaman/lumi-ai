"""The shipped art has no leftovers from neighbouring pictures on the source sheets."""
import glob
import importlib.util
import os

import pytest
from PIL import Image, ImageDraw

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
_spec = importlib.util.spec_from_file_location(
    "build_art_assets", os.path.join(ROOT, "scripts", "build_art_assets.py"))
art = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(art)

SHIPPED = sorted(
    glob.glob(os.path.join(ROOT, "site", "art", "*.webp"))
    + glob.glob(os.path.join(ROOT, "web", "stickers", "*.webp"))
    + glob.glob(os.path.join(ROOT, "island", "src", "stickers", "*.webp")))
# The Discord PNGs are fitted tight to their canvas (built from cleaned art by
# _fit), so the edge rule doesn't apply to them.


def _picture() -> Image.Image:
    im = Image.new("RGBA", (200, 200), (0, 0, 0, 0))
    d = ImageDraw.Draw(im)
    d.ellipse((40, 40, 160, 170), fill=(90, 200, 200, 255))  # Lumi
    d.rectangle((150, 15, 175, 40), fill=(60, 120, 255, 255))  # a "?" beside her
    return im


def test_clean_drops_a_cut_off_piece_at_the_edge_and_keeps_decorations():
    im = _picture()
    ImageDraw.Draw(im).rectangle((0, 120, 6, 150), fill=(255, 0, 0, 255))  # neighbour's arm
    ImageDraw.Draw(im).point((100, 190), fill=(255, 255, 255, 255))  # a speck
    assert len(art.stray_pieces(im)) == 2
    out = art.clean(im)
    assert out.size == im.size
    assert art.stray_pieces(out) == []
    assert out.getpixel((3, 130))[3] == 0 and out.getpixel((100, 190))[3] == 0
    assert out.getpixel((160, 25))[3] == 255  # the "?" stays
    assert out.getpixel((100, 100))[3] == 255  # and Lumi


def test_clean_leaves_a_clean_picture_alone():
    im = _picture()
    assert art.stray_pieces(im) == []
    assert art.clean(im).tobytes() == im.tobytes()


@pytest.mark.parametrize("path", SHIPPED, ids=lambda p: os.path.relpath(p, ROOT))
def test_shipped_art_has_no_leftovers(path):
    assert art.stray_pieces(Image.open(path)) == []
