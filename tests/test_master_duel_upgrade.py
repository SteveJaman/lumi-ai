"""Future Sight 1.12.2 backend: suggestions, the guide as data, cards, what is kept, spreadsheets and the page's
Ask. A fake site and card database, made-up cards, no network."""
import asyncio
import io
import json
import threading
import urllib.error

import pytest

from modules import master_duel_app as M
from modules import optional_apps as O
from modules.master_duel import cards as C
from modules.master_duel import decks, structured
from modules.master_duel import guides as G
from tests.test_master_duel_app import Router, Server
from tests.test_master_duel_guides import NAMES, Site

JPEG = b"\xff\xd8\xff" + b"picture"


class CardSite:
    """The card database and its image host."""

    def __init__(self):
        self.calls, self.down = [], False

    def __call__(self, url):
        self.calls.append(url)
        if self.down:
            raise OSError("offline")
        if url.startswith("https://images.ygoprodeck.com/"):
            return JPEG
        if "Nobody" in url or "Twig" in url:
            raise urllib.error.HTTPError(url, 400, "no card", {}, io.BytesIO())
        image = {k: f"https://images.ygoprodeck.com/{k}/7.jpg" for k in C.SIZES.values()}
        return json.dumps({"data": [{"id": 7, "name": "Pebble Pup", "type": "XYZ Monster", "level": 4,
                                     "atk": 100, "desc": "Barks.", "card_images": [image]}]}).encode()


@pytest.fixture(autouse=True)
def site(tmp_path, monkeypatch):
    fake, cardsite = Site(), CardSite()
    monkeypatch.delenv("LUMI_OPTIONAL_APPS", raising=False)
    monkeypatch.setattr(O, "STATE", str(tmp_path / "apps.json"))
    monkeypatch.setattr(M, "SETTINGS", str(tmp_path / "fs.json"))
    monkeypatch.setattr(G, "DIR", tmp_path / "guides")
    monkeypatch.setattr(G, "_get", fake)
    monkeypatch.setattr(C, "DIR", tmp_path / "cards")
    monkeypatch.setattr(C, "_download", cardsite)
    monkeypatch.setattr(C, "_failed", {})
    monkeypatch.setattr(M, "_talk", M._Talk())
    monkeypatch.setattr(M, "_answers", {})
    G._loaded.clear()
    M.set_enabled(True)
    fake.cards = cardsite
    return fake


def test_suggestions_are_local_and_keep_variants_apart(site):
    site.calls.clear()
    names = [s["name"] for s in M.suggest("white")["suggestions"]]
    assert names == ["White Forest", "White Forest Azamina", "Elfnote White Forest"]
    for typed, first, how in (("mal", "Maliss", "prefix"), ("malice", "Maliss", "alias"), ("SNAKE eye", "Snake-Eye",
                              "exact"), ("forest azam", "White Forest Azamina", "word"), ("artmge", "Artmage",
                              "fuzzy"), ("magician", "Dark Magician Chaos Ritual", "word")):
        got = M.suggest(typed)["suggestions"][0]
        assert (got["name"], got["match"]) == (first, how), typed
    assert M.suggest("zzzz")["suggestions"] == [] and len(M.suggest("a", 500)["suggestions"]) <= 20
    assert site.calls == [] and M.status()["library"]["searches"] == []
    M.open_deck("Maliss")
    got = M.suggest("maliss")["suggestions"][0]
    assert got["saved"] and got["card"]["name"] and got["card"]["image"].startswith("/api/masterduel/card-image?")
    assert decks.suggest("", NAMES) == []


