"""Goal-driven agent loop (modules/harness/loop.py), driven by scripted fake models."""

import asyncio
import json

import pytest

from modules.harness.loop import AgentHarness, CONTINUE_PROMPT
from modules.harness.tasks import TaskStore
from modules.llm_providers import LLMResponse, ToolCall


def call(name, **args):
    return LLMResponse(tool_calls=[ToolCall(name=name, arguments=args)])


def text(s):
    return LLMResponse(content=s)


class Script:
    """A fake model: each item is an LLMResponse or a callable(messages) -> LLMResponse."""

    def __init__(self, items):
        self.items = list(items)
        self.seen = []

    def __call__(self, messages, tools):
        self.seen.append([dict(m) for m in messages])
        item = self.items.pop(0) if self.items else text("(script exhausted)")
        return item(messages) if callable(item) else item


@pytest.fixture
def env(tmp_path):
    store = TaskStore(str(tmp_path / "lumi_tasks.json"))
    dispatched = []

    async def dispatch(name, args):
        dispatched.append((name, args))
        return f"ok:{name}"

    def make(script, **kw):
        kw.setdefault("tasks_dir", str(tmp_path))
        kw.setdefault("rules", "1. Always call task_next.")
        kw.setdefault("mutating_tools", {"write_file", "run_command"})
        return AgentHarness(script, dispatch, tools=[], store=store, **kw)

    return store, dispatched, make, tmp_path


def run(h, goal, base=None):
    return asyncio.run(h.run(goal, base or [{"role": "system", "content": "SYS"},
                                            {"role": "user", "content": goal}]))


def _sessions(tmp_path):
    return [json.loads(l) for l in (tmp_path / "sessions.log").read_text(encoding="utf-8").splitlines()]


def test_long_task_is_not_capped_at_six_steps(env):
    store, dispatched, make, tmp = env
    n = 20
    items = [call("task_next")]
    items += [call("write_file", path=f"f{i}.txt", content="x") for i in range(n - 2)]
    items += [call("task_complete", id=1, result="wrote everything")]
    h = make(Script(items))
    res = run(h, "write 18 files")
    assert res.termination_reason == "task_complete"
    assert res.steps == n
    assert len(dispatched) == n - 2
    assert res.final_text == "wrote everything"
    log = _sessions(tmp)[-1]
    assert log["termination_reason"] == "task_complete" and log["steps"] == n and "duration_s" in log


def test_rules_and_task_state_are_injected_but_state_is_ephemeral(env):
    store, _, make, _ = env
    s = Script([call("task_next"), call("task_complete", id=1, result="done")])
    h = make(s)
    run(h, "do it")
    first = s.seen[0]
    assert first[0]["content"] == "SYS"
    assert first[1]["content"].startswith("[LUMI.md RULES]")
    assert first[-1]["content"].startswith("[TASK STORE")
    # the task-state message is rebuilt each call, never stored
    assert not any(m.get("content", "").startswith("[TASK STORE") for m in h.messages)
    assert "in progress" in s.seen[1][-1]["content"]


def test_two_text_only_turns_stall(env):
    _, _, make, _ = env
    s = Script([call("task_next"), text("I will now do it."), text("Here is the answer in prose.")])
    res = run(make(s), "do a thing")
    assert res.termination_reason == "model_stalled"
    # exactly one re-prompt between the two text turns
    assert sum(1 for m in s.seen[2] if m.get("content") == CONTINUE_PROMPT) == 1


def test_single_text_turn_reprompts_then_recovers(env):
    _, _, make, _ = env
    s = Script([call("task_next"), text("thinking..."), call("task_complete", id=1, result="r")])
    res = run(make(s), "x")
    assert res.termination_reason == "task_complete"


def test_text_turn_with_no_open_task_is_turn_complete(env):
    store, _, make, _ = env
    s = Script([text("Hi! Nothing to do.")])
    h = make(s)
    store.clear()
    res = asyncio.run(h.run("", [{"role": "system", "content": "SYS"}]))
    assert res.termination_reason == "turn_complete"
    assert res.final_text == "Hi! Nothing to do."


def test_stagnation(env):
    _, _, make, _ = env
    s = Script([call("task_next")] + [call("read_file", path=f"r{i}") for i in range(10)])
    res = run(make(s), "look around forever")
    assert res.termination_reason == "stagnant"
    assert res.steps == 5


def test_safety_cap(env):
    _, _, make, _ = env
    s = Script([call("write_file", path=f"w{i}", content="x") for i in range(50)])
    res = run(make(s, max_safety_steps=12), "write forever")
    assert res.termination_reason == "safety_cap" and res.steps == 12


def test_time_budget(env):
    _, _, make, _ = env
    t = [0.0]

    def clock():
        t[0] += 10
        return t[0]

    s = Script([call("write_file", path=f"w{i}", content="x") for i in range(50)])
    res = run(make(s, time_budget_s=55, clock=clock), "slow")
    assert res.termination_reason == "time_budget"


