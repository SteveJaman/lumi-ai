"""bot.js's control API answers only Lumi (v1.0.1): a token on every request, no web pages,
localhost Host only. Checks control_auth.js under Node, the token helper and every caller."""

import json
import os
import shutil
import subprocess
import threading
import urllib.request
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

import pytest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
AUTH_JS = os.path.join(ROOT, "sdk", "examples", "minecraft", "control_auth.js")


# ── control_auth.js, the check bot.js runs on every request ──────────────────

_NODE_CASES = r"""
const { check } = require(process.argv[1]);
const T = "s3cret-token";
const cases = [
  ["no token",            {host: "127.0.0.1:5058"}, T],
  ["wrong token",         {host: "127.0.0.1:5058", "x-lumi-token": "nope"}, T],
  ["right token",         {host: "127.0.0.1:5058", "x-lumi-token": T}, T],
  ["bearer",              {host: "localhost:5058", authorization: "Bearer " + T}, T],
  ["web page",            {host: "127.0.0.1:5058", origin: "https://evil.example", "x-lumi-token": T}, T],
  ["rebinding host",      {host: "evil.example:5058", "x-lumi-token": T}, T],
  ["no host",             {"x-lumi-token": T}, T],
  ["no token configured", {host: "127.0.0.1:5058", "x-lumi-token": ""}, ""],
];
const out = {};
for (const [name, headers, expected] of cases) out[name] = check({ headers }, expected);
console.log(JSON.stringify(out));
"""


@pytest.mark.skipif(shutil.which("node") is None, reason="Node isn't installed")
def test_control_auth_refuses_everything_but_lumi():
    res = subprocess.run(["node", "-e", _NODE_CASES, AUTH_JS], capture_output=True, text=True, timeout=30)
    assert res.returncode == 0, res.stderr
    out = json.loads(res.stdout)
    assert out["no token"] == {"ok": False, "status": 401, "error": out["no token"]["error"]}
    assert out["wrong token"]["status"] == 401
    assert out["right token"] == {"ok": True}
    assert out["bearer"] == {"ok": True}
    assert out["web page"]["status"] == 403
    assert out["rebinding host"]["status"] == 403
    assert out["no host"]["status"] == 403
    assert out["no token configured"]["status"] == 401


def test_bot_js_has_no_open_cors_and_moved_port():
    src = open(os.path.join(ROOT, "sdk", "examples", "minecraft", "bot.js"), encoding="utf-8").read()
    assert 'Access-Control-Allow-Origin", "*"' not in src
    assert "controlAuth.check(req, MC_API_TOKEN)" in src
    assert 'BOT_CONTROL_PORT || "5058"' in src


# ── the token itself ─────────────────────────────────────────────────────────

def test_token_is_made_once_and_kept(tmp_path, monkeypatch):
    from modules import mc_token
    monkeypatch.delenv("MC_API_TOKEN", raising=False)
    env = tmp_path / ".env"
    env.write_text("OTHER=1\r\n", encoding="utf-8", newline="")
    first = mc_token.token(str(env))
    assert len(first) >= 32
    text = env.read_bytes().decode()
    assert text.startswith("OTHER=1\r\n") and f"MC_API_TOKEN={first}\r\n" in text
    monkeypatch.delenv("MC_API_TOKEN", raising=False)
    assert mc_token.token(str(env)) == first                    # read back, not made again
    assert env.read_text(encoding="utf-8").count("MC_API_TOKEN=") == 1


def test_environment_token_wins(tmp_path, monkeypatch):
    from modules import mc_token
    monkeypatch.setenv("MC_API_TOKEN", "from-env")
    env = tmp_path / ".env"
    assert mc_token.token(str(env)) == "from-env"
    assert not env.exists()
    assert mc_token.headers({"A": "b"}) == {"X-Lumi-Token": "from-env", "A": "b"}


# ── every Lumi caller sends it ───────────────────────────────────────────────

class _Bot(BaseHTTPRequestHandler):
    seen = []

    def log_message(self, *a):
        pass

    def _answer(self):
        _Bot.seen.append((self.command, self.path, self.headers.get("X-Lumi-Token")))
        n = int(self.headers.get("Content-Length") or 0)
        if n:
            self.rfile.read(n)
        if self.headers.get("X-Lumi-Token") != os.environ["MC_API_TOKEN"]:
            self.send_response(401); self.end_headers(); self.wfile.write(b"{}")
            return
        body = json.dumps({"ready": True, "success": True, "message": "ok", "viewer_port": None}).encode()
        self.send_response(200)
        self.send_header("Content-Type", "application/json")
        self.end_headers()
        self.wfile.write(body)

    do_GET = do_POST = _answer


@pytest.fixture
def fake_bot():
    _Bot.seen = []
    srv = ThreadingHTTPServer(("127.0.0.1", 0), _Bot)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    yield f"http://127.0.0.1:{srv.server_address[1]}"
    srv.shutdown()


def test_game_manager_and_orders_send_the_token(fake_bot, monkeypatch):
    from modules import game_manager as gm, game_orders as go
    monkeypatch.setattr(gm, "BOT_API", fake_bot)
    monkeypatch.setattr(go, "BOT_API", fake_bot)
    assert gm._get_json(f"{fake_bot}/status") == {"ready": True, "success": True, "message": "ok", "viewer_port": None}
    assert go.bot_online(timeout=2) is True
    assert _Bot.seen and all(tok == "test-mc-token" for _, _, tok in _Bot.seen)


def test_game_vision_sends_the_token(fake_bot):
    from plugin import game_vision
    game_vision.viewer_port(fake_bot)
    assert _Bot.seen[-1][2] == "test-mc-token"


def test_bot_js_gets_the_token_and_port_when_lumi_starts_it():
    src = open(os.path.join(ROOT, "modules", "game_manager.py"), encoding="utf-8").read()
    assert "MC_API_TOKEN=mc_token.token()" in src and "BOT_CONTROL_PORT=str(mc_token.BOT_PORT)" in src


# ── the :5002 dashboard forwards for its page ────────────────────────────────

def test_dashboard_answers_only_its_own_page():
    from plugin import mc_dashboard as d
    assert d.request_ok("127.0.0.1:5002", "")
    assert d.request_ok("localhost:5002", "http://localhost:5002")
    assert not d.request_ok("127.0.0.1:5002", "https://evil.example")
    assert not d.request_ok("evil.example:5002", "")
    assert "127.0.0.1:5057" not in d._DASHBOARD_HTML and "127.0.0.1:5058" not in d._DASHBOARD_HTML


def test_dashboard_forwards_with_the_token(fake_bot, monkeypatch):
    from plugin import mc_dashboard as d
    monkeypatch.setattr(d, "BOT_API", fake_bot)
    code, body = d._bot("/status")
    assert code == 200 and json.loads(body)["ready"] is True
    code, _ = d._bot("/config", b'{"host": "localhost", "port": 25565}')
    assert code == 200
    assert [s[2] for s in _Bot.seen] == ["test-mc-token", "test-mc-token"]
