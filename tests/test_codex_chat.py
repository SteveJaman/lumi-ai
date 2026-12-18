"""Quick Codex (modules/codex_chat.py): your ChatGPT plan only, read-only, sessions, threads, plan usage.
The CLI is faked and ~/.codex is a temporary folder."""
import json
import os

import pytest

from modules import codex_chat as C

THREAD = "01a28ac1-da41-72d2-b1aa-0d382f3e3c61"


@pytest.fixture
def home(tmp_path, monkeypatch):
    h = tmp_path / "codex"
    h.mkdir()
    monkeypatch.setenv("CODEX_HOME", str(h))
    monkeypatch.setattr(C, "find_cli", lambda: "C:/fake/codex.exe")
    (h / "auth.json").write_text(json.dumps({"auth_mode": "chatgpt", "OPENAI_API_KEY": None,
                                             "tokens": {"access_token": "secret"}}), encoding="utf-8")
    (h / "config.toml").write_text('model = "gpt-a"\nmodel_reasoning_effort = "medium"\n\n[projects.x]\nmodel = "nope"\n',
                                   encoding="utf-8")
    (h / "models_cache.json").write_text(json.dumps({"models": [
        {"slug": "gpt-a", "display_name": "GPT-A", "visibility": "list", "description": "strong",
         "supported_reasoning_levels": [{"effort": "low"}, {"effort": "high"}], "context_window": 1000},
        {"slug": "gpt-b", "display_name": "GPT-B", "visibility": "list", "description": "fast"},
        {"slug": "hidden", "visibility": "hide"}]}), encoding="utf-8")
    return h


@pytest.fixture
def state(tmp_path):
    return str(tmp_path / "codex_chat.json")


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


def reply(text="hi", thread=THREAD, i=100, o=5):
    return {"text": text, "thread": thread, "changes": [], "input_tokens": i, "cached_tokens": 50, "output_tokens": o}


def rollout(home, thread=THREAD, cwd="C:/elsewhere", user="Hello there", answer="Hi!", limits=True,
            originator="Codex Desktop", day=("2026", "12", "18")):
    d = home / "sessions" / day[0] / day[1] / day[2]
    d.mkdir(parents=True, exist_ok=True)
    rows = [{"type": "session_meta", "payload": {"id": thread, "cwd": cwd, "originator": originator}},
            {"type": "response_item", "payload": {"type": "message", "role": "developer",
                                                  "content": [{"type": "input_text", "text": "You are Codex"}]}},
            {"type": "response_item", "payload": {"type": "message", "role": "user",
                                                  "content": [{"type": "input_text", "text": "<environment_context>x"}]}},
            {"type": "response_item", "payload": {"type": "message", "role": "user",
                                                  "content": [{"type": "input_text", "text": user}]}},
            {"type": "response_item", "payload": {"type": "message", "role": "assistant",
                                                  "content": [{"type": "output_text", "text": answer}]}},
            {"type": "event_msg", "payload": {"type": "token_count", "info": {
                "last_token_usage": {"input_tokens": 250}, "model_context_window": 1000},
                "rate_limits": {"plan_type": "plus", "primary": {"used_percent": 33.0, "window_minutes": 300,
                                                                 "resets_at": 1797639982},
                                "secondary": {"used_percent": 37.0, "window_minutes": 10080, "resets_at": 1798161162}}
                if limits else None}}]
    p = d / f"rollout-2026-12-18T15-04-49-{thread}.jsonl"
    p.write_text("\n".join(json.dumps(r) for r in rows) + "\n", encoding="utf-8")
    return p


# ── your plan, never an API key ─────────────────────────────────────────────

def test_the_sign_in_mode_is_read_and_nothing_else(home):
    assert C.auth_mode() == "chatgpt"
    (home / "auth.json").write_text(json.dumps({"auth_mode": "apikey", "OPENAI_API_KEY": "sk-x"}), encoding="utf-8")
    assert C.auth_mode() == "apikey"
    (home / "auth.json").unlink()
    assert C.auth_mode() is None


def test_an_api_key_sign_in_is_refused(home, state):
    (home / "auth.json").write_text(json.dumps({"auth_mode": "apikey", "OPENAI_API_KEY": "sk-x"}), encoding="utf-8")
    run = fake_runner([reply()])
    with pytest.raises(C.CodexChatError, match="API key"):
        C.send("hello", state, runner=run)
    assert run.calls == []


def test_not_signed_in_or_not_installed_is_said_plainly(home, state, monkeypatch):
    (home / "auth.json").unlink()
    with pytest.raises(C.CodexChatError, match="isn't signed in"):
        C.send("hello", state, runner=fake_runner([]))
    monkeypatch.setattr(C, "find_cli", lambda: None)
    with pytest.raises(C.CodexChatError, match="isn't installed"):
        C.send("hello", state, runner=fake_runner([]))


