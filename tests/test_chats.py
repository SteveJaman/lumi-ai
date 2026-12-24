"""Chats, group chats, projects and the agent team: modules/chats.py, group_chat.py, team.py."""

import asyncio
import json
import os
import sqlite3
import time
from types import SimpleNamespace

import pytest

from modules import chats as C
from modules import duet_agent, group_chat, team
from signals import _History


class Sig:
    """Enough of Signals: a history with listeners, its save, and the busy flags."""

    def __init__(self, history=None):
        self.history_listeners = []
        self.AI_thinking = self.AI_speaking = self.terminate = self.new_message = False
        self.saved, self.events = 0, []
        self.history = list(history or [])

    def __setattr__(self, name, value):
        if name == "history":
            value = _History(value, self)
        object.__setattr__(self, name, value)

    def add_history_listener(self, fn):
        self.history_listeners.append(fn)

    def broadcast_event(self, name, data):
        self.events.append((name, data))

    def save_history(self):
        self.saved += 1


def msg(role, text, **kw):
    return {"role": role, "content": text, **kw}


@pytest.fixture
def who(monkeypatch):
    """Who has the chat, without touching the real persona files."""
    from modules import personas
    state = {"mode": "lumi"}
    mine = [{"id": "p1", "name": "Mika", "voice": ""}, {"id": "p2", "name": "Rei", "voice": ""}]
    monkeypatch.setattr(personas, "mode", lambda: state["mode"])
    monkeypatch.setattr(personas, "set_active", lambda pid: state.update(mode=pid) or "ok")
    monkeypatch.setattr(personas, "custom_list", lambda: mine)
    return state


@pytest.fixture
def store(tmp_path, monkeypatch, who):
    s = duet_agent.Store(str(tmp_path / "duet.db"))
    monkeypatch.setattr(duet_agent, "_agent", None)
    from modules import hitl_server
    monkeypatch.setattr(hitl_server, "broadcast_threadsafe", lambda p: None)
    C.reset_for_tests(s)
    yield s
    C.reset_for_tests()


@pytest.fixture
def agent(store, monkeypatch):
    a = duet_agent.DuetAgent(SimpleNamespace(terminate=False), enabled=True, store=store)
    monkeypatch.setattr(duet_agent, "_agent", a)
    return a


def titles():
    return [c["title"] for c in C.listing()["chats"]]


# ----- the channels that were there before --------------------------------------------------------
def test_old_channels_become_chats_and_keep_their_messages(tmp_path, who):
    path = str(tmp_path / "old.db")
    c = sqlite3.connect(path)
    for v in (1, 2):
        c.executescript(duet_agent._MIGRATIONS[v])
    c.execute("PRAGMA user_version = 2")
    c.executemany("INSERT INTO channels(name, created) VALUES (?, 1.0)", [(n,) for n in duet_agent.CHANNELS])
    c.execute("INSERT INTO tasks(goal, created) VALUES ('old task', 1.0)")
    c.execute("INSERT INTO channel_history VALUES ('coding', ?, 5.0)", (json.dumps([msg("user", "why slow?")]),))
    c.execute("INSERT INTO channel_history VALUES ('gaming', '[]', 6.0)")
    c.execute("INSERT INTO meta VALUES ('chat_channel', 'research')")
    c.commit()
    c.close()
    s = duet_agent.Store(path)
    C.reset_for_tests(s)
    try:
        assert s.get(1)["goal"] == "old task" and s.get(1)["kind"] == "task"
        assert sorted(titles()) == ["Coding", "General", "Research"]      # empty and unopened #gaming isn't kept
        assert C.active() == "research"
        assert s.channel_history("coding")[0]["content"] == "why slow?"
        duet_agent.Store(path)                                            # opening again changes nothing
    finally:
        C.reset_for_tests()


# ----- separate chats -----------------------------------------------------------------------------
def test_each_chat_keeps_its_own_messages(store):
    sig = Sig([msg("user", "hi"), msg("assistant", "hello!")])
    C.install(sig)
    new = C.create(sig)
    assert list(sig.history) == [] and C.active() == new["id"] and new["title"] == "New chat"
    sig.history.append(msg("user", "Hey Lumi, why is my loop slow? It takes ages."))
    assert C.get(new["id"])["title"] == "Why is my loop slow?"             # named after your first message
    sig.history.append(msg("user", "anything else?"))
    assert C.get(new["id"])["title"] == "Why is my loop slow?"
    assert titles()[0] == "Why is my loop slow?"                           # the one in use is on top

    assert C.switch(sig, "general")[0]
    assert [m["content"] for m in sig.history] == ["hi", "hello!"]
    C.switch(sig, new["id"])
    assert sig.history[-1]["content"] == "anything else?"
    C.reset_for_tests(store)                                              # a restart remembers the open chat
    assert C.active() == new["id"]
    assert ("chats_update", {"active": "general"}) in sig.events


def test_an_untouched_new_chat_is_reused(store):
    sig = Sig()
    a = C.create(sig)
    assert C.create(sig)["id"] == a["id"]
    assert C.create(sig, team=True)["team"] is True
    assert len(C.listing()["chats"]) == 2


def test_no_switching_while_she_answers(store):
    sig = Sig([msg("user", "hi")])
    sig.AI_thinking = True
    with pytest.raises(C.ChatError, match="finished answering"):
        C.create(sig)
    sig.AI_thinking = False
    other = C.create(sig)
    sig.AI_speaking = True
    ok, text = C.switch(sig, "general")
    assert not ok and "finished answering" in text and C.active() == other["id"]
    assert C.switch(sig, "nope") == (False, "That chat isn't there any more.")


def test_rename_pin_and_delete(store, monkeypatch):
    from modules import chat_archive
    gone = []
    monkeypatch.setattr(chat_archive, "forget", gone.append)
    sig = Sig([msg("user", "hi")])
    a = C.create(sig, title="Trip")
    C.edit(a["id"], title="  Japan   trip ", pinned=True)
    assert titles()[0] == "Japan trip"
    with pytest.raises(C.ChatError):
        C.edit(a["id"], title="  ")
    sig.history.append(msg("user", "secret"))
    C.delete(sig, a["id"])
    assert C.get(a["id"]) is None and C.active() == "general" and gone == [a["id"]]
    assert [m["content"] for m in sig.history] == ["hi"] and store.channel_history(a["id"]) == []
    C.delete(sig, "general")                                              # the last one leaves a fresh chat
    left = C.listing()["chats"]
    assert len(left) == 1 and left[0]["title"] == "New chat" and list(sig.history) == []


@pytest.mark.parametrize("text, title", [
    ("hi lumi, plan my week", "Plan my week"), ("!help", ""), ("", ""), ("hello", "Hello"),
    ("read https://www.example.com/a?b=1 please", "Read example.com please"),
    ("x" * 30 + " " + "y" * 40, "X" + "x" * 29 + "…"),
])
def test_titles(text, title):
    assert C.title_from(text) == title


