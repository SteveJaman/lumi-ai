"""Settings, AI, "Notice which app you're in": CONTEXT_WATCHER through
/api/settings/general. Writes go to a temp copy of constants.py, never yours."""
import os
import shutil

import pytest

import constants
from modules import settings_manager

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


@pytest.fixture
def temp_constants(tmp_path, monkeypatch):
    path = tmp_path / "constants.py"
    shutil.copy(os.path.join(ROOT, "constants.py"), path)
    src = path.read_text(encoding="utf-8")
    import re
    path.write_text(re.sub(r"^CONTEXT_WATCHER = \w+", "CONTEXT_WATCHER = False", src, flags=re.M),
                    encoding="utf-8")
    monkeypatch.setattr(settings_manager, "_CONSTANTS_PATH", str(path))
    monkeypatch.setattr(constants, "CONTEXT_WATCHER", False)   # restored after the test
    return path


def _line(path):
    return next(l for l in path.read_text(encoding="utf-8").splitlines() if l.startswith("CONTEXT_WATCHER"))


def test_switch_on_and_off_saves_and_applies_live(temp_constants):
    assert settings_manager.get_general()["context_watcher"] is False
    ok, err = settings_manager.save_general({"context_watcher": True})
    assert ok and err is None
    assert _line(temp_constants) == "CONTEXT_WATCHER = True"
    assert constants.CONTEXT_WATCHER is True
    assert settings_manager.get_general()["context_watcher"] is True
    from modules import desktop_pet
    assert desktop_pet.watcher_on() is True       # the pet sees it without a restart

    ok, _ = settings_manager.save_general({"context_watcher": False})
    assert ok and _line(temp_constants) == "CONTEXT_WATCHER = False"
    assert constants.CONTEXT_WATCHER is False


@pytest.mark.parametrize("bad", ["true", 1, None, "yes"])
def test_only_true_or_false_is_accepted(temp_constants, bad):
    before = temp_constants.read_text(encoding="utf-8")
    ok, err = settings_manager.save_general({"context_watcher": bad})
    assert not ok and "true or false" in err
    assert temp_constants.read_text(encoding="utf-8") == before


def test_unchanged_value_writes_nothing(temp_constants):
    before = temp_constants.stat().st_mtime_ns
    assert settings_manager.save_general({"context_watcher": False}) == (True, None)
    assert temp_constants.stat().st_mtime_ns == before


def test_the_page_has_the_switch():
    js = open(os.path.join(ROOT, "web", "app.js"), encoding="utf-8").read()
    assert "function buildContextWatcherField" in js
    assert "buildContextWatcherField(data)" in js
    assert "values: { context_watcher: input.checked }" in js