def test_task_fail_ends_with_task_failed(env):
    _, _, make, _ = env
    s = Script([call("task_next"), call("task_fail", id=1, reason="disk is read-only")])
    res = run(make(s), "x")
    assert res.termination_reason == "task_failed"
    assert "disk is read-only" in res.final_text


def test_subtasks_are_worked_in_dependency_order(env):
    store, dispatched, make, _ = env
    s = Script([
        call("task_add", description="step a"),
        call("task_add", description="step b", depends_on=[2]),
        call("task_next"),                              # root #1 first
        call("task_complete", id=1, result="planned"),
        call("task_next"),                              # #2
        call("write_file", path="a", content="1"),
        call("task_complete", id=2, result="a done"),
        call("task_next"),                              # #3
        call("write_file", path="b", content="2"),
        call("task_complete", id=3, result="b done"),
    ])
    res = run(make(s), "two-step job")
    assert res.termination_reason == "task_complete"
    assert [t["status"] for t in store.list()] == ["done", "done", "done"]


def test_text_form_tool_calls_are_recovered(env):
    _, _, make, _ = env

    def recover(content):
        if content.startswith("{"):
            o = json.loads(content)
            return [{"function": {"name": o["name"], "arguments": o["arguments"]}}]
        return []

    s = Script([text('{"name": "task_next", "arguments": {}}'),
                text('{"name": "task_complete", "arguments": {"id": 1, "result": "ok"}}')])
    res = run(make(s, recover_fn=recover), "x")
    assert res.termination_reason == "task_complete"


def test_resume_after_restart_continues_in_progress_task(env):
    store, dispatched, make, _ = env
    # First "process": works on the task, then dies mid-way.
    s1 = Script([call("task_add", description="sub", depends_on=[1]),
                 call("task_next"), call("write_file", path="half", content="1")])

    class Killed(Exception):
        pass

    def dying(messages, tools):
        if not s1.items:
            raise Killed()
        return s1(messages, tools)

    h1 = make(dying)
    res1 = run(h1, "big job")
    assert res1.termination_reason == "error"
    assert store.current()["id"] == 1

    # Restart: a fresh harness over the same file resumes, adding no new task.
    store2 = TaskStore(store.path)
    s2 = Script([call("task_next"), call("task_complete", id=1, result="finished"),
                 call("task_next"), call("task_complete", id=2, result="sub done")])
    h2 = AgentHarness(s2, lambda n, a: "ok", store=store2, tasks_dir=make(Script([])).tasks_dir,
                      rules="r")
    res2 = asyncio.run(h2.run("continue", [{"role": "system", "content": "SYS"}]))
    assert res2.termination_reason == "task_complete"
    assert len(store2.list()) == 2
    assert "#1" in s2.seen[0][-1]["content"]


def test_model_error_terminates_with_error(env):
    _, _, make, _ = env

    def boom(messages, tools):
        raise RuntimeError("ollama down")

    res = run(make(boom), "x")
    assert res.termination_reason == "error" and "ollama down" in res.final_text


# ---- forced finish: the work succeeded, the model then replies with nothing ----

def test_empty_replies_after_successful_work_are_forced_to_a_finish(env):
    """The search ran; the model then sent two empty replies (its context was full).
    One last call with no tools gets the answer, and that finishes the task."""
    store, dispatched, make, tmp = env
    no_tools = []

    def final(messages):
        no_tools.append(messages[-1]["content"])
        return text("Skibidi is a nonsense filler word from internet memes.")

    script = Script([call("web_search", query="skibidi meaning"), text(""), text(""), final])
    h = make(script)
    res = run(h, "look up what skibidi means")
    assert res.termination_reason == "task_complete"
    assert res.final_text == "Skibidi is a nonsense filler word from internet memes."
    assert h.forced_finishes == 1
    assert "final answer" in no_tools[0].lower()
    assert store.list()[0]["status"] == "done"


def test_forced_finish_sends_no_tools(env):
    store, dispatched, make, tmp = env
    tools_seen = []

    class Rec(Script):
        def __call__(self, messages, tools):
            tools_seen.append(tools)
            return super().__call__(messages, tools)

    h = make(Rec([call("web_search", query="q"), text(""), text(""), text("Answer.")]))
    run(h, "look something up")
    assert tools_seen[-1] is None


def test_still_stalls_when_nothing_succeeded(env):
    store, dispatched, make, tmp = env
    h = make(Script([text(""), text("")]))
    res = run(h, "do something")
    assert res.termination_reason == "model_stalled"
    assert h.forced_finishes == 0


