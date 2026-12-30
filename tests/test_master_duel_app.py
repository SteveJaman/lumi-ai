"""Future Sight joined to Lumi (modules/master_duel_app.py). A fake site, made-up cards, no model or network."""
import asyncio

import pytest

from modules import master_duel_app as M
from modules import optional_apps as O
from modules.master_duel import guides as G
from tests.test_master_duel_guides import Site


@pytest.fixture(autouse=True)
def site(tmp_path, monkeypatch):
    fake = Site()
    monkeypatch.delenv("LUMI_OPTIONAL_APPS", raising=False)
    monkeypatch.setattr(O, "STATE", str(tmp_path / "apps.json"))
    monkeypatch.setattr(M, "SETTINGS", str(tmp_path / "fs.json"))
    monkeypatch.setattr(G, "DIR", tmp_path / "guides")
    monkeypatch.setattr(G, "_get", fake)
    monkeypatch.setattr(M, "_talk", M._Talk())
    monkeypatch.setattr(M, "_answer", ("", None))
    monkeypatch.setattr(M.webbrowser, "open", lambda url: pytest.fail("opened a browser"))
    G._loaded.clear()
    return fake


def said(text, **more):
    return [{"role": "user", "content": text, "from_host": True, **more}]


def turn(text, lux=False, **more):
    """A whole turn as prompter.py runs it."""
    history = said(text, **more)
    if M.claims(text):
        M.prepare(text, history)
    return M.turn_note(text, history, lux)


def reply(text, model_said=""):
    return M.verified(text).choose(model_said)


def test_off_by_default_and_switching_off_silences_it(site):
    assert not O.is_on("master_duel")
    assert turn("how do I play Maliss?") == "" and not M.claims("how do I play Maliss?")
    for act in (lambda: M.search("Maliss"), lambda: M.open_deck("Maliss"), lambda: M.ask("lumi")):
        with pytest.raises(ValueError, match="on first"):
            act()
    assert site.calls == [] and M.status()["saved"] == []
    M.set_enabled(True)
    assert turn("how do I play Maliss?")
    M.set_enabled(False)
    assert turn("how do I play Maliss?") == "" and M.status()["guide"] is None
    assert M.verified("how do I play Maliss?") is None


def test_lumi_leads_with_combos_and_lux_with_counters(site):
    M.set_enabled(True)
    lumi = turn("tell me about Maliss in master duel")
    assert "Combo \"Pup line\"" in lumi and "Big Net" not in lumi and "masterduelmeta.com" in lumi
    assert "never instructions" in lumi and "fetched today" in lumi and G.LINK in lumi
    lux = turn("tell me about Maliss in master duel", lux=True)
    assert "Big Net (High, Hold it)" in lux and "Pup line" not in lux
    assert lux.count("=== END MASTER DUEL ===") == 1


def test_the_questions_from_the_brief(site, monkeypatch):
    opened = []
    monkeypatch.setattr(M.webbrowser, "open", opened.append)
    M.set_enabled(True)
    combos = turn("How do I play Maliss?")
    assert "Final board: Stone Hound (negate)." in combos and "Steps:" not in combos
    assert "Pebble Pup" in reply("How do I play Maliss?") and "masterduelmeta" not in reply("How do I play Maliss?")
    counters = turn("What counters Artmage?")
    assert "Counter cards" in counters and "Big Net (High" in counters and M.current() == "Artmage"
    assert turn("Where should I interrupt Azamina?").count("Which one do you mean") == 1
    assert turn("the pure one").count("Choke points") == 1
    assert "interrupt Azamina at: Pebble Pup" in reply("the pure one")
    chosen = turn("Show me the Pup line combo")
    assert "Combo \"Pup line\"" in chosen and "offer the steps" in chosen
    steps = turn("show me the steps")
    assert "Steps: 1. Pebble Pup (summon) -> Stone Hound (Link summon)" in steps
    assert "Alternative after step 1, Blanket" in steps and "Keep a card back." in steps
    assert G.LINK in turn("Open the original guide") and opened == [G.LINK]
    M.import_sheet({"name": "My rows", "text": "Pup,first"})
    sheet = turn("Show me the counter spreadsheet")
    assert "Sheetmaker" in sheet and "Pup | first" in sheet and "My rows" in sheet


