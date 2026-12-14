"""Always-on Lumi: the watchdog, the logon-task installer, Tailscale setup and the phone app files."""

import json
import os
import subprocess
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


class FakeReg:
    HKEY_CURRENT_USER, KEY_SET_VALUE, REG_SZ = "HKCU", 2, 1

    def __init__(self):
        self.values = {}

    class _Key:
        def __init__(self, reg, path):
            self.reg, self.path = reg, path

        def __enter__(self):
            return self

        def __exit__(self, *a):
            return False

    def OpenKey(self, root, path, *a):
        return self._Key(self, path)

    CreateKey = OpenKey

    def QueryValueEx(self, key, name):
        if (key.path, name) not in self.values:
            raise OSError("missing")
        return self.values[(key.path, name)], 1

    def SetValueEx(self, key, name, _r, _t, value):
        self.values[(key.path, name)] = value

    def DeleteValue(self, key, name):
        if self.values.pop((key.path, name), None) is None:
            raise OSError("missing")


def test_sign_in_start_uses_the_run_list(capsys):
    reg = FakeReg()
    assert inst.current(reg) == ""
    assert inst.main([], winreg=reg) == 0
    cmd = reg.values[(inst.RUN_KEY, "Lumi")]
    assert "lumi_service.py" in cmd and cmd == inst.run_command()
    assert os.path.basename(cmd.split('"')[1]).lower() in ("pythonw.exe", "python.exe")
    inst.main(["--status"], winreg=reg)
    assert "Starts at sign-in: yes" in capsys.readouterr().out
    assert inst.remove(reg) and not inst.remove(reg)
    assert inst.current(reg) == ""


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



def test_service_worker_is_served_from_the_root_and_leaves_private_paths_alone():
    import asyncio
    import re
    from modules.socketIO import SocketIOServer
    resp = asyncio.run(SocketIOServer._handle_service_worker(None, None))
    assert resp.headers["Service-Worker-Allowed"] == "/"
    assert resp.headers["Cache-Control"] == "no-cache"
    assert resp.headers["Content-Type"].startswith("application/javascript")
    sw = open(os.path.join(ROOT, "web", "sw.js"), encoding="utf-8").read()
    never = re.search(r"const NEVER = /(.+)/;", sw).group(1).replace("\\/", "/")
    for path in ("/api/history", "/auth/me", "/socket.io/", "/login", "/setup"):
        assert re.match(never, path), path
    for path in ("/", "/web/app.js"):
        assert not re.match(never, path), path
    assert "req.method !== 'GET'" in sw and "!res.redirected" in sw
    app = open(os.path.join(ROOT, "web", "app.js"), encoding="utf-8").read()
    assert "navigator.serviceWorker.register('/sw.js', { scope: '/' })" in app

# ── macOS / Linux start at login, and the launcher ─────────────────────

def test_macos_launch_agent(tmp_path, capsys):
    assert inst.main([], platform="darwin", home=str(tmp_path)) == 0
    plist = tmp_path / "Library" / "LaunchAgents" / "ai.lumi.service.plist"
    text = plist.read_text(encoding="utf-8")
    assert "<key>RunAtLoad</key><true/>" in text and "lumi_service.py" in text
    inst.main(["--status"], platform="darwin", home=str(tmp_path))
    assert "Starts at login: yes" in capsys.readouterr().out
    assert inst.main(["--remove"], platform="darwin", home=str(tmp_path)) == 0 and not plist.exists()


def test_linux_systemd_unit_or_autostart(tmp_path):
    calls = []
    inst.main([], platform="linux", home=str(tmp_path), runner=lambda c, **k: calls.append(c), have=lambda n: "/bin/" + n)
    unit = tmp_path / ".config" / "systemd" / "user" / "lumi.service"
    assert "ExecStart=" in unit.read_text(encoding="utf-8") and "WantedBy=default.target" in unit.read_text(encoding="utf-8")
    assert ["systemctl", "--user", "enable", "lumi.service"] in calls
    inst.main(["--remove"], platform="linux", home=str(tmp_path), runner=lambda c, **k: calls.append(c), have=lambda n: "/bin/" + n)
    assert not unit.exists() and ["systemctl", "--user", "disable", "lumi.service"] in calls

    home2 = tmp_path / "nosystemd"
    inst.main([], platform="linux", home=str(home2), runner=lambda c, **k: None, have=lambda n: None)
    assert "Exec=" in (home2 / ".config" / "autostart" / "lumi.desktop").read_text(encoding="utf-8")


import lumi_open  # noqa: E402


def test_launcher_starts_lumi_only_when_needed():
    opened, started = [], []
    state = {"up": False}

    def up():
        return state["up"]

    def start():
        started.append(1)
        state["up"] = True

    assert lumi_open.main([], up=up, running=lambda: False, start=start, open_url=opened.append, sleep=lambda s: None) == 0
    assert started == [1] and opened == [lumi_open.URL]

    started.clear()
    lumi_open.main(["--no-browser"], up=lambda: True, running=lambda: False, start=start, open_url=opened.append, sleep=lambda s: None)
    assert started == [] and len(opened) == 1                     # already up: no second Lumi, no browser

    lumi_open.main([], up=lambda: False, running=lambda: True, start=start, open_url=opened.append,
                   sleep=lambda s: None, wait_s=4)
    assert started == []                                           # a watchdog is already starting her


def test_launcher_reads_a_stale_pid_file(tmp_path):
    p = tmp_path / "service.pid"
    assert not lumi_open.watchdog_running(str(p))
    p.write_text(str(os.getpid()))
    assert lumi_open.watchdog_running(str(p))
    # A pid that is certainly gone: a child that has already exited.
    child = subprocess.Popen([sys.executable, "-c", "pass"])
    child.wait()
    p.write_text(str(child.pid))
    assert not lumi_open.watchdog_running(str(p))


def test_launcher_only_counts_lumi_as_up():
    assert lumi_open.is_lumi_health(b'{"ok": true, "version": "0.11.0"}')
    assert not lumi_open.is_lumi_health(b'<html>403 Forbidden</html>')   # e.g. AirPlay on :5000
    assert not lumi_open.is_lumi_health(b'{"ok": true}')
    assert not lumi_open.web_up("http://127.0.0.1:9/", timeout=0.5)        # nothing listening