def test_chat_command(store):
    sig = Sig([msg("user", "talk about zelda"), msg("user", "!chat new Recipes")])
    assert C.command(sig, " new Recipes") == "Started “Recipes”."
    assert store.channel_history("general")[-1]["content"] == "talk about zelda"      # not the command
    assert C.command(sig, "") .startswith("Your chats: [Recipes]")
    sig.AI_thinking = True                                                # it runs mid-turn: allowed
    assert C.command(sig, "gener") == "Opened “General”."
    assert "No chat called" in C.command(sig, "nope")


def test_memory_picks_up_where_it_left_off_in_each_chat(store):
    sig = Sig([msg("user", "a", archive_id=1), msg("user", "b", archive_id=2)])
    C.mark_reflected("general", sig.history[:1])
    C.create(sig)
    assert C.reflected(sig.history) == 0
    sig.history.append(msg("user", "c", archive_id=3))
    assert C.reflected(sig.history) == 0
    C.mark_reflected(C.active(), sig.history)
    assert C.reflected(sig.history) == 1
    C.switch(sig, "general")
    assert C.reflected(sig.history) == 1                                  # "b" is still to be read
    assert C.reflected([msg("user", "no archive")]) is None


def test_an_untouched_new_chat_is_not_kept(store):
    sig = Sig([msg("user", "hi")])
    empty = C.create(sig)
    C.switch(sig, "general")
    assert C.get(empty["id"]) is None                          # nothing written, nothing set up
    used = C.create(sig)
    sig.history = [msg("user", "rice?")]
    C.switch(sig, "general")
    assert C.get(used["id"]) and [m["content"] for m in sig.history] == ["hi"]


# ----- projects -----------------------------------------------------------------------------------
def test_projects_hold_chats_and_their_instructions(store):
    sig = Sig()
    p = C.save_project(name="Thesis", instructions="Cite in APA.")
    ch = C.create(sig, project_id=p["id"])
    ctx = C.ChatContext(sig)
    assert "Cite in APA." in ctx.get_prompt_injection().text and "Thesis" in ctx.get_prompt_injection().text
    C.switch(sig, "general")
    assert ctx.get_prompt_injection().text == ""
    C.save_project(p["id"], instructions="Cite in MLA.")
    assert C.project(p["id"])["name"] == "Thesis" and C.project(p["id"])["instructions"] == "Cite in MLA."
    phone = C.listing(private=False)["projects"][0]
    assert "instructions" not in phone and "team" not in phone
    C.delete_project(p["id"])
    assert C.get(ch["id"])["project_id"] is None                          # the chat stays
    with pytest.raises(C.ChatError):
        C.save_project(name="  ")
    with pytest.raises(C.ChatError):
        C.create(sig, project_id="p_gone")


# ----- groups -------------------------------------------------------------------------------------
def test_group_members_and_who_answers(store, who):
    sig = Sig()
    with pytest.raises(C.ChatError):
        C.create(sig, kind="group", members=["lumi"])
    with pytest.raises(C.ChatError):
        C.create(sig, kind="group", members=["lumi", "ghost"])
    C.create(sig, kind="group", members=["lumi", "shadow"])
    assert who["mode"] == "duo" and C.group_members() == []               # that pair is Duo's
    C.switch(sig, "general")
    assert who["mode"] == "lumi"
    g = C.create(sig, kind="group", members=["lumi", "shadow", "p1"])
    assert g["title"] == "Lumi, Lux, Mika" and C.group_members() == ["lumi", "shadow", "p1"]
    assert "Lux, Mika" in C.prompt_text()


def test_who_speaks_next():
    names = {"lumi": "Lumi", "shadow": "Lux", "p1": "Mika"}
    three = ["lumi", "shadow", "p1"]
    first = SimpleNamespace(choice=lambda x: x[0])
    assert group_chat.pick("Mika, thoughts? Lumi?", three, "", names) == ["p1", "lumi"]
    assert group_chat.pick("what does everyone think", three, "lumi", names) == ["shadow", "p1", "lumi"]
    assert group_chat.pick("nice weather", three, "shadow", names, first) == ["p1", "lumi"]
    assert group_chat.named("illumination", three, names) == []


def test_the_rest_of_the_group_follows(store, who):
    sig = Sig()
    C.create(sig, kind="group", members=["lumi", "shadow", "p1"])
    sig.history.append(msg("user", "Lumi, Lux: tea or coffee?"))
    assert group_chat.lead(sig, "Lumi, Lux: tea or coffee?") == ["shadow"] and who["mode"] == "lumi"
    sig.history.append(msg("assistant", "Tea."))
    asked = []

    def fake(messages):
        asked.append(messages)
        return SimpleNamespace(content="<think>hm</think>[Lux]: Coffee. Black.\nLumi: no")
    group_chat.follow(sig, "m", ["shadow"], chat_fn=fake, block=True)
    assert sig.history[-1]["content"] == "Coffee. Black." and sig.history[-1]["speaker"] == "shadow"
    assert "[Lumi]: Tea." in asked[0][1]["content"] and not group_chat.running()

    def slow(messages):                                                   # you speak first: she drops it
        sig.history.append(msg("user", "never mind"))
        return SimpleNamespace(content="too late")
    group_chat.follow(sig, "m", ["p1"], chat_fn=slow, block=True)
    assert sig.history[-1]["content"] == "never mind"


def test_other_members_lines_are_labelled_in_the_prompt():
    from modules.prompter import _label_group_message
    names = {"lumi": "Lumi", "shadow": "Lux", "p1": "Mika"}
    m = msg("assistant", "tea", speaker="p1")
    e = dict(m)
    assert _label_group_message(e, m, "", names) == "user" and e["content"] == "[Mika]: tea"
    e = dict(m)
    assert _label_group_message(e, m, "p1", names) == "assistant" and e["content"] == "tea"


# ----- the agent team -----------------------------------------------------------------------------
def test_plans_are_checked():
    ro = team.roster()
    steps = team.parse_plan('Sure! {"steps": [{"id": 1, "agent": "Researcher", "task": "find it", "needs": [2]},'
                            '{"id": 2, "agent": "hacker", "task": "x"}, {"id": 3, "agent": "writer", "task": "write",'
                            '"needs": [1, 9]}]}', ro)
    assert [(s["id"], s["agent"], s["needs"]) for s in steps] == [(1, "researcher", []), (2, "writer", [1])]
    assert team.parse_plan("no idea", ro) == [] and len(team.fallback_plan("g", ro)) == 1
    many = json.dumps({"steps": [{"id": i, "agent": "writer", "task": "t"} for i in range(20)]})
    assert len(team.parse_plan(many, ro)) == team.MAX_STEPS


