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

    def again(self):
        pass

    def disable(self):
        Idle.closed += 1


@pytest.fixture(autouse=True)
def helper(tmp_path, monkeypatch):
    monkeypatch.delenv("LUMI_OPTIONAL_APPS", raising=False)
    monkeypatch.setattr(O, "STATE", str(tmp_path / "apps.json"))
    monkeypatch.setattr(M, "SETTINGS", str(tmp_path / "md.json"))
    monkeypatch.setattr(M.knowledge, "DEFAULT_PATH", tmp_path / "none.db")
    monkeypatch.setattr(M.guides, "DIR", tmp_path / "guides")
    monkeypatch.setattr(M, "_make_watcher", Idle)
    monkeypatch.setattr(M.capture, "steam_client", lambda: "steam/masterduel.exe")
    monkeypatch.setattr(M.capture.WindowCapture, "find", lambda self: 1)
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
    assert note("I played Master Duel yesterday.") == ""
    assert note("my hand hurts") == ""
    assert note("what line do I stand in?") == ""
    assert note("I lost a ranked duel yesterday") == ""
    assert note("what line should I play?")
    assert note("what's my line?", guest=True) == ""
    assert note("what's my line?", source="stream") == ""
    assert note("what's my line?", voice=True)          # the mic marks your spoken words this way
    assert M.turn_note("what's my line?", [{"role": "user", "content": "x"}]) == ""
    assert M.turn_note("what's my line?", [{"role": "assistant", "content": "x"}]) == ""
    assert M.turn_note("what's my line?", [], consume=False)         # a spoken draft


def test_follow_up_questions_get_the_facts_and_the_hand():
    ready()
    assert "Their hand, as they entered it: Maliss Dormouse." in note("what's my line?")
    ash = note("okay so what happens if they ash my dormouse")
    assert "Ash Blossom" in ash and "nothing to respond to" in ash and "Line 2:" not in ash     # it banishes, which Ash can't answer
    theirs = note("what could my opponent be playing")
    assert "Nothing of their deck has been seen" in theirs and "Line 1:" not in theirs
    assert note("what did you have for breakfast?") == ""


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


def window():
    """A drawn 1280x720 duel: bare field, and life point boxes in plain view."""
    from PIL import Image, ImageDraw
    from modules.master_duel.perception import regions
    frame = Image.new("RGB", (1280, 720), (10, 40, 20))
    draw = ImageDraw.Draw(frame)
    for player in (0, 1):
        x, y, w, h = regions.DEFAULTS[f"lp:{player}"]
        left, top, right, bottom = x * 1280, y * 720, (x + w) * 1280, (y + h) * 720
        draw.rectangle((left, top, right, bottom), fill=(90, 90, 110))
        draw.rectangle((left + 20, top + 10, right - 20, bottom - 10), fill=(245, 245, 245))
    return frame


def test_a_zone_never_taught_is_unseen_not_uncertain():
    from PIL import Image

    from modules.master_duel.perception import recognize, regions
    from modules.master_duel.perception.watcher import Watcher

    class Screen:                               # a flat drawn window: no game, no capture
        def __init__(self):
            self.frame = window()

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


class Table:
    """A drawn 16:9 window whose zones can be painted, looked at by the real watcher."""

    def __init__(self, monkeypatch):
        from modules.master_duel.perception import recognize, regions
        from modules.master_duel.perception.watcher import Watcher
        self.regions, self.frame = regions, window()
        self.watcher = Watcher(M._database()[0], enabled=True, capture=self, ocr=self,
                               prints=recognize.Fingerprints(None), regions=dict(regions.DEFAULTS))
        monkeypatch.setattr(M._now, "watcher", self.watcher)

    def grab(self):
        return self.frame.copy()

    def read(self, image):
        return ""

    def close(self):
        pass

    def paint(self, zone, seed=None):
        """Something like a card there, or the bare field again."""
        import random
        from PIL import Image
        x, y, w, h = self.regions.DEFAULTS[zone]
        size = (round(w * 1280) + 4, round(h * 720) + 4)
        if seed is None:
            art = Image.new("RGB", size, (10, 40, 20))
        else:
            r = random.Random(seed)
            art = Image.new("RGB", (6, 6))
            art.putdata([tuple(r.randrange(256) for _ in range(3)) for _ in range(36)])
            art = art.resize(size)
        self.frame.paste(art, (round(x * 1280) - 2, round(y * 720) - 2))

    def look(self, times=2):
        for _ in range(times):
            seen = self.watcher.step()
            M._now.reconciler.apply(seen)
            M._now.read.update(k for k, v in seen.zones.items() if v is not None)


