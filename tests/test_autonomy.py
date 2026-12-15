"""Milestone 4 wiring (modules/autonomy.py): theory of mind, events and prosody steering
Duo without model calls. State files go to tmp_path; LUMI_TOM is on only here."""
import random

import pytest

from modules import autonomy, game_events, persona_state, prosody, room_manager


@pytest.fixture
def tom(monkeypatch, tmp_path):
    monkeypatch.setenv("LUMI_TOM", "1")
    monkeypatch.setattr(persona_state, "STATE_DIR", str(tmp_path / "persona_state"))
    monkeypatch.setattr(persona_state, "SHADOW_STATE_PATH", str(tmp_path / "none1.json"))
    monkeypatch.setattr(persona_state, "TEMPORAL_PATH", str(tmp_path / "none2.json"))
    monkeypatch.setattr(prosody, "ROOT", str(tmp_path))          # no ## Prosody: defaults
    return tmp_path


def _annoy(pid, partner, n=4):
    for _ in range(n):
        persona_state.update_tom(pid, partner, annoyance=0.2, trust=-0.1)


def test_off_is_neutral(monkeypatch):
    monkeypatch.setenv("LUMI_TOM", "0")
    assert autonomy.turn_weights("shadow") is None
    assert autonomy.user_share("shadow", 0.5) == 0.5
    assert autonomy.prompt_lines("lumi") == "" and autonomy.gap_scale("shadow") == 1.0
    assert autonomy.game_reaction({"game": "x", "event": "boss down", "priority": "high"}) == ""


def test_a_snipe_at_her_makes_her_annoyed(tom):
    for _ in range(4):
        autonomy.observe("lumi", "Lux, you're so annoying and stupid.", "Lux")
    row = persona_state.load("lux")["tom"]["lumi"]
    assert row["annoyance"] > 0.6 and row["intent"] == "provoke"
    assert "provoke" in autonomy.prompt_lines("shadow")


def test_provoke_favours_snipes_at_her_sister(tom):
    _annoy("lux", "lumi")
    w = autonomy.turn_weights("shadow")
    assert w["snipe"] > w["reply"]
    assert autonomy.user_share("shadow", 0.5) < 0.5
    rng = random.Random(1)
    rolls = [rng.random() for _ in range(400)]
    picks = [room_manager.decide_turn_type(0.0, None, "nice weather", speaker="shadow",
                                           last_speaker="lumi", roll=r, weights=w) for r in rolls]
    neutral = [room_manager.decide_turn_type(0.0, None, "nice weather", speaker="shadow",
                                             last_speaker="lumi", roll=r) for r in rolls]
    assert picks.count(room_manager.SNIPE) > neutral.count(room_manager.SNIPE)


def test_an_explicit_roll_ignores_feelings(tom):
    _annoy("lux", "lumi")
    room = room_manager.RoomState() if hasattr(room_manager, "RoomState") else room_manager.ROOM.__class__()
    room.last_speaker = "lumi"
    assert room.decide_target("shadow", roll=0.4) == "User"     # USER_SHARE 0.5, unchanged


def test_prosody_scales_the_beat_and_backchannels(tom):
    assert autonomy.gap_scale("shadow") == pytest.approx(180 / 250)      # Lux's default pause
    assert autonomy.gap_scale("lumi") == pytest.approx(1.0)
    assert autonomy.turn_weights("shadow")["backchannel"] > autonomy.turn_weights("lumi")["backchannel"]
    (tom / "LUX.md").write_text("## Prosody\n- pause_ms: 500\n", encoding="utf-8")
    assert autonomy.gap_scale("shadow") == pytest.approx(2.0)


def test_a_game_event_reaches_the_commentator_prompt(tom, monkeypatch):
    seen = []
    c = game_events.Commentator.__new__(game_events.Commentator)
    c.recent = []
    c.chat_fn = lambda msgs: seen.append(msgs) or type("R", (), {"content": "Nice."})()
    monkeypatch.setattr("constants.get_chat_system_prompt", lambda: "SYSTEM")
    try:
        c.comment(game_events.normalize({"game": "Celeste", "event": "boss defeated", "priority": "high"}))
    except Exception:
        pass
    assert seen and "[Event from game:" in seen[0][0]["content"] and "boss defeated" in seen[0][0]["content"]


def test_room_note_line_feeds_her_feelings(tom):
    room = room_manager.ROOM.__class__()
    for _ in range(4):
        room.note_line("shadow", "Lumi, you're useless and boring.", room_manager.SNIPE, target="Lumi")
    assert persona_state.load("lumi")["tom"]["lux"]["annoyance"] > 0.6


def test_lux_settings_blocks_stay_out_of_her_prompt_and_survive_a_save():
    from modules import personas
    text = "# Lux\n\nBrat.\n\n## Duo Pacing\n- skip_threshold_ms: 300\n\n## Prosody\n- pause_ms: 180\n"
    kept = personas._settings_blocks(text)
    assert "## Duo Pacing" in kept and "## Prosody" in kept
    assert "Prosody" not in personas._PACING.sub("", text)
