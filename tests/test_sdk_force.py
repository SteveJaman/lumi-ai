"""SDK v1.0.1: actions/force answered, configurable invoke timeouts, pip package."""

import asyncio
import json
import os
import time
import types

import pytest

from sdk import server as srv_mod
from sdk.protocol import ActionSpec
from sdk.server import RegisteredAction, SDKClient, SDKServer, invoke_timeout

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


class _WS:
    closed = False

    def __init__(self):
        self.sent = []
        self.on_action = None

    async def send_json(self, msg):
        self.sent.append(msg)
        if msg.get("command") == "action" and self.on_action:
            self.on_action(msg)


def _server(chooser, *, approved=True, caps=("read",), auto_writes=False):
    s = SDKServer.__new__(SDKServer)
    s.signals = types.SimpleNamespace(log_hub=None)
    s.clients, s.actions = {}, {}
    s.force_chooser = chooser
    ws = _WS()
    c = SDKClient(client_id="c1", client_name="Game", client_version="1", game_name="Game",
                  ws=ws, connected_at=time.time(), approved=approved,
                  capability_ceiling=("read", "write", "dangerous"), auto_approve_writes=auto_writes)
    s.clients["c1"] = c
    for name in ("jump", "duck"):
        s.actions[name] = RegisteredAction(ActionSpec(name, f"{name} now", capabilities=list(caps)), "c1", 0)
    other = SDKClient(client_id="c2", client_name="Other", client_version="1", game_name="Other",
                      ws=_WS(), connected_at=time.time(), approved=True)
    s.clients["c2"] = other
    s.actions["theirs"] = RegisteredAction(ActionSpec("theirs", "x"), "c2", 0)
    return s, c, ws


def _force(s, c, names, query="A creeper! What now?"):
    async def go():
        def answer(msg):                                   # the game runs it and replies
            inv = msg["data"]["id"]
            fut = c.pending_invocations.get(inv)
            if fut:
                fut.set_result({"success": True, "result": "done", "error": None})
        c.ws.on_action = answer
        await s._handle_force(c, {"data": {"query": query, "action_names": names}})
        for _ in range(50):
            await asyncio.sleep(0.01)
            if not c.forcing:
                break
    asyncio.run(go())


def _patch_hub(monkeypatch):
    monkeypatch.setattr(srv_mod, "hub_emit", lambda *a, **k: None)


def test_force_picks_one_and_invokes_it(monkeypatch):
    _patch_hub(monkeypatch)
    seen = {}

    def chooser(specs, query, state, game):
        seen["offered"] = [sp.name for sp in specs]
        return "duck", {"fast": True}
    s, c, ws = _server(chooser)
    _force(s, c, ["jump", "duck"])
    assert seen["offered"] == ["jump", "duck"]
    actions = [m for m in ws.sent if m.get("command") == "action"]
    assert len(actions) == 1 and actions[0]["data"]["name"] == "duck"
    assert json.loads(actions[0]["data"]["data"]) == {"fast": True}
    assert c.forcing is False


@pytest.mark.parametrize("names,why", [
    (["theirs"], "not this client's"),
    (["nope"], "not this client's"),
    ([], "needs a query"),
])
def test_force_refuses_other_clients_and_unknown_actions(monkeypatch, names, why):
    _patch_hub(monkeypatch)
    s, c, ws = _server(lambda *a: ("theirs", {}))
    _force(s, c, names)
    assert not [m for m in ws.sent if m.get("command") == "action"]
    assert why in json.dumps(ws.sent)


def test_unapproved_client_cant_force(monkeypatch):
    _patch_hub(monkeypatch)
    s, c, ws = _server(lambda *a: ("jump", {}), approved=False)
    _force(s, c, ["jump"])
    assert "not approved" in json.dumps(ws.sent)
    assert not [m for m in ws.sent if m.get("command") == "action"]


