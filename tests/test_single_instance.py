"""modules/single_instance.py: a second Lumi stops the background copy or exits cleanly."""

import os

from modules import single_instance as si


def run(tmp_path, monkeypatch, busy, watchdog=True, answer="", service=False, frees_after=None):
    if service:
        monkeypatch.setenv("LUMI_SERVICE", "1")
    else:
        monkeypatch.delenv("LUMI_SERVICE", raising=False)
    state = {"busy": busy, "ticks": 0}

    def sleep(_):
        state["ticks"] += 1
        if frees_after is not None and state["ticks"] >= frees_after:
            state["busy"] = False

    stop = str(tmp_path / "service.stop")
    r = si.ensure_single(ask=lambda _: answer, in_use=lambda: state["busy"], watchdog=lambda: watchdog,
                         sleep=sleep, stop_path=stop, wait_s=5)
    return r, os.path.exists(stop)


def test_free_port_goes_on(tmp_path, monkeypatch):
    assert run(tmp_path, monkeypatch, busy=False) == ("free", False)


def test_stops_background_copy_on_yes(tmp_path, monkeypatch):
    assert run(tmp_path, monkeypatch, busy=True, answer="", frees_after=2) == ("stopped", True)


def test_leaves_background_copy_on_no(tmp_path, monkeypatch):
    assert run(tmp_path, monkeypatch, busy=True, answer="n") == ("exit", False)


def test_gives_up_if_it_never_stops(tmp_path, monkeypatch):
    assert run(tmp_path, monkeypatch, busy=True, answer="y") == ("exit", True)


def test_other_program_on_port_exits(tmp_path, monkeypatch):
    assert run(tmp_path, monkeypatch, busy=True, watchdog=False) == ("exit", False)


def test_service_copy_never_asks(tmp_path, monkeypatch):
    assert run(tmp_path, monkeypatch, busy=True, answer="y", service=True) == ("exit", False)
