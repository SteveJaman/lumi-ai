"""Lumi can edit her own modules and web client through write_file and edit_file (each one
approved). The approval gate, money and PC-control code, secrets, state, hooks and the SDK stay
refused. Run: pytest tests/test_self_edit.py"""

import pytest

from modules import agent_tools
from modules.agent_tools import ToolError


@pytest.fixture
def ws(tmp_path, monkeypatch):
    monkeypatch.setattr(agent_tools, "WORKSPACE_ROOT", str(tmp_path))
    for d in ("modules", "web", "sdk", "data/tasks", "data/hooks", ".git", "data/memories", "island/src-tauri"):
        (tmp_path / d).mkdir(parents=True, exist_ok=True)
    return tmp_path


def test_write_allowed_in_own_modules_and_web(ws):
    agent_tools.write_file("modules/new_helper.py", "x = 1\n")
    agent_tools.write_file("web/notes.js", "// hi\n")
    assert (ws / "modules" / "new_helper.py").read_text(encoding="utf-8") == "x = 1\n"
    assert (ws / "web" / "notes.js").is_file()


@pytest.mark.parametrize("path", [
    ".git/config", "data/tasks/lumi_tasks.json", "data/hooks/evil.py", "sdk/server.py",
    ".env", "data/memories/a.txt", "island/src-tauri/tauri.conf.json", "plugin/minecraft_bot.py",
])
def test_state_secrets_sdk_and_hooks_stay_refused(ws, path):
    with pytest.raises(ToolError):
        agent_tools.write_file(path, "x")


@pytest.mark.parametrize("path", [p for p in agent_tools.SELF_LOCKED if "." in p.rsplit("/", 1)[-1]] + [
    "modules/robinhood.py", "modules/robinhood_orders.py", "modules/pc_control.py", "web/robinhood_orders.js"])
def test_approval_gate_and_money_code_is_locked(ws, path):
    (ws / path).parent.mkdir(parents=True, exist_ok=True)
    (ws / path).write_text("original\n", encoding="utf-8")
    with pytest.raises(ToolError):
        agent_tools.write_file(path, "changed\n")
    with pytest.raises(ToolError):
        agent_tools.edit_file(path, "original", "changed")
    assert (ws / path).read_text(encoding="utf-8") == "original\n"


def test_new_file_named_like_a_core_file_is_a_shadow(ws):
    with pytest.raises(ToolError):
        agent_tools.write_file("prompter.py", "x")          # root-level stray copy
    with pytest.raises(ToolError):
        agent_tools.write_file("modules/memory.py", "x")    # not there yet: would be a shadow
    (ws / "modules" / "memory.py").write_text("real\n", encoding="utf-8")
    agent_tools.write_file("modules/memory.py", "edited\n")  # the real file may be changed
    assert (ws / "modules" / "memory.py").read_text(encoding="utf-8") == "edited\n"


def test_edit_replaces_one_unique_passage_and_keeps_a_backup(ws):
    f = ws / "web" / "app.js"
    f.write_text("const a = 1;\nconst b = 2;\nconst c = 3;\n", encoding="utf-8")
    out = agent_tools.edit_file("web/app.js", "const b = 2;", "const b = 20;")
    assert f.read_text(encoding="utf-8") == "const a = 1;\nconst b = 20;\nconst c = 3;\n"
    assert (ws / "web" / "app.js.bak").read_text(encoding="utf-8").count("const b = 2;") == 1
    assert out.startswith("Edited web/app.js at line 2")


def test_edit_can_delete_a_passage(ws):
    f = ws / "web" / "app.js"
    f.write_text("keep\nremove me\nkeep too\n", encoding="utf-8")
    agent_tools.edit_file("web/app.js", "remove me\n", "")
    assert f.read_text(encoding="utf-8") == "keep\nkeep too\n"


def test_edit_refuses_missing_repeated_empty_and_absent_files(ws):
    f = ws / "web" / "app.js"
    f.write_text("x\nx\n", encoding="utf-8")
    with pytest.raises(ToolError, match="matches 2 places"):
        agent_tools.edit_file("web/app.js", "x", "y")
    with pytest.raises(ToolError, match="not found"):
        agent_tools.edit_file("web/app.js", "nope", "y")
    with pytest.raises(ToolError, match="empty"):
        agent_tools.edit_file("web/app.js", "", "y")
    with pytest.raises(ToolError, match="No such file"):
        agent_tools.edit_file("web/missing.js", "a", "b")
    assert f.read_text(encoding="utf-8") == "x\nx\n"        # nothing changed


def test_approval_card_shows_a_diff_against_the_real_file(ws):
    (ws / "web" / "app.js").write_text("const a = 1;\nconst b = 2;\n", encoding="utf-8")
    preview = agent_tools.approval_preview("edit_file", {
        "path": "web/app.js", "old_string": "const b = 2;\n", "new_string": "const b = 20;\n"})
    assert preview.startswith("Change web/app.js") and " const a = 1;" in preview
    assert "-const b = 2;" in preview and "+const b = 20;" in preview
    whole = agent_tools.approval_preview("write_file", {"path": "web/app.js", "content": "const a = 1;\n"})
    assert "-const b = 2;" in whole
    assert agent_tools.approval_preview("write_file", {"path": "web/new.js", "content": "y"}) is None


