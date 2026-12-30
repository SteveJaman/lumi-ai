"""The Master Duel helper joined to Lumi (modules/master_duel_app.py). No game, window or model."""
import asyncio
import threading
import time

import pytest

from modules import master_duel_app as M
from modules import optional_apps as O

DECK = """Main
3 Maliss <P> Dormouse
1 Maliss <P> White Rabbit
Extra
1 Maliss <Q> Red Ransom
"""


class Idle:
    """A watcher with no window."""
    closed = 0

    def step(self):
        return None

    def disable(self):
        Idle.closed += 1


@pytest.fixture(autouse=True)
def helper(tmp_path, monkeypatch):
    monkeypatch.delenv("LUMI_OPTIONAL_APPS", raising=False)
    monkeypatch.setattr(O, "STATE", str(tmp_path / "apps.json"))
    monkeypatch.setattr(M, "SETTINGS", str(tmp_path / "md.json"))
    monkeypatch.setattr(M.knowledge, "DEFAULT_PATH", tmp_path / "none.db")
    monkeypatch.setattr(M, "_make_watcher", Idle)
    monkeypatch.setattr(M, "_now", M._Session())
    yield
    M.stop()
    if M._now.thread:
        M._now.thread.join(5)


def said(text, **more):
    return [{"role": "user", "content": text, "from_host": True, **more}]


def note(text, lux=False, **more):
    return M.turn_note(text, said(text, **more), lux)


def workers():
    return [t for t in threading.enumerate() if t.name == "master-duel" and t.is_alive()]


def ready():
    M.set_enabled(True)
    M.set_mode("practice")
    M.set_deck(DECK)
    M.set_hand("Maliss <P> Dormouse")


def test_off_by_default_with_no_worker_and_no_notes():
    assert not O.is_on("master_duel")
    assert note("what's my line with this hand?") == ""
    with pytest.raises(ValueError):
        M.set_mode("replay")
    assert not workers()


def test_worker_runs_only_with_a_mode_and_stops_when_switched_off():
    M.set_enabled(True)
    assert not workers()
    M.set_mode("replay")
    assert len(workers()) == 1
    O.set_on("master_duel", False)                  # from the Connections page
    assert M.mode() == ""
    M._now.thread.join(5)
    assert not workers() and Idle.closed


def test_live_is_never_a_mode_and_live_questions_are_refused():
    M.set_enabled(True)
    with pytest.raises(ValueError, match="disabled"):
        M.set_mode("live")
    M.set_mode("practice")
    text = note("I'm in a ranked duel, what's my line?")
    assert "disabled" in text and "Line 1" not in text
    text = note("what line in this ranked duel?")
    assert "disabled" in text and "Line 1" not in text


def test_unstated_mode_gives_no_advice():
    M.set_enabled(True)
    assert "have not said" in note("what's my line?")


def test_silent_unless_the_host_asks():
    ready()
    assert note("how was your day?") == ""
    assert note("my hand hurts") == ""
    assert note("what line do I stand in?") == ""
    assert note("I lost a ranked duel yesterday") == ""
    assert note("what line should I play?")
    assert note("what's my line?", guest=True) == ""
    assert note("what's my line?", source="stream") == ""
    assert M.turn_note("what's my line?", [{"role": "user", "content": "x"}]) == ""
    assert M.turn_note("what's my line?", [{"role": "assistant", "content": "x"}]) == ""
    assert M.turn_note("what's my line?", [], consume=False)         # a spoken draft


def test_lumi_gets_lines_lux_gets_risks_from_one_engine(monkeypatch):
    ready()
    calls = []
    real = M.analyse
    monkeypatch.setattr(M, "analyse", lambda: calls.append(1) or real())
    lumi = note("what's my line with this hand?")
    lux = note("what are the risks here?", lux=True)
    assert len(calls) == 2
    assert "Line 1:" in lumi and "Dormouse" in lumi and "is negated" in lumi
    assert "Give the risks" in lux and "Line 1:" not in lux
    for text in (lumi, lux):
        assert "Not certain" in text and "nothing has been read" in text and "banlist is unverified" in text
        assert "never a chance of winning" in text


def test_an_unrecognised_zone_means_no_line():
    ready()
    M._now.reconciler.uncertain.add("monster:0:0")
    text = note("what's my line?")
    assert "monster:0:0" in text and "Line 1" not in text and "No line was found" in text