def test_still_stalls_when_the_forced_answer_is_empty(env):
    store, dispatched, make, tmp = env
    h = make(Script([call("web_search", query="q"), text(""), text(""), text("")]))
    res = run(h, "look something up")
    assert res.termination_reason == "model_stalled"


def test_tool_schemas_count_toward_compaction(env):
    store, dispatched, make, tmp = env
    big = [{"type": "function", "function": {"name": f"t{i}", "description": "x" * 400,
                                             "parameters": {"type": "object"}}} for i in range(40)]
    h = AgentHarness(Script([text("hi")]), lambda n, a: "ok", tools=big, store=store,
                     tasks_dir=str(tmp), rules="r", num_ctx=4096)
    run(h, "hello")
    assert h.compactor.overhead_tokens > 3000


def test_task_complete_on_an_old_finished_task_completes_the_open_one(env):
    """The model saw '#48' (already done) in chat history and completed that: it means this run's task."""
    store, dispatched, make, tmp = env
    old = store.add("an earlier request")
    store.complete(old["id"], "done before")
    h = make(Script([call("web_search", query="6 7 meme"),
                     call("task_complete", id=old["id"], result="6-7 is a meme with no fixed meaning.")]))
    res = run(h, "what is the 6 7 meme")
    assert res.termination_reason == "task_complete"
    assert res.final_text == "6-7 is a meme with no fixed meaning."
    new = [t for t in store.list() if t["description"] == "what is the 6 7 meme"][0]
    assert new["status"] == "done" and store.get(old["id"])["result"] == "done before"


def test_task_complete_without_an_id_completes_the_open_task(env):
    store, dispatched, make, tmp = env
    h = make(Script([call("task_complete", result="All set.")]))
    res = run(h, "say hi")
    assert res.termination_reason == "task_complete" and store.list()[0]["status"] == "done"


# ---- field log 2026-12-12: chat, a copied task line, reading without answering ----

def test_task_fail_on_plain_chat_becomes_a_chat_reply(env):
    """'no I just had to update some stuff' was added as a task; the model called
    task_fail ('casual conversation, no action needed') and the user saw 'I couldn't
    finish that'. Now she answers it."""
    store, dispatched, make, tmp = env
    no_tools = []

    def reply(messages):
        no_tools.append(messages[-1]["content"])
        return text("Fair. Hope the update didn't break anything.")

    s = Script([call("task_fail", id=1, reason="User's message was casual conversation; no concrete action needed."),
                reply])
    res = run(make(s), "no I just had to update some stuff")
    assert res.termination_reason == "task_complete"
    assert res.final_text == "Fair. Hope the update didn't break anything."
    assert "just conversation" in no_tools[0]
    assert store.list()[0]["status"] == "done"


def test_a_real_failure_is_still_a_failure(env):
    store, dispatched, make, tmp = env
    s = Script([call("web_search", query="x"),
                call("task_fail", id=1, reason="casual mention aside, the site is down")])
    res = run(make(s), "check the site")
    assert res.termination_reason == "task_failed"      # she worked on it: not chat


def test_a_copy_of_the_task_line_is_not_her_answer(env):
    """After reading the recipe she replied 'Okay then give me the recipe to make Banh Xeo
    (acceptance: The user's request is fulfilled.)', and that closed the task."""
    store, dispatched, make, tmp = env
    s = Script([call("web_search", query="banh xeo recipe"),
                text("Okay then give me the recipe to make Banh Xeo (acceptance: The user's request is fulfilled.)"),
                text("Okay then give me the recipe to make Banh Xeo"),
                text("Banh xeo: rice flour, turmeric, coconut milk; fry thin with pork, shrimp and bean sprouts.")])
    res = run(make(s), "okay then give me the recipe to make Banh Xeo")
    assert res.termination_reason == "task_complete"
    assert res.final_text.startswith("Banh xeo: rice flour")
    assert "acceptance" not in res.final_text


def test_reading_without_answering_ends_in_an_answer_not_stagnant(env):
    """She searched and read three pages but never wrote the recipe: stagnant. Now the
    harness asks once for the answer from what she read."""
    store, dispatched, make, tmp = env
    s = Script([call("task_next")] + [call("browse_url", url=f"https://r{i}.example") for i in range(4)]
               + [text("Whisk rice flour, turmeric and coconut milk; fry thin, fill with pork and shrimp.")])
    h = make(s)
    res = run(h, "give me the recipe to make Banh Xeo")
    assert res.termination_reason == "task_complete"
    assert res.final_text.startswith("Whisk rice flour")
    assert h.forced_finishes == 1


def test_echo_check():
    from modules.harness.loop import echoes_task
    task = {"description": "okay then give me the recipe to make Banh Xeo"}
    assert echoes_task("Okay then give me the recipe to make Banh Xeo.", task)
    assert echoes_task("Anything at all (acceptance: n/a)", task)
    assert not echoes_task("Here's the recipe to make Banh Xeo: ...", task)
