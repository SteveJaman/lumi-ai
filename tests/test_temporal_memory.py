"""Temporal context, the "Reservoir" (modules/temporal_memory.py)."""

from modules import temporal_memory as tm


class Clock:
    def __init__(self, t=1_000_000.0):
        self.t = t

    def __call__(self):
        return self.t


def res(tmp_path, clock, mood):
    return tm.Reservoir(path=str(tmp_path / "temporal_buffer.json"), clock=clock, mood_fn=lambda: dict(mood))


def test_tone_cues():
    assert tm.user_tone("ugh why isn't this working") == "frustrated"
    assert tm.user_tone("IT CRASHED AGAIN") == "frustrated"
    assert tm.user_tone("thanks, that works now lol") == "happy"
    assert tm.user_tone("rough day honestly") == "down"
    assert tm.user_tone("how does the router pick a model?") == "curious"
    assert tm.user_tone("ok") == "neutral"


def test_her_side_reads_tags_then_mood():
    assert tm.her_side({}, "[annoyed] Fine.") == "annoyance"
    assert tm.her_side({"annoyance": 70}) == "annoyance"
    assert tm.her_side({"energy": 10}) == "tiredness"
    assert tm.her_side({"smugness": 40, "annoyance": 10}) == "your usual deadpan"


def test_window_keeps_the_last_five_with_their_mood(tmp_path):
    clock, mood = Clock(), {"annoyance": 10}
    r = res(tmp_path, clock, mood)
    history = []
    for i in range(7):
        clock.t += 60
        mood["annoyance"] = 40 + i * 10
        history += [{"role": "user", "content": f"ugh still broken {i}"}]
        r.observe(history)
        history += [{"role": "assistant", "content": f"reply {i}"}]
        r.observe(history)
    assert len(r.entries) == tm.WINDOW
    assert [e["mood"]["annoyance"] for e in r.entries] == [60, 70, 80, 90, 100]   # mood when each arrived
    assert r.entries[-1]["reply"] == "reply 6"
    line = r.summary()
    assert line.startswith("[RECENT RHYTHM] Over the last 4 minutes")
    assert "seemed frustrated" in line and "answered with annoyance" in line


def test_survives_a_restart_without_duplicates(tmp_path):
    clock, mood = Clock(), {}
    r = res(tmp_path, clock, mood)
    history = [{"role": "user", "content": "hi"}, {"role": "assistant", "content": "hey"},
               {"role": "user", "content": "thanks!"}]
    r.observe(history)
    again = res(tmp_path, clock, mood)
    again.observe(history)
    assert len(again.entries) == 2


def test_nothing_to_say_with_little_or_old_history(tmp_path):
    clock = Clock()
    r = res(tmp_path, clock, {})
    r.observe([{"role": "user", "content": "hi"}])
    assert r.summary() == ""                                 # one message isn't a rhythm
    r.observe([{"role": "user", "content": "hi"}, {"role": "user", "content": "yo"}])
    clock.t += tm.STALE_S + 1
    assert r.summary() == ""                                 # and an hour ago isn't recent


def test_switch_off(monkeypatch):
    monkeypatch.setenv("LUMI_TEMPORAL", "0")
    assert tm.prompt_line([{"role": "user", "content": "hi"}, {"role": "user", "content": "yo"}]) == ""
