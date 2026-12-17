"""v1.2 Milestone 1: the user approves every shared-memory write (modules/shared_memory_gate.py).

A shared write (relational memories, shared core facts) raises one `share_memory` approval
card through the existing approval server; deny, timeout or no window writes nothing and is
logged; approve writes once and both sisters recall it; private writes never ask."""
import asyncio
import json
import types

import pytest

from modules import hitl_server
from modules import memory as M
from modules import shared_memory_gate as gate

LINE = json.dumps(dict(kind="grudge", text="Lux still holds a grudge about the borrowed hairbrush.",
                       lumi_view="Lux keeps bringing up the hairbrush.",
                       lux_view="Lumi never gave back my hairbrush.", strength=0.8))


@pytest.fixture
def mem(monkeypatch, tmp_path):
    monkeypatch.setattr(M, "_CHROMA_PATH", str(tmp_path / "chroma.db"))
    monkeypatch.setattr(M, "_MEMORY_INIT_PATH", str(tmp_path / "none.json"))
    monkeypatch.setattr(M, "_log_discarded", lambda *a: None)
    return M.Memory(types.SimpleNamespace(history=[], terminate=False), enabled=False)


@pytest.fixture
def cards(monkeypatch, tmp_path):
    """Gate on, decisions logged under tmp_path; every card is recorded and answered with
    cards.answer ("approve", "decline" or None for no window / timeout)."""
    monkeypatch.setenv("LUMI_SHARED_MEMORY_APPROVAL", "1")
    monkeypatch.setattr(gate, "log_path", lambda: str(tmp_path / "tasks" / "shared_memory_decisions.jsonl"))
    seen = types.SimpleNamespace(answer="approve", asked=[])

    def ui(text, timeout):
        seen.asked.append({"text": text, "timeout": timeout})
        return seen.answer
    monkeypatch.setattr(gate, "_ask_ui", ui)
    return seen


def _decisions(tmp_path):
    path = tmp_path / "tasks" / "shared_memory_decisions.jsonl"
    return [json.loads(l) for l in path.read_text(encoding="utf-8").splitlines()] if path.exists() else []


def _private_counts(mem):
    return mem.collection_for("lumi").count(), mem.collection_for("lux").count()


def test_relational_write_raises_one_card_with_who_what_and_readers(mem, cards):
    assert mem._store_extracted_relations(LINE, [], []) == 1
    assert len(cards.asked) == 1
    text = cards.asked[0]["text"]
    assert "Lumi and Lux (their reflection) want to save a memory between the sisters (grudge)" in text
    assert "borrowed hairbrush" in text
    assert "Lumi's version: \u201cLux keeps bringing up the hairbrush.\u201d" in text
    assert "Lux's version: \u201cLumi never gave back my hairbrush.\u201d" in text
    assert "Who can read it: Lumi and Lux." in text
    assert cards.asked[0]["timeout"] == gate.DEFAULT_TIMEOUT_S


def test_deny_writes_nothing_and_leaves_private_memories_alone(mem, cards, tmp_path):
    mem.save_memory("Anthony likes pancakes.", persona="lumi")
    mem.save_memory("Anthony burns pancakes.", persona="lux")
    before = _private_counts(mem)
    cards.answer = "decline"
    assert mem._store_extracted_relations(LINE, [], []) == 0
    assert mem.relational_collection.count() == 0
    assert _private_counts(mem) == before
    assert mem.recall_relations("lumi", "hairbrush") == [] and mem.recall_relations("lux", "hairbrush") == []
    log = _decisions(tmp_path)
    assert [d["decision"] for d in log] == ["deny"]
    assert log[0]["store"] == "relational" and log[0]["readers"] == ["lumi", "lux"]


def test_approve_writes_once_and_both_sisters_recall_it(mem, cards, tmp_path):
    before = _private_counts(mem)
    assert mem._store_extracted_relations(LINE, [], []) == 1
    assert mem.relational_collection.count() == 1
    assert _private_counts(mem) == before
    assert [h["text"] for h in mem.recall_relations("lumi", "hairbrush")] == ["Lux keeps bringing up the hairbrush."]
    assert [h["text"] for h in mem.recall_relations("lux", "hairbrush")] == ["Lumi never gave back my hairbrush."]
    assert [d["decision"] for d in _decisions(tmp_path)] == ["approve"]


