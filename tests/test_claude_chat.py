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
    u = claude_chat.status(state)["usage"]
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
    assert r == {"text": "Hello", "session_id": "abc", "input_tokens": 10, "output_tokens": 4, "cost_usd": 0.02, "turns": 1}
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


def test_new_keeps_old_sessions_in_the_list(state):
    run = fake_runner([reply(sid="code-1"), reply(sid="chat-1")])
    claude_chat.send("first question", path=state, runner=run)
    claude_chat.send("/backend chat", path=state)
    claude_chat.send("second", path=state, runner=run)
    claude_chat.send("/new", path=state)
    rows = claude_chat.status(state)["sessions"]
    assert len(rows) == 3 and claude_chat.status(state)["session"] is False       # a fresh, unstarted chat session
    assert {r["title"] for r in rows} >= {"first question", "second"}


def test_context_share_divides_by_internal_turns(state):
    r = reply(i=300_000, o=10)
    r["turns"] = 6                       # the CLI sums every internal turn; the context is about one turn's share
    claude_chat.send("hi", path=state, runner=fake_runner([r]))
    assert claude_chat.status(state)["context_pct"] == 25


# ── named, switchable sessions ──

def test_first_message_names_and_pre_assigns_the_session(state):
    run = fake_runner([reply("a", sid="ignored"), reply("b")])
    claude_chat.send("what is in modules?", path=state, runner=run)
    cmd = run.calls[0][0]
    assert cmd[cmd.index("-n") + 1] == "Lumi: what is in modules?"
    assert "--session-id" in cmd and "--resume" not in cmd
    claude_chat.send("and tests?", path=state, runner=run)
    again = run.calls[1][0]
    assert "--resume" in again and "-n" not in again and "--session-id" not in again


def test_switch_resumes_that_sessions_own_conversation(state):
    run = fake_runner([reply(sid="A"), reply(sid="B"), reply(sid="A")])
    claude_chat.send("alpha", path=state, runner=run)
    claude_chat.send("/new beta", path=state)
    claude_chat.send("beta msg", path=state, runner=run)
    rows = claude_chat.status(state)["sessions"]
    assert [r["title"] for r in rows] == ["beta", "alpha"]                        # newest first
    out = claude_chat.send("/switch 2", path=state)
    assert "alpha" in out["text"] and out["active"] == rows[1]["id"]
    claude_chat.send("back to alpha", path=state, runner=run)
    cmd = run.calls[2][0]
    assert cmd[cmd.index("--resume") + 1] == "A"


def test_sessions_rename_delete_and_resume_text(state):
    run = fake_runner([reply(sid="S1")])
    assert "No sessions" in claude_chat.send("/sessions", path=state)["text"]
    claude_chat.send("hello", path=state, runner=run)
    assert "1. hello" in claude_chat.send("/sessions", path=state)["text"]
    assert "claude --resume S1" in claude_chat.send("/resume", path=state)["text"]
    assert "Renamed" in claude_chat.send("/rename Planning", path=state)["text"]
    assert claude_chat.status(state)["sessions"][0]["title"] == "Planning"
    claude_chat.send("/delete", path=state)
    assert claude_chat.status(state)["sessions"] == [] and claude_chat.status(state)["active"] is None


def test_old_state_layout_is_migrated(state):
    with open(state, "w", encoding="utf-8") as f:
        json.dump({"backend": "code", "session_id": "old-code", "chat_session_id": "old-chat",
                   "usage": {"turns": 2, "input_tokens": 5, "output_tokens": 1, "cost_usd": 0.1}}, f)
    st = claude_chat.status(state)
    assert st["backend"] == "code" and st["session"] and st["usage"]["turns"] == 2 and len(st["sessions"]) == 2
    run = fake_runner([reply()])
    claude_chat.send("more", path=state, runner=run)
    cmd = run.calls[0][0]
    assert cmd[cmd.index("--resume") + 1] == "old-code"


