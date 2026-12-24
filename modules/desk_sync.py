"""
Claude and Codex conversations, live in Lumi: one session service behind the Claude and Codex tabs.

A conversation is known by its provider and its own ID ("codex:<thread>", "claude:<session>"), never by
which one happens to be active. It has one ordered history, and one writer at a time:

  * Lumi runs it: a persistent client (modules/desk_providers.py) streams the reply, and lets go of the
    conversation a few seconds after the turn, so the desktop app can open it.
  * The desktop app runs it. Codex: your message joins that thread's own queue (the app-server's
    `thread/queue/add`), and the ChatGPT app answers it with its own permissions. Claude has no such
    door, so Lumi only watches, and says so.
  * Nobody runs it: "Continue here" (claim) is your OK for Lumi to resume the same ID.

Ownership is asked at every send: Codex refuses a second writer itself; for Claude it is the documented
`claude agents --json` list. Lumi never clears a lock, forks a conversation or edits a transcript.

Each open tab has one event stream: a snapshot with a cursor, then ordered changes. A reconnect replays
what it missed, or gets a new snapshot. A message carries an ID made in the browser; the provider stores
that ID with it, so after a lost answer Lumi looks for it in the history before offering a retry.

Everything here is for this PC only (login, same origin, CSRF; not in the remote allowlist). Message text
is never written to Lumi's files or logs: data/tasks/desk_sync.json holds IDs, states and your choices.
"""

from __future__ import annotations

import asyncio
import json
import os
import re
import threading
import time
import uuid
from collections import OrderedDict, deque
from contextlib import contextmanager
from typing import Any, Dict, List, Optional

from constants import WORKSPACE_ROOT

STATE = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "data", "tasks", "desk_sync.json")
MAX_TEXT = 8000
MAX_ITEMS = 300
MAX_SENDS = 200
RING = 1500                      # changes kept for a reconnect
QUEUE = 600                      # changes waiting for one slow tab before it gets a snapshot instead
TICK_S = 0.25
IDLE_RELEASE_S = 20              # Lumi lets go of a conversation this long after its turn
HEARTBEAT_S = 15
KEY = re.compile(r"(claude|codex):([0-9a-fA-F-]{8,64})")
CID = re.compile(r"[0-9a-fA-F-]{36}")
OPEN_STATES = ("sending", "queued", "waiting")      # not known to have arrived yet

_SECRET = re.compile(r"(sk-[A-Za-z0-9_-]{16,}|gh[pousr]_[A-Za-z0-9]{20,}|xox[abprs]-[A-Za-z0-9-]{10,}|AKIA[0-9A-Z]{16}"
                     r"|eyJ[A-Za-z0-9_-]{15,}\.[A-Za-z0-9_-]{10,}\.[A-Za-z0-9_-]{10,}"
                     r"|https://claude\.ai/(?:code|remote)[^\s)\"']*[?&#](?:token|code|key)=[^\s)\"']+)"
                     r"|((?i:bearer)\s+)[A-Za-z0-9._~+/-]{20,}")


class SyncError(RuntimeError):
    """`code` tells the page what to offer: claim, desktop, busy, project, signin, failed."""

    def __init__(self, text: str, code: str = "failed"):
        super().__init__(text)
        self.code = code


def enabled() -> bool:
    return os.environ.get("LUMI_DESK_SYNC", "1").strip() != "0"


def safe_text(text: Any, limit: int = 40_000) -> str:
    s = _SECRET.sub(lambda m: (m.group(2) or "") + "[hidden]", str(text or ""))
    return s if len(s) <= limit else s[:limit] + "\n[cut here: open it in the app for the rest]"


def same_folder(a: str, b: str) -> bool:
    try:
        return bool(a) and bool(b) and os.path.normcase(os.path.abspath(a)) == os.path.normcase(os.path.abspath(b))
    except (TypeError, ValueError):
        return False


# ── saved choices and delivery records (never message text) ───────────────────

