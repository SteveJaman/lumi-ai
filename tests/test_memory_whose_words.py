"""A fact about you needs your own words. What the sisters think isn't yours, also when you asked them about it."""

import json
import types

import pytest

from modules import memory as M

YOU = ["Painted it! It's a bit too orange.", "what do you think of orange, both of you?", "Lux, are you still against naming things after food?",
       "Lux, you can name it.", "does my dog Rex need a coat?", "yeah, jazz. What about you?"]
HERS = ["I think it's way too loud. It's like your eyes are being yelled at.", "Obviously! Naming things after food is distracting.",
        "The Red Fortress. It sounds way cooler than some basic birdhouse.", "Orange is a loud color."]


@pytest.fixture()
def mem(monkeypatch, tmp_path):
    monkeypatch.setattr(M, "_CHROMA_PATH", str(tmp_path / "chroma.db"))
    monkeypatch.setattr(M, "_MEMORY_INIT_PATH", str(tmp_path / "none.json"))
    monkeypatch.setattr(M, "_log_discarded", lambda *a: None)
    return M.Memory(types.SimpleNamespace(history=[], terminate=False), enabled=False)


def _kept(mem, *facts):
    mem._store_extracted_memories("\n".join(json.dumps(dict(zip(("said", "fact"), f))) for f in facts), persona="lux", own_lines=HERS, user_lines=YOU)
    return set(mem.lux_collection.get()["documents"])


def test_her_opinion_never_becomes_yours(mem):
    assert _kept(mem, ("what do you think of orange, both of you?", "Dislikes the color orange because it is too loud."),
                 ("Lux, are you still against naming things after food", "Dislikes naming things after food."),
                 ("I think it's way too loud.", "Finds orange too loud."),
                 ("Lux, you can name it.", "Name is Lux."),
                 ("", "Likes neon colors.")) == set()


def test_what_you_said_is_kept_also_when_a_question_tells_it(mem):
    assert _kept(mem, ("Painted it! It's a bit too orange.", "Painted a birdhouse that came out too orange."),
                 ("does my dog Rex need a coat?", "Has a dog named Rex."),
                 ("yeah, jazz", "Likes jazz."),
                 ("Yeah, jazz. What about you?", "Listens to jazz.")) == {
        "Painted a birdhouse that came out too orange.", "Has a dog named Rex.", "Likes jazz.", "Listens to jazz."}


@pytest.mark.parametrize("line,tells", [("what do you think of orange, both of you?", ""), ("Nice. What do you think?", "Nice."),
                                        ("can you help me with my thesis?", "can you help me with my thesis?"), ("I\u2019m off. ok?", "I'm off."), ("", "")])
def test_what_a_line_tells_about_you(line, tells):
    assert M._tells(line) == tells


def test_a_pet_may_have_a_sisters_name_but_you_dont():
    assert M._self_echo("Name is Lux.", [], []) and M._self_echo("Goes by Lumi.", [], [])
    assert not M._self_echo("Has a cat named Lux.", [], [])


def test_without_a_quote_a_question_is_still_no_proof():
    """The nightly diary's facts carry no quote; they go through the same words check."""
    assert M._self_echo("Dislikes the loud color orange.", HERS, ["what do you think of the color orange?"])
    assert not M._self_echo("Has a loud orange birdhouse.", HERS, ["my birdhouse is loud and orange"])


def test_the_prompt_says_who_is_who():
    assert "<<USER>>" in M.REFLECTION_PROMPT and '"said"' in M.REFLECTION_PROMPT


def test_her_notes_say_who_a_memory_is_about(monkeypatch):
    monkeypatch.setattr(M, "HOST", types.SimpleNamespace(name="Sam", user_id="1"))
    assert M._whose("Had a bad day at work.") == "Sam: Had a bad day at work."
    assert M._whose("Boss apologized to the user.") == "Sam: Boss apologized to Sam."
    assert M._whose("The user's cat is called Miso.") == "Sam's cat is called Miso."
    assert M._whose("Lux named the user's birdhouse Marble.") == "Lux named Sam's birdhouse Marble."
    assert M._whose("") == ""


def test_a_recalled_memory_carries_its_owner(mem, monkeypatch):
    monkeypatch.setattr(M, "HOST", types.SimpleNamespace(name="Sam", user_id="1"))
    mem.save_memory("Had a bad day at work.")
    assert "- Sam: Had a bad day at work." in mem.recall_block("lumi", "how was work the other day?")


def test_a_name_you_asked_her_for_is_kept_though_only_she_said_it():
    said = "Lux, you can name it."
    assert M._asked_for("Lux named the birdhouse The Red Fortress.", said)
    assert not M._asked_for("Lux named the birdhouse The Red Fortress.", "I started building a birdhouse.")
    assert not M._asked_for("Lux thinks orange is loud.", said)
    assert not M._asked_for("Likes neon colors.", said)


@pytest.mark.parametrize("fact", ["Inquiring about updates", "Inquires about preference for jazz.", "Find AI responses predictable",
                                  "Has a lighthearted and casual communication style."])
def test_what_you_did_in_the_chat_is_not_a_fact_about_you(fact):
    assert M._is_poisoned_fact(fact) == "only about the chat"


@pytest.mark.parametrize("fact", ["Allergic to walnuts", "Asking Theo to be best man", "Curious about astronomy", "Works on AI at a hospital",
                                  "Responds badly to penicillin", "Studies communication at college"])
def test_a_real_fact_with_such_a_word_is_kept(fact):
    assert M._is_poisoned_fact(fact) == ""


@pytest.mark.parametrize("said,fact,kept", [
    ("lol ok", "Has a humorous disposition", False), ("nothing, thinking", "Currently in a state of thought", False), ("haha", "Enjoys jokes", False),
    ("vegan btw", "Is vegan", True), ("two cats", "Has two cats", True), ("I'm vegetarian", "Does not eat meat", True),
    ("the show is in march", "Has an exhibition coming up", True)])
def test_a_laugh_shows_nothing_about_you(said, fact, kept):
    assert (not M._too_thin(fact, said)) == kept
