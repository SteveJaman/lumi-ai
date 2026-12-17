"""lumi_platform: what each OS can do, the one-line reasons, and the extras loader main.py uses."""
import importlib
import os
import subprocess
import sys
import types

import pytest

import lumi_platform as lp
from lumi_platform import extras, macos

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def _run(coro):
    """asyncio.run on a worker thread: earlier tests can leave a loop running on this one."""
    import asyncio
    from concurrent.futures import ThreadPoolExecutor
    with ThreadPoolExecutor(1) as pool:
        return pool.submit(asyncio.run, coro).result()


@pytest.fixture(autouse=True)
def _fresh(monkeypatch):
    monkeypatch.delenv("LUMI_PLATFORM", raising=False)
    lp.reset_cache()
    extras.reset_for_tests()
    yield
    lp.reset_cache()
    extras.reset_for_tests()


def test_detect_os():
    assert lp.detect_os("win32") == lp.WINDOWS
    assert lp.detect_os("cygwin") == lp.WINDOWS
    assert lp.detect_os("darwin") == lp.MACOS
    assert lp.detect_os("linux") == lp.LINUX
    assert lp.detect_os("freebsd14") == lp.OTHER


def test_the_package_does_not_shadow_the_standard_platform_module():
    import platform
    assert hasattr(platform, "system") and hasattr(platform, "machine")


def test_every_adapter_answers_every_capability():
    for name in (lp.WINDOWS, lp.MACOS, lp.LINUX):
        probes = lp.adapter(name).PROBES
        assert set(probes) == set(lp.CAPABILITIES), name
        assert callable(lp.adapter(name).idle_seconds)


def test_every_feature_needs_known_capabilities():
    for fid, spec in lp.FEATURES.items():
        assert spec["label"] and spec["needs"], fid
        assert set(spec["needs"]) <= set(lp.CAPABILITIES), fid


@pytest.mark.parametrize("name,label", [("macos", "macOS"), ("linux", "Linux")])
def test_desktop_tools_switch_off_with_one_line_elsewhere(monkeypatch, name, label):
    monkeypatch.setenv("LUMI_PLATFORM", name)
    assert lp.current_os() == name
    assert not lp.feature_available("desktop_tools")
    assert lp.unavailable_reason("desktop_tools") == f"Desktop tools: not available on {label} yet"
    assert "Desktop tools" in lp.boot_line()
    assert lp.boot_line().startswith(f"PLATFORM: {label}")


def test_unknown_override_falls_back_to_the_real_os(monkeypatch):
    monkeypatch.setenv("LUMI_PLATFORM", "amiga")
    assert lp.current_os() == lp.detect_os()


def test_available_feature_has_no_reason(monkeypatch):
    monkeypatch.setattr(lp, "has", lambda cap: True)
    assert lp.feature_available("desktop_tools")
    assert lp.unavailable_reason("desktop_tools") == ""
    assert lp.boot_line().endswith("every feature available")
    assert all(r["available"] and r["reason"] == "" for r in lp.report())


def test_unknown_feature_is_an_error():
    with pytest.raises(KeyError):
        lp.missing("teleport")


def test_a_failing_probe_counts_as_unavailable(monkeypatch):
    fake = types.SimpleNamespace(PROBES={lp.HOTKEYS: lambda: 1 / 0}, idle_seconds=lambda: 1.0)
    monkeypatch.setattr(lp, "adapter", lambda name=None: fake)
    assert lp.has(lp.HOTKEYS) is False


def test_idle_seconds_is_none_where_the_device_cannot_tell(monkeypatch):
    monkeypatch.setenv("LUMI_PLATFORM", "linux")
    assert lp.idle_seconds() is None
    from modules import phone_relay
    assert phone_relay.idle_seconds() == 0.0          # the relay's old "unknown"


def test_idle_seconds_uses_the_adapter(monkeypatch):
    fake = types.SimpleNamespace(PROBES={lp.IDLE_TIME: True}, idle_seconds=lambda: 42.5)
    monkeypatch.setattr(lp, "adapter", lambda name=None: fake)
    assert lp.idle_seconds() == 42.5
    fake.idle_seconds = lambda: (_ for _ in ()).throw(OSError("nope"))
    assert lp.idle_seconds() is None


def test_macos_idle_time_parses_ioreg():
    out = '    |   "HIDIdleTime" = 2500000000\n'
    assert macos.parse_hid_idle(out) == 2.5
    with pytest.raises(ValueError):
        macos.parse_hid_idle("nothing here")


def test_no_window_kwargs_only_on_windows():
    kw = lp.no_window_kwargs()
    if sys.platform == "win32":
        assert kw == {"creationflags": subprocess.CREATE_NO_WINDOW}
    else:
        assert kw == {}


