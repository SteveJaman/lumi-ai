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
    for old in ("wave", "brb", "lost", "smug", "lux-brb", "lux-gaming"):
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


def test_picker_has_one_group_each_and_every_picture_once():
    app = open(os.path.join(ROOT, "web", "app.js"), encoding="utf-8").read()
    moods = re.findall(r"'([a-z-]+)'", re.search(r"const PICKER_MOODS = \[(.*?)\];", app, re.S).group(1))
    groups = {"Lumi": [*moods, "lost"], "Lux": [f"lux-{n}" for n in (*moods, "gaming")]}
    assert "['Lumi', [...PICKER_MOODS, 'lost']]" in app
    assert "['Lux', [...PICKER_MOODS, 'gaming'].map((n) => `lux-${n}`)]" in app
    assert "More moods" not in app
    for who, names in groups.items():
        assert set(names) <= set(stickers.STICKERS)
        art = [open(os.path.join(ROOT, "web", "stickers", f"{n}.webp"), "rb").read() for n in names]
        assert len(set(art)) == len(art), who
        pack = stickers.core_names(who.lower())
        assert set(pack["emotes"] + pack["stickers"]) <= set(names)      # the whole pack is there


def test_old_design_is_gone_and_old_messages_show_the_new_one():
    app = open(os.path.join(ROOT, "web", "app.js"), encoding="utf-8").read()
    block = re.search(r"const RETIRED_STICKERS = \{(.*?)\};", app, re.S).group(1)
    assert dict(re.findall(r"'([\w-]+)':\s*'([\w-]+)'", block)) == stickers.RETIRED
    for old, new in stickers.RETIRED.items():
        assert old not in stickers.STICKERS and stickers.clean_sticker(old) == new and new in stickers.STICKERS
        for d in (("web", "stickers"), ("island", "src", "stickers")):
            assert not os.path.exists(os.path.join(ROOT, *d, f"{old}.webp")), old


def _page(*rel):
    return open(os.path.join(ROOT, "site", *rel), encoding="utf-8").read()


def test_site_pages_link_only_to_files_that_exist():
    for rel in (("index.html",), ("models", "index.html"), ("try", "index.html")):
        html, base = _page(*rel), os.path.join(ROOT, "site", *rel[:-1])
        for tag in re.findall(r"<img [^>]+>", html):
            assert re.search(r'\balt="', tag), tag
        for url in re.findall(r'(?:src|href)="([^"]+)"', html):
            path = url.split("#")[0].split("?")[0]
            if not path or re.match(r"[a-z]+:", path) or "icon-" in path:      # the deploy copies the icons in
                continue
            assert os.path.exists(os.path.join(base, path)), (rel, url)
    for hero in ("lumi-hero", "lux-standing", "scene-duo"):
        assert f"art/{hero}.webp" in _page("index.html")


def test_extras_are_clean_cutouts_and_separate_from_the_core():
    extras = _manifest()["extras"]
    assert set(extras) == set(stickers.EXTRA_EMOTES) == {"curious", "thinking", "lux-curious", "lux-thinking"}
    assert not set(extras) & {n for who in ("lumi", "lux") for n in stickers.core_names(who)["emotes"]}        # not the core confused/thinking
    for wid, item in extras.items():
        assert wid in stickers.STICKERS
        who, mood = ("lux" if wid.startswith("lux-") else "lumi"), wid.replace("lux-", "")
        assert item["discord"] == f"{who}_{mood}" and item["source"].endswith(f"/{who}/emotes/{who.capitalize()}_Alt_Emote_{mood.capitalize()}_Clear.png")
        for kind, n in (("stickers", 320), ("emoji", 128)):
            p = os.path.join(DISCORD, kind, f"{item['discord']}.png")
            assert Image.open(p).size == (n, n)
        for rel in (("web", "stickers", f"{wid}.webp"), ("island", "src", "stickers", f"{wid}.webp"),
                    ("site", "art", "pack", f"{wid}.webp"),
                    ("site", "art", f"{'lux-' if who == 'lux' else ''}mood-{mood}.webp")):
            im = Image.open(os.path.join(ROOT, *rel)).convert("RGBA")
            edge = [p for p in im.getdata() if 40 < p[3] < 250]     # fainter pixels are invisible
            if who == "lux":       # no green fringe: nothing semi-transparent may be greener than it is red or blue
                assert all(p[1] <= max(p[0], p[2]) + 20 for p in edge), rel
            assert im.getchannel("A").getpixel((0, 0)) == 0


def test_site_moods_and_gallery():
    html = _page("index.html")
    for who in ("lumi", "lux"):
        block = re.search(rf'<div class="moods"[^>]*data-quote="{who}-quote">.*?</div>', html, re.S).group(0)
        assert block.count("<button") == 8, who
        pre = "lux-" if who == "lux" else ""
        for mood in ("curious", "thinking"):
            assert re.search(rf'art/{pre}mood-{mood}\.webp"[^>]*alt="{mood}"', block), (who, mood)
    models = _page("models", "index.html")
    for who, n in (("lumi", 14), ("lux", 14)):                 # ten emotes and four stickers each
        panel = models[models.index(f'id="pack-{who}"'):]
        panel = panel[:panel.index("</div>")]
        assert panel.count("<li>") == n and panel.count("<h3>") == 2, who      # only Emotes and Stickers


def test_model_downloads_are_complete_and_hold_only_the_alt_rigs():
    import json
    import zipfile
    for who in ("Lumi", "Lux"):
        z = zipfile.ZipFile(os.path.join(ROOT, "site", "models", f"{who}-VTube-Studio.zip"))
        root, names = f"{who} Alt Rig/", set(z.namelist())
        assert z.testzip() is None and all(n.startswith(root) for n in names)
        refs = json.loads(z.read(f"{root}{who}.model3.json"))["FileReferences"]
        files = [refs["Moc"], refs["Physics"], *refs["Textures"], *(e["File"] for e in refs.get("Expressions", []))]
        files += [f"{who} Alt Rig.vtube.json", "TERMS.txt", "icon.png"]
        assert not [f for f in files if root + f not in names]
        config = json.loads(z.read(f"{root}{who} Alt Rig.vtube.json"))
        assert "ModelSaveMetadata" not in config
        assert not [n for n in names if "ariu" in n.lower() or n.endswith(("token.txt", "items_pinned_to_model.json"))]
