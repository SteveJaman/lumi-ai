"""Memory consolidation, the "sleep cycle" (v1.3 Milestone 1).

Once a day, when you have been away for a while, each sister goes over the last 24 hours:
her own short-term memories, the relational memories she is in, and the room lines she was
part of (from the chat archive, Duo lines included). One short model call (the same
"Researcher tier" the reflection uses, keep_alive 30 s, no new model) returns

    {"diary": "<first person entry>", "facts": [{"text", "confidence", "scope", "source_ids"}]}

- The diary is saved in her own collection as type "diary" (you read it on the Memory page).
- Private facts are saved as type "semantic": durable facts that outlive the episodes.
- Shared facts are NEVER written on their own. They wait in data/tasks/consolidation_pending.json
  until you are back at the PC, then each one goes through memory.add_shared_fact, which asks on an
  approval card (modules/shared_memory_gate.py). Denied or unanswered: logged, not written. With
  the gate off (LUMI_SHARED_MEMORY_APPROVAL=0) they are skipped, never written.
- Pruning drops only old short-term rows that have faded (importance x recency below a floor) and
  keeps each sister under an episodic cap. Core, manual, diary, semantic rows, library chunks,
  importance >= 0.8, anything inside the window and tonight's fact sources are never pruned.

A dry run (`python -m modules.memory_consolidation --dry-run [--persona lumi|lux]`, or `!consolidate
dry`) does the model call and reports what would change; it writes no memory, prunes nothing and
queues nothing. Every run is logged to data/tasks/memory_consolidation.jsonl (errors also to
data/logs/memory_consolidation.log) and shows as a "Memory consolidation" chat card.

Switches (environment, read at call time): LUMI_MEMORY_CONSOLIDATION=0 (off), LUMI_CONSOLIDATION_HOUR
(3), _WINDOW_H (24), _MAX_FACTS (5), _IDLE_MIN (30), _PRUNE_DAYS (30), _PRUNE_FLOOR (0.1),
_EPISODIC_CAP (2000). See docs/memory-consolidation.md.
"""
from __future__ import annotations

import datetime
import json
import math
import os
import re
import threading
import time
import uuid
from typing import Callable, Dict, List, Optional

from constants import DATA_ROOT, FAST_MODEL_NAME
from modules.llm_providers import chat_sync
from modules.module import Module

CONFIDENCE_FLOOR = 0.6
NEAR_DUPLICATE = 0.7             # share of content words (Jaccard) that makes two facts the same
KEEP_IMPORTANCE = 0.8            # a row this important is never pruned
CHECK_S = 60
USER_BACK_S = 60                 # "the user is back": input idle under this
MAX_PROMPT_ROWS = 60
MAX_PROMPT_CHARS = 7000
MAX_ROOM_LINES = 60
MAX_ATTEMPTS_PER_DAY = 3
RETRY_AFTER_S = 3600
LOG_MAX_BYTES = 512 * 1024
CARD_TOOL = "memory_consolidation"
DEFAULT_PERSONAS = ("lumi", "lux")

ANSWER_FORMAT = {
    "type": "object", "required": ["diary", "facts"],
    "properties": {
        "diary": {"type": "string"},
        "facts": {"type": "array", "maxItems": 12, "items": {
            "type": "object", "required": ["text", "confidence", "scope", "source_ids"],
            "properties": {"text": {"type": "string"}, "confidence": {"type": "number"},
                           "scope": {"type": "string", "enum": ["private", "shared"]},
                           "source_ids": {"type": "array", "maxItems": 8, "items": {"type": "string"}}}}}}}
PROMPT = """You are {name}, going to sleep. Below is what happened in the last {hours} hours: your own
memory notes, things that happened between you and your sister, and lines from the chat. Write
(1) a short diary entry in the first person (3-6 sentences, your own voice, what mattered today) and
(2) up to {max_facts} durable facts worth keeping for months: things about the user ({host}) that stay
true (preferences, people, plans, habits). Skip small talk and anything that will not matter in a
week. Do not invent facts. What you or your sister like, hate or think is yours, not {host}'s, also when
{host} asked you about it: that belongs in the diary, never in the facts. A fact is "private" (only you remember it) unless it is a core fact both
sisters should know (the user's name, a big life fact): then "shared".

Answer with ONLY one JSON object, no prose, no markdown fences:
{{"diary": "...", "facts": [{{"text": "...", "confidence": 0.0-1.0, "scope": "private" or "shared", "source_ids": ["m1", "r1"]}}]}}
"text" is a plain sentence about the user. "source_ids" are the labels (m1, r1, c1...) it came from.
{day}
YOUR MEMORY NOTES:
{notes}

BETWEEN YOU AND YOUR SISTER:
{relations}

THE CHAT:
{chat}
"""


# The last try asks for the diary alone, as plain text: with no form to break there's nothing to lose but the facts.
PLAIN = """You are {name}, going to sleep. Write your diary entry for today: 3 to 6 sentences in the first person, in your own
voice, about what mattered. Only what is below happened; invent nothing. Write only the entry itself, no title, no list.
{day}
YOUR MEMORY NOTES:
{notes}

BETWEEN YOU AND YOUR SISTER:
{relations}

THE CHAT:
{chat}
"""
CATCH_UP_DAYS = 7            # a night that failed is made up by the next one that works, this far back
MIN_LOOSE = 40               # a diary saved out of a broken answer has to be at least this long


class ConsolidationError(Exception):
    """The model's answer or the run was unusable; nothing was written."""


# ── switches ─────────────────────────────────────────────────────────

def enabled() -> bool:
    return os.environ.get("LUMI_MEMORY_CONSOLIDATION", "1").strip().lower() not in ("0", "false", "off", "no")


def _num(name: str, default: float, lo: float, hi: float) -> float:
    try:
        v = float(os.environ.get(name, default))
    except (TypeError, ValueError):
        v = default
    return min(max(v, lo), hi)


def hour() -> int:
    return int(_num("LUMI_CONSOLIDATION_HOUR", 3, 0, 23))


def window_h() -> float:
    return _num("LUMI_CONSOLIDATION_WINDOW_H", 24, 1, 24 * 14)


