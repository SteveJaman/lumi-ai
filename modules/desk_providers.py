"""
How modules/desk_sync.py talks to each provider, through its documented interface only:

  Codex   `codex app-server` over stdio (thread/start, thread/resume, turn/start, turn/steer, turn/interrupt,
          thread/queue/*). Always the read-only sandbox, no approvals, your ChatGPT sign-in.
  Claude  `claude -p` with stream-json in and out, on your own sign-in, with the same tools, deny rules and
          edit switch as modules/claude_chat.py; `claude agents --json` says who has a session open.

Neither reads a sign-in file's contents, scrapes an app, or touches a lock. Reasoning is never passed on.
"""

from __future__ import annotations

import glob
import hashlib
import json
import os
import queue
import re
import subprocess
import threading
import time
import uuid
from collections import deque
from datetime import datetime
from typing import Any, Dict, List, Optional

from constants import LUMI_VERSION, WORKSPACE_ROOT
from modules import claude_chat, claude_code, codex_chat
from modules.desk_sync import IDLE_RELEASE_S, SyncError, same_folder

_NO_WINDOW = {"creationflags": subprocess.CREATE_NO_WINDOW} if os.name == "nt" else {}


def _when(v) -> float:
    try:
        return datetime.fromisoformat(str(v).replace("Z", "+00:00")).timestamp()
    except ValueError:
        return time.time()


def _short(text: Any, n: int = 90) -> str:
    s = " ".join(str(text or "").split())
    return s if len(s) <= n else s[: n - 1] + "…"


# ── a client process that Lumi keeps while she has the conversation ───────────

class Runner:
    """Shared by both: one turn at a time, what goes next, and letting go when it's quiet."""

    def __init__(self, conv=None):
        self.conv, self.proc = conv, None
        self.turn, self.next = False, deque()
        self.quiet_since, self.dead = time.time(), False
        self.lock = threading.RLock()

    def attach(self, conv) -> None:
        self.conv = conv

    def alive(self) -> bool:
        return not self.dead and self.proc is not None and self.proc.poll() is None

    def busy(self) -> bool:
        return self.alive() and (self.turn or bool(self.next))

    def steerable(self) -> bool:
        return False

    def fresh(self) -> bool:
        return True

    def enqueue(self, text: str, cid: str) -> None:
        with self.lock:
            self.next.append((text, cid))

    def unqueue(self, cid: str) -> bool:
        with self.lock:
            n = len(self.next)
            self.next = deque(x for x in self.next if x[1] != cid)
            return len(self.next) < n

    def finished(self, note: str = "") -> None:
        self.turn, self.quiet_since = False, time.time()
        if self.conv:
            self.conv.note = note
            self.conv.set_state("idle")
            self.conv.meta_changed()

    def tick(self) -> None:
        if not self.alive():
            self.close()
            return
        if self.turn:
            return
        with self.lock:
            item = self.next.popleft() if self.next else None
        if item:
            svc = self.conv.svc
            svc.mark(item[1], "sending")
            try:
                self.start(*item)
            except SyncError as e:
                svc.mark(item[1], "failed", str(e))
            except Exception:
                svc.mark(item[1], "unsure")
        elif time.time() - self.quiet_since > IDLE_RELEASE_S:
            self.close()

    def close(self) -> None:
        with self.lock:
            if self.dead:
                return
            self.dead = True
        p = self.proc
        if p is not None and p.poll() is None:
            try:
                p.stdin.close()                             # both end cleanly at end of input
                p.wait(timeout=3)
            except Exception:
                codex_chat._kill_tree(p)
        if self.conv:
            self.conv.closed(self)


# ── Codex ─────────────────────────────────────────────────────────────────────

