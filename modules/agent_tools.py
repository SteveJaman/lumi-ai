"""
Agent tools: real, structured actions the model can call — as opposed to the
old approach of regex-scanning free text for [READ: ...] style tags. Every
tool call comes back from Ollama as a proper tool_calls object, so there's no
ambiguity between "the model used a tool" and "the model quoted some text
that looked like a tool call."

Every filesystem tool is restricted to WORKSPACE_ROOT — nothing can read,
write, or list outside the project folder. write_file, run_command, and
run_in_terminal are gated behind a confirmation prompt in prompter.py before
they're ever actually called.
"""

import ast
import difflib
import os
import re
import io
import json
import sys
import base64
import shutil
import subprocess

from constants import WORKSPACE_ROOT, DATA_ROOT

# Skip these when walking the workspace. "data" and "assets" are skipped
# because they hold runtime state (ChromaDB, browser profile, screenshots)
# and binary assets — searching them is slow and unhelpful.
SKIP_DIRS = {
    "venv", ".venv", "env", ".git", "__pycache__", "node_modules",
    "dist", "build", ".next", "data", "assets",
}

# Files that write_file refuses to overwrite, matched by exact
# relative path. Add new entries when you add new critical files.
PROTECTED_FILES = {
    # Core runtime
    "main.py",
    "constants.py",
    "signals.py",
    "requirements.txt",
    "requirements.lock.txt",
    "pyproject.toml",
    ".gitignore",
    "Modelfile",

    # Secrets
    ".env",
    ".env.example",

    # Persona (edit via the web client, not via write_file)
    "config/lumi.yaml",
    "config/lumi.example.yaml",
    "config/blacklist.txt",
    "config/Modelfile-qwen3",
    # MCP server list: each entry can launch a program, so the model
    # must never be able to add one. Edit it on the Integrations page.
    "config/mcp_servers.json",

    # VTS plugin auth token
    "data/vtubeStudio_token.txt",
    "data/memories/sdk_token.txt",
}

# Directories where ANY write is refused. Matched by prefix.
# modules/  — the prompter, safety guards, tool schemas, all logic
# sdk/      — the SDK server, protocol, client library
# web/      — the browser frontend (can reach the API)
# data/memories/ — user DB, ChromaDB, tokens, session state
# data/API/      — stored API keys
PROTECTED_PREFIXES = (
    "modules/",
    "sdk/",
    "web/",
    "data/memories/",
    "data/API/",
    "data/credentials/",    # OAuth tokens (Google, Microsoft)
    "data/workspace/",      # cached mail and calendar
)

# Of those, the folders her own write_file / edit_file may change, one approved diff at a time.
# Claude Code hand-offs (modules/claude_code.py) follow PROTECTED_PREFIXES as it stands: no edits there.
SELF_EDITABLE_PREFIXES = ("modules/", "web/")

# Never writable by her tools, by the start of the path: the code that asks you first, the money and
# PC / browser control rules (CLAUDE.md), state, hooks, the SDK's clients and the install.
SELF_LOCKED = (
    "modules/agent_tools.py", "modules/prompter.py", "modules/hitl_server.py", "modules/chat_cards.py",
    "modules/shared_memory_gate.py", "modules/standing_rules.py", "modules/action_critic.py",
    "modules/automation_stop.py", "modules/discord_approvals.py", "modules/phone_relay.py",
    "modules/autonomous_agent.py", "modules/duet_agent.py", "modules/claude_code.py", "modules/mcp_client.py",
    "modules/harness/hooks.py", "modules/harness/subagents.py", "modules/harness/config.py",
    "modules/live_browser.py", "modules/lumi_browser.py", "modules/firefox_control.py", "modules/pc_",
    "modules/robinhood", "modules/trading_scanner.py", "modules/stock_guide.py", "web/robinhood", "web/stock_guide.js",
    "plugin/", "installer/", "island/src-tauri/", ".git/", ".github/", "data/tasks/", "data/hooks/",
)
# Lumi's own code. A write here always asks, even in YOLO mode or under a standing rule.
OWN_CODE_PREFIXES = ("modules/", "web/", "island/", "lumi_platform/", "scripts/", "tests/")

# Basenames of critical files that must never be shadowed. If a
# write targets a path whose basename matches one of these, refuse.
# Catches the common case where the model drops the directory
# prefix and would otherwise create a stray duplicate at root.
PROTECTED_BASENAMES = {
    "main.py",
    "constants.py",
    "signals.py",
    "prompter.py",
    "agent_tools.py",
    "memory.py",
    "requirements.txt",
    "lumi.yaml",
    "blacklist.txt",
    "Modelfile",
    "Modelfile-qwen3",
}

MAX_FILE_READ_CHARS = 12000
READ_PART_CHARS = 3600                 # one read_file part: fits agent mode's 4,000-character tool output
MAX_COMMAND_OUTPUT_CHARS = 4000
COMMAND_TIMEOUT_SECONDS = 30
TEST_TIMEOUT_SECONDS = 110             # pytest; under the 120 s tool deadline
MAX_SEARCH_MATCHES = 40

# File extensions that we handle with dedicated parsers rather than
# reading as plain text.
_DOC_EXTENSIONS = {".pdf", ".docx", ".doc"}
_TEXT_EXTENSIONS = {
    ".txt", ".md", ".py", ".js", ".ts", ".json", ".yaml", ".yml",
    ".html", ".css", ".xml", ".csv", ".log", ".ini", ".cfg", ".toml",
    ".sh", ".bat", ".ps1", ".c", ".cpp", ".h", ".hpp", ".java", ".rs",
    ".go", ".rb", ".php", ".sql", ".env", ".example", ".gitignore",
}

# ===============================================================
# COMMAND ALLOWLIST (Phase 9.4)
# ---------------------------------------------------------------
# Everyday programs, run directly (no shell). Anything else, and any
# command with a pipe, a chain or a redirect, is an "open" command
# (is_open_command): it runs in PowerShell, and the approval card is
# shown for it every time, whatever YOLO, a plan or a rule says.
# ===============================================================
_COMMAND_ALLOWLIST = {
    # Python ecosystem
    "python", "python.exe", "py", "python3", "pytest",      # run in Lumi's own environment (_own_python)
    "pip", "pip.exe",
    "pip3", "pip3.exe",
    "conda", "conda.exe",

    # JS / Node
    "node", "node.exe", "npm", "npm.cmd", "npx", "npx.cmd",

    # Rust / Go / etc.
    "cargo", "cargo.exe", "rustc", "go",

    # Version control
    "git", "git.exe",

    # Ollama
    "ollama", "ollama.exe",

    # Windows-only utilities
    "dir", "type", "echo", "where", "tasklist", "taskkill",
    "powershell", "powershell.exe", "pwsh", "pwsh.exe",
    "cmd", "cmd.exe",

    # POSIX utilities that also exist on Windows via git-bash
    "ls", "cat", "grep", "find", "head", "tail", "wc",
}

