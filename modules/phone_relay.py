"""
Phone notifications through ntfy (opt-in): Lumi pings your phone when you're away.

Turn on with LUMI_PHONE_NOTIFY=1 in .env and subscribe to the topic in the ntfy app.
  * When an agent run finishes (task_complete, task_failed, model_stalled, error) and you
    haven't touched the keyboard or mouse for IDLE_S (5 min).
  * When a tool is waiting for your approval and you're idle. For tools that may be
    "always allowed" (hitl_server.can_always_allow) the ping has Allow / Deny buttons;
    commands, file writes, mail, money and desktop tools are notify-only: answer at the PC.

Security:
  * The topic is the secret (anyone who knows it can read the pings and press the buttons).
    NTFY_TOPIC picks one; unset, or a guessable one like "lumi-agent", gets a random topic
    instead, saved in data/tasks/phone_relay.json and printed once at startup.
  * Pings carry the tool's name, never its arguments: ntfy.sh is plain text.
  * Buttons answer through ntfy itself (a reply topic Lumi polls only while a ping is open),
    so nothing on the PC is exposed to the internet. Each button holds a random single-use
    token for one request, which expires with it.
  * NTFY_SERVER (default https://ntfy.sh) and NTFY_TOKEN (bearer) for a self-hosted server.
"""

from __future__ import annotations

import json
import os
import re
import secrets
import threading
import time
from typing import Callable, Dict, Optional

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
STATE = os.path.join(ROOT, "data", "tasks", "phone_relay.json")
IDLE_S = 5 * 60
TOKEN_TTL_S = 15 * 60
POLL_S = 3.0
FINISH_REASONS = {"task_complete": "Done", "task_failed": "Failed", "model_stalled": "Stuck",
                  "error": "Error", "stagnant": "Stuck", "time_budget": "Out of time"}
WEAK_TOPICS = {"", "lumi", "lumi-agent", "lumiagent", "lumi_agent", "test"}
_REPLY_RE = re.compile(r"^(allow|deny) ([A-Za-z0-9_-]{16,64})$")


def enabled() -> bool:
    return os.environ.get("LUMI_PHONE_NOTIFY", "").strip().lower() in ("1", "true", "yes", "on")


def server_url() -> str:
    return (os.environ.get("NTFY_SERVER", "").strip() or "https://ntfy.sh").rstrip("/")


def topic(state_path: str = STATE) -> str:
    """NTFY_TOPIC if it's hard to guess, else a random one kept in data/tasks/."""
    chosen = os.environ.get("NTFY_TOPIC", "").strip()
    if chosen.lower() not in WEAK_TOPICS and len(chosen) >= 12:
        return chosen
    try:
        with open(state_path, "r", encoding="utf-8") as f:
            saved = json.load(f).get("topic")
        if isinstance(saved, str) and len(saved) >= 16:
            return saved
    except (OSError, ValueError):
        pass
    fresh = "lumi-" + secrets.token_urlsafe(18).replace("_", "x").replace("-", "y")
    os.makedirs(os.path.dirname(state_path), exist_ok=True)
    tmp = state_path + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump({"topic": fresh, "created": time.time()}, f)
    os.replace(tmp, state_path)
    return fresh


def idle_seconds() -> float:
    """Seconds since the last keyboard/mouse input (Windows); 0 if unknown."""
    try:
        import ctypes

        class LASTINPUTINFO(ctypes.Structure):
            _fields_ = [("cbSize", ctypes.c_uint), ("dwTime", ctypes.c_uint)]
        info = LASTINPUTINFO()
        info.cbSize = ctypes.sizeof(info)
        if ctypes.windll.user32.GetLastInputInfo(ctypes.byref(info)):
            return max(0, (ctypes.windll.kernel32.GetTickCount() - info.dwTime) & 0xFFFFFFFF) / 1000.0
    except Exception:
        pass
    return 0.0


