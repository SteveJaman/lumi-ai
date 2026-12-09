"""Screen vision in chat mode (modules/chat_vision.py): the chat model gets only the
screen-look tool, explicit asks look without a prompt, hinted looks ask first, and
every look uses agent mode's vision model and keep_alive."""

import asyncio
from types import SimpleNamespace

import pytest

from modules import chat_vision, multimodal, prompter as pr, screen_context
from modules.llm_providers import LLMResponse, ToolCall


# ---------------------------------------------------------------- intent

@pytest.mark.parametrize("text", [
    "Lumi, what's on my screen?",
    "Lumi, look at my screen",
    "hey lumi, can you check my monitor",
    "what is on the screen right now",
])
def test_explicit_screen_asks(text):
    assert chat_vision.asks_for_screen(text)


@pytest.mark.parametrize("text", [
    "do you see the bug in this code",
    "read STATUS.md",
    "what's the weather",
    "Lumi, how are you?",
])
def test_not_explicit(text):
    assert not chat_vision.asks_for_screen(text)


def test_hints_offer_the_tool_and_small_talk_does_not():
    assert chat_vision.might_need_screen("why is this error here?")
    assert chat_vision.might_need_screen("can you see what I'm doing")
    assert chat_vision.might_need_screen("look at this, what do you think?")
    # The chat model calls the tool whenever it's offered, so everyday words don't offer it.
    for text in ("tell me a joke", "what's 9^9", "see you later", "let me look into it",
                 "I'll see what I can do", "open a new tab for me"):
        assert not chat_vision.might_need_screen(text), text


# ---------------------------------------------------------------- the allowlist

def test_chat_mode_gets_only_the_screen_tool():
    names = {t["function"]["name"] for t in chat_vision.TOOLS}
    assert names == {"capture_screen_context"} == set(chat_vision.CHAT_TOOL_NAMES)
    for agent_only in ("run_command", "write_file", "read_file", "run_in_terminal",
                       "send_email", "browse_url"):
        assert not chat_vision.allowed(agent_only)


def test_the_tool_has_a_schema_and_short_description():
    fn = chat_vision.TOOLS[0]["function"]
    assert fn["parameters"]["type"] == "object"
    assert fn["description"].count(". ") < 2


# ---------------------------------------------------------------- the look

def test_look_wraps_the_description():
    out = chat_vision.look("why?", capture=lambda q: "VS Code with a red TypeError.")
    assert out.startswith("[FROM SCREEN]") and "TypeError" in out


def test_look_drops_secret_looking_output_and_survives_errors():
    leak = chat_vision.look(capture=lambda q: "key sk-" + "a" * 30)
    assert "no usable description" in leak and "sk-" not in leak

    def boom(q):
        raise OSError("no display")
    assert chat_vision.look(capture=boom).startswith("Error:")


def test_multimodal_uses_agent_modes_vlm_and_unloads_fast(monkeypatch):
    mm = object.__new__(multimodal.MultiModal)
    mm.screen_model = screen_context.VISION_MODEL
    mm.active_monitor = 1
    mm.ollama_url = "http://127.0.0.1:11434/api/generate"
    mm.memory_file = "unused"
    monkeypatch.setattr(mm, "_capture_screen_base64", lambda: ("aW1n", "x.jpg"), raising=False)
    monkeypatch.setattr(mm, "_save_visual_memory", lambda *a: None, raising=False)
    sent = []

    def post(url, json=None, timeout=None):
        sent.append(json)
        return SimpleNamespace(status_code=200, json=lambda: {"response": "A browser."})
    monkeypatch.setattr(multimodal.requests, "post", post)
    assert mm.get_screen_description("what?") == "A browser."
    assert sent[0]["model"] == screen_context.VISION_MODEL
    assert sent[0]["keep_alive"] == screen_context.KEEP_ALIVE == "30s"


def test_multimodal_trigger_accepts_lumis_name_first(monkeypatch):
    mm = object.__new__(multimodal.MultiModal)
    mm.enabled = True
    mm.active_monitor = 2
    mm.API = multimodal.MultiModal.API(mm)
    mm.prompt_injection = SimpleNamespace(text="")
    monkeypatch.setattr(mm, "get_screen_description", lambda user_query: "A terminal.", raising=False)
    assert mm.maybe_capture_from_text("Lumi, what do you see?")
    assert "A terminal." in mm.prompt_injection.text


