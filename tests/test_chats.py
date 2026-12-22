"""Chats, group chats, projects and the agent team: modules/chats.py, group_chat.py, team.py."""

import asyncio
import json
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
                                                 "web": True}]}
    ro = team.roster(cfg)
    assert "coder" not in ro and ro["travel_agent"]["tools"] == duet_agent.TOOL_NAMES
    assert team.roster({"off": list(team.ROLES)})                         # never an empty team
    for role in team.roster().values():                                   # read only, all of them
        assert set(role["tools"]) <= set(duet_agent.TOOL_NAMES)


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
