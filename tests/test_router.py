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
    monkeypatch.setitem(R._late, "until", 0.0)
    return calls, state


@pytest.mark.parametrize("text", [
    "I did make some update to the project, I wanted to test something.",
    "So I was thinking maybe I should have individual thinking.",
])
def test_your_own_news_is_not_research(ollama, text):
    ollama[1]["answer"] = "RESEARCH"
    assert R.route(text).category == "CASUAL" == R.classify_intent(text)


@pytest.mark.parametrize("text", [
    "i was thinking about how vaccines work", "I have been wondering who invented the telephone",
    "the boiling point of ethanol", "i need the population of france",
])
def test_an_ask_is_still_research(ollama, text):
    ollama[1]["answer"] = "RESEARCH"
    assert R.route(text).category == "RESEARCH"


def test_a_model_that_isnt_loaded_is_loaded_once_and_not_waited_for(ollama, monkeypatch):
    """Giving up after 200 ms cancels Ollama's loading: before, every message waited and it never loaded."""
    from modules import resource_governor as gov
    calls, state = ollama
    loads = []
    monkeypatch.setattr(gov, "_current", None)
    monkeypatch.setattr(gov, "is_loaded", lambda name: False)
    monkeypatch.setattr(R, "_load_again", lambda: loads.append(1))
    state["delay"] = 0.05
    assert R.route("the kettle is finally clean", timeout_s=0.03).source == "default"
    for _ in range(3):
        started = time.perf_counter()
        assert R.route("he hates mushrooms", timeout_s=0.03).source == "default"
        assert time.perf_counter() - started < 0.03
    time.sleep(0.05)
    assert len(calls) == 1 and loads == [1]


def test_it_is_asked_again_once_it_is_loaded(ollama, monkeypatch):
    from modules import resource_governor as gov
    calls, state = ollama
    monkeypatch.setattr(gov, "_current", None)
    monkeypatch.setattr(gov, "is_loaded", lambda name: False)
    monkeypatch.setitem(R._late, "until", time.monotonic() + 60)
    R._load_again()
    assert calls[0]["timeout"][1] == 120 and R._late["until"] == 0.0
    state["answer"] = "RESEARCH"
    assert R.route("compare the economies of two countries for my essay").source == "classifier"


def test_it_is_left_alone_when_there_is_no_room(ollama, monkeypatch):
    from types import SimpleNamespace as NS
    from modules import resource_governor as gov
    monkeypatch.setattr(gov, "_current", NS(busy=lambda: False, may_load_classifier=lambda: False))
    monkeypatch.setattr(gov, "is_loaded", lambda name: False)
    monkeypatch.setitem(R._late, "until", time.monotonic() + 60)
    R._load_again()
    assert ollama[0] == [] and R._late["until"] > time.monotonic()


def test_the_three_examples_reach_their_models(ollama):
    assert R.route("Hello").model == "gemma4:e4b-it-qat"
    assert R.route("Write a Python script").model == "qwen2.5-coder:7b"
    assert R.route("Prove the Riemann hypothesis").model == R.DEFAULT_ROSTER["REASONING"].model
    calls, _ = ollama
    assert calls == []                                  # all obvious: no model call


def test_the_classifier_decides_the_unclear_ones(ollama):
    calls, state = ollama
    state["answer"] = "RESEARCH"
    r = R.route("compare the economies of two countries for my essay")
    assert (r.category, r.model, r.source) == ("RESEARCH", "gemma4:e4b-it-qat", "classifier")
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
    ("CASUAL", "gemma4:e4b-it-qat", "10m", False),
    ("RESEARCH", "gemma4:e4b-it-qat", "10m", False),
    ("REASONING", "gemma4:e4b-it-qat", "10m", True),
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
    assert h._model_for_decision() == ("gemma4:e4b-it-qat", "10m")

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
    assert "REASONING_IN_GAME" not in R.roster()                         # LUMI.md's own model fits beside a game
    lumi = {**R.roster(), **R.parse_roster("## Model Roster\n- Professor: big:14b — 10m\n- Professor in a game: qwen3:8b — 30s\n")}
    monkeypatch.setattr(R, "roster", lambda path=None: dict(lumi))
    monkeypatch.setattr(R, "installed", lambda model: True)
    monkeypatch.setattr(R, "enabled", lambda: True)
    hard = R.Route("REASONING", lumi["REASONING"].model, "10m", "pattern")
    chat = R.Route("CASUAL", lumi["CASUAL"].model, "10m", "pattern")
    assert R.local_model_for(hard) == lumi["REASONING"] == R.roster_model("REASONING")
    monkeypatch.setattr(resource_governor, "mode", lambda: "game")
    assert R.local_model_for(hard) == lumi["REASONING_IN_GAME"] == R.roster_model("REASONING")
    assert R.local_model_for(chat).model == lumi["CASUAL"].model
    monkeypatch.setattr(R, "installed", lambda model: model != "qwen3:8b")
    assert R.local_model_for(hard) == lumi["REASONING"]                  # not downloaded: as before