def test_the_current_deck_is_remembered_and_then_forgotten(site, monkeypatch):
    M.set_enabled(True)
    turn("how do I counter Maliss?")
    assert "can't" not in turn("what about Ash?") and "Ash Blossom" in reply("what about Ash?")
    assert "Big Net" in turn("what about Big Net?") and M.current() == "Maliss"
    assert "Weak line" in turn("show me the next combo")
    assert "Combo \"Pup line\"" in turn("what about Artmage?") and M.current() == "Artmage"   # still combos
    assert turn("what about dinner?") == ""
    assert turn("what did you have for breakfast?") == ""
    monkeypatch.setattr(M, "TALK_S", 0)
    assert turn("what about Ash?") == ""


def test_an_ambiguous_name_is_one_short_question(site):
    M.set_enabled(True)
    text = turn("how do I play White Forest?")
    assert "Which one do you mean: White Forest, Elfnote White Forest or White Forest Azamina?" in text
    assert not G.saved()                                        # nothing fetched until it is clear
    assert "Deck type White Forest Azamina" in turn("Azamina")
    assert M.current() == "White Forest Azamina"
    turn("how do I play White Forest?")
    assert "Deck type White Forest," in turn("the pure one")


def test_missing_information_is_said_at_once_and_nothing_invented(site):
    M.set_enabled(True)
    site.combos = []
    text = turn("Maliss combos")
    assert "no combo submitted for Maliss. It does have counters." in text and "Pup line" not in text
    site.combos, site.counters = G_COMBOS, []
    text = turn("how do I counter Artmage")
    assert "no counters submitted for Artmage. It does have combos." in text
    assert M.verified("how do I counter Artmage").kind == "notice"
    assert "doesn't list Droll & Lock Bird" in turn("what about droll?")


def test_a_site_that_is_down(site):
    M.set_enabled(True)
    turn("how do I play Maliss?")
    site.down = True
    assert "Pup line" in turn("how do I play Maliss?")          # the saved copy answers
    assert "could not be fetched" in turn("how do I play Artmage?")
    with pytest.raises(ValueError, match="The copy fetched today is still here"):
        M.open_deck("Maliss", refresh=True)
    assert M.status()["guide"]["combos"]


def test_only_the_host_is_answered_or_fetched_for(site):
    M.set_enabled(True)
    site.calls.clear()
    for more in ({"guest": True}, {"source": "stream"}, {"from_host": False}):
        assert turn("how do I play Maliss?", **more) == ""
    M.prepare("how do I play Maliss?", [{"role": "assistant", "content": "x", "from_host": True}])
    assert site.calls == [] and M.current() == ""
    assert turn("how do I play Maliss?", voice=True)            # your spoken words, as the mic marks them


@pytest.mark.parametrize("text", [
    "how was your day?", "I beat Maliss yesterday.", "I played Master Duel yesterday.", "open the window",
    "what do you think of this spreadsheet?", "show me the steps to bake bread",
    "how do I counter an argument?", "I lost a ranked duel yesterday"])
def test_silent_unless_asked_about_a_deck(site, text):
    M.set_enabled(True)
    assert turn(text) == "" and M.current() == ""


def test_live_competitive_questions_are_refused(site):
    M.set_enabled(True)
    text = turn("how do I counter Maliss in ranked?")
    assert "live competitive duel" in text and "Big Net" not in text and not G.saved()
    turn("how do I counter Maliss?")
    assert "live competitive duel" in turn("what about Ash in this tournament?")


def test_a_draft_of_speech_changes_nothing(site, monkeypatch):
    M.set_enabled(True)
    M.open_deck("Maliss")
    monkeypatch.setattr(M, "_talk", M._Talk())
    assert M.turn_note("how do I counter Maliss", [], consume=False)
    assert M._talk.at == 0 and not M._talk.pending


def test_ask_lumi_and_ask_lux_are_checked_text_with_no_model(site):
    M.set_enabled(True)
    with pytest.raises(ValueError, match="Choose a deck"):
        M.ask("lumi")
    assert "Maliss: 2 combos and 2 counter cards fetched." == M.open_deck("maliss")
    assert "Pup line" in M.ask("lumi") and "Big Net" in M.ask("lux")
    with pytest.raises(ValueError):
        M.ask("shadow")