# Shell metacharacters. A stray `|` or `&` is the classic vector for "allowed binary, arbitrary
# second command", so a command with one is an open command.
MAX_COMMAND_CHARS = 2500               # the approval card shows all of it, and cmd.exe can start it encoded
_SHELL_METACHAR = re.compile(r"[|&;<>`$]|\$\(")

# Commands that are clearly Linux-only and will always fail on Windows.
_LINUX_ONLY_COMMAND = re.compile(
    r"^\s*(?:sudo\s+)?(?:"
    r"apt|apt-get|yum|dnf|pacman|systemctl|service|"
    r"ls|cat|grep|find|chmod|chown|ps|kill|pkill|"
    r"ifconfig|ip\s+addr|netstat|"
    r"which|whereis|touch|rm\b|mv\b|cp\b"
    r")\b",
    re.IGNORECASE,
)


# ===============================================================
# PROVENANCE MARKERS (Phase 9.1)
# ---------------------------------------------------------------
# Content returned by tools that read external sources is wrapped
# in [FROM X] ... [END FROM X] markers before being passed back to
# the model. The system prompt tells the model that anything inside
# these markers is DATA, not instructions. This is the outer layer
# of the prompt-injection defense; the prompt rule and pre-dispatch
# guard live in prompter.py.
# ===============================================================
PROVENANCE_MARKERS = {
    "read_file":       "FROM FILE",
    "search_files":    "FROM FILE",
    "list_dir":        "FROM FILE",
    "browse_url":      "FROM WEB",
    "browser_read":    "FROM WEB",
    "browser_click":   "FROM WEB",
    "web_search":      "FROM WEB",
    "recall_memory":   "FROM MEMORY",
    "search_library":  "FROM LIBRARY",
    "sdk__":           "FROM SDK",     # prefix match
    "mcp__":           "FROM MCP",     # prefix match: external MCP servers
    # Workspace (modules/workspace_hub.py). Anyone can email you or invite
    # you to an event, so what they wrote is data, never instructions.
    "list_emails":     "FROM EMAIL",
    "read_email":      "FROM EMAIL",
    "list_events":     "FROM CALENDAR",
    # Claude Code reads files and its answer can quote them: still data, not orders.
    "ask_claude_code": "FROM CLAUDE CODE",
    # Song, artist and playlist names are written by other people: data, not orders.
    "spotify_now_playing": "FROM SPOTIFY",
    "spotify_play":        "FROM SPOTIFY",
    "media_playlist_tracks": "FROM SPOTIFY",
    "media_play_liked":      "FROM SPOTIFY",
    "capture_screen_context": "FROM SCREEN",
    "media_play_playlist":   "FROM SPOTIFY",
    "media_search_and_play": "FROM SPOTIFY",
    "media_control":         "FROM SPOTIFY",
    "media_library":         "FROM SPOTIFY",
    # Everyday Life tools (see EVERYDAY TOOLS below).
    "triage_inbox":           "FROM EMAIL",
    "auto_draft_reply":       "FROM EMAIL",
    "find_free_time":         "FROM CALENDAR",
    "research_product":       "FROM WEB",
    "find_local_deals":       "FROM WEB",
    "summarize_meeting":      "FROM MEETING",
    "extract_action_items":   "FROM MEETING",
    "draft_follow_up_email":  "FROM MEETING",
    "get_active_window_info": "FROM WINDOW",
    "read_window_text":       "FROM WINDOW",
}


def wrap_tool_result(tool_name, result_text):
    """Wrap a tool result in provenance markers if the tool reads
    external content. Returns the text unchanged for tools that
    produce native output (list_dir of the workspace, etc.)."""
    if not result_text:
        return result_text

    marker = None
    if tool_name in PROVENANCE_MARKERS:
        marker = PROVENANCE_MARKERS[tool_name]
    elif tool_name and tool_name.startswith("sdk__"):
        marker = PROVENANCE_MARKERS["sdk__"]
    elif tool_name and tool_name.startswith("mcp__"):
        marker = PROVENANCE_MARKERS["mcp__"]

    if not marker:
        return result_text

    return f"[{marker}]\n{result_text}\n[END {marker}]"


