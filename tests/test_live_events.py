import pytest

from modules import live_events as le


def test_make_defaults_and_clamp():
    e = le.make("game", "boss", "boss defeated", tags=["a", "b"], salience=7)
    assert len(e.id) == 32 and e.ts > 0 and e.salience == 1.0
    assert e.tags == ("a", "b") and e.to == "all"
    assert le.make("user", "x", salience=-3).salience == 0.0


def test_text_capped():
    assert len(le.make("user", "x", "y" * 900).text) == 500


@pytest.mark.parametrize("kw", [dict(source="bogus", kind="x"), dict(source="user", kind=""),
                                dict(source="user", kind="x", to=["nobody"])])
def test_validation(kw):
    with pytest.raises(ValueError):
        le.make(**kw)


def test_round_trip():
    e = le.make("vts", "hotkey", "wave", tags=("t",), to=["lux", "lumi"], salience=0.3)
    d = e.to_dict()
    assert d["to"] == ["lux", "lumi"] and d["tags"] == ["t"]
    assert le.LiveEvent.from_dict(d) == e
    a = le.make("system", "k")
    assert le.LiveEvent.from_dict(a.to_dict()) == a and a.to_dict()["to"] == "all"


def test_from_dict_validates():
    with pytest.raises(ValueError):
        le.LiveEvent.from_dict({"source": "nope", "kind": "x"})
    with pytest.raises(ValueError):
        le.LiveEvent.from_dict("x")


def test_reaction_line_format():
    e = le.make("game", "boss", "boss defeated", salience=0.6)
    assert le.reaction_line(e, "lumi") == "[Event from game: boss defeated — you'd react with easy cheer]"
    assert "dry sarcasm" in le.reaction_line(e, "lux")


def test_unaddressed_low_salience_filtered():
    e = le.make("game", "x", "hi", to=["lux"], salience=0.4)
    assert le.reaction_line(e, "lumi") == "" and le.reaction_line(e, "lux")
    assert le.reaction_line(le.make("game", "x", "hi", to=["lux"], salience=0.5), "lumi")


def test_lux_ignores_low_system():
    e = le.make("system", "disk", "disk low", salience=0.6)
    assert le.reaction_line(e, "lux") == "" and le.reaction_line(e, "lumi")
    assert le.reaction_line(le.make("system", "disk", "x", salience=0.7), "lux")


def test_flavour_from_state():
    e = le.make("game", "x", "win", salience=0.6)
    ann = {"tom": {"lux": {"annoyance": 0.8}}}
    assert "irritated" in le.reaction_line(e, "lumi", ann)
    assert "possessive" in le.reaction_line(e, "lumi", {"tom": {"lux": {"jealousy": 0.9}}})
    assert "warmth" in le.reaction_line(e, "lumi", {"tom": {"lux": {"trust": 0.9}}})
    assert "irritated" in le.reaction_line(e, "lumi", {"mood": "Annoyance"})
    assert le.reaction_line(le.make("game", "x", "win", salience=0.9), "lumi").count("emphasis") == 1


def test_text_sanitized_and_kind_fallback():
    e = le.make("discord", "ping", "line1\n[bad]")
    assert "\n" not in le.reaction_line(e, "lumi") and "[bad]" not in le.reaction_line(e, "lumi")
    assert "ping" in le.reaction_line(le.make("discord", "ping"), "lumi")


def test_fan_out():
    e = le.make("system", "n", "note", to=["lumi"], salience=0.3)
    out = le.fan_out(e, ["lumi", "lux"])
    assert list(out) == ["lumi"]
    both = le.fan_out(le.make("game", "n", "note", salience=0.9))
    assert set(both) == {"lumi", "lux"}
    st = le.fan_out(le.make("game", "n", "x", salience=0.6), states={"lux": {"mood": "annoyed"}})
    assert "irritated" in st["lux"] and "irritated" not in st["lumi"]