def test_history_reads_visible_messages_from_the_transcript(tmp_path, monkeypatch):
    home = tmp_path / "home"
    root = tmp_path / "proj"
    monkeypatch.setattr(os.path, "expanduser", lambda p: str(home) if p == "~" else p)
    d = home / ".claude" / "projects" / claude_chat.re.sub(r"[^A-Za-z0-9]", "-", os.path.abspath(str(root)))
    d.mkdir(parents=True)
    rows = [{"type": "queue-operation"},
            {"type": "user", "message": {"role": "user", "content": "hi there"}},
            {"type": "assistant", "message": {"content": [{"type": "text", "text": "hello!"}, {"type": "tool_use", "name": "Read"}]}},
            {"type": "user", "message": {"content": "<system-reminder>x</system-reminder>"}},
            {"type": "assistant", "isSidechain": True, "message": {"content": "hidden"}}]
    (d / "abcd1234-0000.jsonl").write_text(chr(10).join(json.dumps(r) for r in rows), encoding="utf-8")
    assert claude_chat.history("abcd1234-0000", root=str(root)) == [
        {"role": "me", "text": "hi there"}, {"role": "claude", "text": "hello!"}]
    assert claude_chat.history("../../etc/passwd", root=str(root)) == []


# ── edits (Code mode can change files; secrets and protected paths stay denied) ──

def test_code_mode_can_edit_by_default_with_deny_rules(state):
    run = fake_runner([reply()])
    assert claude_chat.status(state)["edit"] is True
    claude_chat.send("add a docstring to utils.py", path=state, runner=run)
    cmd = run.calls[0][0]
    assert cmd[cmd.index("--tools") + 1] == "Read,Grep,Glob,Edit,Write"
    assert cmd[cmd.index("--permission-mode") + 1] == "acceptEdits"
    assert "Read(./.env)" in cmd and any(c.startswith("Edit(./") for c in cmd)        # secrets/protected stay denied
    assert "Bash" not in cmd[cmd.index("--tools") + 1] and "--dangerously-skip-permissions" not in cmd


def test_edit_off_is_read_only_and_chat_never_edits(state):
    claude_chat.send("/edit off", path=state)
    run = fake_runner([reply(), reply()])
    claude_chat.send("look", path=state, runner=run)
    cmd = run.calls[0][0]
    assert cmd[cmd.index("--tools") + 1] == "Read,Grep,Glob" and "--permission-mode" not in cmd
    claude_chat.send("/edit on", path=state)
    claude_chat.send("/backend chat", path=state)
    claude_chat.send("hi", path=state, runner=run)
    chat_cmd = run.calls[1][0]
    assert chat_cmd[chat_cmd.index("--tools") + 1] == "" and "--permission-mode" not in chat_cmd


def test_edit_command_reports_state(state):
    assert "on" in claude_chat.send("/edit", path=state)["text"]
    assert claude_chat.send("/edit off", path=state)["edit"] is False
    assert claude_chat.send("/edit maybe", path=state)["edit"] is False


def test_island_claude_tab_sends_to_claude_or_codex(monkeypatch):
    """The Island's one chat tab: a target picks the backend, and each backend's errors come back as ok=false with
    that backend's status (modules/island_bridge.py chat_send)."""
    from modules import claude_chat, codex_chat, island_bridge

    monkeypatch.setattr(claude_chat, "send", lambda text: {"text": f"claude:{text}"})
    monkeypatch.setattr(codex_chat, "send", lambda text: {"text": f"codex:{text}", "model": "gpt"})
    assert island_bridge.chat_send("claude", "hi") == {"ok": True, "text": "claude:hi", "target": "claude"}
    assert island_bridge.chat_send("codex", "hi") == {"ok": True, "text": "codex:hi", "model": "gpt", "target": "codex"}
    assert island_bridge.chat_send("", "hi")["text"] == "claude:hi"        # no target: Claude, as before

    def refuse(text):
        raise codex_chat.CodexChatError("Codex isn't signed in.")
    monkeypatch.setattr(codex_chat, "send", refuse)
    monkeypatch.setattr(codex_chat, "status", lambda *a, **k: {"sessions": [], "backend_marker": "codex"})
    out = island_bridge.chat_send("codex", "hi")
    assert out["ok"] is False and out["error"] == "Codex isn't signed in." and out["backend_marker"] == "codex"