def test_the_guide_is_data_with_stable_ids():
    M.open_deck("Maliss")
    data = M.guide_view("Maliss")
    combo = data["combos"][0]
    assert combo["title"] == "Pup line" and combo["step_count"] == 1
    assert [(c["name"], c["link"]) for c in combo["start"]] == [("Pebble Pup", "or"), ("Twig", "")]
    assert [c["name"] for c in combo["required"]] == ["Bone"]
    assert [c["link"] for c in combo["steps"][0]["cards"]] == ["arrow", ""]
    assert combo["steps"][0]["id"] == combo["id"] + ".s1" and combo["alternatives"][0]["after"] == 1
    assert data["counters"][0]["id"] == "counter:bignet" and data["counters"][0]["impact"] == "High"
    assert data["submissions"][0]["targets"][0]["name"] == "Pebble Pup" and "SOMEONE" not in json.dumps(data)
    M.open_deck("Maliss", refresh=True)
    assert M.guide_view("Maliss")["combos"][0]["id"] == combo["id"]
    old = G.load("Maliss")                                      # saved by 1.12.1: no cards kept one by one
    old = {**old, "combos": [{k: v for k, v in c.items() if k != "needs"} for c in old["combos"]]}
    old.pop("submissions")
    again = structured.guide_data(old)
    assert [c["name"] for c in again["combos"][0]["required"]] == ["Bone"] and again["submissions"] == []


def test_filters_compare_documented_cards_only():
    M.open_deck("Maliss")
    pup, weak = [c["id"] for c in M.guide_view("Maliss")["combos"]]

    def found(**query):
        return M.filtered({"deck": "Maliss", "combos": query})["combos"]

    assert [r["match"] for r in found(start=["Twig", "Bone"])] == ["exact", "exact"]
    close = found(start=["pebblepup"])
    assert close[0] == {"id": pup, "match": "partial", "have": ["Pebble Pup"], "missing": ["Bone"]}
    assert close[1]["match"] == "none" and close[1]["missing"] == ["Twig"]
    assert [r["id"] for r in found(end=["Stone Hound"])] == [pup]
    assert [r["id"] for r in found(tags=["Wet Blanket"])] == [pup]
    assert [r["id"] for r in found(title="weak")] == [weak]
    assert [r["id"] for r in found(exclude=["Bone"])] == [weak]
    assert [r["id"] for r in found(exclude_start=["Twig"])] == [pup]        # the other opener still works
    assert M.filtered({"deck": "Maliss", "counters": {"impacts": ["Low"]}})["counters"] == ["counter:stopsign"]
    with pytest.raises(ValueError):
        found(start="Twig")


def test_cards_are_asked_once_kept_and_only_for_saved_guides(site, tmp_path):
    with pytest.raises(ValueError, match="saved guide"):
        M.card_detail("pebblepup")
    M.open_deck("Maliss")
    assert site.cards.calls == []                               # saving a guide asks for no card
    got = M.card_detail("pebblepup")
    assert got["found"] and got["rank"] == 4 and got["level"] is None and got["text"] == "Barks."
    assert got["images"]["small"] == "/api/masterduel/card-image?id=pebblepup&size=small"
    assert any(r["where"] == "combo" for r in got["references"]) and "ygoprodeck" not in json.dumps(got["images"])
    assert M.card_image("pebblepup") == (JPEG, "image/jpeg") and M.card_image("pebblepup")
    M.card_detail("pebblepup")
    assert len(site.cards.calls) == 2 and (tmp_path / "cards" / "img" / "7-small.jpg").read_bytes() == JPEG
    assert M.card_detail("twig")["found"] is False and M.card_detail("twig")["unavailable"] is False
    assert len(site.cards.calls) == 4                           # by name, then by part of it, and remembered
    site.cards.down = True
    assert M.card_detail("bignet")["unavailable"] and M.card_detail("bignet")["unavailable"]
    assert len(site.cards.calls) == 5                           # a failure isn't hammered
    with pytest.raises(ValueError):
        M.card_image("pebblepup", "huge")
    assert [c["name"] for c in M.card_search("pebb")] == ["Pebble Pup"]


def test_a_picture_from_anywhere_else_is_not_fetched(site, monkeypatch):
    M.open_deck("Maliss")
    M.card_detail("pebblepup")
    record = C.cached("pebblepup")
    record["images"]["small"] = "http://127.0.0.1/secret"
    C._write(C._path("pebblepup"), record)
    site.cards.calls.clear()
    assert M.card_image("pebblepup") is None and site.cards.calls == []