def test_a_choice_outside_the_offer_is_dropped(monkeypatch):
    _patch_hub(monkeypatch)
    s, c, ws = _server(lambda *a: ("theirs", {}))
    _force(s, c, ["jump"])
    assert not [m for m in ws.sent if m.get("command") == "action"]
    assert "didn't pick" in json.dumps(ws.sent)


def test_write_actions_need_approval_and_no_screen_means_no(monkeypatch):
    _patch_hub(monkeypatch)
    s, c, ws = _server(lambda *a: ("jump", {}), caps=("read", "write"))
    assert s.action_needs_confirm("jump")
    _force(s, c, ["jump"])                                  # no approval server running in tests
    assert "was not approved" in json.dumps(ws.sent)
    assert not [m for m in ws.sent if m.get("command") == "action"]


def test_auto_approved_writes_and_dangerous(monkeypatch):
    s, _, _ = _server(None, caps=("read", "write"), auto_writes=True)
    assert not s.action_needs_confirm("jump")
    s, _, _ = _server(None, caps=("read", "dangerous"), auto_writes=True)
    assert s.action_needs_confirm("jump")


def test_one_force_at_a_time(monkeypatch):
    _patch_hub(monkeypatch)
    s, c, ws = _server(lambda *a: ("jump", {}))
    c.forcing = True
    asyncio.run(s._handle_force(c, {"data": {"query": "q", "action_names": ["jump"]}}))
    assert "still being answered" in json.dumps(ws.sent)


# ── timeouts ──

def test_invoke_timeout_from_env_and_per_action(monkeypatch):
    monkeypatch.delenv("LUMI_SDK_INVOKE_TIMEOUT_S", raising=False)
    assert invoke_timeout() == 30
    monkeypatch.setenv("LUMI_SDK_INVOKE_TIMEOUT_S", "90")
    assert invoke_timeout() == 90
    monkeypatch.setenv("LUMI_SDK_INVOKE_TIMEOUT_S", "99999")
    assert invoke_timeout() == 300
    monkeypatch.setenv("LUMI_SDK_INVOKE_TIMEOUT_S", "abc")
    assert invoke_timeout() == 30
    assert invoke_timeout(ActionSpec("slow", "x", timeout_s=240)) == 240


def test_timeout_s_on_the_wire():
    spec = ActionSpec.from_wire({"name": "slow", "timeout_s": 120})
    assert spec.timeout_s == 120 and spec.to_wire()["timeout_s"] == 120
    assert ActionSpec.from_wire({"name": "a", "timeout_s": -3}).timeout_s is None
    assert ActionSpec.from_wire({"name": "a", "timeout_s": 5000}).timeout_s == 300
    assert "timeout_s" not in ActionSpec("plain", "x").to_wire()      # unchanged for old clients


def test_invoke_timeout_from_lumi_md(monkeypatch, tmp_path):
    from modules.harness import config
    md = tmp_path / "LUMI.md"
    md.write_text("## Rules\n- be nice\n\n## SDK\n- invoke_timeout_s: 120\n", encoding="utf-8")
    monkeypatch.setattr(config, "LUMI_MD_PATH", str(md))
    monkeypatch.delenv("LUMI_SDK_INVOKE_TIMEOUT_S", raising=False)
    assert invoke_timeout() == 120
    monkeypatch.setenv("LUMI_SDK_INVOKE_TIMEOUT_S", "45")               # .env / environment wins
    assert invoke_timeout() == 45


# ── the pip package ──

def test_sdk_imports_are_relative_and_pyproject_names_the_package():
    for f in ("__init__.py", "client.py", "actions.py"):
        src = open(os.path.join(ROOT, "sdk", f), encoding="utf-8").read()
        assert "\nfrom sdk." not in src, f
    py = open(os.path.join(ROOT, "sdk", "pyproject.toml"), encoding="utf-8").read()
    assert 'name = "lumi-sdk"' in py and '"lumi_sdk" = "."' in py and "websockets" in py
