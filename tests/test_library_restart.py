"""Every start scans the library folder: what hasn't changed is left alone (modules/memory.py, modules/library_indexer.py)."""
import types

from modules import library_indexer as L
from modules import memory as M


class _Col:
    def __init__(self):
        self.rows, self.writes = {}, 0

    def get(self, where=None, **k):
        src = where["$and"][0]["source"]
        got = [(i, d, m) for i, (d, m) in self.rows.items() if m["source"] == src]
        return {"ids": [g[0] for g in got], "documents": [g[1] for g in got], "metadatas": [g[2] for g in got]}

    def delete(self, ids):
        for i in ids:
            self.rows.pop(i)

    def upsert(self, ids, documents, metadatas):
        self.writes += 1
        self.rows.update({i: (d, m) for i, d, m in zip(ids, documents, metadatas)})


def _api(col):
    api = M.Memory.API.__new__(M.Memory.API)
    api._get_library_collection = lambda: col
    api._library_index = lambda: types.SimpleNamespace(mark_dirty=lambda: None)
    return api


def test_a_restart_leaves_unchanged_files_alone(tmp_path, monkeypatch):
    monkeypatch.setattr(L, "LIBRARY_DIR", str(tmp_path))
    note = tmp_path / "note.txt"
    note.write_text("The garden needs water. " * 80, encoding="utf-8")
    col = _Col()
    scan = lambda: L.LibraryIndexer(types.SimpleNamespace(memory_module=types.SimpleNamespace(API=_api(col))))._scan_once()     # noqa: E731
    assert scan() == (1, 0, 0) and col.writes == 1 and len(col.rows) > 1
    assert scan() == (0, 1, 0) and col.writes == 1                # started again: nothing is read into vectors twice
    note.write_text("Short now.", encoding="utf-8")
    assert scan() == (1, 0, 0) and [d for d, _ in col.rows.values()] == ["Short now."]


def test_text_cut_up_differently_is_indexed_again():
    col = _Col()
    api = _api(col)
    assert api.index_library_file("a.txt", "a.txt", "f1", ["one", "two"]) is True
    assert api.index_library_file("a.txt", "a.txt", "f1", ["one", "two"]) is False
    assert api.index_library_file("a.txt", "a.txt", "f1", ["one", "three"]) is True
