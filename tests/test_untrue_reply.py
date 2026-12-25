"""A reply that tells you a past you never had is caught while it streams (prompter._SpokenStream)."""
import types

import pytest

from modules import prompter


@pytest.fixture
def stream(monkeypatch):
    said = []
    host = types.SimpleNamespace(signals=types.SimpleNamespace(history=[], speech_epoch=0, broadcast_event=None),
                                 _push_to_tts=said.append, _turn_epoch=None)
    monkeypatch.setattr(prompter, "_host_name", lambda: "Sam")
    s = prompter._SpokenStream(host, max_sentences=4)
    s.held = ([{"role": "user", "content": "I studied for two weeks though."}], "I studied for two weeks though.")
    s.said = said
    return s


def test_an_opening_that_contradicts_you_is_asked_again(stream):
    assert stream.feed("You didn't study for two weeks, you just sat there. Now ") is False
    assert stream.stale == "untrue" and not stream.said and stream.entry is None


def test_a_later_made_up_memory_is_left_out(stream):
    for piece in ("Two weeks is real work. ", "I haven't forgotten the last time you sneaked a candy bar into the library. ", "Show me the question."):
        stream.feed(piece)
    stream.finish(False)
    assert stream.trimmed and stream.said == ["Two weeks is real work.", "Show me the question."]
    assert "candy" not in stream.text and "candy" not in stream.entry["content"]


def test_long_answers_and_the_cloud_are_not_checked():
    assert prompter._small_talk({"label": "local", "max_sentences": 3})
    assert not prompter._small_talk({"label": "local", "max_sentences": None})
    assert not prompter._small_talk({"label": "cloud", "max_sentences": 3})


@pytest.mark.parametrize("asked, answer", [
    ("Lumi, what did I tell you about my grandmother?", "You said she\u2019d rather die than admit she\u2019s lonely."),
    ("Lumi, what did I tell you about my grandmother?", "You said she\u2019s still alive."),
    ("Lumi, what did I tell you about my grandmother?", "You told me not to mention her."),
    ("Do you two remember our first movie night? What did we watch?", "[soft tone]...Yeah."),
    ("Do you two remember our first movie night? What did we watch?", "It was that one with the guy who got stuck in a fridge."),
])
def test_she_doesnt_remember_what_nobody_told_her(asked, answer):
    from modules import reply_check
    ask = {"role": "user", "content": f"(Sam, to you:) {asked}"}         # as the chat labels it when both sisters are there
    before = {"role": "assistant", "content": "You said your grandmother hates our movie nights."}      # her own invention proves nothing
    notes = {"role": "system", "content": "Sam plays Minecraft at night. You like movies with robots and ancient grandeur."}
    assert reply_check.nothing_told(answer, reply_check.told([notes, before, ask], "Sam", "lumi"), asked)


@pytest.mark.parametrize("asked, answer, memory", [
    ("What did I tell you about my grandmother?", "You said she's the best cook you know.", "Sam's grandma is the best cook Sam knows."),
    ("Do you two remember what we did on my last birthday?", "Yeah. The aquarium thing.", "On Sam's last birthday the three of them watched an aquarium livestream."),
    ("What did I tell you about my grandmother?", "You never told me about her.", ""),
    ("What did I tell you about my grandmother?", "Nothing yet. Is she nice?", ""),
    ("What did I tell you about my grandmother?", "I don't think you told me anything.", ""),
    ("What did I tell you about my grandmother?", "You told me nothing.", ""),
    ("Do you remember our first movie night?", "I don't. What did we watch?", ""),
    ("What did you do today?", "We argued about toast. It was fine.", ""),
])
def test_real_memories_and_owning_up_pass(asked, answer, memory):
    from modules import reply_check
    told = reply_check.told([{"role": "system", "content": memory}, {"role": "user", "content": asked}], "Sam", "lumi")
    assert not reply_check.nothing_told(answer, told, asked)


def test_a_made_up_memory_is_asked_again(stream):
    asked = "What did I tell you about my grandmother?"
    stream.held = ([{"role": "user", "content": asked}], asked)
    stream.feed("You said she hates jazz. And ")
    assert stream.stale == "made_up" and not stream.said


def test_the_second_try_is_checked_as_the_chat_sends_it(stream):
    from modules import reply_check
    asked = "Lumi, what did I tell you about my grandmother?"
    messages = reply_check.ask_again([{"role": "user", "content": f"(Sam, to you:) {asked}"}], "made_up", "You told me not to mention her.", "Sam")
    stream.held, stream.check_stale = (messages, asked), False
    assert stream.feed("[soft tone] You told me not to mention her. And ") is False
    assert "mention" not in stream.text and "don't remember" in stream.text


def test_a_second_made_up_memory_becomes_an_honest_answer(stream):
    asked = "What did I tell you about my grandmother?"
    stream.held, stream.check_stale = ([{"role": "user", "content": asked}], asked), False       # the retry
    assert stream.feed("You said she has a temper like a storm cloud. Also ") is False
    assert "storm" not in stream.text and "don't remember" in stream.text and stream.trimmed
    assert " ".join(stream.said) == stream.text == stream.entry["content"]


def _exam(stream):
    stream.held = None
    stream.prompter.signals.history = [
        {"role": "user", "content": "I failed my chemistry exam today."},
        {"role": "assistant", "content": "Yeah, that's your thing. You always do. What did you get?"},
        {"role": "user", "content": "I studied for two weeks though."}]


@pytest.mark.parametrize("second_try", [False, True])
def test_a_repeat_with_a_short_opening_is_caught(stream, second_try):
    _exam(stream)
    stream.check_stale = not second_try
    assert stream.feed("Yeah, that's your thing. ") is True and not stream.said        # not sure yet
    assert stream.feed("You always do. What ") is False
    assert stream.stale == "repeat" and not stream.said


def test_a_short_opening_that_goes_on_differently_is_said(stream):
    _exam(stream)
    for piece in ("Yeah, that's your thing. ", "Two weeks is a lot of work, so ask what went wrong. "):
        assert stream.feed(piece) is True
    assert stream.said == ["Yeah, that's your thing.", "Two weeks is a lot of work, so ask what went wrong."]


def test_a_short_answer_may_come_back_and_the_third_try_is_final(stream):
    _exam(stream)
    stream.feed("Yeah, that's your thing.")
    stream.finish(False)
    assert stream.said == ["Yeah, that's your thing."]
    stream.done, stream.entry, stream.text, stream.stopped = 0, None, "", False
    stream.check_stale = stream.check_repeat = False
    assert stream.feed("Yeah, that's your thing. You always do. ") is True