class AppServer:
    """One `codex app-server` on stdio."""

    def __init__(self, on_event=None, on_exit=None):
        exe = codex_chat.find_cli()
        if exe is None:
            raise SyncError("Codex isn't installed. Install the ChatGPT app (or the codex CLI) and sign in.", "signin")
        auth = codex_chat.auth_mode()
        if auth != "chatgpt":
            raise SyncError("Sign in to Codex with ChatGPT first" + (": it's on an API key, which Lumi doesn't use."
                                                                     if auth == "apikey" else "."), "signin")
        try:
            self.proc = subprocess.Popen([exe, "app-server"], cwd=WORKSPACE_ROOT, env=codex_chat.child_env(),
                                         stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, **_NO_WINDOW)
        except OSError as e:
            raise SyncError(f"Couldn't start Codex ({type(e).__name__}).")
        self.on_event, self.on_exit = on_event, on_exit
        self.n, self.waits, self.lock = 0, {}, threading.Lock()
        threading.Thread(target=self._read, name="codex-app-server", daemon=True).start()
        self.call("initialize", {"clientInfo": {"name": "lumi", "title": "Lumi", "version": LUMI_VERSION},
                                 "capabilities": {"experimentalApi": True}})       # thread/queue/* needs it
        self._write({"method": "initialized"})

    def _write(self, o) -> None:
        with self.lock:
            self.proc.stdin.write((json.dumps(o) + "\n").encode("utf-8"))
            self.proc.stdin.flush()

    def _read(self) -> None:
        for line in self.proc.stdout:
            try:
                o = json.loads(line)
            except ValueError:
                continue
            if "method" not in o:
                q = self.waits.pop(o.get("id"), None)
                if q:
                    q.put(o)
            elif "id" in o:                                 # an approval or question: Lumi never answers for you
                self._write({"id": o["id"], "error": {"code": -32601, "message": "Not available from Lumi."}})
            elif self.on_event:
                try:
                    self.on_event(o["method"], o.get("params") or {})
                except Exception as e:
                    print(f"[desk sync] codex event: {type(e).__name__}")
        for q in list(self.waits.values()):
            q.put(None)
        if self.on_exit:
            self.on_exit()

    def call(self, method: str, params: dict, timeout: float = 25) -> dict:
        q: "queue.Queue" = queue.Queue()
        with self.lock:
            self.n += 1
            i = self.n
            self.waits[i] = q
        self._write({"id": i, "method": method, "params": params})
        try:
            o = q.get(timeout=timeout)
        except queue.Empty:
            self.waits.pop(i, None)
            raise TimeoutError(method)
        if o is None:
            raise ConnectionError(method)
        if o.get("error"):
            raise CodexRefused(str((o["error"] or {}).get("message") or "refused"))
        return o.get("result") or {}

    def close(self) -> None:
        try:
            self.proc.stdin.close()
            self.proc.wait(timeout=3)
        except Exception:
            codex_chat._kill_tree(self.proc)


class CodexRefused(SyncError):
    pass


_TOOL = {"commandExecution": "Ran a command", "fileChange": "Changed files", "mcpToolCall": "Used a tool",
         "dynamicToolCall": "Used a tool", "webSearch": "Searched the web", "imageView": "Looked at an image",
         "imageGeneration": "Made an image", "subAgentActivity": "Used a helper", "extension": "Used a tool"}


