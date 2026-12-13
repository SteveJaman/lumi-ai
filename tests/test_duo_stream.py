"""The Duo stream room (modules/room_manager.py, modules/duo.py): dead air, topic, wind-down."""

import asyncio
import queue
import types

import pytest

from modules import duo, gaming_mode, room_manager as rm, shadow


class Quiet(queue.Queue):
    def empty(self):              # nothing plays it in a test
        return True


@pytest.fixture
def sig(tmp_path, monkeypatch):
    monkeypatch.setattr(shadow, "STATE_PATH", str(tmp_path / "shadow_state.json"))
    monkeypatch.setitem(shadow._hooks, "push", None)
    monkeypatch.setitem(shadow._hooks, "vts", None)
    monkeypatch.setenv("LUMI_SHADOW", "1")
    monkeypatch.setenv("LUMI_DUO_STREAM", "1")
    monkeypatch.setattr(gaming_mode, "is_enabled", lambda: False)
    shadow.set_mode("duo")
    monkeypatch.setattr(rm, "ROOM", rm.RoomState())
    monkeypatch.setattr(rm.random, "random", lambda: 0.9)    # snipes, not backchannels
    return types.SimpleNamespace(history=[], tts_queue=Quiet(), AI_speaking=False, speech_epoch=0,
                                 save_history=lambda: None)


def scripted(lines, asked=None, on_call=None):
    it = iter(lines)

    def chat(messages):
        if asked is not None:
            asked.append(messages)
        if on_call:
            on_call(len(asked or []))
        return types.SimpleNamespace(content=next(it))
    return chat


def test_dead_air_waits_ten_seconds_then_thirty_once_wound_down():
    r = rm.RoomState()
    r.last_activity = 1000.0
    assert not r.dead_air_due(now=1009) and r.dead_air_due(now=1010)
    r.note_user_activity(now=1010)                     # you started typing
    assert not r.dead_air_due(now=1015)
    for i in range(rm.WIND_DOWN_AFTER):
        r.note_line("lumi" if i % 2 else "shadow", "ha.", rm.SNIPE, now=1020 + i)
    assert r.locked and r.desire_to_speak == 0.0
    assert not r.dead_air_due(now=1023 + 29) and r.dead_air_due(now=1023 + 30)
    for _ in range(rm.MAX_UNANSWERED):
        r.start_fill(now=0)
    assert not r.dead_air_due(now=99999)               # you've ignored three: they wait for you
    r.note_line("user", "hey")
    assert r.unanswered == 0 and not r.locked and r.desire_to_speak == 1.0


def test_targets_are_half_you_half_her_and_topics_follow_pivots():
    r = rm.RoomState()
    r.note_line("user", "What do you think of my new shirt?")
    assert "new shirt" in r.current_topic
    r.note_line("lumi", "It's a crime.", rm.SNIPE)
    assert r.decide_target("shadow", roll=0.49) == "User" and r.decide_target("shadow", roll=0.5) == "Lumi"
    r.note_line("shadow", "Forget the shirt, let's talk about your haircut.", rm.SNIPE)
    assert r.current_topic == "your haircut"


def test_the_monitor_starts_an_exchange_after_dead_air():
    r = rm.RoomState()
    r.last_activity = 0.0
    signals = types.SimpleNamespace(terminate=False)
    started = []

    def on_dead_air(s):
        started.append(r.unanswered)
        s.terminate = True
    asyncio.run(asyncio.wait_for(rm.dead_air_monitor(signals, lambda s: True, on_dead_air, tick=0.01, room=r), 5))
    assert started == [1]


def test_the_monitor_holds_while_something_else_is_going_on():
    r = rm.RoomState()
    r.last_activity = 0.0
    signals = types.SimpleNamespace(terminate=False)
    checks = []

    def ready(s):
        checks.append(1)
        if len(checks) >= 3:
            s.terminate = True
        return False                                   # e.g. she's speaking, or you're typing
    asyncio.run(asyncio.wait_for(rm.dead_air_monitor(signals, ready, lambda s: 1 / 0, tick=0.01, room=r), 5))
    assert r.unanswered == 0


