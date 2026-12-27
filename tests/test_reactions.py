"""A sister's small sounds over the other one's line: a laugh at what is funny, nothing over what is serious (duo._react)."""

import types

import pytest

from modules import conversation, director, duo

LINE = "I once tried to alphabetise the clouds and got stuck on the letter C for a week."


class _Line:
    def __init__(self, text=LINE, speaker="shadow"):
        self.parts = [text]
        self.entry = {"role": "assistant", "content": text, **({"speaker": speaker} if speaker != "lumi" else {})}

    def done(self):
        return False


@pytest.fixture()
def heard(monkeypatch):
    out = []
    director.SCENE.reset()
    monkeypatch.setattr(duo, "_voice_on", lambda s: True)
    monkeypatch.setattr(duo.random, "random", lambda: 0.0)
    monkeypatch.setattr(duo, "_last_sound", {})
    monkeypatch.setattr(duo, "_overlay", lambda s, sound, who, d=None: out.append((who, sound)))

    class _Now:
        def __init__(self, target, args, **k):
            self.run = lambda: target(*args)

        def start(self):
            self.run()
    monkeypatch.setattr(duo.threading, "Thread", _Now)
    return out


def _says(letter):
    return lambda *a, **k: types.SimpleNamespace(content=letter)


@pytest.mark.parametrize("letter,kind", [("J", "laugh"), ("T", "no"), ("S", "soft"), ("P", "yes")])
def test_she_reacts_the_way_the_line_was_meant(heard, letter, kind):
    assert duo._react(types.SimpleNamespace(), "lumi", _Line(), "gemma4:12b-it-qat", _says(letter))
    assert heard[0][0] == "lumi" and heard[0][1] in duo.REACTIONS["lumi"][kind]


def test_when_it_cant_be_told_she_says_nothing(heard):
    def broken(*a, **k):
        raise TimeoutError()
    assert not duo._react(types.SimpleNamespace(), "lumi", _Line(), "gemma4:12b-it-qat", _says("?"))
    assert not duo._react(types.SimpleNamespace(), "lumi", _Line(), "gemma4:12b-it-qat", broken)
    assert heard == []


def test_no_sound_over_you_over_short_lines_or_when_it_hurts(heard, monkeypatch):
    sig = types.SimpleNamespace(human_speaking=True)
    assert not duo._react(sig, "lumi", _Line(), "gemma4:12b-it-qat", _says("J"))
    assert not duo._react(types.SimpleNamespace(), "lumi", _Line("Too short."), "gemma4:12b-it-qat", _says("J"))
    monkeypatch.setattr(director.Scene, "gentle", lambda self: True)
    assert not duo._react(types.SimpleNamespace(), "lumi", _Line(), "gemma4:12b-it-qat", _says("J"))
    assert heard == []


def test_the_same_sound_does_not_come_twice_in_a_row(heard):
    for _ in range(12):
        duo._react(types.SimpleNamespace(), "shadow", _Line(speaker="lumi"), "gemma4:12b-it-qat", _says("J"))
    sounds = [s for _, s in heard]
    assert len(sounds) == 12 and all(a != b for a, b in zip(sounds, sounds[1:]))


def test_a_whole_line_in_quotes_loses_them_but_a_quoted_word_keeps_its_own():
    assert conversation.quoted('He said "no" to me')
    assert duo.clean('"Almost" is such a messy word.', "lumi", "Sam").startswith('"Almost" is')
    assert duo.clean('"That is all there is to it."', "lumi", "Sam") == "That is all there is to it."
    assert duo.clean('"That is all there is to it.', "lumi", "Sam") == "That is all there is to it."