def test_team_settings_are_cleaned():
    cfg = team.clean_config({"off": ["coder", "x"], "custom": [
        {"name": "Travel Agent", "job": "Plan trips", "web": 1}, {"name": "Writer", "job": "taken"}, {"name": ""}]})
    assert cfg == {"off": ["coder"], "custom": [{"id": "travel_agent", "name": "Travel Agent", "job": "Plan trips",
                                                 "web": True, "code": False}]}
    ro = team.roster(cfg)
    assert "coder" not in ro and ro["travel_agent"]["tools"] == duet_agent.TOOL_NAMES + duet_agent.FILE_TOOLS
    assert team.roster({"off": list(team.ROLES)})                         # never an empty team
    change = set(duet_agent.CHANGE_TOOLS)                                 # only the coder changes files
    assert {k: set(r["tools"]) & change for k, r in team.roster().items() if set(r["tools"]) & change} == {
        "coder": change, "checker": {"run_command"}}
    mine = team.roster({"custom": [{"name": "Builder", "job": "build", "code": True}]})["builder"]
    assert change <= set(mine["tools"]) and "web_search" not in mine["tools"]
    assert all(duet_agent.protected(t) for t in change)                   # no standing rule can wave them through


class _Call:
    def __init__(self, name, args):
        self.function = SimpleNamespace(name=name, arguments=args)

    def as_ollama(self):
        return {"function": {"name": self.function.name, "arguments": self.function.arguments}}


def _resp(content="", calls=()):
    return SimpleNamespace(content=content, tool_calls=[_Call(n, a) for n, a in calls])


def test_a_team_run_answers_in_its_chat(store, agent, monkeypatch, tmp_path):
    sig = Sig()
    agent.signals = sig
    agent.tasks_dir = str(tmp_path)
    p = C.save_project(name="Trips", instructions="Budget: $40.")
    ch = C.create(sig, project_id=p["id"], team=True)
    team.start(sig, ch["id"], "find ramen\nand write it up")
    assert sig.history[-1]["content"] == "find ramen\nand write it up"
    with pytest.raises(C.ChatError, match="still on your last request"):
        team.start(sig, ch["id"], "more")
    replies = [
        _resp('{"steps": [{"id": 1, "agent": "researcher", "task": "find ramen"},'
              '{"id": 2, "agent": "writer", "task": "write it up", "needs": [1]}]}'),
        _resp(calls=[("task_next", {})]),
        _resp(calls=[("web_search", {"query": "ramen"})]),
        _resp(calls=[("task_complete", {"id": 1, "result": "Ramen Ya, $14."})]),
        _resp("Go to Ramen Ya."),
        _resp("Ramen Ya is your place: $14."),
    ]
    prompts = []

    def chat(messages, tools):
        prompts.append((messages, [t["function"]["name"] for t in tools or []]))
        return replies.pop(0)
    monkeypatch.setattr(agent, "_chat_fn", lambda: chat)
    monkeypatch.setattr(agent, "_tool_fn", lambda tid: lambda name, args: "1. Ramen Ya, 4.7 stars, $14 bowl")
    monkeypatch.setattr(agent, "_gate_for", lambda tid: lambda: None)
    C.switch(sig, "general")                                              # you went elsewhere meanwhile
    agent.run_task(store.next_queued())

    run = team.latest(ch["id"])
    assert run["status"] == "done" and run["phase"] == "done"
    assert [(s["name"], s["status"]) for s in run["steps"]] == [("Researcher", "done"), ("Writer", "done")]
    assert not replies and "Budget: $40." in prompts[0][0][1]["content"]
    assert "Ramen Ya, $14." in prompts[4][0][1]["content"] and prompts[4][1] == []      # the writer has no tools
    assert "save_report" not in prompts[1][1] and "write_file" not in prompts[1][1]
    assert not list(sig.history)                                          # not in the chat you're in
    C.switch(sig, ch["id"])
    assert sig.history[-1]["content"] == "Ramen Ya is your place: $14." and sig.history[-1]["source"] == "team"
    C.delete(sig, ch["id"])
    assert team.latest(ch["id"]) is None


def test_unseen_names_flags_what_nobody_read():
    seen = "Swift-Cantrell Park is open 6 a.m. Kennesaw Mountain National Battlefield Park charges $5."
    text = ("**Review of Saturday Plan:**\nThe Swift-Cantrell Park hours are right. Kennesaw Mountain costs $5.\n"
            "1. **Pine Mountain Park** (in Canton) is free.")
    assert team.unseen_names(text, seen + " a saturday plan") == ["Pine Mountain Park"]
    assert team.unseen_names("The Saturday plan. The Burnt Hickory Parking Lot is open.", "Burnt Hickory: 6:30 am") == []
    parks = "City parks: Depot Park | Fairfax Park"                       # a real run flagged this one
    assert team.unseen_names("- Morning: Visit Depot Park. Acorn City Park is next.", parks) == ["Acorn City Park"]


def test_an_invented_place_is_kept_out_of_the_answer(store, agent, monkeypatch, tmp_path):
    """From a real run: the checker suggested a park from memory and the answer cited it as a source."""
    sig = Sig()
    agent.signals = sig
    agent.tasks_dir = str(tmp_path)
    ch = C.create(sig, team=True)
    team.start(sig, ch["id"], "find a free park")
    url = "https://www.kennesaw-ga.gov/parks"
    replies = [
        _resp('{"steps": [{"id": 1, "agent": "researcher", "task": "find a park"},'
              '{"id": 2, "agent": "writer", "task": "write it up", "needs": [1]},'
              '{"id": 3, "agent": "checker", "task": "check it", "needs": [2]}]}'),
        _resp(calls=[("task_next", {})]),
        _resp(calls=[("browse_url", {"url": url})]),
        _resp(calls=[("task_complete", {"id": 1, "result": "Swift-Cantrell Park is free."})]),
        _resp("Go to Swift-Cantrell Park."),
        _resp(calls=[("task_next", {})]),
        _resp(calls=[("web_search", {"query": "free parks"})]),
        _resp(calls=[("task_fail", {"id": 1, "reason": "It missed Pine Mountain Park, which is free."})]),
        _resp("Visit Swift-Cantrell Park, then Pine Mountain Park."),
        _resp("Visit Swift-Cantrell Park."),
    ]
    prompts = []

    def chat(messages, tools):
        prompts.append("\n".join(str(m.get("content") or "") for m in messages))
        return replies.pop(0)
    monkeypatch.setattr(agent, "_chat_fn", lambda: chat)
    monkeypatch.setattr(agent, "_tool_fn", lambda tid: lambda name, args: "Swift-Cantrell Park: free entry. " * 20)
    monkeypatch.setattr(agent, "_gate_for", lambda tid: lambda: None)
    agent.run_task(store.next_queued())
    assert not replies
    answer = sig.history[-1]["content"]
    assert answer == f"Visit Swift-Cantrell Park.\n\nPages read:\n- {url}"
    assert not any(team.UNSEEN_NOTE in p for p in prompts)                # it's for later agents, not the answer
    assert any("Result from the Researcher (step 1)" in p and "Result from the Writer (step 2)" in p
               and "check it" in p for p in prompts)                      # it sees the research, not just the draft


