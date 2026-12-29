"""What speech recognition wrote is tidied without changing what was said (modules/voice_cleanup.py), and she's told
the words were spoken (modules/prompter.py)."""
from types import SimpleNamespace

import pytest

import signals as S
from modules import mic_input, prompter as P, voice_cleanup as V


@pytest.mark.parametrize("heard, meant", [
    ("Um, I I think it works.", "I think it works."),
    ("I was, uh, going to the the store", "I was, going to the store"),
    ("can you can you help me", "can you help me"),
    ("Can you, can you hear me?", "Can you hear me?"),
    ("I-I w-w-what is that", "I what is that"),
    ("hey loomy, erm... what's up", "hey Lumi, what's up"),
    ("I think, um.", "I think."),
])
def test_noise_goes(heard, meant):
    assert V.clean(heard) == meant


@pytest.mark.parametrize("text", [
    "no no no", "very very good", "yes yes", "I know, I know.", "come on come on", "he had had enough",
    "uh huh", "uh oh", "uh-huh, sure", "Um.", "press down down", "type um I I think", "can you say the the",
    "set it to 5 5 0", "open the UM website", "click it click it", "so-so, bye-bye", "Luxe lucks Louie",
    "World War I, I think", "stop stop",
])
def test_meaning_stays(text):
    assert V.clean(text) == text


def test_it_can_be_turned_off(monkeypatch):
    monkeypatch.setenv("LUMI_VOICE_CLEANUP", "0")
    assert V.clean("um I I think loomy") == "um I I think loomy"


@pytest.mark.parametrize("command", [True, False])
def test_the_chat_gets_it_tidied_and_a_command_word_for_word(command):
    posted, heard = [], []
    m = mic_input.MicInput.__new__(mic_input.MicInput)
    m.signals = SimpleNamespace(instant_hook=lambda t: heard.append(t) or command, AI_thinking=False,
                                add_message=lambda role, text, **kw: posted.append(text))
    m.speculative = SimpleNamespace(on_final=lambda t: None)
    m._post_turn("um open open the the notes")
    assert heard == ["um open open the the notes"]
    assert posted == ["um open open the the notes" if command else "open open the notes"]


@pytest.mark.parametrize("entry, told", [
    ({"voice": True}, True), ({"source": "discord_voice"}, True),
    ({}, False), ({"source": "guest", "guest": True}, False),
])
def test_only_your_spoken_turn_says_so(monkeypatch, entry, told):
    p = P.Prompter.__new__(P.Prompter)
    said = {"role": "user", "content": "hello there", **entry}
    p.signals, p.agent_mode_enabled, p._turn_entry = SimpleNamespace(history=[said]), False, said
    monkeypatch.setattr(p, "gather_injections", lambda *a, **k: "RULES\n=== SYSTEM CLOCK — X ===\nnoon", raising=False)
    monkeypatch.setattr(P, "get_chat_system_prompt", lambda: "SYS")
    monkeypatch.setitem(S._window_start, "msg", None)
    from modules import curiosity, live_knowledge, mood_engine
    for m, name in ((mood_engine, "cue"), (curiosity, "pending_cue"), (live_knowledge, "news_block")):
        monkeypatch.setattr(m, name, lambda *a, **k: "")
    messages = p.conversational_request("hello there", tier="sonnet")["messages"]
    assert (P._HEARD in messages[-2]["content"]) is told
    assert all(P._HEARD not in m["content"] for m in messages if m is not messages[-2])
    assert P._HEARD not in said["content"]
    early = p.prefix_request()["messages"]                     # read ahead, before you've said anything
    assert all(P._HEARD not in m["content"] for m in early)
    draft = p.conversational_request("hi", pending_user="hi", tier="sonnet", quiet=True)["messages"]
    assert P._HEARD in draft[-2]["content"]