def zone(name):
    return next(z for z in M.status()["field"] if z["zone"] == name)


def test_teaching_the_zones(monkeypatch):
    ready()
    table = Table(monkeypatch)
    with pytest.raises(ValueError, match="still moving"):       # not looked at yet
        M.change({"teach": "monster:0:0"})
    table.look()
    assert len(M.status()["field"]) == 22 and zone("monster:0:0")["shows"] == "unknown"
    assert "22 empty zones" in M.change({"teach": "all"})
    assert {z["shows"] for z in M.status()["field"]} == {"empty"}

    table.paint("monster:0:0", 1)
    table.look()
    assert zone("monster:0:0")["shows"] == "changed"
    assert "Line 1:" not in note("what's my line?")
    assert "your Monster Zone 1" in M.change({"teach": "monster:0:0", "card": "maliss <p> dormouse"})
    assert zone("monster:0:0") == {"zone": "monster:0:0", "name": "your Monster Zone 1", "shows": "card",
                                   "card": "Maliss Dormouse"}
    table.look()                                                # the next look agrees with you
    assert zone("monster:0:0")["shows"] == "card"
    assert len(M._now.reconciler.state.at("monster", 0)) == 1

    table.paint("monster:0:0")                                  # it leaves and comes back: known by itself
    table.look()
    assert zone("monster:0:0")["shows"] == "empty"
    table.paint("monster:0:0", 1)
    table.look()
    assert zone("monster:0:0")["card"] == "Maliss Dormouse"

    M.change({"unteach": "monster:0:0"})
    assert zone("monster:0:0")["shows"] == "unknown"
    table.look()
    assert zone("monster:0:0")["shows"] == "unknown"
    assert not M._now.reconciler.state.at("monster", 0)


def test_an_extra_monster_zone_is_read_and_the_lesson_says_whose(monkeypatch):
    ready()
    table = Table(monkeypatch)
    table.look()
    M.change({"teach": "all"})
    assert zone("emz:x:0") == {"zone": "emz:x:0", "name": "the left Extra Monster Zone", "shows": "empty", "card": ""}

    table.paint("emz:x:0", 1)
    table.look()
    assert zone("emz:x:0")["shows"] == "changed"
    M.change({"teach": "emz:x:0", "card": "Maliss <Q> Red Ransom"})
    table.paint("emz:x:1", 2)
    table.look()
    M.change({"teach": "emz:x:1", "card": "Maliss <P> Dormouse", "theirs": True})
    assert zone("emz:x:1")["card"] == "Maliss Dormouse (theirs)"
    state = M._now.reconciler.state
    assert [(c.player, c.slot) for c in state.at("emz", 0)] == [(0, 0)]
    assert [(c.player, c.slot) for c in state.at("emz", 1)] == [(1, 1)]
    assert not [c for c in M._board().at("extra") if c.card_id == state.at("emz", 0)[0].card_id]

    table.paint("emz:x:1")                          # gone, and back: the owner is known by its art
    table.look()
    assert zone("emz:x:1")["shows"] == "empty" and not state.at("emz", 1)
    table.paint("emz:x:1", 2)
    table.look()
    assert [c.slot for c in state.at("emz", 1)] == [1] and len(state.at("emz", 0)) == 1
    M.change({"unteach": "emz:x:1"})
    assert zone("emz:x:1")["shows"] == "unknown" and not state.at("emz", 1)
    for bad in ({"teach": "monster:0:0", "card": "Maliss <P> Dormouse", "theirs": True},
                {"teach": "emz:x:0", "theirs": True}):
        with pytest.raises(ValueError, match="theirs"):
            M.change(bad)