def test_the_team_needs_background_tasks(store):
    with pytest.raises(C.ChatError, match="background tasks"):
        team.start(Sig(), "general", "hi")


# ----- web app, phone, Island ---------------------------------------------------------------------
def test_routes(live_lumi, store):
    async def scenario(live):
        assert (await live.local.get("/api/chats")).status == 401
        csrf = await live.register()
        got = await (await live.local.get("/api/chats")).json()
        assert got["active"] == "general" and got["run"] is None and got["roles"] and got["people"]
        hdr = {"Origin": "http://127.0.0.1:5000"}
        r = await live.local.post("/api/chats", json={"action": "new", "title": "X"}, headers=hdr)
        assert r.status == 403 and len(C.listing()["chats"]) == 1         # no CSRF token
        hdr["X-CSRF-Token"] = csrf
        r = await live.local.post("/api/chats", json={"action": "new", "title": "X"}, headers=hdr)
        body = await r.json()
        assert r.status == 200 and body["active"] != "general"
        r = await live.local.post("/api/chats", json={"action": "open", "id": "nope"}, headers=hdr)
        assert r.status == 400
    live_lumi(scenario)


def test_a_phone_only_opens_and_starts_chats(store):
    from modules import socketIO
    assert {("GET", "/api/chats"), ("POST", "/api/chats")} <= set(socketIO._REMOTE_API_ALLOW)
    sig = Sig([msg("user", "hi")])
    for body in ({"action": "delete", "id": "general"}, {"action": "edit", "id": "general", "title": "x"},
                 {"action": "run", "text": "x"}, {"action": "project_save", "name": "x"},
                 {"action": "new", "team": True}):
        with pytest.raises(C.ChatError, match="on this PC"):
            C.act(sig, body, local=False)
    C.act(sig, {"action": "new"}, local=False)
    C.act(sig, {"action": "open", "id": "general"}, local=False)
    assert C.active() == "general"


def test_recent_chats_and_their_previews_stay_on_this_pc(live_lumi, store):
    from modules import socketIO
    assert ("GET", "/api/chats/recent") not in set(socketIO._REMOTE_API_ALLOW)
    sig = Sig([msg("user", "hi"), msg("assistant", "第一行\n second   line")])
    rows = C.recent(sig)
    assert rows[0]["preview"] == {"who": "Lumi", "text": "第一行 second line"}
    C.act(sig, {"action": "new", "title": "Empty one"}, local=True)
    assert next(r for r in C.recent(sig, 9) if r["title"] == "Empty one")["preview"] is None

    async def scenario(live):
        assert (await live.local.get("/api/chats/recent")).status == 401
        await live.register()
        r = await live.local.get("/api/chats/recent")
        assert r.status == 200 and 1 <= len((await r.json())["chats"]) <= 3
    live_lumi(scenario)


def test_a_teams_progress_comes_from_its_plan():
    import json
    row = {"id": 1, "goal": "g", "kind": "team", "status": "running", "steer": "[]", "team": json.dumps({"steps": [
        {"name": "Coder", "task": "a", "status": "done"}, {"name": "Checker", "task": "b", "status": "running"}, {"status": "waiting"}]})}
    assert duet_agent._public(row)["progress"] == {"done": 1, "total": 3, "now": "Checker: b"}
    for team in ("", "{}", "not json", None):
        assert "progress" not in duet_agent._public({**row, "team": team})
    assert "progress" not in duet_agent._public({**row, "kind": "single"})


def test_the_run_keeps_its_last_three_steps_for_home():
    from modules import activity_feed as af
    af._current.clear()
    af.run_started("Tidy up")
    for i, name in enumerate(("list_dir", "read_file", "search_files", "web_search")):
        af.tool_started(name, {})
        af.tool_finished(name, i != 3)
    assert [(r["name"], r["ok"]) for r in af._current["recent"]] == [("web_search", False), ("search_files", True), ("read_file", True)]
    af.run_finished("task_complete", "ok")
    assert not af._current
    af._result = None


def test_island_handlers(store, monkeypatch):
    from modules import hitl_server
    handlers, sent = {}, []
    monkeypatch.setattr(hitl_server, "register_handler", lambda n, fn: handlers.__setitem__(n, fn))

    async def send(ws, payload):
        sent.append(payload)
    monkeypatch.setattr(hitl_server, "send", send)
    sig = Sig([msg("user", "hi")])
    C.install_island(sig)
    assert set(handlers) == {"chats", "chat_open", "chat_new"}
    asyncio.run(handlers["chat_new"](object(), {"id": 1}))
    assert sent[-1]["ok"] and sent[-1]["active"] != "general" and list(sig.history) == []
    sig.AI_speaking = True
    asyncio.run(handlers["chat_open"](object(), {"id": 2, "chat": "general"}))
    assert sent[-1]["ok"] is False and sent[-1]["id"] == 2


def test_the_memory_loop_survives_a_swap():
    """Opening another chat mid-reflection used to end the memory thread with an IndexError."""
    src = open("modules/memory.py", encoding="utf-8").read()
    loop = src[src.index("while not self.signals.terminate:"):]
    loop = loop[: loop.index("_mark_chat_reflected(chat_id, history)")]
    assert "self.signals.history[" not in loop


def test_wired_into_lumi():
    assert "ChatContext(signals, enabled=True)" in open("main.py", encoding="utf-8").read()
    p = open("modules/prompter.py", encoding="utf-8").read()
    assert "chats.install_island(self.signals)" in p and 'startswith("!chat ")' in p
    assert "group_chat.lead(self.signals" in p and "group_chat.follow(self.signals" in p
    assert "chats.register(r, self)" in open("modules/socketIO.py", encoding="utf-8").read()


