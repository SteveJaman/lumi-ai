"""Codex -> Lumi. In ~/.codex/config.toml:

    notify = ["C:/Users/anguy/anaconda3/envs/lumi/python.exe", "C:/path/to/Lumi-master/scripts/lumi_codex_notify.py"]

Codex runs it with the notification JSON as the last argument. Prints nothing; never fails.
"""
import json
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from lumi_claude_hook import send  # noqa: E402

KEEP = ("type", "thread-id", "turn-id", "cwd", "input-messages", "last-assistant-message")


def main(argv=None) -> int:
    argv = list(sys.argv[1:] if argv is None else argv)
    try:
        event = json.loads(argv[-1]) if argv else {}
        body = {k: event[k] for k in KEEP if k in event}
        body["input-messages"] = [str(m)[:1000] for m in (body.get("input-messages") or [])][-3:]
        body["last-assistant-message"] = str(body.get("last-assistant-message") or "")[:4000]
        send("/hook/codex", json.dumps(body).encode("utf-8"), timeout=3)
    except Exception:
        pass
    return 0


if __name__ == "__main__":
    sys.exit(main())