class Store:
    def __init__(self, path: str = ""):
        self.path, self.lock = path or STATE, threading.RLock()
        try:
            with open(self.path, "r", encoding="utf-8") as f:
                d = json.load(f)
        except (OSError, ValueError):
            d = {}
        d = d if isinstance(d, dict) else {}
        self.projects: List[str] = [str(p) for p in d.get("projects") or [] if p]
        self.claimed: Dict[str, float] = dict(d.get("claimed") or {})
        self.pinned: List[str] = list(d.get("pinned") or [])
        self.sends: "OrderedDict[str, Dict[str, Any]]" = OrderedDict(d.get("sends") or {})
        for s in self.sends.values():                       # Lumi stopped before she knew: look before retrying
            if s.get("state") in OPEN_STATES:
                s["state"] = "unsure"

    def save(self) -> None:
        with self.lock:
            while len(self.sends) > MAX_SENDS:
                self.sends.popitem(last=False)
            while len(self.claimed) > MAX_SENDS:
                self.claimed.pop(min(self.claimed, key=self.claimed.get))
            data = {"projects": self.projects, "claimed": self.claimed, "pinned": self.pinned, "sends": self.sends}
            os.makedirs(os.path.dirname(self.path), exist_ok=True)
            tmp = self.path + ".tmp"
            with open(tmp, "w", encoding="utf-8") as f:
                json.dump(data, f)
            os.replace(tmp, self.path)


# ── one browser tab ───────────────────────────────────────────────────────────

class Subscriber:
    def __init__(self, loop):
        self.loop, self.queue, self.gap = loop, asyncio.Queue(maxsize=QUEUE), False

    def push(self, ev) -> None:
        try:
            self.loop.call_soon_threadsafe(self._put, ev)
        except RuntimeError:
            pass                                            # that loop is gone

    def _put(self, ev) -> None:
        if self.gap:
            return
        try:
            self.queue.put_nowait(ev)
        except asyncio.QueueFull:                           # too slow: drop the backlog, send a snapshot
            self.gap = True
            while not self.queue.empty():
                self.queue.get_nowait()
            self.queue.put_nowait(None)


# ── reading a transcript as it grows ──────────────────────────────────────────

class Tail:
    """New complete lines of a JSONL file. Starts near the end of a big one; a file that shrank or was
    replaced is read again from its start (`reset`)."""
    FIRST = 6 * 1024 * 1024
    CHUNK = 4 * 1024 * 1024
    MAX_LINE = 32 * 1024 * 1024

    def __init__(self, path: str):
        self.path, self.pos, self.part, self.id, self.skip = path, 0, b"", None, False
        self.cut = False                                    # earlier messages were left out

    def _start(self, st) -> None:
        self.id, self.part = (st.st_dev, st.st_ino), b""
        self.pos = max(0, st.st_size - self.FIRST)
        self.skip = self.cut = self.pos > 0

    def poll(self):
        """(reset, [row, ...])"""
        try:
            st = os.stat(self.path)
        except OSError:
            return False, []
        reset = self.id is not None and (self.id != (st.st_dev, st.st_ino) or st.st_size < self.pos)
        if self.id is None or reset:
            self._start(st)
        rows: List[dict] = []
        while self.pos < st.st_size:
            try:
                with open(self.path, "rb") as f:
                    f.seek(self.pos)
                    data = f.read(self.CHUNK)
            except OSError:
                break
            if not data:
                break
            self.pos += len(data)
            data = self.part + data
            cut = data.rfind(b"\n") + 1
            self.part, lines = data[cut:], data[:cut].splitlines()
            if self.skip and cut:
                lines, self.skip = lines[1:], False
            if len(self.part) > self.MAX_LINE:
                self.part, self.skip = b"", True
            for line in lines:
                try:
                    o = json.loads(line)
                except ValueError:
                    continue
                if isinstance(o, dict):
                    rows.append(o)
        return reset, rows


# ── one conversation ──────────────────────────────────────────────────────────