# ----- what the team thinks -----------------------------------------------------------------------
def test_the_teams_thinking_is_shown_kept_and_not_handed_on(store, agent, monkeypatch, tmp_path):
    sig = Sig()
    agent.signals, agent.tasks_dir = sig, str(tmp_path)
    ch = C.create(sig, team=True)
    team.start(sig, ch["id"], "find ramen")
    replies = [("hm, plan it", _resp('{"steps": [{"id": 1, "agent": "researcher", "task": "find ramen"},'
                                     '{"id": 2, "agent": "writer", "task": "write it", "needs": [1]}]}')),
               ("I should search", _resp(calls=[("web_search", {"query": "ramen"})])),
               ("got it", _resp(calls=[("task_complete", {"id": 1, "result": "Ramen Ya, $14."})])),
               ("keep it short", _resp("Go to Ramen Ya.")),
               ("lead with the place", _resp("Ramen Ya is your place."))]
    prompts, sent = [], []

    def chat(messages, tools, on_thinking=None, on_start=None):
        prompts.append(json.dumps(messages))
        thought, reply = replies.pop(0)
        on_start()
        on_thinking("dropped: a reply to you came first")
        on_start()                                                        # begun again
        for piece in thought.split(" "):
            on_thinking(piece + " ")
        live = team.thoughts(run_id)
        assert any(i.get("live") for items in live.values() for i in items)
        return reply
    chat.thinks = True
    run_id = store.next_queued()["id"]
    monkeypatch.setattr(team, "_send", sent.append)
    monkeypatch.setattr(agent, "_chat_fn", lambda: chat)
    monkeypatch.setattr(agent, "_tool_fn", lambda tid: lambda name, args: "1. Ramen Ya, $14 bowl")
    monkeypatch.setattr(agent, "_gate_for", lambda tid: lambda: None)
    agent.run_task(store.next_queued())

    got = team.thoughts(run_id)
    assert list(got) == ["plan", "1", "2", "answer"] and run_id not in team._live
    assert [(i["kind"], i["text"]) for i in got["1"]] == [
        ("think", "I should search"), ("tool", "Searched the web for ramen"), ("think", "got it")]
    assert not any("live" in i for items in got.values() for i in items)
    assert not any("I should search" in p or "plan it" in p for p in prompts)       # nobody else reads them
    assert team.latest(ch["id"])["thought"] == ["1", "2", "answer", "plan"]
    assert sent[-1]["section"] == "answer" and sent[-1]["item"]["text"] == "lead with the place"
    last = sig.history[-1]
    assert last["team_task"] == run_id and "lead with the place" not in json.dumps(last)
    assert [(s["name"], s["result"]) for s in team.step_results(run_id)] == [
        ("Researcher", "Ramen Ya, $14."), ("Writer", "Go to Ramen Ya.")]
    assert team.thoughts(9999) is None


def test_a_checker_that_reports_problems_has_done_its_step(store, agent, monkeypatch, tmp_path):
    sig = Sig()
    agent.signals, agent.tasks_dir = sig, str(tmp_path)
    ch = C.create(sig, team=True)
    team.start(sig, ch["id"], "check this price")
    replies = [_resp('{"steps": [{"id": 1, "agent": "checker", "task": "check it"}]}'),
               _resp(calls=[("web_search", {"query": "price"})]),
               _resp(calls=[("task_fail", {"id": 1, "reason": "The price is wrong: it is $5."})]),
               _resp("It costs $5.")]
    monkeypatch.setattr(agent, "_chat_fn", lambda: lambda messages, tools: replies.pop(0))
    monkeypatch.setattr(agent, "_tool_fn", lambda tid: lambda name, args: "Entry: $5")
    monkeypatch.setattr(agent, "_gate_for", lambda tid: lambda: None)
    agent.run_task(store.next_queued())
    step = team.latest(ch["id"])["steps"][0]
    assert step["status"] == "done" and "it is $5" in step["result"]


def test_thinking_streams_from_ollama_and_follows_the_level(store, agent, monkeypatch):
    from modules import llm_providers, thinking_level
    lines = [{"message": {"thinking": "let me "}}, {"message": {"thinking": "see"}}, {"message": {"content": "42"}},
             {"done": True, "done_reason": "stop"}]
    posted = []

    class R:
        def __enter__(self): return self
        def __exit__(self, *a): return False
        def raise_for_status(self): pass
        def iter_lines(self): return iter(json.dumps(x).encode() for x in lines)
        def json(self): return {"message": {"content": "42"}}
    monkeypatch.setattr(llm_providers.requests, "post", lambda url, json=None, **k: posted.append(json) or R())
    monkeypatch.setattr(llm_providers.OllamaClient, "capabilities", lambda self, m: None)
    heard, begun = [], []
    monkeypatch.setattr(thinking_level, "get", lambda: "medium")
    r = agent._chat_fn()([{"role": "user", "content": "x"}], None, on_thinking=heard.append, on_start=lambda: begun.append(1))
    assert (r.content, r.thinking, "".join(heard), begun) == ("42", "let me see", "let me see", [1])
    assert posted[-1]["think"] is True and posted[-1]["stream"] is True
    agent.current = 7
    agent._cancel.add(7)
    with pytest.raises(duet_agent.Cancelled):                             # Cancel doesn't wait for the thought to end
        agent._chat_fn()([{"role": "user", "content": "x"}], None, on_thinking=heard.append, on_start=lambda: None)
    agent.current = None
    monkeypatch.setattr(thinking_level, "get", lambda: "low")
    agent._chat_fn()([{"role": "user", "content": "x"}], None, on_thinking=heard.append, on_start=lambda: None)
    assert posted[-1]["think"] is False


# ----- files and commands -------------------------------------------------------------------------
def _coder_run(store, agent, monkeypatch, tmp_path, calls, answers, role="coder"):
    from modules import agent_tools, prompter as P
    ws = tmp_path / "ws"
    (ws / "web").mkdir(parents=True)
    (ws / "web" / "a.css").write_text("a { color: red }\n", encoding="utf-8")
    monkeypatch.setattr(agent_tools, "WORKSPACE_ROOT", str(ws))
    sig = Sig()
    agent.signals, agent.tasks_dir = sig, str(tmp_path / "tasks")
    ch = C.create(sig, team=True)
    team.start(sig, ch["id"], "make it blue")
    replies = [_resp(json.dumps({"steps": [{"id": 1, "agent": role, "task": "make it blue"}]})),
               *[_resp(calls=[c]) for c in calls],
               _resp(calls=[("task_complete", {"id": 1, "result": "Finished."})]), _resp("Finished.")]
    seen, cards = [], []

    def chat(messages, tools):
        seen.append(json.dumps(messages))
        return replies.pop(0)
    p = P.Prompter.__new__(P.Prompter)
    p.signals = SimpleNamespace(history=[])

    async def gate(*a):
        return None, False
    p._policy_gate, p._snapshot_before_write = gate, lambda *a: None

    async def read(name, args):
        return agent_tools.execute_tool(name, args, None)
    p._dispatch_tool_call = read
    agent.prompter = p
    monkeypatch.setattr(agent, "_chat_fn", lambda: chat)
    monkeypatch.setattr(agent, "_approve", lambda tool, text: cards.append((tool, text)) or answers.pop(0))
    monkeypatch.setattr(agent, "_gate_for", lambda tid: lambda: None)
    agent.run_task(store.next_queued())
    return ws, cards, seen


EDIT = ("edit_file", {"path": "web/a.css", "old_string": "red", "new_string": "blue"})


def test_the_coder_reads_and_changes_a_file_after_its_card(store, agent, monkeypatch, tmp_path):
    ws, cards, seen = _coder_run(store, agent, monkeypatch, tmp_path,
                                 [("read_file", {"path": "web/a.css"}), EDIT], ["approve"])
    assert (ws / "web" / "a.css").read_text(encoding="utf-8") == "a { color: blue }\n"
    assert len(cards) == 1 and "-a { color: red }" in cards[0][1] and "+a { color: blue }" in cards[0][1]
    assert any("color: red" in s for s in seen)                           # reading didn't ask


