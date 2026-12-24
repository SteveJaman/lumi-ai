"""One list and one set of controls over every agent run (modules/agents.py)."""
from types import SimpleNamespace

import pytest

from modules import agents, autonomous_queue as q, duet_agent as duet


@pytest.fixture
def agent(tmp_path, monkeypatch):
    monkeypatch.setattr(q, "DB_PATH", str(tmp_path / "queue.db"))
    a = duet.DuetAgent(SimpleNamespace(terminate=False), enabled=True, store=duet.Store(str(tmp_path / "duet.db")))
    monkeypatch.setattr(duet, "_agent", a)
    return a


def test_nothing_yet_makes_no_file(agent):
    import os
    assert agents.runs() == [] and not os.path.exists(q.DB_PATH)


def test_every_way_in_is_one_list(agent):
    sid = q.start("tidy the notes")
    q.finish(q.start("read the news"), "task_complete", "All read.", 4)
    t = agent.store.add("find ramen")
    got = {r["goal"]: r for r in agents.runs()}
    assert got["tidy the notes"]["kind"] == "chat" and got["tidy the notes"]["can"] == ["pause", "cancel", "steer"]
    assert got["read the news"]["status"] == "done" and got["read the news"]["result"] == "All read." and not got["read the news"]["can"]
    assert got["find ramen"]["ref"] == f"task:{t['id']}" and got["find ramen"]["can"] == ["pause", "cancel", "steer"]
    assert [r["goal"] for r in agents.runs(kinds=("background",))] == ["find ramen"]
    snap = duet.snapshot(agent)
    assert {r["ref"] for r in snap["chat_runs"]} >= {f"run:{sid}"} and all(r["ref"].startswith("run:") for r in snap["chat_runs"])


def test_the_same_controls_reach_the_right_place(agent):
    sid, tid = q.start("tidy the notes"), agent.store.add("find ramen")["id"]
    assert duet.act({"action": "steer", "id": f"run:{sid}", "text": "only today's"}, agent)[0]
    assert q.control(sid)["steers"] == ["only today's"]
    assert agents.act(f"run:{sid}", "pause")[0] and q.control(sid)["pause"]
    assert not agents.act(f"run:{sid}", "resume")[0]                     # that one goes on in the chat
    assert agents.act(f"run:{sid}", "cancel")[0] and not agents.act(f"run:{sid}", "cancel")[0]
    assert agents.act(f"task:{tid}", "cancel")[0] and agent.store.get(tid)["status"] == "cancelled"
    for ref in ("", "run:", "x:1", "task:x", None):
        assert not agents.act(ref, "cancel")[0]
