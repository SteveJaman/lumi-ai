"""Always-on Lumi: the watchdog, the logon-task installer, Tailscale setup and the phone app files."""

import json
import os
import sys

import pytest

sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(__file__)), "scripts"))

import install_lumi_service as inst  # noqa: E402
import lumi_service as svc  # noqa: E402
import setup_tailscale as ts  # noqa: E402

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


@pytest.fixture
def paths(tmp_path, monkeypatch):
    for name, fname in (("TASKS", ""), ("LOG_PATH", "service.log"), ("STOP_PATH", "service.stop"),
                        ("PID_PATH", "service.pid")):
        monkeypatch.setattr(svc, name, str(tmp_path / fname) if fname else str(tmp_path))
    return tmp_path


class FakeProc:
    def __init__(self, polls, on_poll=None):
        self.polls, self.on_poll, self.terminated = list(polls), on_poll, False

    def poll(self):
        if self.on_poll:
            self.on_poll()
        return self.polls.pop(0) if self.polls else 0

    def terminate(self):
        self.terminated = True
        self.polls = [1]

    def kill(self):
        pass

    def wait(self, timeout=None):
        return 1


def test_backoff_doubles_and_resets_after_a_healthy_run():
    assert svc.next_wait(5, 3) == 10
    assert svc.next_wait(200, 3) == svc.MAX_WAIT
    assert svc.next_wait(160, svc.HEALTHY_RUN) == svc.FIRST_WAIT


def test_restarts_lumi_until_told_to_stop(paths):
    clock = {"t": 0.0}
    spawned = []

    def spawn(cmd, **kw):
        spawned.append(cmd)
        assert kw["stdin"] is not None and kw["cwd"] == svc.ROOT
        return FakeProc([None, 2])

    def sleep(s):
        clock["t"] += s

    starts = svc.run_forever(["lumi"], spawn=spawn, sleep=sleep, clock=lambda: clock["t"], max_starts=3)
    assert starts == 3 and spawned == [["lumi"]] * 3
    log = open(svc.LOG_PATH, encoding="utf-8").read()
    assert "exited with code 2" in log and "restarting in 10 s" in log and "watchdog stopped" in log
    assert not os.path.exists(svc.PID_PATH)


def test_stop_file_stops_a_running_lumi(paths):
    procs = []

    def spawn(cmd, **kw):
        p = FakeProc([None] * 100, on_poll=lambda: open(svc.STOP_PATH, "w").close())
        procs.append(p)
        return p

    starts = svc.run_forever(["lumi"], spawn=spawn, sleep=lambda s: None, clock=lambda: 0.0)
    assert starts == 1 and procs[0].terminated
    assert svc.main(["--stop"]) == 0 and os.path.exists(svc.STOP_PATH)


def test_lumi_command_skips_the_audio_question():
    cmd = svc.lumi_command()
    assert cmd[-2:] == ["--audio", "local"] and cmd[2].endswith("main.py")
    assert not os.path.basename(cmd[0]).lower().startswith("pythonw")


def test_logon_task_commands():
    create = inst.create_command()
    assert create[:4] == ["schtasks", "/Create", "/TN", "Lumi"] and "ONLOGON" in create and "LIMITED" in create
    assert "lumi_service.py" in create[create.index("/TR") + 1]
    assert inst.remove_command() == ["schtasks", "/Delete", "/TN", "Lumi", "/F"]


def test_tailscale_origin_and_env_merge():
    st = {"Self": {"DNSName": "Desktop-1.tail123.ts.net."}}
    origin = ts.origin_from_status(st)
    assert origin == "https://desktop-1.tail123.ts.net"
    assert ts.origin_from_status({"Self": {"DNSName": "evil.com."}}) is None
    env = "A=1\nLUMI_PUBLIC_ORIGINS=https://x.trycloudflare.com\nB=2\n"
    on = ts.merge_origins(env, origin)
    assert "LUMI_PUBLIC_ORIGINS=https://x.trycloudflare.com," + origin in on and on.endswith("B=2\n")
    assert ts.merge_origins(on, origin) == on                          # adding twice changes nothing
    off = ts.merge_origins(on, origin, add=False)
    assert "LUMI_PUBLIC_ORIGINS=https://x.trycloudflare.com\n" in off
    fresh = ts.merge_origins("A=1\n", origin)
    assert fresh.endswith(f"LUMI_PUBLIC_ORIGINS={origin}\n") and fresh.startswith("A=1\n")
    assert ts.serve_command("ts", True) == ["ts", "serve", "--bg", "--https=443", "http://127.0.0.1:5080"]
    assert ts.serve_command("ts", False) == ["ts", "serve", "--https=443", "off"]


def test_phone_app_files():
    m = json.load(open(os.path.join(ROOT, "web", "manifest.json"), encoding="utf-8"))
    assert m["display"] == "standalone" and m["start_url"] == "/"
    for icon in m["icons"]:
        assert os.path.isfile(os.path.join(ROOT, icon["src"].lstrip("/").replace("/", os.sep)))
    assert os.path.isfile(os.path.join(ROOT, "web", "icons", "icon-180.png"))
    for page in ("index.html", "login.html"):
        html = open(os.path.join(ROOT, "web", page), encoding="utf-8").read()
        assert '<link rel="manifest" href="/web/manifest.json">' in html
        assert 'rel="apple-touch-icon"' in html and 'apple-mobile-web-app-capable' in html
