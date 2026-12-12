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
