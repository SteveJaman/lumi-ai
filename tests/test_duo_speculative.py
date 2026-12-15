"""Duo: a reply Lumi drafted while you were still talking (modules/speculative.py) is
dropped when you named Lux (or both), so the Duo routing picks who answers."""
import inspect

import pytest

from modules import prompter, shadow


@pytest.fixture
def duo_room(monkeypatch):
    monkeypatch.setattr(shadow, "duo_on", lambda: True)


@pytest.mark.parametrize("text", [
    "Lux, what is the special code I gave you?",
    "Okay, Lux, I want you to tell me what number did I sign to Lumi?",
    "Well, Lux, what is the secret code number I gave you?",
    "Lumi and Lux, what do you think?",
    "shadow lumi, hi",
])
def test_a_message_for_lux_is_not_lumis(duo_room, text):
    assert prompter._duo_not_lumis(text)


@pytest.mark.parametrize("text", ["Okay. Lumi, remember to number 112.", "play some music", "Lumi, stop."])
def test_a_message_for_lumi_or_nobody_keeps_her_draft(duo_room, text):
    assert not prompter._duo_not_lumis(text)


def test_outside_duo_her_draft_always_stands(monkeypatch):
    monkeypatch.setattr(shadow, "duo_on", lambda: False)
    assert not prompter._duo_not_lumis("Lux, what is the special code I gave you?")


def test_the_check_runs_before_the_draft_is_used():
    src = inspect.getsource(prompter.Prompter.run_conversational)
    assert src.index("_claim_speculative(") < src.index("_finish_speculative(")


def test_a_draft_for_lux_is_cancelled_and_not_used(duo_room):
    import types
    cancelled = []
    run = types.SimpleNamespace(cancel=types.SimpleNamespace(set=lambda: cancelled.append(1)))
    signals = types.SimpleNamespace(speculative=types.SimpleNamespace(claim=lambda t: run))
    assert prompter._claim_speculative(signals, "Lux, what is the special code I gave you?") is None
    assert cancelled
    assert prompter._claim_speculative(signals, "Lumi, play some music.") is run