def codex_item(it: dict, turn: str, done: bool, at: float) -> Optional[dict]:
    """One thread item (from the live stream, or from the thread's own log, which spells types differently)."""
    kind = str(it.get("type") or "")
    kind = kind[:1].lower() + kind[1:]
    if kind == "userMessage":
        text = "\n".join(str(c.get("text") or "") for c in it.get("content") or [] if isinstance(c, dict)).strip()
        text = _own_note(text)
        if not text:
            return None
        return {"id": f"u:{turn}:{hashlib.md5(text.encode()).hexdigest()[:8]}", "kind": "user", "text": text, "state": "done",
                "at": at, "cid": it.get("clientId") or it.get("client_id")}
    if kind == "agentMessage":
        text = it.get("text")
        if text is None:
            text = "\n".join(str(c.get("text") or "") for c in it.get("content") or [] if isinstance(c, dict))
        return {"id": str(it.get("id")), "kind": "agent", "text": text, "state": "done" if done else "streaming", "at": at}
    if kind == "contextCompaction":
        return {"id": str(it.get("id")), "kind": "note", "text": "Earlier messages were summed up here.", "state": "done", "at": at}
    if kind not in _TOOL:
        return None                                         # reasoning and internals stay where they are
    label = _TOOL[kind]
    if kind == "commandExecution":
        cmd = it.get("command")
        label = "$ " + _short(" ".join(cmd[-1:]) if isinstance(cmd, list) else cmd)
    elif kind == "fileChange":
        ch = it.get("changes")
        names = [os.path.basename(str(c.get("path") or "")) for c in ch if isinstance(c, dict)] if isinstance(ch, list) \
            else [os.path.basename(p) for p in (ch or {})]
        label = "Changed " + _short(", ".join(names[:4]) or "files")
    elif kind == "mcpToolCall":
        label = _short(f"{it.get('server') or ''} {it.get('tool') or 'tool'}")
    status = str(it.get("status") or "").lower()
    bad = status in ("failed", "declined") or it.get("exitCode", it.get("exit_code")) not in (None, 0)
    ms = it.get("durationMs")
    return {"id": str(it.get("id")), "kind": "tool", "text": label, "at": at, "secs": round(ms / 1000, 1) if ms else None,
            "state": ("failed" if bad else "done") if done else "running"}


def _own_note(text: str) -> str:
    if text.startswith(codex_chat._NOTE[:30]) and "]" in text:
        return text.split("]", 1)[1].strip()
    return text


class CodexLog:
    """A thread's own log, row by row -> ("item", …), ("state", (name, since)), ("usage", …)."""

    def __init__(self):
        self.turn, self.typed, self.asked = "", [], False

    def _flush(self):
        """Messages from logs that have no item records (older versions, `codex exec`)."""
        rows, self.typed = self.typed, []
        return [] if self.asked else [("item", r) for r in rows if r]

    def feed(self, o: dict):
        p = o.get("payload")
        if not isinstance(p, dict):
            return []
        t, kind, at, out = o.get("type"), p.get("type"), _when(o.get("timestamp")), []
        if t == "event_msg" and kind == "task_started":
            out = self._flush()
            self.turn, self.asked = str(p.get("turn_id") or ""), False
            out.append(("state", ("working", at)))
        elif t == "event_msg" and kind in ("task_complete", "turn_aborted"):
            out = self._flush() + [("state", ("idle", 0.0))]
            if kind == "turn_aborted":
                out.append(("item", {"id": f"stop:{self.turn}", "kind": "note", "text": "Stopped.", "state": "done", "at": at}))
        elif t == "event_msg" and kind == "item_completed" and isinstance(p.get("item"), dict):
            it = codex_item(p["item"], str(p.get("turn_id") or self.turn), True, at)
            if it:
                self.asked = self.asked or it["kind"] == "user"
                out = ([] if it["kind"] == "user" else self._flush()) + [("item", it)]
        elif t == "event_msg" and kind == "token_count":
            info = p.get("info") or {}
            last = (info.get("last_token_usage") or {}).get("input_tokens")
            if last:
                out = [("usage", {"context": int(last), "window": int(info.get("model_context_window") or 0)})]
        elif t == "turn_context" and p.get("model"):
            out = [("usage", {"model": str(p["model"])})]
        elif t == "response_item" and kind == "message" and p.get("role") in ("user", "assistant"):
            text = _own_note(codex_chat._texts(p.get("content")))
            if text and not text.startswith(("<", "# AGENTS.md")):
                if p["role"] == "user":
                    self.typed.append(codex_item({"type": "userMessage", "content": [{"text": text}]}, self.turn, True, at))
                else:
                    iid = str(p.get("id") or f"a:{self.turn}:{hashlib.md5(text.encode()).hexdigest()[:8]}")
                    out = self._flush() + [("item", {"id": iid, "kind": "agent", "text": text, "state": "done", "at": at})]
        return out


