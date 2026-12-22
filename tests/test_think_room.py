"""Thinking has its own room beside the reply limit, and never leaves an empty answer (docs/performance.md)."""
import pytest

from modules import llm_providers as L


@pytest.fixture
def ollama(monkeypatch):
    sent, answers = [], []

    class R:
        status_code = 200

        def __init__(self, data):
            self._d = data

        def raise_for_status(self):
            pass

        def json(self):
            return self._d

    def post(url, json=None, **kw):
        if url.endswith("/api/show"):
            return R({"capabilities": ["completion", "thinking"] if json["model"].startswith("thinks") else ["completion"]})
        sent.append(json)
        return R(answers.pop(0) if answers else {"message": {"content": "42"}, "done_reason": "stop"})

    monkeypatch.setattr(L.requests, "post", post)
    monkeypatch.setattr(L.OllamaClient, "_caps_cache", {})
    return L.OllamaClient(base_url="http://127.0.0.1:1"), sent, answers


def _ask(client, model, think, **options):
    return client.chat([{"role": "user", "content": "hard one"}], model=model, think=think, options=options or None)


def test_the_reply_limit_is_for_the_answer_not_the_thinking(ollama):
    client, sent, _ = ollama
    mine = {"num_predict": 240, "num_ctx": 8192}
    client.chat([{"role": "user", "content": "q"}], model="thinks:1", think=True, options=mine)
    assert sent[0]["options"] == {"num_predict": 240 + L.THINK_ROOM, "num_ctx": 8192} and mine["num_predict"] == 240


def test_a_reply_without_thinking_keeps_its_limit(ollama):
    client, sent, _ = ollama
    _ask(client, "thinks:1", False, num_predict=240)
    _ask(client, "plain:1", True, num_predict=240)          # this model can't think
    assert [s["options"]["num_predict"] for s in sent] == [240, 240]


@pytest.mark.parametrize("options", [{"num_predict": 240}, {}])
def test_thinking_past_the_limit_is_answered_without_thinking(ollama, options):
    client, sent, answers = ollama
    answers.append({"message": {"content": "", "thinking": "hmm"}, "done_reason": "length"})
    assert _ask(client, "thinks:1", True, **options).content == "42"
    assert [s["think"] for s in sent] == [True, False]
    assert sent[1].get("options") == (options or None)


def test_an_ordinary_empty_answer_is_not_asked_again(ollama):
    client, sent, answers = ollama
    answers.append({"message": {"content": ""}, "done_reason": "stop"})
    assert _ask(client, "thinks:1", True, num_predict=9).content == "" and len(sent) == 1
