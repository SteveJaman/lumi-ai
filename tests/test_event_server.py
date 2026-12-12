"""Local Event API (modules/event_server.py), its CLI (scripts/lumi_events.py) and the feed."""
import http.client
import json
import os
import sys

import pytest

from modules import activity_feed, event_server

sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "scripts"))
import lumi_events  # noqa: E402


@pytest.fixture(autouse=True)
def clean_feed():
    activity_feed.reset_for_tests()
    yield
    activity_feed.reset_for_tests()


@pytest.fixture
def server():
    event_server._server = None
    srv = event_server.start(port=0)               # any free port
    assert srv is not None
    yield srv.server_address[1]
    event_server.stop()


def _req(port, method, path, body=None, headers=None):
    conn = http.client.HTTPConnection("127.0.0.1", port, timeout=5)
    data = json.dumps(body).encode() if isinstance(body, (dict, list)) else body
    h = {"Content-Type": "application/json"} if body is not None else {}
    h.update(headers or {})
    conn.request(method, path, body=data, headers=h)
    r = conn.getresponse()
    out = r.status, json.loads(r.read().decode() or "{}")
    conn.close()
    return out


def test_health(server):
    assert _req(server, "GET", "/health") == (200, {"ok": True, "service": "lumi-events"})


def test_notify_reaches_feed_and_listeners(server):
    seen = []
    activity_feed.register(seen.append)
    status, res = _req(server, "POST", "/notify", {"title": "Build done", "body": "12 s", "kind": "done"})
    assert status == 200 and res["ok"]
    snap = activity_feed.snapshot()
    assert snap["notices"][0]["title"] == "Build done" and snap["notices"][0]["kind"] == "done"
    assert seen and seen[-1]["type"] == "activity_update"


def test_progress_updates_one_notice(server):
    _req(server, "POST", "/progress", {"task_id": "train", "progress": 10, "label": "Training"})
    status, res = _req(server, "POST", "/progress", {"task_id": "train", "progress": 100, "label": "Training"})
    assert status == 200 and res["item"]["progress"] == 100 and res["item"]["kind"] == "done"
    assert [n["id"] for n in activity_feed.snapshot()["notices"]] == ["train"]


@pytest.mark.parametrize("body,err", [
    ({"body": "no title"}, "title"),
    ({"title": "x", "kind": "panic"}, "kind"),
])
def test_notify_validation(server, body, err):
    status, res = _req(server, "POST", "/notify", body)
    assert status == 400 and err in res["error"]


@pytest.mark.parametrize("body", [{"task_id": "a", "progress": 120}, {"task_id": "a", "progress": "x"}, {"progress": 5}])
def test_progress_validation(server, body):
    assert _req(server, "POST", "/progress", body)[0] == 400


def test_refuses_web_pages(server):
    status, res = _req(server, "POST", "/notify", {"title": "x"}, {"Origin": "https://evil.example"})
    assert status == 403
    assert _req(server, "POST", "/notify", {"title": "x"}, {"Sec-Fetch-Site": "cross-site"})[0] == 403
    assert activity_feed.snapshot()["notices"] == []


def test_refuses_non_json_and_foreign_host(server):
    assert _req(server, "POST", "/notify", b"title=x", {"Content-Type": "text/plain"})[0] == 415
    assert _req(server, "POST", "/notify", {"title": "x"}, {"Host": "attacker.example"})[0] == 403


def test_unknown_route_and_method(server):
    assert _req(server, "POST", "/nope", {"title": "x"})[0] == 404
    assert _req(server, "DELETE", "/notify")[0] == 405


def test_check_request_unit():
    ok = {"Host": "127.0.0.1:5057", "Content-Type": "application/json"}
    assert event_server.check_request("POST", "/notify", ok) is None
    assert event_server.check_request("POST", "/notify", {**ok, "Host": "localhost"}) is None
    assert event_server.check_request("POST", "/notify", {**ok, "Host": "192.168.1.5:5057"})[0] == 403