class CodexRunner(Runner):
    def __init__(self, conv=None):
        super().__init__(conv)
        self.app = AppServer(self._event, self._exit)
        self.proc, self.thread, self.turn_id = self.app.proc, "", ""
        self.asked, self.reply, self.tokens = "", "", 0

    def _exit(self) -> None:
        if not self.dead and self.conv:
            self.conv.note = "The connection to Codex ended."
        self.close()

    def resume(self, thread: str) -> None:
        self.thread = thread
        self.app.call("thread/resume", {"threadId": thread, "excludeTurns": True, "sandbox": "read-only", "approvalPolicy": "never"})

    def start(self, text: str, cid: str) -> None:
        self.turn, self.turn_id, self.asked, self.reply, self.tokens = True, "", text, "", 0
        self.conv.note = ""
        self.conv.set_state("working")
        params = {"threadId": self.thread, "input": [{"type": "text", "text": text}], "clientUserMessageId": cid}
        if codex_chat.pinned_model():
            params["model"] = codex_chat.pinned_model()
        if codex_chat.effort():
            params["effort"] = codex_chat.effort()
        try:
            r = self.app.call("turn/start", params)
            self.turn_id = self.turn_id or str((r.get("turn") or {}).get("id") or "")
        except CodexRefused:
            self.finished()
            raise
        self.conv.meta_changed()

    def steerable(self) -> bool:
        return bool(self.turn and self.turn_id)

    def steer(self, text: str, cid: str) -> None:
        if not self.steerable():
            raise SyncError("That answer already finished. Send it as a new message.", "stale")
        self.app.call("turn/steer", {"threadId": self.thread, "expectedTurnId": self.turn_id, "clientUserMessageId": cid,
                                     "input": [{"type": "text", "text": text}]})

    def stop(self) -> None:
        with self.lock:
            waiting, self.next = [c for _, c in self.next], deque()
        for c in waiting:
            self.conv.svc.mark(c, "cancelled", "Not sent: you stopped first.")
        if self.steerable():
            self.app.call("turn/interrupt", {"threadId": self.thread, "turnId": self.turn_id})

    def _event(self, method: str, p: dict) -> None:
        c = self.conv
        if c is None or p.get("threadId") not in (None, self.thread):
            return
        if method == "turn/started":
            self.turn_id = str((p.get("turn") or {}).get("id") or "")
        elif method == "item/agentMessage/delta":
            c.delta(str(p.get("itemId")), str(p.get("delta") or ""))
        elif method in ("item/started", "item/completed") and isinstance(p.get("item"), dict):
            it = codex_item(p["item"], str(p.get("turnId") or self.turn_id), method == "item/completed", time.time())
            if it:
                if it["id"] in c.items:
                    it.pop("at")
                c.upsert(it)
                if it["kind"] == "agent" and method == "item/completed":
                    self.reply = it["text"] or self.reply
        elif method == "thread/tokenUsage/updated":
            u = p.get("tokenUsage") or {}
            last = (u.get("last") or {})
            self.tokens = int(last.get("totalTokens") or 0)
            c.usage = {**c.usage, "context": int(last.get("inputTokens") or 0), "window": int(u.get("modelContextWindow") or 0)}
        elif method == "turn/completed":
            t = p.get("turn") or {}
            err = str((t.get("error") or {}).get("message") or "")
            if t.get("status") == "interrupted":
                c.upsert({"id": f"stop:{t.get('id')}", "kind": "note", "text": "Stopped.", "state": "done"})
            codex_chat.note_turn(self.thread, c.title, self.asked, self.reply, c.usage.get("context", 0), self.tokens)
            self.finished(_short(err, 240) if t.get("status") == "failed" else "")


