"""Lux (modules/shadow.py, LUX.md)."""

import asyncio
import queue
import types
from pathlib import Path

import pytest

from modules import shadow
from modules.llm_providers import LLMResponse

ROOT = Path(__file__).resolve().parent.parent


@pytest.fixture
def state(tmp_path, monkeypatch):
    monkeypatch.setattr(shadow, "STATE_PATH", str(tmp_path / "shadow_state.json"))
    monkeypatch.setenv("LUMI_SHADOW", "1")
    monkeypatch.setenv("LUMI_SHADOW_INTERJECT", "1")
    pushed = []
    monkeypatch.setitem(shadow._hooks, "push", pushed.append)
    monkeypatch.setitem(shadow._hooks, "vts", None)
    shadow._last_interjection["at"] = 0.0
    return pushed


def test_commands_switch_and_save(state):
    assert "is on" in shadow.command("_on") and shadow.active()
    assert state[-1] == {"type": "shadow_state", "active": True, "voice": False, "mode": "shadow"}
    assert "off" in shadow.command("_off") and not shadow.active()
    assert "Lux is off" in shadow.command("")
    assert "own voice" in shadow.command("voice " + "a" * 32) and shadow.voice_id() == "a" * 32
    assert "couldn't find" in shadow.command("voice nobody-by-that-name")
    assert "Lumi's voice" in shadow.command("voice off") and shadow.voice_id() == ""


def test_chat_prompt_swaps_but_agent_prompt_does_not(state):
    import constants
    lumi = constants.get_chat_system_prompt()
    shadow.set_active(True)
    swapped = constants.get_chat_system_prompt()
    assert swapped.startswith("# Lux") and "{host}" not in swapped
    assert "never actually hurt" in swapped                    # the act has limits
    assert constants.get_chat_system_prompt(agent=True) != swapped
    shadow.set_active(False)
    assert constants.get_chat_system_prompt() == lumi


def test_off_switch_wins(state, monkeypatch):
    shadow.set_active(True)
    monkeypatch.setenv("LUMI_SHADOW", "0")
    assert not shadow.active()


def test_interjection_rules(state):
    s = dict(shadow.DEFAULTS)
    assert shadow.should_interject(s, now=1000, roll=0.01, gaming=False, cloud=False)
    assert not shadow.should_interject(s, now=1000, roll=0.2, gaming=False, cloud=False)       # 5%
    assert not shadow.should_interject({**s, "active": True}, 1000, 0.01, False, False)        # she's already talking
    assert not shadow.should_interject(s, 1000, 0.01, gaming=True, cloud=False)
    assert not shadow.should_interject(s, 1000, 0.01, gaming=False, cloud=True)
    shadow._last_interjection["at"] = 950
    assert not shadow.should_interject(s, 1000, 0.01, False, False)                            # cooldown


def test_interjection_speaks_in_her_own_voice_on_the_same_model(state):
    shadow.set_voice("b" * 32)
    seen = []
    signals = types.SimpleNamespace(history=[], tts_queue=queue.Queue(), gaming_mode=False)

    def chat(messages):
        seen.append(messages)
        return LLMResponse(content='Lux: "Oh look, the good one is being helpful again. Gross." And more.')

    started = shadow.maybe_interject(signals, "qwen2.5:7b-instruct", "Here's your recipe.", "recipe?",
                                     chat_fn=chat, roll=0.0, now=10_000, block=True)
    assert started
    line = signals.tts_queue.get_nowait()
    assert line == "Oh look, the good one is being helpful again." and line.reference_id == "b" * 32
    assert signals.history[-1]["source"] == "shadow" and signals.history[-1]["speaker"] == "shadow"
    assert "Lux" in seen[0][0]["content"]
    assert not shadow.maybe_interject(signals, "m", "Something went wrong talking to my own model", "x",
                                      chat_fn=chat, roll=0.0, now=99_999)


def test_tts_uses_the_lines_voice():
    from modules import tts as tts_mod
    t = tts_mod.TTS.__new__(tts_mod.TTS)
    t._voice_override = "c" * 32
    assert t._reference_for("hello") == "c" * 32


def test_island_switch_is_this_pc_only(state, monkeypatch):
    handlers, sent = {}, []

    async def send(ws, msg):
        sent.append(msg)
    shadow.install(lambda t, fn: handlers.__setitem__(t, fn), send, state.append)
    monkeypatch.setattr(shadow, "_is_remote", lambda ws: ws == "phone")
    asyncio.run(handlers["shadow_set"]("phone", {"id": 1, "active": True}))
    assert "error" in sent[-1] and not shadow.active()
    asyncio.run(handlers["shadow_set"]("pc", {"id": 2, "active": True}))
    assert sent[-1]["active"] is True and shadow.active()
    asyncio.run(handlers["shadow_get"]("phone", {"id": 3}))
    assert sent[-1] == {"type": "shadow_state", "active": True, "voice": False, "mode": "shadow", "id": 3}


def test_island_has_the_switch_and_the_look():
    src = ROOT / "island" / "src"
    assert 'id="shadow-on"' in (src / "index.html").read_text(encoding="utf-8")
    js = (src / "island.js").read_text(encoding="utf-8")
    assert "req('shadow_set'" in js and "req('shadow_get')" in js and "'pet-shadow'" in js
    assert "html.shadow" in (src / "island.css").read_text(encoding="utf-8")
    assert ".pet.shadow" in (src / "pet.css").read_text(encoding="utf-8")


def test_lux_has_her_own_past_and_lumi_knows_about_her():
    from modules.prompter import _PAST_QUERY
    block = shadow.lore_block("Ant")
    assert "YOUR PAST" in block and "Ledger" in block and "{host}" not in block
    assert _PAST_QUERY.search("how did you meet your sister?")
    assert "little sister" in shadow.persona_prompt("Ant").lower()
    from constants import get_backstory_block
    assert "Little Sister" in get_backstory_block("Ant")
