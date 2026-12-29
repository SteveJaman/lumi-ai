"""Ending a sign-in ends its open connections too, and only its own."""

import asyncio
from types import SimpleNamespace as NS

from modules.socketIO import SocketIOServer
from modules.user_auth import UserDB


def _server(tmp_path):
    db = UserDB(str(tmp_path / "users.db"))
    ok, user = db.register("samtest", "a-made-up-pass-1", "Sam")
    assert ok
    closed = []

    async def disconnect(sid):
        closed.append(sid)
    srv = SocketIOServer.__new__(SocketIOServer)
    srv.user_db, srv.sio = db, NS(disconnect=disconnect)
    here, phone = db.create_session(user["id"]), db.create_session(user["id"])
    srv._socket_sessions = {"tab1": here, "tab2": here, "phone": phone}
    return srv, db, user, here, phone, closed


def test_a_revoked_session_loses_its_connection(tmp_path):
    srv, db, user, here, phone, closed = _server(tmp_path)
    db.delete_other_sessions(user["id"], keep_token=here)
    asyncio.run(srv._close_signed_out())
    assert closed == ["phone"] and set(srv._socket_sessions) == {"tab1", "tab2"}


def test_signing_out_closes_every_tab_of_that_sign_in(tmp_path):
    srv, db, user, here, phone, closed = _server(tmp_path)
    srv._origin_ok, srv._clear_session_cookies = lambda r: True, lambda r: None
    asyncio.run(srv._handle_logout(NS(headers={"Cookie": f"lumi_session={here}"})))
    assert sorted(closed) == ["tab1", "tab2"]


def test_another_website_cannot_sign_you_out(tmp_path):
    srv, db, user, here, phone, closed = _server(tmp_path)
    r = asyncio.run(srv._handle_logout(NS(headers={"Cookie": f"lumi_session={here}", "Origin": "https://example.com"})))
    assert r.status == 403 and db.session_exists(here) and closed == []


def test_asking_whether_a_session_is_there_does_not_extend_it(tmp_path):
    srv, db, user, here, phone, closed = _server(tmp_path)
    before = db._conn.execute("SELECT expires_at FROM sessions WHERE token=?", (here,)).fetchone()[0]
    assert db.session_exists(here) and not db.session_exists("nope")
    assert db._conn.execute("SELECT expires_at FROM sessions WHERE token=?", (here,)).fetchone()[0] == before