class Codex:
    name, app = "codex", "ChatGPT"
    queues, steers, guards = True, True, True
    waiting_text = "In ChatGPT’s queue. It answers there, with the permissions set there."
    paused_text = "ChatGPT paused its queue when the last answer was stopped. Press Resume in ChatGPT, or take this back."
    stuck_text = "Still in ChatGPT’s queue. Open the conversation in ChatGPT and it answers, or take this back."
    owned_text = "ChatGPT has this conversation open."

    def parser(self):
        return CodexLog()

    def list(self) -> List[dict]:
        rows = []
        for t in codex_chat.desktop_threads():
            rows.append({"id": t["thread"], "title": t["title"], "folder": t["folder"], "folder_name": t["folder_name"],
                         "updated": t["updated"], "state": codex_chat.thread_state(t["thread"], t["updated"])})
        return rows

    def locate(self, nid: str) -> Optional[str]:
        return codex_chat.rollout_path(nid)

    def info(self, nid: str) -> Optional[dict]:
        path = codex_chat.rollout_path(nid)
        if not path:
            return None
        m = codex_chat.thread_meta(path)
        return {"path": path, "folder": m["cwd"], "title": _short(codex_chat._names().get(nid) or m["first"] or "Untitled thread", 120),
                "updated": os.path.getmtime(path)}

    def is_lumis(self, nid: str) -> bool:
        return any(s.get("thread") == nid for s in codex_chat._state()["sessions"])

    def owner(self, nid: str):
        return None                                         # Codex says so itself, when Lumi tries to resume

    def open(self, conv) -> Optional[CodexRunner]:
        r = CodexRunner()
        try:
            if r.app.call("thread/queue/list", {"threadId": conv.nid}).get("data"):
                r.close()
                return None                                 # messages already wait there: join them, keep the order
            r.resume(conv.nid)
        except CodexRefused as e:
            r.close()
            if "active writer" in str(e):
                return None
            raise SyncError(f"Codex couldn't open that conversation: {_short(e, 200)}")
        except Exception:
            r.close()
            raise SyncError("Codex didn't answer. Nothing was sent.")
        r.attach(conv)
        return r

    def create(self, folder: str, text: str):
        r = CodexRunner()
        try:
            res = r.app.call("thread/start", {"cwd": folder, "sandbox": "read-only", "approvalPolicy": "never",
                                              "developerInstructions": codex_chat._NOTE.strip("[] \n")})
        except Exception as e:
            r.close()
            raise SyncError(f"Codex couldn't start a conversation: {_short(e, 200)}")
        r.thread = str(res["thread"]["id"])
        return r.thread, r

    def _once(self, method: str, params: dict) -> dict:
        app = AppServer()
        try:
            return app.call(method, params)
        finally:
            app.close()

    def queue(self, nid: str, text: str, cid: str) -> str:
        r = self._once("thread/queue/add", {"threadId": nid, "clientUserMessageId": cid, "input": [{"type": "text", "text": text}]})
        return str((r.get("queuedSubmission") or {}).get("id") or "")

    def queued(self, nid: str) -> Optional[Dict[str, str]]:
        try:
            return {str(q.get("clientUserMessageId")): str(q.get("id"))
                    for q in self._once("thread/queue/list", {"threadId": nid}).get("data") or []}
        except Exception:
            return None

    def unqueue(self, nid: str, qid: Optional[str]) -> bool:
        try:
            self._once("thread/queue/delete", {"threadId": nid, "queuedSubmissionId": str(qid or "")})
            return True
        except Exception:
            return False

    def open_in_app(self, nid: str, folder: str) -> str:
        return "Opening it in ChatGPT."                     # the page follows the documented codex://threads/<id> link


# ── Claude ────────────────────────────────────────────────────────────────────

_SKIP = ("<system-reminder", "<command-", "<local-command", "<task-notification", "Caveat:", "[Request interrupted")