def max_facts() -> int:
    return int(_num("LUMI_CONSOLIDATION_MAX_FACTS", 5, 0, 20))


def idle_min() -> float:
    return _num("LUMI_CONSOLIDATION_IDLE_MIN", 30, 0, 24 * 60)


def prune_days() -> float:
    return _num("LUMI_CONSOLIDATION_PRUNE_DAYS", 30, 1, 3650)


def prune_floor() -> float:
    return _num("LUMI_CONSOLIDATION_PRUNE_FLOOR", 0.1, 0, 1)


def episodic_cap() -> int:
    return int(_num("LUMI_CONSOLIDATION_EPISODIC_CAP", 2000, 10, 1_000_000))


# ── files ────────────────────────────────────────────────────────────

def _tasks(name: str) -> str:
    return os.path.join(DATA_ROOT, "tasks", name)


def state_path() -> str:
    return _tasks("consolidation_state.json")


def pending_path() -> str:
    return _tasks("consolidation_pending.json")


def log_path() -> str:
    return _tasks("memory_consolidation.jsonl")


def unsaved_path() -> str:
    """Rows on their way into her memory. Gone once they're there and read back; still here after a crash."""
    return _tasks("consolidation_unsaved.json")


def error_log_path() -> str:
    return os.path.join(DATA_ROOT, "logs", "memory_consolidation.log")


_file_lock = threading.RLock()
_running = threading.Lock()


def _read_json(path: str, default):
    try:
        with open(path, encoding="utf-8") as f:
            return json.load(f)
    except (OSError, ValueError):
        return default


def _write_json(path: str, data) -> None:
    os.makedirs(os.path.dirname(path), exist_ok=True)
    tmp = f"{path}.{os.getpid()}.tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(data, f, ensure_ascii=False, indent=1)
        f.flush()
        os.fsync(f.fileno())
    for wait in (0.05, 0.2, 0.5, 0):                       # OneDrive or a virus scanner has it for a moment
        try:
            return os.replace(tmp, path)
        except PermissionError:
            if not wait:
                raise
            time.sleep(wait)


def _now_iso() -> str:
    return datetime.datetime.now().isoformat(timespec="seconds")


