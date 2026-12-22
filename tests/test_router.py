"""Multi-model router (modules/router.py). Ollama is mocked: no model is loaded."""

import time

import pytest
import requests

from modules import router as R


class _Resp:
    def __init__(self, text, status=200):
        self.status_code, self._text = status, text

    def json(self):
        return {"response": self._text}


@pytest.fixture
def ollama(monkeypatch):
    """Replace Ollama's /api/generate; returns the list of calls made."""
    calls = []
    state = {"answer": "CASUAL", "delay": 0.0, "error": None}

    def post(url, json=None, timeout=None):
        calls.append({"url": url, "body": json, "timeout": timeout})
        if state["error"]:
            raise state["error"]
        if state["delay"]:
            time.sleep(state["delay"])
            if state["delay"] > (timeout[1] if isinstance(timeout, tuple) else timeout):
                raise requests.ReadTimeout("slow")
        return _Resp(state["answer"])

    monkeypatch.setattr(R.requests, "post", post)
    monkeypatch.setattr(R, "roster", lambda path=None: dict(R.DEFAULT_ROSTER))
    return calls, state


def test_the_three_examples_reach_their_models(ollama):
    assert R.route("Hello").model == "qwen2.5:7b-instruct"
    assert R.route("Write a Python script").model == "qwen2.5-coder:7b"
    assert R.route("Prove the Riemann hypothesis").model == R.DEFAULT_ROSTER["REASONING"].model
    calls, _ = ollama
    assert calls == []                                  # all obvious: no model call


def test_the_classifier_decides_the_unclear_ones(ollama):
    calls, state = ollama
    state["answer"] = "RESEARCH"
    r = R.route("compare the economies of two countries for my essay")
    assert (r.category, r.model, r.source) == ("RESEARCH", "qwen2.5:7b-instruct", "classifier")
    body = calls[0]["body"]
    assert body["model"] == R.CLASSIFIER_MODEL and body["keep_alive"] == -1
    assert body["prompt"].startswith(R.SYSTEM_PROMPT) and body["think"] is False
    assert body["prompt"].rstrip().endswith('Message: "compare the economies of two countries for my essay"\nCategory:')
    assert body["options"]["num_predict"] <= 8
    assert calls[0]["timeout"][1] == R.CLASSIFY_TIMEOUT_S == 0.2


@pytest.mark.parametrize("text", [
    "can you help me make a bash alias", "how do i reverse a list in python",
    "what's wrong with this: for i in range(10) print(i)", "why does my regex not match",
])
def test_small_code_questions_are_caught_without_the_model(ollama, text):
    assert R.route(text).category == "CODE_LIGHT"
    assert ollama[0] == []


def test_code_heavy_goes_to_claude(ollama):
    r = R.route("refactor the whole codebase to async")
    assert (r.category, r.model) == ("CODE_HEAVY", "claude")


def test_slow_failing_or_nonsense_classifier_means_casual(ollama):
    _, state = ollama
    prompt = "thoughts on pineapple pizza and also my weekend plans"
    state["delay"] = 0.35
    start = time.time()
    assert R.classify_intent(prompt) == "CASUAL"
    assert time.time() - start < 1.0
    state.update(delay=0.0, error=requests.ConnectionError("ollama down"))
    assert R.classify_intent(prompt) == "CASUAL"
    state.update(error=None, answer="I think this is a banana")
    assert R.classify_intent(prompt) == "CASUAL"
    assert R.route(prompt).source == "default"


@pytest.mark.parametrize("text,cat", [
    ("CODE_LIGHT", "CODE_LIGHT"), ("Category: reasoning.", "REASONING"),
    ("code-heavy", "CODE_HEAVY"), ("**RESEARCH**", "RESEARCH"), ("CodeLight", "CODE_LIGHT"),
    ("", None), ("sure!", None),
])
def test_category_parsing(text, cat):
    assert R.parse_category(text) == cat


def test_roster_comes_from_lumi_md_with_defaults_for_the_rest(tmp_path):
    md = tmp_path / "LUMI.md"
    md.write_text("# Lumi\n\n## Model\n- daily_models: qwen3.5:9b\n\n## Model Roster\n\n"
                  "- Mouth: `gurubot/TopicalStorm-uncensored` — `10m`\n"
                  "- Professor: qwen3:14b — 30s\n"
                  "- Classifier: qwen2.5:1.5b-instruct — -1\n\n## Other\n- coder: nope\n", encoding="utf-8")
    ros = R.roster(str(md))
    assert ros["CASUAL"] == ("gurubot/TopicalStorm-uncensored", "10m")
    assert ros["REASONING"] == ("qwen3:14b", "30s")
    assert ros["CLASSIFIER"].model == "qwen2.5:1.5b-instruct"
    assert ros["CODE_LIGHT"] == R.DEFAULT_ROSTER["CODE_LIGHT"]       # not in the section: default
    assert R.roster(str(tmp_path / "missing.md")) == R.DEFAULT_ROSTER


