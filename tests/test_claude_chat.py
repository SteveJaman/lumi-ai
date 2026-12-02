"""Quick Claude (modules/claude_chat.py): /model, /new, /usage, session resume. The CLI is faked."""
import json

import pytest

from modules import claude_chat, claude_code


@pytest.fixture
def state(tmp_path, monkeypatch):
    monkeypatch.setattr(claude_code, "find_cli", lambda: "C:/fake/claude.exe")
    return str(tmp_path / "claude_chat.json")


def fake_runner(replies):
    calls = []

    def run(cmd, message):
        calls.append((cmd, message))
        r = replies.pop(0)
        if isinstance(r, Exception):
            raise r
        return r
    run.calls = calls
    return run


def reply(text="hi", sid="s-1", i=10, o=5, cost=0.01):
    return {"text": text, "session_id": sid, "input_tokens": i, "output_tokens": o, "cost_usd": cost}


def test_model_command_pins_and_unpins(state):
    assert claude_chat.pinned_model(state) is None
    out = claude_chat.send("/model", path=state)
    assert out["command"] and "/model haiku" in out["text"]
    assert "haiku" in claude_chat.send("/model haiku", path=state)["text"]
    assert claude_chat.pinned_model(state) == "haiku"
    assert "Unknown model" in claude_chat.send("/model gpt", path=state)["text"]
    assert claude_chat.pinned_model(state) == "haiku"
    claude_chat.send("/model auto", path=state)
    assert claude_chat.pinned_model(state) is None


def test_send_uses_pinned_model_and_resumes(state):
    run = fake_runner([reply("one", "sess-A"), reply("two", "sess-A")])
    claude_chat.set_model("opus", state)
    assert claude_chat.send("hello", path=state, runner=run)["text"] == "one"
    claude_chat.send("again", path=state, runner=run)
    first, second = run.calls[0][0], run.calls[1][0]
    assert first[first.index("--model") + 1] == "opus" and "--resume" not in first
    assert second[second.index("--resume") + 1] == "sess-A"
    assert run.calls[1][1] == "again"                    # the message goes on stdin, not argv


def test_default_model_is_sonnet(state):
    run = fake_runner([reply()])
    assert claude_chat.send("hey", path=state, runner=run)["model"] == "sonnet"


def test_new_forgets_session_and_usage(state):
    run = fake_runner([reply(sid="X"), reply(sid="Y")])
    claude_chat.send("a", path=state, runner=run)
    assert "1 message" in claude_chat.send("/usage", path=state)["text"]
    claude_chat.send("/new", path=state)
    claude_chat.send("b", path=state, runner=run)
    assert "--resume" not in run.calls[1][0]
    assert "No usage" not in claude_chat.usage_text(state)


def test_usage_accumulates(state):
    run = fake_runner([reply(i=100, o=20, cost=0.002), reply(i=50, o=10, cost=0.001)])
    claude_chat.send("a", path=state, runner=run)
    claude_chat.send("b", path=state, runner=run)
    u = json.load(open(state))["usage"]
    assert u == {"turns": 2, "input_tokens": 150, "output_tokens": 30, "cost_usd": 0.003}


def test_expired_session_retries_fresh(state):
    run = fake_runner([reply(sid="old"), claude_chat.ClaudeChatError("No conversation found with session ID old"),
                       reply("fresh", "new")])
    claude_chat.send("a", path=state, runner=run)
    assert claude_chat.send("b", path=state, runner=run)["text"] == "fresh"
    assert "--resume" not in run.calls[2][0]


def test_read_only_with_deny_rules(state):
    cmd = claude_chat.build_command("claude.exe", "haiku", None)
    tools = cmd[cmd.index("--tools") + 1]
    assert tools == "Read,Grep,Glob"
    assert "Read(./.env)" in cmd and "--dangerously-skip-permissions" not in cmd


def test_errors(state, monkeypatch):
    with pytest.raises(claude_chat.ClaudeChatError):
        claude_chat.send("   ", path=state)
    with pytest.raises(claude_chat.ClaudeChatError, match="too long"):
        claude_chat.send("x" * (claude_chat.MAX_MESSAGE_CHARS + 1), path=state)
    monkeypatch.setattr(claude_code, "find_cli", lambda: None)
    with pytest.raises(claude_chat.ClaudeChatError, match="isn't installed"):
        claude_chat.send("hi", path=state)
    assert claude_chat.send("/model sonnet", path=state)["pinned"] == "sonnet"   # commands work without the CLI


def test_parse():
    out = json.dumps({"result": "Hello", "session_id": "abc", "total_cost_usd": 0.02,
                      "usage": {"input_tokens": 3, "cache_read_input_tokens": 7, "output_tokens": 4}})
    r = claude_chat.parse(0, out, "")
    assert r == {"text": "Hello", "session_id": "abc", "input_tokens": 10, "output_tokens": 4, "cost_usd": 0.02}
    with pytest.raises(claude_chat.ClaudeChatError, match="signed in"):
        claude_chat.parse(1, json.dumps({"is_error": True, "result": "Please run /login"}), "")
    with pytest.raises(claude_chat.ClaudeChatError, match="usable"):
        claude_chat.parse(1, "garbage", "boom")
