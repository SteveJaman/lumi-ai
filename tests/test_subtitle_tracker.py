"""The optional speaker tracker of the live subtitles. A made-up worker and made-up voices; no model, no graphics card."""
import sys
import time

import numpy as np
import pytest

from modules import live_translate as lt
from modules import resource_governor
from tests.test_live_translate import A, B, _collab, _play, _tone, _turns, tr  # noqa: F401  (tr is a fixture)

# Speaks the worker's pipe: a 10 ms frame belongs to voice 0 when loud like .9, to voice 1 when like .8.
FAKE = """
import json, sys
import numpy as np
print(json.dumps({"ready": True}), flush=True)
rest = np.zeros(0, np.float32)
while True:
    head = sys.stdin.buffer.readline()
    if not head:
        break
    rest = np.concatenate([rest, np.frombuffer(sys.stdin.buffer.read(json.loads(head)["n"] * 4), dtype=np.float32)])
    n = len(rest) // 160
    level = np.abs(rest[:n * 160]).reshape(n, 160).max(axis=1)
    rest = rest[n * 160:]
    p = np.zeros((n, 8))
    p[:, 0], p[:, 1] = np.abs(level - .9) < .03, np.abs(level - .8) < .03
    print(json.dumps({"p": p.tolist(), "gb": 1}), flush=True)
"""


def _until(check, seconds=20.0):
    end = time.time() + seconds
    while not check() and time.time() < end:
        time.sleep(0.01)
    return check()


@pytest.fixture
def fake(monkeypatch, tmp_path):
    """The real Tracker class around the made-up worker; a card with room."""
    script = tmp_path / "worker.py"
    script.write_text(FAKE, encoding="utf-8")
    real, made = lt.models.Tracker, []

    def make():
        made.append(real([sys.executable, str(script)]))
        return made[-1]
    monkeypatch.setattr(lt.models, "Tracker", make)
    monkeypatch.setattr(lt.models, "has_tracker", lambda: True)
    monkeypatch.setattr(resource_governor, "vram_free_gb", lambda: 8.0)
    yield made
    for t in made:
        t.close()


def _on(tr, voices=True):
    tr.set = lt._clean({"mode": "bilingual", "tracker": True})
    return _collab(tr, voices)[0]


def _named(tr, h):
    def done():
        h._label()
        return not tr.waiting
    assert _until(done)
    return [r["voice"] for r in tr.lines]


def test_off_by_default_and_nothing_starts(tr, fake):
    assert not lt.DEFAULTS["tracker"] and not lt._clean({"tracker": "yes"})["tracker"]
    h = _collab(tr)[0]
    _play(h, _turns(A, B))
    assert not fake and not tr.waiting and [r["voice"] for r in tr.lines] == [1, 2]


def test_lines_appear_at_once_and_are_named_after(tr, fake):
    h = _on(tr, voices=False)                      # no voice prints at all: every name is the tracker's
    _play(h, _turns(A, B, A))
    assert len(tr.lines) == 3 and _named(tr, h) == [1, 2, 1]
    assert tr.speakers.names() == {"1": "", "2": ""} and len(fake) == 1
    named = [p for e, p in tr.sent if e == "translate_line" and set(p) == {"id", "voice"}]
    assert [p["voice"] for p in named] == [1, 2, 1]


def test_with_voice_prints_languages_still_switch_and_the_names_agree(tr, fake):
    h = _on(tr)
    _play(h, _turns(A, B))
    assert _named(tr, h) == [1, 2] and [r["lang"] for r in tr.lines] == ["ja", "ko"]
    assert tr.speakers is not tr.ears and [s.lang.now for s in tr.ears.all] == ["ja", "ko"]


def test_a_game_hands_the_labels_to_the_voice_prints_and_a_restart_keeps_names(tr, fake, monkeypatch):
    h = _on(tr)
    _play(h, _turns(A, B))
    _named(tr, h)
    tr.rename(2, "Mika")
    monkeypatch.setattr(lt, "playing", lambda s=None: True)
    _play(h, _turns(B))
    assert tr.tracker is None and tr.speakers is tr.ears and fake[0]._p.poll() is not None
    assert [r["voice"] for r in tr.lines] == [1, 2, 2]
    monkeypatch.setattr(lt, "playing", lambda s=None: False)
    _play(h, _turns(B))
    assert _named(tr, h)[-1] == 2 and len(fake) == 2 and tr.speakers.names() == {"1": "", "2": "Mika"}


def test_a_full_card_or_a_dead_worker_leaves_the_labels_as_they_were(tr, fake, monkeypatch):
    monkeypatch.setattr(resource_governor, "vram_free_gb", lambda: 0.5)
    h = _on(tr)
    _play(h, _turns(A, B))
    assert not fake and [r["voice"] for r in tr.lines] == [1, 2] and tr.no_tracker > time.time()
    monkeypatch.setattr(resource_governor, "vram_free_gb", lambda: 8.0)
    tr.no_tracker = 0.0
    _play(h, _turns(A))
    fake[0]._p.kill()
    assert _until(lambda: fake[0].failed)
    _play(h, _turns(B))
    assert tr.no_tracker == float("inf") and tr.speakers is tr.ears and tr.lines[-1]["voice"] == 2 and len(fake) == 1


def test_your_correction_stays_and_how_many_are_talking_holds(tr, fake):
    h = _on(tr)
    tr.set_people(1)
    _play(h, _turns(A, B))
    assert _named(tr, h) == [1, 0] and len(tr.speakers.all) == 1
    tr.set_people(0)
    _play(h, _tone(3, A))
    _play(h, _tone(1, 0))
    last = tr.lines[-1]["id"]
    tr.waiting[last] = (0, 10 ** 9, time.time(), None)               # still on its way
    tr.fix_line(last, "new")
    voice = tr.lines[-1]["voice"]
    h._label()
    assert last not in tr.waiting and tr.lines[-1]["voice"] == voice


def test_stopping_ends_the_process_and_forgets_the_voices(tr, fake):
    h = _on(tr)
    _play(h, _turns(A))
    tr.drop_tracker()
    assert tr.tracker is None and fake[0]._p.poll() is not None


def test_who_waits_for_the_sound_and_a_silent_worker_is_given_up(tmp_path, monkeypatch):
    mute = tmp_path / "mute.py"
    mute.write_text("import time\ntime.sleep(60)\n", encoding="utf-8")
    t = lt.models.Tracker([sys.executable, str(mute)])
    try:
        t.feed(np.zeros(1600, np.float32))
        assert t.who(0, 1600) is None and not t.failed
        monkeypatch.setattr(t, "LOAD_S", -1)
        t.feed(np.zeros(1600, np.float32))
        assert t.failed and _until(lambda: t._p.poll() is not None)
    finally:
        t.close()


def test_the_switch_is_offered_only_where_the_tracker_is_installed(monkeypatch, tmp_path):
    monkeypatch.setenv("LUMI_TRACKER_DIR", str(tmp_path))
    assert not lt.models.has_tracker()
    python, model = lt.models._tracker_files()
    for path in (python, f"{model}/config.json", f"{model}/model.safetensors"):
        (tmp_path / path).parent.mkdir(parents=True, exist_ok=True)
        (tmp_path / path).write_bytes(b"x")
    assert lt.models.has_tracker()
