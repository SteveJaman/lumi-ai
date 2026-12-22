"""DPI and multi-monitor mapping for vision clicks: 100%, 125% and 150% scaling, a monitor left of the
primary (negative origin), and the refusal when the process is not per-monitor aware. Pure arithmetic,
so it runs on any OS. The real click on a real screen is a Windows live check."""

import asyncio

import pytest

from modules import automation_stop
from modules import dpi_map
from modules import vision_click as vc

MAX = vc.MODEL_MAX_SIDE


def physical(logical_w, logical_h, scale):
    return round(logical_w * scale), round(logical_h * scale)


@pytest.mark.parametrize("dpi, scale", [(96, 1.0), (120, 1.25), (144, 1.5)])
def test_scale_factor_for_100_125_150(dpi, scale):
    assert dpi_map.scale_factor(dpi) == pytest.approx(scale)


@pytest.mark.parametrize("scale", [1.0, 1.25, 1.5])
def test_a_button_lands_on_its_physical_centre_at_every_scale(scale):
    # A 1920x1080 logical display; the grab is physical, so 1.5x is 2880x1620 pixels.
    cw, ch = physical(1920, 1080, scale)
    sent = dpi_map.model_size(cw, ch, MAX)
    # A button whose physical centre is at (cx, cy); the model reports a box in its own (sent) pixels.
    cx, cy = round(cw * 0.7), round(ch * 0.4)
    k = sent[0] / cw
    model_box = (round((cx - 20) * k), round((cy - 10) * k), round(40 * k), round(20 * k))
    left, top, w, h = dpi_map.to_screen(model_box, sent, (cw, ch), (0, 0))
    px, py = dpi_map.centre((left, top, w, h))
    assert abs(px - cx) <= 2 and abs(py - cy) <= 2


def test_150_percent_would_miss_if_the_logical_size_were_used():
    # The mistake this guards: mapping with the logical size (1920) while the grab is physical (2880).
    cw, ch = physical(1920, 1080, 1.5)
    sent = dpi_map.model_size(cw, ch, MAX)
    cx, cy = round(cw * 0.7), round(ch * 0.4)
    k = sent[0] / cw
    model_box = (round((cx - 20) * k), round((cy - 10) * k), round(40 * k), round(20 * k))
    naive = (model_box[0] * 1920 / sent[0], model_box[1] * 1080 / sent[1])
    assert abs(naive[0] - cx) > 100            # far off, which is why the physical size is used


def test_model_size_keeps_small_screens_and_scales_big_ones():
    assert dpi_map.model_size(1280, 720, MAX) == (1280, 720)
    assert dpi_map.model_size(2880, 1620, MAX) == (1280, 720)
    assert dpi_map.model_size(1620, 2880, MAX) == (720, 1280)


def test_a_monitor_left_of_the_primary_has_a_negative_origin():
    # Primary at (0,0) 1920x1080; a 1920x1080 monitor to its left has the virtual origin (-1920, 0).
    virt_origin = (-1920, 0)
    captured = (3840, 1080)                       # both monitors, physical
    sent = dpi_map.model_size(captured[0], captured[1], MAX)   # (1280, 360)
    # A box at the left monitor's centre, in the sent image.
    model_box = (round(960 * sent[0] / captured[0]), round(540 * sent[1] / captured[1]), 20, 20)
    left, top, w, h = dpi_map.to_screen(model_box, sent, captured, virt_origin)
    px, py = dpi_map.centre((left, top, w, h))
    assert px < 0                                  # left of the primary
    assert dpi_map.inside((px, py), (-1920, 0, 1920, 1080))
    assert not dpi_map.inside((px, py), (0, 0, 1920, 1080))


def test_scale_factor_refuses_nonsense():
    assert dpi_map.scale_factor(0) == 1.0
    assert dpi_map.scale_factor("x") == 1.0


def test_awareness_off_windows_is_none_and_setting_is_a_no_op(monkeypatch):
    monkeypatch.setattr(dpi_map.sys, "platform", "linux")
    assert dpi_map.process_awareness() is None
    assert dpi_map.set_awareness_at_boot() == "not Windows"


class _Ctx:
    async def confirm(self, name, preview):
        pytest.fail("no approval should be asked when the DPI check fails")


def test_a_process_that_is_not_per_monitor_aware_refuses_to_click(monkeypatch):
    monkeypatch.setenv("LUMI_VISION_ACTOR", "1")
    monkeypatch.setattr(automation_stop, "halted", lambda: False)
    monkeypatch.setattr(automation_stop, "should_yield", lambda signals=None: False)
    monkeypatch.setattr(dpi_map, "process_awareness", lambda: 0)
    monkeypatch.setattr(vc, "_look", lambda *a: pytest.fail("never look when unaware"))
    out = asyncio.run(vc.run_tool("vision_click", {"target": "Save"}, _Ctx()))
    assert "per-monitor DPI awareness" in out


def test_the_boot_switch_is_read_from_env_or_the_env_file(monkeypatch, tmp_path):
    f = tmp_path / ".env"
    monkeypatch.delenv("LUMI_VISION_ACTOR", raising=False)
    assert dpi_map.wanted_at_boot(str(f)) is False                 # no file
    f.write_text("OTHER=1\nLUMI_VISION_ACTOR=1\n")
    assert dpi_map.wanted_at_boot(str(f)) is True
    import os
    assert "OTHER" not in os.environ                               # nothing else is loaded early
    monkeypatch.setenv("LUMI_VISION_ACTOR", "0")
    assert dpi_map.wanted_at_boot(str(f)) is False                 # the environment wins
