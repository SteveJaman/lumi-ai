"""The Alt Rig art pack: eight emotes and four stickers per sister, wired into every surface."""
import json
import os
import re

import pytest
from PIL import Image

from modules import stickers

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DISCORD = os.path.join(ROOT, "assets", "branding", "discord")
MANIFEST = os.path.join(DISCORD, "manifest.json")


def _manifest():
    with open(MANIFEST, encoding="utf-8") as f:
        return json.load(f)


@pytest.mark.parametrize("who", ["lumi", "lux"])
def test_each_sister_has_eight_emotes_and_four_stickers(who):
    core = _manifest()["core"][who]
    assert len(core["emotes"]) == 8 and len(core["stickers"]) == 4
    names = stickers.core_names(who)
    assert [e["web_id"] for e in core["emotes"]] == names["emotes"]
    assert [s["web_id"] for s in core["stickers"]] == names["stickers"]
    assert not set(names["emotes"]) & set(names["stickers"])      # two separate categories


@pytest.mark.parametrize("who", ["lumi", "lux"])
def test_pack_is_wired_to_the_chat_the_island_and_discord(who):
    for item in _manifest()["core"][who]["emotes"] + _manifest()["core"][who]["stickers"]:
        assert item["web_id"] in stickers.STICKERS, item
        for d in (("web", "stickers"), ("island", "src", "stickers")):
            assert os.path.isfile(os.path.join(ROOT, *d, f"{item['web_id']}.webp")), item
        for kind, n in (("stickers", 320), ("emoji", 128)):
            p = os.path.join(DISCORD, kind, f"{item['discord']}.png")
            im = Image.open(p)
            assert im.size == (n, n) and im.mode == "RGBA", p
            assert im.getchannel("A").getpixel((0, 0)) == 0, p      # transparent corner
            assert os.path.getsize(p) <= (512 if kind == "stickers" else 256) * 1024, p


def test_sister_art_is_not_swapped():
    """Lux's files are Lux (red), Lumi's are Lumi (mint): compare the dominant hue."""
    def warm(path):
        im = Image.open(path).convert("RGBA")
        px = [p for p in im.resize((40, 40)).getdata() if p[3] > 200]
        r = sum(p[0] for p in px) / len(px)
        g = sum(p[1] for p in px) / len(px)
        return r - g
    for n in stickers.CORE_EMOTES:
        assert warm(os.path.join(ROOT, "web", "stickers", f"lux-{n}.webp")) > warm(os.path.join(ROOT, "web", "stickers", f"{n}.webp"))


def test_old_ids_and_discord_names_still_work():
    for old in ("wave", "brb", "lost", "smug", "lux-brb", "lux-scarf", "lux-gaming"):
        assert old in stickers.STICKERS
        assert os.path.isfile(os.path.join(ROOT, "web", "stickers", f"{old}.webp"))
    for name in ("lumi_hi", "lumi_brb", "lumi_texting", "lumi_huh", "lux_brb", "lux_laughing"):
        assert os.path.isfile(os.path.join(DISCORD, "stickers", f"{name}.png")), name
    assert _manifest()["discord_aliases"]["lumi_hi"] == "lumi_greeting"


def test_discord_bot_picks_lux_art_that_exists():
    from modules import discord_extras as dx
    for tag in ("angry", "sad", "moved", "surprised", "confused", "calm", "happy", "sarcastic", "bored"):
        art = dx.lux_art(tag)
        assert art and os.path.isfile(os.path.join(DISCORD, "stickers", f"{art}.png")), tag
    assert dx.lux_art("sarcastic") == "lux_smug" and dx.lux_art("angry") == "lux_angry"


def test_web_and_island_lists_match_the_server():
    py = set(stickers.STICKERS)
    app = open(os.path.join(ROOT, "web", "app.js"), encoding="utf-8").read()
    block = app[app.index("const STICKERS = {"):app.index("const STICKER_NAMES")]
    js = set(re.findall(r"(?:^|[\s,{])'?([a-z][a-z-]*)'?:\s*'", block))
    assert py <= js
    island = open(os.path.join(ROOT, "island", "src", "island.js"), encoding="utf-8").read()
    for name in py:
        assert f"'{name}'" in island, name
    assert "CORE_EMOTES" in app and "CORE_STICKERS" in app


def test_site_images_exist_and_have_alt_text():
    html = open(os.path.join(ROOT, "site", "index.html"), encoding="utf-8").read()
    for src in re.findall(r'(?:src|srcset)="(art/[^"]+)"', html):
        assert os.path.isfile(os.path.join(ROOT, "site", src)), src
    assert 'art/scene-duo.webp' in html and 'art/banner-mobile.webp' in html
    banner = re.search(r'<img src="art/banner-wide.webp"[^>]*alt="([^"]+)"', html)
    assert banner and len(banner.group(1)) > 20


def test_two_lux_extras_are_clean_cutouts_and_separate_from_the_core():
    extras = _manifest()["extras"]
    assert set(extras) == set(stickers.EXTRA_EMOTES) == {"lux-curious", "lux-thinking"}
    assert not set(extras) & set(stickers.core_names("lux")["emotes"])        # not the core confused/thinking
    for wid, item in extras.items():
        assert wid in stickers.STICKERS
        for kind, n in (("stickers", 320), ("emoji", 128)):
            p = os.path.join(DISCORD, kind, f"{item['discord']}.png")
            assert Image.open(p).size == (n, n)
        for rel in (("web", "stickers", f"{wid}.webp"), ("island", "src", "stickers", f"{wid}.webp"),
                    ("site", "art", "pack", f"{wid}.webp"),
                    ("site", "art", wid.replace("lux-", "lux-mood-") + ".webp")):
            im = Image.open(os.path.join(ROOT, *rel)).convert("RGBA")
            edge = [p for p in im.getdata() if 40 < p[3] < 250]     # fainter pixels are invisible
            # no green fringe: nothing semi-transparent may be greener than it is red or blue
            assert all(p[1] <= max(p[0], p[2]) + 20 for p in edge), rel
            assert im.getchannel("A").getpixel((0, 0)) == 0


def test_site_lux_picker_has_eight_moods_and_a_gallery():
    html = open(os.path.join(ROOT, "site", "index.html"), encoding="utf-8").read()
    lux = html[html.index('id="lux-moods-label"'):html.index('id="lux-quote"')]
    assert lux.count("<button") == 8 and 'alt="curious"' in lux and 'alt="thinking"' in lux
    assert "View emotes and stickers" in html and 'id="pack-lumi"' in html and 'id="pack-lux"' in html
    for who in ("lumi", "lux"):
        panel = html[html.index(f'id="pack-{who}"'):]
        panel = panel[:panel.index("</div>")]
        assert panel.count('class="pack-grid"') + panel.count('class="pack-grid stickers"') >= 2
