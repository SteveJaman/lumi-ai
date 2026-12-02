"""Session-only "Always allow" and approval observers (modules/hitl_server.py), with a fake
approver UI instead of a websocket."""
import asyncio

import pytest

from modules import agent_tracker, hitl_server


@pytest.fixture(autouse=True)
def fresh_tracker(monkeypatch):
    monkeypatch.setattr(agent_tracker, "tracker", agent_tracker.AgentTracker())


def make_server(answer):
    """A server whose only approver answers every request with `answer` (or nothing)."""
    srv = hitl_server.HITLServer(port=0)
    seen, observed = [], []

    def send(payload):
        seen.append(payload)
        if payload["type"] == "approval_request" and answer:
            asyncio.get_running_loop().call_soon(srv._handle_approval, {"id": payload["id"], "decision": answer})
    srv.add_approver(send, lambda: 1)
    srv.add_observer(observed.append)
    return srv, seen, observed


def ask(srv, tool, timeout=2):
    return asyncio.run(srv.request_approval(tool, "{}", timeout))


def test_always_allow_skips_later_prompts():
    srv, seen, observed = make_server("always")
    assert ask(srv, "spotify_play") is True
    assert srv.always_allowed() == ["spotify_play"]
    assert seen[0]["can_always"] is True
    n = len(seen)
    srv._approvers[0] = (lambda p: pytest.fail("should not ask again"), lambda: 1)
    assert ask(srv, "spotify_play") is True and len(seen) == n
    assert observed[-1]["always"] is True


@pytest.mark.parametrize("tool", sorted(hitl_server.NEVER_ALWAYS_ALLOW))
def test_always_is_refused_for_dangerous_tools(tool):
    srv, seen, _ = make_server("always")
    assert ask(srv, tool, timeout=0.3) is False            # forged "always" ignored -> times out
    assert seen[0]["can_always"] is False and srv.always_allowed() == []


def test_always_allowed_list_never_includes_dangerous_even_if_injected():
    srv, seen, _ = make_server(None)
    srv._always.add("run_command")
    assert ask(srv, "run_command", timeout=0.2) is False    # still asks (and times out)
    assert seen and seen[0]["type"] == "approval_request"


def test_approve_and_decline_unchanged():
    assert ask(make_server("approve")[0], "spotify_play") is True
    assert ask(make_server("decline")[0], "spotify_play") is False
    srv, _, _ = make_server("approve")
    ask(srv, "spotify_play")
    assert srv.always_allowed() == []                      # plain approve is one-time


def test_observers_see_request_and_result():
    srv, _, observed = make_server("decline")
    ask(srv, "spotify_play")
    assert [o["type"] for o in observed] == ["approval_request", "approval_resolved"]
    assert observed[1]["decision"] == "decline" and observed[1]["tool"] == "spotify_play"


def test_forget_always():
    srv, _, _ = make_server("always")
    ask(srv, "spotify_play")
    srv.forget_always("spotify_play")
    assert srv.always_allowed() == []


def test_can_always_allow():
    assert hitl_server.can_always_allow("spotify_play")
    assert not hitl_server.can_always_allow("")
    for risky in ["find_local_deals", "capture_screen_context", "github_delete_repo", "slack_send_message",
                  "fs_write", "Shell_Exec"]:
        assert not hitl_server.can_always_allow(risky), risky