def test_graveyard_and_banished_are_what_you_note():
    ready()
    M.set_hand("")
    before = len(M._board().at("deck"))
    assert "Graveyard noted: 1 card." == M.change({"gy": "Maliss <P> Dormouse"})
    board = M._board()
    assert len(board.at("gy")) == 1 and len(board.at("deck")) == before - 1
    assert M.status()["gy"] == ["Maliss Dormouse"] and M.status()["banished"] == []
    text = note("what's my line?")
    assert "only what they noted" in text and "your field and the graveyard were not read" not in text

    with pytest.raises(ValueError, match="detail panel"):
        M.change({"note_panel": "banished"})
    M._now.inspected = (board.at("gy")[0].card_id, 1.0)
    assert "to banished" in M.change({"note_panel": "banished"})
    assert len(M._board().at("banished")) == 1 and len(M._board().at("deck")) == before - 2
    with pytest.raises(ValueError, match="Unknown card"):
        M.change({"gy": "No Such Card"})
    with pytest.raises(ValueError, match="Graveyard or banished"):
        M.change({"note_panel": "hand"})

    M.change({"reset": True})
    assert M.status()["gy"] == [] and M.status()["banished"] == []
    M.change({"gy": "Maliss <P> Dormouse"})
    M.set_mode("")
    assert M._now.piles == {"gy": [], "banished": []}


def test_the_duel_log_is_read_on_request_and_shown(monkeypatch):
    ready()
    table = Table(monkeypatch)
    table.look()
    rows = [(5.0, 10.0, 9.0, "Turn 1"), (5.0, 40.0, 9.0, "Maliss Dormouse"), (90.0, 60.0, 9.0, "Special")]
    table.lines = lambda image: rows              # this table is its own text reader
    before = M._now.reconciler.state.key()
    assert M.change({"read_log": True}) == "Duel log read: 2 lines."
    log = M.status()["log"]
    assert [sorted(e) for e in log] == [["turn", "whose"], ["action", "card", "title", "whose"]]
    assert log[1]["card"] == "Maliss Dormouse" and log[1]["action"] == "Special"
    assert M._now.reconciler.state.key() == before

    rows = []
    assert "No open duel log" in M.change({"read_log": True}) and M.status()["log"] == []
    table.lines = lambda image: None
    with pytest.raises(ValueError, match="could not be read"):
        M.change({"read_log": True})
    table.lines = lambda image: [(5.0, 10.0, 9.0, "Turn 1")]
    M.change({"read_log": True})
    M.change({"reset": True})
    assert M.status()["log"] == []
    M.set_mode("")
    with pytest.raises(ValueError, match="replay or practice"):
        M.read_log()


def test_teaching_refuses_what_it_cannot_learn(monkeypatch):
    ready()
    M._now.watcher = None
    with pytest.raises(ValueError, match="replay or a practice"):
        M.teach("monster:0:0")
    table = Table(monkeypatch)
    table.look()
    for bad, why in (({"teach": "lp:0"}, "Unknown zone"), ({"teach": "monster:0:9"}, "Unknown zone"),
                     ({"unteach": "all"}, "Unknown zone"), ({"teach": "all", "card": "Maliss <P> Dormouse"}, "one zone"),
                     ({"teach": "monster:0:0", "card": "No Such Card"}, "Unknown card"),
                     ({"teach": "monster:0:0", "card": "Maliss <P> Dormouse"}, "too plain")):
        with pytest.raises(ValueError, match=why):
            M.change(bad)
    assert not table.watcher._prints.views


def test_clearing_makes_the_worker_read_everything_again(monkeypatch):
    calls = []

    class Counting(Idle):
        def again(self):
            calls.append(1)

    monkeypatch.setattr(M, "_make_watcher", Counting)
    monkeypatch.setattr(M, "LOOK_EVERY_S", 0.01)
    ready()

    def wait(n):
        end = time.time() + 5
        while len(calls) < n and time.time() < end:
            time.sleep(0.01)
        return len(calls)

    assert wait(1) == 1
    time.sleep(0.05)
    assert len(calls) == 1
    M.change({"reset": True})
    assert wait(2) == 2


def test_the_card_data_is_read_again_only_when_it_changes(monkeypatch, tmp_path):
    from datetime import date, timedelta
    reads, real = [], M._read_database
    monkeypatch.setattr(M, "_loaded", (None, None))
    monkeypatch.setattr(M, "_read_database", lambda: reads.append(1) or real())
    M._database()
    assert M._database() is M._database() and len(reads) == 1
    path = tmp_path / "cards.db"
    monkeypatch.setattr(M.knowledge, "DEFAULT_PATH", path)
    path.write_bytes(b"not a database, long enough to be refused by sqlite" * 40)
    assert M._database()[2]["error"]
    M._database()
    assert len(reads) == 3                                      # a read that failed is not kept
    path.unlink()
    M._database()
    assert len(reads) == 4
    tomorrow = date.today() + timedelta(days=1)
    monkeypatch.setattr(M, "date", type("Day", (date,), {"today": classmethod(lambda c: tomorrow)}))
    M._database()
    assert len(reads) == 5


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
    assert d["window"] and d["lp"] == [4000, None] and d["phase"] == "main1"


