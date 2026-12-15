"""Per-persona inner state and theory of mind (Milestone 4). Pure stdlib, no model calls.

One versioned JSON file per persona: ``data/tasks/persona_state/<id>.json``.

    {schema_version, persona, goals[], mood, last_topic, updated,
     tom: {<partner id>: {trust, annoyance, jealousy, expected_reaction, intent, updated}}}

The ``tom`` table says how she reads each partner: trust / annoyance / jealousy are floats
in 0..1, ``intent`` is derived ("provoke" | "comfort" | "ignore").  Callers (duo.py,
room_manager.py) use ``nudge_from_line`` after each line, ``turn_bias`` when picking the next
turn type/target and ``prompt_line`` to tell the model how she feels.

Until a persona's file exists, ``load`` falls back to legacy data (Lux: shadow_state.json,
temporal_buffer.json) best-effort; it never raises.
"""
from __future__ import annotations

import copy
import json
import os
import re
import shutil
import threading
from datetime import datetime, timezone
from typing import Any, Dict, List, Optional

from modules import persona_registry

SCHEMA_VERSION = 1

_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
# Overridable for tests.
STATE_DIR = os.path.join(_ROOT, "data", "tasks", "persona_state")
SHADOW_STATE_PATH = os.path.join(_ROOT, "data", "tasks", "shadow_state.json")
TEMPORAL_PATH = os.path.join(_ROOT, "data", "tasks", "temporal_buffer.json")

DEFAULT_TRUST, DEFAULT_ANNOYANCE, DEFAULT_JEALOUSY = 0.6, 0.2, 0.2
INTENTS = ("provoke", "comfort", "ignore")
_FIELDS = ("trust", "annoyance", "jealousy")

_LOCK = threading.RLock()


def _now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def _clamp(v: Any, default: float = 0.0) -> float:
    try:
        f = float(v)
    except (TypeError, ValueError):
        return default
    if f != f:  # NaN
        return default
    return max(0.0, min(1.0, f))


def path_for(pid: str) -> str:
    return os.path.join(STATE_DIR, f"{persona_registry.require(pid).id}.json")


def partners_of(pid: str) -> List[str]:
    """Persona ids other than ``pid``."""
    return [p for p in persona_registry.ids() if p != pid]


def intent_for(state: dict, partner: str) -> str:
    """annoyance > 0.6 -> provoke; trust > 0.7 and annoyance < 0.3 -> comfort; else ignore."""
    row = (state.get("tom") or {}).get(partner) or {}
    ann = _clamp(row.get("annoyance"), DEFAULT_ANNOYANCE)
    trust = _clamp(row.get("trust"), DEFAULT_TRUST)
    if ann > 0.6:
        return "provoke"
    if trust > 0.7 and ann < 0.3:
        return "comfort"
    return "ignore"


def _default_row() -> dict:
    return {"trust": DEFAULT_TRUST, "annoyance": DEFAULT_ANNOYANCE, "jealousy": DEFAULT_JEALOUSY,
            "expected_reaction": "", "intent": "ignore", "updated": ""}


def default_state(pid: str) -> dict:
    """A fresh state for ``pid`` (no file read)."""
    pid = persona_registry.require(pid).id
    return {"schema_version": SCHEMA_VERSION, "persona": pid, "goals": [], "mood": "",
            "last_topic": "", "updated": "",
            "tom": {p: _default_row() for p in partners_of(pid)}}


def _normalize(pid: str, raw: Any) -> dict:
    """Merge a loaded dict onto the defaults: missing fields filled, values coerced/clamped."""
    st = default_state(pid)
    if not isinstance(raw, dict):
        return st
    if isinstance(raw.get("goals"), list):
        st["goals"] = [str(g) for g in raw["goals"]]
    for k in ("mood", "last_topic", "updated"):
        if isinstance(raw.get(k), str):
            st[k] = raw[k]
    if isinstance(raw.get("legacy"), dict):
        st["legacy"] = raw["legacy"]
    tom = raw.get("tom")
    if isinstance(tom, dict):
        for partner, row in tom.items():
            if not isinstance(row, dict):
                continue
            base = st["tom"].get(partner) or _default_row()
            for f, d in (("trust", DEFAULT_TRUST), ("annoyance", DEFAULT_ANNOYANCE),
                         ("jealousy", DEFAULT_JEALOUSY)):
                base[f] = _clamp(row.get(f, base[f]), d)
            if isinstance(row.get("expected_reaction"), str):
                base["expected_reaction"] = row["expected_reaction"]
            if isinstance(row.get("updated"), str):
                base["updated"] = row["updated"]
            st["tom"][partner] = base
    for partner in st["tom"]:
        st["tom"][partner]["intent"] = intent_for(st, partner)
    return st


def _read_json(path: str) -> Any:
    try:
        with open(path, "r", encoding="utf-8") as fh:
            return json.load(fh)
    except Exception:
        return None


