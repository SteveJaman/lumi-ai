"""v1.0.1 item 7: 30-message window with a char budget, summary at 50, reflection
self-filter and cursor, WAL on every Lumi database."""

import os
import sqlite3
import types

import signals as S
from modules import memory as M
from modules import sqlite_util


def _msgs(n, size=10):
    return [{"role": "user" if i % 2 == 0 else "assistant", "content": f"{i}".ljust(size, ".")}
            for i in range(n)]


def test_window_is_30_and_keeps_order():
    h = _msgs(45)
    w = S.recent_window(h)
    assert len(w) == 30 and w[0] is h[15] and w[-1] is h[-1]


def test_window_char_budget_drops_oldest_but_never_the_newest():
    h = _msgs(30, size=1000)
    w = S.recent_window(h, max_chars=5000)
    assert len(w) == 5 and w[-1] is h[-1]
    huge = [{"role": "user", "content": "x" * 50000}]
    assert S.recent_window(huge) == huge


def test_cap_keeps_50_and_a_leading_summary():
    sig = types.SimpleNamespace(history=_msgs(60))
    S.cap_history(sig)
    assert len(sig.history) == 50 and sig.history[-1]["content"].startswith("59")
    summary = {"role": "system", "content": f"{S.SUMMARY_PREFIX} earlier stuff"}
    sig = types.SimpleNamespace(history=[summary] + _msgs(60))
    S.cap_history(sig)
    assert len(sig.history) == 50 and sig.history[0] is summary


def test_reply_paths_use_the_shared_cap_not_20():
    root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    for f in ("modules/prompter.py", "modules/game_events.py", "modules/heartbeat.py",
              "modules/streamer_mode.py"):
        src = open(os.path.join(root, f), encoding="utf-8").read()
        assert "history[-20:]" not in src and "cap_history" in src, f
        assert "history[-10:]" not in src, f


def test_summary_threshold_and_window_constants():
    assert (S.HISTORY_WINDOW, S.SUMMARIZE_AT) == (30, 50)


# ── reflection ──

def test_self_echo_rejects_her_own_words():
    own = ["I bet you secretly love pineapple pizza, admit it!"]
    assert M._self_echo("Secretly loves pineapple pizza.", own, ["what's for dinner?"])
    assert not M._self_echo("Loves pineapple pizza.", own, ["honestly I love pineapple pizza"])
    assert M._self_echo("I love rainy days.", [], [])
    assert M._self_echo("Lux is mean to the user.", [], [])
    assert not M._self_echo("Works at a bakery on weekends.", ["A bakery? Cute."],
                            ["I work at a bakery on weekends"])


def test_store_skips_self_echo(monkeypatch):
    stored = []
    coll = types.SimpleNamespace(upsert=lambda **kw: stored.extend(kw["documents"]))
    mem = M.Memory.__new__(M.Memory)
    mem.signals = types.SimpleNamespace(log_hub=None)
    mem.session_id = "t"
    mem.collection_for = lambda persona: coll
    raw = ('{"fact": "Secretly loves pineapple pizza.", "importance": 0.6}\n'
           '{"fact": "Works at a bakery on weekends.", "importance": 0.7}')
    mem._store_extracted_memories(raw, own_lines=["I bet you secretly love pineapple pizza!"],
                                  user_lines=["I work at a bakery on weekends"])
    assert stored == ["Works at a bakery on weekends."]


def test_reflection_cursor_follows_the_message_not_the_index():
    h = _msgs(50)
    last = h[44]
    assert M._find_identity(h, last) == 44
    capped = h[5:]                                  # five dropped off the front
    assert M._find_identity(capped, last) == 39
    assert M._find_identity(capped, dict(last)) is None     # equal but not the same entry


# ── WAL ──

def test_sqlite_util_turns_on_wal(tmp_path):
    p = str(tmp_path / "x.db")
    c = sqlite_util.connect(p)
    assert c.execute("PRAGMA journal_mode").fetchone()[0].lower() == "wal"
    assert c.execute("PRAGMA busy_timeout").fetchone()[0] == sqlite_util.BUSY_TIMEOUT_MS
    c.close()
    mem = sqlite_util.connect(":memory:")            # no WAL there; not an error
    assert mem.execute("select 1").fetchone()[0] == 1


def test_lumi_stores_open_through_sqlite_util():
    root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    for f in ("modules/curiosity.py", "modules/duet_agent.py", "modules/rag/keyword.py",
              "modules/user_auth.py", "modules/chat_archive.py"):
        src = open(os.path.join(root, f), encoding="utf-8").read()
        assert "sqlite_util.connect(" in src and "sqlite3.connect(" not in src, f
