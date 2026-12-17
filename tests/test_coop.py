"""v1.2 co-op Minecraft (modules/coop.py): her own goal, orders chosen from game events,
progress in a chat card, and co-op off changing nothing."""
import json
import threading

import pytest

from modules import chat_cards, coop


STATUS = ("Your other half is playing Minecraft in the background.\n"
          "Status: health {hp}/20, hunger {food}/20, holding stone pickaxe, day, hostiles nearby: none.\n"
          "Currently: {doing}\n{order}")


def status(hp=20, food=20, doing="following you", order=""):
    line = f"Your player's current order: \"{order}\"." if order else ""
    return STATUS.format(hp=hp, food=food, doing=doing, order=line)


class Clock:
    def __init__(self):
        self.t = 1000.0

    def __call__(self):
        return self.t


@pytest.fixture
def game(monkeypatch, tmp_path):
    monkeypatch.setenv("LUMI_COOP", "1")
    monkeypatch.setenv("LUMI_CHAT_CARDS", "1")
    chat_cards.reset_for_tests(str(tmp_path / "chat_cards.json"))
    coop.reset_for_tests()
    sent, clock = [], Clock()
    c = coop.Coop(send=sent.append, active=lambda: True, clock=clock, path=str(tmp_path / "coop.json"))
    yield c, sent, clock
    chat_cards.reset_for_tests()
    coop.reset_for_tests()


def test_every_plan_step_is_an_order_the_agent_understands():
    from plugin.minecraft_bot import _parse_order
    for key, goal in coop.GOALS.items():
        assert goal["steps"], key
        for step in goal["steps"]:
            assert _parse_order(step) is not None, (key, step)
    assert set(coop.GOAL_ORDER) == set(coop.GOALS)


def test_she_works_through_her_own_goal_from_game_events(game):
    c, sent, clock = game
    assert c.turn_on("iron pickaxe").startswith("Co-op on")
    assert c.observe("", status()) == "get some wood"
    clock.t += 30
    assert c.observe("", status(order="get some wood")) is None          # busy on her own order
    assert c.observe("order_done", 'Done with the order "get some wood": 16 logs.') == "make a stone pickaxe"
    assert c.state["step"] == 1 and sent == ["get some wood", "make a stone pickaxe"]
    clock.t += 30
    assert c.observe("", status(order="make a stone pickaxe")) is None and c.state["waiting"] == ""


def test_your_order_comes_first_and_hers_resumes_after(game):
    c, sent, clock = game
    c.turn_on("house")
    c.observe("", status())
    assert sent == ["get some wood"]
    clock.t += 40
    assert c.observe("", status(order="make me a bed")) is None
    assert c.state["pending"] == "" and "your order" in c.state["waiting"]
    clock.t += 40
    assert c.observe("", status(order="make me a bed")) is None          # still yours: she waits
    clock.t += 40
    assert c.observe("", status()) == "get some wood"                    # yours is done: hers again
    assert c.state["tries"] == 0


def test_a_death_holds_the_plan(game):
    c, sent, clock = game
    c.turn_on("house")
    c.observe("", status())
    c.observe("death", "")
    clock.t += 30
    assert c.observe("", status()) is None and "things back" in c.state["waiting"]
    clock.t += coop.DEATH_HOLD_S
    assert c.observe("", status()) == "get some wood"


@pytest.mark.parametrize("hp, food, doing", [(5, 20, "x"), (20, 3, "x"), (20, 20, "escaping lava")])
def test_low_health_hunger_or_danger_hold_her_orders(game, hp, food, doing):
    c, sent, clock = game
    c.turn_on("house")
    text = status(hp=hp, food=food) + ("\nYou're in danger: lava close by." if "lava" in doing else "")
    assert c.observe("", text) is None and sent == []