# ---------------------------------------------------------------- chat turns

class MultiModal:                     # matched by class name, like the real module
    def __init__(self, on=True):
        self.API = SimpleNamespace(multimodal_now=lambda: on)


def chat_prompter(text, modules=None):
    p = object.__new__(pr.Prompter)
    p.signals = SimpleNamespace(history=[{"role": "user", "content": text}], speech_epoch=0)
    p.modules = [MultiModal()] if modules is None else modules
    p._screen_looked = False
    p.confirms = []

    async def confirm(name, args, timeout=120, agent="chat"):
        p.confirms.append((name, args, agent))
        return p.approve
    p._confirm = confirm
    p.approve = True
    return p


REQ = {"model": "local-model", "label": "full", "think": False, "keep_alive": "30s",
       "messages": [{"role": "system", "content": "sys"}], "options": {},
       "reply_cap": 200, "max_sentences": None, "tier": "sonnet"}


def fake_model(monkeypatch, first_calls):
    seen = []

    def chat_sync(model, messages, tools=None, **kw):
        seen.append({"messages": list(messages), "tools": tools})
        if len(seen) == 1 and first_calls:
            return LLMResponse(content="", tool_calls=first_calls, raw={}, provider="ollama",
                               model=model, latency_ms=1)
        return LLMResponse(content="You've got VS Code open.", tool_calls=[], raw={},
                           provider="ollama", model=model, latency_ms=1)
    monkeypatch.setattr(pr, "chat_sync", chat_sync)
    monkeypatch.setattr(chat_vision, "look", lambda q: "[FROM SCREEN]\nVS Code.\n[END FROM SCREEN]")
    return seen


def test_chat_model_looks_after_approval(monkeypatch):
    text = "why is this error here?"
    p = chat_prompter(text)
    seen = fake_model(monkeypatch, [ToolCall(name="capture_screen_context", arguments={"question": "error"})])
    reply = asyncio.run(p._run_chat_request(dict(REQ), text, "sonnet"))
    assert "VS Code" in reply
    assert [t["function"]["name"] for t in seen[0]["tools"]] == ["capture_screen_context"]
    assert seen[1]["tools"] is None                                  # no second look
    assert seen[1]["messages"][-1] == {"role": "tool", "name": "capture_screen_context",
                                       "content": "[FROM SCREEN]\nVS Code.\n[END FROM SCREEN]"}
    assert p.confirms and p.confirms[0][0] == "capture_screen_context"


def test_declined_look_answers_without_it(monkeypatch):
    text = "why is this error here?"
    p = chat_prompter(text)
    p.approve = False
    seen = fake_model(monkeypatch, [ToolCall(name="capture_screen_context", arguments={})])
    asyncio.run(p._run_chat_request(dict(REQ), text, "sonnet"))
    assert "declined" in seen[1]["messages"][-1]["content"]


def test_agent_tools_written_in_chat_are_ignored(monkeypatch):
    text = "look at this error and fix it"
    p = chat_prompter(text)
    seen = fake_model(monkeypatch, [ToolCall(name="run_command", arguments={"command": "del *"})])
    reply = asyncio.run(p._run_chat_request(dict(REQ), text, "sonnet"))
    assert reply and not p.confirms
    assert all(m.get("role") != "tool" for m in seen[1]["messages"])


@pytest.mark.parametrize("why", ["small talk", "vision off", "already looked", "cloud", "env off"])
def test_no_tool_offered(monkeypatch, why):
    text = "tell me a joke" if why == "small talk" else "what's on my screen?"
    p = chat_prompter(text, modules=[MultiModal(on=why != "vision off")])
    req = dict(REQ)
    if why == "already looked":
        p._screen_looked = True
    if why == "cloud":
        req["label"] = "cloud"
    if why == "env off":
        monkeypatch.setenv("LUMI_CHAT_VISION", "0")
    seen = fake_model(monkeypatch, [])
    asyncio.run(p._run_chat_request(req, text, "sonnet"))
    assert seen[0]["tools"] is None and len(seen) == 1
