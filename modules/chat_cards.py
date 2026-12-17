"""Stateful chat cards (v1.2 Milestone 2).

Tool calls and background work show in the web chat as purpose-built cards instead of log
lines: an approval card (Approve / Deny / Always allow), a task-progress card for an agent
run, a timer card, and an image card for a screen look. A card is

    {card_id, tool, kind, state, title, body, actions[], data{}, anchor, created_at, updated_at}

kind:   approval | task | timer | image | coop (co-op Minecraft, modules/coop.py)
        | browser (live view of her browser, modules/live_browser.py; states running | ended)
        | consolidation (the nightly sleep cycle, modules/memory_consolidation.py)
state:  pending | approved | denied | expired          (approval)
        running | done | failed                         (task)
        running | done | cancelled                      (timer)
        running | done | failed                         (consolidation)
        done                                            (image)
anchor: the archive_id of the newest chat message when the card was made, so the chat draws
        it after that message; cards with the same anchor and tool share one bubble.

Cards are not chat history: the model never sees them and the history shapes don't change.
They live in data/tasks/chat_cards.json (the last MAX_CARDS, atomic writes), so they survive
a page reload and a restart; an approval still pending when Lumi starts is shown as expired
(its request died with the old process). Screenshot thumbnails stay in memory only.

Every card action goes to the same backend as before: an approval card answers through
hitl_server.resolve_threadsafe (like the Activity feed and Pipeline page), a timer card's
Cancel through quick_timer. LUMI_CHAT_CARDS=0 turns cards off.
"""
import base64
import io
import json
import os
import threading
import time
import uuid
from collections import OrderedDict
from typing import Callable, Dict, List, Optional

from constants import DATA_ROOT

MAX_CARDS = 200
MAX_IMAGES = 20
KINDS = ("approval", "task", "timer", "image", "coop", "browser", "consolidation")
_lock = threading.RLock()
_cards: "OrderedDict[str, dict]" = OrderedDict()
_images: "OrderedDict[str, bytes]" = OrderedDict()
_listeners: List[Callable[[dict], None]] = []
_anchor_fn: Optional[Callable[[], Optional[int]]] = None
_loaded = False
_path_override: Optional[str] = None


def enabled() -> bool:
    return os.environ.get("LUMI_CHAT_CARDS", "1").strip().lower() not in ("0", "false", "off", "no")


def store_path() -> str:
    return _path_override or os.path.join(DATA_ROOT, "tasks", "chat_cards.json")


# ── store ────────────────────────────────────────────────────────────

def _load() -> None:
    global _loaded
    if _loaded:
        return
    _loaded = True
    try:
        with open(store_path(), encoding="utf-8") as f:
            rows = json.load(f)
    except (OSError, ValueError):
        return
    for c in rows if isinstance(rows, list) else []:
        if not isinstance(c, dict) or not c.get("card_id") or c.get("kind") not in KINDS:
            continue
        if c["kind"] == "approval" and c.get("state") == "pending":
            c.update(state="expired", actions=[], updated_at=time.time(),
                     note="Lumi restarted before this was answered.")
        if c["kind"] in ("task", "timer", "consolidation") and c.get("state") == "running":
            c.update(state="failed" if c["kind"] != "timer" else "cancelled", updated_at=time.time(),
                     note="Lumi restarted while this was running.")
        if c["kind"] == "browser" and c.get("state") == "running":
            c.update(state="ended", actions=[], updated_at=time.time(),
                     note="Lumi restarted; the live view ended.")
        _cards[c["card_id"]] = c


def _save() -> None:
    path = store_path()
    try:
        os.makedirs(os.path.dirname(path), exist_ok=True)
        tmp = f"{path}.{os.getpid()}.tmp"
        with open(tmp, "w", encoding="utf-8") as f:
            json.dump(list(_cards.values()), f, ensure_ascii=False)
        os.replace(tmp, path)
    except OSError as e:
        print(f"[cards] not saved: {e}")


def _anchor() -> Optional[int]:
    try:
        return _anchor_fn() if _anchor_fn else None
    except Exception:
        return None