class ClaudeLog:
    """A session's messages (its transcript, or the CLI's stream, which has the same shape)."""

    def __init__(self):
        self.seen: Dict[str, List[str]] = {}

    def feed(self, o: dict):
        t = o.get("type")
        if t == "system" and o.get("subtype") == "compact_boundary":
            return [("item", {"id": f"c:{o.get('uuid')}", "kind": "note", "text": "Earlier messages were summed up here.",
                              "state": "done", "at": _when(o.get("timestamp"))})]
        m = o.get("message")
        peer = o.get("origin") if isinstance(o.get("origin"), dict) else {}
        if t == "user" and peer.get("kind") == "peer" and peer.get("body"):
            at = _when(o.get("timestamp"))                  # another session's message, with its wrapper left off
            return [("item", {"id": f"u:{o.get('uuid')}", "kind": "user", "state": "done", "at": at,
                              "text": f"From {_short(peer.get('name') or 'another session', 60)}: {peer['body']}"}), ("state", ("working", at))]
        if t not in ("user", "assistant") or not isinstance(m, dict) or o.get("isSidechain") or o.get("isMeta") \
                or o.get("isCompactSummary") or o.get("parent_tool_use_id"):
            return []
        at = _when(o["timestamp"]) if o.get("timestamp") else time.time()
        content = m.get("content")
        blocks = [{"type": "text", "text": content}] if isinstance(content, str) else [b for b in content or [] if isinstance(b, dict)]
        out: List[Any] = []
        if t == "user":
            texts = [str(b.get("text") or "").strip() for b in blocks if b.get("type") == "text"]
            if any(x.startswith("[Request interrupted") for x in texts):
                out += [("item", {"id": f"s:{o.get('uuid')}", "kind": "note", "text": "Stopped.", "state": "done", "at": at}),
                        ("state", ("idle", 0.0))]
            text = "\n\n".join(x for x in texts if x and not x.startswith(_SKIP))
            if text:
                out += [("item", {"id": f"u:{o.get('uuid')}", "kind": "user", "text": text, "state": "done", "at": at,
                                  "cid": o.get("uuid")}), ("state", ("working", at))]
            for b in blocks:
                if b.get("type") == "tool_result":
                    out.append(("item", {"id": f"t:{b.get('tool_use_id')}", "kind": "tool", "text": None,
                                         "state": "failed" if b.get("is_error") else "done"}))
            return out
        from modules.claude_hooks import describe_tool
        mid = str(m.get("id") or o.get("uuid"))
        for i, b in enumerate(blocks):
            if b.get("type") == "text" and str(b.get("text") or "").strip():
                rows, mark = self.seen.setdefault(mid, []), f"{o.get('uuid')}:{i}"
                if mark not in rows:
                    rows.append(mark)
                out.append(("item", {"id": f"a:{mid}:{rows.index(mark)}", "kind": "agent", "text": b["text"], "state": "done", "at": at}))
            elif b.get("type") == "tool_use":
                out.append(("item", {"id": f"t:{b.get('id')}", "kind": "tool", "state": "running", "at": at,
                                     "text": describe_tool(str(b.get("name") or "tool"), b.get("input"))}))
        u = m.get("usage") or {}
        n = sum(int(u.get(k) or 0) for k in ("input_tokens", "cache_read_input_tokens", "cache_creation_input_tokens"))
        if n:
            out.append(("usage", {"context": n, "window": claude_chat.CONTEXT_WINDOW, "model": str(m.get("model") or "")}))
        if m.get("stop_reason") in ("end_turn", "stop_sequence", "refusal"):
            out.append(("state", ("idle", 0.0)))
        return out


