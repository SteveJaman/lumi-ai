"""Fish Audio voices (modules/voices.py): the saved list, live switching, the library
search, !voice, and the /api/voices routes. Fish Audio itself is never called."""

import json

import pytest

from modules import voices as V

BAELZ = "c3a2307c796e4591853d3b27f350dbd2"
BIJOU = "c152a683eafe48e69928c5a13519dcb4"
OLD = "0123456789abcdef0123456789abcdef"


@pytest.fixture
def store(tmp_path, monkeypatch):
    path = tmp_path / "voices.json"
    env = {}
    monkeypatch.setattr(V, "VOICES_PATH", str(path))
    monkeypatch.setenv("FISH_REFERENCE_ID", OLD)
    monkeypatch.setenv("FISH_API_KEY", "test-key")
    import modules.integrations as I
    monkeypatch.setattr(I, "_write_env_var", lambda k, v: env.__setitem__(k, v) or True)
    V.reload()
    yield path, env
    V.reload()


def no_lookup(vid):
    return None


def test_parse_id_takes_ids_and_links():
    assert V.parse_id(BAELZ.upper()) == BAELZ
    assert V.parse_id(f"https://fish.audio/m/{BAELZ}/") == BAELZ
    assert V.parse_id(f"https://fish.audio/app/m/{BAELZ}?x=1") == BAELZ
    assert V.parse_id("not an id") is None
    assert V.parse_id("a" * 33) is None


def test_the_env_voice_starts_the_list(store):
    st = V.list_voices()
    assert st["active"] == OLD
    assert [v["id"] for v in st["voices"]] == [OLD]


def test_switching_is_live_and_saved(store, monkeypatch):
    path, env = store
    V.add(BAELZ, "Hakos Baelz", look_up=no_lookup)
    v = V.set_active("baelz")                                    # by (partial) name
    assert v["id"] == BAELZ and V.active_id() == BAELZ
    assert env["FISH_REFERENCE_ID"] == BAELZ                     # .env follows
    import os
    assert os.environ["FISH_REFERENCE_ID"] == BAELZ              # backchannel cache key follows
    assert json.loads(path.read_text(encoding="utf-8"))["active"] == BAELZ
    V.reload()                                                   # survives a restart
    monkeypatch.setenv("FISH_REFERENCE_ID", BAELZ)
    assert V.active_id() == BAELZ


def test_adding_without_a_name_asks_fish_audio(store):
    V.add(f"https://fish.audio/m/{BIJOU}/",
          look_up=lambda vid: {"title": "Koseki Biboo", "cover": "coverimage/x", "sample": ""})
    v = V.find(BIJOU)
    assert v["name"] == "Koseki Biboo"
    assert v["cover"] == "https://public-platform.r2.fish.audio/coverimage/x"


def test_switching_to_an_unsaved_link_adds_it(store, monkeypatch):
    monkeypatch.setattr(V, "lookup", lambda vid, http=None: {"title": "Henya", "cover": "", "sample": ""})
    v = V.set_active("https://fish.audio/m/688ee3b54aaa48c0bfce186c00752017")
    assert v["name"] == "Henya" and V.active_id() == "688ee3b54aaa48c0bfce186c00752017"


def test_unknown_names_and_bad_ids_are_refused(store):
    with pytest.raises(V.VoiceError, match="No saved voice"):
        V.set_active("nobody")
    with pytest.raises(V.VoiceError, match="isn't a Fish Audio voice id"):
        V.add("12345")


def test_cannot_remove_the_active_voice(store):
    V.add(BAELZ, "Baelz", look_up=no_lookup)
    with pytest.raises(V.VoiceError, match="Switch to another"):
        V.remove(OLD)
    V.remove(BAELZ)
    assert [v["id"] for v in V.list_voices()["voices"]] == [OLD]


def test_rename_and_dedupe(store):
    V.add(BAELZ, "B", look_up=no_lookup)
    V.add(BAELZ, "Hakos Baelz", look_up=no_lookup)
    assert [v["name"] for v in V.list_voices()["voices"]].count("Hakos Baelz") == 1
    V.rename(BAELZ, "Bae")
    assert V.find(BAELZ)["name"] == "Bae"


