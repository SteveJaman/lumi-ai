"""Tests for the filesystem sandbox — no external services required."""

import os
import pytest

from modules.agent_tools import _safe_path, ToolError
from constants import WORKSPACE_ROOT


def test_safe_path_accepts_workspace_files():
    p = _safe_path("modules/prompter.py")
    assert p.startswith(os.path.abspath(WORKSPACE_ROOT))


def test_safe_path_accepts_backslash_input():
    p = _safe_path("modules\\prompter.py")
    # On Windows, backslashes are path separators; the resolved file
    # should still live inside the workspace.
    assert os.path.abspath(WORKSPACE_ROOT) in p


def test_safe_path_rejects_parent_traversal():
    with pytest.raises(ToolError):
        _safe_path("../etc/passwd")
    with pytest.raises(ToolError):
        _safe_path("../../..")


def test_safe_path_rejects_absolute_outside_root():
    with pytest.raises(ToolError):
        _safe_path("C:/Windows/System32")
    with pytest.raises(ToolError):
        _safe_path("/etc/passwd")


def test_safe_path_refuses_absolute_paths_with_a_clear_error():
    """An absolute path outside the workspace is refused on every OS, with a message
    that tells the model to give a project-relative path instead."""
    for path in ("C:/Windows/System32", "C:\\Windows\\System32", "/etc/passwd",
                 "\\Windows\\System32\\drivers", "/usr/bin/python3"):
        with pytest.raises(ToolError, match="relative to the project folder"):
            _safe_path(path)


@pytest.mark.skipif(os.name != "nt", reason="UNC paths only exist on Windows")
def test_safe_path_refuses_unc_paths():
    for path in ("\\\\host\\share\\x.txt", "//host/share/x.txt", "\\\\?\\C:\\Windows"):
        with pytest.raises(ToolError):
            _safe_path(path)


def test_safe_path_accepts_the_workspace_absolute_path():
    full = os.path.join(os.path.realpath(WORKSPACE_ROOT), "modules", "prompter.py")
    assert _safe_path(full) == full


def test_safe_path_keeps_leading_slash_for_new_top_level_file():
    # "/notes.md" (one name, may not exist yet) is still taken as relative to the project.
    p = _safe_path("/lumi_new_notes_file.md")
    assert p == os.path.join(os.path.realpath(WORKSPACE_ROOT), "lumi_new_notes_file.md")


def test_safe_path_refuses_drive_relative_paths():
    # "C:foo" resolves against the drive's current folder on Windows; never guessed at.
    for path in ("C:foo", "c:notes.md", "C:"):
        with pytest.raises(ToolError, match="relative to the project folder"):
            _safe_path(path)


def test_safe_path_strips_quotes():
    p = _safe_path("'modules/memory.py'")
    assert p.endswith("memory.py")

    p2 = _safe_path('"modules/memory.py"')
    assert p2.endswith("memory.py")


def test_safe_path_accepts_dot_as_root():
    p = _safe_path(".")
    assert os.path.isdir(p)
    assert os.path.abspath(p) == os.path.abspath(WORKSPACE_ROOT)


def test_safe_path_accepts_empty_as_root():
    p = _safe_path("")
    assert os.path.abspath(p) == os.path.abspath(WORKSPACE_ROOT)


def test_safe_path_strips_leading_slashes():
    # A user-supplied path like "/modules/memory.py" should resolve
    # inside the workspace, not at filesystem root.
    p = _safe_path("/modules/memory.py")
    assert p.startswith(os.path.abspath(WORKSPACE_ROOT))

def test_command_refusal_is_known_before_running():
    """The approval card was shown for commands run_command then refused (Linux-only,
    private data): command_refusal answers first."""
    from modules.agent_tools import command_refusal
    assert "too long" in command_refusal("ffmpeg " + "x" * 4000)          # the card must show all of it
    assert command_refusal("find . -name x").startswith("Error: this command is Linux-only")
    assert command_refusal("git status") is None
    assert command_refusal("git status", "run_in_terminal") is None


