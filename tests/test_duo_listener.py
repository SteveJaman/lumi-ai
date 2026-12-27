"""Whom a sister's "you" is for: "they'd be lucky to have you" was for you, and her sister said thanks (v1.10.5)."""
from modules import duo


def L(*rows):
    return [{"by": by, "text": text} for by, text in rows]


def by(rows, me="Lumi"):
    return [x["by"] for x in duo.with_listener(L(*rows), "Sam", me)]


def test_comfort_after_your_news_is_marked_as_yours():
    assert by([("Sam", "It went okay I think? I talked too fast."), ("Lux", "They'd be lucky to have you.")]) == ["Sam", "Lux (to Sam)"]


def test_her_own_lines_are_never_marked():
    rows = [("Sam", "I failed my exam."), ("Lumi", "You're not stupid."), ("Lux", "You'll get the next one.")]
    assert by(rows) == ["Sam", "Lumi", "Lux (to Sam)"]
    assert by(rows, "Lux") == ["Sam", "Lumi (to Sam)", "Lux"]


def test_a_line_for_her_sister_ends_it():
    rows = [("Sam", "I burned one."), ("Lux", "Lumi, you'd burn water."), ("Lux", "You always do.")]
    assert by(rows) == ["Sam", "Lux", "Lux"]


def test_nothing_is_marked_when_you_said_nothing_about_yourself():
    assert by([("Sam", "What are you two plotting?"), ("Lux", "You'd love it.")]) == ["Sam", "Lux"]


def test_it_stops_after_a_few_lines():
    rows = [("Sam", "I got a cat!")] + [("Lux", "You'll love that.")] * (duo.TO_HOST_LINES + 2)
    assert by(rows)[1:] == ["Lux (to Sam)"] * duo.TO_HOST_LINES + ["Lux"] * 2


def test_the_text_and_the_chat_are_untouched():
    rows = L(("Sam", "I got a cat!"), ("Lux", "You'll love that."))
    before = [dict(x) for x in rows]
    out = duo.with_listener(rows, "Sam", "Lumi")
    assert rows == before and [x["text"] for x in out] == [x["text"] for x in before]
