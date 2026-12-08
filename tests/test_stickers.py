"""Chat stickers: the shared list, the stored text, and POST /api/chat/send with a sticker."""
import os
import re

from modules.stickers import STICKERS, clean_sticker, sticker_text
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
        r = await live.local.post("/api/chat/send", json={"sticker": "smug", "text": "ignored"}, headers=h)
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
