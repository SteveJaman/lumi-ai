"""The ways into the Game Room: what you say, the web API, invited guests, the sisters by themselves, and what the chat knows."""

import asyncio
import time
from types import SimpleNamespace

import pytest

from modules.gameroom import auto, core, guests, mind, recall, room as rooms, routes, store, voice
from modules.gameroom import settings
from tests.test_gameroom_room import SAM, done, model, table, wait  # noqa: F401


@pytest.fixture(autouse=True)
def all_games(monkeypatch):
    """The sentences are about twelve games; the rules of one are enough here."""
    u = core.game("ultimate")
    names = {"chess": "Chess", "wordle": "Word Battle", "battleship": "Battleship", "trivia": "Trivia Showdown", "card_chaos": "Card Chaos", "social": "Social"}
    for gid, name in names.items():
        g = type(u)()
        g.id, g.name = gid, name
        if gid in ("card_chaos", "trivia"):
            g.seats, g.team_sizes = (2, 8), (2,)
        monkeypatch.setitem(core.games(), gid, g)


BOT = lambda x: {"who": "bot", "level": x}          # noqa: E731


@pytest.mark.parametrize("said,speaker,game,seats", (
    ("Lumi, play chess with me.", "lumi", "chess", ["lumi", "me"]),
    ("Lux, challenge Lumi to Wordle.", "lumi", "wordle", ["lux", "lumi"]),
    ("Both of you play against the hardest bot.", "lumi", "", ["lumi", "lux", BOT("hard")]),
    ("both of you play chess against each other", "lumi", "chess", ["lumi", "lux"]),
    ("Let's play chess", "lux", "chess", ["me", "lux"]),
    ("Can we play battleship?", "lumi", "battleship", ["me", "lumi"]),
    ("I want to play chess against the computer", "lumi", "chess", ["me", BOT("medium")]),
    ("play chess against the hardest bot", "lumi", "chess", ["lumi", BOT("hard")]),
    ("Lumi and Lux, play trivia with me", "lumi", "trivia", ["lumi", "lux", "me"]),
    ("me and Lumi against Lux and a hard bot, play card chaos", "lumi", "card_chaos", ["lumi", "me", "lux", BOT("hard")]),
    ("Do you want to play chess with me?", "lumi", "chess", ["lumi", "me"]),
    ("let Lumi and Lux play battleship", "lumi", "battleship", ["lumi", "lux"]),
    ("Lux I challenge you to chess", "lumi", "chess", ["me", "lux"]),
    ("!nothing", "lumi", None, None),
))
def test_starting_a_match_in_words(said, speaker, game, seats):
    got = voice.parse(said, speaker)
    if game is None:
        assert got is None
        return
    assert got and got["do"] == "start" and got["game"] == game
    key = lambda x: str(x)                                  # noqa: E731
    assert sorted(got["seats"], key=key) == sorted(seats, key=key)


@pytest.mark.parametrize("said", (
    "I played chess with my uncle yesterday", "do you like playing chess?", "do you play chess?", "have you ever played battleship?", "who won the chess game",
    "chess is boring", "I want to play Minecraft with you", "play some music", "play Despacito", "let's play it safe", "start the car", "what's the best way to start a chess game?",
    "my sister plays trivia on Fridays", "play the video", "I start a new job on Monday", "let's go", "the game was fun", "I lost the match", "why do you always play chess with her",
    "ultimately I want to go", "we played trivia with everyone", "let's play a game of thrones quote on repeat"))
def test_talk_about_games_stays_talk(said):
    assert voice.parse(said, "lumi") is None


@pytest.mark.parametrize("said,do", (("Pause the game.", "pause"), ("resume the match", "resume"), ("stop the game", "stop"), ("Start a rematch.", "rematch"), ("rematch!", "rematch"),
                                     ("I want to join the next round.", "next"), ("Let me spectate.", "watch"), ("let's have a game night", "night_start"), ("end the game night", "night_stop")))
def test_table_commands(said, do):
    assert voice.parse(said)["do"] == do


