"""Duo (modules/duo.py): Lumi and Lux in one conversation."""

import asyncio
import queue
import types
from pathlib import Path

import pytest

from modules import duo, gaming_mode, island_bridge, room_manager, shadow, stage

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
    duo.director.SCENE.reset()
    monkeypatch.setattr(duo.director, "USED_PATH", str(tmp_path / "topics.json"))
    # These tests are about who speaks when; every line is a plain reply here
    # (turn types and pacing: tests/test_duo_pacing.py).
    monkeypatch.setattr(room_manager.RoomState, "decide_turn_type",
                        lambda self, speaker, roll=None, now=None: room_manager.REPLY)
    s = types.SimpleNamespace(history=[{"role": "user", "content": "hi both"}], tts_queue=queue.Queue(),
                              AI_speaking=False, speech_epoch=0, save_history=lambda: None)
    s.tts_queue.empty = lambda: True             # nothing drains the queue in a test
    return s


def fake_chat(lines):
    it = iter(lines)
    seen = []

    def chat(messages):
        seen.append(messages)
        return types.SimpleNamespace(content=next(it))
    return chat, seen


def test_modes_are_exclusive(sig):
    assert shadow.mode() == "duo" and not shadow.active()
    shadow.set_active(True)
    assert shadow.mode() == "shadow" and not shadow.duo_on()
    assert stage.set_shadow(mode="lumi") == "Just Lumi." and shadow.mode() == "lumi"
    with pytest.raises(ValueError):
        shadow.set_mode("both")


def test_shadow_answers_lumi_and_lumi_may_come_back(sig):
    chat, seen = fake_chat(["Lux: how sweet. disgusting.", "Lumi: go back to your basement."])
    assert duo.after_reply(sig, "m", "Hi! Good to see you.", chat_fn=chat, roll=0.0, block=True)
    said = sig.history[1:]
    assert [(m.get("speaker"), m["content"]) for m in said] == [
        ("shadow", "how sweet. disgusting."), (None, "go back to your basement.")]
    assert "[Lux]: how sweet." in seen[1][1]["content"]              # Lumi heard who said it
    first, _, second = (sig.tts_queue.get() for _ in range(3))      # her line goes out a sentence at a time
    assert first.speaker == "shadow" and second.speaker == "lumi"


def test_off_outside_duo_and_stops_when_you_speak(sig):
    chat, _ = fake_chat(["one", "two", "three"])
    shadow.set_mode("lumi")
    assert not duo.after_reply(sig, "m", "Hello.", chat_fn=chat, block=True)
    shadow.set_mode("duo")

    def interrupting(messages):
        sig.history.append({"role": "user", "content": "wait"})
        return types.SimpleNamespace(content="a late line")
    duo.after_reply(sig, "m", "Hello.", chat_fn=interrupting, roll=0.9, block=True)
    assert [m["content"] for m in sig.history if m["role"] == "assistant"] == []


def test_banter_switches_to_duo_and_both_speak_their_mind(sig):
    shadow.set_mode("lumi")
    chat, _ = fake_chat(["Cats own the house.", "Dogs earn their keep.", "Fish judge everybody quietly.",
                         "Parrots would sell your secrets."])
    assert duo.banter(sig, "m", "cats", lines=4, chat_fn=chat, block=True) == ""
    assert shadow.mode() == "duo"
    said = [duo.speaker_of(m) for m in sig.history[1:]]
    assert len(said) == 4 and set(said) == {"lumi", "shadow"}       # nobody has a fixed turn
    assert duo.director.SCENE.active()
    assert duo.banter(sig, "m", "stop") == "Alright, break it up." and not duo.director.SCENE.active()


def test_addressing_cleaning_and_labels(sig):
    assert duo.addressed_to_shadow("shadow, what do you think?") and duo.addressed_to_shadow("Hey Lux!") and duo.addressed_to_shadow("Hey Shadow Lumi!")
    assert not duo.addressed_to_shadow("shadows look nice today") and not duo.addressed_to_shadow("hi lumi")
    assert duo.clean("Lumi: Fine.\nLux: no it isn't", "lumi", "Ant") == "Fine."
    from modules.prompter import _label_duo_message
    msg = {"role": "assistant", "content": "mwahaha", "source": "duo", "speaker": "shadow"}
    expanded = dict(msg)
    assert _label_duo_message(expanded, msg) == "user" and "Lux, your little sister" in expanded["content"]
    assert island_bridge.shape(1, msg)["speaker"] == "shadow"


def test_shadow_turn_and_island_mode(sig, monkeypatch):
    chat, _ = fake_chat(["you rang?"])
    assert duo.shadow_turn(sig, "m", chat_fn=chat) == "you rang?"
    assert sig.history[-1]["speaker"] == "shadow"
    handlers, sent = {}, []

    async def send(ws, m):
        sent.append(m)
    shadow.install(lambda n, f: handlers.__setitem__(n, f), send, None)
    monkeypatch.setattr(shadow, "_is_remote", lambda ws: False)
    asyncio.run(handlers["shadow_set"]("pc", {"id": 1, "mode": "shadow"}))
    assert sent[-1]["mode"] == "shadow" and shadow.active()


def test_clients_have_the_switch():
    app = (ROOT / "web" / "app.js").read_text(encoding="utf-8")
    assert 'id="duo-bar"' in app and "setupDuoBar()" in app and "from-shadow" in app
    assert "lumi-stage-part" in (ROOT / "web" / "stage_page.js").read_text(encoding="utf-8")
    assert 'id="duo-seg"' in (ROOT / "island" / "src" / "index.html").read_text(encoding="utf-8")


def test_her_finished_reply_keeps_her_name(sig):
    from modules.prompter import _clean_reply, _label_duo_message, _reply_entry
    entry = _reply_entry("mean is my middle name.", True)
    assert island_bridge.shape(1, entry)["speaker"] == "shadow"
    assert "speaker" not in _reply_entry("hi.", False)
    assert _clean_reply("Lux: fine.") == "fine."
    shadow.set_mode("lumi")                              # back to Lumi: the line stays hers, not Lumi's own
    assert _label_duo_message(dict(entry), entry) == "user"


def test_addressed_reply_is_posted_once(sig, monkeypatch):
    import asyncio
    from modules.prompter import Prompter

    async def look(text):
        return None, None
    me = types.SimpleNamespace(
        signals=sig, _route_and_look_up=look, _note_route=lambda req: None, _code_heavy_reason=lambda t: None,
        conversational_request=lambda t, tier=None: {"tier": None, "model": "m"}, _reply_posted=False)
    monkeypatch.setattr(duo, "say", lambda *a, **k: "you rang?")
    out = asyncio.run(Prompter.run_conversational(me, "lux, you there?"))
    assert out == "you rang?" and me._reply_posted
    assert [m["content"] for m in sig.history if m.get("speaker") == "shadow"] == ["you rang?"]