# ── The prompter uses the roster ─────────────────────────────────────────────

def _prompter(monkeypatch, text):
    from types import SimpleNamespace
    from modules import prompter as P
    p = P.Prompter.__new__(P.Prompter)
    p.signals = SimpleNamespace(history=[{"role": "user", "content": text}])
    p.agent_mode_enabled = False
    monkeypatch.setattr(p, "gather_injections", lambda *a, **k: "CTX", raising=False)
    monkeypatch.setattr(P, "get_chat_system_prompt", lambda: "SYS")
    monkeypatch.setattr(R, "installed", lambda model: True)
    monkeypatch.setattr(R, "roster", lambda path=None: dict(R.DEFAULT_ROSTER))
    return P, p


@pytest.mark.parametrize("category,model,keep_alive,think", [
    ("CASUAL", "qwen2.5:7b-instruct", "10m", False),
    ("RESEARCH", "qwen2.5:7b-instruct", "5m", False),
    ("REASONING", "qwen3:14b", "5m", True),
    ("CODE_LIGHT", "qwen2.5-coder:7b", "5m", False),
    ("CODE_HEAVY", "qwen2.5-coder:7b", "5m", False),        # local answer when Claude Code isn't used
])
def test_each_category_runs_on_its_roster_model(monkeypatch, category, model, keep_alive, think):
    P, p = _prompter(monkeypatch, "msg")
    entry = R.DEFAULT_ROSTER[category]
    p._turn_route = ("msg", R.Route(category, entry.model, entry.keep_alive, "pattern"))
    monkeypatch.setattr(P.hybrid_mode, "model_for", lambda tier, local: local)
    req = p.conversational_request("msg", tier=R.TIER_FOR[category])
    assert (req["model"], req["keep_alive"], bool(req["think"])) == (model, keep_alive, think)
    assert req["label"] == category.lower()


def test_missing_model_gaming_mode_and_stale_routes_fall_back(monkeypatch):
    P, p = _prompter(monkeypatch, "msg")
    monkeypatch.setattr(P.hybrid_mode, "model_for", lambda tier, local: local)
    p._turn_route = ("msg", R.Route("CASUAL", "gurubot/TopicalStorm-uncensored", "10m", "pattern"))
    monkeypatch.setattr(R, "installed", lambda model: False)
    assert p.conversational_request("msg", tier="haiku")["model"] in (P.MODEL_NAME, P.FAST_MODEL_NAME)

    monkeypatch.setattr(R, "installed", lambda model: True)
    monkeypatch.setattr(P.gaming_mode.constants, "GAMING_MODE", True)
    assert p.conversational_request("msg", tier="haiku")["keep_alive"] == 0
    monkeypatch.setattr(P.gaming_mode.constants, "GAMING_MODE", False)

    p._turn_route = ("an older message", R.Route("REASONING", "qwen3:14b", "30s", "pattern"))
    assert p.conversational_request("msg", tier="sonnet")["model"] != "qwen3:14b"


def test_route_for_uses_the_roster_only_when_on(monkeypatch):
    import asyncio
    P, p = _prompter(monkeypatch, "Hello")
    monkeypatch.setenv("LUMI_MODEL_ROSTER", "1")
    monkeypatch.setattr(R, "route", lambda text, timeout_s=None: R.Route("CASUAL", "m", "10m", "pattern"))
    assert asyncio.run(p._route_for("Hello")) == "haiku"
    assert p._roster_route("Hello").category == "CASUAL"

    monkeypatch.setenv("LUMI_MODEL_ROSTER", "0")
    monkeypatch.setattr(P.model_router, "route_model", lambda text: "sonnet")
    assert asyncio.run(p._route_for("Hello")) == "sonnet"
    assert p._roster_route("Hello") is None


def test_code_heavy_is_offered_to_claude_code_only_when_installed(monkeypatch):
    P, p = _prompter(monkeypatch, "msg")
    p._turn_route = ("msg", R.Route("CODE_HEAVY", "claude", "0", "pattern"))
    monkeypatch.setattr(P.claude_code, "available", lambda: True)
    assert "big code job" in p._code_heavy_reason("msg")
    monkeypatch.setattr(P.claude_code, "available", lambda: False)
    assert p._code_heavy_reason("msg") is None
    monkeypatch.setattr(P.claude_code, "available", lambda: True)
    p._turn_route = ("msg", R.Route("CODE_LIGHT", "qwen2.5-coder:7b", "5m", "pattern"))
    assert p._code_heavy_reason("msg") is None