class PhoneRelay:
    def __init__(self, topic_name: str, server: str = "", token: str = "",
                 post: Optional[Callable] = None, get: Optional[Callable] = None,
                 idle: Callable[[], float] = idle_seconds, resolve: Optional[Callable] = None,
                 can_answer: Optional[Callable[[str], bool]] = None, clock=time.time):
        self.topic = topic_name
        self.reply_topic = topic_name + "-reply"
        self.server = (server or server_url()).rstrip("/")
        self.token = token
        self._post = post or self._http_post
        self._get = get or self._http_get
        self.idle = idle
        self.clock = clock
        if resolve is None:
            from modules import hitl_server
            resolve = hitl_server.resolve_threadsafe
        if can_answer is None:
            from modules.hitl_server import can_always_allow as can_answer
        self.resolve = resolve
        self.can_answer = can_answer
        self._lock = threading.Lock()
        self._tokens: Dict[str, dict] = {}      # token -> {"id", "expires"}
        self._polling = False
        self._since = int(clock())

    # ── HTTP (requests; swapped out in tests) ────────────────────────
    def _headers(self) -> dict:
        return {"Authorization": f"Bearer {self.token}"} if self.token else {}

    def _http_post(self, url: str, payload: dict) -> None:
        import requests
        requests.post(url, json=payload, headers=self._headers(), timeout=10)

    def _http_get(self, url: str) -> str:
        import requests
        r = requests.get(url, headers=self._headers(), timeout=15)
        return r.text if r.ok else ""

    def _send(self, payload: dict) -> None:
        payload = {"topic": self.topic, **payload}
        threading.Thread(target=self._safe_post, args=(payload,), daemon=True).start()

    def _safe_post(self, payload: dict) -> None:
        try:
            self._post(self.server, payload)
        except Exception as e:
            print(f"[phone] ntfy push failed: {type(e).__name__}")

    def away(self) -> bool:
        return self.idle() >= IDLE_S

    # ── events ───────────────────────────────────────────────────────
    def on_feed_event(self, kind: str, data: dict) -> Optional[dict]:
        if kind != "run_finished" or data.get("reason") not in FINISH_REASONS or not self.away():
            return None
        label = FINISH_REASONS[data["reason"]]
        payload = {"title": f"Lumi: {label}", "message": (data.get("text") or label)[:300],
                   "tags": ["white_check_mark" if data["reason"] == "task_complete" else "warning"],
                   "priority": 3}
        self._send(payload)
        return payload

    def on_approval(self, payload: dict) -> Optional[dict]:
        kind = payload.get("type")
        if kind in ("approval_resolved", "approval_expired"):
            self.drop(payload.get("id"))
            return None
        if kind != "approval_request" or not payload.get("id") or not self.away():
            return None
        tool = str(payload.get("tool") or "a tool")
        push = {"title": "Lumi needs your OK", "tags": ["raising_hand"], "priority": 4}
        if self.can_answer(tool):
            allow, deny = self._new_token(payload["id"]), self._new_token(payload["id"])
            push["message"] = f"Allow '{tool}'? (expires in {TOKEN_TTL_S // 60} min)"
            url = f"{self.server}/{self.reply_topic}"
            push["actions"] = [
                {"action": "http", "label": "Allow", "url": url, "method": "POST", "body": f"allow {allow}", "clear": True},
                {"action": "http", "label": "Deny", "url": url, "method": "POST", "body": f"deny {deny}", "clear": True},
            ]
            self._start_polling()
        else:
            push["message"] = f"'{tool}' is waiting for your approval at the PC."
        self._send(push)
        return push

    # ── single-use tokens ────────────────────────────────────────────
    def _new_token(self, req_id: str) -> str:
        tok = secrets.token_urlsafe(24)
        with self._lock:
            self._tokens[tok] = {"id": req_id, "expires": self.clock() + TOKEN_TTL_S}
        return tok

    def drop(self, req_id) -> None:
        with self._lock:
            for tok in [t for t, v in self._tokens.items() if v["id"] == req_id]:
                del self._tokens[tok]

    def handle_reply(self, text: str) -> Optional[str]:
        """'allow <token>' / 'deny <token>' from the reply topic -> the decision applied, or None."""
        m = _REPLY_RE.match((text or "").strip())
        if not m:
            return None
        with self._lock:
            entry = self._tokens.pop(m.group(2), None)
            if entry is None or entry["expires"] < self.clock():
                return None
            # both buttons of a request die together
            for tok in [t for t, v in self._tokens.items() if v["id"] == entry["id"]]:
                del self._tokens[tok]
        decision = "approve" if m.group(1) == "allow" else "decline"
        self.resolve(entry["id"], decision)
        return decision

    def pending(self) -> int:
        now = self.clock()
        with self._lock:
            for tok in [t for t, v in self._tokens.items() if v["expires"] < now]:
                del self._tokens[tok]
            return len(self._tokens)

    def poll_once(self) -> int:
        """Read new replies (ntfy's poll API); returns how many were applied."""
        text = self._get(f"{self.server}/{self.reply_topic}/json?poll=1&since={self._since}")
        applied = 0
        for line in (text or "").splitlines():
            try:
                msg = json.loads(line)
            except ValueError:
                continue
            if msg.get("event") != "message":
                continue
            self._since = max(self._since, int(msg.get("time") or 0))
            if self.handle_reply(msg.get("message", "")):
                applied += 1
        return applied

    def _start_polling(self) -> None:
        with self._lock:
            if self._polling:
                return
            self._polling = True
        threading.Thread(target=self._poll_loop, name="phone-relay", daemon=True).start()

    def _poll_loop(self) -> None:
        try:
            while self.pending():
                try:
                    self.poll_once()
                except Exception:
                    pass
                time.sleep(POLL_S)
        finally:
            with self._lock:
                self._polling = False


_relay: Optional[PhoneRelay] = None


def install() -> Optional[PhoneRelay]:
    """Hook into the activity feed and the approval server when LUMI_PHONE_NOTIFY is on."""
    global _relay
    if not enabled() or _relay is not None:
        return _relay
    from modules import activity_feed, hitl_server
    _relay = PhoneRelay(topic(), token=os.environ.get("NTFY_TOKEN", "").strip())
    activity_feed.on_event(_relay.on_feed_event)
    hitl_server.add_observer(_relay.on_approval)
    print(f"[phone] ntfy pings on: subscribe to '{_relay.topic}' on {_relay.server} in the ntfy app.")
    return _relay
