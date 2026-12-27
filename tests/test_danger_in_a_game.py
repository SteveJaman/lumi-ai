"""Nearly dying in Minecraft isn't hard news: both sisters went quiet for ten minutes over it (v1.10.5)."""
import types

import pytest

from modules import conversation, director, duo, perception


@pytest.fixture
def scene(monkeypatch):
    s = director.Scene()
    f = perception.Field()
    monkeypatch.setattr(director, "SCENE", s)
    monkeypatch.setattr(perception, "FIELD", f)
    monkeypatch.setattr(duo, "_noticed", {"text": ""})
    monkeypatch.setattr(conversation, "plain", lambda m: True)
    return s


def _say(monkeypatch, scene, text, rating):
    from modules import llm_providers
    asked = []

    def chat(model, messages, **k):
        asked.append(messages[0]["content"])
        return types.SimpleNamespace(content=rating)
    monkeypatch.setattr(llm_providers, "chat_sync", chat)
    scene.note("user", text)
    duo._notice(types.SimpleNamespace(history=[{"role": "user", "content": text}]), "gemma4:12b")
    return asked[0]


def test_almost_dying_in_a_game_doesnt_silence_them(monkeypatch, scene):
    perception.FIELD.note("game", "critical", "Minecraft: the player has half a heart left")
    asked = _say(monkeypatch, scene, "Did you see that? I almost died.", "0")
    assert "playing Minecraft" in asked and not scene.gentle()


def test_hard_news_while_playing_still_counts(monkeypatch, scene):
    perception.FIELD.note("game", "normal", "Minecraft: found iron")
    _say(monkeypatch, scene, "My grandpa is in the hospital. They called just now.", "3")
    assert scene.gentle()


def test_a_small_bother_doesnt_overrule_the_words_even_in_a_game(monkeypatch, scene):
    perception.FIELD.note("game", "normal", "Minecraft: found iron")
    _say(monkeypatch, scene, "My grandpa is in the hospital. They called just now.", "1")
    assert scene.gentle()


def test_without_a_game_the_words_still_win(monkeypatch, scene):
    asked = _say(monkeypatch, scene, "I almost died yesterday, in the car.", "0")
    assert "playing" not in asked and scene.gentle()


def test_a_game_is_on_for_ten_minutes_after_its_last_word():
    now = [1000.0]
    f = perception.Field(clock=lambda: now[0])
    f.note("game", "normal", "Minecraft: found iron")
    f.note("game", "normal", "Chess in the Game Room ended. Lux won.", silent=True)
    now[0] += 300
    assert f.playing() == "Minecraft" and not f.recent()
    now[0] += 301
    assert f.playing() == ""
