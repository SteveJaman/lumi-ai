"""The Discord approval bridge: one decision clears the Discord DM and the Lumi card; denials become lessons."""

import pytest

from modules import discord_approval_bridge as dab
from modules import discord_approvals as da


class Clock:
    def __init__(self):
        self.t = 0.0

    def __call__(self):
        return self.t


@pytest.fixture
def rig(monkeypatch):
    monkeypatch.delenv("LUMI_DISCORD_APPROVALS", raising=False)
    posted, edited, resolved, lessons = [], [], [], []
    book = da.ApprovalBook(owner="42", clock=Clock())
    bridge = dab.Bridge("42",
                        post=lambda aid, text: posted.append((aid, text)),
                        resolve_hitl=lambda aid, dec: resolved.append((aid, dec)),
                        edit=lambda aid, text: edited.append((aid, text)),
                        book=book,
                        lesson=lambda kind, task: lessons.append((kind, task)))
    return bridge, posted, edited, resolved, lessons


def _request(bridge, aid="r1", tool="write_file", preview="write notes.md"):
    bridge.on_hitl({"type": "approval_request", "id": aid, "tool": tool, "preview": preview})


def test_a_request_is_posted_with_the_tool_and_preview(rig):
    bridge, posted, _, _, _ = rig
    _request(bridge)
    assert posted[0][0] == "r1"
    assert "`write_file`" in posted[0][1] and "write notes.md" in posted[0][1]


def test_a_discord_approve_answers_the_lumi_card_and_edits_the_dm(rig):
    bridge, _, edited, resolved, lessons = rig
    _request(bridge)
    assert bridge.book.decide("r1", "approve", "discord", user_id="42")[0]
    assert resolved == [("r1", "approve")]
    assert edited == [("r1", "Approved from Discord: `write_file`.")]
    assert lessons == []


def test_a_discord_deny_declines_the_card_and_logs_a_lesson(rig):
    bridge, _, _, resolved, lessons = rig
    _request(bridge)
    bridge.book.decide("r1", "deny", "discord", user_id="42")
    assert resolved == [("r1", "decline")]
    assert lessons == [("deny", "use write_file")]


def test_an_answer_in_lumi_clears_the_dm_without_answering_the_card_again(rig):
    bridge, _, edited, resolved, _ = rig
    _request(bridge)
    bridge.on_hitl({"type": "approval_resolved", "id": "r1", "tool": "write_file", "decision": "approve"})
    assert resolved == []                                   # the card was already answered
    assert edited == [("r1", "Approved in Lumi: `write_file`.")]


def test_the_echo_of_a_discord_decision_does_not_answer_twice(rig):
    bridge, _, _, resolved, _ = rig
    _request(bridge)
    bridge.book.decide("r1", "approve", "discord", user_id="42")
    bridge.on_hitl({"type": "approval_resolved", "id": "r1", "tool": "write_file", "decision": "approve"})
    assert resolved == [("r1", "approve")]


def test_a_lumi_denial_is_logged_but_does_not_touch_the_card(rig):
    bridge, _, _, resolved, lessons = rig
    _request(bridge)
    bridge.on_hitl({"type": "approval_resolved", "id": "r1", "tool": "write_file", "decision": "decline"})
    assert resolved == []
    assert lessons == [("deny", "use write_file")]


def test_a_timeout_expires_the_dm_and_logs_a_lesson(rig):
    bridge, _, edited, resolved, lessons = rig
    _request(bridge)
    bridge.on_hitl({"type": "approval_expired", "id": "r1"})
    assert resolved == []
    assert edited[0][1].startswith("Expired:")
    assert lessons == [("deny", "use write_file")]


def test_a_non_owner_tap_changes_nothing(rig):
    bridge, _, edited, resolved, _ = rig
    _request(bridge)
    ok, why = bridge.book.decide("r1", "approve", "discord", user_id="999")
    assert not ok and "owner" in why
    assert resolved == [] and edited == []
    assert bridge.book.pending()


def test_a_card_without_an_id_is_ignored(rig):
    bridge, posted, _, _, _ = rig
    bridge.on_hitl({"type": "approval_request", "tool": "x"})
    assert posted == []


def test_the_switch_and_the_owner_gate(monkeypatch):
    monkeypatch.delenv("LUMI_DISCORD_APPROVALS", raising=False)
    assert dab.enabled("42") is True
    assert dab.enabled("") is False                       # no owner, nothing sent anywhere
    monkeypatch.setenv("LUMI_DISCORD_APPROVALS", "0")
    assert dab.enabled("42") is False


def test_a_broken_lesson_write_does_not_block_the_decision(monkeypatch):
    posted, resolved = [], []

    def boom(kind, task):
        raise RuntimeError("disk full")

    book = da.ApprovalBook(owner="42", clock=Clock())
    bridge = dab.Bridge("42", post=lambda a, t: posted.append(a),
                        resolve_hitl=lambda a, d: resolved.append((a, d)), book=book, lesson=boom)
    _request(bridge)
    bridge.book.decide("r1", "deny", "discord", user_id="42")
    assert resolved == [("r1", "decline")]