def test_a_covered_field_is_said_and_not_read(monkeypatch):
    from modules.master_duel.perception.watcher import Observation
    seen = [Observation(lp={0: 4000}, turn=1), Observation(board=False)]

    class Covered(Idle):
        def step(self):
            return seen.pop(0) if len(seen) > 1 else seen[0]

    monkeypatch.setattr(M, "_make_watcher", Covered)
    M.set_enabled(True)
    M.set_mode("replay")
    end = time.time() + 5
    while M.status()["diagnostics"]["board"] and time.time() < end or len(seen) > 1:
        time.sleep(0.01)
    d = M.status()["diagnostics"]
    assert d["window"] and not d["board"]
    assert d["lp"] == [4000, None] and d["turn"] == "theirs"    # what was read before stays


def test_a_line_during_their_turn_says_so():
    ready()
    assert "opponent's turn" not in note("what's my line?")
    M._now.reconciler.turn_of = 1
    assert "opponent's turn" in note("what's my line?")


def test_deck_import_and_status():
    ready()
    s = M.status()
    assert (s["deck"]["main"], s["deck"]["extra"]) == (4, 1)
    assert not s["deck"]["check"]["ok"]                 # 4 cards, and Red Ransom is forbidden
    assert any("Red Ransom" in e for e in s["deck"]["check"]["errors"])
    assert s["database"]["banlist"] and s["database"]["schema"] == 2 and not s["database"]["local"]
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


def test_status_is_lazy_and_detection_is_current(monkeypatch):
    monkeypatch.setattr(M, "_database", lambda: pytest.fail("read when off"))
    assert not M.status()["on"]


def test_status_tracks_window_without_capturing(monkeypatch):
    M.set_enabled(True)
    assert M.status()["diagnostics"]["window"]
    monkeypatch.setattr(M.capture.WindowCapture, "find", lambda self: None)
    assert not M.status()["diagnostics"]["window"]
    assert not workers()


def test_read_is_on_demand_and_disable_is_immediate(monkeypatch):
    from modules.master_duel.perception.watcher import Observation

    calls = []
    class Reader(Idle):
        def step(self):
            calls.append(1)
            return Observation(lp={0: 7000, 1: 5000}, phase="main1", turn=0,
                               inspected=("maliss_dormouse", 0.97),
                               zones={"monster:0:1": ("maliss_dormouse", 0.94)})

    monkeypatch.setattr(M, "_make_watcher", Reader)
    monkeypatch.setattr(M, "LOOK_EVERY_S", 0.001)
    M.set_enabled(True)
    M.set_mode("practice")
    deadline = time.monotonic() + 3
    while len(calls) < 2 and time.monotonic() < deadline:
        time.sleep(0.005)
    time.sleep(0.03)
    assert len(calls) == 2
    M.read_board()
    snapshot = M.status()
    assert len(calls) == 4
    assert snapshot["diagnostics"]["inspected"]["confidence"] == 0.97
    assert snapshot["confidence"]["cards"][0]["score"] == 0.94
    O.set_on(M.APP, False)
    assert not workers() and M._now.watcher is None


def test_cancel_discards_inflight_solve(monkeypatch):
    ready()
    started = threading.Event()

    def solve(*args, cancelled, **kw):
        started.set()
        deadline = time.monotonic() + 2
        while not cancelled() and time.monotonic() < deadline:
            time.sleep(0.005)
        assert cancelled()
        return {"lines": []}

    monkeypatch.setattr(M.solver, "solve", solve)
    def run():
        with pytest.raises(ValueError, match="cancelled"):
            M.review()
    thread = threading.Thread(target=run)
    thread.start()
    assert started.wait(2)
    M.set_hand("Maliss White Rabbit")
    thread.join(3)
    assert not thread.is_alive() and not M.status()["history"]
    assert not M.status()["diagnostics"]["busy"]