def test_a_zone_never_taught_is_unseen_not_uncertain():
    from PIL import Image

    from modules.master_duel.perception import recognize, regions
    from modules.master_duel.perception.watcher import Watcher

    class Screen:                               # a flat drawn window: no game, no capture
        def __init__(self):
            self.frame = Image.new("RGB", (1280, 720), (10, 40, 20))

        def grab(self):
            return self.frame.copy()

    class Ocr:
        def read(self, image):
            return ""

        def close(self):
            pass

    ready()
    screen = Screen()
    w = Watcher(M._database()[0], enabled=True, capture=screen, ocr=Ocr(),
                prints=recognize.Fingerprints(None), regions=dict(regions.DEFAULTS))

    def look():                                 # a region is read once it has held still
        for _ in range(2):
            M._now.reconciler.apply(w.step())

    look()
    text = note("what's my line?")
    assert M.status()["confidence"]["uncertain"] == []
    assert "Line 1:" in text and "your field and the graveyard were not read" in text
    assert M._now.reconciler.state.cards == {}

    # A zone that was taught, then shows something unrecognised, still blocks.
    assert w.teach("monster:0:0")
    look()
    left, top, width, height = regions.picture(*screen.frame.size)
    x, y, wide, high = regions.DEFAULTS["monster:0:0"]
    at = (left + round(x * width), top + round(y * height))
    size = (round(wide * width), round(high * height))
    screen.frame.paste(Image.linear_gradient("L").resize(size).convert("RGB"), at)
    look()
    text = note("what's my line?")
    assert M.status()["confidence"]["uncertain"] == ["monster:0:0"]
    assert "monster:0:0" in text and "Line 1:" not in text


def test_the_worker_reads_into_the_state(monkeypatch):
    from modules.master_duel.perception.watcher import Observation

    class Seeing(Idle):
        def step(self):
            return Observation(lp={0: 4000}, phase="main1")

    monkeypatch.setattr(M, "_make_watcher", Seeing)
    M.set_enabled(True)
    M.set_mode("replay")
    end = time.time() + 5
    while not M._now.seen_at and time.time() < end:
        time.sleep(0.01)
    d = M.status()["diagnostics"]
    assert d["window"] and d["lp"] == [4000, 8000] and d["phase"] == "main1"


def test_deck_import_and_status():
    ready()
    s = M.status()
    assert (s["deck"]["main"], s["deck"]["extra"]) == (4, 1)
    assert not s["deck"]["check"]["ok"]                 # 4 cards, and Red Ransom is forbidden
    assert any("Red Ransom" in e for e in s["deck"]["check"]["errors"])
    assert s["database"]["banlist"] and s["database"]["schema"] == 1 and not s["database"]["local"]
    assert s["hand"] == ["Maliss Dormouse"] and s["mode"] == "practice"   # typed with its <P> tag
    with pytest.raises(ValueError, match="Unknown card"):
        M.set_hand("Not A Card")


def test_gather_injections_adds_it_after_the_clock(monkeypatch):
    import inspect
    from modules.prompter import Prompter
    src = inspect.getsource(Prompter.gather_injections)
    assert src.index("injections.append(time_anchor)") < src.index("master_duel_app.turn_note")


class Server:
    def __init__(self, user=True, local=True, origin=True, csrf=True):
        self.user, self.local, self.origin, self.csrf = user, local, origin, csrf

    def _current_user(self, r):
        return {"id": 1} if self.user else None

    def _is_local(self, r):
        return self.local

    def _origin_ok(self, r):
        return self.origin

    def _require_csrf(self, r, body):
        return self.csrf, "Bad token."


def post(server, body):
    routes = {}

    class Router:
        add_get = staticmethod(lambda path, h: routes.__setitem__("get", h))
        add_post = staticmethod(lambda path, h: routes.__setitem__("post", h))

    class Request:
        async def json(self):
            return body

    M.register(Router, server)
    return asyncio.run(routes["post"](Request())).status


@pytest.mark.parametrize("server, status", [(Server(user=False), 401), (Server(local=False), 403),
                                            (Server(origin=False), 403), (Server(csrf=False), 403),
                                            (Server(), 200)])
def test_web_changes_need_host_login_origin_and_csrf(server, status):
    assert post(server, {"enabled": True}) == status
    assert O.is_on("master_duel") == (status == 200)


def test_island_menu_and_remote_islands(monkeypatch):
    from modules import shadow
    handlers, sent = {}, []

    async def send(ws, msg):
        sent.append(msg)

    M.install(handlers.__setitem__, send)
    monkeypatch.setattr(shadow, "_is_remote", lambda ws: ws == "phone")
    asyncio.run(handlers["md_set"]("phone", {"id": 1, "choice": "replay"}))
    assert "error" in sent[-1] and not O.is_on("master_duel")
    asyncio.run(handlers["md_set"]("pc", {"id": 2, "choice": "replay"}))
    assert sent[-1]["on"] and sent[-1]["mode"] == "replay"
    asyncio.run(handlers["md_set"]("pc", {"id": 3, "choice": "off"}))
    assert not sent[-1]["on"] and sent[-1]["mode"] == ""
