"""Accessory toggles (modules/vts_toggle_manager.py) and the mood attitude layer
(modules/vts_personality_animator.py). No VTube Studio: hotkey firing is faked."""
import random

import pytest

from modules import vts_personality_animator as vpa
from modules import vts_toggle_manager as vtm


# ── toggle config ──

def test_parse_list_items_only_with_sense_and_combo():
    text = """
Prose line: not a toggle
name: HotkeyName @ key combo
- frog_hat: ToggleFrogHat @ ctrl+shift+1
- `neko_mode`: "ToggleNekoEarsAndTail"
* jacket: not remove_jacket
- bad name!: x
- duckling: ToggleDuckling @ rm -rf
<!--
- hidden: Hidden @ ctrl+9
-->
"""
    toggles, combos = vtm.parse_toggles(text)
    assert toggles == {"frog_hat": ("ToggleFrogHat", 1), "neko_mode": ("ToggleNekoEarsAndTail", 1),
                       "jacket": ("remove_jacket", -1), "duckling": ("ToggleDuckling", 1)}
    assert combos == {"togglefroghat": "ctrl+shift+1"}          # a junk combo is dropped


def test_load_config_merges_lumi_md(tmp_path):
    p = tmp_path / "LUMI.md"
    p.write_text("## Rules\nx\n\n## VTube Studio Toggles\n- frog_hat: ToggleFrogHat @ ctrl+shift+1\n"
                 "- hat: BigHat\n\n## Model\n- x: y\n", encoding="utf-8")
    toggles, combos = vtm.load_config(str(p))
    assert toggles["frog_hat"] == ("ToggleFrogHat", 1) and toggles["hat"] == ("BigHat", 1)
    assert toggles["jacket"] == vtm.DEFAULT_TOGGLES["jacket"]
    assert vtm.load_config(str(tmp_path / "missing.md"))[0] == vtm.DEFAULT_TOGGLES


# ── toggle manager ──

def mgr(**kw):
    return vtm.VTSToggleManager({**vtm.DEFAULT_TOGGLES, "frog_hat": ("ToggleFrogHat", 1)},
                                {"togglefroghat": "ctrl+shift+1"}, **kw)


def test_set_fires_only_when_state_changes():
    m, fired = mgr(), []
    fire = lambda p: fired.append((p.hotkey, p.combo)) or True
    assert m.set("frog_hat", True, fire) == (True, True, None)
    assert m.set("frog_hat", True, fire) == (False, True, None)
    assert m.set("FROG_HAT", False, fire) == (True, False, None)
    assert fired == [("ToggleFrogHat", "ctrl+shift+1")] * 2


def test_none_flips_and_inverse_sense():
    m, fired = mgr(), []
    fire = lambda p: fired.append(p.hotkey) or True
    assert m.is_on("jacket")                                     # remove_jacket off = jacket on
    assert m.set("jacket", None, fire) == (True, False, None)    # flip: take it off
    assert m.states()["jacket"] is False and fired == ["remove_jacket"]
    assert m.set("hat", None, fire)[1] is True


def test_failed_fire_keeps_old_state():
    m = mgr()
    changed, now, err = m.set("hat", True, lambda p: False)
    assert (changed, now) == (False, False) and "failed" in err
    assert not m.is_on("hat")


def test_unknown_name_and_missing_hotkey():
    m = mgr()
    assert "unknown toggle" in m.set("crown", True, lambda p: True)[2]
    known = ["hat", "remove_jacket"]
    assert "no hotkey named 'skirt'" in m.set("skirt", True, lambda p: True, known)[2]
    # a key combo can still reach a hotkey the API didn't list
    assert m.set("frog_hat", True, lambda p: True, known)[0]
    assert m.set("skirt", True, lambda p: True, known, {"skirt": "ctrl+7"})[0]


def test_shared_raw_store_and_resync():
    raw = {}
    m = mgr(raw=raw)
    m.set("hat", True, lambda p: True)
    assert raw == {"hat": True}
    raw["hat"] = False                                           # an emotion hotkey flipped it
    assert not m.is_on("hat")
    m.resync({"jacket": False, "nope": True})
    assert raw["remove_jacket"] is True


def test_vtube_studio_routes_through_manager(monkeypatch):
    from modules import vtubeStudio
    v = vtubeStudio.VtubeStudio.__new__(vtubeStudio.VtubeStudio)
    v._toggle_state = {}
    v._hotkey_cache = {}
    v._toggles = vtm.VTSToggleManager(dict(vtm.DEFAULT_TOGGLES), {}, raw=v._toggle_state)
    sent = []
    monkeypatch.setattr(v, "_trigger_via_keyboard", lambda name, combo=None: sent.append((name, combo)) or True,
                        raising=False)
    assert v.set_expression_state("jacket", False) == (True, False, None)
    assert v.set_expression_state("jacket", None) == (True, True, None)
    assert sent == [("remove_jacket", "ctrl+6")] * 2          # the built-in key combo
    assert v.list_expression_states()["jacket"] is True
    assert "hat" in v.list_expression_names()


# ── attitude layer ──