def test_named_decks_lookup_and_history():
    M.set_enabled(True)
    M.change({"deck": DECK, "name": "First"})
    M.change({"deck": "Maliss White Rabbit", "name": "Other"})
    M.change({"select_deck": "First"})
    assert M.status()["deck"]["main"] == 4
    assert M.lookup("Maliss <P> Dormouse")["supported"]
    with pytest.raises(ValueError):
        M.review()
    M.set_mode("practice")
    M.set_hand("Maliss Dormouse")
    result = M.review("lux")
    assert result["warnings"] and result["lines"][0]["text"]
    assert M.status()["history"][0] == result
    M.set_hand("Maliss White Rabbit")
    assert M.status()["latest"] is None
    M.shutdown()
    assert not workers() and not M.status()["history"]


def test_a_reply_that_changes_a_fact_is_replaced_by_the_checked_answer():
    from modules.master_duel import answers
    names = ["Maliss <P> Dormouse", "Maliss <P> White Rabbit"]
    line = answers.line(["normal summon Maliss <P> White Rabbit", "activate Maliss <P> Dormouse"], names)
    good = "Normal summon White Rabbit, then use Dormouse."
    assert line.choose(good) == good
    for bad in ("Summon White Rabbit, then use Dormouse.", "Normal summon White Rabbit.", "Use Dormouse, then White Rabbit.",
                "The log is incomplete. Summon White Rabbit, then Dormouse.", ""):
        assert line.choose(bad) == line.fallback

    dead = answers.negate("activate Maliss <P> Dormouse", None, names)
    assert dead.choose("If they negate Dormouse, the line stops there.").startswith("If they negate Dormouse")
    for bad in ("You can still keep going.", "It doesn't stop, the line ends fine.", "Then use White Rabbit."):
        assert dead.choose(bad) == dead.fallback

    theirs = answers.opponent(["Azamina Ilia Silvia"], ["White Forest Azamina"], names)
    assert theirs.choose("Azamina Ilia Silvia, so my guess is White Forest Azamina.") != theirs.fallback
    assert theirs.choose("They're on White Forest Azamina.") == theirs.fallback


def test_only_the_question_asked_gets_a_checked_answer():
    from modules import master_duel_app
    master_duel_app._keep("what's my line?", "x")
    assert master_duel_app.verified("what's my line?") == "x"
    assert master_duel_app.verified("how was your day?") is None


def test_a_named_hand_trap_is_played_out_on_the_line():
    ready()
    text = note("what if they Ash my Dormouse?")
    assert "Ash Blossom" in text
    answer = M.verified("what if they Ash my Dormouse?")
    assert answer and answer.fallback and answer.choose(answer.fallback) == answer.fallback


def test_a_trap_with_nothing_to_hit_says_so(monkeypatch):
    ready()
    monkeypatch.setattr(M.analysis, "against", lambda *a, **k: None)
    assert "nothing to respond to" in note("what if they Veiler me?")
    assert M.verified("what if they Veiler me?").kind == "trap"


def test_a_trap_that_cant_answer_the_named_card_says_so_first():
    from modules.master_duel import answers
    names = ["Maliss <P> Dormouse", "Maliss <P> White Rabbit"]
    answer = answers.negate("activate Draw", ["activate Maliss <P> White Rabbit"], names, False,
                            "Ash Blossom", "Maliss <P> Dormouse")
    assert answer.fallback.startswith("Ash Blossom can't stop Maliss Dormouse")
    good = "Ash can't touch Dormouse. If they use it on the draw, activate White Rabbit."
    assert answer.choose(good) == good
    for bad in ('If they negate "activate Draw", activate White Rabbit.', "Ash stops Dormouse, so use White Rabbit."):
        assert answer.choose(bad) == answer.fallback


@pytest.mark.parametrize("heard", ["What if they asked my door man?", "What if they asked my door mount?"])
def test_a_misheard_card_name_is_read_as_the_card_in_play(monkeypatch, heard):
    monkeypatch.setattr(M, "enabled", lambda: True)
    monkeypatch.setattr(M, "mode", lambda: "practice")
    monkeypatch.setattr(M, "_card_names", lambda: ["Maliss <P> Dormouse", "Maliss <P> March Hare"])
    assert M._heard(heard) == "What if they Ash my dormouse?"
    assert M._heard("What if they asked my boss?") == "What if they asked my boss?"