def test_a_no_leaves_the_file_and_is_not_asked_again(store, agent, monkeypatch, tmp_path):
    again = ("write_file", {"path": "web/a.css", "content": "blue"})
    ws, cards, seen = _coder_run(store, agent, monkeypatch, tmp_path, [EDIT, again], ["decline"])
    assert (ws / "web" / "a.css").read_text(encoding="utf-8") == "a { color: red }\n" and len(cards) == 1
    assert any("already said no" in s for s in seen)


def test_what_stays_locked_is_refused_without_a_card(store, agent, monkeypatch, tmp_path):
    ws, cards, seen = _coder_run(store, agent, monkeypatch, tmp_path, [
        ("write_file", {"path": "modules/prompter.py", "content": "x"}),
        ("write_file", {"path": "data/hooks/x.py", "content": "x"}),
        ("run_command", {"command": "rm -rf web"})], [])
    assert cards == [] and not (ws / "modules").exists() and (ws / "web" / "a.css").exists()


def test_a_researcher_cannot_change_files(store, agent, monkeypatch, tmp_path):
    ws, cards, _ = _coder_run(store, agent, monkeypatch, tmp_path, [EDIT], [], role="researcher")
    assert cards == [] and "red" in (ws / "web" / "a.css").read_text(encoding="utf-8")


def test_a_file_opened_as_a_web_page_points_to_read_file():
    from modules import lumi_browser
    with pytest.raises(lumi_browser.BrowserError, match="read_file"):
        lumi_browser.normalize_url("web/themes/index.json")
    assert lumi_browser.normalize_url("example.com/web/themes") == "https://example.com/web/themes"


# ----- not going round in circles, and no made-up results -------------------------------------------
def test_the_same_lookup_in_other_words_is_refused(store):
    r = duet_agent.Runner(store, {"id": 1}, None, None, None, None)
    r._remember("web_search", {"query": "lumi web app themes index.json midnight default idol arena"})
    assert "already looked" in r._repeats("web_search", {"query": "Lumi web app themes index.json existing midnight default idol arena"})
    assert r._repeats("web_search", {"query": "css contrast rules"}) is None
    for _ in range(2):
        assert r._repeats("read_file", {"path": "a.css"}) is None
        r._remember("read_file", {"path": "a.css"})
    assert "already read" in r._repeats("read_file", {"path": "a.css"})
    r._remember("edit_file", {"path": "a.css"})                           # it changed: reading it again is right
    assert r._repeats("read_file", {"path": "a.css"}) is None


def test_which_requests_change_files():
    assert team.changes_files("Fix the typo in web/app.js") and team.changes_files("add a theme in web/themes/")
    assert not team.changes_files("Make a plan for the trip and/or the budget")
    assert not team.changes_files("What does web/app.js do?")
    assert not team.changes_files("make a summary of https://example.com/web/page")


def test_a_broken_json_file_is_caught(tmp_path, monkeypatch):
    from modules import agent_tools
    monkeypatch.setattr(agent_tools, "WORKSPACE_ROOT", str(tmp_path))
    assert "not valid JSON" in agent_tools.write_file("web/a.json", '{"a": }')
    assert "WARNING" not in agent_tools.write_file("web/a.json", '{"a": 1}')
    assert "would break" in agent_tools.write_refusal("edit_file", {"path": "web/a.json", "old_string": "1", "new_string": "1,,"})


def _file_team(store, agent, monkeypatch, tmp_path, plan, runs, asks):
    """A team run on "make web/a.css blue" whose agents' runs are scripted: (text, ok, files it wrote)."""
    from modules import agent_tools
    (tmp_path / "web").mkdir()
    monkeypatch.setattr(agent_tools, "WORKSPACE_ROOT", str(tmp_path))
    sig = Sig()
    agent.signals = sig
    ch = C.create(sig, team=True)
    team.start(sig, ch["id"], "make web/a.css blue")
    prompts, asked = [], []

    async def run_goal(self, prompt, system, names, tag=""):
        prompts.append(prompt)
        text, ok, wrote = runs.pop(0)
        self.changed += wrote
        return {"ok": ok, "text": text, "reason": "task_complete" if ok else "task_failed", "steps": 1}

    def ask(self, system, prompt):
        asked.append(prompt)
        return plan if len(asked) == 1 else asks.pop(0)
    monkeypatch.setattr(team.TeamRunner, "run_goal", run_goal)
    monkeypatch.setattr(team.TeamRunner, "_ask", ask)
    monkeypatch.setattr(agent, "_gate_for", lambda tid: lambda: None)
    agent.run_task(store.next_queued())
    return team.latest(ch["id"]), prompts, asked, sig.history[-1]["content"]


CODER_PLAN = json.dumps({"steps": [{"id": 1, "agent": "coder", "task": "make it"}]})


def test_a_coder_that_changed_nothing_is_sent_back_and_never_called_done(store, agent, monkeypatch, tmp_path):
    run, prompts, asked, answer = _file_team(store, agent, monkeypatch, tmp_path, CODER_PLAN,
                                             [("The files have been created.", True, [])] * 2, ["Files created!"])
    assert len(prompts) == 2 and "stopped too early" in prompts[1]
    assert run["steps"][0]["status"] == "failed" and "No file was changed" in asked[-1]
    assert answer.endswith("No files were changed.")


def test_what_the_checker_finds_goes_back_to_the_coder_once(store, agent, monkeypatch, tmp_path):
    plan = json.dumps({"steps": [{"id": 1, "agent": "coder", "task": "make it"},
                                 {"id": 2, "agent": "checker", "task": "check it", "needs": [1]}]})
    run, prompts, asked, answer = _file_team(store, agent, monkeypatch, tmp_path, plan, [
        ("Made it.", True, ["web/a.css"]), ("PROBLEMS\n- it is red", True, []), ("Fixed.", True, [])], ["It's blue now."])
    assert [s["name"] for s in run["steps"]] == ["Coder", "Checker", "Coder"]
    assert "it is red" in prompts[2] and all(s["status"] == "done" for s in run["steps"])
    assert "- `web/a.css`" in answer


def test_a_checker_that_passes_ends_it(store, agent, monkeypatch, tmp_path):
    plan = json.dumps({"steps": [{"id": 1, "agent": "coder", "task": "make it"},
                                 {"id": 2, "agent": "checker", "task": "check it", "needs": [1]}]})
    run, prompts, _, _ = _file_team(store, agent, monkeypatch, tmp_path, plan,
                                    [("Made it.", True, ["web/a.css"]), ("**PASS** all good", True, [])], ["Done."])
    assert len(prompts) == 2


def test_a_plan_with_nobody_to_write_gets_a_coder(store, agent, monkeypatch, tmp_path):
    plan = json.dumps({"steps": [{"id": 1, "agent": "researcher", "task": "read it"}]})
    run, *_ = _file_team(store, agent, monkeypatch, tmp_path, plan,
                         [("Made it.", True, ["web/a.css"]), ("PASS", True, [])], ["Done."])
    assert [s["name"] for s in run["steps"]] == ["Coder", "Checker"]


