"""The one lookup system (modules/retrieval.py): order, fallback, cache, sources."""
import json
from types import SimpleNamespace

import pytest

from modules import live_knowledge as lk, retrieval as R


@pytest.fixture(autouse=True)
def env(tmp_path, monkeypatch):
    R._cache.clear()
    monkeypatch.setattr(R, "SETTINGS", str(tmp_path / "providers.json"))
    monkeypatch.setattr(R.requests, "get", lambda *a, **k: pytest.fail("the network"))
    yield tmp_path / "providers.json"
    R._cache.clear()


def fake(monkeypatch, kind, **fns):
    monkeypatch.setitem(R.PROVIDERS, kind, [R.Provider(k, kind, k.title(), f) for k, f in fns.items()])


def hit(name):
    return lambda q, n: [{"title": name, "href": f"https://www.{name}.example/x", "body": q}]


def test_every_kind_has_a_provider_and_weather_and_search_have_two():
    assert set(R.PROVIDERS) == {"encyclopedia", "web", "weather", "news"}
    assert [len(R.PROVIDERS[k]) for k in ("web", "weather")] == [2, 2]


def test_the_next_provider_answers_when_one_fails_or_finds_nothing(monkeypatch):
    def boom(q, n):
        raise RuntimeError("offline")
    fake(monkeypatch, "web", a=boom, b=lambda q, n: [], c=hit("c"))
    got = R.find("web", " cats  and dogs ")
    assert got.provider == "c" and got.errors == {"a": "RuntimeError: offline"} and got.query == "cats and dogs"
    assert got.sources() == ["https://www.c.example/x"] and got.cite(got.results[0]) == "c.example"
    fake(monkeypatch, "web", a=boom)
    got = R.find("web", "birds")
    assert not got.results and got.errors and not got.provider


def test_answers_are_cached_and_failures_are_not(monkeypatch):
    calls = []

    def flaky(q, n):
        calls.append(q)
        if len(calls) == 1:
            raise RuntimeError("once")
        return hit("a")(q, n)
    fake(monkeypatch, "web", a=flaky)
    assert not R.find("web", "x").results
    assert not R.find("web", "x").cached and R.find("web", "X").cached and len(calls) == 2


def test_your_order_and_the_callers_preference(monkeypatch, env):
    fake(monkeypatch, "web", a=hit("a"), b=hit("b"), c=hit("c"))
    assert R.find("web", "1").provider == "a" and R.find("web", "1", prefer="b").provider == "b"
    env.write_text(json.dumps({"web": ["c", "a", "gone"]}))
    assert [p.id for p in R.order("web")] == ["c", "a"] and [p.id for p in R.order("web", "b")] == ["c", "a"]
    for bad in ("not json", "[]", '{"web": "c"}', '{"web": []}'):
        env.write_text(bad)
        assert [p.id for p in R.order("web")] == ["a", "b", "c"]


def test_chat_weather_and_search_use_it(monkeypatch):
    asked = []
    fake(monkeypatch, "weather", w=lambda q, n: asked.append(q) or hit("w")(q, n))
    fake(monkeypatch, "web", b=hit("b"))
    fake(monkeypatch, "encyclopedia", e=hit("e"))
    assert lk.weather("weather in Paris today?")[0]["title"] == "w" and asked == ["Paris"]
    assert lk.web("what's the latest on GTA 6")[0]["body"] == "GTA 6 news"
    assert lk.wikipedia("Mars") == {"title": "e", "extract": "Mars", "url": "https://www.e.example/x"}


def test_the_search_tool_names_its_sources(monkeypatch):
    from modules.prompter import Prompter
    fake(monkeypatch, "weather", w=hit("w"))
    fake(monkeypatch, "web", bing=hit("bing"), browser=hit("browser"))
    ask = lambda q: Prompter.web_search(SimpleNamespace(), q)       # noqa: E731
    assert "browser.example" in ask("best ramen nearby") and "(from W)" in ask("weather in Rome")

    def boom(q, n):
        raise RuntimeError("offline")
    fake(monkeypatch, "web", bing=boom)
    assert "Search error" in ask("best ramen nearby two") and "offline" in ask("best ramen nearby two")