def test_an_answer_with_nothing_to_check_is_said_as_written():
    assert M.answers.opponent([], [], ["Dormouse"]).choose("I don've looked.") != "I don've looked."
    assert M.answers.notice("Pick one first.").choose("No idea.") == "Pick one first."


def test_she_looks_at_the_game_only_when_asked_in_practice(monkeypatch):
    mine = [{"role": "user", "from_host": True}]
    monkeypatch.setattr(M, "enabled", lambda: True)
    monkeypatch.setattr(M, "mode", lambda: "practice")
    monkeypatch.setattr(M, "_picture", lambda: (b"png", "top: Turn 1", b"hand", []))
    assert M.look("What do you see on my board?", mine, lambda png, prompt: "Phase: Main 1")
    assert "Phase: Main 1" in M.turn_note("What do you see on my board?", mine)
    assert not M.look("Nice weather today.", mine, lambda *a: "x")
    monkeypatch.setattr(M, "mode", lambda: "")
    assert not M.look("What's my line?", mine, lambda *a: "x")


def test_field_names_come_only_from_cards_with_those_numbers(monkeypatch):
    monkeypatch.setattr(M, "_by_stats", lambda atk, de: ["Melffy Rabbys", "Melffy Puppy"])
    named = M._field_names([("Your", 300, 100, b"x")], lambda png, ask: "Melffy Rabbys.")
    assert named == [("Your", 300, 100, "Melffy Rabbys")]
    assert M._field_names([("Your", 300, 100, b"x")], lambda png, ask: "Dark Magician")[0][3] == ""


def test_chain_check_reads_the_prompt_and_the_hand(monkeypatch):
    texts = {'Maxx "C"': "During either player's turn: draw.", "Pot": "Draw 2 cards.",
             "Rabbys": "(Quick Effect): Special Summon 1 monster from your Deck."}
    monkeypatch.setattr(M, "_card", lambda said: (said, texts[said], "Effect Monster"))
    asked = M._chain_check("middle: The effect of Rabbys is activated.", 'Maxx "C", Pot')
    assert 'Maxx "C": worth it now' in asked and "Pot" not in asked
    assert "No chain question" in M._chain_check("top: Turn 1", 'Maxx "C"')


def test_chain_question_is_read_across_lines():
    for line, name in (('"Melffy Staring Contest" is activated.', "Melffy Staring Contest"),
                       ('The effect of "Melffy Rabbysn is activated.', "Melffy Rabbys")):
        assert M._ACTIVATED.search(line)[1] == name
    words = 'middle: Chain another\nmiddle: card or effect?'
    assert "what it answers could not be read" in M._chain_check(words, "")


def test_chain_question_survives_a_lost_quote_and_a_covered_hand(monkeypatch):
    names = {"Melffy Hide-and-Seek": ("Melffy Hide-and-Seek", "You can shuffle; draw 1 card.", "Continuous Spell"),
             'Maxx "C"': ('Maxx "C"', "(Quick Effect): draw each time they Special Summon.", "Effect Monster")}
    monkeypatch.setattr(M, "_card", lambda said: names.get(said))
    monkeypatch.setattr(M, "_hand_quick", (0.0, []))
    words = ('top: 360/1 oo\nmiddle: n Melffy Hide\u2014and\u2014Seek" is activated. Chain anothe\n'
             'middle: card or effect?\nbottom: Cancel\nbottom: Effect Activation')
    said = M._chain_check(words, "unreadable, 2, 6")
    assert said.startswith("Melffy Hide-and-Seek is activating")
    assert "covers their hand" in said and "nothing needs" not in said
    M._chain_check("middle right: Main 1", 'Maxx "C"')
    said = M._chain_check(words, "unreadable, 2, 6")
    assert 'Maxx "C": keep it' in said and "from the last look" in said


def test_summon_response_window_is_not_called_a_quiet_screen(monkeypatch):
    names = {'Maxx "C"': ('Maxx "C"', "(Quick Effect): draw each time they Special Summon.", "Effect Monster")}
    monkeypatch.setattr(M, "_card", lambda said: names.get(said))
    monkeypatch.setattr(M, "_hand_quick", (0.0, []))
    words = ("middle: Your opponent succeeded in Normal Summoning a\nmiddle: monster.\n"
             "middle: Activate a card or effect?\nbottom: Cancel\nbottom: Effect Activation")
    said = M._chain_check(words, 'Maxx "C"')
    assert said.startswith("Their Normal Summon went through")
    assert "before the next one" in said