class ClaudeRunner(Runner):
    def __init__(self, conv, cmd: List[str], cwd: str, make):
        super().__init__(conv)
        self.cmd, self.make, self.log = cmd, make, ClaudeLog()
        self.asked, self.reply, self.mid, self.block = "", "", "", -1
        try:
            self.proc = subprocess.Popen(cmd, cwd=cwd, env=claude_code.child_env(), stdin=subprocess.PIPE,
                                         stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, **_NO_WINDOW)
        except OSError as e:
            raise SyncError(f"Couldn't start Claude Code ({type(e).__name__}).")
        threading.Thread(target=self._read, name="claude-stream", daemon=True).start()

    def fresh(self) -> bool:
        return self.make() == self.cmd

    def _write(self, o) -> None:
        with self.lock:
            self.proc.stdin.write((json.dumps(o) + "\n").encode("utf-8"))
            self.proc.stdin.flush()

    def start(self, text: str, cid: str) -> None:
        self.turn, self.asked, self.reply = True, text, ""
        self.conv.note = ""
        self.conv.set_state("working")
        self._write({"type": "user", "uuid": cid, "session_id": self.conv.nid, "parent_tool_use_id": None,
                     "message": {"role": "user", "content": text}})
        self.conv.meta_changed()

    def stop(self) -> None:
        with self.lock:
            waiting, self.next = [c for _, c in self.next], deque()
        for c in waiting:
            self.conv.svc.mark(c, "cancelled", "Not sent: you stopped first.")
        self._write({"type": "control_request", "request_id": uuid.uuid4().hex, "request": {"subtype": "interrupt"}})

    def _read(self) -> None:
        for line in self.proc.stdout:
            try:
                o = json.loads(line)
                self._event(o)
            except ValueError:
                continue
            except Exception as e:
                print(f"[desk sync] claude event: {type(e).__name__}")
        if self.turn and not self.dead:
            self.conv.note = "The connection to Claude ended."
        self.close()

    def _event(self, o: dict) -> None:
        c, t = self.conv, o.get("type")
        if t == "stream_event" and not o.get("parent_tool_use_id"):
            e = o.get("event") or {}
            if e.get("type") == "message_start":
                self.mid, self.block = str((e.get("message") or {}).get("id") or ""), -1
            elif e.get("type") == "content_block_start" and (e.get("content_block") or {}).get("type") == "text":
                self.block += 1
            elif e.get("type") == "content_block_delta" and (e.get("delta") or {}).get("type") == "text_delta":
                c.delta(f"a:{self.mid}:{self.block}", str(e["delta"].get("text") or ""))
        elif t in ("user", "assistant"):
            for op, val in self.log.feed(o):
                if op == "item":
                    if val["id"] in c.items:
                        val.pop("at", None)
                    c.upsert(val)
                    if val["kind"] == "agent":
                        self.reply = val["text"]
                elif op == "usage":
                    c.usage = {**c.usage, **val}
        elif t == "result":
            text, note = str(o.get("result") or ""), ""
            if o.get("is_error") or str(o.get("subtype") or "").startswith("error"):
                note = Claude.signed_out if "authenticate" in text.lower() or "login" in text.lower() else _short(text or o.get("subtype"), 240)
                if note == Claude.signed_out:
                    Claude.signed_in_at = 0.0
            claude_chat.note_turn(c.nid, c.title, o)
            self.finished(note)