def test_installed_reads_ollama_tags_once_a_minute(monkeypatch):
    calls = []

    class Tags:
        def json(self):
            return {"models": [{"name": "qwen2.5:7b-instruct"}, {"name": "nomic-embed-text:latest"}]}

    monkeypatch.setattr(R.requests, "get", lambda url, timeout=None: calls.append(url) or Tags())
    R._installed.update(at=0.0, names=frozenset())
    assert R.installed("qwen2.5:7b-instruct") and R.installed("nomic-embed-text")
    assert not R.installed("qwen3.5:14b")
    assert len(calls) == 1


def test_the_heartbeat_speaks_with_the_mouth_so_the_old_chat_model_never_loads(monkeypatch):
    import types
    from modules import heartbeat as hb
    h = hb.Heartbeat(types.SimpleNamespace(terminate=False), enabled=False)
    monkeypatch.setattr(R, "installed", lambda model: True)
    monkeypatch.setattr(R, "roster", lambda path=None: dict(R.DEFAULT_ROSTER))
    monkeypatch.setenv("LUMI_MODEL_ROSTER", "1")
    assert h._model_for_decision() == ("qwen2.5:7b-instruct", "10m")

    monkeypatch.setenv("LUMI_MODEL_ROSTER", "0")                  # roster off: as before
    assert h._model_for_decision()[0] == h.decision_model
    monkeypatch.setenv("LUMI_MODEL_ROSTER", "1")
    monkeypatch.setattr(R, "installed", lambda model: False)       # Mouth not pulled: as before
    assert h._model_for_decision()[0] == h.decision_model

    given = hb.Heartbeat(types.SimpleNamespace(terminate=False), enabled=False, decision_model="x:1b")
    monkeypatch.setattr(R, "installed", lambda model: True)
    assert given._model_for_decision()[0] == "x:1b"                # an explicit model wins


def test_background_jobs_use_roster_models(monkeypatch):
    """Summaries, memory notes and self-reflection run on roster models that are loaded
    anyway, not the old chat model; roster off or model missing keeps the old one."""
    from modules import gaming_mode
    monkeypatch.setattr(gaming_mode, "keep_alive", lambda k: k)
    monkeypatch.setattr(R, "installed", lambda model: True)
    monkeypatch.setenv("LUMI_MODEL_ROSTER", "1")
    research = R.roster()["RESEARCH"]
    assert R.for_background("RESEARCH", "old:8b", "30s") == (research.model, research.keep_alive)
    assert R.for_background("CASUAL", "old:8b", "30s")[0] == R.roster()["CASUAL"].model

    monkeypatch.setattr(R, "installed", lambda model: False)
    assert R.for_background("RESEARCH", "old:8b", "30s") == ("old:8b", "30s")
    monkeypatch.setattr(R, "installed", lambda model: True)
    monkeypatch.setenv("LUMI_MODEL_ROSTER", "0")
    assert R.for_background("RESEARCH", "old:8b", "30s") == ("old:8b", "30s")


def test_the_small_model_always_gets_one_context_size(ollama, monkeypatch):
    calls, _ = ollama
    R.route("compare the economies of two countries for my essay")
    assert calls[0]["body"]["options"]["num_ctx"] == R.CLASSIFIER_CTX >= 4000 + 1000   # the critic's longest prompt fits
    assert R.classifier_options(R.DEFAULT_ROSTER["CASUAL"].model) == {}                # also chats: left alone
    from modules import lite_mode
    monkeypatch.setattr(lite_mode, "active", lambda: True)
    assert R.classifier_options(R.CLASSIFIER_MODEL) == {}


def test_a_lighter_professor_answers_while_a_game_is_in_front(monkeypatch):
    from modules import resource_governor
    lumi = R.roster()
    assert lumi["REASONING_IN_GAME"].model == "qwen3:8b"                 # the line in LUMI.md
    monkeypatch.setattr(R, "installed", lambda model: True)
    monkeypatch.setattr(R, "enabled", lambda: True)
    hard = R.Route("REASONING", lumi["REASONING"].model, "5m", "pattern")
    chat = R.Route("CASUAL", lumi["CASUAL"].model, "10m", "pattern")
    assert R.local_model_for(hard) == lumi["REASONING"] == R.roster_model("REASONING")
    monkeypatch.setattr(resource_governor, "mode", lambda: "game")
    assert R.local_model_for(hard) == lumi["REASONING_IN_GAME"] == R.roster_model("REASONING")
    assert R.local_model_for(chat).model == lumi["CASUAL"].model
    monkeypatch.setattr(R, "installed", lambda model: model != "qwen3:8b")
    assert R.local_model_for(hard) == lumi["REASONING"]                  # not downloaded: as before
