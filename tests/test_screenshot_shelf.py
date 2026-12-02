"""Screenshot Shelf (modules/screenshot_shelf.py)."""
import os

from modules import screenshot_shelf as shelf


def _shot(folder, name, mtime):
    p = folder / name
    p.write_bytes(b"\x89PNG fake")
    os.utime(p, (mtime, mtime))
    return p


def test_scan_copies_new_only(tmp_path):
    src, dst = tmp_path / "Screenshots", tmp_path / "store"
    src.mkdir()
    _shot(src, "Screenshot 1.png", 1000)
    (src / "notes.txt").write_text("not an image")
    assert shelf.scan(str(src), str(dst)) == ["1000_Screenshot 1.png"]
    assert shelf.scan(str(src), str(dst)) == []                 # nothing new the second time
    _shot(src, "Screenshot 2.png", 2000)
    assert shelf.scan(str(src), str(dst)) == ["2000_Screenshot 2.png"]
    assert (src / "Screenshot 1.png").exists()                  # originals are untouched


def test_list_recent_newest_first_and_prune(tmp_path):
    src, dst = tmp_path / "s", tmp_path / "d"
    src.mkdir()
    for i in range(8):
        _shot(src, f"s{i}.png", 1000 + i)
    shelf.scan(str(src), str(dst))
    names = [x["name"] for x in shelf.list_recent(3, str(dst))]
    assert names == ["1007_s7.png", "1006_s6.png", "1005_s5.png"]
    shelf.prune(str(dst), keep=2)
    assert len(shelf.list_recent(10, str(dst))) == 2


def test_first_scan_takes_only_newest(tmp_path, monkeypatch):
    monkeypatch.setattr(shelf, "PER_SCAN", 3)
    src, dst = tmp_path / "s", tmp_path / "d"
    src.mkdir()
    for i in range(10):
        _shot(src, f"s{i}.png", 1000 + i)
    assert len(shelf.scan(str(src), str(dst))) == 3


def test_missing_source_is_quiet(tmp_path):
    assert shelf.scan(str(tmp_path / "nope"), str(tmp_path / "d")) == []


def test_path_for_rejects_paths(tmp_path):
    (tmp_path / "1_a.png").write_bytes(b"x")
    assert shelf.path_for("1_a.png", str(tmp_path)) == str(tmp_path / "1_a.png")
    for bad in ["../1_a.png", "..\\x.png", "C:\\Windows\\win.ini", "1_a.txt", "", "missing.png", "a/../1_a.png"]:
        assert shelf.path_for(bad, str(tmp_path)) is None


def test_source_dir_override(monkeypatch, tmp_path):
    monkeypatch.setenv("LUMI_SCREENSHOT_DIR", str(tmp_path))
    assert shelf.source_dir() == str(tmp_path)
    monkeypatch.delenv("LUMI_SCREENSHOT_DIR")
    assert shelf.source_dir().endswith("Screenshots")


def test_watcher_check_now_calls_back(tmp_path):
    src = tmp_path / "s"
    src.mkdir()
    _shot(src, "a.png", 1000)
    seen = []
    w = shelf.Watcher(seen.append, src=str(src), dst=str(tmp_path / "d"))
    assert w.check_now() == ["1000_a.png"] and seen == [["1000_a.png"]]
    assert w.check_now() == [] and len(seen) == 1


def test_ask_prompt():
    assert "screenshot" in shelf.ask_prompt("")
    assert shelf.ask_prompt("  what error is this? ") == "what error is this?"