def test_attitude_from_mood():
    # her resting mood shows as the bratty face, not a blank (or angry) one
    assert vpa.attitude_from_mood({"smugness": 40, "annoyance": 10, "curiosity": 50, "energy": 60}) == ("bratty", 1.0)
    # a little annoyance or a couple of barge-ins doesn't make her pout
    assert vpa.attitude_from_mood({"annoyance": 50, "interruption_streak": 2, "energy": 60})[0] == "bratty"
    name, k = vpa.attitude_from_mood({"smugness": 85, "annoyance": 10, "curiosity": 50, "energy": 60})
    assert name == "smug" and 0.8 < k <= 1
    assert vpa.attitude_from_mood({"smugness": 85, "annoyance": 90, "energy": 60})[0] == "annoyed"
    assert vpa.attitude_from_mood({"annoyance": 10, "interruption_streak": 4, "energy": 60})[0] == "annoyed"
    assert vpa.attitude_from_mood({"energy": 10})[0] == "sleepy"
    assert vpa.attitude_from_mood({"curiosity": 95, "energy": 60})[0] == "curious"


def run(anim, seconds, busy=False, start=0.0, fps=60):
    out, t = None, start
    for _ in range(int(seconds * fps)):
        t += 1 / fps
        out = anim.update(t, 1 / fps, busy)
    return out, t


def test_blends_in_smoothly_and_back_out():
    mood = {"smugness": 95, "annoyance": 0, "energy": 60}
    a = vpa.PersonalityAnimator(lambda: mood, random.Random(1))
    first = a.update(0.016, 0.016)
    assert abs(first["head_z"]) < 0.5                            # no jump on the first frame
    out, t = run(a, 4.0, start=0.016)
    assert out["head_z"] == pytest.approx(vpa.ATTITUDES["smug"]["head_z"], abs=1.5) or a._flick_start
    assert out["smile"] > 0.2 and out["gaze_x"] > 0.2
    mood.update(smugness=40)
    a._flick_start = None
    a.rng = random.Random(2)
    out, _ = run(a, 5.0, start=t)
    rest = vpa.ATTITUDES["bratty"]                               # back to her bratty resting face
    assert a.cur["head_z"] == pytest.approx(rest["head_z"], abs=0.2)
    assert a.cur["smile"] == pytest.approx(rest["smile"], abs=0.05)


def test_busy_scales_attitude_down():
    mood = {"annoyance": 90, "energy": 60}
    calm = vpa.PersonalityAnimator(lambda: mood, random.Random(3))
    busy = vpa.PersonalityAnimator(lambda: mood, random.Random(3))
    run(calm, 5.0)
    run(busy, 5.0, busy=True)
    assert abs(busy.cur["smile"]) == pytest.approx(abs(calm.cur["smile"]) * vpa.BUSY_SCALE, rel=0.05)


def test_mischief_flick_snaps_in_and_decays():
    a = vpa.PersonalityAnimator(lambda: {"smugness": 95, "energy": 60}, random.Random(4))
    a.update(0.0, 0.0)
    a._next_flick = 1.0
    base = a.update(0.99, 0.0)["head_z"]
    a.update(1.0, 0.0)
    peak = a.update(1.0 + vpa.FLICK_ATTACK, 0.0)["head_z"]
    assert peak - base > 5
    late = a.update(1.0 + vpa.FLICK_ATTACK + vpa.FLICK_DECAY * 2, 0.0)["head_z"]
    assert abs(late - base) < 1


def test_resting_face_is_bratty_and_lively_and_mood_errors_are_safe():
    a = vpa.PersonalityAnimator(lambda: {"smugness": 40, "energy": 60}, random.Random(5))
    kinds, t = set(), 0.0
    for _ in range(600):                                         # 60 s at 10 fps
        t += 0.1
        out = a.update(t, 0.1)
        if a._flick_start is not None:
            kinds.add(a._flick_kind)
    assert a.attitude == "bratty" and a.cur["smile"] > 0.15 and a.cur["bly"] > 0.1
    assert len(kinds) >= 2                                       # several kinds of flick in a minute
    bad = vpa.PersonalityAnimator(lambda: 1 / 0)
    assert all(v == 0 for v in bad.update(1.0, 0.016).values())


class FixedPersona:
    def __init__(self, **offsets):
        self.out = {c: 0.0 for c in vpa.CHANNELS}
        self.out.update(offsets)

    def update(self, now, dt, busy=False):
        return dict(self.out)


def test_compute_frame_adds_the_offsets():
    import copy
    import types
    from modules import stage_motion
    s = stage_motion.StageMotion(types.SimpleNamespace(AI_speaking=False, last_message_time=0))
    s._persona = FixedPersona()
    twin = copy.deepcopy(s)
    twin._persona = FixedPersona(smile=0.4, head_z=6.0, gaze_x=0.3)
    a, b = s.frame(1000.0), twin.frame(1000.0)
    smile, head_z = stage_motion.CUBISM_SMILE, stage_motion.CUBISM_HEAD["z"]
    assert b[smile] == pytest.approx(min(1.0, a[smile] + 0.4), abs=1e-6)
    assert b[head_z] == pytest.approx(a[head_z] + 6.0, abs=1e-6)
    ex = stage_motion.CUBISM_EXTRA["ex"]
    assert b[ex] == pytest.approx(max(-1, min(1, a[ex] + 0.3)), abs=1e-6)


def test_tool_schema_lists_configured_toggles():
    from modules import prompter
    assert "vts_toggle_accessory" in prompter._KNOWN_TOOL_NAMES
    schema = next(x for x in prompter.EXTRA_TOOL_SCHEMAS if x["function"]["name"] == "vtube_set_expression")
    assert all(n in schema["function"]["description"] for n in vtm.toggle_names())