def _legacy(pid: str) -> dict:
    """Best-effort fields from pre-M4 files: {mood, last_topic, legacy}. Never raises."""
    out: Dict[str, Any] = {}
    if pid != "lux":
        return out
    try:
        shadow = _read_json(SHADOW_STATE_PATH)
        if isinstance(shadow, dict):
            # voice/active etc. stay where they are; only noted here.
            out["legacy"] = {"source": "shadow_state.json", "keys": sorted(str(k) for k in shadow)}
        buf = _read_json(TEMPORAL_PATH)
        if isinstance(buf, list) and buf and isinstance(buf[-1], dict):
            last = buf[-1]
            her = last.get("her")
            if isinstance(her, str) and her.strip():
                out["mood"] = her.strip()[:80]
            gist = last.get("gist")
            if isinstance(gist, str) and gist.strip():
                out["last_topic"] = gist.strip()[:200]
            out.setdefault("legacy", {"source": "temporal_buffer.json"})
            out["legacy"]["temporal"] = True
    except Exception:
        pass
    return out


def load(pid: str) -> dict:
    """The persona's state: file if present, else defaults plus legacy data. Never raises
    (except for an unknown persona id)."""
    pid = persona_registry.require(pid).id
    with _LOCK:
        path = path_for(pid)
        if os.path.exists(path):
            return _normalize(pid, _read_json(path))
        st = default_state(pid)
        leg = _legacy(pid)
        for k in ("mood", "last_topic", "legacy"):
            if k in leg:
                st[k] = leg[k]
        return st


def save(pid: str, state: dict) -> str:
    """Atomically write the state (temp file + os.replace under a lock), first copying any
    previous file to ``<id>.json.bak``. Returns the path."""
    pid = persona_registry.require(pid).id
    st = _normalize(pid, state)
    if isinstance(state, dict) and isinstance(state.get("legacy"), dict):
        st["legacy"] = state["legacy"]
    st["updated"] = _now()
    path = path_for(pid)
    with _LOCK:
        os.makedirs(os.path.dirname(path), exist_ok=True)
        if os.path.exists(path):
            try:
                shutil.copy2(path, path + ".bak")
            except OSError:
                pass
        tmp = f"{path}.{os.getpid()}.{threading.get_ident()}.tmp"
        try:
            with open(tmp, "w", encoding="utf-8") as fh:
                json.dump(st, fh, indent=2, ensure_ascii=False)
                fh.flush()
                os.fsync(fh.fileno())
            os.replace(tmp, path)
        finally:
            if os.path.exists(tmp):
                try:
                    os.remove(tmp)
                except OSError:
                    pass
    return path


def update_tom(pid: str, partner: str, **deltas) -> dict:
    """Add ``trust``/``annoyance``/``jealousy`` deltas (clamped 0..1) to her row for
    ``partner``, optionally set ``expected_reaction``, recompute intent, stamp the time and
    save. Returns the updated row."""
    pid = persona_registry.require(pid).id
    partner = persona_registry.require(partner).id
    if partner == pid:
        raise ValueError("a persona has no theory-of-mind row for herself.")
    with _LOCK:
        st = load(pid)
        row = st["tom"].setdefault(partner, _default_row())
        for f in _FIELDS:
            if f in deltas and deltas[f] is not None:
                try:
                    row[f] = _clamp(row[f] + float(deltas[f]))
                except (TypeError, ValueError):
                    pass
        if isinstance(deltas.get("expected_reaction"), str):
            row["expected_reaction"] = deltas["expected_reaction"][:200]
        row["intent"] = intent_for(st, partner)
        row["updated"] = _now()
        save(pid, st)
        return copy.deepcopy(row)


_INSULT = re.compile(
    r"\b(stupid|idiot|dumb|shut up|annoying|pathetic|useless|loser|boring|cringe|ugly|"
    r"hate you|moron|trash|garbage|whatever|pipe down|get lost|embarrassing|obnoxious|"
    r"wrong again|nobody asked|no one asked|jealous|clown)\b", re.I)
_PRAISE = re.compile(
    r"\b(love|great|amazing|awesome|good job|well done|thanks|thank you|proud|sweet|"
    r"nice|brilliant|best|adorable|wonderful|cute|sorry|it's ok|it's okay|"
    r"you got this|here for you|are you ok|are you okay|hang in there|cool)\b", re.I)


def nudge_from_line(pid: str, partner: str, line_text: str, targeted_at: str,
                    speaker: str = "partner") -> dict:
    """Deterministic keyword heuristic, no model call. ``line_text`` was said by ``speaker``
    ("partner" by default, or "user"); ``targeted_at`` is who it was aimed at (a persona id,
    a display name, or "user").
      - partner insults/snipes AT her: annoyance +0.15, trust -0.10
      - partner praises/comforts her: trust +0.08, annoyance -0.05
      - the user praises the partner (by name, not aimed at her): jealousy +0.12
      - the user praises her: jealousy -0.03
    Saves and returns the updated row (unchanged row if nothing matched)."""
    pid = persona_registry.require(pid).id
    partner_e = persona_registry.require(partner)
    text = line_text or ""
    target = (targeted_at or "").strip().lower()
    aimed_at_her = target in (pid, persona_registry.require(pid).display.lower())
    insult, praise = bool(_INSULT.search(text)), bool(_PRAISE.search(text))
    deltas: Dict[str, float] = {}
    if (speaker or "partner").lower() == "user":
        names_partner = bool(re.search(r"\b" + re.escape(partner_e.display.lower()) + r"\b",
                                       persona_registry.normalize_names(text).lower()))
        if praise and not insult and names_partner and not aimed_at_her:
            deltas["jealousy"] = 0.12
        elif praise and not insult and aimed_at_her:
            deltas["jealousy"] = -0.03
    elif aimed_at_her:
        if insult:
            deltas.update(annoyance=0.15, trust=-0.10)
        elif praise:
            deltas.update(trust=0.08, annoyance=-0.05)
    if not deltas:
        return load(pid)["tom"].get(partner_e.id) or _default_row()
    return update_tom(pid, partner_e.id, **deltas)


