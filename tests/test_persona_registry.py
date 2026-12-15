"""The persona table (modules/persona_registry.py) and Duo's name matching on top of it."""
import pytest

from modules import duo
from modules import persona_registry as reg


def test_registry_ids_and_lookup():
    assert reg.ids() == ("lumi", "lux")
    assert reg.get("LUX ").id == "lux"
    assert reg.get("nobody") is None
    assert reg.get("") is None


def test_require_raises_for_unknown():
    assert reg.require("lumi").display == "Lumi"
    for bad in ("shared", "", "shadow"):
        with pytest.raises(ValueError):
            reg.require(bad)


@pytest.mark.parametrize("speaker,expected", [
    ("shadow", "lux"), ("lux", "lux"), ("LUX", "lux"), (" Shadow ", "lux"),
    ("", "lumi"), ("lumi", "lumi"), (None, "lumi"),
    ("my-custom-persona", "lumi"), ("user", "lumi"),
])
def test_persona_of_maps_speakers(speaker, expected):
    assert reg.persona_of(speaker) == expected
    assert reg.by_speaker(speaker).id == expected


def test_speaker_of_and_display():
    assert reg.speaker_of("lux") == "shadow"
    assert reg.speaker_of("lumi") == "lumi"          # "" for Lumi becomes her id
    assert reg.display("shadow") == "Lux"
    assert reg.display("") == "Lumi"
    assert reg.display("custom-id") == "Lumi"
    with pytest.raises(ValueError):
        reg.speaker_of("nobody")


def test_normalize_names_aliases():
    assert reg.normalize_names("hey Shadow Lumi, hi") == "hey lux, hi"
    assert reg.normalize_names("EVIL   lumi?") == "lux?"
    assert reg.normalize_names("just lumi") == "just lumi"
    assert reg.normalize_names("") == ""
    assert reg.normalize_names(None) == ""


def test_first_named_and_alternation():
    pos = reg.first_named("Lumi and Lux, hello")
    assert set(pos) == {"lumi", "lux"} and pos["lumi"] < pos["lux"]
    assert reg.first_named("shadow lumi?") == {"lux": 0, "lumi": 7} or set(reg.first_named("shadow lumi?")) == {"lux"}
    assert reg.first_named("nobody here") == {}
    assert reg.first_named("Lumi and Lux", ("lux",)).keys() == {"lux"}
    assert reg.names_alternation() == "lumi|lux"
    assert reg.names_alternation(("lux",)) == "lux"


def test_names_match_whole_words_only():
    assert reg.first_named("luxury cars and illumination") == {}


@pytest.mark.parametrize("text,expected", [
    ("Lux, hi", "shadow"),
    ("shadow lumi, hi", "shadow"),
    ("evil lumi?", "shadow"),
    ("lumi and lux", "both"),
    ("Lumi what", "lumi"),
    ("hey shadow, talk", ""),
    ("what's up", ""),
    ("you two, listen", "both"),
])
def test_duo_named(text, expected):
    assert duo.named(text) == expected


def test_hey_shadow_is_still_addressed_to_shadow():
    assert duo.addressed_to_shadow("hey shadow, talk") is True
    assert duo.named("hey shadow, talk") == ""
