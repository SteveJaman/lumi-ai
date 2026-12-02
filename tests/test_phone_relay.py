"""Phone relay (modules/phone_relay.py): ntfy pushes and single-use Allow/Deny tokens. No network."""
import json

import pytest

from modules import phone_relay
from modules.hitl_server import can_always_allow


class Clock:
    def __init__(self):
        self.t = 1_000_000.0

    def __call__(self):
        return self.t


@pytest.fixture
def relay(monkeypatch):
    sent, resolved, replies = [], [], []
    clock = Clock()
    # run sends inline instead of on a thread
    monkeypatch.setattr(phone_relay.PhoneRelay, "_send", lambda self, p: sent.append({"topic": self.topic, **p}))
    monkeypatch.setattr(phone_relay.PhoneRelay, "_start_polling", lambda self: None)
    r = phone_relay.PhoneRelay("lumi-secret-topic-xyz", server="https://ntfy.example",
                               get=lambda url: "\n".join(replies), idle=lambda: 600,
                               resolve=lambda rid, d: resolved.append((rid, d)),
                               can_answer=can_always_allow, clock=clock)
    r.sent, r.resolved, r.replies, r.clk = sent, resolved, replies, clock
    return r


def _tokens(push):
    return {a["label"]: a["body"].split()[1] for a in push.get("actions", [])}


def test_finish_ping_only_when_away(relay):
    assert relay.on_feed_event("run_finished", {"reason": "task_complete", "text": "Booked it."})
    assert relay.sent[-1]["title"] == "Lumi: Done" and relay.sent[-1]["message"] == "Booked it."
    assert relay.on_feed_event("run_finished", {"reason": "turn_complete"}) is None
    relay.idle = lambda: 30
    assert relay.on_feed_event("run_finished", {"reason": "model_stalled"}) is None
    assert len(relay.sent) == 1


def test_approval_with_buttons_and_no_arguments(relay):
    push = relay.on_approval({"type": "approval_request", "id": "r1", "tool": "spotify_play",
                              "preview": '{"secret": "do-not-send"}'})
    assert set(_tokens(push)) == {"Allow", "Deny"}
    assert "do-not-send" not in json.dumps(relay.sent)                 # arguments never leave the PC
    assert push["actions"][0]["url"] == "https://ntfy.example/lumi-secret-topic-xyz-reply"


@pytest.mark.parametrize("tool", ["run_command", "write_file", "run_in_terminal", "send_email", "ask_claude_code"])
def test_dangerous_tools_are_notify_only(relay, tool):
    push = relay.on_approval({"type": "approval_request", "id": "r1", "tool": tool})
    assert "actions" not in push and relay.pending() == 0


def test_allow_is_single_use_and_kills_sibling(relay):
    toks = _tokens(relay.on_approval({"type": "approval_request", "id": "r1", "tool": "spotify_play"}))
    assert relay.handle_reply(f"allow {toks['Allow']}") == "approve"
    assert relay.resolved == [("r1", "approve")]
    assert relay.handle_reply(f"allow {toks['Allow']}") is None          # replay
    assert relay.handle_reply(f"deny {toks['Deny']}") is None            # the other button died too
    assert relay.resolved == [("r1", "approve")]


def test_tokens_expire_and_drop_on_resolve(relay):
    toks = _tokens(relay.on_approval({"type": "approval_request", "id": "r1", "tool": "spotify_play"}))
    relay.clk.t += phone_relay.TOKEN_TTL_S + 1
    assert relay.handle_reply(f"deny {toks['Deny']}") is None and relay.pending() == 0
    toks = _tokens(relay.on_approval({"type": "approval_request", "id": "r2", "tool": "spotify_play"}))
    relay.on_approval({"type": "approval_resolved", "id": "r2"})
    assert relay.handle_reply(f"allow {toks['Allow']}") is None and relay.resolved == []


@pytest.mark.parametrize("junk", ["", "allow", "allow short", "approve " + "a" * 20, "allow " + "a" * 20 + " extra"])
def test_junk_replies_ignored(relay, junk):
    relay.on_approval({"type": "approval_request", "id": "r1", "tool": "spotify_play"})
    assert relay.handle_reply(junk) is None and relay.resolved == []


def test_poll_once_reads_ntfy_json(relay):
    toks = _tokens(relay.on_approval({"type": "approval_request", "id": "r9", "tool": "spotify_play"}))
    relay.replies += [json.dumps({"event": "open"}), "not json",
                      json.dumps({"event": "message", "time": 1_000_050, "message": f"deny {toks['Deny']}"})]
    assert relay.poll_once() == 1 and relay.resolved == [("r9", "decline")]
    assert relay._since == 1_000_050


def test_not_away_no_approval_ping(relay):
    relay.idle = lambda: 10
    assert relay.on_approval({"type": "approval_request", "id": "r1", "tool": "spotify_play"}) is None


def test_topic_never_guessable(tmp_path, monkeypatch):
    state = str(tmp_path / "phone.json")
    for weak in ["", "lumi-agent", "short"]:
        monkeypatch.setenv("NTFY_TOPIC", weak)
        t = phone_relay.topic(state)
        assert t.startswith("lumi-") and len(t) >= 24
    assert phone_relay.topic(state) == t                                 # saved, stable
    monkeypatch.setenv("NTFY_TOPIC", "my-own-long-private-topic")
    assert phone_relay.topic(state) == "my-own-long-private-topic"


def test_disabled_by_default(monkeypatch):
    monkeypatch.delenv("LUMI_PHONE_NOTIFY", raising=False)
    assert not phone_relay.enabled()
    monkeypatch.setenv("LUMI_PHONE_NOTIFY", "1")
    assert phone_relay.enabled()
