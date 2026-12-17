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
    """The approval card was shown for commands run_command then refused (metacharacters,
    Linux-only): command_refusal answers first, and web fetches point to web_search."""
    from modules.agent_tools import command_refusal
    r = command_refusal("python -c \"import requests; print(requests.get('https://x.test').text)\" 2>/dev/null || echo no")
    assert r.startswith("Error: shell metacharacters") and "web_search" in r
    assert command_refusal("find . -name x").startswith("Error: this command is Linux-only")
    assert command_refusal("git status") is None
    assert command_refusal("git status", "run_in_terminal") is None
