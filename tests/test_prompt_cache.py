"""The chat prompt keeps everything a local model has already read in front, and it is read while you talk
(docs/performance.md)."""
import threading
from types import SimpleNamespace

import pytest

import signals as S
from modules import get_ready, prompter as P, resource_governor as rg, speculative


@pytest.fixture
def chat(monkeypatch):
    p = P.Prompter.__new__(P.Prompter)
    p.signals, p.agent_mode_enabled = SimpleNamespace(history=[]), False
    clock = iter(range(500))
    monkeypatch.setattr(p, "gather_injections", lambda *a, **k: "RULES\n=== SYSTEM CLOCK — X ===\nminute %d\nmemory" % next(clock), raising=False)
    monkeypatch.setattr(P, "get_chat_system_prompt", lambda: "SYS")
    monkeypatch.setitem(S._window_start, "msg", None)
    from modules import curiosity, live_knowledge, mood_engine
    for m, name in ((mood_engine, "cue"), (curiosity, "pending_cue"), (live_knowledge, "news_block")):
        monkeypatch.setattr(m, name, lambda *a, **k: "")

    def turn(text):
        p.signals.history.append({"role": "user", "content": text})
        m = p.conversational_request(text, tier="sonnet")["messages"]
        p.signals.history.append({"role": "assistant", "content": "[happy] reply to " + text})
        return m
    return p, turn


def _same_start(a, b):
    return next((i for i, (x, y) in enumerate(zip(a, b)) if x != y), min(len(a), len(b)))


def test_only_the_end_changes_from_turn_to_turn(chat):
    _, turn = chat
    a, b, c = turn("one"), turn("two"), turn("three")
    assert a[0] == b[0] == c[0] and "minute" not in a[0]["content"] and "RULES" in a[0]["content"]
    assert b[-2] == {"role": "system", "content": "=== SYSTEM CLOCK — X ===\nminute 1\nmemory"} and b[-1]["content"] == "two"
    assert [m["role"] for m in c].count("system") == 2                # earlier notes are never kept in the conversation
    assert _same_start(b, c) == len(b) - 2


def test_a_long_chat_is_not_read_again_every_turn(chat):
    _, turn = chat
    asks = [turn(f"message {i} " + "x" * 60) for i in range(60)]
    again = sum(_same_start(a, b) < 2 for a, b in zip(asks[20:], asks[21:]))
    assert again <= 8                                                 # it used to be every one of the 39
    assert all(len(m) - 2 >= 29 for m in asks[20:])                   # and never a shorter memory than before


def test_the_window_is_never_shorter_than_the_old_one_and_stays_bounded():
    h = []
    for i in range(90):
        h += [{"role": "user", "content": "q" * (i * 37 % 900)}, {"role": "assistant", "content": "a" * (i * 53 % 1200)}]
        w = S.chat_window(h)
        assert len(w) >= len(S.recent_window(h)) and w[-1] is h[-1]
        assert len(w) <= S.HISTORY_WINDOW + S.WINDOW_SLACK
        assert sum(len(m["content"]) for m in w) <= S.WINDOW_CHARS + S.WINDOW_SLACK_CHARS


@pytest.mark.parametrize("text, about", [
    ("what did I have for lunch today?", True), ("what's my blood type?", True), ("when is my exam again?", True),
    ("what's the wifi password at my office?", True), ("what's the capital of Peru?", False), ("who am I talking to?", False), ("how do I boil an egg?", False),
    ("what should I cook?", False), ("tell me about my day", False)])
def test_a_question_about_your_own_life_asks_for_the_truth(chat, text, about):
    _, turn = chat
    assert (P._TOLD_OR_NOT in turn(text)[-2]["content"]) is about


def test_the_switch_puts_it_back(chat, monkeypatch):
    _, turn = chat
    monkeypatch.setenv("LUMI_PROMPT_CACHE", "0")
    m = turn("one")
    assert "minute 0" in m[0]["content"] and len(m) == 2


def test_a_draft_that_reads_out_the_notes_is_dropped():
    note = "Anthony told you last week that the harbour level was his favourite of all."
    run = SimpleNamespace(error=None, text=note, request={"messages": [
        {"role": "system", "content": "SYS"}, {"role": "system", "content": note}, {"role": "user", "content": "hi"}]})
    assert "repeats" in (speculative.unusable(run) or "")


def test_what_is_read_early_is_exactly_how_the_real_turn_starts(chat):
    p, turn = chat
    turn("one")
    early = p.prefix_request()
    real = turn("two")
    assert early["messages"] == real[:len(early["messages"])] and len(early["messages"]) == len(real) - 2


