"""Claude Code hook -> Lumi (127.0.0.1:5057). Installed by scripts/install_claude_hooks.py.

  lumi_claude_hook.py               forward one hook event (stdin JSON), print nothing
  lumi_claude_hook.py --permission  forward a PermissionRequest and print Lumi's decision

Never gets in Claude Code's way: if Lumi isn't running, refuses, or is slow, it prints nothing
and exits 0, and Claude Code carries on (and asks in its own window). Long tool inputs are cut
down so the request fits the Event API's 16 KB cap. Standard library only.
"""
import json
import sys
import urllib.error
import urllib.request

URL = "http://127.0.0.1:5057"
CAP = 15 * 1024
KEEP = ("hook_event_name", "session_id", "cwd", "transcript_path", "tool_name", "tool_input",
        "prompt", "message", "last_assistant_message", "source", "reason")


def _trim(value, n):
    if isinstance(value, str):
        return value if len(value) <= n else value[:n] + "…"
    if isinstance(value, dict):
        return {k: _trim(v, n) for k, v in list(value.items())[:30]}
    if isinstance(value, list):
        return [_trim(v, n) for v in value[:30]]
    return value


def shrink(event: dict) -> bytes:
    """The event with only the fields Lumi uses, cut to fit the cap."""
    body = {k: event[k] for k in KEEP if k in event}
    for n in (2000, 600, 200):
        data = json.dumps(_trim(body, n), ensure_ascii=False).encode("utf-8")
        if len(data) <= CAP:
            return data
    body.pop("tool_input", None)
    return json.dumps(_trim(body, 200), ensure_ascii=False).encode("utf-8")[:CAP]


def send(path: str, data: bytes, timeout: float):
    req = urllib.request.Request(URL + path, data=data, method="POST",
                                 headers={"Content-Type": "application/json"})
    with urllib.request.urlopen(req, timeout=timeout) as r:
        return json.loads(r.read().decode("utf-8") or "{}")


def main(argv=None) -> int:
    argv = list(sys.argv[1:] if argv is None else argv)
    try:
        event = json.loads(sys.stdin.buffer.read().decode("utf-8", "replace") or "{}")
        if not isinstance(event, dict):
            return 0
        if "--permission" in argv:
            out = send("/hook/claude/permission", shrink(event), timeout=110)
            if isinstance(out, dict) and out.get("hookSpecificOutput"):
                sys.stdout.write(json.dumps(out))
        else:
            send("/hook/claude", shrink(event), timeout=2)
    except (urllib.error.URLError, OSError, ValueError):
        pass
    return 0


if __name__ == "__main__":
    sys.exit(main())