class Conv:
    def __init__(self, svc: "Service", provider, nid: str, info: Dict[str, Any]):
        self.svc, self.provider, self.nid = svc, provider, nid
        self.key = f"{provider.name}:{nid}"
        self.title, self.folder = info.get("title") or "Untitled", info.get("folder") or ""
        self.path = info.get("path") or ""
        self.lock, self.write = threading.RLock(), threading.Lock()
        self.items: "OrderedDict[str, Dict[str, Any]]" = OrderedDict()
        self.seq, self.ring, self.subs = 0, deque(maxlen=RING), set()
        self.tail, self.parser = (Tail(self.path) if self.path else None), provider.parser()
        self.runner = None                                  # Lumi's own client for it, while she has it
        self.owner: Optional[str] = None                    # "desktop" once seen there
        self.state, self.turn_started = "idle", 0.0         # working | waiting | idle
        self.updated = info.get("updated") or 0.0
        self.note = ""
        self.usage: Dict[str, Any] = {}
        self.owner_checked = 0.0

    # changes, in order, to every open tab
    def emit(self, ev: Dict[str, Any]) -> None:
        with self.lock:
            self.seq += 1
            row = (self.seq, ev)
            self.ring.append(row)
            for s in list(self.subs):
                s.push(row)

    def upsert(self, item: Dict[str, Any]) -> None:
        with self.lock:
            old = self.items.get(item["id"])
            if old is None and item.get("text") is None:
                return                                      # the end of a step whose start wasn't read
            new = {**{k: v for k, v in item.items() if v is not None}, "at": (old or item).get("at") or time.time()}
            new = {**(old or {}), **new}
            if "text" in item:
                new["text"] = safe_text(new["text"])
            if new == old:
                return
            self.items[item["id"]] = new
            while len(self.items) > MAX_ITEMS:
                self.items.popitem(last=False)
            self.updated = max(self.updated, time.time() if old is None and not item.get("at") else item.get("at") or 0)
            self.emit({"t": "item", "item": new})
        if item.get("cid"):
            self.svc.arrived(self, item["cid"])

    def delta(self, iid: str, text: str) -> None:
        with self.lock:
            it = self.items.get(iid)
            if it is None:
                self.upsert({"id": iid, "kind": "agent", "text": "", "state": "streaming"})
                it = self.items[iid]
            if it.get("state") != "streaming":
                return                                      # the finished text is already here
            at = len(it["text"])
            it["text"] += text
            self.emit({"t": "delta", "id": iid, "at": at, "text": text})

    def set_state(self, state: str, started: float = 0.0) -> None:
        with self.lock:
            if state == self.state:
                return
            self.state = state
            self.turn_started = (started or time.time()) if state == "working" else self.turn_started
            if state == "idle":
                for it in list(self.items.values()):        # nothing keeps streaming after its turn
                    if it.get("state") == "streaming" or (it["kind"] == "tool" and it.get("state") == "running"):
                        self.upsert({"id": it["id"], "state": "done" if it["kind"] == "agent" else "stopped"})
        self.meta_changed()

    def meta_changed(self) -> None:
        self.emit({"t": "meta", "meta": self.meta()})

    def meta(self) -> Dict[str, Any]:
        with self.lock:
            r = self.runner
            mine = r is not None and r.alive()
            allowed = self.svc.allowed(self.folder)
            claimed = self.svc.is_claimed(self)
            desk = not mine and self.owner == "desktop"
            through = desk and self.provider.queues         # the desktop app takes our messages
            if mine or (claimed and allowed and not desk):
                conn = "live"
            elif through and claimed and allowed:
                conn = "live"
            elif desk:
                conn = "watching"
            else:
                conn = "watching" if self.state != "idle" or not allowed else "continue"
            send = allowed and claimed and (not desk or through)
            busy = self.state != "idle"
            return {"key": self.key, "provider": self.provider.name, "id": self.nid, "title": self.title,
                    "folder": self.folder, "folder_name": os.path.basename(self.folder.rstrip("\\/")) or self.folder,
                    "state": self.state, "turn_started": self.turn_started if busy else 0,
                    "updated": self.updated, "conn": conn, "owner": "lumi" if mine else self.owner,
                    "project_ok": allowed, "note": self.note, "usage": self.usage,
                    "pinned": self.key in self.svc.store.pinned, "earlier": bool(self.tail and self.tail.cut),
                    "can": {"send": send, "next": send and busy, "stop": bool(mine and busy),
                            "steer": bool(mine and busy and self.provider.steers and r.steerable()),
                            "claim": allowed and not claimed and (not desk or through), "open": bool(self.path)}}

    def snapshot(self) -> Dict[str, Any]:
        with self.lock:
            sends = {c: {k: s.get(k) for k in ("state", "note", "at")} for c, s in self.svc.store.sends.items()
                     if s.get("key") == self.key and s.get("state") != "done"}
            return {"t": "snapshot", "meta": self.meta(), "items": [dict(i) for i in self.items.values()], "sends": sends}

    # following the transcript the provider writes
    def poll(self) -> bool:
        if self.tail is None:
            self.path = self.provider.locate(self.nid) or ""
            if not self.path:
                return False
            self.tail = Tail(self.path)
        reset, rows = self.tail.poll()
        if reset:
            with self.lock:
                self.items.clear()
                self.parser = self.provider.parser()
        state = None
        for o in rows:
            for op, val in self.parser.feed(o):
                if op == "item":
                    self.upsert(val)
                elif op == "state":
                    state = val
                elif op == "usage":
                    self.usage = {**self.usage, **val}
        if rows and state and not (self.runner and self.runner.alive()):
            self.set_state(*state)
        if reset:
            self.emit(self.snapshot())
        return bool(rows)

    def closed(self, runner) -> None:
        """Lumi's client for it ended (let go, stopped or died)."""
        with self.lock:
            if self.runner is not runner:
                return
            self.runner = None
            lost = [c for c, s in self.svc.store.sends.items() if s.get("key") == self.key
                    and s.get("state") in ("sending", "queued")]
        self.set_state("idle")
        for c in lost:
            self.svc.mark(c, "unsure")
        self.svc.reconcile(self)
        self.meta_changed()