def test_commands_do_what_they_say(table, monkeypatch):  # noqa: F811
    monkeypatch.setattr(mind, "ask", lambda *a, **k: time.sleep(0.05) or "MOVE: nothing")
    assert voice.command(table, "pause the game", SAM) is None              # no match: not for us
    assert "Chess" in voice.command(table, "Lumi, play chess with me", SAM)
    m = table.of(SAM["pid"])
    assert {s["pid"] for s in m.seats} == {"user:sam", "lumi"}
    assert voice.command(table, "pause the game", SAM) == "" and m.status == "paused"
    assert "nothing to pause" in voice.command(table, "pause the game", SAM)
    assert voice.command(table, "resume the game", SAM) == "" and m.status == "playing"
    assert voice.command(table, "how was your day?", SAM) is None
    assert voice.command(table, "stop the game", SAM) == "" and m.status == "stopped"
    assert voice.command(table, "rematch", SAM) == ""
    new = table.of(SAM["pid"])
    assert new.id != m.id
    new.stop()
    assert "for two" in voice.command(table, "both of you play chess with me", SAM)


def test_which_game_is_asked_once(table, monkeypatch):  # noqa: F811
    monkeypatch.setattr(mind, "ask", lambda *a, **k: time.sleep(0.05) or "MOVE: nothing")
    assert voice.command(table, "Lux, play against the hardest bot", SAM) == "Which game?"
    assert "Chess" in voice.command(table, "chess", SAM)
    assert [s["pid"] for s in table.live()[0].seats if s["kind"] == "sister"] == ["lux"]


def test_a_spoken_move_goes_through_the_rules(table):  # noqa: F811
    m = table.start("ultimate", ["me", {"who": "open"}], SAM)
    m.sit(1, {"pid": "guest:a", "name": "Ann", "kind": "guest"})
    said = next((x for x in ("board five square five", "board 5 square 5", "center center") if m.game.heard(x, m.view(0), 0)), None)
    assert said, "the game reads one of these"
    assert voice.command(table, said, SAM) == "" and m.n == 1
    assert store.moves(m.id)[0]["how"] == "voice"
    assert voice.command(table, said, SAM) is None and m.n == 1             # not your turn: just talk


# ---- by themselves ----
@pytest.fixture()
def host(table, monkeypatch):  # noqa: F811
    from modules import duo_settings, gaming_mode
    table.signals = SimpleNamespace(last_message_time=0, history=[], tts_queue=None)
    monkeypatch.setattr(gaming_mode, "is_enabled", lambda: False)
    monkeypatch.setattr(duo_settings, "talking", lambda: True)
    monkeypatch.setattr(auto.Host, "_here", staticmethod(lambda: True))
    h = auto.Host(table)
    h.next_match = h.next_ask = 0
    monkeypatch.setitem(auto._host, "h", h)
    return h


def answers(monkeypatch, **say):
    asked = []

    def ask(messages, *a, **k):
        text = messages[-1]["content"]
        asked.append(text)
        if "GAME:" in text:
            return say.get("choose", "GAME: 1\nWITH: Lux or Lumi\nSAY: Come on, one round.")
        if "YES or NO" in text:
            return say.get("yes", "NO")
        time.sleep(0.05)
        return "MOVE: ?"
    monkeypatch.setattr(mind, "ask", ask)
    return asked


def test_switched_off_nothing_ever_starts(host, monkeypatch):
    asked = answers(monkeypatch)
    for _ in range(50):
        assert host.tick() == ""
    assert not asked and not host.room.live()


def test_they_start_one_when_both_want_to(host, monkeypatch):
    settings.save({"autonomous": True})
    answers(monkeypatch, yes="YES, obviously")
    assert host.tick() == "match"
    m = host.room.live()[0]
    assert m.by == "auto" and sorted(s["pid"] for s in m.seats) == ["lumi", "lux"]
    assert host.tick() == ""                                                # one at a time


def test_a_sister_may_say_no(host, monkeypatch):
    settings.save({"autonomous": True})
    answers(monkeypatch, yes="No.")
    assert host.tick() == "match"
    assert sum(s["kind"] == "bot" for s in host.room.live()[0].seats) == 1