def test_a_lighter_model_talks_only_when_the_game_leaves_no_room(monkeypatch):
    from types import SimpleNamespace
    from modules import resource_governor as rg
    assert "TALK_IN_GAME" not in R.roster()                              # LUMI.md's own talk model is the light one already
    big = "gemma4:12b-it-qat — 10m"
    lumi = {**R.roster(), **R.parse_roster(f"## Model Roster\n- Mouth: {big}\n- Researcher: {big}\n- Duo: {big}\n- Talk in a game: gemma4:e4b-it-qat — 3m\n")}
    monkeypatch.setattr(R, "roster", lambda path=None: dict(lumi))
    usual, light = lumi["DUO"], lumi["TALK_IN_GAME"]
    from modules import conversation
    assert conversation.plain(light.model)                               # the same short prompt
    box = SimpleNamespace(game=True, room=False, there=[])
    gov = SimpleNamespace(talking=lambda: True, _ps=lambda: box.there, no_room_for=lambda m: not box.room)
    monkeypatch.setattr(rg, "_current", gov)
    monkeypatch.setattr(rg, "mode", lambda: "game" if box.game else "active")
    monkeypatch.setattr(R, "installed", lambda model: True)
    monkeypatch.setattr(R, "enabled", lambda: True)
    who = lambda: {R.duo_model().model, R.mouth().model}     # noqa: E731
    on = lambda e, part=1.0: [{"name": e.model, "size": 1000, "size_vram": int(1000 * part)}]     # noqa: E731
    assert who() == {light.model}
    assert R.for_background("RESEARCH", "old:8b")[0] == usual.model      # what she remembers isn't left to it
    box.there = on(usual)
    assert who() == {usual.model}                                        # it was there first and all of it is on the card
    box.there = on(usual, 0.7)
    assert who() == {light.model}                                        # split with the processor
    box.there, box.room = on(light), True
    assert who() == {light.model}                                        # the game's memory went down a little: no swap mid-talk
    box.game, box.room = False, False
    assert who() == {light.model}                                        # another window for a moment, the game still holds the card
    box.room = True
    assert who() == {usual.model}                                        # the game is closed
    box.there, box.game = [], True
    assert who() == {usual.model}                                        # a light game
    box.game, box.room = False, False
    assert who() == {usual.model}                                        # no game, a full card: as before
    box.game = True
    monkeypatch.setattr(R, "installed", lambda model: model != light.model)
    assert who() == {usual.model}                                        # not downloaded: as before


# Written after the rule, so they show what it does with questions it wasn't made for.
@pytest.mark.parametrize("ask", [
    'My rent went from $950 to $1,102. What percent increase is that?', 'I sleep at 11:40 pm and wake at 6:15. How long did I sleep?', 'If a recipe for 4 needs 350 g flour, how much for 7 people?', 'Which day of the week was July 20, 1969?', 'Tom, Ana, Raj and Lee race. Ana beats Tom, Raj finishes right after Lee, and Tom beats Lee. Who comes last?', 'If I save $35 a week, how many weeks until I have $900?', "What does `print(len(set('banana')))` print?", 'A bus leaves every 18 minutes starting 7:05. When is the first bus after 9:00?', "I flip a coin three times. What's the chance of exactly two heads?", 'A box has 5 rows of 8 cookies and I ate 13. How many are left?', 'If you fold a paper in half 6 times, how many layers is it?', 'The sum of two numbers is 50 and their difference is 14. What are they?', 'How many handshakes if 9 people all shake hands once?', 'My phone is at 18% and drops 3% every 10 minutes. How long until it dies?', 'One twin always lies and one always tells the truth. What single question finds the safe door?', 'How old will I be in 2050 if I was born in 1998?', 'What day will it be 45 days after a Sunday?'])
def test_a_sum_or_a_riddle_is_worked_out(ask):
    assert R.by_pattern(ask) == "REASONING"


@pytest.mark.parametrize("say", ['How are you doing on this fine Tuesday?', "I got two cats and three dogs, aren't they cute?", 'How many times do I have to tell you to stop?', 'What time is it?', 'I ate two burgers today, how bad is that?', "Who's your favourite of the three: Mario, Link or Kirby?", 'How long have you been awake?', "I've been playing for six hours lol", 'How much do you love me?', 'What are you two up to?', 'Do you remember when I told you about my trip?', 'When is Christmas?', "I only slept four hours, I'm so tired. What should I do?", "Which one's better, Zelda or Pokemon?", 'How old are you?', "What's the best game of 2024?", 'Lux, who would win in a fight, you or Lumi?', 'My sister turned twenty today! What should I get her?', 'How many episodes does Frieren have?', 'Can you two talk about one of your favourite songs?', 'I have three exams next week, how do I survive?', "What's the weather for the next 5 days?", 'Tell me a story about two dragons.', 'How far is the moon?', 'Did you see that? 3 kills in 10 seconds!'])
def test_small_talk_with_a_number_in_it_is_not_worked_out(say):
    assert R.by_pattern(say) != "REASONING"


def test_without_the_talk_model_the_bigger_one_then_the_old_ones_answer(monkeypatch):
    monkeypatch.setattr(R, "enabled", lambda: True)
    monkeypatch.setattr(R, "roster", lambda path=None: dict(R.DEFAULT_ROSTER))
    have = {"gemma4:12b-it-qat", "qwen2.5:7b-instruct", "qwen3:8b", "qwen3:14b"}
    monkeypatch.setattr(R, "installed", lambda model: model in have)
    kinds = ("CASUAL", "RESEARCH", "REASONING", "DUO")
    assert {R.roster_model(k).model for k in kinds} == {"gemma4:12b-it-qat"}      # an update never makes an install talk worse
    have.remove("gemma4:12b-it-qat")
    assert [R.roster_model(k).model for k in kinds] == ["qwen2.5:7b-instruct", "qwen2.5:7b-instruct", "qwen3:14b", "qwen3:8b"]
    have.add("gemma4:e4b-it-qat")
    assert {R.roster_model(k).model for k in kinds} == {"gemma4:e4b-it-qat"}


def test_what_you_pay_and_a_missing_number_are_worked_out():
    assert R.to_work_out("A shirt costs 80 dollars and is 15% off, then 10% tax. What do I pay in total?")
    assert R.to_work_out("The average of 4 numbers is 12. Three of them are 10, 11 and 15. What is the fourth number?")
    assert not R.to_work_out("what do I pay you two for?")
    assert not R.to_work_out("what's the next one on the list?")