_TYPE_WEIGHTS = {
    "provoke": {"snipe": 3.0, "backchannel": 0.5, "monologue": 0.7, "reply": 1.0},
    "comfort": {"snipe": 0.3, "backchannel": 1.2, "monologue": 0.8, "reply": 2.5},
    "ignore": {"snipe": 0.8, "backchannel": 1.0, "monologue": 1.0, "reply": 1.2},
}
_TARGET_WEIGHTS = {  # (partner, user)
    "provoke": (3.0, 1.0), "comfort": (2.5, 1.0), "ignore": (1.0, 2.5),
}


def turn_bias(pid: str, partner: str) -> dict:
    """Weights for her next line, from her intent toward ``partner``:
    {"turn_type_weights": {snipe, backchannel, monologue, reply},
     "target_weights": {"User": w, "<Partner display>": w}}.
    provoke favours snipes at the partner, comfort favours replies to the partner, ignore
    favours the user. Multiply onto the room's own odds; all weights are positive."""
    pid = persona_registry.require(pid).id
    partner_e = persona_registry.require(partner)
    st = load(pid)
    intent = intent_for(st, partner_e.id)
    pw, uw = _TARGET_WEIGHTS[intent]
    return {"turn_type_weights": dict(_TYPE_WEIGHTS[intent]),
            "target_weights": {"User": uw, partner_e.display: pw}}


def prompt_line(pid: str, partner: str) -> str:
    """One short note for her prompt, e.g.
    "[How you feel about Lux: annoyed (0.7), trust 0.4; you mean to provoke her]"."""
    pid = persona_registry.require(pid).id
    partner_e = persona_registry.require(partner)
    st = load(pid)
    row = st["tom"].get(partner_e.id) or _default_row()
    ann, jea, tr = row["annoyance"], row["jealousy"], row["trust"]
    if ann > 0.6 and ann >= jea:
        feel = f"annoyed ({ann:.1f})"
    elif jea > 0.6:
        feel = f"jealous ({jea:.1f})"
    elif tr > 0.7:
        feel = f"fond ({tr:.1f})"
    else:
        feel = "neutral"
    intent = intent_for(st, partner_e.id)
    tail = {"provoke": "you mean to provoke her", "comfort": "you mean to comfort her",
            "ignore": "you're not minding her"}[intent]
    return f"[How you feel about {partner_e.display}: {feel}, trust {tr:.1f}; {tail}]"


# ---- migration ------------------------------------------------------------------------

def migrate(dry_run: bool = True) -> dict:
    """For every registry persona: {pid: {"action": "create"|"update"|"unchanged", "path",
    "changes": [...], "legacy": {...}}}. With ``dry_run`` (default) nothing is written;
    otherwise state files are written (previous ones backed up to ``.bak``)."""
    report: Dict[str, dict] = {}
    for pid in persona_registry.ids():
        path = path_for(pid)
        exists = os.path.exists(path)
        target = load(pid)
        changes: List[str] = []
        if not exists:
            action = "create"
            for k in ("mood", "last_topic"):
                if target.get(k):
                    changes.append(f"{k} <- legacy: {target[k]!r}")
            if "legacy" in target:
                changes.append("legacy noted")
        else:
            raw = _read_json(path)
            raw_ver = raw.get("schema_version") if isinstance(raw, dict) else None
            if raw_ver != SCHEMA_VERSION:
                action = "update"
                changes.append(f"schema_version {raw_ver!r} -> {SCHEMA_VERSION}")
            else:
                missing = [p for p in partners_of(pid) if p not in ((raw or {}).get("tom") or {})]
                if missing:
                    action = "update"
                    changes.append("tom rows added: " + ", ".join(missing))
                else:
                    action = "unchanged"
        report[pid] = {"action": action, "path": path, "changes": changes,
                       "legacy": target.get("legacy", {})}
        if not dry_run and action != "unchanged":
            save(pid, target)
    return report


def rollback(pid: str) -> bool:
    """Restore ``<id>.json`` from ``<id>.json.bak``. False when there is no backup."""
    path = path_for(pid)
    bak = path + ".bak"
    with _LOCK:
        if not os.path.exists(bak):
            return False
        tmp = path + ".rb.tmp"
        shutil.copy2(bak, tmp)
        os.replace(tmp, path)
        return True
