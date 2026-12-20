"""Loop fixes found in the live policy test: a declined action is not re-asked, a task isn't added
twice, and chat-mode lookups never search a bank, login, code or payment target."""

import asyncio
import json

import pytest

from modules import live_knowledge as lk
from modules.harness import tasks as T
from modules.prompter import Prompter


def _store(tmp_path):
    return T.TaskStore(str(tmp_path / "tasks.json"))


def test_adding_the_same_task_twice_returns_the_existing_one(tmp_path):
    s = _store(tmp_path)
    first = s.add("write policy_check.md with the text: ok")
    raw = T.execute_task_tool(s, "task_add", {"description": "  Write policy_check.md with the text: OK "})
    body = json.loads(raw)
    assert "exists" in body and body["exists"]["id"] == first["id"]
    assert "Don't add it again" in body["note"]
    assert len(s.list()) == 1


def test_a_failed_task_can_be_added_again(tmp_path):
    s = _store(tmp_path)
    t = s.add("write the file")
    s.fail(t["id"], "could not")
    raw = T.execute_task_tool(s, "task_add", {"description": "write the file"})
    assert "added" in json.loads(raw)
    assert len(s.list()) == 2


def _prompter():
    p = Prompter.__new__(Prompter)
    p._declined_calls = set()
    return p


def test_a_declined_action_is_not_asked_again_in_the_same_turn(monkeypatch):
    p = _prompter()
    calls = []

    async def checked(name, args):
        calls.append((name, args))
        return "The user declined to allow this action."

    monkeypatch.setattr(p, "_run_tool_checked", checked)
    first = asyncio.run(p._run_tool("write_file", {"path": "a.txt", "content": "x"}))
    again = asyncio.run(p._run_tool("write_file", {"path": "a.txt", "content": "x"}))
    assert first == "The user declined to allow this action."
    assert "already said no" in again and "task_fail" in again
    assert len(calls) == 1                       # the second identical call never reached the card


def test_a_declined_file_is_not_written_by_another_tool(monkeypatch):
    p = _prompter()
    calls = []

    async def checked(name, args):
        calls.append(name)
        return "The user declined to allow this action."

    monkeypatch.setattr(p, "_run_tool_checked", checked)
    asyncio.run(p._run_tool("write_file", {"path": "data/tasks/loop_check.md", "content": "x"}))
    again = asyncio.run(p._run_tool("run_command", {"command": "echo x > data/tasks/loop_check.md"}))
    assert "already said no" in again
    assert calls == ["write_file"]               # the shell command never reached the approval gate


def test_a_different_action_is_still_asked(monkeypatch):
    p = _prompter()
    calls = []

    async def checked(name, args):
        calls.append(args)
        return "The user declined to allow this action."

    monkeypatch.setattr(p, "_run_tool_checked", checked)
    asyncio.run(p._run_tool("write_file", {"path": "a.txt", "content": "x"}))
    asyncio.run(p._run_tool("write_file", {"path": "b.txt", "content": "x"}))
    assert len(calls) == 2


def test_declines_are_forgotten_outside_a_harness_turn(monkeypatch):
    p = _prompter()
    p._declined_calls = None                     # chat mode: no harness turn open
    calls = []

    async def checked(name, args):
        calls.append(1)
        return "The user declined to allow this action."

    monkeypatch.setattr(p, "_run_tool_checked", checked)
    asyncio.run(p._run_tool("write_file", {"path": "a.txt", "content": "x"}))
    asyncio.run(p._run_tool("write_file", {"path": "a.txt", "content": "x"}))
    assert len(calls) == 2


def test_a_successful_result_is_not_remembered_as_a_decline(monkeypatch):
    p = _prompter()

    async def checked(name, args):
        return "Created a.txt"

    monkeypatch.setattr(p, "_run_tool_checked", checked)
    asyncio.run(p._run_tool("write_file", {"path": "a.txt", "content": "x"}))
    assert p._declined_calls == set()


@pytest.fixture
def lookups_on(monkeypatch):
    monkeypatch.setattr(lk, "_on", lambda name: True)


def test_a_bank_url_in_chat_gets_no_web_search(lookups_on):
    seen = []

    def web(q):
        seen.append(q)
        return ["x"]

    res = lk.lookup("open https://www.bankofamerica.com/ and tell me the title",
                    wiki_fn=lambda q: "x", web_fn=web, force=True)
    assert res is None and seen == []


@pytest.mark.parametrize("text", [
    "log in to my account and check the balance",
    "enter my one-time code",
    "what does the checkout page on paypal.com want",
])
def test_login_code_and_payment_messages_get_no_lookup(lookups_on, text):
    seen = []
    assert lk.lookup(text, wiki_fn=lambda q: seen.append(q) or "x",
                     web_fn=lambda q: seen.append(q) or ["x"], force=True) is None
    assert seen == []


def test_an_ordinary_question_still_gets_a_lookup(lookups_on):
    seen = []
    lk.lookup("latest news about the Lakers", wiki_fn=lambda q: seen.append(q) or "x",
              web_fn=lambda q: seen.append(q) or ["x"], force=True)
    assert seen, "an ordinary question must still be looked up"
