"""The runtime-state feed is wired to the things that really happen (approvals, stop, tools), both
interfaces use it, and the retired local-version labels are gone from them."""
import asyncio
import json
import re
from pathlib import Path

import pytest

from modules import agent_tracker, automation_stop, hitl_server, runtime_state as rs

ROOT = Path(__file__).resolve().parent.parent


@pytest.fixture(autouse=True)
def fresh(monkeypatch):
    monkeypatch.setattr(rs, "state", rs.RuntimeState())
    monkeypatch.setattr(agent_tracker, "tracker", agent_tracker.AgentTracker())
    yield
    automation_stop.reset_flag()


def _ids():
    return [s["id"] for s in rs.snapshot()["stages"]]


# ---- the backend events that feed the trail --------------------------------------------------------------
def test_an_approval_card_shows_awaiting_approval_while_open_and_clears_after():
    rs.begin("typed")
    srv = hitl_server.HITLServer(port=0)
    seen = {}

    async def fake_ask(tool, preview, timeout, agent):
        seen["during"] = rs.snapshot()
        return True

    srv._ask = fake_ask
    assert asyncio.run(srv.request_approval("write_file", "{}", 1)) is True
    assert seen["during"]["approval"] is True and "approval" in [s["id"] for s in seen["during"]["stages"]]
    assert rs.snapshot()["approval"] is False


def test_an_approval_that_raises_still_clears_the_pending_flag():
    rs.begin("typed")
    srv = hitl_server.HITLServer(port=0)

    async def boom(*a):
        raise RuntimeError("ui died")

    srv._ask = boom
    with pytest.raises(RuntimeError):
        asyncio.run(srv.request_approval("run_command", "{}", 1))
    assert rs.snapshot()["approval"] is False


def test_the_kill_switch_cancels_the_current_turn():
    rs.begin("voice")
    rs.stage("planning", route="agent")
    automation_stop.halt("Ctrl+Alt+M")
    snap = rs.snapshot()
    assert snap["outcome"] == "cancelled" and _ids()[-1] == "cancelled"
    assert snap["stages"][-1]["detail"] == "Ctrl+Alt+M"


def test_tools_map_to_the_stage_the_user_would_name():
    assert rs.stage_for_tool("browser_firefox_video")[0] == "firefox"
    assert rs.stage_for_tool("browse_url")[0] == "browser"
    assert rs.stage_for_tool("capture_screen_context")[0] == "screen"
    assert rs.stage_for_tool("vision_click")[0] == "desktop"
    assert rs.stage_for_tool("read_file")[0] == "executing"


def test_tool_stages_carry_only_the_tool_name_never_arguments():
    rs.begin("typed")
    rs.stage(*rs.stage_for_tool("browser_firefox_open"), tool="browser_firefox_open")
    snap = rs.snapshot()
    assert snap["tool"] == "browser_firefox_open"
    assert "http" not in json.dumps(snap)


def test_a_status_subscriber_receives_the_snapshot_the_island_sends(monkeypatch):
    sent = []
    srv = hitl_server.HITLServer(port=0)
    monkeypatch.setattr(srv, "broadcast_threadsafe", sent.append)
    rs.subscribe(lambda snap: srv.broadcast_threadsafe({"type": "runtime_state", **snap}))
    rs.begin("typed")
    rs.stage("intent", "pause", route="command")
    assert sent[-1]["type"] == "runtime_state" and sent[-1]["route"] == "command"
    assert [s["id"] for s in sent[-1]["stages"]] == ["intent"]


# ---- the interfaces ---------------------------------------------------------------------------------------
def _read(path):
    return (ROOT / path).read_text(encoding="utf-8")


def test_the_web_app_has_no_manual_agent_mode_button():
    app = _read("web/app.js")
    assert "agent-chip" not in app and "toggleAgentMode" not in app and "Agent mode: " not in app
    assert 'id="activity"' in app and "applyRuntime" in app
    assert "/api/agent/toggle" not in app


def test_the_island_legend_and_card_name_no_retired_local_models():
    html, css, pipe = _read("island/src/index.html"), _read("island/src/island.css"), _read("island/src/pipeline.js")
    for label in ("Haiku", "Sonnet", "Opus · deep"):
        assert label not in html
    assert not re.search(r"\.lg\.(haiku|sonnet|opus)|\.b-(haiku|sonnet|opus)", css)
    assert "} tier`" not in pipe and "tier`" not in pipe
    assert 'id="pipe-legend"' in html and 'id="run-trail"' in html


def test_the_island_drops_stale_runtime_messages_and_clears_on_disconnect():
    js = _read("island/src/island.js")
    assert "msg.seq < runtimeSeq" in js
    assert "runtimeSeq = -1" in js                       # a new connection starts from the backend's state
    assert re.search(r"onclose[\s\S]{0,400}runtime = null", js)


def test_the_legend_comes_from_the_backend_not_a_fixed_list():
    js = _read("island/src/island.js")
    assert "model_name" in js and "runtime.model" in js


def test_the_status_api_carries_the_same_runtime_snapshot():
    src = _read("modules/socketIO.py")
    assert '"runtime":      runtime_state.snapshot(signals)' in src
    assert 'runtime_state.subscribe(lambda snap: self._broadcast_event("runtime_state", snap))' in src


def test_claude_code_is_gated_on_an_agent_turn_not_the_manual_toggle():
    src = _read("modules/prompter.py")
    assert "switched on in Lumi's web app" not in src
    assert 'getattr(self, "_handoff_turn", False) or self._driver == "plan"' in src
    assert "if self.agent_mode_enabled and claude_code.available()" not in src