def test_project_work_starts_from_the_folder_and_stays_off_the_web(store, agent, monkeypatch, tmp_path):
    from modules import agent_tools
    (tmp_path / "web" / "themes" / "cafe").mkdir(parents=True)
    monkeypatch.setattr(agent_tools, "WORKSPACE_ROOT", str(tmp_path))
    assert team.changes_files("Make one extra theme for Project Lumi") and team.changes_files("add a button to your web app")
    assert not team.changes_files("write a poem for Lumi") and not team.changes_files("find a good restaurant and make a plan")
    offered = []

    async def run_goal(self, prompt, system, names, tag=""):
        offered.append((system, names))
        self.changed.append(f"web/themes/fog/{len(offered)}")
        return {"ok": True, "text": "PASS", "reason": "task_complete", "steps": 1}
    monkeypatch.setattr(team.TeamRunner, "run_goal", run_goal)
    monkeypatch.setattr(team.TeamRunner, "_ask", lambda self, s, p: "Done.")
    monkeypatch.setattr(agent, "_gate_for", lambda tid: lambda: None)
    sig = agent.signals = Sig()
    for goal, web in (("Make one extra theme for Project Lumi", False),
                      ("Make one extra theme for Project Lumi. Don't change any other file, and don't search the web.", False),
                      ("Search the web for colour ideas, then make a theme for Project Lumi", True)):
        offered.clear()
        team.start(sig, C.create(sig, team=True)["id"], goal)
        agent.run_task(store.next_queued())
        assert offered and "web/themes/: cafe/" in offered[0][0]
        assert any("web_search" in names for _, names in offered) is web


def test_a_reviewer_of_your_own_is_told_how_to_say_all_is_well(store, agent, monkeypatch):
    """"Both files are saved correctly" isn't PASS, so the Coder was sent to fix nothing."""
    told = {}

    async def run_goal(self, prompt, system, names, tag=""):
        told[tag.split("-")[1]] = system
        if len(told) == 1:
            self.changed.append("web/a.css")
        return {"ok": True, "text": "PASS", "reason": "task_complete", "steps": 1}
    monkeypatch.setattr(team.TeamRunner, "run_goal", run_goal)
    monkeypatch.setattr(team.TeamRunner, "_ask", lambda self, s, p: "Done.")
    monkeypatch.setattr(agent, "_gate_for", lambda tid: lambda: None)
    sig = agent.signals = Sig()
    p = C.save_project(name="P", team={"custom": [{"name": "Lumi Reviewer", "job": "Review a change for bugs."}]})
    team.start(sig, C.create(sig, project_id=p["id"], team=True)["id"], "change web/app.js")
    agent.run_task(store.next_queued())
    assert set(told) == {"1", "2"}                        # no third step: nothing to fix
    assert "PASS" in told["2"] and "PASS" not in told["1"]


def test_the_example_files_stay_in_front_of_the_coder(tmp_path, monkeypatch):
    from modules import agent_tools
    monkeypatch.setattr(agent_tools, "WORKSPACE_ROOT", str(tmp_path))
    for t in ("cafe", "idol"):
        (tmp_path / "web" / "themes" / t).mkdir(parents=True)
        for f in ("style.css", "theme.json"):
            (tmp_path / "web" / "themes" / t / f).write_text(f"{t} {f}", encoding="utf-8")
    refs = team.reference_files("make a theme in web/themes/<id>/ like web/themes/idol/style.css")
    assert "idol style.css" in refs and "idol theme.json" in refs and "cafe" not in refs
    assert "cafe style.css" in team.reference_files("make a new theme for Lumi")
    (tmp_path / "web" / "themes" / "idol" / "background.js").write_text("b" * 60, encoding="utf-8")
    named = team.reference_files("read the web/themes/idol folder, then create web/themes/fog/theme.json and "
                                 "web/themes/fog/style.css", room=110)
    assert "idol style.css" in named and "idol theme.json" in named      # a named folder counts, the asked-for files first
    assert "background.js" not in named and "cafe" not in named
    (tmp_path / "web" / "themes" / "fog").mkdir()
    (tmp_path / "web" / "themes" / "fog" / "theme.json").write_text("{}", encoding="utf-8")
    assert team.missing_beside(["web/themes/fog/theme.json"]) == "web/themes/fog/: style.css"
    assert team.missing_beside(["web/themes/cafe/theme.json"]) == ""      # it was there before
    for t in ("cafe", "idol"):
        (tmp_path / "web" / "themes" / t / "theme.json").write_text('{"id": 1, "palette": {"bg": 1}}', encoding="utf-8")
    (tmp_path / "web" / "themes" / "fog" / "style.css").write_text("x", encoding="utf-8")
    (tmp_path / "web" / "themes" / "fog" / "theme.json").write_text('{"id": 1, "palette": {"back": 1}}', encoding="utf-8")
    lacks = team.missing_beside(["web/themes/fog/theme.json", "web/themes/fog/style.css"])
    assert lacks == "web/themes/fog/theme.json without these settings: palette.bg"


def test_a_file_she_already_has_is_pointed_to_once_then_read(store):
    import asyncio
    task = store.add("x", kind="team")
    r = team.TeamRunner(store, task, None, lambda name, args: "the whole file", None, lambda: None)
    r.offered, r.pinned, r.section = ("read_file",), {"web/a.json": "web/a.json\nabc"}, "1"
    r.harness = SimpleNamespace(messages=[{"role": "system", "content": "--- web/a.json\nabc"}])
    read = lambda: asyncio.run(r.dispatch("read_file", {"path": "web/a.json"}))
    assert "already in full" in read()
    assert read() == "the whole file"                     # not told the same thing until she tries a command
    r.section = "2"
    assert "already in full" in read()                    # the next agent is told once too
    r.section, r.harness.messages = "3", [{"role": "system", "content": "--- web/a.json\na [truncated"}]
    assert read() == "the whole file"                     # trimming cut it from the instructions: never say it is there


def test_cancel_in_the_middle_of_a_thought_ends_the_run(store, tmp_path):
    import asyncio
    cancelled = []

    def gate():
        if cancelled:
            raise duet_agent.Cancelled()

    def chat(messages, tools):                            # Cancel is pressed while the model is thinking
        cancelled.append(1)
        raise duet_agent.Cancelled()
    r = duet_agent.Runner(store, store.add("x"), chat, None, None, gate, tasks_dir=str(tmp_path))
    with pytest.raises(duet_agent.Cancelled):
        asyncio.run(r.run_goal("x", "s", (), tag="cancel-test"))


