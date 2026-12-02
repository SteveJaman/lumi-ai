"""Quick Claude (modules/claude_chat.py): /model, /new, /usage, session resume. The CLI is faked."""
import json
import os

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


# ── environment panel (computer, folder, branch, CLAUDE.md, memory, context) ──

def test_environment_reads_instructions_memory_and_context(tmp_path, state):
    root = tmp_path / "Lumi-master"
    root.mkdir()
    (root / "CLAUDE.md").write_text("# Rules\nBe kind.", encoding="utf-8")
    mem = tmp_path / "memory"
    mem.mkdir()
    (mem / "MEMORY.md").write_text("- [Hardware](hw.md) — RTX 2080 Ti\n- [Setup](setup.md) — conda env lumi\n", encoding="utf-8")
    (mem / "hw.md").write_text("x", encoding="utf-8")
    (mem / "setup.md").write_text("y", encoding="utf-8")
    env = claude_chat.environment(root=str(root), mem_dir=str(mem), path=state)
    assert env["folder_name"] == "Lumi-master" and env["computer"]
    assert "Be kind." in env["instructions"]
    titles = {m["name"]: m for m in env["memory"]}
    assert titles["hw.md"]["title"] == "Hardware" and titles["hw.md"]["hook"] == "RTX 2080 Ti"
    assert env["context_pct"] == 0


def test_environment_without_files(tmp_path, state):
    env = claude_chat.environment(root=str(tmp_path), mem_dir=str(tmp_path / "nope"), path=state)
    assert env["instructions"] == "" and env["memory"] == [] and env["branch"] == ""


def test_context_share_follows_last_input(state):
    run = fake_runner([reply(i=50_000, o=10)])
    claude_chat.send("hi", path=state, runner=run)
    assert claude_chat.status(state)["context_pct"] == 25


def test_memory_dir_mangles_like_claude_code():
    d = claude_chat.memory_dir(r"c:\Users\anguy\OneDrive - Kennesaw State University\Documents\Lumi-master")
    assert d.endswith(os.path.join("c--Users-anguy-OneDrive---Kennesaw-State-University-Documents-Lumi-master", "memory"))


# ── Code | Chat backend (both are the CLI on your plan; chat has no tools) ──

def test_backend_defaults_to_code_and_switches(state):
    assert claude_chat.status(state)["backend"] == "code"
    assert "chat" in claude_chat.send("/backend", path=state)["text"]
    out = claude_chat.send("/backend chat", path=state)
    assert out["command"] and out["backend"] == "chat"
    assert claude_chat.send("/backend nope", path=state)["backend"] == "chat"      # unknown: unchanged
    assert claude_chat.send("/backend code", path=state)["backend"] == "code"


def test_chat_backend_runs_cli_without_tools(state):
    run = fake_runner([reply("hi", "chat-1"), reply("again", "chat-1")])
    claude_chat.send("/backend chat", path=state)
    claude_chat.send("hello", path=state, runner=run)
    cmd = run.calls[0][0]
    assert cmd[cmd.index("--tools") + 1] == "" and "--disallowedTools" not in cmd
    claude_chat.send("more", path=state, runner=run)
    assert run.calls[1][0][run.calls[1][0].index("--resume") + 1] == "chat-1"


def test_each_backend_keeps_its_own_conversation(state):
    run = fake_runner([reply(sid="code-1"), reply(sid="chat-1"), reply(sid="code-1")])
    claude_chat.send("a", path=state, runner=run)
    claude_chat.send("/backend chat", path=state)
    claude_chat.send("b", path=state, runner=run)
    assert "--resume" not in run.calls[1][0]                       # chat does not resume the code session
    claude_chat.send("/backend code", path=state)
    claude_chat.send("c", path=state, runner=run)
    assert run.calls[2][0][run.calls[2][0].index("--resume") + 1] == "code-1"


def test_new_only_forgets_current_backend(state):
    run = fake_runner([reply(sid="code-1"), reply(sid="chat-1")])
    claude_chat.send("a", path=state, runner=run)
    claude_chat.send("/backend chat", path=state)
    claude_chat.send("b", path=state, runner=run)
    claude_chat.send("/new", path=state)
    st = json.load(open(state))
    assert "chat_session_id" not in st and st["session_id"] == "code-1"
