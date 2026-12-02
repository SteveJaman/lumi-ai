"""Send a notice or a progress update to Lumi's local Event API (127.0.0.1:5057).

  lumi-notify "Build finished"
  lumi-notify --kind error "Backup failed" "Disk D: is full"
  lumi-notify --id train --kind running "Training" "epoch 3/10"
  lumi-progress train 40 "Training: epoch 4/10"

Standard library only, so any Python 3 can run it. Exit code 0 on success, 1 if Lumi isn't
running or refused the request.
"""
import argparse
import json
import sys
import urllib.error
import urllib.request

URL = "http://127.0.0.1:5057"


def post(path, body, url=URL, timeout=5):
    req = urllib.request.Request(url + path, data=json.dumps(body).encode("utf-8"), method="POST",
                                 headers={"Content-Type": "application/json"})
    try:
        with urllib.request.urlopen(req, timeout=timeout) as r:
            return json.loads(r.read().decode("utf-8"))
    except urllib.error.HTTPError as e:
        try:
            return json.loads(e.read().decode("utf-8"))
        except ValueError:
            return {"ok": False, "error": f"HTTP {e.code}"}
    except (urllib.error.URLError, OSError) as e:
        return {"ok": False, "error": f"Lumi's Event API isn't reachable ({e})."}


def notify_main(argv):
    p = argparse.ArgumentParser(prog="lumi-notify", description="Show a notice in Lumi's activity feed.")
    p.add_argument("title")
    p.add_argument("body", nargs="?", default="")
    p.add_argument("--kind", default="info", choices=["info", "running", "done", "error"])
    p.add_argument("--id", dest="nid", default=None, help="reuse an id to update one notice")
    a = p.parse_args(argv)
    body = {"title": a.title, "body": a.body, "kind": a.kind}
    if a.nid:
        body["id"] = a.nid
    return post("/notify", body)


def progress_main(argv):
    p = argparse.ArgumentParser(prog="lumi-progress", description="Update a progress bar in Lumi's activity feed.")
    p.add_argument("task_id")
    p.add_argument("percent", type=float)
    p.add_argument("label", nargs="?", default="")
    a = p.parse_args(argv)
    return post("/progress", {"task_id": a.task_id, "progress": a.percent, "label": a.label})


def main(argv=None):
    argv = list(sys.argv[1:] if argv is None else argv)
    if not argv or argv[0] not in ("notify", "progress"):
        print("usage: lumi_events.py notify|progress ...", file=sys.stderr)
        return 2
    res = (notify_main if argv[0] == "notify" else progress_main)(argv[1:])
    if not res.get("ok"):
        print(f"lumi: {res.get('error', 'failed')}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