def test_an_agents_window_is_the_models_not_the_default(store, monkeypatch, tmp_path):
    import asyncio
    from modules.harness import loop
    made = {}

    class Stop(Exception):
        pass

    def harness(*a, **kw):
        made.update(kw)
        raise Stop
    monkeypatch.setattr(loop, "AgentHarness", harness)
    chat = lambda messages, tools: None
    chat.num_ctx = 16384
    r = duet_agent.Runner(store, store.add("x"), chat, None, None, lambda: None, tasks_dir=str(tmp_path))
    with pytest.raises(Stop):
        asyncio.run(r.run_goal("x", "s", (), tag="ctx-test"))
    assert made["num_ctx"] == 16384


def test_a_request_that_rules_the_web_out_does_not_want_it():
    for no in ("Make a theme and don't search the web", "Do not look anything up online.", "do it without using the internet",
               "never browse the web for this", "Don’t go online"):
        assert not team.wants_web(no), no
    for yes in ("Search the web for ideas", "Don't guess, look it up online", "Don't use my files but search the web",
                "Do not stop until you find it online", "see https://example.com"):
        assert team.wants_web(yes), yes


def test_reading_again_is_fine_once_the_window_was_trimmed(store):
    r = duet_agent.Runner(store, {"id": 1}, None, None, None, None)
    r.harness = SimpleNamespace(compactor=SimpleNamespace(compactions=0))
    for _ in range(2):
        r._remember("read_file", {"path": "a.css"})
    assert r._repeats("read_file", {"path": "a.css"})
    r.harness.compactor.compactions = 1
    assert r._repeats("read_file", {"path": "a.css"}) is None


def test_a_no_to_a_command_does_not_stop_the_missing_parts_check(store, agent, monkeypatch, tmp_path):
    for no, runs_made in (({"del x.bak": "run_command"}, 2), ({"web/a.css": "write_file"}, 1)):
        made = []

        async def run_goal(self, prompt, system, names, tag=""):
            made.append(prompt)
            self.declined = no
            return {"ok": True, "text": "Done.", "reason": "task_complete", "steps": 1}
        monkeypatch.setattr(team.TeamRunner, "run_goal", run_goal)
        monkeypatch.setattr(team.TeamRunner, "_ask", lambda self, s, p: CODER_PLAN)
        monkeypatch.setattr(agent, "_gate_for", lambda tid: lambda: None)
        sig = agent.signals = Sig()
        team.start(sig, C.create(sig, team=True)["id"], "make web/a.css blue")
        agent.run_task(store.next_queued())
        assert len(made) == runs_made


def test_what_every_client_hears_holds_no_thoughts_or_chat(store, agent):
    heard = []
    agent.signals = SimpleNamespace(broadcast_event=lambda name, data: heard.append(json.dumps(data)))
    tid = store.add("a private goal", kind="team")["id"]
    store.update(tid, team=json.dumps({"context": "the chat", "thoughts": {"1": [{"text": "SECRET THOUGHT"}]}}))
    agent._event("finished", store.get(tid))
    assert f'"id": {tid}' in heard[0] and not any(w in heard[0] for w in ("SECRET", "the chat", "private goal"))


def test_the_team_panel_posts_to_a_route_that_exists():
    js = open(os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "web", "chats.js"), encoding="utf-8").read()
    assert "'/api/duet/action', { method: 'POST'" in js and "'/api/duet', { method: 'POST'" not in js


@pytest.mark.parametrize("text", [
    "Update me on the news about data/privacy laws", "Create a list of web/mobile developers in Atlanta",
    "Make a comparison of Node.js and Deno", "Write a tutorial about package.json",
    "Create a site/venue checklist for my event", "Make a tests/quizzes schedule for finals",
    "Write a summary of the project source material",
    "Create a presentation about the project, with a colour theme for the slides",
    "Explain how your code handles memory and make it simple"])
def test_ordinary_requests_are_not_file_jobs(text):
    assert not team.changes_files(text)


@pytest.mark.parametrize("text", [
    "Fix team.py", "Create web/themes/fog/theme.json", "make a new folder web/themes/fog/", "add tests/test_new.py",
    "Update README.md", "Can you change the code in Lumi's web page?"])
def test_requests_about_her_files_are_file_jobs(text):
    assert team.changes_files(text)


def test_another_city_or_folder_is_another_search(store):
    r = duet_agent.Runner(store, {"id": 1}, None, None, None, None)
    for first, second in (("cheap flights from Atlanta to Boston March 3", "cheap flights from Atlanta to Denver March 3"),
                          ("weather in Paris France on December 24 2026", "weather in Paris France on December 25 2026")):
        r._remember("web_search", {"query": first})
        assert r._repeats("web_search", {"query": second}) is None
        assert r._repeats("web_search", {"query": "the best " + first})
    r._remember("search_files", {"query": "def run", "path": "modules"})
    assert r._repeats("search_files", {"query": "def run", "path": "scripts"}) is None
    assert r._repeats("search_files", {"query": "def run", "path": "modules"})


def test_only_a_step_that_was_not_done_counts_as_failed():
    for text in ("I cannot access the file.", "I'm unable to directly open that page", "I couldn't complete this step",
                 "I was unable to successfully edit web/app.js"):
        assert team._COULD_NOT.search(text), text
    for text in ("I couldn't find a sushi place that is open after 10 pm on Sunday, but Umi Sushi closes at 9:30.",
                 "I could not find an official page, so read this as unconfirmed: entry is $12."):
        assert not team._COULD_NOT.search(text), text


def test_two_lookups_that_need_nothing_from_each_other_run_side_by_side(store, agent, monkeypatch):
    """Both are in flight at once, each keeps its own notes, and the one that needs them waits."""
    import threading
    both = threading.Barrier(2, timeout=10)
    order = []

    async def run_goal(self, prompt, system, names, tag=""):
        n = tag.split("-")[1]
        if n in "12":
            both.wait()                                   # breaks unless the other one is running too
            self.pages.append(f"https://example.com/{n}")
        order.append((n, prompt))
        return {"ok": True, "text": f"found {n}", "reason": "task_complete", "steps": 1}
    plan = json.dumps({"steps": [{"id": 1, "agent": "researcher", "task": "a"}, {"id": 2, "agent": "researcher", "task": "b"},
                                 {"id": 3, "agent": "researcher", "task": "c", "needs": [1, 2]}]})
    asks = [plan, "All done."]
    monkeypatch.setattr(team.TeamRunner, "run_goal", run_goal)
    monkeypatch.setattr(team.TeamRunner, "_ask", lambda self, s, p: asks.pop(0))
    monkeypatch.setattr(agent, "_gate_for", lambda tid: lambda: None)
    sig = agent.signals = Sig()
    ch = C.create(sig, team=True)
    team.start(sig, ch["id"], "compare two museums")
    agent.run_task(store.next_queued())
    run = team.latest(ch["id"])
    assert [s["status"] for s in run["steps"]] == ["done"] * 3 and order[-1][0] == "3"
    assert "found 1" in order[-1][1] and "found 2" in order[-1][1]
    answer = sig.history[-1]["content"]
    assert "example.com/1" in answer and "example.com/2" in answer