# ── the service ───────────────────────────────────────────────────────────────

class Service:
    def __init__(self, path: str = "", providers=None):
        self.store = Store(path)
        if providers is None:
            from modules import desk_providers
            providers = [desk_providers.Codex(), desk_providers.Claude()]
        self.providers = {p.name: p for p in providers}
        self.epoch = uuid.uuid4().hex[:8]
        self.convs: Dict[str, Conv] = {}
        self.lock = threading.RLock()
        self.leases: set = set()
        self.thread: Optional[threading.Thread] = None

    # projects you chose
    def allowed(self, folder: str) -> bool:
        return any(same_folder(folder, p) for p in [WORKSPACE_ROOT, *self.store.projects])

    def set_project(self, folder: str, on: bool) -> None:
        folder = str(folder or "")
        if on and not os.path.isdir(folder):
            raise SyncError("That folder isn't on this PC any more.")
        if on and not any(same_folder(folder, r["folder"]) for r in self.rows()):
            raise SyncError("Pick a folder one of these conversations is in.", "project")
        with self.store.lock:
            self.store.projects = [p for p in self.store.projects if not same_folder(p, folder)] + ([folder] if on else [])
            self.store.save()
        for c in list(self.convs.values()):
            if same_folder(c.folder, folder):
                c.meta_changed()

    def is_claimed(self, conv: Conv) -> bool:
        return conv.key in self.store.claimed or conv.provider.is_lumis(conv.nid)

    # conversations
    def conv(self, key: str) -> Conv:
        m = KEY.fullmatch(str(key or ""))
        if not m or m.group(1) not in self.providers:
            raise SyncError("Unknown conversation.")
        with self.lock:
            c = self.convs.get(key)
            if c is None:
                p = self.providers[m.group(1)]
                info = p.info(m.group(2))
                if info is None:
                    raise SyncError("That conversation isn't on this PC any more.")
                c = self.convs[key] = Conv(self, p, m.group(2), info)
                c.poll()
                self.reconcile(c)
                self._trim()
            return c

    def _trim(self) -> None:
        idle = [k for k, c in self.convs.items() if not c.subs and c.runner is None and not c.write.locked()]
        for k in idle[:max(0, len(self.convs) - 12)]:
            del self.convs[k]

    def rows(self, provider: str = "") -> List[Dict[str, Any]]:
        out = []
        for name, p in self.providers.items():
            if provider and name != provider:
                continue
            for r in p.list():
                key = f"{name}:{r['id']}"
                c = self.convs.get(key)
                state = c.state if c else r.get("state") or "idle"
                out.append({**r, "title": c.title if c and r["title"].startswith("Untitled") else r["title"], "key": key, "provider": name, "pinned": key in self.store.pinned,
                            "project_ok": self.allowed(r["folder"]), "state": state,
                            "owner": "lumi" if c and c.runner else r.get("owner") or (c.owner if c else None),
                            "updated": max(r["updated"], c.updated if c else 0)})
        out.sort(key=lambda r: (not r["pinned"], -r["updated"]))
        return out

    def recent(self, limit: int = 4, hours: float = 24) -> List[Dict[str, Any]]:
        """Home's rows: what's working or waiting first, then today's."""
        since = time.time() - hours * 3600
        rows = [r for r in self.rows() if r["state"] != "idle" or r["updated"] >= since]
        rank = {"waiting": 0, "working": 1}
        rows.sort(key=lambda r: (rank.get(r["state"], 2), -r["updated"]))
        return [{k: r.get(k) for k in ("key", "provider", "title", "folder_name", "state", "updated", "owner")}
                for r in rows[:limit]]

    def pin(self, key: str, on: bool) -> None:
        if not KEY.fullmatch(str(key or "")):
            raise SyncError("Unknown conversation.")
        with self.store.lock:
            self.store.pinned = ([key] if on else []) + [k for k in self.store.pinned if k != key][:49]
            self.store.save()

    # one writer: the web page, the Island, chat commands and hook replies all come through here
    @contextmanager
    def lease(self, provider: str, nid: str):
        """Held by Lumi's other ways to write (the Island, !claude, hook replies) for one message."""
        key = f"{provider}:{nid}"
        with self.lock:
            c = self.convs.get(key)
            if key in self.leases or (c and c.write.locked()) or (c and c.runner and c.runner.busy()):
                raise SyncError("That conversation is still answering another message.", "busy")
            self.leases.add(key)
            r = c.runner if c else None
        try:
            if r:
                r.close()
            yield
        finally:
            with self.lock:
                self.leases.discard(key)

    def claim(self, key: str) -> Conv:
        """"Continue here": your OK for messages from Lumi to go into this conversation."""
        c = self.conv(key)
        if not self.allowed(c.folder):
            raise SyncError("Turn on this project first. Lumi only writes in projects you pick.", "project")
        self.check_owner(c, force=True)
        if c.owner == "desktop" and not c.provider.queues:
            raise SyncError(c.provider.owned_text, "desktop")
        with self.store.lock:
            self.store.claimed[key] = time.time()
            self.store.save()
        c.meta_changed()
        return c

    def check_owner(self, c: Conv, force: bool = False) -> None:
        if c.runner is not None or (not force and time.time() - c.owner_checked < 12):
            return
        c.owner_checked = time.time()
        who = c.provider.owner(c.nid)                       # (owner, state) or None when it can't be told
        if who is None:
            if force and not c.provider.guards:
                raise SyncError(f"Couldn't check whether {c.provider.app} has this open, so nothing was sent. Try again.")
            return
        changed = c.owner != who[0]
        c.owner = who[0]
        if who[1]:
            c.set_state(who[1])
        if changed:
            c.meta_changed()

    def mark(self, cid: str, state: str, note: str = "", **more) -> None:
        with self.store.lock:
            s = self.store.sends.get(cid)
            if s is None or (s["state"] == state and s.get("note", "") == note and all(s.get(k) == v for k, v in more.items())):
                return
            s.update(state=state, note=note, **more)
            self.store.save()
        c = self.convs.get(s["key"])
        if c:
            c.emit({"t": "send", "cid": cid, "state": state, "note": note})

    def arrived(self, conv: Conv, cid: str) -> None:
        s = self.store.sends.get(cid)
        if s and s.get("key") == conv.key and s.get("state") != "done":
            self.mark(cid, "done")

    def reconcile(self, c: Conv) -> None:
        """Messages whose answer was lost: are they in the history or the desktop's queue, or not?"""
        todo = [(cid, s) for cid, s in list(self.store.sends.items()) if s.get("key") == c.key
                and s.get("state") in ("unsure", "waiting")]
        if not todo:
            return
        have = {i.get("cid") for i in c.items.values()}
        waiting = c.provider.queued(c.nid) if c.provider.queues else {}
        for cid, s in todo:
            if cid in have:
                self.mark(cid, "done")
            elif waiting is None:
                continue                                    # couldn't ask: stay unsure
            elif cid in waiting:
                note, items = c.provider.waiting_text, list(c.items.values())
                if c.state == "idle" and time.time() - s.get("at", 0) > 8:
                    note = c.provider.paused_text if items and items[-1]["id"].startswith("stop:") else c.provider.stuck_text
                self.mark(cid, "waiting", note, qid=waiting[cid])
            elif s["state"] == "unsure":
                self.mark(cid, "lost", "This message didn't arrive.")

    def send(self, key: str, text: str, cid: str, mode: str = "send") -> Dict[str, Any]:
        """One message, once: the same cid never goes out twice."""
        text = str(text or "").strip()
        if not text:
            raise SyncError("Say something first.")
        if len(text) > MAX_TEXT:
            raise SyncError(f"That's too long ({len(text)} characters; the limit is {MAX_TEXT}).")
        if not CID.fullmatch(str(cid or "")) or mode not in ("send", "next", "steer"):
            raise SyncError("Bad request.")
        c = self.conv(key)
        if not self.allowed(c.folder):
            raise SyncError("Turn on this project first. Lumi only writes in projects you pick.", "project")
        if not self.is_claimed(c):
            raise SyncError("Press Continue here first.", "claim")
        with c.write:                                       # one conversation's messages, one after another
            with self.store.lock:
                old = self.store.sends.get(cid)
                if old is not None:
                    if old.get("key") != key:
                        raise SyncError("Bad request.")
                    return {"cid": cid, "state": old["state"], "note": old.get("note", "")}
                self.store.sends[cid] = {"key": key, "state": "sending", "at": time.time()}
                self.store.save()
            c.emit({"t": "send", "cid": cid, "state": "sending", "note": ""})
            try:
                self._deliver(c, text, cid, mode)
            except SyncError as e:
                self.mark(cid, "failed", str(e))
                raise
            except Exception:
                self.mark(cid, "unsure")
                self.reconcile(c)
        self._run()
        s = self.store.sends[cid]
        return {"cid": cid, "state": s["state"], "note": s.get("note", "")}

    def _deliver(self, c: Conv, text: str, cid: str, mode: str) -> None:
        r = c.runner
        if mode == "steer" and not (r is not None and r.busy()):
            raise SyncError("That answer already finished. Send it as a new message.", "stale")
        if r is not None and r.alive():
            if r.busy():
                if mode == "steer":
                    r.steer(text, cid)
                else:
                    r.enqueue(text, cid)
                    self.mark(cid, "queued", "Goes next, after this answer.")
                return
            if r.fresh():
                r.start(text, cid)
                return
            r.close()                                       # the model or the edit switch changed
        with self.lock:
            if c.key in self.leases:
                raise SyncError("That conversation is still answering another message.", "busy")
        self.check_owner(c, force=True)
        if c.owner == "desktop" and not c.provider.queues:
            raise SyncError(c.provider.owned_text, "desktop")
        r = c.provider.open(c)                              # None: the desktop app has it
        if r is None:
            c.owner = "desktop"
            qid = c.provider.queue(c.nid, text, cid)
            self.mark(cid, "waiting", c.provider.waiting_text, qid=qid)
            c.meta_changed()
            return
        c.owner, c.runner = None, r
        r.start(text, cid)

    def new(self, provider: str, text: str, cid: str, folder: str = "") -> Dict[str, Any]:
        """A new conversation of Lumi's own, from its first message."""
        p = self.providers.get(provider)
        folder = folder or WORKSPACE_ROOT
        if p is None or not CID.fullmatch(str(cid or "")) or not str(text or "").strip() or len(text) > MAX_TEXT:
            raise SyncError("Say something first.")
        if not self.allowed(folder):
            raise SyncError("Turn on this project first.", "project")
        with self.lock:
            old = self.store.sends.get(cid)
            if old:
                return {"key": old["key"], "cid": cid, "state": old["state"]}
        nid, runner = p.create(folder, text)
        key = f"{provider}:{nid}"
        c = Conv(self, p, nid, {"title": " ".join(text.split())[:60], "folder": folder, "updated": time.time()})
        with self.lock:
            self.convs[key] = c
            self.store.claimed[key] = time.time()
        if runner is not None:
            c.runner = runner
            runner.attach(c)
        return {"key": key, **self.send(key, text, cid)}

    def stop(self, key: str) -> None:
        c = self.conv(key)
        if not (c.runner and c.runner.busy()):
            raise SyncError("Nothing of Lumi's is running here now." if c.owner != "desktop" else
                            f"Stop it in {c.provider.app}: it runs this conversation.", "stale")
        c.runner.stop()

    def unqueue(self, key: str, cid: str) -> None:
        c = self.conv(key)
        s = self.store.sends.get(cid) or {}
        if s.get("key") != key or s.get("state") not in ("queued", "waiting"):
            raise SyncError("That message already went out.", "stale")
        ok = c.runner.unqueue(cid) if s["state"] == "queued" and c.runner else c.provider.unqueue(c.nid, s.get("qid"))
        if not ok:
            raise SyncError("That message already went out.", "stale")
        self.mark(cid, "cancelled", "Taken back.")

    # streams
    def subscribe(self, key: str, sub: Subscriber, cursor: str = "") -> List[Any]:
        """The rows that bring this tab up to date; later ones come through `sub`."""
        c = self.conv(key)
        epoch, _, n = str(cursor or "").partition(":")
        with c.lock:
            c.subs.add(sub)
            if epoch == self.epoch and n.isdigit() and int(n) <= c.seq and (
                    int(n) == c.seq or (c.ring and c.ring[0][0] <= int(n) + 1)):
                rows = [r for r in c.ring if r[0] > int(n)] + [(c.seq, {"t": "meta", "meta": c.meta()})]
            else:
                rows = [(c.seq, c.snapshot())]
        self._run()
        return rows

    def unsubscribe(self, key: str, sub: Subscriber) -> None:
        c = self.convs.get(key)
        if c:
            with c.lock:
                c.subs.discard(sub)

    def _run(self) -> None:
        with self.lock:
            if self.thread is None or not self.thread.is_alive():
                self.thread = threading.Thread(target=self._follow, name="desk-sync", daemon=True)
                self.thread.start()

    def _follow(self) -> None:
        """Runs only while a tab is open on a conversation or Lumi is answering in one."""
        last = {}
        while True:
            with self.lock:
                active = [c for c in self.convs.values() if c.subs or c.runner]
                if not active:
                    self.thread = None
                    return
            waiting = {s["key"] for s in list(self.store.sends.values()) if s["state"] == "waiting"}
            for c in active:
                try:
                    moved = c.poll()
                    r = c.runner
                    if r is not None:
                        r.tick()
                    elif moved or time.time() - last.get(c.key, 0) > (8 if c.key in waiting else 15):
                        last[c.key] = time.time()
                        self.check_owner(c)
                        self.reconcile(c)
                except Exception as e:
                    print(f"[desk sync] {c.provider.name}: {type(e).__name__}")       # never the content
            time.sleep(TICK_S)

    def shutdown(self) -> None:
        for c in list(self.convs.values()):
            if c.runner:
                c.runner.close()