def _log(entry: dict) -> None:
    """One JSON line per run or decision (the older half goes past LOG_MAX_BYTES)."""
    try:
        path = log_path()
        os.makedirs(os.path.dirname(path), exist_ok=True)
        line = json.dumps({"at": _now_iso(), **entry}, ensure_ascii=False, default=str)
        with _file_lock:
            if os.path.exists(path) and os.path.getsize(path) > LOG_MAX_BYTES:
                with open(path, encoding="utf-8") as f:
                    keep = f.readlines()
                with open(path, "w", encoding="utf-8") as f:
                    f.writelines(keep[len(keep) // 2:])
            with open(path, "a", encoding="utf-8") as f:
                f.write(line + "\n")
    except OSError as e:
        print(f"MEMORY: consolidation log not written: {e}")


def _log_error(persona: str, message: str, signals=None) -> None:
    print(f"\033[91mMEMORY: consolidation failed for {persona}: {message}\033[0m")
    try:
        path = error_log_path()
        os.makedirs(os.path.dirname(path), exist_ok=True)
        with _file_lock:
            if os.path.exists(path) and os.path.getsize(path) > LOG_MAX_BYTES:
                with open(path, encoding="utf-8") as f:
                    keep = f.readlines()
                with open(path, "w", encoding="utf-8") as f:
                    f.writelines(keep[len(keep) // 2:])
            with open(path, "a", encoding="utf-8") as f:
                f.write(f"{_now_iso()} [{persona}] {message}\n")
    except OSError:
        pass
    try:
        from modules.log_hub import emit
        emit(signals, "memory", f"consolidation failed ({persona}): {message[:200]}", level="warn")
    except Exception:
        pass


# ── pending shared candidates ────────────────────────────────────────

def load_pending() -> List[dict]:
    rows = _read_json(pending_path(), [])
    return [r for r in rows if isinstance(r, dict) and r.get("text")] if isinstance(rows, list) else []


def _save_pending(rows: List[dict]) -> None:
    _write_json(pending_path(), rows)


def _queue_shared(persona: str, cand: dict, card_id: str) -> bool:
    """Queue one shared candidate (once). False when the same text is already waiting."""
    with _file_lock:
        rows = load_pending()
        key = _norm(cand["text"])
        if any(_norm(r["text"]) == key for r in rows):
            return False
        rows.append({"id": uuid.uuid4().hex[:12], "persona": persona, "text": cand["text"],
                     "confidence": cand.get("confidence"), "source_ids": cand.get("source_ids", []),
                     "card_id": card_id, "queued_at": _now_iso()})
        _save_pending(rows)
    return True


# ── text helpers ─────────────────────────────────────────────────────

def _norm(text: str) -> str:
    return " ".join(re.findall(r"[a-z0-9']+", str(text or "").lower()))


def _similar(a: str, b: str) -> bool:
    from modules import memory as M
    wa, wb = M._content_words(a), M._content_words(b)
    if _norm(a) == _norm(b):
        return True
    if len(wa) < 2 or len(wb) < 2:
        return False
    return len(wa & wb) / len(wa | wb) >= NEAR_DUPLICATE


def _display(persona: str) -> str:
    try:
        from modules import persona_registry as reg
        return reg.display(persona)
    except Exception:
        return persona.title()


def _host() -> str:
    try:
        from constants import HOST
        return (HOST.name or "").strip() or "the user"
    except Exception:
        return "the user"


# ── gathering ────────────────────────────────────────────────────────

def _gather(mem, persona: str, since: datetime.datetime) -> dict:
    """What she lived through in the window, as labelled rows (labels map back to memory ids)."""
    from modules import chat_archive, memory as M
    notes = mem.episodic_since(persona, since)
    labels: Dict[str, str] = {}
    note_lines, used = [], 0
    for i, row in enumerate(notes[-MAX_PROMPT_ROWS:], 1):
        label = f"m{i}"
        labels[label] = row["id"]
        line = f"[{label}] {row['text'].strip()[:300]}"
        used += len(line)
        if used > MAX_PROMPT_CHARS // 3:
            break
        note_lines.append(line)

    rel_lines = []
    try:
        res = mem.relational_collection.get(include=["documents", "metadatas"])
        rows = []
        for rid, doc, meta in zip(res.get("ids") or [], res.get("documents") or [], res.get("metadatas") or []):
            meta = meta or {}
            if not meta.get(f"member_{persona}"):
                continue
            try:
                if datetime.datetime.fromisoformat(meta.get("created") or "") < since:
                    continue
            except (TypeError, ValueError):
                continue
            rows.append((rid, (meta.get(f"view_{persona}") or doc or "").strip(), meta.get("kind", "")))
        for i, (rid, text, kind) in enumerate(rows[-20:], 1):
            labels[f"r{i}"] = rid
            rel_lines.append(f"[r{i}] ({kind}) {text[:300]}")
    except Exception:
        pass

    msgs = []
    try:
        msgs = chat_archive.since(since.timestamp(), limit=400)
    except Exception as e:
        print(f"MEMORY: consolidation could not read the chat archive: {e}")
    try:
        part = M.split_by_persona(msgs)[persona]      # only what she was part of
    except Exception:
        part = [m for m in msgs if m.get("role") in ("user", "assistant")] if persona == "lumi" else []
    host = _host()
    chat_lines, own, user = [], [], []
    for m in part[-MAX_ROOM_LINES:]:
        text = str(m.get("content") or "").strip()
        if not text or m.get("source") in ("command", "brief", "guest", "to_guest", "watch"):
            continue
        if m.get("role") == "user":
            who = m.get("speaker") or host
            user.append(text)
        else:
            who = _display(M.persona_of(m.get("speaker", "")))
            own.append(text)
        chat_lines.append(f"{who}: {text[:240]}")
    chat = "\n".join(chat_lines)[-(MAX_PROMPT_CHARS // 2):]
    return {"notes": notes, "labels": labels, "note_lines": note_lines, "rel_lines": rel_lines,
            "chat": chat, "own_lines": own, "user_lines": user,
            "empty": not (note_lines or rel_lines or chat_lines)}


# ── the model call ───────────────────────────────────────────────────

def _call_model(persona: str, g: dict) -> dict:
    """{"diary", "facts", "how"} from the model, or ConsolidationError. Up to three tries: the form, the form with more room, and
    the diary alone as plain text. `how`: "form", "rescued" (out of a broken answer) or "plain". A whole answer always wins."""
    from modules import resource_governor, router as roster_router
    days = g.get("days") or 1
    fill = dict(name=_display(persona), hours=int(g.get("hours") or window_h()), host=_host(), max_facts=max_facts(),
                day=f"(Nothing was written for the last {days} days: this entry covers all of them.)\n" if days > 1 else "",
                notes="\n".join(g["note_lines"]) or "(none)", relations="\n".join(g["rel_lines"]) or "(none)", chat=g["chat"] or "(none)")
    model, keep_alive = roster_router.for_background("RESEARCH", FAST_MODEL_NAME, "30s")
    loose, last = None, ConsolidationError("The model gave an empty answer.")
    for tokens, temperature, form in ((1400, 0.3, True), (2400, 0.1, True), (700, 0.4, False)):   # a full day used to run out of room halfway through the JSON
        if not form and loose:                             # a rescued entry comes with its facts and is hers already
            break
        try:
            resp = resource_governor.in_background(chat_sync)(
                model, [{"role": "user", "content": (PROMPT if form else PLAIN).format(**fill)}], think=False, keep_alive=keep_alive,
                options={"temperature": temperature, "num_predict": tokens, "num_ctx": 8192, **({"format": ANSWER_FORMAT} if form else {})})
            raw = (getattr(resp, "content", "") or "").strip()
            if form:
                try:
                    return {**parse_answer(raw), "how": "form"}
                except ConsolidationError as e:
                    last, got = e, rescue(raw)
                    if got and len(got["diary"]) > len((loose or {"diary": ""})["diary"]):
                        loose = {**got, "how": "rescued"}
            else:
                diary = _entry(raw, loose=True)
                if diary:
                    return {"diary": diary, "facts": [], "how": "plain"}
        except ConsolidationError as e:
            last = e
        except Exception as e:                             # Ollama restarting, a time-out: the next try may work
            last = ConsolidationError(f"{type(e).__name__}: {e}")
    if loose:
        return loose
    raise last


_NOT_AN_ENTRY = re.compile(r"^\W*(?:\.\.\.|first person entry|string|diary|none|null|n/?a|sorry|i can(?:'|no)t|i(?:'m| am) (?:unable|sorry)|as an ai|here(?:'s| is)|sure|okay|certainly)\b", re.I)


def _entry(text: Any, loose: bool = False) -> str:
    """A diary entry fit to keep, or "". loose: it comes from a broken or free answer, so it has to look like an entry, and it
    ends with its last whole sentence."""
    if not isinstance(text, str):
        return ""
    text = re.sub(r"<think>.*?(?:</think>|$)", "", text, flags=re.S)
    text = re.sub(r"[\x00-\x08\x0b\x0c\x0e-\x1f\x7f\ufffd]", "", text).strip()
    if len(re.findall(r"[^\W\d_]", text)) < 2:
        return ""
    if loose:
        text = re.sub(r"^```\w*|```$", "", text, flags=re.M).strip().strip('"\u201c\u201d').strip()
        end = max((m.end() for m in re.finditer(r"[.!?\u2026][\"\u201d')]*(?=\s|$)", text)), default=0)
        text = text[:end].strip()
        words = re.findall(r"\w+", text.lower())
        if (len(text) < MIN_LOOSE or _NOT_AN_ENTRY.match(text) or text[:1] in "{[<" or '":' in text or not re.search(r"\b(?:i|i'm|i've|me|my|we)\b", text, re.I)
                or len(set(words)) < len(words) * 0.3):    # going round in circles
            return ""
    if len(text) > 2000:
        cut = text[:2000]
        text = cut[:max(cut.rfind(x) for x in (". ", "! ", "? ")) + 1].strip() or cut
    return text


def _loads(text: str) -> Any:
    try:
        return json.loads(text, strict=False)              # a real line break inside a string is fine
    except (ValueError, RecursionError):
        return None


def parse_answer(raw: str) -> dict:
    """The model's JSON object, or ConsolidationError. Fences, thinking and chatter around it are fine."""
    if not raw:
        raise ConsolidationError("The model gave an empty answer.")
    text = re.sub(r"<think>.*?</think>", "", raw, flags=re.S)
    text = re.sub(r"^```(?:json)?|```$", "", text.strip(), flags=re.M).strip()
    obj = _loads(text)
    if obj is None:
        match = re.search(r"\{.*\}", text, re.S)
        if match:
            obj = _loads(match.group(0)) or _loads(re.sub(r",\s*([}\]])", r"\1", match.group(0)))      # a comma too many
    if not isinstance(obj, dict):
        raise ConsolidationError("The model's answer was not valid JSON.")
    diary = _entry(obj.get("diary"))
    if not diary or re.fullmatch(r"\W*|string", diary, re.I):
        raise ConsolidationError("The model's answer had no diary entry.")
    facts = obj.get("facts", [])
    if facts is None:
        facts = []
    if not isinstance(facts, list):
        raise ConsolidationError("The model's facts were not a list.")
    return {"diary": diary, "facts": facts[:40]}


_STRING = r'"((?:[^"\\]|\\.)*)'


def rescue(raw: str) -> Optional[dict]:
    """What is whole in an answer that stopped halfway or broke: the diary up to its last finished sentence, and every
    fact that is complete. None when there's no entry in it."""
    m = re.search(r'"diary"\s*:\s*' + _STRING, raw or "", re.S)
    if not m:
        return None
    body = re.sub(r"\\(?:u[0-9a-fA-F]{0,3})?$", "", m.group(1))          # cut inside an escape
    text = _loads(f'"{body}"')
    diary = _entry(text if isinstance(text, str) else "", loose=True)
    if not diary:
        return None
    facts = []
    for f in re.findall(r"\{[^{}]*\}", raw[m.end():], re.S):
        f = _loads(f)
        if isinstance(f, dict) and isinstance(f.get("text"), str):
            facts.append(f)
    return {"diary": diary, "facts": facts}


# ── writing it down ──────────────────────────────────────────────────

_IDS = uuid.UUID("6b1f6c1e-2f0c-4f4e-9f0b-1c8b5e6d7a10")


def entry_id(persona: str, day: str, text: str = "") -> str:
    """The same night, the same id: a second run, or one after a crash, writes over its own entry instead of adding another."""
    return str(uuid.uuid5(_IDS, f"{persona}|{day}|{' '.join(text.lower().split())}"))


def _there(col, ids: List[str]) -> Dict[str, str]:
    got = col.get(ids=ids, include=["documents"])
    return dict(zip(got.get("ids") or [], got.get("documents") or []))


def _store(mem, persona: str, ids: List[str], docs: List[str], metas: List[dict]) -> None:
    """Into her memory for good: noted on disk first, written in one call, read back, tried again when it isn't there."""
    with _file_lock:
        waiting = [w for w in (_read_json(unsaved_path(), []) or []) if isinstance(w, dict) and w.get("persona") != persona]
        _write_json(unsaved_path(), waiting + [{"persona": persona, "ids": ids, "docs": docs, "metas": metas}])
    col, last = mem.collection_for(persona), None
    for wait in (0.2, 1.0, 0):
        try:
            col.upsert(ids=ids, documents=docs, metadatas=metas)
            if _there(col, ids) == dict(zip(ids, docs)):
                break
            last = "it wasn't there when read back"
        except Exception as e:
            last = f"{type(e).__name__}: {e}"
        if not wait:
            raise ConsolidationError(f"The entry couldn't be saved: {last}. It's kept and goes in with the next run.")
        time.sleep(wait)
    idx = mem.index_for(persona)
    if idx is not None:
        idx.mark_dirty()
    with _file_lock:
        left = [w for w in (_read_json(unsaved_path(), []) or []) if isinstance(w, dict) and w.get("persona") != persona]
        if left:
            _write_json(unsaved_path(), left)
        elif os.path.exists(unsaved_path()):
            os.remove(unsaved_path())


def finish_unsaved(mem, persona: str) -> bool:
    """An entry that was written but never reached her memory (a crash, a locked database) goes in now."""
    for w in _read_json(unsaved_path(), []) or []:
        try:
            if w["persona"] == persona and w["ids"] and len(w["ids"]) == len(w["docs"]) == len(w["metas"]):
                _store(mem, persona, w["ids"], w["docs"], w["metas"])
                return True
        except (TypeError, KeyError):
            continue
    return False


def last_entry(mem, persona: str) -> Optional[datetime.datetime]:
    """When her newest diary entry was written."""
    from modules import memory as M
    for r in reversed(mem.episodic_since(persona, None, types=(M.DIARY_TYPE,))):
        try:
            return datetime.datetime.fromisoformat(r["meta"].get("timestamp"))
        except (TypeError, ValueError):
            continue
    return None


def _screen_facts(mem, persona: str, facts: list, g: dict) -> List[dict]:
    """Decide each candidate: [{"text", "confidence", "scope", "source_ids", "decision", "reason"}].
    decision: keep | drop. The cap and the shared/private split come after."""
    from modules import memory as M
    durable = [r["text"] for r in mem.episodic_since(persona, None, types=(M.SEMANTIC_TYPE, "manual", "core"))]
    try:
        durable += list((mem.shared_collection.get().get("documents")) or [])
    except Exception:
        pass
    out, seen = [], []
    for f in facts:
        if not isinstance(f, dict):
            out.append({"text": str(f)[:200], "decision": "drop", "reason": "not an object"})
            continue
        text = " ".join(str(f.get("text") or "").split())[:400]
        try:
            conf = float(f.get("confidence"))
        except (TypeError, ValueError):
            conf = 0.0
        scope = "shared" if str(f.get("scope", "")).strip().lower() == "shared" else "private"
        srcs = []
        for label in f.get("source_ids") or []:
            real = g["labels"].get(str(label).strip().lower())
            if real and real not in srcs:
                srcs.append(real)
        row = {"text": text, "confidence": round(conf, 2), "scope": scope, "source_ids": srcs,
               "decision": "drop", "reason": ""}
        out.append(row)
        if not text:
            row["reason"] = "empty"
        elif conf < CONFIDENCE_FLOOR:
            row["reason"] = f"confidence {conf:.2f} below {CONFIDENCE_FLOOR}"
        elif M._is_poisoned_fact(text):
            row["reason"] = f"poisoned: {M._is_poisoned_fact(text)}"
        elif M._self_echo(text, g["own_lines"], g["user_lines"]):
            row["reason"] = f"self echo: {M._self_echo(text, g['own_lines'], g['user_lines'])}"
        elif any(_similar(text, d) for d in durable + seen):
            row["reason"] = "near duplicate"
        else:
            row["decision"] = "keep"
            seen.append(text)
    return out


# ── pruning ──────────────────────────────────────────────────────────

def strength(meta: dict, now: datetime.datetime) -> float:
    """Importance x recency, the same exp formula and half-life as Memory._score_memory."""
    from modules import memory as M
    try:
        importance = max(0.0, min(1.0, float(meta.get("importance", M.DEFAULT_IMPORTANCE))))
    except (TypeError, ValueError):
        importance = M.DEFAULT_IMPORTANCE
    try:
        age_days = (now - datetime.datetime.fromisoformat(meta.get("timestamp"))).total_seconds() / 86400.0
        recency = math.exp(-age_days / M.RECENCY_HALFLIFE_DAYS)
    except Exception:
        recency = 0.5
    return importance * recency


def plan_prune(mem, persona: str, window_start: datetime.datetime, protect_ids, now=None) -> List[dict]:
    """Short-term rows to drop: [{"id", "text", "strength", "why"}]. Read only."""
    from modules import memory as M
    now = now or datetime.datetime.now()
    protect = set(protect_ids or ())
    rows = mem.episodic_since(persona, None, types=(M.EPISODIC_TYPE,))
    eligible = []
    for r in rows:
        meta = r["meta"]
        if r["id"] in protect or meta.get("type") != M.EPISODIC_TYPE:
            continue
        try:
            imp = float(meta.get("importance", M.DEFAULT_IMPORTANCE))
        except (TypeError, ValueError):
            imp = M.DEFAULT_IMPORTANCE
        if imp >= KEEP_IMPORTANCE:
            continue
        try:
            ts = datetime.datetime.fromisoformat(meta.get("timestamp"))
        except (TypeError, ValueError):
            continue                                  # no usable time: leave it alone
        if ts >= window_start:
            continue
        eligible.append({"id": r["id"], "text": r["text"], "strength": strength(meta, now), "ts": ts})
    drop: Dict[str, dict] = {}
    for e in eligible:
        if (now - e["ts"]).total_seconds() / 86400.0 > prune_days() and e["strength"] < prune_floor():
            drop[e["id"]] = {**e, "why": "faded"}
    remaining = len(rows) - len(drop)
    over = remaining - episodic_cap()
    if over > 0:
        for e in sorted((e for e in eligible if e["id"] not in drop), key=lambda e: e["strength"])[:over]:
            drop[e["id"]] = {**e, "why": "over the cap"}
    return [{"id": d["id"], "text": d["text"][:120], "strength": round(d["strength"], 4), "why": d["why"]}
            for d in sorted(drop.values(), key=lambda d: d["strength"])]


# ── the card ─────────────────────────────────────────────────────────

def _summary(diary: bool, kept: int, waiting: int, pruned: int, dry_run: bool, shared_saved: int = 0) -> str:
    facts = f"{kept} fact{'s' * (kept != 1)}"
    if dry_run:
        parts = ["Dry run, nothing changed", "would save a diary" if diary else "no diary",
                 f"would keep {facts}"]
        if waiting:
            parts.append(f"{waiting} would wait for your OK")
        parts.append(f"would prune {pruned}")
        return " \u00b7 ".join(parts)
    parts = ["Diary saved" if diary else "No diary", f"{facts} kept"]
    if waiting:
        parts.append(f"{waiting} waiting for your OK")
    if shared_saved:
        parts.append(f"{shared_saved} shared fact{'s' * (shared_saved != 1)} saved")
    parts.append(f"{pruned} pruned")
    return " \u00b7 ".join(parts)


def _card(card_id: str, persona: str, dry_run: bool, state: str, step: str = "", body: str = "",
          **data):
    try:
        from modules import chat_cards
        title = f"Sleep cycle{' (dry run)' if dry_run else ''}: {_display(persona)}"
        return chat_cards.upsert(card_id, "consolidation", CARD_TOOL, state=state, title=title,
                                 body=body, data={"step": step, "persona": persona, "dry_run": dry_run, **data})
    except Exception as e:
        print(f"MEMORY: consolidation card not updated: {e}")
        return None


# ── one run ──────────────────────────────────────────────────────────

def run_once(persona: str, dry_run: bool = False, mem=None, signals=None, now=None,
             prune_preview: bool = False) -> dict:
    """Consolidate one sister's last window. Never raises: a failure comes back as
    {"status": "failed", "error": ...} with nothing written. A dry run writes, prunes and
    queues nothing."""
    from modules import memory as M
    persona = str(persona or "").lower()
    started = time.time()
    card_id = f"consolidation-{persona}-{uuid.uuid4().hex[:8]}"
    res = {"persona": persona, "dry_run": bool(dry_run), "status": "failed", "card_id": card_id,
           "diary": "", "diary_id": "", "kept": [], "queued": [], "pruned": [], "decisions": [],
           "skipped_shared": 0, "error": ""}
    if not enabled():
        res.update(status="disabled")
        return res
    if persona not in M.PERSONAS:
        res["error"] = f"Unknown persona {persona!r}."
        return res
    mem = mem or getattr(signals, "memory_module", None) or getattr(signals, "memory", None)
    if mem is None:
        res["error"] = "The memory module is not loaded."
        _log({"persona": persona, "dry_run": dry_run, "status": "failed", "error": res["error"]})
        return res
    now = now or datetime.datetime.now()
    since = now - datetime.timedelta(hours=window_h())
    _running.acquire()                        # !consolidate during the nightly run waits for it
    try:
        if not dry_run:
            finish_unsaved(mem, persona)
        mem.collection_for(persona).count()   # a memory that can't be read is a failed night, not a quiet one
        before = last_entry(mem, persona)
        if before and before < since:         # nights that failed since then: this entry makes up for them
            since = max(before, now - datetime.timedelta(days=CATCH_UP_DAYS))
        _card(card_id, persona, dry_run, "running", "Reading the last day")
        g = _gather(mem, persona, since)
        g["hours"] = (now - since).total_seconds() / 3600
        g["days"] = round(g["hours"] / 24)
        if g["empty"]:
            res.update(status="empty")
            _card(card_id, persona, dry_run, "done", "", "Nothing new in the last day.", empty=True)
            _log({"persona": persona, "dry_run": dry_run, "status": "empty", "window_h": window_h()})
            return res
        _card(card_id, persona, dry_run, "running", "Writing the diary")
        answer = _call_model(persona, g)
        res["how"] = answer["how"]
        _card(card_id, persona, dry_run, "running", "Choosing what to keep")
        screened = _screen_facts(mem, persona, answer["facts"], g)
        cap, taken = max_facts(), 0
        for f in sorted((f for f in screened if f["decision"] == "keep"), key=lambda f: -f["confidence"]):
            taken += 1
            if taken > cap:
                f.update(decision="drop", reason=f"over the cap of {cap}")
        keep_private = [f for f in screened if f["decision"] == "keep" and f["scope"] != "shared"]
        keep_shared = [f for f in screened if f["decision"] == "keep" and f["scope"] == "shared"]
        res["diary"] = answer["diary"]

        from modules import shared_memory_gate
        gate_on = shared_memory_gate.enabled()
        if keep_shared and not gate_on:
            for f in keep_shared:
                f.update(decision="skipped_gate_off", reason="shared approval is off; never written without it")
            res["skipped_shared"] = len(keep_shared)
            keep_shared = []

        protect = {s for f in keep_private + keep_shared for s in f["source_ids"]}
        _card(card_id, persona, dry_run, "running", "Pruning old memories")
        pruned = plan_prune(mem, persona, since, protect, now)

        stamp = now.isoformat(timespec="seconds")
        if not dry_run:
            ids, docs, metas = [], [], []
            day = now.strftime("%Y-%m-%d")
            diary_id = entry_id(persona, day)
            if answer["how"] != "form":           # today's whole entry isn't written over by a rescued one
                answer["diary"] = res["diary"] = _there(mem.collection_for(persona), [diary_id]).get(diary_id) or answer["diary"]
            ids.append(diary_id)
            docs.append(answer["diary"])
            metas.append({"type": M.DIARY_TYPE, "timestamp": stamp, "importance": 0.5, "valence": "",
                          "session_id": getattr(mem, "session_id", ""), "user_id": M._current_user_id(),
                          "persona": persona, "date": day, "since": since.isoformat(timespec="seconds"), "how": answer["how"]})
            for f in keep_private:
                fid = entry_id(persona, day, f["text"])
                f["id"] = fid
                ids.append(fid)
                docs.append(f["text"])
                metas.append({"type": M.SEMANTIC_TYPE, "timestamp": stamp,
                              "importance": round(min(0.85, max(0.6, f["confidence"])), 2), "valence": "",
                              "session_id": getattr(mem, "session_id", ""), "user_id": M._current_user_id(),
                              "persona": persona, "confidence": f["confidence"],
                              "source_ids": ",".join(f["source_ids"])})   # Chroma metadata must be scalars
            _store(mem, persona, ids, docs, metas)
            res["diary_id"] = diary_id
            for f in keep_shared:
                if _queue_shared(persona, f, card_id):
                    res["queued"].append(f)
                else:
                    f.update(decision="drop", reason="already waiting for your OK")
            if pruned and not prune_preview:        # the job's first night only shows what it would prune
                mem.delete_memories(persona, [p["id"] for p in pruned])
        else:
            res["queued"] = list(keep_shared)
        res["kept"] = keep_private
        res["pruned"] = pruned
        res["decisions"] = [{"text": f["text"][:200], "decision": f["decision"], "reason": f["reason"],
                             "scope": f.get("scope"), "confidence": f.get("confidence")} for f in screened]
        res["status"] = "done"
        _card(card_id, persona, dry_run, "done", "",
              _summary(bool(res["diary"]) if dry_run else bool(res["diary_id"]), len(res["kept"]),
                       len(res["queued"]), len(res["pruned"]), dry_run)
              + (f" · first night: nothing pruned, {len(res['pruned'])} would go"
                 if prune_preview and not dry_run and res["pruned"] else ""),
              diary=res["diary"][:600], diary_saved=bool(res["diary_id"]), kept=len(res["kept"]),
              waiting=len(res["queued"]), pruned=len(res["pruned"]), shared_saved=0)
    except Exception as e:                    # incl. ConsolidationError: nothing was written
        res.update(status="failed", error=f"{type(e).__name__}: {e}" if not isinstance(e, ConsolidationError) else str(e))
        _log_error(persona, res["error"], signals)
        _card(card_id, persona, dry_run, "failed", "", res["error"], error=res["error"])
    finally:
        _running.release()
    _log({"persona": persona, "dry_run": bool(dry_run), "status": res["status"], "error": res["error"],
          "prune_preview": bool(prune_preview), "window_h": window_h(), "diary_saved": bool(res["diary_id"]), "how": res.get("how", ""),
          "kept": [{"id": f.get("id"), "text": f["text"][:200]} for f in res["kept"]],
          "queued": [f["text"][:200] for f in res["queued"]], "skipped_shared": res["skipped_shared"],
          "pruned_ids": [p["id"] for p in res["pruned"]], "decisions": res["decisions"],
          "seconds": round(time.time() - started, 1)})
    return res


def run_all(dry_run: bool = False, mem=None, signals=None, personas=None, now=None,
            prune_preview: bool = False) -> List[dict]:
    from modules import memory as M
    return [run_once(p, dry_run, mem=mem, signals=signals, now=now, prune_preview=prune_preview)
            for p in (personas or M.PERSONAS)]


# ── shared candidates, once you are back ─────────────────────────────

def resolve_pending(mem, signals=None) -> List[dict]:
    """Ask for each waiting shared fact through add_shared_fact (an approval card). Blocks while a
    card waits: call from a worker thread. Denied or unanswered: logged, not written. Gate off:
    skipped (never written without approval). Returns [{"text", "outcome"}]."""
    from modules import shared_memory_gate
    done = []
    if enabled() and shared_memory_gate.enabled() and not shared_memory_gate.approver_open():
        return done                                   # nobody could see the card: keep them queued
    with _file_lock:
        rows = load_pending()
    for row in rows:
        with _file_lock:                              # take it off the queue first: asked once
            _save_pending([r for r in load_pending() if r.get("id") != row.get("id")])
        if not enabled():
            outcome = "skipped_disabled"
        elif not shared_memory_gate.enabled():
            outcome = "skipped_gate_off"
        else:
            try:
                fid = mem.add_shared_fact(row["text"], writer=_display(row.get("persona", "lumi")))
                outcome = "saved" if fid else "not_approved"
            except Exception as e:
                outcome = f"error: {e}"
                _log_error(row.get("persona", "?"), f"shared fact failed: {e}", signals)
        _log({"persona": row.get("persona"), "shared_fact": row["text"][:200], "outcome": outcome,
              "confidence": row.get("confidence")})
        done.append({"text": row["text"], "outcome": outcome})
        _bump_card(row, outcome)
    return done


def _bump_card(row: dict, outcome: str) -> None:
    """After a shared fact was answered, the run's card counts one fewer waiting."""
    try:
        from modules import chat_cards
        card = chat_cards.get(row.get("card_id") or "")
        if not card:
            return
        d = card.get("data", {})
        waiting = max(0, int(d.get("waiting", 0)) - 1)
        saved = int(d.get("shared_saved", 0)) + (1 if outcome == "saved" else 0)
        body = _summary(bool(d.get("diary_saved")), int(d.get("kept", 0)), waiting, int(d.get("pruned", 0)),
                        False, saved)
        _card(card["card_id"], d.get("persona", "lumi"), False, card["state"], "", body,
              waiting=waiting, shared_saved=saved)
    except Exception:
        pass


# ── the nightly job ──────────────────────────────────────────────────

def load_state() -> dict:
    s = _read_json(state_path(), {})
    return s if isinstance(s, dict) else {}


def _save_state(s: dict) -> None:
    try:
        _write_json(state_path(), s)
    except OSError as e:
        print(f"MEMORY: consolidation state not saved: {e}")


def due(now: datetime.datetime, state: dict, idle_s: float) -> bool:
    """Once a day at or after the hour, once you have been away long enough; a missed hour
    is made up later the same day. Failures retry after an hour, at most 3 times a day."""
    today = now.strftime("%Y-%m-%d")
    if state.get("last_run_date") == today or now.hour < hour():
        return False
    if idle_s < idle_min() * 60:
        return False
    tries = state.get("attempts", {})
    if tries.get("date") == today:
        if tries.get("n", 0) >= MAX_ATTEMPTS_PER_DAY:
            return False
        if now.timestamp() < float(tries.get("retry_at", 0)):
            return False
    return True


class ConsolidationJob(Module):
    """Checks once a minute; the work runs in a worker thread, never on the loop."""

    def __init__(self, signals, enabled=True, idle_fn: Optional[Callable[[], float]] = None,
                 clock: Optional[Callable[[], datetime.datetime]] = None, threaded: bool = True):
        super().__init__(signals, enabled)
        if idle_fn is None:
            from modules.daily_brief import _input_idle_s as idle_fn
        self.idle_fn = idle_fn
        self.clock = clock or datetime.datetime.now
        self.threaded = threaded
        self._worker: Optional[threading.Thread] = None
        self._resolving: Optional[threading.Thread] = None
        self.thread_done = threading.Event()

    def _busy(self) -> bool:
        try:
            from modules import automation_stop
            if automation_stop.should_yield():
                return True
        except Exception:
            pass
        return bool(getattr(self.signals, "AI_thinking", False) or getattr(self.signals, "AI_speaking", False))

    def _memory(self):
        return getattr(self.signals, "memory_module", None) or getattr(self.signals, "memory", None)

    def _spawn(self, fn, name: str) -> threading.Thread:
        if not self.threaded:
            fn()
            return None
        t = threading.Thread(target=fn, name=name, daemon=True)
        t.start()
        return t

    def tick(self) -> Optional[str]:
        """"run", "pending" or None."""
        if not enabled() or self._busy():
            return None
        mem = self._memory()
        if mem is None:
            return None
        idle = float(self.idle_fn())
        if load_pending() and idle < USER_BACK_S and not (self._resolving and self._resolving.is_alive()):
            self._resolving = self._spawn(lambda: self._resolve(mem), "lumi-consolidation-ask")
            return "pending"
        if self._worker and self._worker.is_alive():
            return None
        now = self.clock()
        if not due(now, load_state(), idle):
            return None
        self._worker = self._spawn(lambda: self._run(mem, now), "lumi-consolidation")
        return "run"

    def _resolve(self, mem) -> None:
        try:
            resolve_pending(mem, self.signals)
        except Exception as e:
            _log_error("shared", str(e), self.signals)

    def _run(self, mem, now: datetime.datetime) -> None:
        today = now.strftime("%Y-%m-%d")
        state = load_state()
        tries = state.get("attempts", {})
        n = (tries.get("n", 0) if tries.get("date") == today else 0) + 1
        from modules import memory as M
        done_today = list(tries.get("done", [])) if tries.get("date") == today else []
        todo = [p for p in M.PERSONAS if p not in done_today]      # a retry redoes only who failed
        try:
            # The first scheduled night writes the diary and facts but only previews pruning
            # (card + log say what would go); pruning starts the night after.
            results = run_all(False, mem=mem, signals=self.signals, now=now, personas=todo,
                              prune_preview=not state.get("prune_armed"))
        except Exception as e:                       # run_once never raises; this is a last net
            _log_error("all", str(e), self.signals)
            results = [{"status": "failed"} for _ in todo]
        for p, r in zip(todo, results):
            if r.get("status") != "failed" or r.get("diary_id"):    # a saved diary is never redone
                done_today.append(p)
        state = load_state()
        if any(r["status"] == "failed" for r in results):
            state["attempts"] = {"date": today, "n": n, "retry_at": now.timestamp() + RETRY_AFTER_S,
                                 "done": done_today}
        else:
            state.update(last_run_date=today, last_run_at=_now_iso(), attempts={}, prune_armed=True)
        _save_state(state)
        self.thread_done.set()

    def init_event_loop(self):
        if not self.enabled:
            return
        while not getattr(self.signals, "terminate", False):
            try:
                self.tick()
            except Exception as e:
                print(f"\033[90m[Consolidation] skipped a check: {type(e).__name__}: {e}\033[0m")
            for _ in range(CHECK_S):
                if getattr(self.signals, "terminate", False):
                    return
                time.sleep(1)


# ── the Memory page's filters (/api/memories?type=&persona=) ─────────

TYPE_FILTERS = ("short-term", "manual", "diary", "semantic", "core")


def list_memories(mem, type_: str = "", persona: str = "", limit: int = 200, offset: int = 0,
                  sort: str = "recent") -> dict:
    """Memory rows filtered by type and/or sister, same row shape as API.list_all plus "persona".
    persona: lumi | lux | all (both sisters); empty means Lumi's, as the page always showed.
    Raises ValueError for an unknown type or persona."""
    from modules import memory as M
    type_ = (type_ or "").strip().lower()
    persona = (persona or "").strip().lower() or "lumi"
    if type_ and type_ not in TYPE_FILTERS:
        raise ValueError(f"type must be one of {', '.join(TYPE_FILTERS)}.")
    if persona != "all" and persona not in M.PERSONAS:
        raise ValueError("persona must be lumi, lux or all.")
    rows = []
    for pid in (M.PERSONAS if persona == "all" else (persona,)):
        for r in mem.episodic_since(pid, None, types=(type_,) if type_ else ()):
            row = mem.API._row_from_parts(r["id"], r["text"], r["meta"])
            row.update(persona=pid, persona_name=_display(pid))
            rows.append(row)
    if sort == "oldest":
        rows.sort(key=lambda r: r["timestamp"] or "")
    elif sort == "importance":
        rows.sort(key=lambda r: -(float(r["importance"] or 0.0)))
    else:
        rows.sort(key=lambda r: r["timestamp"] or "", reverse=True)
    return {"total": len(rows), "memories": rows[offset:offset + limit], "filtered": True}


# ── !consolidate and the command line ────────────────────────────────

_command_thread: Optional[threading.Thread] = None
HELP = "!consolidate runs the sleep cycle now \u00b7 !consolidate dry shows what it would do \u00b7 add lumi or lux for one sister"


def command(arg: str, signals) -> str:
    """!consolidate [dry] [lumi|lux]: starts a run in a worker thread; the card shows progress."""
    from modules import memory as M
    if not enabled():
        return "Memory consolidation is off (LUMI_MEMORY_CONSOLIDATION=0)."
    words = [w.lower() for w in arg.split()]
    dry = any(w in ("dry", "dry-run", "--dry-run", "preview") for w in words)
    personas = [w for w in words if w in M.PERSONAS] or None
    rest = [w for w in words if w not in M.PERSONAS and w not in ("dry", "dry-run", "--dry-run", "preview")]
    if rest:
        return HELP
    mem = getattr(signals, "memory_module", None)
    if mem is None:
        return "The memory module is not loaded."

    def work():
        try:
            run_all(dry, mem=mem, signals=signals, personas=personas)
        except Exception as e:
            _log_error("command", str(e), signals)
    global _command_thread
    _command_thread = threading.Thread(target=work, name="lumi-consolidation-cmd", daemon=True)
    _command_thread.start()
    return ("Started a dry run of the sleep cycle. Nothing will change; the card shows what it would do."
            if dry else "Started the sleep cycle. The card shows how it goes.")


def main(argv=None) -> int:
    import argparse
    import types
    ap = argparse.ArgumentParser(prog="python -m modules.memory_consolidation",
                                 description="Run the memory sleep cycle (stop Lumi first, or use !consolidate).")
    ap.add_argument("--dry-run", action="store_true", help="report what would change; write nothing")
    ap.add_argument("--persona", choices=list(DEFAULT_PERSONAS))
    args = ap.parse_args(argv)
    if not enabled():
        print("Memory consolidation is off (LUMI_MEMORY_CONSOLIDATION=0).")
        return 1
    from modules import memory as M
    mem = M.Memory(types.SimpleNamespace(history=[], terminate=False), enabled=False)
    results = run_all(args.dry_run, mem=mem, personas=[args.persona] if args.persona else None)
    failed = False
    for r in results:
        print(f"\n== {_display(r['persona'])}: {r['status']}{' (dry run)' if r['dry_run'] else ''} ==")
        if r["status"] == "failed":
            failed = True
            print(f"  error: {r['error']}")
            continue
        if r["diary"]:
            print(f"  diary: {r['diary']}")
        for f in r["kept"]:
            print(f"  keep   ({f['confidence']}) {f['text']}")
        for f in r["queued"]:
            print(f"  shared ({f['confidence']}) {f['text']}  -> would wait for your OK")
        for d in r["decisions"]:
            if d["decision"] != "keep":
                print(f"  drop   {d['text']}  [{d['reason']}]")
        for p in r["pruned"]:
            print(f"  prune  {p['id'][:8]} ({p['why']}, strength {p['strength']}) {p['text']}")
    return 1 if failed else 0


if __name__ == "__main__":
    raise SystemExit(main())
