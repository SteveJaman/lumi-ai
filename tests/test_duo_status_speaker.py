"""Duo: the thinking indicator names whoever is generating (Lux on her turns, Lumi on hers)."""

import queue
import types
from pathlib import Path

import pytest

from modules import duo, gaming_mode, room_manager, shadow, socketIO
from modules.hitl_server import HITLServer

ROOT = Path(__file__).resolve().parent.parent


@pytest.fixture
def sig(tmp_path, monkeypatch):
    monkeypatch.setattr(shadow, "STATE_PATH", str(tmp_path / "shadow_state.json"))
    monkeypatch.setitem(shadow._hooks, "push", None)
    monkeypatch.setitem(shadow._hooks, "vts", None)
    monkeypatch.setenv("LUMI_SHADOW", "1")
    monkeypatch.setattr(gaming_mode, "is_enabled", lambda: False)
    shadow.set_mode("duo")
    monkeypatch.setattr(room_manager, "ROOM", room_manager.RoomState())
    monkeypatch.setattr(room_manager.RoomState, "decide_turn_type",
                        lambda self, speaker, roll=None, now=None: room_manager.REPLY)
    s = types.SimpleNamespace(history=[{"role": "user", "content": "hi both"}], tts_queue=queue.Queue(),
                              AI_speaking=False, AI_thinking=False, AI_tool="", duo_thinking="",
                              speech_epoch=0, save_history=lambda: None)
    s.tts_queue.empty = lambda: True
    return s


def _capture(sig, who_seen):
    def chat(messages):
        who_seen.append((sig.duo_thinking, socketIO._thinking_speaker(sig),
                         HITLServer.status_message(sig).get("speaker")))
        return types.SimpleNamespace(content="a line")
    return chat


@pytest.mark.parametrize("speaker,expected", [("shadow", "shadow"), ("lumi", "lumi")])
def test_generation_names_who_is_writing(sig, speaker, expected):
    seen = []
    duo.say(speaker, sig, "m", "say something", _capture(sig, seen))
    assert seen == [(expected, expected, expected)]
    assert sig.duo_thinking == ""                       # idle again afterwards
    assert socketIO._thinking_speaker(sig) == ""


def test_shadow_interjection_names_lux(sig):
    seen = []
    shadow._interject(sig, "m", "Hi!", "hello", {"voice": ""}, chat_fn=_capture(sig, seen))
    assert seen == [("shadow", "shadow", "shadow")]
    assert sig.duo_thinking == ""


def test_plain_reply_speaker_follows_lux_switch(sig):
    sig.AI_thinking = True
    shadow.set_mode("lumi")
    assert socketIO._thinking_speaker(sig) == "lumi"
    shadow.set_mode("shadow")
    assert socketIO._thinking_speaker(sig) == "shadow"
    sig.AI_thinking = False
    assert socketIO._thinking_speaker(sig) == ""


def test_web_indicator_uses_thinking_speaker():
    js = (ROOT / "web" / "app.js").read_text(encoding="utf-8")
    assert "thinking_speaker" in js
    body = js[js.index("function updateTypingIndicator"):]
    body = body[:body.index("_thinkingBubbleEl = div")] if "_thinkingBubbleEl = div" in body else body[:4000]
    assert "thinkLux ? 'Lux' : 'Lumi'" in body
    assert "name.textContent = 'Lumi'" not in body