def test_api_keys_never_reach_codex(monkeypatch):
    monkeypatch.setenv("OPENAI_API_KEY", "sk-live")
    monkeypatch.setenv("CODEX_API_KEY", "sk-live")
    monkeypatch.setenv("OPENAI_BASE_URL", "https://elsewhere")
    env = C.child_env()
    assert not {"OPENAI_API_KEY", "CODEX_API_KEY", "OPENAI_BASE_URL"} & set(env)


def test_status_and_environment_never_carry_the_tokens(home, state):
    blob = json.dumps(C.status(state)) + json.dumps(C.environment(path=state))
    assert "secret" not in blob


# ── commands sent to the CLI ────────────────────────────────────────────────

def test_a_new_session_starts_a_read_only_thread_then_resumes_it(home, state):
    run = fake_runner([reply("first"), reply("second")])
    r1 = C.send("what is in modules?", state, runner=run)
    assert r1["text"] == "first" and r1["thread"] == THREAD
    cmd, msg = run.calls[0]
    assert cmd[:2] == ["C:/fake/codex.exe", "exec"] and "resume" not in cmd
    assert cmd[cmd.index("-s") + 1] == "read-only" and "-C" in cmd
    assert 'approval_policy="never"' in cmd and cmd[-1] == "-"
    assert "--dangerously-bypass-approvals-and-sandbox" not in cmd
    assert msg.startswith("[Sent from Lumi") and msg.endswith("what is in modules?")
    C.send("and then?", state, runner=run)
    cmd2, msg2 = run.calls[1]
    assert cmd2[1:4] == ["exec", "resume", THREAD] and msg2 == "and then?"
    st = C.status(state)
    assert st["usage"]["turns"] == 2 and st["usage"]["input_tokens"] == 200
    assert st["sessions"][0]["title"] == "what is in modules?"


def test_model_and_effort_are_passed_when_pinned(home, state):
    assert "Unknown model" in C.send("/model gpt-z", state)["text"]
    assert "Unknown model" in C.send("/model hidden", state)["text"]
    assert C.send("/model gpt-b", state)["pinned"] == "gpt-b"
    assert C.send("/effort high", state)["effort"] == "high"
    assert "default" in C.send("/effort banana", state)["text"]
    run = fake_runner([reply()])
    C.send("hi", state, runner=run)
    cmd = run.calls[0][0]
    assert cmd[cmd.index("-m") + 1] == "gpt-b" and 'model_reasoning_effort="high"' in cmd
    C.send("/model default", state)
    C.send("/effort default", state)
    run2 = fake_runner([reply()])
    C.send("again", state, runner=run2)
    assert "-m" not in run2.calls[0][0] and not any("model_reasoning_effort" in a for a in run2.calls[0][0])


def test_model_text_lists_only_listed_models_and_the_app_default(home, state):
    text = C.send("/model", state)["text"]
    assert "gpt-a" in text and "gpt-b" in text and "hidden" not in text and "default (gpt-a)" in text
    assert C.default_model() == "gpt-a"


def test_sessions_new_switch_rename_delete(home, state):
    run = fake_runner([reply("one", thread="aaaaaaaa-1111"), reply("two", thread="bbbbbbbb-2222")])
    C.send("first chat", state, runner=run)
    C.send("/new", state)
    C.send("second chat", state, runner=run)
    rows = C.status(state)["sessions"]
    assert [r["title"] for r in rows] == ["second chat", "first chat"]
    res = C.send("/switch 2", state)
    assert res["active"] == rows[1]["id"] and [m["text"] for m in res["history"]] == ["first chat", "one"]
    assert "Renamed" in C.send("/rename Old one", state)["text"]
    assert "Removed 'Old one'" in C.send("/delete", state)["text"]
    assert [r["title"] for r in C.status(state)["sessions"]] == ["second chat"]
    assert "codex resume bbbbbbbb-2222" in C.send("/resume", state)["text"]


def test_a_vanished_thread_starts_over_once(home, state):
    run = fake_runner([reply("one"), C.CodexChatError("Codex didn't return an answer: thread not found"),
                       reply("fresh", thread="cccccccc-3333")])
    C.send("hi", state, runner=run)
    assert C.send("still there?", state, runner=run)["text"] == "fresh"
    assert "resume" not in run.calls[2][0] and run.calls[2][1].startswith("[Sent from Lumi")
    assert C.status(state)["thread"] == "cccccccc-3333"


def test_one_message_at_a_time_and_a_length_cap(home, state):
    assert C._busy.acquire(blocking=False)
    try:
        with pytest.raises(C.CodexChatError, match="still answering"):
            C.send("hi", state, runner=fake_runner([reply()]))
    finally:
        C._busy.release()
    with pytest.raises(C.CodexChatError, match="too long"):
        C.send("x" * (C.MAX_MESSAGE_CHARS + 1), state, runner=fake_runner([]))