# ── while you talk or type ──
@pytest.fixture
def desk(monkeypatch):
    done, calls = threading.Event(), []
    prompter = SimpleNamespace(agent_mode_enabled=False, prefix_request=lambda: {
        "model": "m", "messages": ["x"], "keep_alive": "5m", "options": {"num_predict": 240, "num_ctx": 8192}})
    sig = SimpleNamespace(history=[{"role": "user"}], prompter=prompter)
    monkeypatch.setattr(rg, "_current", SimpleNamespace(mode="active", answering=lambda: False))
    monkeypatch.setattr(rg, "in_game", lambda: False)
    monkeypatch.setitem(get_ready._last, "key", None)
    from modules import chats
    monkeypatch.setattr(chats, "open_chat", lambda: None)
    from modules import llm_providers
    monkeypatch.setattr(llm_providers, "chat_sync", lambda *a, **k: calls.append((a, k)) or done.set())
    return sig, calls, done


def _idle():
    with get_ready._lock:
        pass


def test_it_reads_once_per_message_and_writes_nothing(desk):
    sig, calls, done = desk
    assert get_ready.nudge(sig) and done.wait(5)
    assert calls[0][1]["options"] == {"num_predict": 1, "num_ctx": 8192}
    _idle()
    assert not get_ready.nudge(sig) and sig.history == [{"role": "user"}]
    sig.history.append({"role": "assistant"})
    assert get_ready.nudge(sig)
    _idle()


@pytest.mark.parametrize("why", ["game", "answering", "agent", "off", "governor", "no prompter", "team at work", "team chat"])
def test_when_it_leaves_the_card_alone(desk, monkeypatch, why):
    sig, calls, _ = desk
    if why == "game":
        from modules import gaming_mode
        monkeypatch.setattr(gaming_mode.constants, "GAMING_MODE", True)
    elif why == "answering":
        rg._current.answering = lambda: True
    elif why == "agent":
        sig.prompter.agent_mode_enabled = True
    elif why == "off":
        monkeypatch.setenv("LUMI_GET_READY", "0")
    elif why == "team at work":
        from modules import duet_agent
        monkeypatch.setattr(duet_agent, "_agent", SimpleNamespace(current=3))
    elif why == "team chat":
        from modules import chats
        monkeypatch.setattr(chats, "open_chat", lambda: {"team": True})
    elif why == "governor":
        monkeypatch.setattr(rg, "_current", None)
    else:
        sig.prompter = None
    assert not get_ready.nudge(sig) and not calls


# --- the notes reach the model where they were put -----------------------------------------------------------------

QWEN = '{{ if .System }}<|im_start|>system {{ .System }}{{ end }}{{ if eq .Role "user" }}<|im_start|>user'


@pytest.fixture
def ollama(monkeypatch):
    from modules import llm_providers as L
    monkeypatch.setattr(L.OllamaClient, "_hoists_cache", {})
    shown = {"template": QWEN, "calls": 0}

    class R:
        status_code = 200
        def raise_for_status(self): pass
        def json(self): return {"template": shown["template"]}

    def post(url, **kw):
        shown["calls"] += 1
        if shown["template"] is None:
            raise OSError("down")
        return R()
    monkeypatch.setattr(L.requests, "post", post)
    return L.OllamaClient("http://x"), shown


TALK = [{"role": "system", "content": "HER"}, {"role": "user", "content": "one"}, {"role": "assistant", "content": "two"},
        {"role": "system", "content": "NOTES"}, {"role": "user", "content": "three"}]


def test_a_template_that_moves_system_messages_up_gets_the_notes_as_their_own_turn(ollama):
    client, shown = ollama
    before = [dict(m) for m in TALK]
    out = client.notes_in_place("m", TALK)
    assert [m["role"] for m in out] == ["system", "user", "assistant", "user"] and out[-1]["content"] == "three"
    assert out[2]["content"] == "two<|im_end|>\n<|im_start|>system\nNOTES" and out[:2] == TALK[:2]
    assert TALK == before                                   # the history itself is never changed
    client.notes_in_place("m", TALK)
    assert shown["calls"] == 1                              # asked once per model


@pytest.mark.parametrize("template", ["{{ .Prompt }}", None, "{{ .System }} [INST]", QWEN + '{{ if eq .Role "system" }}'])
def test_any_other_template_is_left_alone(ollama, template):
    client, shown = ollama
    shown["template"] = template
    assert client.notes_in_place("m", TALK) is TALK


@pytest.mark.parametrize("messages", [TALK[:3], [TALK[0], TALK[3], TALK[4]], TALK[:-1],
                                      [*TALK[:2], {"role": "assistant", "content": "", "tool_calls": [{}]}, *TALK[3:]]])
def test_only_notes_right_before_your_message_after_a_talk(ollama, messages):
    client, _ = ollama
    assert client.notes_in_place("m", messages) is messages


@pytest.mark.parametrize("there, fits, reads", [(True, False, True), (False, True, True), (False, False, False)])
def test_beside_a_game_she_reads_ahead_only_with_room_for_her_model(desk, monkeypatch, there, fits, reads):
    sig, calls, done = desk
    monkeypatch.setattr(rg, "in_game", lambda: True)
    monkeypatch.setattr(rg, "is_loaded", lambda m: there)
    rg._current.fits = lambda m: fits
    assert get_ready.nudge(sig)
    assert done.wait(5 if reads else 0.3) is reads
    _idle()
