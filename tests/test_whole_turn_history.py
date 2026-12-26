"""v1.2 whole-turn history eviction (signals.py): the window, the cap, the hard cap, the summary
and the history loaded at start all cut between turns. A turn is your message plus her reply,
Duo lines and any game or tool lines after it."""
import types

import pytest

import signals as S


@pytest.fixture(autouse=True)
def short_talker(monkeypatch):
    """A model that keeps the short window (the long one: tests/test_inner_life.py)."""
    import signals
    monkeypatch.setitem(signals._talker, "ever", False)



def _turn(i, extra=0, size=10):
    msgs = [{"role": "user", "content": f"u{i}".ljust(size, ".")},
            {"role": "assistant", "content": f"a{i}".ljust(size, ".")}]
    for k in range(extra):     # Duo lines: Lux, then Lumi again
        msgs.append({"role": "assistant", "content": f"d{i}-{k}".ljust(size, "."), "source": "duo",
                     **({"speaker": "shadow"} if k % 2 == 0 else {})})
    return msgs


def _history(turns, extra=0, size=10):
    out = []
    for i in range(turns):
        out += _turn(i, extra=extra if i % 3 == 1 else 0, size=size)
    return out


def _whole(window, history):
    """Every turn in window is complete and the window starts at a user message."""
    starts = set(S.turn_starts(history))
    first = history.index(window[0])
    return window[0]["role"] == "user" and first in starts


def test_turns_group_user_reply_and_duo_lines():
    h = [{"role": "assistant", "content": "heartbeat"}] + _turn(0, extra=3) + _turn(1)
    turns = S.split_turns(h)
    assert [len(t) for t in turns] == [1, 5, 2]
    assert turns[1][0]["role"] == "user" and all(m["role"] == "assistant" for m in turns[1][1:])
    assert S.turn_starts([]) == [] and S.split_turns([]) == []


@pytest.mark.parametrize("extra", [0, 2, 3, 5])
def test_window_never_splits_a_turn(extra):
    h = _history(40, extra=extra)
    w = S.recent_window(h)
    assert len(w) <= S.HISTORY_WINDOW and _whole(w, h) and w[-1] is h[-1]
    # It's as long as whole turns allow: one more turn wouldn't fit.
    turns = S.split_turns(h)
    taken = 0
    for t in reversed(turns):
        if taken + len(t) > S.HISTORY_WINDOW:
            break
        taken += len(t)
    assert len(w) == taken


def test_the_last_reply_is_never_dropped():
    h = _history(10) + [{"role": "user", "content": "x" * 20000},
                        {"role": "assistant", "content": "the reply"}]
    w = S.recent_window(h)
    assert w[-1]["content"] == "the reply"
    sig = types.SimpleNamespace(history=_history(60) + [{"role": "user", "content": "q"},
                                                        {"role": "assistant", "content": "last"}])
    S.cap_history(sig)
    assert sig.history[-1]["content"] == "last" and sig.history[-2]["content"] == "q"


def test_a_long_duo_burst_bigger_than_the_window_keeps_its_newest_lines():
    h = _turn(0) + _turn(1, extra=40)
    w = S.recent_window(h)
    assert w[-1] is h[-1] and len(w) == S.HISTORY_WINDOW


def test_cap_is_whole_turns_and_at_most_50():
    for extra in (0, 3):
        sig = types.SimpleNamespace(history=_history(45, extra=extra))
        before = list(sig.history)
        S.cap_history(sig)
        assert len(sig.history) <= S.SUMMARIZE_AT and _whole(sig.history, before)


def test_cap_keeps_the_summary_head_and_cuts_after_it():
    summary = {"role": "system", "content": f"{S.SUMMARY_PREFIX} earlier"}
    rest = _history(40, extra=3)
    sig = types.SimpleNamespace(history=[summary] + rest)
    S.cap_history(sig)
    assert sig.history[0] is summary and len(sig.history) <= S.SUMMARIZE_AT
    assert _whole(sig.history[1:], rest)


def test_hard_cap_drops_whole_turns():
    sig = S.Signals.__new__(S.Signals)
    object.__setattr__(sig, "history", S._History([], None))
    h = sig.history
    for m in _history(S.HISTORY_HARD_CAP // 2 + 5, extra=0):
        h.append(m)
    assert len(h) <= S.HISTORY_HARD_CAP and h[0]["role"] == "user"


def test_summary_boundary_falls_between_turns(monkeypatch):
    sent = {}

    class Resp:
        status_code = 200

        def json(self):
            return {"choices": [{"message": {"content": "they talked"}}]}

    def post(url, json=None, timeout=None):
        sent["prompt"] = json["messages"][0]["content"]
        return Resp()
    monkeypatch.setattr(S.requests, "post", post)
    from modules import router
    monkeypatch.setattr(router, "for_background", lambda kind, default: (default, None))
    sig = S.Signals.__new__(S.Signals)
    full = _history(30, extra=3)
    object.__setattr__(sig, "history", list(full))
    S.Signals.quantize_history(sig)
    assert sig.history[0]["content"] == f"{S.SUMMARY_PREFIX} they talked"
    kept = sig.history[1:]
    assert _whole(kept, full) and len(kept) <= S.HISTORY_WINDOW and kept[-1] is full[-1]
    summarized = full[:len(full) - len(kept)]
    assert summarized[-1]["content"] in sent["prompt"] and kept[0]["content"] not in sent["prompt"]


def test_summary_threshold_and_window_are_unchanged():
    assert (S.HISTORY_WINDOW, S.SUMMARIZE_AT, S.HISTORY_HARD_CAP) == (30, 50, 200)


def test_history_loaded_at_start_is_whole_turns(tmp_path):
    import json
    data = _history(30, extra=3)
    sig = S.Signals.__new__(S.Signals)
    object.__setattr__(sig, "log_file", str(tmp_path / "chat_history.json"))
    (tmp_path / "chat_history.json").write_text(json.dumps(data), encoding="utf-8")
    object.__setattr__(sig, "log_hub", None)
    loaded = S.Signals.load_history(sig, limit=30)
    assert len(loaded) <= 30 and loaded[0]["role"] == "user" and loaded[-1] == data[-1]