def upsert(card_id: str, kind: str, tool: str = "", **fields) -> Optional[dict]:
    """Create or update a card and tell the chats. None when cards are off."""
    if not enabled() or kind not in KINDS:
        return None
    now = time.time()
    with _lock:
        _load()
        card = _cards.get(card_id)
        before = json.dumps({k: v for k, v in card.items() if k != "updated_at"}, sort_keys=True) if card else None
        if card is None:
            card = {"card_id": card_id, "kind": kind, "tool": tool or kind, "state": "", "title": "",
                    "body": "", "actions": [], "data": {}, "anchor": _anchor(), "created_at": now}
            _cards[card_id] = card
        data = fields.pop("data", None)
        card.update({k: v for k, v in fields.items() if v is not None})
        if data:
            card["data"] = {**card.get("data", {}), **data}
        if before is not None and json.dumps({k: v for k, v in card.items() if k != "updated_at"},
                                             sort_keys=True) == before:
            return json.loads(json.dumps(card))           # nothing changed: no write, no push
        card["updated_at"] = now
        _cards.move_to_end(card_id)
        while len(_cards) > MAX_CARDS:
            old_id, _old = _cards.popitem(last=False)
            _images.pop(old_id, None)
        _save()
        out = json.loads(json.dumps(card))
    _emit(out)
    return out


def get(card_id: str) -> Optional[dict]:
    with _lock:
        _load()
        c = _cards.get(card_id)
        return json.loads(json.dumps(c)) if c else None


def recent(limit: int = 100) -> List[dict]:
    with _lock:
        _load()
        rows = list(_cards.values())[-max(1, min(int(limit), MAX_CARDS)):]
        return json.loads(json.dumps(rows))


def image(card_id: str) -> Optional[bytes]:
    with _lock:
        return _images.get(card_id)


def register(fn: Callable[[dict], None]) -> None:
    """fn(card) on every create or change (socketIO pushes chat_card)."""
    _listeners.append(fn)


def set_anchor(fn: Callable[[], Optional[int]]) -> None:
    global _anchor_fn
    _anchor_fn = fn


def _emit(card: dict) -> None:
    for fn in list(_listeners):
        try:
            fn(card)
        except Exception:
            pass


# ── approvals (modules/hitl_server.py observer) ──────────────────────

_TITLES = {"share_memory": "Share a memory?"}


def on_approval(payload: dict) -> None:
    """hitl_server observer: approval_request -> pending card; resolved / expired -> its end state."""
    kind = payload.get("type")
    rid = str(payload.get("id") or "")
    if kind == "approval_request" and rid:
        tool = str(payload.get("tool") or "")
        actions = ["approve"] + (["always"] if payload.get("can_always") else []) + ["deny"]
        upsert(f"appr-{rid}", "approval", tool, state="pending", actions=actions,
               title=_TITLES.get(tool, f"Allow {tool}?"), body=str(payload.get("preview") or "")[:1500],
               data={"request_id": rid, "agent": payload.get("agent", "")})
    elif kind in ("approval_resolved", "approval_expired"):
        if not rid or rid == "None":
            return                                   # "always allowed": no card was shown
        card = get(f"appr-{rid}")
        if card is None:
            return
        if kind == "approval_expired":
            state = "expired"
        else:
            state = "approved" if payload.get("decision") == "approve" else "denied"
        upsert(card["card_id"], "approval", card["tool"], state=state, actions=[])


# ── agent runs and timers (modules/activity_feed.py listener) ────────

_run = {"card": None}


def on_activity(snap: dict) -> None:
    """activity_feed listener: the harness run as a task card, quick timers as timer cards."""
    cur = (snap or {}).get("current") or None
    res = (snap or {}).get("result") or None
    with _lock:
        cid = _run["card"]
    if cur and cur.get("goal") is not None:
        if cid is None:
            cid = f"task-{int(float(cur.get('since') or time.time()) * 1000)}"
            with _lock:
                _run["card"] = cid
        tool = cur.get("tool") or ""
        upsert(cid, "task", "agent", state="running", title=str(cur.get("goal") or "Agent task"),
               body=str(cur.get("task") or ""),
               data={"step": int(cur.get("step") or 0), "tool": tool,
                     "tool_since": cur.get("tool_since") if tool else None,
                     "since": cur.get("since"), "last_tool": cur.get("last_tool")})
    elif cid is not None and res:
        with _lock:
            _run["card"] = None
        upsert(cid, "task", "agent", state="done" if res.get("ok") else "failed",
               body=str(res.get("text") or ""), data={"step": res.get("steps"), "tool": "",
                                                      "duration_s": res.get("duration_s"),
                                                      "reason": res.get("reason")})
    _sync_timers((snap or {}).get("timers"))


