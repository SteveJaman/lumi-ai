"""Two-slot web fallback avatar: Lux's own Live2D face beside Lumi's while VTube Studio
is down (modules/avatar_stage.py, modules/stage_motion.py, web/vts-fallback.js)."""
import json
import os
import types

import pytest

from modules import avatar_stage as av
from modules import stage_motion as sm

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def _web(name):
    return open(os.path.join(ROOT, "web", name), encoding="utf-8").read()


@pytest.fixture
def models(tmp_path, monkeypatch):
    cfg = tmp_path / "avatars"
    cfg.mkdir()
    monkeypatch.setattr(av, "FOLDER", str(cfg))
    monkeypatch.setattr(av, "_lite", lambda: False)
    out = {}
    for who, entry in (("lumi", "ariu.model3.json"), ("lux", "lux.model3.json")):
        d = tmp_path / who
        d.mkdir()
        (d / entry).write_text("{}", encoding="utf-8")
        (d / "tex.png").write_bytes(b"png")
        out[who] = d
    return cfg, out


def _configure(cfg, name, folder):
    (cfg / name).write_text(json.dumps({"folder": str(folder)}), encoding="utf-8")


def test_each_sister_has_her_own_model_folder(models):
    cfg, d = models
    _configure(cfg, "live2d.json", d["lumi"])
    _configure(cfg, "live2d_lux.json", d["lux"])
    assert av.live2d_status("lumi")["entry"] == "ariu.model3.json"
    assert av.live2d_status("lux")["entry"] == "lux.model3.json"
    assert av.live2d_status()["entry"] == "ariu.model3.json"          # old callers: Lumi's


def test_lux_without_her_own_config_has_no_model(models):
    cfg, d = models
    _configure(cfg, "live2d.json", d["lumi"])
    assert av.live2d_status("lux")["model"] is False                    # never Lumi's model in her slot


def test_an_unknown_name_reads_no_config(models):
    cfg, d = models
    _configure(cfg, "live2d_..json", d["lux"])
    assert av.live2d_folder("..") is None
    assert av.live2d_folder("../x") is None


def test_lux_files_are_served_only_from_her_folder(models):
    cfg, d = models
    _configure(cfg, "live2d_lux.json", d["lux"])
    folder = av.live2d_folder("lux")
    assert av.safe_file(folder, "tex.png")
    assert av.safe_file(folder, "../lumi/tex.png") is None


def _sig(**kw):
    base = dict(AI_speaking=False, speaking_as="", last_message_time=0.0, history=[])
    base.update(kw)
    return types.SimpleNamespace(**base)


def test_each_face_talks_only_on_her_own_lines():
    sig = _sig(AI_speaking=True, speaking_as="shadow")
    lumi, lux = sm.StageMotion(sig), sm.StageMotion(sig, persona="lux")
    lumi.alone = lambda: False                       # Lux's face is on screen
    assert lux.my_line_playing() and not lumi.my_line_playing()
    sig.speaking_as = ""
    assert lumi.my_line_playing() and not lux.my_line_playing()
    sig.AI_speaking = False
    assert not lumi.my_line_playing() and not lux.my_line_playing()


def test_lumis_face_talks_for_lux_while_lux_has_no_face_shown():
    sig = _sig(AI_speaking=True, speaking_as="shadow")
    assert sm.StageMotion(sig).my_line_playing()


def test_lux_frames_go_to_her_own_subscribers():
    from modules import socketIO
    srv = socketIO.SocketIOServer.__new__(socketIO.SocketIOServer)
    srv._stage_subscribers, srv._stage_subscribers_lux = set(), set()
    assert srv._stage_subs_for({"who": "lux"}) is srv._stage_subscribers_lux
    assert srv._stage_subs_for({"who": "lumi"}) is srv._stage_subscribers
    assert srv._stage_subs_for(None) is srv._stage_subscribers         # old clients


def test_the_status_says_who_is_in_the_chat_and_luxs_vts():
    import inspect
    from modules import socketIO
    src = inspect.getsource(socketIO.SocketIOServer._handle_status)
    assert '"chat_mode"' in src and '"vts_lux"' in src


def test_the_lux_routes_are_paths_so_her_textures_resolve():
    import inspect
    src = inspect.getsource(av.register)
    assert '"/api/avatar/live2d/{who}/file/{tail:.*}"' in src
    assert '"/api/avatar/live2d/{who}/status"' in src


def test_web_fallback_has_a_slot_per_sister():
    js = _web("vts-fallback.js")
    assert "vts_lux_status" in js and "lumi:chatmode" in js
    assert "export function slotsFor" in js
    assert "mode === 'duo' || mode === 'shadow'" in js                # Lux's slot only while she's in the chat
    stage = _web("live2d-stage.js")
    assert "avatar_frame_${who}" in stage and "{ who }" in stage
    assert "lumi:chatmode" in _web("app.js")


def test_both_sisters_draw_on_one_shared_canvas():
    # The Live2D plugin keeps one global shader set tied to the first WebGL context: a second
    # canvas draws nothing. Both slots share the slot row's one canvas, which follows the panel.
    stage = _web("live2d-stage.js")
    assert "sceneFor(opts.scene || host, PIXI)" in stage
    assert "this.app.resize(); this.fitAll();" in stage
    assert "scene: box" in _web("vts-fallback.js")


def test_stage_drives_every_model_from_the_scene_ticker():
    """The plugin only finds a clock through window.PIXI; without one, models draw but never move."""
    stage = _web("live2d-stage.js")
    assert "{ autoUpdate: false }" in stage
    assert "model.update(this.app.ticker.deltaMS)" in stage
