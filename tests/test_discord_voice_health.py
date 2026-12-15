"""Discord voice v1.0.1: DAVE follows the connection's session, drop %, reconnect watchdog."""

import types

from modules import discord_extras as dx


def test_drop_pct():
    assert dx.drop_pct(0, 0) == 0.0
    assert dx.drop_pct(90, 10) == 10.0
    assert dx.drop_pct(0, 5) == 100.0


def _feed(w, connected, ok, dropped, t):
    return w.check(connected, ok, dropped, t)


def test_two_bad_windows_mean_deaf():
    w = dx.VoiceWatch()
    assert _feed(w, True, 10, 190, 0) is None          # one bad window
    assert w.window_pct == 95.0
    assert _feed(w, True, 20, 380, 5) == "deaf"        # second in a row
    assert _feed(w, True, 30, 570, 10) is None          # counter restarted after a reconnect


def test_quiet_channel_and_a_good_window_dont_count():
    w = dx.VoiceWatch()
    assert _feed(w, True, 0, 100, 0) is None            # under MIN_FRAMES: no verdict
    assert _feed(w, True, 10, 290, 5) is None           # bad (first full window)
    assert _feed(w, True, 300, 300, 10) is None         # good window clears it
    assert _feed(w, True, 310, 490, 15) is None         # bad again: only one


def test_down_for_long_enough():
    w = dx.VoiceWatch()
    assert _feed(w, False, 0, 0, 0) is None
    assert _feed(w, False, 0, 0, 10) is None
    assert _feed(w, False, 0, 0, 15) == "down"


def test_cooldown_and_hourly_budget():
    w = dx.VoiceWatch()
    t = 0
    got = []
    for _ in range(40):
        t += 16
        got.append(_feed(w, False, 0, 0, t))
    assert got.count("down") == 3 and got.count("gave_up") == 1
    w.manual(t + 5000)                                   # an hour on; manual clears the give-up
    assert not w.gave_up


def test_new_sink_counters_going_back_are_a_fresh_start():
    w = dx.VoiceWatch()
    _feed(w, True, 1000, 0, 0)
    assert _feed(w, True, 5, 195, 5) is None and w.window_pct == 97.5


# ── the decryptor ──

def test_decryptor_follows_a_new_session(monkeypatch):
    dc = __import__("modules.discordClient", fromlist=["DaveDecryptor"])
    monkeypatch.setattr(dc, "davey", types.SimpleNamespace(MediaType=types.SimpleNamespace(audio=1)),
                        raising=False)

    class Sess:
        def __init__(self, ok):
            self.ready, self.protocol_version, self.ok = True, 1, ok

        def decrypt(self, uid, kind, payload):
            if not self.ok:
                raise ValueError("wrong key")
            return b"plain"

    conn = types.SimpleNamespace(dave_session=Sess(ok=False))
    d = dc.DaveDecryptor(types.SimpleNamespace(_connection=conn))
    assert d.decrypt(1, b"x") is None and d.dropped == 1
    conn.dave_session = Sess(ok=True)                    # re-key / reconnect
    assert d.decrypt(1, b"x") == b"plain"
    assert d.resets == 1 and d.frame_drop_pct == 50.0


def test_reconnect_builds_new_pieces_and_command_exists():
    import inspect
    from modules import discordClient as dc
    src = inspect.getsource(dc.DiscordClient._reconnect)
    assert "disconnect(force=True)" in src and "self._join(" in src
    join = inspect.getsource(dc.DiscordClient._join)
    assert "sink.fresh()" in join
    assert 'name="voice_reconnect"' in inspect.getsource(dc.DiscordClient)


def test_drop_telemetry_lines():
    assert dx.drop_log_line(3.0, 200, "General") is None                 # under 5%: quiet
    assert dx.drop_log_line(40.0, 0, "General") is None                  # no window measured
    level, line = dx.drop_log_line(17.5, 240, "General", resets=1)
    assert level == "warn" and line.startswith("dave_frame_drop_pct=17.5 window_frames=240")
    assert dx.drop_log_line(8.0, 200, "General")[0] == "info"
    w = dx.VoiceWatch()
    w.check(True, 160, 40, 0)
    assert (w.window_frames, w.window_pct) == (200, 20.0)
    w.check(True, 170, 40, 5)                                            # 10 frames: no window
    assert w.window_frames == 0