def test_edit_keeps_line_endings_and_refuses_broken_python(ws):
    unix, win = ws / "web" / "u.js", ws / "web" / "w.js"
    unix.write_bytes(b"a\nb\n")
    win.write_bytes(b"a\r\nb\r\n")
    agent_tools.edit_file("web/u.js", "b\n", "c\n")
    agent_tools.edit_file("web/w.js", "a\nb", "a\nc")
    assert unix.read_bytes() == b"a\nc\n" and win.read_bytes() == b"a\r\nc\r\n"
    agent_tools.write_file("web/u.js", "x\ny\n")
    assert unix.read_bytes() == b"x\ny\n"
    py = ws / "modules" / "m.py"
    py.write_text("def f():\n    return 1\n", encoding="utf-8")
    call = {"path": "modules/m.py", "old_string": "    return 1", "new_string": "return 1"}
    assert "would break" in agent_tools.write_refusal("edit_file", call)       # before anyone is asked
    with pytest.raises(ToolError, match="would break"):
        agent_tools.edit_file(**call)
    assert py.read_text(encoding="utf-8") == "def f():\n    return 1\n"
    assert agent_tools.write_refusal("edit_file", {**call, "new_string": "    return 2"}) is None


def test_the_lock_ignores_case(ws):
    for p in ("Modules/Prompter.py", "DATA/Hooks/x.py", ".ENV"):
        assert agent_tools.write_refusal("write_file", {"path": p, "content": "x"})


def test_long_files_are_read_in_parts(ws):
    (ws / "web" / "long.js").write_text("".join(f"line {i} {'x' * 40}\n" for i in range(1, 501)), encoding="utf-8")
    assert "500 lines; use start_line" in agent_tools.read_file("web/long.js")[:120]
    part = agent_tools.read_file("web/long.js", 300)
    assert "lines 300-" in part and "\nline 300 " in part and "start_line=" in part and len(part) < 4000
    assert "end of file" in agent_tools.read_file("web/long.js", "499")
    assert "long.js:42:" in agent_tools.search_files("line 42 ", "web/long.js")      # one file


def test_python_commands_use_lumis_environment():
    import sys
    assert agent_tools._own_python("python -m pytest tests/x.py") == f'"{sys.executable}" -m pytest tests/x.py'
    assert agent_tools._own_python("pytest tests/x.py -q") == f'"{sys.executable}" -m pytest tests/x.py -q'
    assert agent_tools.command_refusal("pytest tests/x.py") is None
    assert agent_tools._own_python("pip list") == f'"{sys.executable}" -m pip list'
    assert agent_tools._own_python("git status") == "git status"
    assert agent_tools._own_python("python3x y") == "python3x y"


def test_code_that_mentions_a_login_asks_instead_of_being_refused(ws):
    from modules import standing_rules as sr
    code = {"path": "web/x.js", "old_string": "a", "new_string": "showLogin(password)"}
    assert sr.classify("edit_file", code).tier == sr.ASK_ON_SCREEN
    assert sr.classify("write_file", {"path": "note.md", "content": "my password"}).tier == sr.USER_TAKEOVER
    assert sr.classify("write_file", {"path": "password.py", "content": "x"}).tier == sr.USER_TAKEOVER


@pytest.mark.parametrize("path,asks", [("modules/m.py", 1), ("web/a.js", 1), ("notes/a.md", 0)])
def test_own_code_asks_even_in_yolo_or_under_a_rule(ws, monkeypatch, path, asks):
    import asyncio
    from types import SimpleNamespace
    from modules import prompter
    p = prompter.Prompter.__new__(prompter.Prompter)
    p.signals = SimpleNamespace(sdk=None)
    asked = []

    async def gate(name, args):
        return None, True                               # a standing rule said yes

    async def confirm(name, args, *a, **k):
        asked.append(name)
        return False
    monkeypatch.setattr(p, "_policy_gate", gate, raising=False)
    monkeypatch.setattr(p, "_confirm", confirm, raising=False)
    monkeypatch.setattr(p, "_harness_yolo_active", lambda: True, raising=False)
    monkeypatch.setattr(p, "_snapshot_before_write", lambda *a: None, raising=False)
    asyncio.run(p._run_tool("write_file", {"path": path, "content": "x = 1\n"}))
    assert len(asked) == asks and (ws / path).exists() == (not asks)


def test_edit_file_is_wired_behind_approval_and_out_of_yolo_and_always_allow(ws):
    from modules import hitl_server, prompter
    assert "edit_file" in agent_tools.CONFIRM_REQUIRED_TOOLS
    assert "edit_file" in hitl_server.NEVER_ALWAYS_ALLOW
    assert "edit_file" not in prompter._YOLO_TOOLS            # always asks, even in YOLO
    names = {s["function"]["name"] for s in agent_tools.TOOL_SCHEMAS}
    assert "edit_file" in names
    schema = next(s for s in agent_tools.TOOL_SCHEMAS if s["function"]["name"] == "edit_file")
    assert set(schema["function"]["parameters"]["required"]) == {"path", "old_string", "new_string"}


def test_read_only_helpers_do_not_get_edit_file():
    from modules import duet_agent, team
    assert "edit_file" not in duet_agent.TOOL_NAMES
    assert [k for k, role in team.ROLES.items() if "edit_file" in role["tools"]] == ["coder"]
