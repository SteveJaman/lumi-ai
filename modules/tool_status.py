"""
What Lumi is doing with a tool, in a form the Island and the desktop pet can
show: a kind (which icon) and a short label (the words beside it).

    describe("web_search") -> {"tool": "web_search", "kind": "search", "label": "Searching the web"}

Only the tool's name goes in; its arguments never do, so nothing she was asked
to look up, open or write ends up on screen or on the socket.
"""

from __future__ import annotations

import re

# (kind, label, pattern over the tool name). First match wins, so the
# specific ones come before the broad ones.
_RULES = (
    ("search", "Searching the web", r"^(web_search|research_product|find_local_deals)$"),
    ("browser", "Reading a page", r"^(browse_url|browser_\w+)$"),
    ("music", "Playing music", r"^(media_\w+|spotify\w*|sing_song)$"),
    ("music", "Making music", r"^music_\w+$"),
    ("memory", "Remembering", r"^(recall_memory|\w*memory\w*)$"),
    ("library", "Checking her library", r"^(search_library\w*)$"),
    ("file", "Looking through files", r"^(read_file|list_dir|search_files)$"),
    ("file", "Writing a file", r"^write_file$"),
    ("terminal", "Running a command", r"^(run_command|run_in_terminal)$"),
    ("code", "Handing off to Claude Code", r"^(claude_code\w*|delegate_to_claude\w*)$"),
    ("calendar", "Checking the calendar", r"^(calendar_\w+|\w*_event|find_free_time|summarize_meeting)$"),
    ("mail", "Going through mail", r"^(triage_inbox|\w*email\w*|\w*_reply|extract_action_items)$"),
    ("math", "Doing the math", r"^calculate$"),
    ("screen", "Looking at the screen", r"^(capture_screen\w*|read_window_text|get_active_window_info|focus_window|click_button)$"),
    ("timer", "Setting a timer", r"^timer_\w+$"),
    ("task", "Updating her tasks", r"^(task_\w+|workflow_run|spawn_subagent)$"),
    ("game", "Playing a game", r"^(sdk__\w+|dispatch_game_command|look_at_minecraft|restart_crashed_game|\w*minecraft\w*)$"),
    ("avatar", "Changing her look", r"^(vtube_\w+|vts_\w+)$"),
    ("jobs", "Working on job hunting", r"^(find_jobs|job_applications|\w*job_application\w*|make_application_kit)$"),
    ("sports", "Checking scores", r"^sports_\w+$"),
)
_COMPILED = tuple((kind, label, re.compile(pat)) for kind, label, pat in _RULES)

DEFAULT = ("tool", "Using a tool")
KINDS = frozenset(k for k, _, _ in _RULES) | {DEFAULT[0]}


def describe(name: str) -> dict:
    """The kind and label for tool `name` (a wrench and "Using a tool" if unknown)."""
    name = str(name or "").strip()
    for kind, label, rx in _COMPILED:
        if rx.match(name):
            return {"tool": name, "kind": kind, "label": label}
    return {"tool": name, "kind": DEFAULT[0], "label": DEFAULT[1]}