def test_your_shirt_gets_roasted_argued_over_and_handed_back_to_you(sig):
    """'What do you think of my new shirt?': Lumi roasts it, Lux and Lumi argue, the last line
    is a punchline aimed at you, then they wait."""
    q = "What do you think of my new shirt?"
    sig.history.append({"role": "user", "content": q})
    rm.ROOM.note_line("user", q)
    rm.ROOM.note_main_reply("That shirt looks like a loading screen.", long_ask=False)
    sig.history.append({"role": "assistant", "content": "That shirt looks like a loading screen."})
    asked = []
    chat = scripted(["A loading screen would at least finish, Lumi.",
                     "Mine was funnier and you know it, Lux.",
                     "Anthony, tell her mine won. Also, burn the shirt."], asked)
    duo.after_reply(sig, "m", "That shirt looks like a loading screen.", chat_fn=chat, block=True)
    said = [(duo.speaker_of(m), m["content"]) for m in sig.history[2:]]
    assert [s for s, _ in said] == ["shadow", "lumi", "shadow"]
    assert len(asked) == 3                             # the fourth line closed it: no more
    assert rm.ROOM.locked and rm.ROOM.desire_to_speak == 0.0
    first, last = asked[0][0]["content"], asked[-1]
    assert "[Current Topic:" in first and "new shirt" in first and "You are on a stream." in first
    assert "[Target: User]" in last[0]["content"]
    assert "winding down. Deliver a final punchline" in last[1]["content"]


def test_dead_air_starts_a_back_and_forth_that_winds_down(sig):
    rm.ROOM.start_fill()
    asked = []
    chat = scripted(["Anthony, are you even listening?", "He's ignoring you, as usual.",
                     "Speaking of ignoring, let's talk about your plants.", "They're dead, like this conversation."], asked)
    duo.dead_air(sig, "m", chat_fn=chat, roll=0.1)     # Lumi opens, at you
    said = [duo.speaker_of(m) for m in sig.history]
    assert said == ["lumi", "shadow", "lumi", "shadow"]
    assert "The user (Anthony) is quiet. You are live on stream." in asked[0][1]["content"] or \
        "is quiet. You are live on stream." in asked[0][1]["content"]
    assert "[Target: User]" in asked[0][0]["content"]
    assert "winding down" in asked[3][1]["content"] and rm.ROOM.locked
    assert rm.ROOM.current_topic == "your plants"


def test_typing_stops_their_next_line(sig):
    rm.ROOM.start_fill()
    asked = []
    chat = scripted(["So, Lux.", "What do you want now?", "Nothing."], asked,
                    on_call=lambda n: duo.user_activity() if n == 2 else None)   # you start typing
    duo.dead_air(sig, "m", chat_fn=chat, roll=0.1)
    assert [m["content"] for m in sig.history] == ["So, Lux."]
    assert len(asked) == 2 and not duo.running()


def test_dead_air_waits_for_quiet_and_duo(sig, monkeypatch):
    assert duo.ready_for_dead_air(sig)
    sig.AI_speaking = True
    assert not duo.ready_for_dead_air(sig)
    sig.AI_speaking = False
    duo.user_activity()
    assert not duo.ready_for_dead_air(sig)             # you're typing
    rm.ROOM.user_active_at = 0
    shadow.set_mode("lumi")
    assert not duo.ready_for_dead_air(sig)
    shadow.set_mode("duo")
    monkeypatch.setenv("LUMI_DUO_STREAM", "0")
    assert not duo.ready_for_dead_air(sig)


def test_sending_your_message_clears_typing():
    r = rm.RoomState()
    r.note_user_activity()
    assert r.user_active()
    r.note_line("user", "here it is")
    assert not r.user_active()                         # so they can answer it right away


def test_a_bare_reaction_is_not_a_snipe():
    assert duo._is_filler("ehh?") and duo._is_filler("hmph.") and duo._is_filler("mmhm, sure")
    assert not duo._is_filler("hmph, like you'd know.")