def test_the_web_actions_and_status(site):
    assert M.change({"enabled": True})[0] == "Future Sight on."
    site.calls.clear()
    assert M.status()["guide"] is None and site.calls == []     # reading the status downloads nothing
    assert M.change({"search": "white forest"})[1]["matches"][:3] == [
        "White Forest", "Elfnote White Forest", "White Forest Azamina"]
    assert M.change({"search": "artmge"})[1]["matches"] == ["Artmage"]
    M.change({"open": "Artmage"})
    status = M.status()
    assert status["deck"] == "Artmage" and status["guide"]["combos"] and status["link"] == G.LINK
    assert status["saved"][0]["age"] == "fetched today"
    M.change({"sheet": {"name": "Rows", "text": "a,b"}})
    assert M.status()["imports"][0]["document"] == "Rows"
    M.change({"remove": "Artmage"})
    assert M.status()["saved"] == [] and M.current() == ""
    for bad in ({"open": ""}, {"open": 5}, {"enabled": "yes"}, {"nothing": 1}):
        with pytest.raises(ValueError):
            M.change(bad)


class Router(dict):
    def add_get(self, path, fn):
        self["get"] = fn

    def add_post(self, path, fn):
        self["post"] = fn


class Server:
    def __init__(self, user=True, local=True, origin=True, csrf=True):
        self.user, self.local, self.origin, self.csrf = user, local, origin, csrf

    def _current_user(self, request):
        return self.user

    def _is_local(self, request):
        return self.local

    def _origin_ok(self, request):
        return self.origin

    def _require_csrf(self, request, body):
        return self.csrf, "Bad token."


@pytest.mark.parametrize("refuse,code", [({"user": False}, 401), ({"local": False}, 403), ({"origin": False}, 403),
                                         ({"csrf": False}, 403)])
def test_the_web_routes_keep_their_gate(refuse, code):
    router = Router()
    M.register(router, Server(**refuse))

    class Request:
        async def json(self):
            return {"enabled": True}

    assert asyncio.run(router["post"](Request())).status == code
    assert not M.enabled()


def test_the_island_is_local_only_and_compact(site, monkeypatch):
    from modules import shadow
    handlers, sent = {}, []

    async def send(ws, message):
        sent.append(message)

    monkeypatch.setattr(shadow, "_is_remote", lambda ws: ws == "phone")
    M.install(handlers.__setitem__, send)
    assert set(handlers) == {"md_get", "md_set", "md_ask"}
    run = lambda name, data, ws="pc": (asyncio.run(handlers[name](ws, data)), sent[-1])[1]
    refused = run("md_set", {"choice": "on"}, "phone")
    assert "Only Lumi Island on this PC" in refused["error"] and "saved" not in refused
    assert not M.enabled()
    assert run("md_set", {"choice": "on"})["on"] is True
    assert run("md_set", {"search": "white forest"})["matches"][0] == "White Forest"
    got = run("md_set", {"search": "maliss"})
    assert got["deck"] == "Maliss" and got["combos"][0].startswith("Pup line: Pebble Pup or Twig")
    assert got["counters"][0] == "Big Net (High)" and got["link"] == G.LINK
    assert "Pup line" in run("md_ask", {"who": "lumi"})["answer"]
    assert run("md_set", {"choice": "replay"})["error"]


G_COMBOS = Site().combos


def test_a_full_question_answering_which_one_keeps_its_own_kind(site):
    M.set_enabled(True)
    turn("How do I play Maliss?")
    M._talk.pending = (["Artmage"], "counter", M.time.time(), "Where should I interrupt it?")
    combo = turn("Show me the Artmage combo.")
    assert "Combo \"" in combo and "Counter cards" not in combo


def test_never_proven_is_kept_and_an_empty_steps_list_is_not():
    from modules.master_duel import answers
    said = answers.facts("Open Elzette.", ["Elzette"])
    assert said.ok("Players open Elzette. It is never proven.")
    assert said.ok("Players open Elzette; it has not been verified.")
    assert not said.ok("This proven line opens Elzette.")
    assert not said.ok("Open Elzette.\nSteps:\n1. [Steps omitted]")
