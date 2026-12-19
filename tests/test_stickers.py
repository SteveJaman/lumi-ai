"""Chat stickers: the shared list, the stored text, and POST /api/chat/send with a sticker."""
import os
import re

from modules.stickers import STICKERS, clean_sticker, message_with_sticker, sticker_text
from tests.conftest import LOCAL

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def test_every_sticker_has_an_image():
    for name in STICKERS:
        assert os.path.isfile(os.path.join(ROOT, "web", "stickers", f"{name}.webp")), name


def test_web_app_keeps_the_same_list():
    src = open(os.path.join(ROOT, "web", "app.js"), encoding="utf-8").read()
    block = re.search(r"const STICKERS = \{(.*?)\};", src, re.S).group(1)
    pairs = dict(re.findall(r"'?([\w-]+)'?:\s*'([\w-]+)'", block))
    assert pairs == STICKERS


def test_clean_sticker():
    assert clean_sticker("happy") == "happy"
    assert clean_sticker(" Yes-Or-No ") == "yes-or-no"
    assert clean_sticker("../../etc/passwd") is None
    assert clean_sticker(None) is None
    assert clean_sticker(3) is None


def test_sticker_text_reads_as_words():
    assert sticker_text("happy") == "*sends a happy Lumi sticker*"
    assert sticker_text("wave") == "*sends a waving Lumi sticker*"


def test_send_sticker_stores_words_and_name(live_lumi):
    async def scenario(live):
        csrf = await live.register()
        h = {"Origin": LOCAL, "X-CSRF-Token": csrf}
        live.srv.signals.history = []
        r = await live.local.post("/api/chat/send", json={"sticker": "smug"}, headers=h)
        assert r.status == 200
        entry = live.srv.signals.history[-1]
        assert entry["role"] == "user"
        assert entry["content"] == "*sends a smug Lumi sticker*"
        assert entry["sticker"] == "smug"

        r = await live.local.get("/api/history")
        assert (await r.json())["history"][-1]["sticker"] == "smug"
    live_lumi(scenario)


def test_unknown_sticker_is_refused(live_lumi):
    async def scenario(live):
        csrf = await live.register()
        h = {"Origin": LOCAL, "X-CSRF-Token": csrf}
        live.srv.signals.history = []
        r = await live.local.post("/api/chat/send", json={"sticker": "../secret"}, headers=h)
        assert r.status == 400
        assert live.srv.signals.history == []
    live_lumi(scenario)


def test_message_with_sticker_keeps_the_words_first():
    assert message_with_sticker("  nice one ", "smug") == "nice one\n*sends a smug Lumi sticker*"
    assert message_with_sticker("", "wave") == "*sends a waving Lumi sticker*"


def test_sticker_goes_out_with_the_message_and_its_files(live_lumi):
    async def scenario(live):
        csrf = await live.register()
        h = {"Origin": LOCAL, "X-CSRF-Token": csrf}
        live.srv.signals.history = []
        att = {"name": "notes.txt", "kind": "text", "text": "hi", "stored_path": ""}
        r = await live.local.post("/api/chat/send", headers=h,
                                  json={"text": "look at this", "sticker": "curious", "attachments": [att]})
        assert r.status == 200
        entry = live.srv.signals.history[-1]
        assert entry["content"] == "look at this\n*sends a curious Lumi sticker*"
        assert entry["sticker"] == "curious"
        assert entry["attachments"][0]["name"] == "notes.txt"
        assert len(live.srv.signals.history) == 1        # one message, not two
    live_lumi(scenario)


def test_commands_go_without_a_sticker(live_lumi):
    async def scenario(live):
        csrf = await live.register()
        h = {"Origin": LOCAL, "X-CSRF-Token": csrf}
        live.srv.signals.history = []
        r = await live.local.post("/api/chat/send", json={"text": "!agent_on", "sticker": "happy"}, headers=h)
        assert r.status == 400
        assert live.srv.signals.history == []
    live_lumi(scenario)


def test_web_chat_stages_stickers_instead_of_sending_them():
    js = open(os.path.join(ROOT, "web", "app.js"), encoding="utf-8").read()
    assert "sendSticker(" not in js
    assert "stageSticker(name)" in js
    # The page builds the same text the server stores, so the next poll matches.
    assert "`${text}\\n${stickerLine(name)}`" in js


def test_lux_has_her_own_set():
    assert sticker_text("lux-smug") == "*sends a smug Lux sticker*"
    assert clean_sticker("lux-gaming") == "lux-gaming"
    from modules import discord_extras as dx
    assert dx.lux_art("sarcastic") == "lux_smug" and dx.lux_art("nothing") is None
    sent = [dx.lux_sticker_file("happy", f"line {i}") for i in range(30)]
    assert any(sent) and not all(sent)              # now and then, not every reply
    old_design = {"lux-cold", "lux-frustrated", "lux-lost", "lux-scarf", "lux-shocked"}
    for name in STICKERS:
        if name.startswith("lux-"):
            stem = name.replace("-", "_")
            for kind in ("stickers", "emoji"):
                path = os.path.join(ROOT, "assets", "branding", "discord", kind, f"{stem}.png")
                # drawn only in the old design: the chat still knows them, Discord has new art only
                assert os.path.isfile(path) == (name not in old_design), stem
    island = open(os.path.join(ROOT, "island", "src", "island.js"), encoding="utf-8").read()
    assert all(f"'{name}'" in island for name in STICKERS if name.startswith("lux-"))
