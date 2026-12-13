"""VS Code bridge (modules/ide_bridge.py, Event API /ide/*, extension/vscode-lumi/)."""

import http.client
import json
import time
from pathlib import Path

import pytest

from modules import activity_feed, event_server, ide_bridge
from modules.llm_providers import LLMResponse

ROOT = Path(__file__).resolve().parent.parent
SNIPPET = "def add(a, b):\n    return a + c\n\nprint(add(1, 2))"
DIAG = {"file": r"C:\work\proj\calc.py", "language": "python", "message": "\"c\" is not defined",
        "severity": "error", "source": "Pylance", "code": "reportUndefinedVariable",
        "line": 11, "start_line": 10, "snippet": SNIPPET}


@pytest.fixture(autouse=True)
def clean(monkeypatch):
    ide_bridge._jobs.clear()
    activity_feed.reset_for_tests()
    monkeypatch.setattr(ide_bridge, "_gaming", lambda: False)
    yield
    ide_bridge._jobs.clear()
    activity_feed.reset_for_tests()


def test_input_checks():
    for bad, err in (({"snippet": ""}, "snippet"), ({"snippet": "x" * 9000}, "over"),
                     ({"message": ""}, "message"), ({"line": "x"}, "numbers"), ({"line": 40}, "inside")):
        with pytest.raises(ide_bridge.BadDiagnostic, match=err):
            ide_bridge.submit({**DIAG, **bad}, start=False)


def test_prompt_numbers_lines_and_keeps_paths_out():
    msgs = ide_bridge.build_messages(ide_bridge._clean(DIAG))
    user = msgs[1]["content"]
    assert "calc.py" in user and "C:\\work" not in user
    assert "   12 |     return a + c" in user and "at line 12" in user and "Pylance reportUndefinedVariable" in user


def test_parse_reply():
    good = ide_bridge.parse_reply('```json\n{"explanation": "b, not c.", "replacement": '
                                  '"def add(a, b):\\n    return a + b\\n\\nprint(add(1, 2))"}\n```', SNIPPET)
    assert good["replacement"].endswith("print(add(1, 2))") and "a + b" in good["replacement"]
    numbered = ide_bridge.parse_reply(json.dumps({"explanation": "x", "replacement":
                                      "   11 | def add(a, b):\n   12 |     return a + b"}), "def add(a, b):\n    return a + c")
    assert numbered["replacement"] == "def add(a, b):\n    return a + b"
    assert ide_bridge.parse_reply('{"explanation": "fine", "replacement": null}', SNIPPET)["replacement"] is None
    assert ide_bridge.parse_reply("no json here", SNIPPET)["replacement"] is None
    same = ide_bridge.parse_reply(json.dumps({"explanation": "", "replacement": SNIPPET}), SNIPPET)
    assert same["replacement"] is None


def test_job_lifecycle_and_limits(monkeypatch):
    fixed = SNIPPET.replace("a + c", "a + b")
    chat = lambda m: LLMResponse(content=json.dumps({"explanation": "Use b.", "replacement": fixed}))   # noqa: E731
    jid = ide_bridge.submit(DIAG, start=False)["id"]
    assert ide_bridge.result(jid)["status"] == "pending"
    ide_bridge.run_job(jid, chat)
    r = ide_bridge.result(jid)
    assert r == {"id": jid, "status": "ready", "start_line": 10, "end_line": 13,
                 "explanation": "Use b.", "replacement": fixed}
    assert any(n.get("title") == "Lumi has a fix" for n in activity_feed.snapshot()["notices"])
    boom = ide_bridge.submit(DIAG, start=False)["id"]
    ide_bridge.run_job(boom, lambda m: (_ for _ in ()).throw(RuntimeError("model down")))
    assert ide_bridge.result(boom)["status"] == "failed" and "model down" in ide_bridge.result(boom)["error"]
    for _ in range(ide_bridge.MAX_PENDING):
        ide_bridge.submit(DIAG, start=False)
    with pytest.raises(ide_bridge.BadDiagnostic, match="already"):
        ide_bridge.submit(DIAG, start=False)
    assert ide_bridge.result("../etc") is None
    monkeypatch.setattr(ide_bridge, "_gaming", lambda: True)
    ide_bridge._jobs.clear()
    with pytest.raises(ide_bridge.BadDiagnostic, match="Gaming Mode"):
        ide_bridge.submit(DIAG, start=False)


def test_jobs_expire():
    now = [1000.0]
    jid = ide_bridge.submit(DIAG, start=False, clock=lambda: now[0])["id"]
    now[0] += ide_bridge.TTL_S + 1
    ide_bridge.submit(DIAG, start=False, clock=lambda: now[0])
    assert ide_bridge.result(jid) is None


def _req(port, method, path, body=None, headers=None):
    conn = http.client.HTTPConnection("127.0.0.1", port, timeout=5)
    h = {"Content-Type": "application/json"} if body is not None else {}
    h.update(headers or {})
    conn.request(method, path, body=json.dumps(body).encode() if body is not None else None, headers=h)
    r = conn.getresponse()
    out = r.status, json.loads(r.read().decode() or "{}")
    conn.close()
    return out


def test_routes_over_the_event_api(monkeypatch):
    fixed = SNIPPET.replace("a + c", "a + b")
    real_submit = ide_bridge.submit
    monkeypatch.setattr(ide_bridge, "submit", lambda body: real_submit(
        body, chat_fn=lambda m: LLMResponse(content=json.dumps({"explanation": "b", "replacement": fixed}))))
    event_server._server = None
    srv = event_server.start(port=0)
    port = srv.server_address[1]
    try:
        status, body = _req(port, "POST", "/ide/diagnostic", DIAG)
        assert status == 200 and body["item"]["status"] == "pending"
        jid = body["item"]["id"]
        for _ in range(50):
            status, got = _req(port, "GET", f"/ide/fix/{jid}")
            if got["item"]["status"] != "pending":
                break
            time.sleep(0.05)
        assert got["item"]["replacement"] == fixed
        assert _req(port, "GET", "/ide/fix/0000000000000000")[0] == 404
        assert _req(port, "POST", "/ide/diagnostic", {**DIAG, "snippet": ""})[0] == 400
        # a web page can't use it
        assert _req(port, "POST", "/ide/diagnostic", DIAG, {"Origin": "https://evil.example"})[0] == 403
        assert _req(port, "GET", f"/ide/fix/{jid}", None, {"Sec-Fetch-Site": "cross-site"})[0] == 403
    finally:
        event_server.stop()


def test_extension_files():
    ext = ROOT / "extension" / "vscode-lumi"
    pkg = json.loads((ext / "package.json").read_text(encoding="utf-8"))
    assert pkg["main"] == "./extension.js" and pkg["contributes"]["commands"][0]["command"] == "lumi.fixAtCursor"
    js = (ext / "extension.js").read_text(encoding="utf-8")
    assert "host: '127.0.0.1'" in js and "'/ide/diagnostic'" in js and "'Apply'" in js
    assert "doc.getText(range) !== snippet" in js                  # stale lines are never overwritten
