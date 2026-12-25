"""Duo: one conversation at a time, cleaned up however it ends; limits from room_manager."""
import threading
import time
import types

import pytest

from modules import duo, prompter, room_manager as rm


def _sig():
    return types.SimpleNamespace(history=[], speech_epoch=0, terminate=False)


def test_no_two_conversations_talk_at_once(monkeypatch):
    talking, peak, order = [0], [0], []
    gate = threading.Event()

    def turns(signals, model, t, ticket, *a):
        talking[0] += 1
        peak[0] = max(peak[0], talking[0])
        order.append(ticket)
        if ticket == first:
            gate.wait(5)                  # the first is mid-line when the second arrives
        talking[0] -= 1
        return 1
    monkeypatch.setattr(duo, "_converse_turns", turns)
    first = duo._start()
    a = threading.Thread(target=duo._converse, args=(_sig(), "m", [], first, 0, 0))
    a.start()
    time.sleep(0.1)
    second = duo._start()                 # retires the first
    b = threading.Thread(target=duo._converse, args=(_sig(), "m", [], second, 0, 0))
    b.start()
    time.sleep(0.2)
    assert order == [first] and duo.running()     # the second waits its turn
    gate.set()
    a.join(5); b.join(5)
    assert peak[0] == 1 and order == [first, second] and not duo.running()


def test_a_waiting_conversation_retired_meanwhile_says_nothing(monkeypatch):
    said = []
    monkeypatch.setattr(duo, "_converse_turns", lambda *a: said.append(1) or 1)
    old = duo._start()
    duo.stop()
    assert duo._converse(_sig(), "m", [], old, 0, 0) == 0 and said == []


def test_a_crash_leaves_nothing_stuck(monkeypatch):
    def boom(*a):
        raise RuntimeError("model fell over")
    monkeypatch.setattr(duo, "_converse_turns", boom)
    rm.ROOM.banter_budget = 3
    assert duo._converse(_sig(), "m", [], duo._start(), 0, 0) == 0
    assert not duo.running() and rm.ROOM.banter_budget is None
    assert duo._conv.acquire(timeout=0.1)          # the lock was released
    duo._conv.release()


def test_word_limits_come_only_from_room_manager():
    assert not hasattr(duo, "MAX_WORDS")
    story = " ".join(f"word{i}." for i in range(200))
    assert len(duo.clean(story, "lumi", "Anthony", turn=rm.MONOLOGUE).split()) <= rm.LIMITS[rm.MONOLOGUE][1]
    assert len(duo.clean(story, "lumi", "Anthony", turn="???").split()) <= rm.LIMITS[rm.REPLY][1]


def test_longer_banter_and_a_legacy_agent_that_can_run_past_six_steps():
    assert rm.WIND_DOWN_AFTER >= 8
    assert prompter.MAX_AGENT_STEPS >= 50


@pytest.mark.usefixtures("either_style")
def test_a_conversation_stops_when_lumi_shuts_down(monkeypatch):
    monkeypatch.setattr(duo.shadow, "duo_on", lambda: True)
    sig = _sig()
    t = duo._start()
    assert duo._alive(sig, t, 0, 0)
    sig.terminate = True
    assert not duo._alive(sig, t, 0, 0)