class Claude:
    name, app = "claude", "Claude"
    queues, steers, guards = False, False, False
    waiting_text = paused_text = stuck_text = ""
    owned_text = ("Claude has this session open, and it has no way for Lumi to write into it. Answer it there, or close it "
                  "there and press Continue here.")
    signed_out = "Claude Code is signed out on this PC. Run `claude auth login` in a terminal, then send it again."
    signed_in_at = 0.0

    def __init__(self):
        self._agents, self._agents_at, self._lock = None, 0.0, threading.Lock()

    def parser(self):
        return ClaudeLog()

    def _cli(self, *args: str, cwd: Optional[str] = None, timeout: float = 15) -> Optional[str]:
        exe = claude_code.find_cli()
        if exe is None:
            return None
        try:
            r = subprocess.run([exe, *args], cwd=cwd, env=claude_code.child_env(), capture_output=True, stdin=subprocess.DEVNULL,
                               timeout=timeout, **_NO_WINDOW)
            return r.stdout.decode("utf-8", "replace") or r.stderr.decode("utf-8", "replace")
        except (OSError, subprocess.SubprocessError):
            return None

    def agents(self, max_age: float = 10) -> Optional[Dict[str, dict]]:
        """Sessions open in Claude Code right now, by ID (Claude's desktop app, terminals, IDEs)."""
        with self._lock:
            if time.time() - self._agents_at > max_age:
                try:
                    rows = json.loads(self._cli("agents", "--json") or "")
                    self._agents = {str(r["sessionId"]): r for r in rows if isinstance(r, dict) and r.get("sessionId")}
                except (ValueError, TypeError):
                    self._agents = None
                self._agents_at = time.time()
            return self._agents

    @staticmethod
    def _state(row: dict) -> str:
        s = str(row.get("status") or "idle").lower()
        return "working" if s in ("busy", "working", "running") else "idle" if s in ("idle", "done", "completed") else "waiting"

    def list(self) -> List[dict]:
        live = self.agents() or {}
        return [{"id": s["sid"], "title": s["title"], "folder": s["folder"], "folder_name": s["folder_name"], "updated": s["updated"],
                 "state": self._state(live[s["sid"]]) if s["sid"] in live else "idle",
                 "owner": "desktop" if s["sid"] in live else None} for s in claude_chat.desktop_sessions()]

    def locate(self, nid: str) -> Optional[str]:
        hits = glob.glob(os.path.join(claude_chat._projects_dir(), "*", f"{nid}.jsonl")) if re.fullmatch(r"[0-9a-fA-F-]{8,64}", nid) else []
        return hits[0] if hits else None

    def info(self, nid: str) -> Optional[dict]:
        path = self.locate(nid)
        m = claude_chat._session_meta(path) if path else None
        if m:
            return {"path": path, "folder": m["folder"], "title": m["title"], "updated": m["updated"]}
        s = self._saved(nid)
        return {"folder": WORKSPACE_ROOT, "title": s["title"] or "New conversation", "updated": s.get("updated", 0)} if s else None

    @staticmethod
    def _saved(nid: str) -> Optional[dict]:
        return next((s for s in claude_chat._state()["sessions"] if s.get("sid") == nid), None)

    def is_lumis(self, nid: str) -> bool:
        return self._saved(nid) is not None

    def owner(self, nid: str):
        rows = self.agents(max_age=1)
        if rows is None:
            return None
        return ("desktop", self._state(rows[nid])) if nid in rows else (None, "idle")

    def _command(self, nid: str, folder: str, title: str) -> List[str]:
        s, exe = self._saved(nid) or {}, claude_code.find_cli()
        if exe is None:
            raise SyncError("Claude Code isn't installed.", "signin")
        chat = s.get("backend") == "chat"
        edit = claude_chat.edit_enabled() and not chat and same_folder(folder, WORKSPACE_ROOT)
        there = self.locate(nid) is not None
        cmd = claude_chat.build_command(exe, claude_chat.pinned_model() or claude_chat.CHAT_DEFAULT, nid if there else None, chat,
                                        None if there else nid, claude_chat.NAME_PREFIX + title, edit)
        at = cmd.index("--output-format")
        cmd[at:at + 2] = ["--input-format", "stream-json", "--output-format", "stream-json", "--verbose",
                          "--include-partial-messages", "--replay-user-messages"]
        return cmd

    def _signed_in(self) -> None:
        """Asked before the first message: a signed-out CLI would write its error into the session."""
        if time.time() - Claude.signed_in_at < 600:
            return
        try:
            ok = bool(json.loads(self._cli("auth", "status") or "{}").get("loggedIn"))
        except (ValueError, AttributeError):
            ok = True                                       # an older CLI without the command: let it try
        if not ok:
            raise SyncError(self.signed_out, "signin")
        Claude.signed_in_at = time.time()

    def open(self, conv) -> ClaudeRunner:
        self._signed_in()
        first = self._command(conv.nid, conv.folder, conv.title)

        def make():
            now = self._command(conv.nid, conv.folder, conv.title)
            for flag in ("--session-id", "--resume", "-n"):  # started since: the same session either way
                if flag in now:
                    i = now.index(flag)
                    del now[i:i + 2]
            return now
        r = ClaudeRunner(conv, first, conv.folder, make)
        r.cmd = make()
        return r

    def create(self, folder: str, text: str):
        self._signed_in()
        nid = str(uuid.uuid4())
        if same_folder(folder, WORKSPACE_ROOT):
            claude_chat.add_session(nid, _short(text, 40))
        return nid, None

    def queue(self, nid, text, cid):
        raise SyncError(self.owned_text, "desktop")

    def queued(self, nid):
        return {}

    def unqueue(self, nid, qid):
        return False

    def open_in_app(self, nid: str, folder: str) -> str:
        rows = self.agents(max_age=1) or {}
        if nid in rows:
            return "It's already open in Claude on this PC."
        out = self._cli("--desktop", "--resume", nid, cwd=folder if os.path.isdir(folder) else None, timeout=25)
        return _short(out, 240) if out else "Claude didn't answer. Open Claude and pick the session there."