_service: Optional[Service] = None
_service_lock = threading.Lock()


def service() -> Service:
    global _service
    with _service_lock:
        if _service is None:
            _service = Service()
            import atexit
            atexit.register(_service.shutdown)
        return _service


@contextmanager
def lease(provider: str, nid: Optional[str]):
    """For Lumi's other entry points; a no-op for a conversation that has no ID yet."""
    if not nid or not enabled():
        yield
        return
    with service().lease(provider, nid):
        yield


# ── web routes ────────────────────────────────────────────────────────────────

def register(router, server) -> None:
    """/api/sync/*: logged in, on this PC only, same origin + CSRF on every POST; not in the remote allowlist."""
    from aiohttp import web
    from modules.socketIO import _json_error

    def gate(request):
        if not server._current_user(request):
            return _json_error(401, "Not logged in.")
        if not server._is_local(request):
            return _json_error(403, "Claude and Codex are only used on this PC.")
        if not enabled():
            return _json_error(404, "Live conversations are switched off (LUMI_DESK_SYNC=0).")
        return None

    async def run(fn, *a):
        return await asyncio.get_running_loop().run_in_executor(None, lambda: fn(*a))

    def get(fn):
        async def handler(request):
            err = gate(request)
            if err:
                return err
            try:
                return web.json_response(await run(fn, request.query))
            except SyncError as e:
                return web.json_response({"error": str(e), "code": e.code}, status=400)
        return handler

    def post(fn):
        async def handler(request):
            err = gate(request)
            if err:
                return err
            if not server._origin_ok(request):
                return _json_error(403, "Bad origin.")
            try:
                body = await request.json()
            except Exception:
                body = {}
            body = body if isinstance(body, dict) else {}
            ok, why = server._require_csrf(request, body)
            if not ok:
                return _json_error(403, why)
            try:
                return web.json_response({"ok": True, **(await run(fn, body) or {})})
            except SyncError as e:
                return web.json_response({"error": str(e), "code": e.code}, status=409)
        return handler

    async def stream(request):
        err = gate(request)
        if err:
            return err
        svc, key = service(), request.query.get("key", "")
        sub = Subscriber(asyncio.get_running_loop())
        cursor = request.headers.get("Last-Event-ID") or request.query.get("cursor", "")
        try:
            rows = await run(svc.subscribe, key, sub, cursor)
        except SyncError as e:
            return web.json_response({"error": str(e), "code": e.code}, status=404)
        resp = web.StreamResponse(headers={"Content-Type": "text/event-stream", "Cache-Control": "no-store",
                                           "X-Accel-Buffering": "no"})

        async def out(row):
            await resp.write(f"id: {svc.epoch}:{row[0]}\ndata: {json.dumps(row[1], ensure_ascii=False)}\n\n".encode("utf-8"))
        try:
            await resp.prepare(request)
            await resp.write(b"retry: 1500\n\n")
            sent = 0
            for row in rows:
                await out(row)
                sent = row[0]
            while True:
                try:
                    row = await asyncio.wait_for(sub.queue.get(), HEARTBEAT_S)
                except asyncio.TimeoutError:
                    if not server._current_user(request):   # signed out meanwhile
                        break
                    await resp.write(b"event: beat\ndata: 1\n\n")
                    continue
                if row is None:                             # fell behind: start over from a snapshot
                    sub.gap = False
                    for row in await run(svc.subscribe, key, sub, ""):
                        await out(row)
                        sent = row[0]
                elif row[0] > sent:
                    await out(row)
                    sent = row[0]
        except (ConnectionResetError, ConnectionError, asyncio.CancelledError):
            pass
        finally:
            svc.unsubscribe(key, sub)
        return resp

    def do_open(b):
        c = service().conv(str(b.get("key") or ""))
        if c.runner and c.runner.busy():
            raise SyncError("Lumi is still answering here. Open it when that's done, or stop it first.", "busy")
        if c.runner:
            c.runner.close()                                # one writer: let go before the app takes it
        return {"text": c.provider.open_in_app(c.nid, c.folder)}

    def nothing(fn):
        def f(b):
            fn(b)
            return {}
        return f

    s = service
    router.add_get("/api/sync/list", get(lambda q: {"rows": s().rows(q.get("provider", "")), "projects": s().store.projects,
                                                    "home": WORKSPACE_ROOT}))
    router.add_get("/api/sync/recent", get(lambda q: {"rows": s().recent()}))
    router.add_get("/api/sync/stream", stream)
    router.add_post("/api/sync/send", post(lambda b: s().send(str(b.get("key") or ""), b.get("text"), str(b.get("cid") or ""),
                                                              str(b.get("mode") or "send"))))
    router.add_post("/api/sync/new", post(lambda b: s().new(str(b.get("provider") or ""), str(b.get("text") or ""),
                                                            str(b.get("cid") or ""), str(b.get("folder") or ""))))
    router.add_post("/api/sync/claim", post(lambda b: {"meta": s().claim(str(b.get("key") or "")).meta()}))
    router.add_post("/api/sync/stop", post(nothing(lambda b: s().stop(str(b.get("key") or "")))))
    router.add_post("/api/sync/unqueue", post(nothing(lambda b: s().unqueue(str(b.get("key") or ""), str(b.get("cid") or "")))))
    router.add_post("/api/sync/pin", post(nothing(lambda b: s().pin(str(b.get("key") or ""), bool(b.get("on"))))))
    router.add_post("/api/sync/project", post(nothing(lambda b: s().set_project(str(b.get("folder") or ""), bool(b.get("on"))))))
    router.add_post("/api/sync/open", post(do_open))