def test_what_is_kept_and_the_old_file_and_browser_data(tmp_path):
    (tmp_path / "fs.json").write_text('{"deck": "Artmage"}', encoding="utf-8")
    assert M.current() == "Artmage"
    old = {"bookmarks": ["Maliss", 5], "recent": ["mal", "art"]}
    M.change({"migrate": old})
    M.change({"migrate": old})
    library = M.status()["library"]
    assert library["favorites"] == ["Maliss"] and library["searches"] == ["mal", "art"] and library["deck"] == "Artmage"
    M.open_deck("Maliss")
    pup, weak = [c["id"] for c in M.guide_view("Maliss")["combos"]]
    M.change({"selection": {"deck": "Maliss", "tab": "combos", "combo": weak}})
    M.change({"bookmark": {"kind": "combo", "deck": "Maliss", "id": pup}})
    M.change({"bookmark": {"kind": "counter", "deck": "Maliss", "id": "counter:bignet"}})
    M.change({"favorite": {"deck": "Yummy"}})
    M.search("yummy")
    library = M.status()["library"]
    assert library["combos"] == {"Maliss": weak} and library["tab"] == "combos" and M._talk.combo == 1
    assert [b["title"] for b in library["bookmarks"]] == ["Big Net", "Pup line"]
    assert library["favorites"] == ["Yummy", "Maliss"] and library["searches"][0] == "yummy"
    assert library["viewed"][0]["deck"] == "Maliss"
    M.change({"bookmark": {"kind": "combo", "deck": "Maliss", "id": pup, "on": False}})
    M.change({"clear_history": True})
    library = M.status()["library"]
    assert len(library["bookmarks"]) == 1 and library["searches"] == library["viewed"] == []
    for bad in ({"favorite": {"deck": "Nope"}}, {"bookmark": {"kind": "deck", "deck": "Maliss", "id": pup}},
                {"bookmark": {"kind": "combo", "deck": "Maliss", "id": "gone"}}, {"selection": {"tab": "x"}}):
        with pytest.raises(ValueError):
            M.change(bad)
    (tmp_path / "fs.json").write_text("{broken", encoding="utf-8")
    M.change({"favorite": {"deck": "Yummy"}})
    assert (tmp_path / "fs.json.bak").read_text(encoding="utf-8") == "{broken"


def test_spreadsheets_are_listed_renamed_and_deleted_only_when_confirmed():
    M.change({"sheet": {"deck": "Maliss", "name": "Openers", "text": "a,,c\n1,2,3"}})
    M.change({"sheet": {"deck": "Artmage", "name": "Lines", "text": "x"}})
    held = {d["document"]: d for d in M.sheets()["imports"]}
    assert held["Openers"]["rows"] == [["a", "", "c"], ["1", "2", "3"]] and held["Openers"]["columns"] == 3
    ref = {"deck": "Maliss", "id": held["Openers"]["id"]}
    M.change({"sheet_rename": {**ref, "name": "First turns"}})
    held = {d["document"]: d for d in M.sheets()["imports"]}
    ref["id"] = held["First turns"]["id"]
    with pytest.raises(ValueError, match="Confirm"):
        M.change({"sheet_delete": ref})
    M.change({"sheet_delete": {**ref, "confirm": True}})
    assert [d["document"] for d in M.sheets()["imports"]] == ["Lines"]
    with pytest.raises(ValueError, match="no longer"):
        M.change({"sheet_delete": {**ref, "confirm": True}})