def test_only_fish_audio_links_are_kept(store):
    V.add(BAELZ, "B", cover="https://evil.example/x.png", sample="javascript:alert(1)", look_up=no_lookup)
    v = V.find(BAELZ)
    assert v["cover"] == "" and v["sample"] == ""


class FakeHttp:
    def __init__(self, payload, status=200):
        self.payload, self.status, self.calls = payload, status, []

    def get(self, url, params=None, timeout=None, headers=None):
        self.calls.append((url, params, headers))
        outer = self

        class R:
            status_code = outer.status

            def json(self):
                return outer.payload
        return R()


def test_search_library_reads_fish_audio_models(store):
    V.add(BAELZ, "Baelz", look_up=no_lookup)
    http = FakeHttp({"total": 2, "items": [
        {"_id": BAELZ, "title": "Hakos Baelz", "author": {"nickname": "Q"}, "languages": ["en"],
         "tags": ["female"], "like_count": 4, "task_count": 2618, "cover_image": "coverimage/abc",
         "samples": [{"task_id": "a20002e4269d420ba820239eb291ca2d", "audio": "https://x.r2.cloudflarestorage.com/?X-Amz-Sig=1"}]},
        {"_id": BIJOU, "title": "Koseki Biboo", "samples": []},
    ]})
    res = V.search_library("baelz", page=2, http=http)
    url, params, headers = http.calls[0]
    assert url == "https://api.fish.audio/model"
    assert params["title"] == "baelz" and params["page_number"] == 2
    assert headers["Authorization"] == "Bearer test-key"
    a, b = res["items"]
    assert a["saved"] and not b["saved"]
    assert a["sample"] == "https://platform.r2.fish.audio/task/a20002e4269d420ba820239eb291ca2d.mp3"
    assert a["cover"] == "https://public-platform.r2.fish.audio/coverimage/abc"
    assert res["total"] == 2


def test_my_voices_and_a_rejected_key(store):
    http = FakeHttp({"items": [], "total": 0})
    V.search_library(mine=True, http=http)
    assert http.calls[0][1]["self"] == "true"
    with pytest.raises(V.VoiceError, match="refused the API key"):
        V.search_library("x", http=FakeHttp({}, status=401))


def test_voice_command(store):
    V.add(BAELZ, "Hakos Baelz", look_up=no_lookup)
    listing = V.command("")
    assert "* My voice" in listing and "Hakos Baelz" in listing
    assert V.command("hakos baelz") == "Voice switched to Hakos Baelz."
    assert V.active_id() == BAELZ
    assert "No saved voice" in V.command("nobody")


def test_tts_speaks_with_the_active_voice(store):
    from modules import tts
    V.add(BAELZ, "Baelz", look_up=no_lookup)
    t = tts.TTS.__new__(tts.TTS)
    assert t._reference_for("hello there") == OLD
    V.set_active(BAELZ)
    assert t._reference_for("hello there") == BAELZ          # next sentence, no restart


def test_routes_need_login_and_csrf(store, live_lumi):
    async def scenario(live):
        r = await live.local.get("/api/voices")
        assert r.status == 401
        csrf = await live.register()
        r = await live.local.get("/api/voices")
        assert r.status == 200 and (await r.json())["active"] == OLD
        r = await live.local.post("/api/voices/add", json={"id": BAELZ, "name": "Baelz"},
                                  headers={"Origin": "http://127.0.0.1:5000"})
        assert r.status == 403                                     # no CSRF token
        r = await live.local.post("/api/voices/add", json={"id": BAELZ, "name": "Baelz", "activate": True},
                                  headers={"Origin": "http://127.0.0.1:5000", "X-CSRF-Token": csrf})
        body = await r.json()
        assert r.status == 200, body
        assert body["active"] == BAELZ
        r = await live.local.post("/api/voices/active", json={"id": "nobody"},
                                  headers={"Origin": "http://127.0.0.1:5000", "X-CSRF-Token": csrf})
        assert r.status == 400
    live_lumi(scenario)