def test_no_window_or_timeout_writes_nothing_and_is_logged(mem, cards, tmp_path):
    cards.answer = None
    assert mem.save_relation(("lumi", "lux"), "gag", "The pancake saga continues.") == ""
    assert mem.relational_collection.count() == 0
    assert [d["decision"] for d in _decisions(tmp_path)] == ["no_answer"]


def test_a_broken_approval_window_never_lets_a_write_through(mem, cards, monkeypatch):
    def boom(text, timeout):
        raise RuntimeError("socket gone")
    monkeypatch.setattr(gate, "_ask_ui", boom)
    assert mem.save_relation(("lumi", "lux"), "gag", "The pancake saga continues.") == ""
    assert mem.relational_collection.count() == 0


def test_private_writes_never_ask(mem, cards):
    mem.save_memory("Anthony likes pancakes.", persona="lumi")
    mem.save_memory("Anthony burns pancakes.", persona="lux")
    assert _private_counts(mem) == (1, 1)
    assert cards.asked == []


def test_shared_core_fact_asks_and_deny_keeps_it_out(mem, cards):
    start = mem.shared_collection.count()
    cards.answer = "decline"
    assert mem.add_shared_fact("Anthony lent Lux a hairbrush.") == ""
    assert mem.shared_collection.count() == start
    cards.answer = "approve"
    assert mem.add_shared_fact("Anthony lent Lux a hairbrush.")
    assert mem.shared_collection.count() == start + 1
    assert len(cards.asked) == 2 and "Who can read it: Lumi and Lux." in cards.asked[0]["text"]


def test_seeded_user_name_never_asks(mem, cards):
    mem._seed_shared()
    assert cards.asked == []


def test_discarded_self_echo_never_asks(mem, cards):
    copied = "Lux still holds a grudge about the borrowed hairbrush."
    assert mem._store_extracted_relations(LINE, [copied], []) == 0
    assert cards.asked == []


def test_kill_switch_writes_without_a_card(mem, cards, monkeypatch, tmp_path):
    monkeypatch.setenv("LUMI_SHARED_MEMORY_APPROVAL", "0")
    assert mem._store_extracted_relations(LINE, [], []) == 1
    assert cards.asked == [] and _decisions(tmp_path) == []


def test_timeout_setting(monkeypatch):
    monkeypatch.setenv("LUMI_SHARED_MEMORY_APPROVAL_TIMEOUT_S", "45")
    assert gate.timeout_s() == 45
    monkeypatch.setenv("LUMI_SHARED_MEMORY_APPROVAL_TIMEOUT_S", "nonsense")
    assert gate.timeout_s() == gate.DEFAULT_TIMEOUT_S


def test_share_memory_never_offers_always_allow():
    assert not hitl_server.can_always_allow(gate.TOOL_NAME)


def test_card_goes_through_the_existing_approval_server(mem, monkeypatch):
    """The real path: hitl_server.ask_or_defer_threadsafe gets tool share_memory and the card text."""
    monkeypatch.setenv("LUMI_SHARED_MEMORY_APPROVAL", "1")
    monkeypatch.setattr(gate, "_log", lambda entry: None)
    calls = []
    monkeypatch.setattr(hitl_server, "ask_or_defer_threadsafe",
                        lambda tool, text, timeout: calls.append((tool, text)) or "approve")
    assert mem.save_relation(("lumi", "lux"), "promise", "Lux promised to stop hiding the remote.")
    assert calls and calls[0][0] == "share_memory" and "hiding the remote" in calls[0][1]


def test_reflection_asks_off_the_event_loop(mem, cards, monkeypatch):
    """The relation pass waits on the card in a worker thread, so the loop keeps running."""
    import threading
    threads = []

    def ui(text, timeout):
        threads.append(threading.current_thread())
        return "approve"
    monkeypatch.setattr(gate, "_ask_ui", ui)
    monkeypatch.setattr(M, "chat_sync", lambda *a, **k: types.SimpleNamespace(content=LINE))
    messages = [{"role": "user", "content": "hi both"},
                {"role": "assistant", "speaker": "", "content": "Hi!"},
                {"role": "assistant", "speaker": "shadow", "content": "Ugh, hi."}]

    async def run():
        main = threading.current_thread()
        stored = await mem._reflect_relations(messages)
        return stored, main
    stored, main = asyncio.run(run())
    assert stored == 1 and threads and threads[0] is not main