# ── parsing codex exec --json ───────────────────────────────────────────────

def jl(*events):
    return "\n".join(json.dumps(e) for e in events)


def test_parse_takes_the_final_answer_usage_and_changes():
    out = jl({"type": "thread.started", "thread_id": THREAD}, {"type": "turn.started"},
             {"type": "item.completed", "item": {"type": "agent_message", "text": "looking", "phase": "commentary"}},
             {"type": "item.completed", "item": {"type": "file_change", "changes": [{"path": "C:/x/a.py", "kind": "update"}]}},
             {"type": "item.completed", "item": {"type": "agent_message", "text": "done", "phase": "final_answer"}},
             {"type": "turn.completed", "usage": {"input_tokens": 10, "cached_input_tokens": 4, "output_tokens": 3,
                                                  "reasoning_output_tokens": 2}})
    r = C.parse(0, "noise\n" + out, "")
    assert r["text"] == "done" and r["thread"] == THREAD and r["changes"] == ["update a.py"]
    assert (r["input_tokens"], r["cached_tokens"], r["output_tokens"]) == (10, 4, 5)


def test_parse_turns_failures_into_plain_errors():
    with pytest.raises(C.CodexChatError, match="limit is used up"):
        C.parse(1, jl({"type": "turn.failed", "error": {"message": "You've hit your usage limit."}}), "")
    with pytest.raises(C.CodexChatError, match="isn't signed in"):
        C.parse(1, "", "401 Unauthorized")
    with pytest.raises(C.CodexChatError, match="exit 2"):
        C.parse(2, "", "boom")


# ── threads on this PC and plan usage ───────────────────────────────────────

def test_threads_are_listed_with_their_names_and_folder(home, tmp_path):
    rollout(home, cwd=str(tmp_path))
    rollout(home, thread="01a28abb-cf23-74f2-ac97-c401156ea28a", user="[Sent from Lumi's web dashboard on this PC. x]\r\n\r\nfix it",
            originator="codex_exec")
    (home / "session_index.jsonl").write_text(json.dumps({"id": THREAD, "thread_name": "Design work"}) + "\n",
                                              encoding="utf-8")
    rows = {r["thread"]: r for r in C.desktop_threads(root=str(tmp_path))}
    assert rows[THREAD]["title"] == "Design work" and rows[THREAD]["here"] and rows[THREAD]["app"]
    other = rows["01a28abb-cf23-74f2-ac97-c401156ea28a"]
    assert other["title"] == "fix it" and not other["here"] and not other["app"]
    assert C.desktop_history(THREAD) == [{"role": "me", "text": "Hello there"}, {"role": "codex", "text": "Hi!"}]


def test_only_threads_from_lumis_folder_continue_here(home, state, tmp_path):
    rollout(home, cwd="C:/somewhere/else")
    with pytest.raises(C.CodexChatError, match="Lumi's own folder"):
        C.continue_thread(THREAD, path=state, root=str(tmp_path))
    rollout(home, cwd=str(tmp_path))
    res = C.continue_thread(THREAD, "Design work", path=state, root=str(tmp_path))
    assert res["history"][0]["text"] == "Hello there" and C.status(state)["thread"] == THREAD
    with pytest.raises(C.CodexChatError):
        C.desktop_history("../../etc/passwd")


def test_plan_limits_come_from_codex_logs(home, state):
    assert C.plan_limits() is None
    rollout(home)
    lim = C.plan_limits()
    assert lim["plan"] == "plus" and lim["primary"]["used_percent"] == 33.0 and lim["secondary"]["window_minutes"] == 10080
    text = C.send("/usage", state)["text"]
    assert "5-hour window: 33% used" in text and "Weekly window: 37% used" in text and "Plus" in text


def test_context_share_uses_codexs_own_count(home, state):
    rollout(home)
    C.send("hi", state, runner=fake_runner([reply()]))
    assert C.status(state)["context_pct"] == 25          # 250 of a 1000-token window


def test_the_routes_are_not_reachable_remotely():
    from modules import socketIO
    assert not [p for p in socketIO._REMOTE_API_ALLOW if "codex" in str(p)]


def test_find_cli_prefers_the_override(tmp_path, monkeypatch):
    exe = tmp_path / "codex.exe"
    exe.write_text("")
    monkeypatch.setenv("LUMI_CODEX_CLI", str(exe))
    assert C.find_cli() == str(exe)
    monkeypatch.setenv("LUMI_CODEX_CLI", str(tmp_path / "missing.exe"))
    assert C.find_cli() is None