def test_failed_twice_skips_the_step(game):
    c, sent, clock = game
    c.turn_on("house")
    c.observe("", status())
    c.observe("order_failed", 'I failed my order: "get some wood". I am giving up.')
    assert c.state["step"] == 0 and c.state["tries"] == 1
    clock.t += 30
    c.observe("", status())
    c.observe("order_failed", 'I failed my order: "get some wood". I am giving up.')
    assert c.state["step"] == 1


def test_someone_elses_order_finishing_doesnt_move_her_plan(game):
    c, sent, clock = game
    c.turn_on("house")
    c.observe("", status())
    c.observe("order_done", 'Done with the order "make me a bed": made a bed.')
    assert c.state["step"] == 0 and c.state["pending"] == "get some wood"


def test_a_lost_order_is_sent_again(game):
    c, sent, clock = game
    c.turn_on("house")
    c.observe("", status())
    clock.t += coop.ORDER_LOST_S + 1
    assert c.observe("", status()) == "get some wood" and c.state["tries"] == 1


def test_orders_are_spaced_and_wait_for_the_game(game):
    c, sent, clock = game
    c._active = lambda: False
    c.turn_on("house")
    assert c.observe("", status()) is None and c.state["waiting"] == "the game is off" and sent == []
    c._active = lambda: True
    assert c.observe("", status()) == "get some wood"
    clock.t += 5
    assert c.observe("order_failed", 'I failed my order: "get some wood".') is None   # within ORDER_GAP_S
    clock.t += coop.ORDER_GAP_S
    assert c.observe("", status()) == "get some wood" and len(sent) == 2


def test_a_finished_goal_picks_the_next_one(game):
    c, sent, clock = game
    c.turn_on("bed")
    assert c.observe("", status()) == "make a bed"
    clock.t += 30
    assert c.observe("order_done", 'Done with the order "make a bed": ok.') == "go home"   # the event picks the next
    clock.t += 30
    nxt = c.observe("order_done", 'Done with the order "go home": ok.')
    assert c.state["goal"] != "bed" and "bed" in c.state["done_goals"]
    assert nxt == coop.GOALS[c.state["goal"]]["steps"][0]


def test_progress_is_one_chat_card_with_stop_and_skip(game):
    c, sent, clock = game
    c.turn_on("iron pickaxe")
    c.observe("", status())
    card = chat_cards.get(coop.CARD_ID)
    assert card["kind"] == "coop" and card["state"] == "running" and card["actions"] == ["skip", "stop"]
    assert card["title"].endswith("Get an iron pickaxe") and card["body"].startswith("▶ get some wood")
    assert card["data"]["steps"] == len(coop.GOALS["iron_pickaxe"]["steps"])
    coop._shared["c"] = c
    assert chat_cards.act(coop.CARD_ID, "skip")["ok"] and c.state["step"] == 1
    assert chat_cards.get(coop.CARD_ID)["body"].startswith("✓ get some wood")
    assert chat_cards.act(coop.CARD_ID, "stop")["ok"] and not c.on()
    card = chat_cards.get(coop.CARD_ID)
    assert card["state"] == "stopped" and card["actions"] == []


def test_custom_goal_must_be_a_game_order(game):
    c, sent, clock = game
    assert c.turn_on("get 5 diamonds").startswith("Co-op on")
    assert c.steps() == ["make an iron pickaxe", "get some coal", "get 3 diamonds"]   # matched "diamonds"
    assert c.set_goal("make a stone axe") == "New goal: make a stone axe."
    assert c.steps() == ["make a stone axe"]
    assert c.set_goal("write me a poem").startswith("I don't know how")


def test_coop_off_changes_nothing(game, monkeypatch):
    c, sent, clock = game
    coop._shared["c"] = c
    assert not c.on()
    started = []
    monkeypatch.setattr(threading, "Thread", lambda *a, **k: started.append(1))
    for kind, text in (("", status()), ("death", ""), ("order_done", 'Done with the order "x": y.')):
        assert c.observe(kind, text) is None
        assert coop.observe("MinecraftAgent", kind, text) is None
        assert coop.observe_soon("MinecraftAgent", kind, text) is False
    assert sent == [] and started == [] and chat_cards.get(coop.CARD_ID) is None
    assert not __import__("os").path.exists(c._file())                   # nothing written


