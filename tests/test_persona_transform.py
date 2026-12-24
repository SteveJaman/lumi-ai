"""v1.2 soul container: persona_registry.persona_transform (pre_prompt / post_response).

The snapshot in tests/fixtures/persona_transform_snapshot.json was captured from the Duo and
chat code before the per-persona branches moved behind the hook, with each sister's base
prompt stubbed (so editing LUMI.md / LUX.md doesn't move it). Regenerate it only for a change
that means to alter what the model sees:
    LUMI_WRITE_PERSONA_SNAPSHOT=1 python -m pytest tests/test_persona_transform.py -k snapshot
"""
import json
import os
import time
import types
from pathlib import Path

import pytest

import constants
from modules import duo, perception, persona_registry as reg, prompter, room_manager, shadow

SNAPSHOT = Path(__file__).resolve().parent / "fixtures" / "persona_transform_snapshot.json"
HOST = "Anthony"


@pytest.fixture(autouse=True)
def _fresh_chains():
    reg.reset_transforms()
    yield
    reg.reset_transforms()


@pytest.fixture
def stub_bases(monkeypatch):
    monkeypatch.setattr(shadow, "persona_prompt", lambda host: f"LUX BASE for {host}")
    monkeypatch.setattr(constants, "build_chat_system_prompt",
                        lambda host=None, profile_dict=None, examples=True: f"LUMI BASE for {host} ex={examples}")
    monkeypatch.setattr(duo, "_host", lambda: HOST)
    monkeypatch.setattr(constants, "build_duo_card", lambda host=None, profile_dict=None: f"LUMI BASE for {host}")
    constants.invalidate_prompt_cache()
    monkeypatch.setattr(constants, "build_system_prompt", lambda host=None: "FULL")
    yield
    constants.invalidate_prompt_cache()


# ---- the hook itself ----
def test_every_persona_has_both_default_chains():
    for pid in reg.ids():
        assert reg.transforms(pid, "pre_prompt") == list(reg.DEFAULTS["pre_prompt"])
        assert reg.transforms(pid, "post_response") == list(reg.DEFAULTS["post_response"])


def test_unknown_stage_is_refused():
    with pytest.raises(ValueError):
        reg.persona_transform("lumi", "mid_prompt", {})
    with pytest.raises(ValueError):
        reg.register_transform("lumi", "later", lambda e, p: p)


def test_speaker_keys_reach_the_same_persona(stub_bases):
    assert reg.persona_transform("shadow", "pre_prompt", {"host": HOST})["system"] == "LUX BASE for Anthony"
    assert reg.persona_transform("lux", "pre_prompt", {"host": HOST})["system"] == "LUX BASE for Anthony"
    assert reg.persona_transform("", "pre_prompt", {"host": HOST})["system"] == "LUMI BASE for Anthony"


def test_payload_is_copied_not_changed():
    payload = {"text": "Lux: [glancing] hi", "labels": True, "tags": True}
    out = reg.persona_transform("lux", "post_response", payload)
    assert payload == {"text": "Lux: [glancing] hi", "labels": True, "tags": True}
    assert out["text"] == " hi"


def test_pre_prompt_keeps_a_given_prompt_and_adds_memory_after_it(stub_bases):
    out = reg.persona_transform("lux", "pre_prompt", {"host": HOST, "system": "S", "memory_block": "M"})
    assert out["system"] == "S\n\nM"
    assert reg.persona_transform("lux", "pre_prompt", {"host": HOST, "system": "S", "memory_block": ""})["system"] == "S"


def test_lore_is_her_own_past(monkeypatch):
    monkeypatch.setattr(shadow, "lore_block", lambda host: f"LUX PAST {host}")
    monkeypatch.setattr(constants, "get_backstory_block", lambda host_name=None: "LUMI PAST")
    assert reg.persona_transform("lux", "pre_prompt", {"host": HOST, "system": "", "want_lore": True})["lore_block"] == "LUX PAST Anthony"
    assert reg.persona_transform("lumi", "pre_prompt", {"host": HOST, "system": "", "want_lore": True})["lore_block"] == "LUMI PAST"
    assert "lore_block" not in reg.persona_transform("lumi", "pre_prompt", {"host": HOST, "system": ""})


