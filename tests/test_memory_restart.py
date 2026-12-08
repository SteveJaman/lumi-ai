"""A restart doesn't re-reflect on the chat history restored from chat_history.json."""

import types

from modules import memory as M


def test_restored_history_counts_as_already_processed(monkeypatch, tmp_path):
    monkeypatch.setattr(M, "_CHROMA_PATH", str(tmp_path / "chroma.db"))
    restored = [{"role": "user" if i % 2 == 0 else "assistant", "content": f"msg {i}"} for i in range(30)]
    sig = types.SimpleNamespace(history=list(restored), terminate=False)
    mem = M.Memory(sig, enabled=False)
    assert mem.processed_count == 30                      # nothing restored is "new"
    assert len(sig.history) - mem.processed_count < 10    # so no reflection pass at boot

    empty = M.Memory(types.SimpleNamespace(history=[], terminate=False), enabled=False)
    assert empty.processed_count == 0