def test_kill_switch_wins_over_saved_state(game, monkeypatch):
    c, sent, clock = game
    c.turn_on("house")
    monkeypatch.setenv("LUMI_COOP", "0")
    assert not c.on() and c.observe("", status()) is None and sent == []
    assert c.turn_on("house") == "Co-op is switched off (LUMI_COOP=0)."


def test_only_minecraft_clients_and_bot_events(game):
    c, sent, clock = game
    coop._shared["c"] = c
    c.turn_on("house")
    assert coop.observe("Celeste", "", status()) is None
    assert coop.observe("MinecraftBot", "", status()) is None            # bot.js status isn't hers
    coop.observe("MinecraftBot", "death", "")
    assert c.state["hold_until"] > clock.t


def test_state_survives_a_restart(game, tmp_path):
    c, sent, clock = game
    c.turn_on("house")
    c.observe("", status())
    again = coop.Coop(path=c._file())
    assert again.on() and again.state["goal"] == "house" and again.state["pending"] == "get some wood"
    assert json.load(open(c._file()))["on"] is True


def test_orders_go_through_the_game_managers_inbox():
    calls = []

    class GM:
        def send_directive(self, game, text, source="web"):
            calls.append((game, text, source))
            return {"ok": True}
    sig = type("S", (), {"game_manager": GM()})()
    coop._game_send(sig)("get some wood")
    assert calls == [("minecraft", "get some wood", "lumi")]


def test_sdk_server_hands_minecraft_messages_to_coop(monkeypatch):
    from sdk import server as srv
    seen = []
    monkeypatch.setattr(coop, "observe_soon", lambda name, kind, text, signals=None: seen.append((name, kind)))
    s = srv.SDKServer.__new__(srv.SDKServer)
    s.signals = type("S", (), {})()
    client = type("C", (), {"game_name": "MinecraftAgent", "approved": True})()
    s._coop(client, "order_done", "x")
    client.game_name = "Celeste"
    s._coop(client, "", "x")
    assert seen == [("MinecraftAgent", "order_done")]


def test_command(game, monkeypatch):
    c, sent, clock = game
    coop._shared["c"] = c
    coop._shared["signals"] = None
    assert coop.command("").startswith("Co-op is off")
    assert coop.command("goal").startswith("Goals: iron_pickaxe")
    assert coop.command("on torches") == "Co-op on. My goal: light up the mine."
    assert "step 1 of 3" in coop.command("")
    assert coop.command("skip") == "Skipped that step."
    assert coop.command("off").startswith("Co-op off")


def test_a_card_button_before_any_game_status_doesnt_leave_coop_unwired(monkeypatch, tmp_path):
    from types import SimpleNamespace
    monkeypatch.setenv("LUMI_COOP", "1")
    monkeypatch.setattr(coop, "state_path", lambda: str(tmp_path / "coop_state.json"))
    coop.reset_for_tests()
    try:
        early = coop.shared()                         # chat_cards.act: Skip on an old card, no signals
        assert early._send is None
        sent = []
        gm = SimpleNamespace(send_directive=lambda game, order, source="": sent.append(order))
        sig = SimpleNamespace(game_manager=gm)
        later = coop.shared(sig)                      # the SDK hook, with signals
        assert later is early and later._send is not None
        later._send("follow me")
        assert sent == ["follow me"]
    finally:
        coop.reset_for_tests()


def test_coop_on_needs_a_word_boundary(monkeypatch, tmp_path):
    monkeypatch.setenv("LUMI_COOP", "1")
    monkeypatch.setattr(coop, "state_path", lambda: str(tmp_path / "coop_state.json"))
    coop.reset_for_tests()
    try:
        out = coop.command("online")
        assert "line" not in out.lower() or "don't know" not in out.lower()
        assert not coop.shared().on()
    finally:
        coop.reset_for_tests()