def test_cli_posts_json(monkeypatch):
    sent = []
    monkeypatch.setattr(lumi_events, "post", lambda path, body, **k: sent.append((path, body)) or {"ok": True})
    assert lumi_events.main(["notify", "--kind", "error", "--id", "b1", "Backup failed", "Disk full"]) == 0
    assert lumi_events.main(["progress", "train", "40", "epoch 4"]) == 0
    assert sent == [("/notify", {"title": "Backup failed", "body": "Disk full", "kind": "error", "id": "b1"}),
                    ("/progress", {"task_id": "train", "progress": 40.0, "label": "epoch 4"})]


def test_cli_reports_unreachable(monkeypatch, capsys):
    monkeypatch.setattr(lumi_events, "post", lambda *a, **k: {"ok": False, "error": "not reachable"})
    assert lumi_events.main(["notify", "hi"]) == 1
    assert "not reachable" in capsys.readouterr().err


def test_cli_against_server(server):
    res = lumi_events.post("/notify", {"title": "from cli"}, url=f"http://127.0.0.1:{server}")
    assert res["ok"] and activity_feed.snapshot()["notices"][0]["title"] == "from cli"


# ── the feed itself ──────────────────────────────────────────────────

def test_run_lifecycle_and_result_banner():
    events = []
    activity_feed.on_event(lambda kind, data: events.append((kind, data)))
    activity_feed.run_started("find a restaurant")
    activity_feed.step(2, {"id": 3, "description": "search places"})
    activity_feed.tool_started("search_web", {"q": "ramen"})
    cur = activity_feed.snapshot()["current"]
    assert cur["step"] == 2 and cur["task"].startswith("#3") and cur["tool"] == "search_web"
    activity_feed.tool_finished("search_web", True)
    activity_feed.run_finished("task_complete", "Found 3 places.", steps=4, duration_s=12.3)
    snap = activity_feed.snapshot()
    assert snap["current"] is None
    assert snap["result"]["ok"] and snap["result"]["text"] == "Found 3 places."
    assert events[-1][0] == "run_finished" and events[-1][1]["reason"] == "task_complete"


def test_recent_sessions_reads_tail(tmp_path):
    log = tmp_path / "sessions.log"
    log.write_text("".join(json.dumps({"session_id": f"s{i}"}) + "\n" for i in range(15)) + "garbage\n")
    rows = activity_feed.recent_sessions(10, str(log))
    assert [r["session_id"] for r in rows] == [f"s{i}" for i in range(14, 4, -1)]
    assert activity_feed.recent_sessions(10, str(tmp_path / "missing.log")) == []


def test_extras_and_bad_extra():
    activity_feed.add_extra("next_event", lambda: {"title": "Class"})
    activity_feed.add_extra("broken", lambda: 1 / 0)
    snap = activity_feed.snapshot()
    assert snap["next_event"] == {"title": "Class"} and snap["broken"] is None


def test_clear_notice():
    activity_feed.notify("a", nid="x")
    assert activity_feed.clear_notice("x") and not activity_feed.clear_notice("x")


def test_terminal_failure_reaches_the_pet(server, monkeypatch):
    from modules import desktop_pet
    seen = []
    monkeypatch.setattr(desktop_pet, "_react", {"push": seen.append, "last": 0.0, "shown": 0.0,
                                                "streak": 0, "failed": {}})
    monkeypatch.delenv("LUMI_PET", raising=False)
    status, res = _req(server, "POST", "/terminal", {"exit": 1, "program": "pytest"})
    assert status == 200 and res["item"]["reacted"] is True
    assert seen[0]["type"] == "pet_react" and seen[0]["program"] == "pytest"
    assert _req(server, "POST", "/terminal", {"exit": "1", "program": "x"})[0] == 400
    assert _req(server, "POST", "/terminal", {"exit": 1}, {"Origin": "https://evil.example"})[0] == 403
    status, res = _req(server, "POST", "/terminal", {"ok": True, "program": "pytest"})
    assert status == 200 and res["item"]["reacted"] is True and seen[-1]["kind"] == "recovered"