def test_ask_answers_about_what_the_request_selected():
    M.open_deck("Artmage")
    M.open_deck("Maliss")
    pup, weak = [c["id"] for c in M.guide_view("Maliss")["combos"]]

    def ask(who="lumi", deck="Maliss", **context):
        return M.change({"ask": who, "deck": deck, **context})[1]

    got = ask(combo=pup, step=1, question="Explain this step")
    assert (got["kind"], got["combo"], got["step"]) == ("step", pup, 1)
    assert got["answer"] == 'Step 1 of "Pup line": Pebble Pup (summon) -> Stone Hound (Link summon).'
    assert "has 1 steps" in ask(combo=pup, question="explain step five")["answer"]
    assert ask(combo=weak, question="Explain this combo")["combo"] == weak
    assert "Twig" in ask(combo=weak)["answer"]
    assert ask(combo=pup, question="What cards do I need to start?")["answer"] == (
        '"Pup line" starts with Pebble Pup or Twig. It also needs: Bone.')
    assert "Stone Hound" in ask(combo=pup, question="What is the final board?")["answer"]
    assert "Blanket" in ask(combo=pup, question="Show me the alternative route")["answer"]
    assert ask(question="What counters this deck?")["kind"] == "counter"
    assert ask(question="What do I need to counter this deck?")["kind"] == "counter"
    assert "marked High" in ask(counter="counter:bignet", question="What does this impact rating mean?")["answer"]
    assert ask("lux", counter="counter:bignet")["card"] == "bignet"
    assert ask(question="What about Ash?")["card"] == "ashblossomjoyousspring"
    switched = ask(combo=pup, question="Switch to Artmage")
    assert switched["deck"] == "Artmage" and M.current() == "Maliss"
    assert ask(question="Switch to White Forest")["choices"][0] == "White Forest"
    assert ask(question="what's for dinner")["kind"] == "unknown"
    assert ask(question="counters in ranked")["kind"] == "live"
    assert M._talk.combo == 0                                   # one caller's selection isn't the chat's
    with pytest.raises(ValueError, match="no longer"):
        ask(combo="gone")


def test_the_chat_keeps_each_questions_answer_and_says_what_it_showed():
    said = [{"role": "user", "content": "x", "from_host": True}]
    M.prepare("how do I play Maliss?", said)
    M.turn_note("how do I play Maliss?", said)
    M.turn_note("how do I counter Maliss?", said)
    assert "Pup line" in M.verified("how do I play Maliss?").fallback
    assert "Big Net" in M.verified("how do I counter Maliss?").fallback
    note = M.turn_note("explain step one", said)
    assert 'Step 1 of "Pup line"' in note
    focus = M.status()["focus"]
    assert focus["kind"] == "steps" and focus["step"] == 1 and focus["combo"] == M.guide_view()["combos"][0]["id"]


def test_two_requests_for_one_guide_download_it_once(site):
    G.types(site)
    site.calls.clear()
    started, go = threading.Event(), threading.Event()

    def slow(url):
        started.set()
        go.wait(5)
        return site(url)

    first = threading.Thread(target=G.fetch, args=("Maliss", slow))
    first.start()
    started.wait(5)
    second = threading.Thread(target=G.fetch, args=("Maliss", site))
    second.start()
    second.join(0.2)
    go.set()
    first.join(5)
    second.join(5)
    assert len(site.calls) == 3


@pytest.mark.parametrize("refuse,code", [({"user": False}, 401), ({"local": False}, 403)])
def test_the_new_routes_are_for_this_pc_only(refuse, code):
    class Routes(Router):
        def add_get(self, path, fn):
            self[path] = fn

    router = Routes()
    M.register(router, Server(**refuse))

    class Request:
        query = {"q": "mal", "id": "pebblepup", "deck": "Maliss"}

    paths = [p for p in router if p != "post"]
    assert len(paths) == 7
    for path in paths:
        assert asyncio.run(router[path](Request())).status == code, path


def test_the_island_gets_suggestions_guides_and_pictures(monkeypatch):
    from modules import shadow
    handlers, sent = {}, []

    async def send(ws, message):
        sent.append(message)

    monkeypatch.setattr(shadow, "_is_remote", lambda ws: ws == "phone")
    M.install(handlers.__setitem__, send)
    run = lambda name, data, ws="pc": (asyncio.run(handlers[name](ws, data)), sent[-1])[1]
    M.open_deck("Maliss")
    assert run("md_get", {"suggest": "art"})["suggestions"][0]["name"] == "Artmage"
    assert run("md_get", {"guide": "Maliss"})["guide"]["combos"][0]["steps"]
    assert run("md_get", {"card": "pebblepup"})["card"]["picture"].startswith("data:image/jpeg;base64,")
    asked = run("md_ask", {"who": "lumi", "question": "final board"})
    assert asked["context"]["kind"] == "final" and "Stone Hound" in asked["answer"]
    assert "error" in run("md_get", {"card": "pebblepup"}, "phone")
    assert "card" not in sent[-1]