@pytest.mark.parametrize("flag", ("do_not_disturb", "call_active", "AI_thinking", "human_speaking"))
def test_not_a_good_moment(host, monkeypatch, flag):
    settings.save({"autonomous": True, "invites": True})
    asked = answers(monkeypatch)
    setattr(host.room.signals, flag, True)
    assert host.tick() == "" and not asked
    setattr(host.room.signals, flag, False)
    host.room.signals.last_message_time = time.time()
    assert host.tick() == "" and not asked


def test_an_invitation_waits_for_your_answer(host, monkeypatch):
    settings.save({"invites": True})
    answers(monkeypatch)
    said = []
    from modules import duo
    monkeypatch.setattr(duo, "post", lambda s, who, line, **k: said.append(line))
    assert host.tick() == "asked" and said and not host.room.live()
    assert voice.command(host.room, "not now", SAM) is None and host.room.asked is None
    assert host.next_ask > time.time() + 3000
    host.next_ask = 0
    assert host.tick() == "asked"
    assert voice.command(host.room, "sure", SAM) == ""
    assert host.room.of(SAM["pid"])


# ---- the chat ----
def test_the_chat_knows_what_happened_and_nothing_hidden(table):  # noqa: F811
    m = table.start("ultimate", [BOT("hard"), BOT("easy")], SAM)
    done(m)
    m.seats[0] = {"pid": "lumi", "name": "Lumi", "kind": "sister", "mode": "own"}
    m.save()
    m.note("event", "lux", "a secret", to=[1], big=0)
    rooms._shared["r"] = table
    try:
        got = recall.add("", "lumi", "did you win at ultimate?")
        assert "Lumi remembers these relevant details:" in got and "record at Ultimate" in got and "a secret" not in got
        assert "records" not in recall.add("", "lumi", "how was your day?")
        had = "Lumi remembers these relevant details:\n- Sam likes tea\nEnd of memory recall."
        out = recall.add(had, "lumi", "who won?")
        assert out.count("End of memory recall.") == 1 and out.index("tea") < out.index("records") < out.index("End of")
    finally:
        rooms._shared.pop("r")


# ---- the web ----
class Server:
    def __init__(self):
        self.user, self.local, self.csrf, self.origin = "sam", True, True, True

    def _current_user(self, r):
        return {"username": self.user} if self.user else None

    def _is_local(self, r):
        return self.local

    def _origin_ok(self, r):
        return self.origin

    def _require_csrf(self, r, b):
        return self.csrf, "no"


def web_test(table, go):  # noqa: F811
    from aiohttp import web
    from aiohttp.test_utils import TestClient, TestServer

    async def run():
        s, app = Server(), web.Application()
        routes.register(app.router, s, table)
        async with TestClient(TestServer(app)) as c:
            async def post(url, body, **kw):
                r = await c.post(url, json=body, **kw)
                return r.status, await r.json()

            async def get(url, **kw):
                r = await c.get(url, **kw)
                return r.status, await r.json()
            await go(s, get, post)
    asyncio.run(run())


def test_the_api_end_to_end(table):  # noqa: F811
    async def go(s, get, post):
        code, m = await post("/api/gameroom", {"do": "start", "game": "ultimate", "seats": ["me", BOT("easy")]})
        assert code == 200 and m["seat"] == 0 and m["can"]
        t = time.time()
        code, m2 = await get(f"/api/gameroom/match?id={m['id']}")
        assert code == 200 and m2["view"]["names"][0]
        assert (await post("/api/gameroom", {"do": "act", "id": m["id"], "action": {"board": 0, "cell": 0}}))[0] == 200
        code, m3 = await get(f"/api/gameroom/match?id={m['id']}&since={m2['v']}")
        assert m3["v"] != m2["v"] and time.time() - t < 10
        assert (await post("/api/gameroom", {"do": "act", "id": m["id"], "action": {"board": 0, "cell": 0}}))[0] == 400
        for bad in ({"do": "nope", "id": m["id"]}, {"do": "act", "id": 5}, {"do": "start", "game": {}}, {"do": "settings", "set": {"x": 1}}, {}, {"do": "sit", "id": m["id"], "seat": "0"}):
            assert (await post("/api/gameroom", bad))[0] == 400, bad
        assert (await post("/api/gameroom", {"do": "stop", "id": m["id"]}))[1]["status"] == "stopped"
        assert (await get("/api/gameroom"))[1]["host"] is True
    web_test(table, go)