def test_any_program_or_pipe_runs_but_is_an_open_command():
    from modules.agent_tools import is_open_command, run_command
    assert is_open_command("type .env") and is_open_command("echo (Remove-Item x)") and not is_open_command("echo hi")
    assert not is_open_command("git status") and not is_open_command("python -m pytest tests -q")
    assert all(map(is_open_command, ("ffmpeg -version", "git log | more", "git status; del x", "git status & del x",
                                     "echo hi > a.txt", "echo $(whoami)", "echo `whoami`", "git log\nffmpeg")))
    if os.name == "nt":
        assert run_command("'b','a' | Sort-Object").split() == ["Exit", "code", "0", "a", "b"]
        assert "Tests for the filesystem sandbox" in run_command("type tests/test_agent_tools.py")


def test_open_commands_always_ask_even_in_yolo_or_a_plan(monkeypatch):
    import asyncio
    from types import SimpleNamespace
    from modules import prompter as P
    p = P.Prompter.__new__(P.Prompter)
    p.signals, p.modules = SimpleNamespace(), []
    asked, ran = [], []

    async def gate(*a):
        return None, True                                   # even with a standing rule

    async def confirm(name, args, **k):
        asked.append(args)                                  # the card shows the command itself
        return False
    p._policy_gate, p._confirm = gate, confirm
    p._harness_yolo_active = lambda: True
    p._plan_preapproved = lambda *a: True
    p._snapshot_before_write = lambda *a: None
    monkeypatch.setattr(P, "execute_tool", lambda n, a, s: ran.append(a["command"]) or "ok")
    for cmd in ("ffmpeg -version", "git log | more", "echo hi\rWrite-Output SECOND", "dir env:", "git status"):
        asyncio.run(p._run_tool_checked("run_command", {"command": cmd}))
    assert asked == ["ffmpeg -version", "git log | more", "echo hi\nWrite-Output SECOND", "dir env:"]
    assert ran == ["git status"]


def test_a_card_never_hides_part_of_a_command():
    from modules.agent_tools import command_refusal, is_open_command
    from modules.harness.subagents import command_is_read_only
    assert "too long" in command_refusal('python -c "x=1,' + " " * 4200 + 'print(1)"')
    assert is_open_command("git status (Remove-Item x)", terminal=True) and not is_open_command('git commit -m "a (b)"')
    assert not command_is_read_only("git status\rRemove-Item x") and command_is_read_only("git status\ngit log")


def test_a_missing_file_is_never_swapped_for_another_folders(tmp_path, monkeypatch):
    from modules import agent_tools as at
    monkeypatch.setattr(at, "WORKSPACE_ROOT", str(tmp_path))
    (tmp_path / "web" / "themes" / "arena").mkdir(parents=True)
    (tmp_path / "web" / "themes" / "arena" / "style.css").write_text("arena", encoding="utf-8")
    with pytest.raises(at.ToolError, match="doesn't exist"):
        at.read_file("web/themes/ocean/style.css")
    assert "arena" in at.read_file("arena/style.css") and "arena" in at.read_file("style.css")     # still found by name


def test_keys_and_tokens_are_never_read_or_found(tmp_path, monkeypatch):
    from modules import agent_tools as at
    monkeypatch.setattr(at, "WORKSPACE_ROOT", str(tmp_path))
    for rel in (".env", ".env.bak", "data/vts_lux_token.txt", "sub/.env.local"):
        p = tmp_path / rel
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text("API_KEY=secret", encoding="utf-8")
        with pytest.raises(at.ToolError):
            at.read_file(rel)
    for rel in (".env.example", "tokenizer.py", "docs/token.md"):
        p = tmp_path / rel
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text("API_KEY=your-key", encoding="utf-8")
        assert "your-key" in at.read_file(rel)
    found = at.search_files("API_KEY=")
    assert "your-key" in found and "secret" not in found


def test_private_folders_are_refused_and_a_command_naming_one_asks():
    from modules import agent_tools as at
    for rel in ("data/API/Fish_Audio_Key", "data/memories/sdk_token.txt", "web/../.env"):
        with pytest.raises(at.ToolError):
            at._safe_path(rel)
    assert at.is_open_command("git diff --no-index .env x") and not at.is_open_command("git diff .env.example")


def test_without_powershell_a_mac_or_linux_pc_uses_its_own_shell(monkeypatch):
    import shutil
    from types import SimpleNamespace
    from modules import agent_tools as at
    monkeypatch.setattr(at, "os", SimpleNamespace(name="posix"))
    monkeypatch.setattr(shutil, "which", lambda name: None)
    assert at._powershell("echo hi") == ["sh", "-c", "echo hi"]
