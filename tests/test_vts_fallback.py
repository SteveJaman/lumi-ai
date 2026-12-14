"""VTube Studio drops are pushed to the chat at once (v1.0.1), where her web avatar stands in."""

import asyncio
import os
import queue
import types

from modules import vtubeStudio as vs


class _ClosedVTS:
    async def connect(self):
        e = ConnectionRefusedError("refused")
        e.winerror = 1225
        raise e

    async def close(self):
        pass


def _client():
    sent = []
    signals = types.SimpleNamespace(terminate=False, AI_speaking=False, sio_queue=queue.SimpleQueue(),
                                    last_message_time=0.0,
                                    broadcast_event=lambda ev, payload: sent.append((ev, payload)))
    v = vs.VtubeStudio(signals, enabled=True)
    v.vts = _ClosedVTS()
    return v, signals, sent


def test_a_failed_connect_is_pushed_once():
    v, signals, sent = _client()
    for _ in range(3):
        assert asyncio.run(v.connect_and_auth()) is False
    assert sent == [("vts_status", {"state": "error", "detail": "VTube Studio is closed", "connected": False})]


def test_a_drop_and_a_reconnect_are_pushed():
    v, signals, sent = _client()
    v.session = "ready"
    signals.vts_state, signals.vts_ready = "ready", True
    v._mark_lost("socket closed")
    assert sent[-1] == ("vts_status", {"state": "loading", "detail": "reconnecting", "connected": False})
    signals.vts_state, signals.vts_detail, signals.vts_ready = "ready", "", True
    v._announce_status()
    assert sent[-1] == ("vts_status", {"state": "ready", "detail": "", "connected": True})


def test_the_chat_mounts_the_fallback():
    root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    app = open(os.path.join(root, "web", "app.js"), encoding="utf-8").read()
    fb = open(os.path.join(root, "web", "vts-fallback.js"), encoding="utf-8").read()
    assert "vtsFallback.start(wrap" in app and "startVtsFallback();" in app
    assert "socket.on('vts_status'" in fb and "socket.off('vts_status'" in fb
    # not at boot before the first connect, not when VTS is turned off in Lumi
    assert "st.state === 'error'" in fb and "/^reconnecting/" in fb