def test_desktop_tools_hidden_and_refused_where_unavailable(monkeypatch):
    from modules import windows_agent
    monkeypatch.setenv("LUMI_PLATFORM", "macos")
    assert windows_agent.available(None) is False
    out = _run(windows_agent.run_tool("get_active_window_info", {}, None))
    assert out == "Error: Desktop tools: not available on macOS yet."


def test_clipboard_and_notification_watchers_stay_off_where_unavailable(monkeypatch, capsys):
    from modules import file_shelf, notification_mirror
    monkeypatch.setenv("LUMI_PLATFORM", "linux")
    monkeypatch.setenv("LUMI_CLIPBOARD_SHELF", "1")
    monkeypatch.setenv("LUMI_MIRROR_NOTIFICATIONS", "1")
    monkeypatch.setattr(file_shelf, "clipboard_enabled", lambda: True)
    monkeypatch.setattr(file_shelf, "_watcher", None)
    monkeypatch.setattr(notification_mirror, "_monitor", None)
    file_shelf.install()
    notification_mirror.install()
    assert file_shelf._watcher is None and notification_mirror._monitor is None
    out = capsys.readouterr().out
    assert "Clipboard history: not available on Linux yet" in out
    assert "Notification mirror: not available on Linux yet" in out


# ── extras ──

def test_load_optional_returns_the_attribute_when_installed():
    assert extras.load_optional("os.path", "join", "voice") is os.path.join
    assert extras.skipped() == [] and extras.boot_line() is None


def test_load_optional_skips_a_missing_extra(monkeypatch):
    real = importlib.import_module

    def fake(name, *a, **k):
        if name == "modules.fake_voice":
            raise ModuleNotFoundError("No module named 'RealtimeSTT'", name="RealtimeSTT")
        return real(name, *a, **k)
    monkeypatch.setattr(extras.importlib, "import_module", fake)
    assert extras.load_optional("modules.fake_voice", "MicInput", "voice") is None
    assert extras.skipped()[0]["package"] == "RealtimeSTT"
    assert extras.boot_line() == ('FEATURES: not installed: Voice (mic and speech to text) '
                                  '(pip install -e ".[voice]")')


def test_load_optional_raises_a_real_import_bug(monkeypatch):
    def fake(name, *a, **k):
        raise ModuleNotFoundError("No module named 'typo_module'", name="typo_module")
    monkeypatch.setattr(extras.importlib, "import_module", fake)
    with pytest.raises(ImportError):
        extras.load_optional("modules.mic_input", "MicInput", "voice")
    assert extras.skipped() == []


def test_the_mute_hotkey_is_skipped_with_one_line_where_unavailable(monkeypatch, capsys):
    mic_input = pytest.importorskip("modules.mic_input")
    monkeypatch.setenv("LUMI_PLATFORM", "macos")
    calls = []
    monkeypatch.setattr(mic_input, "keyboard", types.SimpleNamespace(add_hotkey=lambda *a: calls.append(a)))
    assert mic_input.MicInput._register_mute_hotkey(types.SimpleNamespace(toggle_mic=None)) is False
    assert calls == []
    assert "Global hotkeys: not available on macOS yet" in capsys.readouterr().out


def test_main_has_stand_ins_for_missing_extras():
    src = open(os.path.join(ROOT, "main.py"), encoding="utf-8").read()
    for name, extra in (("DiscordClient", "discord"), ("VtubeStudio", "avatar"), ("MicInput", "voice")):
        assert f'load_optional("' in src and f'"{name}", "{extra}") or NotInstalled' in src
    assert "lumi_platform.boot_line()" in src


def test_connections_card_lists_what_this_device_lacks(monkeypatch, tmp_path):
    from aiohttp import web
    from aiohttp.test_utils import TestClient, TestServer
    from modules import cove_routes
    monkeypatch.setenv("LUMI_PLATFORM", "macos")
    monkeypatch.setenv("HOME", str(tmp_path))
    monkeypatch.setenv("USERPROFILE", str(tmp_path))
    extras._skip("avatar", "modules.vtubeStudio", "pyvts")
    extras._skip("avatar", "modules.vtubeStudio", "pyvts")      # named once on the card
    server = types.SimpleNamespace(_current_user=lambda r: "host", _is_local=lambda r: True)
    app = web.Application()
    cove_routes.register(app.router, server)

    async def go():
        async with TestClient(TestServer(app)) as client:
            resp = await client.get("/api/connections")
            return resp.status, await resp.json()
    status, body = _run(go())
    assert status == 200
    assert body["platform"] == "macOS"
    assert "Desktop tools: not available on macOS yet" in body["unavailable"]
    assert body["not_installed"] == [{"label": "VTube Studio avatar", "hint": 'pip install -e ".[avatar]"'}]