def test_post_response_labels_are_per_persona():
    def run(pid, text):
        return reg.persona_transform(pid, "post_response", {"text": text, "labels": True})["text"]
    assert run("lux", "[Lux]: as if.") == "as if."
    assert run("lux", "Shadow Lumi: no.") == "no."
    assert run("lux", "Lumi: mine.") == "Lumi: mine."          # her sister's label is not hers to drop
    assert run("lumi", "**Lumi**: yes.") == "yes."
    assert run("lumi", "Lux: no.") == "Lux: no."


def test_post_response_emotion_tags():
    out = reg.persona_transform("lumi", "post_response", {"text": "[happy] hi [glancing] [sighing] ok", "tags": True})
    assert out["text"] == "[happy] hi  [sighing] ok"
    assert out["emotions"] == ["happy", "sighing"]
    untouched = reg.persona_transform("lumi", "post_response", {"text": "[glancing] hi"})
    assert untouched["text"] == "[glancing] hi" and "emotions" not in untouched


def test_registered_step_runs_for_that_persona_only():
    def shout(entry, p):
        p["text"] = p["text"].upper()
        return p
    reg.register_transform("lux", "post_response", shout)
    reg.register_transform("lux", "post_response", shout)           # once only
    assert reg.transforms("lux", "post_response").count(shout) == 1
    assert reg.persona_transform("lux", "post_response", {"text": "hi"})["text"] == "HI"
    assert reg.persona_transform("lumi", "post_response", {"text": "hi"})["text"] == "hi"
    reg.unregister_transform("lux", "post_response", shout)
    assert reg.persona_transform("lux", "post_response", {"text": "hi"})["text"] == "hi"


def test_first_step_runs_before_the_defaults(stub_bases):
    reg.register_transform("lumi", "pre_prompt", lambda e, p: {**p, "system": "MINE"}, first=True)
    assert reg.persona_transform("lumi", "pre_prompt", {"host": HOST})["system"] == "MINE"


def test_a_broken_step_is_skipped(capsys):
    def boom(entry, p):
        raise RuntimeError("nope")
    reg.register_transform("lumi", "post_response", boom, first=True)
    out = reg.persona_transform("lumi", "post_response", {"text": "[x] hi", "tags": True})
    assert out["text"] == " hi"
    assert "boom failed: RuntimeError" in capsys.readouterr().out


def test_a_slow_chain_is_logged(capsys):
    reg.register_transform("lumi", "post_response", lambda e, p: time.sleep(0.06) or p)
    reg.persona_transform("lumi", "post_response", {"text": "hi"})
    assert "budget 50 ms" in capsys.readouterr().out
    assert reg.LAST_MS[("lumi", "post_response")] >= 50


def test_other_and_duo_key():
    assert reg.other("lumi").id == "lux" and reg.other("shadow").id == "lumi" and reg.other("").id == "lux"
    assert reg.duo_key("lux") == "shadow" and reg.duo_key("") == "lumi"
    assert duo._other("lumi") == "shadow" and duo._other("shadow") == "lumi"