def test_who_may_do_what(table):  # noqa: F811
    async def go(s, get, post):
        _, m = await post("/api/gameroom", {"do": "start", "game": "ultimate", "seats": ["me", {"who": "open"}]})
        s.csrf = False
        assert (await post("/api/gameroom", {"do": "stop", "id": m["id"]}))[0] == 403
        s.csrf, s.origin = True, False
        assert (await post("/api/gameroom", {"do": "stop", "id": m["id"]}))[0] == 403
        s.origin, s.local = True, False                                     # your phone
        for x in ({"do": "settings", "set": {"autonomous": True}}, {"do": "delete", "all": True}, {"do": "delete", "id": m["id"]}, {"do": "invite", "id": m["id"]},
                  {"do": "revoke", "guest": "a"}, {"do": "reveal", "id": m["id"], "on": True}):
            assert (await post("/api/gameroom", x))[0] == 403, x
        assert settings.load()["autonomous"] is False
        assert (await get("/api/gameroom"))[1]["invites"] == []
        s.user = "ann"                                                      # another login doesn't run your table
        assert (await post("/api/gameroom", {"do": "stop", "id": m["id"]}))[0] == 400
        s.user = None
        for url in ("/api/gameroom", f"/api/gameroom/match?id={m['id']}", "/api/gameroom/history"):
            assert (await get(url))[0] == 401
        assert (await post("/api/gameroom", {"do": "start"}))[0] == 401
    web_test(table, go)


def test_a_guest_gets_one_table_and_nothing_else(table):  # noqa: F811
    async def go(s, get, post):
        _, m = await post("/api/gameroom", {"do": "start", "game": "ultimate", "seats": ["me", {"who": "open"}]})
        _, other = await post("/api/gameroom", {"do": "start", "game": "ultimate", "seats": ["me", BOT("easy")]})
        _, inv = await post("/api/gameroom", {"do": "invite", "id": m["id"]})
        s.user, s.local = None, False
        key = {"X-Play-Key": inv["key"]}
        assert (await get("/api/play"))[0] == 403 and (await get("/api/play", headers={"X-Play-Key": "x"}))[0] == 403
        code, seen = await get("/api/play", headers=key)
        assert code == 200 and seen["id"] == m["id"] and seen["seat"] is None and not seen["host"]
        assert (await post("/api/play", {"do": "act", "action": {}}, headers=key))[0] == 400          # no name yet
        assert (await post("/api/play", {"do": "sit", "name": "Lumi"}, headers=key))[0] == 400
        code, seen = await post("/api/play", {"do": "sit", "name": "Ann"}, headers=key)
        assert seen["seat"] == 1 and seen["status"] == "playing"
        table.get(m["id"]).act(0, {"board": 0, "cell": 0})
        assert (await post("/api/play", {"do": "act", "id": other["id"], "action": {"board": 0, "cell": 3}}, headers=key))[1]["id"] == m["id"]
        for x in ("settings", "delete", "stop", "start", "invite", "pause", "reveal", "night"):
            assert (await post("/api/play", {"do": x, "id": m["id"]}, headers=key))[0] == 400
        assert (await get("/api/gameroom", headers=key))[0] == 401
        guests.revoke(inv["id"])
        assert (await get("/api/play", headers=key))[0] == 403
    web_test(table, go)


def test_only_the_game_rooms_own_routes_are_open_to_the_phone():
    from modules.socketIO import _REMOTE_API_ALLOW
    assert {x for x in _REMOTE_API_ALLOW if "gameroom" in x[1] or "play" in x[1]} == {
        ("GET", "/api/gameroom"), ("GET", "/api/gameroom/match"), ("GET", "/api/gameroom/history"), ("POST", "/api/gameroom"), ("GET", "/api/play"), ("POST", "/api/play")}