def _sync_timers(timers) -> None:
    if timers is None:
        return
    live = {f"timer-{t.get('id')}": t for t in timers if isinstance(t, dict)}
    for cid, t in live.items():
        card = get(cid)
        if card is None or card.get("state") != "running" or card.get("data", {}).get("ends_at") != t.get("ends_at"):
            upsert(cid, "timer", "set_timer", state="running", title=str(t.get("label") or "Timer"),
                   actions=["cancel"],
                   data={"timer_id": t.get("id"), "ends_at": t.get("ends_at"), "seconds": t.get("seconds")})
    with _lock:
        running = [c["card_id"] for c in _cards.values() if c["kind"] == "timer" and c.get("state") == "running"]
    for cid in running:
        if cid not in live:
            card = get(cid) or {}
            ends = (card.get("data") or {}).get("ends_at") or 0
            state = "done" if ends and time.time() >= float(ends) - 1 else "cancelled"
            upsert(cid, "timer", "set_timer", state=state, actions=[])


# ── screen looks ─────────────────────────────────────────────────────

def image_card(jpeg: bytes, caption: str, tool: str = "capture_screen_context", max_w: int = 640) -> Optional[dict]:
    """A screen look as an image card: a thumbnail (kept in memory only) and what she saw."""
    if not enabled():
        return None
    cid = f"img-{uuid.uuid4().hex[:12]}"
    thumb = _thumbnail(jpeg, max_w)
    if thumb:
        with _lock:
            _images[cid] = thumb
            while len(_images) > MAX_IMAGES:
                _images.popitem(last=False)
    return upsert(cid, "image", tool, state="done", title="What I saw on your screen",
                  body=str(caption or "")[:1500], data={"has_image": bool(thumb)})


def _thumbnail(jpeg: bytes, max_w: int) -> Optional[bytes]:
    if not jpeg:
        return None
    try:
        from PIL import Image
        img = Image.open(io.BytesIO(jpeg))
        img.thumbnail((max_w, max_w * 2))
        out = io.BytesIO()
        img.convert("RGB").save(out, "JPEG", quality=70)
        return out.getvalue()
    except Exception:
        return jpeg if len(jpeg) <= 400_000 else None


# ── actions from a card (socketIO "card_action") ─────────────────────

def act(card_id: str, action: str) -> dict:
    """Run a card's button through the existing backend. Returns {"ok", "error"?}."""
    card = get(str(card_id or ""))
    if card is None:
        return {"ok": False, "error": "That card is gone."}
    if action not in card.get("actions", []):
        return {"ok": False, "error": "That button isn't available any more."}
    if card["kind"] == "approval":
        from modules import hitl_server
        decision = {"approve": "approve", "deny": "decline", "always": "always"}[action]
        rid = card["data"].get("request_id")
        if not any(p.get("id") == rid for p in hitl_server.pending_payloads()):
            upsert(card_id, "approval", card["tool"], state="expired", actions=[])
            return {"ok": False, "error": "This request already ended."}
        hitl_server.resolve_threadsafe(rid, decision)
        return {"ok": True}
    if card["kind"] == "timer" and action == "cancel":
        from modules import quick_timer
        t = quick_timer.shared().cancel(str(card["data"].get("timer_id", "")))
        upsert(card_id, "timer", card["tool"], state="cancelled", actions=[])
        try:
            quick_timer._changed()
        except Exception:
            pass
        return {"ok": True} if t else {"ok": False, "error": "That timer already ended."}
    if card["kind"] == "coop" and action in ("stop", "skip"):
        from modules import coop
        c = coop.shared()
        msg = c.turn_off() if action == "stop" else c.skip()
        return {"ok": True, "message": msg}
    if card["kind"] == "browser":
        from modules import live_browser
        return live_browser.act(card, action)
    return {"ok": False, "error": "Unknown action."}


def install(signals=None) -> None:
    """Wire the sources: approvals, the activity feed (agent runs, timers)."""
    if not enabled():
        return
    from modules import activity_feed, hitl_server
    hitl_server.add_observer(on_approval)
    activity_feed.register(on_activity)
    if signals is not None and _anchor_fn is None:
        def newest():
            hist = getattr(signals, "history", None) or []
            for m in reversed(list(hist)):
                if isinstance(m, dict) and m.get("archive_id"):
                    return m["archive_id"]
            return None
        set_anchor(newest)


def reset_for_tests(path: Optional[str] = None) -> None:
    global _loaded, _path_override, _anchor_fn
    with _lock:
        _cards.clear()
        _images.clear()
        _listeners.clear()
        _run["card"] = None
        _loaded = False
        _anchor_fn = None
        _path_override = path


def encode_image(card_id: str) -> Optional[str]:
    data = image(card_id)
    return base64.b64encode(data).decode("ascii") if data else None