# ---- the benchmark: the whole hook under 50 ms, no model call ----
def test_hook_stays_under_budget_with_the_real_prompts(monkeypatch):
    def no_model(*a, **k):
        raise AssertionError("the persona hook called a model")
    from modules import llm_providers
    monkeypatch.setattr(llm_providers, "chat_sync", no_model)
    reply = "Lumi: [happy] fine, I'll do it [glancing] but you owe me. " * 20
    for pid in reg.ids():
        reg.persona_transform(pid, "pre_prompt", {"host": HOST})            # first build fills the prompt cache
        times = []
        for _ in range(30):
            start = time.perf_counter()
            reg.persona_transform(pid, "pre_prompt", {"host": HOST})
            reg.persona_transform(pid, "pre_prompt", {"host": HOST, "system": "S", "memory_block": "m" * 4000,
                                                      "want_lore": True})
            reg.persona_transform(pid, "post_response", {"text": reply, "labels": True, "tags": True})
            times.append((time.perf_counter() - start) * 1000)
        times.sort()
        assert times[len(times) // 2] < reg.BUDGET_MS, (pid, times)
        assert times[-2] < reg.BUDGET_MS, (pid, times)


# ---- the snapshot: Duo and chat shapes byte-identical to before the hook ----
class _Mem:
    def recall_block(self, pid, query):
        return f"=== MEMORIES of {pid} ===\n{query[-30:]}"


_HISTORY = [
    {"role": "user", "content": "hey both of you, who is faster?"},
    {"role": "assistant", "content": "[happy] Me, obviously.", "source": "duo", "to": "user"},
    {"role": "assistant", "content": "As if. Lumi trips over her own cables.", "source": "duo",
     "speaker": "shadow", "to": "lumi"},
]
_LINES = ["Lumi: fine.", "[Lux]: as if.", "Shadow Lumi: no.", "**Lumi**: yes. Lux: no",
          "<think>x</think> Hey [glancing] Anthony. You there? [happy] ok", "Sure. Anthony: what",
          "Lumi, wait up. I said so.", "Lux, stop it now please."]
_REPLIES = ["Lumi: [sighing] Hey. [glancing] What do you want now?", "[happy] Hi 😀 [patience] there [laughing]",
            "Lux: fine.", "[excited] [whispering] ok [ignore me]  ,  yes"]


def _shapes(monkeypatch):
    sig = types.SimpleNamespace(history=[dict(m) for m in _HISTORY], memory=_Mem())
    out = {}
    for sp in ("lumi", "shadow"):
        out[f"persona_{sp}"] = duo.persona(sp, HOST)
        for turn in (room_manager.REPLY, room_manager.SNIPE, room_manager.MONOLOGUE):
            out[f"messages_{sp}_{turn}"] = duo._messages(sp, sig, "Answer.", turn, "User")
        for i, line in enumerate(_LINES):
            out[f"clean_{sp}_{i}"] = duo.clean(line, sp, HOST, room_manager.REPLY)
            out[f"selfaddr_{sp}_{i}"] = duo.drop_self_address(line, sp)
        posted = types.SimpleNamespace(history=[], tts_queue=None)
        out[f"post_{sp}"] = duo.post(posted, sp, "a line", speak=False, to="Lumi")
    for i, text in enumerate(_REPLIES):
        out[f"cleanreply_{i}"] = prompter._clean_reply(text)
    for mine in (False, True):
        monkeypatch.setattr(shadow, "active", lambda v=mine: v)
        for msg in _HISTORY:
            expanded = dict(msg)
            role = prompter._label_duo_message(expanded, msg)
            out[f"label_{mine}_{msg['content'][:8]}"] = [role, expanded]
    return out


def test_duo_and_chat_shapes_match_the_snapshot(stub_bases, monkeypatch):
    monkeypatch.setattr(shadow, "duo_on", lambda: False)
    monkeypatch.setattr(perception.FIELD, "prompt_block", lambda *a, **k: "")     # what earlier tests noticed isn't part of the shape
    got = json.loads(json.dumps(_shapes(monkeypatch), ensure_ascii=False))
    if os.environ.get("LUMI_WRITE_PERSONA_SNAPSHOT") == "1":
        SNAPSHOT.write_text(json.dumps(got, indent=1, ensure_ascii=False, sort_keys=True) + "\n", encoding="utf-8")
    expected = json.loads(SNAPSHOT.read_text(encoding="utf-8"))
    assert got == expected