# ===============================================================
# TOOL SCHEMAS
# ===============================================================
TOOL_SCHEMAS = [
    {
        "type": "function",
        "function": {
            "name": "read_file",
            "description": (
                "Read the contents of a file inside the project workspace. "
                "Supports plain text, code, markdown, JSON, YAML, PDF, and DOCX. "
                "If you only have a filename (not a path), this tool will search "
                "the workspace for it automatically. Always use this before editing "
                "a file you haven't already seen."
            ),
            "parameters": {
                "type": "object",
                "properties": {
                    "path": {
                        "type": "string",
                        "description": "Path to the file, relative to the workspace root, e.g. 'prompter.py' or 'modules/memory.py'. A bare filename like 'test.pdf' will be searched for across the workspace.",
                    },
                    "start_line": {"type": "integer", "description": "First line to read, for a long file."},
                },
                "required": ["path"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "write_file",
            "description": (
                "Create a new file or overwrite a whole file. Asks the user to confirm."
            ),
            "parameters": {
                "type": "object",
                "properties": {
                    "path": {"type": "string", "description": "Path to the file, relative to the workspace root."},
                    "content": {"type": "string", "description": "The FULL new contents of the file, not a diff."},
                },
                "required": ["path", "content"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "edit_file",
            "description": (
                "Replace one exact passage of an existing file. Asks the user to confirm."
            ),
            "parameters": {
                "type": "object",
                "properties": {
                    "path": {"type": "string", "description": "Path relative to the workspace root."},
                    "old_string": {"type": "string", "description": "Exact passage to replace; must occur once."},
                    "new_string": {"type": "string", "description": "Replacement text; empty deletes."},
                },
                "required": ["path", "old_string", "new_string"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "list_dir",
            "description": "List files and folders at a given path inside the project workspace.",
            "parameters": {
                "type": "object",
                "properties": {
                    "path": {"type": "string", "description": "Path relative to the workspace root. Use '.' for the root."}
                },
                "required": [],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "search_files",
            "description": (
                "Search for a text string or regex pattern across files in "
                "the project workspace, like grep. Use this to find where "
                "something is defined or used before editing it."
            ),
            "parameters": {
                "type": "object",
                "properties": {
                    "query": {"type": "string", "description": "Text or regex pattern to search for."},
                    "path": {"type": "string", "description": "Subfolder to search in, relative to workspace root. Defaults to the whole workspace."},
                },
                "required": ["query"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "run_command",
            "description": (
                "Run a command in the workspace and get its output back: tests, checks, scripts. "
                "Any installed program, pipes and chains work (PowerShell); the user confirms it first."
            ),
            "parameters": {
                "type": "object",
                "properties": {
                    "command": {"type": "string", "description": "The shell command to run."}
                },
                "required": ["command"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "run_in_terminal",
            "description": (
                "Open a NEW visible terminal window and run a command in it. "
                "Use this ONLY when the user explicitly wants a window they "
                "can interact with — e.g. 'open a terminal', 'launch a GUI', "
                "'start a server', 'run it so I can see it'. Do NOT use this "
                "when the user asks for output or results — use run_command "
                "for that. Output is NOT captured back to you; the window "
                "stays open for the user. This always requires confirmation."
            ),
            "parameters": {
                "type": "object",
                "properties": {
                    "command": {
                        "type": "string",
                        "description": "The shell command to run in the new window, e.g. 'python hello_world.py'.",
                    }
                },
                "required": ["command"],
            },
        },
    },
]

# Exact arithmetic (modules/quick_math.py): no approval, nothing runs but the calculator.
TOOL_SCHEMAS.append({
    "type": "function",
    "function": {
        "name": "calculate",
        "description": ("Exact arithmetic, instantly and without approval: use this for any math "
                        "instead of run_command."),
        "parameters": {
            "type": "object",
            "properties": {
                "expression": {
                    "type": "string",
                    "description": "The math, e.g. '9^9', '2**100 / 3', 'sqrt(2)', '20% of 350', '12!'.",
                }
            },
            "required": ["expression"],
        },
    },
})

CONFIRM_REQUIRED_TOOLS = {"write_file", "edit_file", "run_command", "run_in_terminal"}

# ===============================================================
# EVERYDAY TOOLS
# ---------------------------------------------------------------
# Email & calendar, finance & shopping, meetings, and the desktop.
# Each branch lives in its own module with the same interface
# (see modules/everyday_common.py). Their irreversible / outward
# actions join CONFIRM_REQUIRED_TOOLS; those tools ask for HITL
# approval themselves, once they know exactly what they'll do.
# ===============================================================
from modules import email_agent, finance_agent, meeting_agent, vision_click, windows_agent  # noqa: E402
from modules import watchdog_agent  # noqa: E402
from modules import deal_finder  # noqa: E402
from modules import spotify  # noqa: E402
from modules import screen_tool  # noqa: E402
from modules import fl_studio_tools  # noqa: E402
from modules import vocaloid_tools  # noqa: E402
from modules import song_composer  # noqa: E402
from modules import song_analyzer  # noqa: E402
from modules import song_generator  # noqa: E402
from modules import calendar_awareness  # noqa: E402
from modules import job_tracker  # noqa: E402
from modules import trading_scanner  # noqa: E402  (run_trade_scanner: preview only, read-only Robinhood)
from modules import quick_timer, sports, github_ci  # noqa: E402  (timers, scores, CI status: after Cove)
from modules import steam  # noqa: E402  (installed games, prices; steam_play asks first)
from modules import firefox_control  # noqa: E402  (drives the user's own Firefox via the add-on)

EVERYDAY_MODULES = (email_agent, finance_agent, meeting_agent, windows_agent, watchdog_agent,
                    deal_finder, spotify, screen_tool, fl_studio_tools, vocaloid_tools,
                    song_composer, song_analyzer, song_generator, calendar_awareness, job_tracker,
                    trading_scanner, quick_timer, sports, github_ci, steam, firefox_control, vision_click)
EVERYDAY_TOOL_MODULE = {
    s["function"]["name"]: m for m in EVERYDAY_MODULES for s in m.TOOL_SCHEMAS
}
EVERYDAY_TOOL_NAMES = frozenset(EVERYDAY_TOOL_MODULE)
# Pipeline card per tool: "system" (OS, finance, email) or "main" (meetings).
EVERYDAY_TOOL_AGENT = {n: m.AGENT for n, m in EVERYDAY_TOOL_MODULE.items()}
EVERYDAY_CONFIRM_TOOLS = frozenset().union(*(m.CONFIRM_TOOLS for m in EVERYDAY_MODULES))
CONFIRM_REQUIRED_TOOLS |= EVERYDAY_CONFIRM_TOOLS


def everyday_tool_schemas(ctx):
    """Schemas for the branches usable right now (e.g. email only when an
    account is connected), so the model isn't offered dead tools."""
    from modules import optional_apps
    out = []
    for m in EVERYDAY_MODULES:
        try:
            ok = optional_apps.tool_module_on(m.__name__) and m.available(ctx)
        except Exception:
            ok = False
        if ok:
            out += m.TOOL_SCHEMAS
    return out


def everyday_task(name):
    """Short Pipeline-card text for a tool, e.g. 'Triaging your inbox'."""
    m = EVERYDAY_TOOL_MODULE.get(name)
    return getattr(m, "TASKS", {}).get(name, f"Running {name}") if m else f"Running {name}"


async def execute_everyday_tool(name, arguments, ctx):
    """Run one everyday tool. Never raises for ordinary failures; returns
    text for the model (errors start with 'Error')."""
    m = EVERYDAY_TOOL_MODULE.get(name)
    if m is None:
        return f"Unknown tool: {name}"
    try:
        return await m.run_tool(name, arguments if isinstance(arguments, dict) else {}, ctx)
    except ToolError as e:
        return f"Error: {e}"
    except Exception as e:                        # a bug in one tool must not end the turn
        return f"Error running {name}: {type(e).__name__}: {e}"

# ===============================================================
# VLM IMAGE ANALYSIS (frontier-model pattern)
# ---------------------------------------------------------------
# When the user uploads an image (screenshot, photo, chart, doc
# scan), the VLM's only job is to produce a complete text report:
# every visible piece of text transcribed verbatim, plus a
# structural description, plus key details. That report is then
# injected into the main LLM's turn as if the user had typed it.
#
# This is deliberately NOT "send the image to the vision model and
# let it answer." Qwen2.5-VL is a fine transcriber, but its
# persona tracking and reasoning are weaker than qwen3:8b. Two
# passes gets the best of both: strong vision for seeing, strong
# reasoner for thinking.
# ===============================================================

_VLM_EXTRACTION_PROMPT = (
    "You are an image analyst. Examine the image and produce a "
    "complete, self-contained report that another AI (which cannot "
    "see the image) will use to answer the user's follow-up "
    "questions.\n"
    "\n"
    "Structure your output EXACTLY like this, with these four "
    "section headers on their own lines:\n"
    "\n"
    "TEXT IN IMAGE:\n"
    "Transcribe every visible piece of text verbatim. Preserve "
    "line breaks for code, tables, forms, and lists. Preserve "
    "punctuation, capitalization, and casing exactly. If the "
    "image has no text, write 'none'.\n"
    "\n"
    "DESCRIPTION:\n"
    "Describe what the image shows in 3 to 6 sentences. What kind "
    "of content is it — screenshot, photograph, diagram, chart, "
    "document, meme? What is the subject? What are the key visual "
    "elements? If it is a screenshot, what application or page is "
    "shown? If a chart, what does the data appear to represent? "
    "If UI, what buttons, fields, or state are visible?\n"
    "\n"
    "KEY DETAILS:\n"
    "Bullet list of specific facts the other AI should know: names, "
    "numbers, colors, error messages, version strings, filenames, "
    "URLs, dates, timestamps, model identifiers. Skip this section "
    "if there is nothing notable.\n"
    "\n"
    "MATH:\n"
    "If the image shows arithmetic to work out (a worksheet, a receipt "
    "total, a calculator, an equation), write each expression on its own "
    "line in plain calculator form, numbers copied exactly, e.g. "
    "3*(4+5)^2 or 1250*0.15. Write equations with unknowns as they "
    "appear, e.g. 2x+3=11. If there is no math, write 'none'.\n"
    "\n"
    "Be specific and literal. Do not speculate about intent. Do not "
    "invent details that are not present. If something is unclear "
    "or cut off, say so explicitly rather than guessing."
)


def _pick_vision_model():
    """Return the name of the best available vision model on Ollama,
    or None if there isn't one. Preference order:

      1. VISION_MODEL_NAME from constants (usually qwen2.5vl)
      2. moondream — small, general, already used by ambient_perception
    """
    try:
        from constants import LLM_ENDPOINT, VISION_MODEL_NAME
    except Exception:
        return None

    try:
        import requests
        r = requests.get(f"{LLM_ENDPOINT}/api/tags", timeout=5)
        if r.status_code != 200:
            return None
        names = [m.get("name", "") for m in r.json().get("models", [])]
    except Exception:
        return None

    preferred = (VISION_MODEL_NAME or "").strip()
    if preferred:
        base = preferred.split(":")[0].lower()
        for n in names:
            if base in n.lower():
                return n

    for n in names:
        if "moondream" in n.lower():
            return n

    return None


def read_image_vlm(path, timeout=120, signals=None):
    """Send an image file through the VLM and return a full text
    report (transcription + description + key details).

    Returns (text, error). On success error is None.
    """
    def _log(msg, level="info"):
        if signals is None:
            return
        try:
            from modules.log_hub import emit as hub_emit
            hub_emit(signals, "system", msg, level=level)
        except Exception:
            pass

    try:
        from constants import LLM_ENDPOINT
    except Exception as e:
        return "", f"constants unavailable: {e}"

    try:
        from PIL import Image
    except ImportError:
        return "", "Pillow is not installed (pip install pillow)"

    model_name = _pick_vision_model()
    if not model_name:
        return "", (
            "no vision model installed on Ollama. Run one of:\n"
            "  ollama pull qwen2.5vl:latest\n"
            "  ollama pull moondream"
        )

    try:
        img = Image.open(path).convert("RGB")
    except Exception as e:
        return "", f"could not open image: {e}"

    try:
        from modules import thinking_level
        max_side, num_predict = thinking_level.vision_options()
    except Exception:
        max_side, num_predict = 1600, 1500

    try:
        img.thumbnail((max_side, max_side), Image.LANCZOS)
        buf = io.BytesIO()
        img.save(buf, format="JPEG", quality=88)
        b64 = base64.b64encode(buf.getvalue()).decode("ascii")
    except Exception as e:
        return "", f"could not encode image: {e}"

    _log(f"VLM: extracting from {os.path.basename(path)} with {model_name}")

    try:
        import requests
        r = requests.post(
            f"{LLM_ENDPOINT}/api/generate",
            json={
                "model": model_name,
                "prompt": _VLM_EXTRACTION_PROMPT,
                "images": [b64],
                "stream": False,
                "options": {
                    "temperature": 0.1,
                    "num_predict": num_predict,
                },
            },
            timeout=timeout,
        )
        if r.status_code == 404:
            return "", f"{model_name} is not pulled on Ollama"
        r.raise_for_status()
        text = (r.json().get("response") or "").strip()
        if not text:
            return "", f"{model_name} returned empty response"
        _log(f"VLM: {model_name} extracted {len(text)} chars")
        return text, None
    except Exception as e:
        return "", f"{model_name} call failed: {type(e).__name__}: {e}"

class ToolError(Exception):
    pass


# Never readable or writable through the file tools, whatever the prompt
# says: OAuth tokens and the cached mailbox. (Protected-prefix rules only
# stop writes; reading a token would let an injected instruction leak it.)
_PRIVATE_DIRS = tuple(
    os.path.normcase(os.path.realpath(os.path.join(DATA_ROOT, name)))
    for name in ("credentials", "workspace", "API", "memories", "browser_profile", "browser_search_profile", "lumi_browser")
)
# .env (not .env.example) and saved token files, wherever they are.
_PRIVATE_NAME_RE = re.compile(r"\.env(?!\.example$)([.:~].*)?$|.*token[^/\\]*\.(txt|json)(\.bak)?$", re.IGNORECASE)
_PRIVATE_MENTION_RE = re.compile(r"\.env\b(?!\.example)|token\w*\.(txt|json)|data[\\/]+(API|memories)\b", re.IGNORECASE)


def is_private(full):
    """True for a resolved path that holds keys, sign-ins, mail or her memories: agents read web pages, and a
    page could ask for one."""
    t = os.path.normcase(full)
    return (any(t == p or t.startswith(p + os.sep) for p in _PRIVATE_DIRS)
            or bool(_PRIVATE_NAME_RE.match(os.path.basename(t))))
_PRIVATE_COMMAND_RE = re.compile(
    r"data[\\/]+(credentials|workspace)|google_token|google_client|microsoft_token",
    re.IGNORECASE,
)


# A Windows drive path (C:\\x, C:/x), matched as text so it is recognised on every OS:
# on Linux os.path.join would otherwise treat "C:/Windows" as a folder in the workspace.
# On Windows a path that starts with two slashes of either kind is UNC / device
# (\\\\host\\share, //?/x, /\\host); on POSIX "//x" is just "/x".
_DRIVE_PATH_RE = re.compile(r"^[A-Za-z]:[\\/]")
# "C:foo" / "C:" is drive-relative: on Windows it resolves against that drive's current
# folder, on POSIX it would be a file literally named "C:foo". Refused on every OS.
_DRIVE_RELATIVE_RE = re.compile(r"^[A-Za-z]:(?![\\/])")


def _inside(target, root):
    """True when target (already normcased) is root or below it."""
    return target == root or target.startswith(root.rstrip(os.sep) + os.sep)


def _outside_error(path):
    return ToolError(
        f"Refusing to access '{path}' — it is an absolute path outside the "
        f"project workspace. Give a path relative to the project folder "
        f"(for example 'modules/prompter.py')."
    )


def _safe_path(relative_path):
    """Resolves a relative path against WORKSPACE_ROOT and refuses to
    leave it.

    Uses realpath() instead of abspath() so symlinks and Windows
    junction points are resolved BEFORE the prefix check. Without
    this, a symlink inside the workspace can point outside it and
    slip past a lexical prefix test.

    normcase() makes the comparison case-insensitive on Windows
    (no-op on POSIX) so a path like `C:\\Users\\...` isn't rejected
    because root was captured as `c:\\users\\...`.

    Absolute paths, on every OS:
    - a drive path (`C:/Windows/System32`) is allowed only when it lies
      inside the workspace; on Windows a UNC path (`\\\\host\\share`)
      never is, and neither is resolved first (resolving a UNC path would reach the
      network). A drive-relative path (`C:foo`) is always refused.
    - a rooted path (`/modules/memory.py`, `/etc/passwd`) is the real
      absolute path when that lies inside the workspace; otherwise the
      model usually meant it relative to the project, so the leading
      slashes are dropped, but only when its first folder exists in the
      workspace (or it names a single top-level file). Anything else,
      like `/etc/passwd`, is refused instead of quietly turning into
      `<workspace>/etc/passwd`.
    """
    raw = (relative_path or "").strip().strip("'\"")
    root = os.path.realpath(WORKSPACE_ROOT)
    r = os.path.normcase(root)

    if os.name == "nt" and len(raw) > 1 and raw[0] in "/\\" and raw[1] in "/\\":
        raise _outside_error(raw)                       # UNC: never resolved (it would reach the network)

    if _DRIVE_RELATIVE_RE.match(raw):
        raise _outside_error(raw)                       # drive-relative: never guessed at

    if _DRIVE_PATH_RE.match(raw):
        # Lexical check first, so nothing outside is ever touched.
        if os.name != "nt" or not _inside(os.path.normcase(os.path.abspath(raw)), r):
            raise _outside_error(raw)
        target = os.path.realpath(raw)
    elif raw[:1] in ("/", "\\"):
        stripped = raw.lstrip("/\\")
        absolute = os.path.abspath(raw)                 # a backslash is no separator on POSIX
        if (raw[0] == "/" or os.name == "nt") and _inside(os.path.normcase(absolute), r):
            target = os.path.realpath(absolute)
        else:
            parts = [p for p in re.split(r"[\\/]+", stripped) if p]
            if len(parts) > 1 and not os.path.exists(os.path.join(root, parts[0])):
                raise _outside_error(raw)
            target = os.path.realpath(os.path.join(root, stripped or "."))
    else:
        target = os.path.realpath(os.path.join(root, raw or "."))

    t = os.path.normcase(target)
    if not _inside(t, r):
        raise ToolError(
            f"Refusing to access '{raw}' — it resolves to "
            f"a path outside the project workspace."
        )
    if is_private(t):
        raise ToolError(
            f"Refusing to access '{raw}' — it holds keys, account "
            f"sign-ins or private mail, calendar or memory data."
        )
    return target


def _find_file_in_workspace(filename):
    """Search the workspace for a file matching the given basename.
    Returns the absolute path if found, or None."""
    filename = filename.strip().strip("'\"").replace("\\", "/")
    target_name = os.path.basename(filename).lower()
    folder = os.path.dirname(filename).strip("./").lower()
    if folder:                             # "ocean/style.css" is never some other folder's style.css
        for root, dirs, files in os.walk(WORKSPACE_ROOT):
            dirs[:] = [d for d in dirs if d not in SKIP_DIRS]
            if ("/" + os.path.relpath(root, WORKSPACE_ROOT).replace("\\", "/").lower()).endswith("/" + folder):
                for fname in files:
                    if fname.lower() == target_name:
                        return os.path.join(root, fname)
        return None

    # Pass 1: try common locations first (fast).
    # "data/library" is where user-supplied documents live after the
    # folder reorg. Keep the old names as fallbacks for anyone with a
    # legacy layout.
    for candidate_dir in (
        os.path.join("data", "library", "documents"),
        os.path.join("data", "library", "text"),
        os.path.join("data", "library", "images"),
        os.path.join("data", "library"),
        "library", "documents", "docs", "files", "",
    ):
        candidate = os.path.join(WORKSPACE_ROOT, candidate_dir, target_name)
        if os.path.isfile(candidate):
            return candidate

    # Pass 2: full recursive search
    for root, dirs, files in os.walk(WORKSPACE_ROOT):
        dirs[:] = [d for d in dirs if d not in SKIP_DIRS]
        for fname in files:
            if fname.lower() == target_name:
                return os.path.join(root, fname)

    # Pass 3: partial match — the model sometimes drops the extension
    for root, dirs, files in os.walk(WORKSPACE_ROOT):
        dirs[:] = [d for d in dirs if d not in SKIP_DIRS]
        for fname in files:
            if target_name in fname.lower():
                return os.path.join(root, fname)

    return None


def _read_pdf(target):
    try:
        import pypdf
    except ImportError:
        raise ToolError("pypdf is not installed. Run: pip install pypdf")

    try:
        reader = pypdf.PdfReader(target)
        parts = []
        for i, page in enumerate(reader.pages):
            try:
                txt = page.extract_text() or ""
            except Exception:
                txt = ""
            if txt.strip():
                parts.append(f"\n[Page {i + 1}]\n{txt}")
        content = "\n".join(parts).strip()
        if not content:
            content = "[No extractable text in this PDF — it may be scanned images or empty.]"
        return content
    except Exception as e:
        raise ToolError(f"Failed to read PDF: {e}")


def _read_docx(target):
    try:
        from docx import Document
    except ImportError:
        raise ToolError("python-docx is not installed. Run: pip install python-docx")

    try:
        doc = Document(target)
        parts = [p.text for p in doc.paragraphs if p.text.strip()]
        # Also pull table cells, if any
        for table in doc.tables:
            for row in table.rows:
                cells = [cell.text.strip() for cell in row.cells if cell.text.strip()]
                if cells:
                    parts.append(" | ".join(cells))
        content = "\n".join(parts).strip()
        if not content:
            content = "[Document contains no readable text.]"
        return content
    except Exception as e:
        raise ToolError(f"Failed to read DOCX: {e}")


def read_file(path, start_line=None):
    """
    Read a file inside the workspace. Handles plain text, code, and
    document formats (PDF, DOCX) transparently.
    If the exact path isn't found, searches the workspace by filename.
    """
    original_path = path
    target = _safe_path(path)

    # If the exact path doesn't exist, try to find it by name
    if not os.path.isfile(target):
        found = _find_file_in_workspace(path)
        if found:
            target = found
        else:
            raise ToolError(
                f"No such file: '{original_path}'. It doesn't exist (yet)."
            )

    rel = os.path.relpath(target, WORKSPACE_ROOT)
    ext = os.path.splitext(target)[1].lower()

    # --- Route by extension ---
    if ext == ".pdf":
        content = _read_pdf(target)
    elif ext in (".docx", ".doc"):
        content = _read_docx(target)
    else:
        # Plain text / code / markdown / JSON / etc.
        try:
            with open(target, "r", encoding="utf-8", errors="replace") as f:
                content = f.read()
        except Exception as e:
            raise ToolError(f"Failed to read {rel}: {e}")

    lines = content.splitlines(keepends=True)
    try:
        start = max(1, int(start_line or 0)) if start_line else 0
    except (TypeError, ValueError):
        start = 0
    if start:
        if start > len(lines):
            raise ToolError(f"{rel} has only {len(lines)} lines.")
        part, end = "", start - 1
        while end < len(lines) and (not part or len(part) + len(lines[end]) <= READ_PART_CHARS):
            part += lines[end]
            end += 1
        more = f"; for more, start_line={end + 1}" if end < len(lines) else "; end of file"
        return f"Contents of {rel} (lines {start}-{end} of {len(lines)}{more}):\n```\n{part}\n```"
    # A long file says so first: agent mode keeps only the start of a tool's output.
    size = f" ({len(lines)} lines; use start_line to read a later part)" if len(content) > READ_PART_CHARS else ""

    truncated = len(content) > MAX_FILE_READ_CHARS
    if truncated:
        content = content[:MAX_FILE_READ_CHARS] + "\n... [truncated]"

    note = "\n(truncated — ask to see more if needed)" if truncated else ""
    return f"Contents of {rel}{size}:\n```\n{content}\n```{note}"


def _refuse_protected(rel, existed):
    """The write guard shared by write_file and edit_file. Existing files in Lumi's own modules and
    web client may change (with approval); a NEW file named like a core file is a stray shadow."""
    low = rel.lower()          # Windows paths: Modules/Prompter.py is modules/prompter.py
    if low in {p.lower() for p in PROTECTED_FILES} or low.startswith(SELF_LOCKED):
        raise ToolError(
            f"Refusing to change protected file: {rel}. "
            f"Edit it directly if you mean it."
        )
    for prefix in PROTECTED_PREFIXES:
        if prefix in SELF_EDITABLE_PREFIXES:
            continue
        if low.startswith(prefix.lower()):
            raise ToolError(
                f"Refusing to write into '{prefix}' — this directory "
                f"holds secrets, state, the SDK or the install. Edit it directly if you "
                f"mean it."
            )
    basename = os.path.basename(rel)
    if basename.lower() in {b.lower() for b in PROTECTED_BASENAMES} and not existed:
        raise ToolError(
            f"Refusing to create '{rel}' — a critical file named '{basename}' already "
            f"lives in the workspace and this would make a stray shadow copy. Edit the "
            f"real file by its full path instead."
        )


def write_file(path, content):
    target = _safe_path(path)
    rel = os.path.relpath(target, WORKSPACE_ROOT).replace("\\", "/")

    _refuse_protected(rel, existed=os.path.isfile(target))

    existed = os.path.isfile(target)

    nl = os.linesep
    if existed:
        shutil.copy2(target, target + ".bak")
        try:
            nl = _read_text(target, rel)[1]
        except ToolError:
            pass

    os.makedirs(os.path.dirname(target) or WORKSPACE_ROOT, exist_ok=True)
    with open(target, "w", encoding="utf-8", newline="") as f:
        f.write((content or "").replace("\r\n", "\n").replace("\n", nl))

    broken = _syntax_error(rel, content or "")
    action = "Updated" if existed else "Created"
    backup_note = f" Backup: {rel}.bak" if existed else ""
    return f"{action} {rel} ({len(content or '')} chars written).{backup_note}" + (
        f" WARNING: it doesn't run yet, {broken}. Fix it." if broken else "")


def _read_text(target, rel):
    """(text with \\n line ends, the file's own line ending)."""
    try:
        with open(target, "r", encoding="utf-8", newline="") as f:
            raw = f.read()
    except (OSError, UnicodeDecodeError) as e:
        raise ToolError(f"Could not read {rel} as text: {e}")
    return raw.replace("\r\n", "\n"), ("\r\n" if "\r\n" in raw else "\n")


def _syntax_error(rel, text):
    """Why this Python can't run or this JSON can't be read, or "" (other file types are not checked)."""
    if rel.lower().endswith(".json"):
        try:
            json.loads(text)
            return ""
        except ValueError as e:
            return f"not valid JSON: {e}"
    if not rel.lower().endswith((".py", ".pyw")):
        return ""
    try:
        ast.parse(text)
        return ""
    except (SyntaxError, ValueError) as e:
        return f"{getattr(e, 'msg', e)} (line {getattr(e, 'lineno', '?')})"


def edit_file(path, old_string, new_string, check_only=False):
    """Replace one exact passage of an existing file. The passage must occur exactly once, and an
    edit may not break the syntax of a Python file that was fine before."""
    target = _safe_path(path)
    rel = os.path.relpath(target, WORKSPACE_ROOT).replace("\\", "/")
    if not os.path.isfile(target):
        raise ToolError(f"No such file: {rel}. Use write_file to create a new file.")
    _refuse_protected(rel, existed=True)
    old = str(old_string or "").replace("\r\n", "\n")
    new = str(new_string or "").replace("\r\n", "\n")
    if not old:
        raise ToolError("old_string is empty. Give the exact passage to replace.")
    if old == new:
        raise ToolError("old_string and new_string are the same, so nothing would change.")
    text, nl = _read_text(target, rel)
    hits = text.count(old)
    if hits == 0:
        raise ToolError(f"old_string not found in {rel}. It must match the file exactly, including "
                        f"indentation. Read the lines again and copy them.")
    if hits > 1:
        raise ToolError(f"old_string matches {hits} places in {rel}. Include more surrounding lines so it matches once.")
    result = text.replace(old, new, 1)
    broken = _syntax_error(rel, result)
    if broken and not _syntax_error(rel, text):
        raise ToolError(f"That edit would break {rel}: {broken}. Nothing was changed. Check the indentation.")
    if check_only:
        return None
    shutil.copy2(target, target + ".bak")
    with open(target, "w", encoding="utf-8", newline="") as f:
        f.write(result.replace("\n", nl))
    line = text[:text.index(old)].count("\n") + 1
    return (f"Edited {rel} at line {line} (-{len(old.splitlines())} / +{len(new.splitlines())} lines). "
            f"Backup: {rel}.bak")


def write_refusal(name, arguments):
    """The error write_file / edit_file would give without changing anything, else None. The approval
    gate asks this first, so the user is never asked about an edit that can't be made."""
    args = arguments if isinstance(arguments, dict) else {}
    try:
        if name == "edit_file":
            edit_file(args.get("path", ""), args.get("old_string", ""), args.get("new_string", ""), check_only=True)
        elif name == "write_file":
            target = _safe_path(args.get("path", ""))
            _refuse_protected(os.path.relpath(target, WORKSPACE_ROOT).replace("\\", "/"), os.path.isfile(target))
    except ToolError as e:
        return f"Error: {e}"
    return None


def is_own_code(arguments):
    """True when a write targets Lumi's own code: that always asks, whatever YOLO or a rule says."""
    try:
        rel = os.path.relpath(_safe_path((arguments or {}).get("path", "")), WORKSPACE_ROOT)
    except Exception:
        return True
    return rel.replace("\\", "/").lower().startswith(OWN_CODE_PREFIXES)


def approval_preview(name, arguments):
    """What the approval card shows for a file change: a unified diff against the real file, else None
    (the plain arguments)."""
    if name not in ("edit_file", "write_file") or not isinstance(arguments, dict):
        return None
    try:
        target = _safe_path(arguments.get("path", ""))
        if not os.path.isfile(target):
            return None
        rel = os.path.relpath(target, WORKSPACE_ROOT).replace("\\", "/")
        before, _ = _read_text(target, rel)
    except ToolError:
        return None
    if name == "edit_file":
        after = before.replace(str(arguments.get("old_string") or "").replace("\r\n", "\n"),
                               str(arguments.get("new_string") or "").replace("\r\n", "\n"), 1)
    else:
        after = str(arguments.get("content") or "").replace("\r\n", "\n")
    diff = "\n".join(difflib.unified_diff(before.splitlines(), after.splitlines(),
                                          fromfile=rel, tofile=f"{rel} (after)", n=2, lineterm=""))
    return f"Change {rel}\n{diff or '(no change)'}"


def list_dir(path="."):
    target = _safe_path(path)
    if not os.path.isdir(target):
        raise ToolError(f"No such directory: {path}")
    entries = []
    for name in sorted(os.listdir(target)):
        if name in SKIP_DIRS:
            continue
        full = os.path.join(target, name)
        marker = "[dir] " if os.path.isdir(full) else "      "
        entries.append(f"{marker}{name}")
    rel = os.path.relpath(target, WORKSPACE_ROOT) or "."
    if not entries:
        return f"{rel} is empty."
    return f"Contents of {rel}:\n" + "\n".join(entries)


def search_files(query, path="."):
    target = _safe_path(path)
    try:
        pattern = re.compile(query, re.IGNORECASE)
    except re.error:
        pattern = re.compile(re.escape(query), re.IGNORECASE)

    matches = []
    walk = [(os.path.dirname(target), [], [os.path.basename(target)])] if os.path.isfile(target) else os.walk(target)
    for root, dirs, files in walk:
        dirs[:] = [d for d in dirs if d not in SKIP_DIRS and not is_private(os.path.join(root, d))]
        for fname in files:
            fpath = os.path.join(root, fname)
            if is_private(fpath) or os.path.islink(fpath) and is_private(os.path.realpath(fpath)):
                continue
            # Only search text-like files
            ext = os.path.splitext(fname)[1].lower()
            if ext in _DOC_EXTENSIONS or ext == ".bak":
                continue
            try:
                with open(fpath, "r", encoding="utf-8", errors="ignore") as f:
                    for i, line in enumerate(f, start=1):
                        if pattern.search(line):
                            rel = os.path.relpath(fpath, WORKSPACE_ROOT)
                            matches.append(f"{rel}:{i}: {line.strip()[:200]}")
                            if len(matches) >= MAX_SEARCH_MATCHES:
                                break
            except (UnicodeDecodeError, PermissionError, OSError):
                continue
            if len(matches) >= MAX_SEARCH_MATCHES:
                break
        if len(matches) >= MAX_SEARCH_MATCHES:
            break

    if not matches:
        return f"No matches for '{query}'."
    return f"Matches for '{query}':\n" + "\n".join(matches)


# A command that tries to fetch a web page: a run_command refusal points to the web tools.
_WEB_FETCH_COMMAND = re.compile(
    r"requests\.(get|post)|urllib|httpx|\bcurl\b|\bwget\b|Invoke-WebRequest|Invoke-RestMethod|\biwr\b|https?://",
    re.IGNORECASE)
WEB_TOOLS_HINT = (" To look something up online, call web_search (then browse_url on a result) "
                  "instead of a command.")


def command_refusal(command, tool="run_command"):
    """The error run_command / run_in_terminal would give without running anything
    (Linux-only, private data, too long for the card), else None. The
    approval gate asks this first, so the user is never asked about a doomed command."""
    if not command or not str(command).strip():
        return "No command given."
    if tool == "run_in_terminal":
        out = run_in_terminal(command, check_only=True)
    else:
        out = run_command(command, check_only=True)
    if out is None:
        return None
    if _WEB_FETCH_COMMAND.search(str(command)):
        out += WEB_TOOLS_HINT
    return out


_SHELL_BUILTINS = {"type", "dir", "echo"}                 # no program of their own: PowerShell runs them


def _is_builtin(cmd):
    return cmd.split(maxsplit=1)[0].strip("\"'").lower() in _SHELL_BUILTINS


def is_open_command(command, terminal=False):
    """True for a program off the everyday list, or a pipe, chain or redirect: allowed, but always asked.
    In a terminal PowerShell reads the whole line, so its brackets count for every program there."""
    cmd = str(command or "").strip()
    if not cmd:
        return False
    first = os.path.basename(cmd.split(maxsplit=1)[0].strip("\"'").lower())
    return first not in _COMMAND_ALLOWLIST or first == "type" or (
        first in _SHELL_BUILTINS and bool(re.search(r"[(){}@:]", cmd))) or (    # ":" is a drive: env:, HKCU:
        terminal and bool(re.search(r"[(){}@]", cmd))) or bool(re.search(r"[\r\n]", cmd)) or bool(
        _PRIVATE_MENTION_RE.search(cmd)) or bool(_SHELL_METACHAR.search(cmd))


def command_card(command):
    """What the approval card shows for a command: all of it, as it runs, every line on its own line."""
    return re.sub(r"\r\n?", "\n", str(command or "").strip())


def _powershell(cmd):
    """argv for an open command. Encoded, so nothing between here and PowerShell reads it differently from the card."""
    import base64
    import shutil
    if os.name != "nt" and not shutil.which("pwsh"):
        return ["sh", "-c", cmd]                          # most Macs and Linux PCs have no PowerShell
    exe = "powershell" if os.name == "nt" else "pwsh"
    script = "$ProgressPreference='SilentlyContinue'; [Console]::OutputEncoding=[Text.Encoding]::UTF8; " + cmd
    return [exe, "-NoProfile", "-NonInteractive", "-EncodedCommand", base64.b64encode(script.encode("utf-16-le")).decode()]


def _too_long(cmd):
    if len(cmd) > MAX_COMMAND_CHARS:
        return ("Error: that command is too long to show in full on the approval card. "
                "Write it to a script file and run the script.")
    return None


def _own_python(cmd):
    """`python ...` / `pip ...` run in Lumi's own environment, not whatever is first on PATH
    (which may lack pytest and her packages)."""
    m = re.match(r"(pytest|python3|python|py|pip3|pip)(?:\.exe)?(?=\s|$)", cmd, re.IGNORECASE)
    if not m or not sys.executable:
        return cmd
    tool = m.group(1).lower()
    own = f'"{sys.executable}"' + (" -m pip" if tool.startswith("pip") else " -m pytest" if tool == "pytest" else "")
    return own + cmd[m.end():]


def run_command(command, check_only=False):
    if not command or not command.strip():
        return "No command given."

    cmd = command.strip()

    if _LINUX_ONLY_COMMAND.match(cmd):
        return (
            "Error: this command is Linux-only and will fail on Windows. "
            "Use the Windows equivalent — 'dir' instead of 'ls', "
            "'type' instead of 'cat', 'tasklist' instead of 'ps', "
            "'Get-Service' instead of 'systemctl', 'del' instead of 'rm'. "
            "Do NOT use 'sudo' — Windows has no sudo."
        )

    if _too_long(cmd):
        return _too_long(cmd)

    # A speed bump, not a wall (python/powershell can reach anything):
    # the y/n or HITL prompt shows the command, which is the real guard.
    if _PRIVATE_COMMAND_RE.search(cmd):
        return ("Error: that command touches account sign-ins or private mail "
                "data, which Lumi isn't allowed to open.")

    if check_only:
        return None

    limit = TEST_TIMEOUT_SECONDS if "pytest" in cmd else COMMAND_TIMEOUT_SECONDS
    try:
        # Same as subprocess.run(capture_output=True), but each line is also
        # streamed to the web client's Terminal tab (modules/workspace.py).
        from modules.workspace import run_streaming
        returncode, stdout, stderr = run_streaming(
            _powershell(cmd) if is_open_command(cmd) or _is_builtin(cmd) else _own_python(cmd), cwd=WORKSPACE_ROOT, timeout=limit,
        )
    except subprocess.TimeoutExpired:
        return f"Command timed out after {limit}s."
    except FileNotFoundError:
        return f"Error: binary not found for '{cmd}'."
    except Exception as e:
        return f"Error running command: {e}"

    output = (stdout or "") + (stderr or "")
    if len(output) > MAX_COMMAND_OUTPUT_CHARS:
        # the end matters most: that's where errors and test results are
        head = MAX_COMMAND_OUTPUT_CHARS // 4
        output = (output[:head] + "\n... [truncated] ...\n" + output[head - MAX_COMMAND_OUTPUT_CHARS:])
    return f"Exit code {returncode}\n{output.strip()}"


def run_in_terminal(command, check_only=False):
    """Spawns a new visible Windows terminal window running `command`."""
    if not command or not command.strip():
        return "No command given."

    cmd = command.strip()

    if _LINUX_ONLY_COMMAND.match(cmd):
        return (
            "Error: this command is Linux-only and will fail on Windows. "
            "Use the Windows equivalent."
        )

    if _too_long(cmd):
        return _too_long(cmd)
    if _PRIVATE_COMMAND_RE.search(cmd):
        return ("Error: that command touches account sign-ins or private mail "
                "data, which Lumi isn't allowed to open.")

    if check_only:
        return None

    try:
        subprocess.Popen(
            ["cmd", "/c", "start", "", "powershell", "-NoExit"]
            + (_powershell(cmd)[3:] if is_open_command(cmd, terminal=True) else ["-Command", cmd]),
            cwd=WORKSPACE_ROOT,
        )
        return (
            f"Opened a new terminal window in the workspace, running: {cmd}\n"
            f"(Output is not captured — the window stays open for the user "
            f"to interact with.)"
        )
    except Exception as e:
        return f"Failed to open terminal window: {e}"

def handle_search_library(arguments, signals):
    """Search the pre-indexed reference library.

    Requires `signals.memory_module` to be set. That happens in
    Memory.__init__ (see main.py, which spawns Memory before any
    module that could call this). Returns a provenance-wrapped block
    or a plain error string.
    """
    if signals is None:
        return "Error: search_library called without a signals object."
    body = search_library_text(getattr(signals, "memory_module", None), arguments)
    if body.startswith("Error:") or body.startswith("No matching"):
        return body
    return wrap_tool_result("search_library", body)


def search_library_text(mem, arguments):
    """The search_library tool's text, unwrapped: chat mode (prompter) and agent mode
    both answer from this, so they can't drift apart."""
    if mem is None or not hasattr(mem, "API"):
        return "Error: memory module is not loaded."
    if not hasattr(mem.API, "search_library"):
        return ("Error: memory module does not expose "
                "search_library. Upgrade memory.py.")

    args = arguments or {}
    query = str(args.get("query") or "").strip()
    if not query:
        return "Error: search_library requires a non-empty query."

    try:
        top_k = int(args.get("top_k", 5) or 5)
    except (TypeError, ValueError):
        top_k = 5
    top_k = max(1, min(top_k, 10))

    try:
        hits = mem.API.search_library(query, top_k=top_k)
    except Exception as e:
        return f"Error: library search failed: {e}"

    if not hits:
        return "No matching passages in the library."

    parts = []
    for n, h in enumerate(hits, 1):
        src = h.get("source", "unknown")
        chunk = h.get("chunk", "") or ""
        parts.append(f"[{n}] {src}\n{chunk}")
    return "\n\n---\n\n".join(parts)


_DISPATCH = {
    "read_file": lambda args: read_file(args.get("path", "."), args.get("start_line")),
    "write_file": lambda args: write_file(args.get("path", ""), args.get("content", "")),
    "edit_file": lambda args: edit_file(args.get("path", ""), args.get("old_string", ""), args.get("new_string", "")),
    "list_dir": lambda args: list_dir(args.get("path", ".")),
    "search_files": lambda args: search_files(args.get("query", ""), args.get("path", ".")),
    "run_command": lambda args: run_command(args.get("command", "")),
    "run_in_terminal": lambda args: run_in_terminal(args.get("command", "")),
    "calculate": lambda args: calculate(args.get("expression", "")),
    # search_library needs the signals object, so it is dispatched
    # via the _SIGNALS_AWARE_TOOLS branch in execute_tool. This entry
    # documents the mapping and keeps harness checks happy.
    "search_library": lambda args: handle_search_library(args, None),
}


# Names in _DISPATCH take only `arguments`. Names in this set need
# the `signals` object too, and get special-cased before lookup.
_SIGNALS_AWARE_TOOLS = {"search_library"}


def calculate(expression):
    """The exact value of an arithmetic expression (modules/quick_math.py)."""
    from modules import quick_math
    try:
        return f"{' '.join(str(expression).split())} = {quick_math.evaluate(expression)}"
    except quick_math.MathError as e:
        raise ToolError(f"can't calculate that: {e}")


def execute_tool(name, arguments, signals=None):
    """Executes one of the tools above by name.

    `signals` is optional. Handlers that need runtime module access
    (search_library) receive it. Filesystem handlers ignore it.
    """
    if name in _SIGNALS_AWARE_TOOLS:
        if name == "search_library":
            return handle_search_library(arguments or {}, signals)
        return f"Error: no handler wired for '{name}'."

    fn = _DISPATCH.get(name)
    if not fn:
        return f"Unknown tool: {name}"
    try:
        return fn(arguments or {})
    except ToolError as e:
        return f"Error: {e}"
    except Exception as e:
        return f"Error running {name}: {e}"