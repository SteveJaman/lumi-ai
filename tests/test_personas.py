"""Personas (modules/personas.py): Lumi, Lux and your own in the chat."""
import pytest

from modules import personas, shadow


@pytest.fixture
def store(tmp_path, monkeypatch):
    monkeypatch.setattr(personas, "STORE_PATH", str(tmp_path / "personas.json"))
    monkeypatch.setattr(shadow, "STATE_PATH", str(tmp_path / "shadow_state.json"))
    lux = tmp_path / "LUX.md"
    lux.write_text("# Lux\n\nYou are Lux.\n\n## Duo Pacing\nskip_threshold_ms: 400\n", encoding="utf-8")
    monkeypatch.setattr(shadow, "PERSONA_PATH", str(lux))
    monkeypatch.setattr(shadow, "LORE_PATH", str(tmp_path / "LUX_LORE.md"))
    monkeypatch.setenv("LUMI_SHADOW", "1")
    monkeypatch.setattr(shadow, "_apply_look", lambda on: None)
    return tmp_path


def test_add_switch_and_prompt(store):
    p = personas.create({"name": "Nova", "tagline": "A starship AI.", "color": "#112233",
                         "personality": "Calm. Calls {host} captain.", "backstory": "Built in orbit."})
    assert personas.active_custom() is None and personas.mode() == "lumi"
    personas.set_active(p["id"])
    assert personas.mode() == p["id"] and personas.reply_speaker() == p["id"]
    prompt = personas.custom_prompt(personas.active_custom(), "Anthony")
    assert prompt.startswith("You are Nova. A starship AI.") and "Calls Anthony captain." in prompt
    assert "Built in orbit." in personas.backstory_block(p, "Anthony")
    from constants import get_chat_system_prompt
    assert get_chat_system_prompt("Anthony").startswith("You are Nova.")
    assert not get_chat_system_prompt("Anthony", agent=True).startswith("You are Nova.")   # agent mode stays Lumi
    personas.set_active("shadow")                  # Lux (or Duo, or !lux_on) turns yours off
    assert personas.active_custom() is None and personas.reply_speaker() == "shadow"
    personas.set_active("lumi")
    assert personas.reply_speaker() == ""


def test_validation_and_delete(store):
    for bad in ({"name": ""}, {"name": "Lux"}, {"name": "x" * 41}, {"name": "Ok", "color": "red"},
                {"name": "Ok", "personality": 5}):
        with pytest.raises(ValueError):
            personas.create(bad)
    p = personas.create({"name": "Ok"})
    with pytest.raises(ValueError):
        personas.create({"name": "ok"})                 # same name
    personas.set_active(p["id"])
    personas.update(p["id"], {"tagline": "new line"})
    assert personas.get(p["id"])["tagline"] == "new line"
    personas.delete(p["id"])
    assert personas.get(p["id"]) is None and personas.mode() == "lumi"
    for pid in ("lumi", "shadow"):
        with pytest.raises(ValueError):
            personas.delete(pid)


def test_saving_lux_keeps_her_pacing_settings(store):
    out = personas.save_lux({"personality": "# Lux\n\nShe is louder now.", "backstory": "She came second."})
    text = (store / "LUX.md").read_text(encoding="utf-8")
    assert "She is louder now." in text and "## Duo Pacing" in text and "skip_threshold_ms: 400" in text
    assert "Duo Pacing" not in out["personality"] and out["backstory"] == "She came second."


def test_listing_has_lumi_lux_and_yours(store):
    personas.create({"name": "Nova"})
    ids = [p["id"] for p in personas.listing()["personas"]]
    assert ids[:2] == ["lumi", "shadow"] and len(ids) == 3


def test_lux_profile_is_her_file_in_sections_and_saves_back(store):
    (store / "LUX.md").write_text("# Lux\n\nYou are Lux, {host}'s brat.\n\n## Who you are\n- Loud.\n- Keeps score.\n\n"
                                  "## How you talk\nFast.\n\n## Duo Pacing\nskip_threshold_ms: 400\n", encoding="utf-8")
    p = personas.lux_profile()
    assert p["intro"] == "You are Lux, {host}'s brat."
    assert [s["title"] for s in p["sections"]] == ["Who you are", "How you talk"]
    assert p["pacing"] == "skip_threshold_ms: 400"
    before = (store / "LUX.md").read_text(encoding="utf-8")
    personas.save_lux_profile(p)                                      # unchanged: same file
    assert (store / "LUX.md").read_text(encoding="utf-8") == before
    p["sections"][1]["body"] = "Fast, and never quiet."
    p["sections"].append({"title": "Her snacks", "body": "Strawberry everything."})
    p["sections"].append({"title": "Duo Pacing", "body": "skip_threshold_ms: 0"})   # settings stay from disk
    out = personas.save_lux_profile({**p, "backstory": "She came second."})
    text = (store / "LUX.md").read_text(encoding="utf-8")
    assert "## Her snacks\nStrawberry everything." in text and "skip_threshold_ms: 400" in text
    assert "skip_threshold_ms: 0" not in text and out["backstory"] == "She came second."
    assert "Fast, and never quiet." in shadow.persona_prompt("Anthony")
    for bad in ({"intro": 1, "sections": []}, {"intro": "", "sections": []},
                {"intro": "x", "sections": [{"title": "", "body": "y"}]}):
        with pytest.raises(ValueError):
            personas.save_lux_profile(bad)


def test_saving_keeps_the_files_own_line_endings(store):
    (store / "LUX.md").write_bytes(b"# Lux\r\n\r\nYou are Lux.\r\n\r\n## Who you are\r\nLoud.\r\n")
    personas.save_lux_profile(personas.lux_profile())
    raw = (store / "LUX.md").read_bytes()
    assert b"\r\n" in raw and b"\n" not in raw.replace(b"\r\n", b"")
