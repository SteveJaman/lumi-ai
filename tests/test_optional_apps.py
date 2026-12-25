"""The optional apps' switches (modules/optional_apps.py)."""
import json

import pytest

from modules import agent_tools, optional_apps as O


@pytest.fixture(autouse=True)
def env(tmp_path, monkeypatch):
    monkeypatch.delenv("LUMI_OPTIONAL_APPS", raising=False)
    monkeypatch.setattr(O, "STATE", str(tmp_path / "apps.json"))
    monkeypatch.setattr(O, "_seen", {})
    return tmp_path / "apps.json"


def fake(monkeypatch, **set_up):
    monkeypatch.setattr(O, "APPS", tuple(a._replace(set_up=set_up.get(a.id, lambda: False)) for a in O.APPS))


def test_until_you_choose_it_follows_what_is_set_up(monkeypatch):
    fake(monkeypatch, steam=lambda: True, holodex=lambda: 1 / 0)
    on = O.on_all()
    assert on["steam"] and not on["karaoke"]
    assert on["holodex"]                                            # couldn't tell, so it isn't hidden
    assert O.set_on("karaoke", True)["karaoke"] and not O.set_on("steam", False)["steam"]
    assert O.is_on("karaoke") and not O.is_on("steam") and O.is_on("something new")


def test_a_broken_file_or_a_wrong_name_changes_nothing(monkeypatch, env):
    fake(monkeypatch, steam=lambda: True)
    for bad in ("nope", "[]", '{"steam": "off"}'):
        env.write_text(bad)
        assert O.is_on("steam")
    for args in (("gone", True), ("steam", "yes"), (None, True)):
        with pytest.raises((ValueError, TypeError)):
            O.set_on(*args)


def test_off_takes_its_tools_away_and_only_its_own(monkeypatch):
    fake(monkeypatch)
    for m in agent_tools.EVERYDAY_MODULES:
        monkeypatch.setattr(m, "available", lambda ctx=None: True)
    names = lambda: {s["function"]["name"] for s in agent_tools.everyday_tool_schemas({})}      # noqa: E731
    assert "steam_play" not in names() and "timer_start" in names()
    O.set_on("steam", True)
    assert "steam_play" in names() and "music_compose" not in names()
    listed = {m.__name__.rsplit(".", 1)[-1] for m in agent_tools.EVERYDAY_MODULES}
    assert {t for a in O.APPS for t in a.tool_modules} <= listed


def test_the_switches_need_login_csrf_and_this_pc(live_lumi, env, monkeypatch):
    fake(monkeypatch)
    from modules import socketIO
    assert not any(p.startswith("/api/apps") for _, p in socketIO._REMOTE_API_ALLOW)

    async def scenario(live):
        assert (await live.local.get("/api/apps")).status == 401
        csrf = await live.register()
        assert (await (await live.local.get("/auth/me")).json())["features"]["apps"]["steam"] is False
        hdr = {"Origin": "http://127.0.0.1:5000"}
        body = {"id": "steam", "on": True}
        assert (await live.local.post("/api/apps", json=body, headers=hdr)).status == 403
        hdr["X-CSRF-Token"] = csrf
        r = await live.local.post("/api/apps", json=body, headers=hdr)
        assert r.status == 200 and next(a for a in (await r.json())["apps"] if a["id"] == "steam")["on"]
        assert json.loads(env.read_text()) == {"steam": True}
        assert (await live.local.post("/api/apps", json={"id": "x", "on": True}, headers=hdr)).status == 400
    live_lumi(scenario)
