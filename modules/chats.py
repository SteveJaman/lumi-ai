"""
Chats: as many separate conversations as you like, group chats, and projects that hold them.

- A **chat** has its own history. The open chat's messages are the live history (`signals.history`,
  saved to data/logs/chat_history.json), so chat, voice, the web app, Lumi Island and Discord all just
  work. Opening another chat stores the open one's messages in SQLite (`channel_history` in
  data/tasks/duet_tasks.db) and puts the other's in their place. Her long-term memory and mood are
  the same in all of them. A new chat names itself after your first message.
- A **group chat** has 2 to 5 members: Lumi, Lux and your own personas. Lumi + Lux is the usual Duo
  (modules/duo.py); any other mix takes turns in modules/group_chat.py.
- A **project** is a folder of chats with its own instructions (added to her prompt in every chat
  of the project) and its own agent team (modules/team.py).
- Any chat can have the **agent team** on: what you send goes to an orchestrator that plans the
  work, hands the parts to subagents and posts the answer back into that chat.

Not while she's answering: it would split her reply from your message. `!chat` in chat does the
same as the sidebar. Replaces the old #general / #research / #coding / #gaming channels; whatever
was in them is kept as ordinary chats.
"""

from __future__ import annotations

import asyncio
import json
import re
import secrets
import threading
import time
from typing import Dict, List, Optional, Tuple

from modules.injection import Injection
from modules.module import Module

FIRST = "general"                       # the first chat's id (it was the #general channel)
NEW_TITLE = "New chat"
MAX_TITLE = 80
MAX_INSTRUCTIONS = 6000
MAX_CHATS = 500
MAX_PROJECTS = 50
MIN_MEMBERS, MAX_MEMBERS = 2, 5
KEEP_STORED = 60                        # messages kept in a chat that isn't open (the archive has all)
_BUSY_FLAGS = ("AI_thinking", "AI_speaking", "agent_turn_active", "in_agent_turn")
BUSY_TEXT = "Wait until I've finished answering, then switch."

_lock = threading.RLock()
_store = None
_active: Optional[str] = None
_signals = None
_cursors: Dict[str, int] = {}           # chat id -> the last archive_id the memory reflection has seen


class ChatError(Exception):
    """A message for the user."""


def store():
    global _store
    from modules import duet_agent
    if duet_agent._agent is not None:
        return duet_agent._agent.store
    if _store is None:
        _store = duet_agent.Store()
    return _store


def reset_for_tests(s=None) -> None:
    global _store, _active, _signals
    _store, _active, _signals = s, None, None
    _cursors.clear()


# ----------------------------------------------------------------------------------------------
# reading
# ----------------------------------------------------------------------------------------------
def _chat(row) -> Optional[dict]:
    if row is None:
        return None
    d = dict(row)
    try:
        d["members"] = [str(m) for m in json.loads(d.get("members") or "[]")]
    except ValueError:
        d["members"] = []
    for k in ("titled", "team", "pinned"):
        d[k] = bool(d.get(k))
    d["title"] = d.get("title") or NEW_TITLE
    return d


def _project(row) -> Optional[dict]:
    if row is None:
        return None
    d = dict(row)
    try:
        d["team"] = json.loads(d.get("team") or "{}")
    except ValueError:
        d["team"] = {}
    return d


def get(cid: str) -> Optional[dict]:
    with store()._conn() as c:
        return _chat(c.execute("SELECT * FROM chats WHERE id = ?", (str(cid or ""),)).fetchone())


def project(pid: Optional[str]) -> Optional[dict]:
    if not pid:
        return None
    with store()._conn() as c:
        return _project(c.execute("SELECT * FROM projects WHERE id = ?", (str(pid),)).fetchone())


def active() -> str:
    """The open chat's id."""
    global _active
    if _active is None:
        try:
            cid = store().meta("chat_channel")
            _active = cid if cid and get(cid) else FIRST
        except Exception:
            return FIRST
    return _active


def open_chat() -> Optional[dict]:
    try:
        return get(active())
    except Exception:
        return None


def member_names() -> Dict[str, str]:
    names = {"lumi": "Lumi", "shadow": "Lux"}
    try:
        from modules import personas
        names.update({p["id"]: str(p.get("name") or p["id"]) for p in personas.custom_list()})
    except Exception:
        pass
    return names


def listing(private: bool = True) -> dict:
    """Every chat (newest first) and project. `private=False` (a phone) leaves out the projects'
    instructions and teams, which are only edited on this PC."""
    cur, names = active(), member_names()
    with store()._conn() as c:
        rows = [_chat(r) for r in c.execute("SELECT * FROM chats ORDER BY pinned DESC, updated DESC")]
        projs = [_project(r) for r in c.execute("SELECT * FROM projects ORDER BY updated DESC")]
    chats = [{"id": r["id"], "title": r["title"], "kind": r["kind"], "project_id": r["project_id"],
              "members": [{"id": m, "name": names[m]} for m in r["members"] if m in names],
              "team": r["team"], "pinned": r["pinned"], "updated": r["updated"],
              "active": r["id"] == cur} for r in rows]
    projects = [{k: p[k] for k in (("id", "name", "instructions", "team", "updated") if private
                                   else ("id", "name", "updated"))} for p in projs]
    return {"active": cur, "chats": chats, "projects": projects}


def recent(signals, count: int = 3) -> List[dict]:
    """The chats used last with the start of their newest message, for Home on this PC only."""
    names, out = member_names(), []
    for ch in sorted(listing()["chats"], key=lambda c: c["updated"] or 0, reverse=True)[:count]:
        messages = list(signals.history) if ch["active"] and signals is not None else store().channel_history(ch["id"])
        last = next((m for m in reversed(messages) if isinstance(m, dict) and m.get("role") in ("user", "assistant")
                     and isinstance(m.get("content"), str) and m["content"].strip()), None)
        who = "You" if last and last["role"] == "user" else names.get((last or {}).get("speaker") or "lumi", "Lumi")
        out.append({**ch, "preview": {"who": who, "text": " ".join(last["content"].split())[:160]} if last else None})
    return out


def busy(signals) -> bool:
    if any(getattr(signals, f, False) for f in _BUSY_FLAGS):
        return True
    try:
        from modules import group_chat
        return group_chat.running()
    except Exception:
        return False


def group_members() -> List[str]:
    """The open chat's members when it is a group other than Lumi + Lux (that one is Duo)."""
    ch = open_chat()
    if not ch or ch["kind"] != "group":
        return []
    names = member_names()
    members = [m for m in ch["members"] if m in names]
    return members if len(members) >= MIN_MEMBERS and set(members) != {"lumi", "shadow"} else []


# ----------------------------------------------------------------------------------------------
# changing
# ----------------------------------------------------------------------------------------------
def _push() -> None:
    """Tell every open web app and Island that the list (or the open chat) changed."""
    from modules import office_rooms
    office_rooms.changed()
    b = getattr(_signals, "broadcast_event", None)
    if callable(b):
        try:
            b("chats_update", {"active": active()})
        except Exception:
            pass
    try:
        from modules import hitl_server
        hitl_server.broadcast_threadsafe({"type": "chats_update", "active": active()})
    except Exception:
        pass


def _clean(text, limit: int) -> str:
    return re.sub(r"\s+", " ", str(text or "")).strip()[:limit]


def _set(cid: str, **fields) -> None:
    cols = ", ".join(f"{k} = ?" for k in fields)
    s = store()
    with s._lock, s._conn() as c:
        c.execute(f"UPDATE chats SET {cols} WHERE id = ?", [*fields.values(), cid])


def _who_now() -> str:
    try:
        from modules import personas
        return personas.mode()
    except Exception:
        return ""


def _apply_who(ch: dict, default: str = "") -> None:
    """Who answers in this chat: its members, or whoever had it when you left it."""
    names = member_names()
    if ch["kind"] == "group":
        members = [m for m in ch["members"] if m in names]
        who = "duo" if set(members) == {"lumi", "shadow"} else (members[0] if members else "lumi")
    else:
        who = ch.get("who") or default
    if not who or who == _who_now():
        return
    try:
        from modules import personas
        personas.set_active(who if who in names or who == "duo" else "lumi")
    except Exception as e:
        print(f"\033[90m[Chats] couldn't bring {who} in: {e}\033[0m")


def _last_archived(history) -> int:
    return max((int(m.get("archive_id") or 0) for m in history if isinstance(m, dict)), default=0)


def _swap(signals, target: str, keep_current: bool = True) -> None:
    """Store the open chat and make `target` the live history. Callers hold the lock."""
    global _active
    s, cur = store(), active()
    if keep_current:
        s.save_channel_history(cur, list(signals.history))
        old = get(cur)
        if old and old["kind"] != "group":
            _set(cur, who=_who_now())
    ch, was = get(target), get(cur)
    messages = s.channel_history(target)
    if _cursor(target) is None:
        _cursors[target] = _last_archived(messages)
    s.set_meta("chat_channel", target)
    _active = target                       # before the history: its listeners and the archive ask
    signals.history = messages
    _apply_who(ch, default="lumi" if was and was["kind"] == "group" else "")   # the group stays in its chat
    try:
        signals.save_history()
    except Exception:
        pass
    # A "New chat" you never wrote in or set up isn't kept in the list.
    if (keep_current and was and was["kind"] == "chat" and not was["project_id"] and not was["team"]
            and not was["titled"] and not was["pinned"] and not s.channel_history(cur)):
        with s._lock, s._conn() as c:
            c.execute("DELETE FROM channel_history WHERE channel = ?", (cur,))
            c.execute("DELETE FROM chats WHERE id = ?", (cur,))
            c.execute("DELETE FROM channels WHERE name = ?", (cur,))


def switch(signals, cid, force: bool = False) -> Tuple[bool, str]:
    """Open another chat."""
    with _lock:
        ch = get(cid)
        if ch is None:
            return False, "That chat isn't there any more."
        if ch["id"] == active():
            return True, f"“{ch['title']}” is already open."
        if not force and busy(signals):
            return False, BUSY_TEXT
        _swap(signals, ch["id"])
    _push()
    print(f"\033[90m[Chats] opened {ch['title']!r}\033[0m")
    return True, f"Opened “{ch['title']}”."


def _check_members(members) -> List[str]:
    names, out = member_names(), []
    for m in members or []:
        m = str(m)
        if m not in names:
            raise ChatError("One of those personas doesn't exist any more.")
        if m not in out:
            out.append(m)
    if not MIN_MEMBERS <= len(out) <= MAX_MEMBERS:
        raise ChatError(f"A group chat needs {MIN_MEMBERS} to {MAX_MEMBERS} members.")
    return out


def create(signals, kind: str = "chat", members=None, project_id: Optional[str] = None,
           title: str = "", team: bool = False, force: bool = False) -> dict:
    """Make a chat and open it. An untouched "New chat" of the same sort is reused."""
    kind = "group" if kind == "group" else "chat"
    members = _check_members(members) if kind == "group" else []
    project_id = str(project_id) if project_id else None
    if project_id and project(project_id) is None:
        raise ChatError("That project isn't there any more.")
    title = _clean(title, MAX_TITLE)
    with _lock:
        if not force and busy(signals):
            raise ChatError(BUSY_TEXT)
        cur = open_chat()
        if (cur and not title and kind == "chat" and cur["kind"] == "chat" and not cur["titled"]
                and cur["project_id"] == project_id and not list(signals.history)):
            if cur["team"] != bool(team):
                _set(cur["id"], team=int(bool(team)))
                _push()
            return get(cur["id"])
        s, now, cid = store(), time.time(), "c_" + secrets.token_hex(6)
        if not title and kind == "group":
            names = member_names()
            title = ", ".join(names[m] for m in members)
        with s._lock, s._conn() as c:
            if c.execute("SELECT COUNT(*) FROM chats").fetchone()[0] >= MAX_CHATS:
                raise ChatError(f"You have {MAX_CHATS} chats. Delete some first.")
            c.execute("INSERT INTO channels(name, created) VALUES (?, ?)", (cid, now))
            c.execute("INSERT INTO chats(id, title, titled, kind, project_id, members, team, created, updated)"
                      " VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)",
                      (cid, title, int(bool(title)), kind, project_id, json.dumps(members),
                       int(bool(team)), now, now))
        _swap(signals, cid)
    _push()
    return get(cid)


def edit(cid: str, **changes) -> dict:
    """title, project_id (None moves it out), pinned, team, members (group chats)."""
    with _lock:
        ch = get(cid)
        if ch is None:
            raise ChatError("That chat isn't there any more.")
        out = {}
        if "title" in changes:
            title = _clean(changes["title"], MAX_TITLE)
            if not title:
                raise ChatError("Give the chat a name.")
            out.update(title=title, titled=1)
        if "project_id" in changes:
            pid = changes["project_id"] or None
            if pid and project(pid) is None:
                raise ChatError("That project isn't there any more.")
            out["project_id"] = pid
        for k in ("pinned", "team"):
            if k in changes:
                out[k] = int(bool(changes[k]))
        if "members" in changes:
            if ch["kind"] != "group":
                raise ChatError("Only a group chat has members.")
            out["members"] = json.dumps(_check_members(changes["members"]))
        if out:
            _set(cid, **out)
        ch = get(cid)
        if "members" in out and cid == active():
            _apply_who(ch)
    _push()
    return ch


def delete(signals, cid: str) -> str:
    """Delete a chat and its messages for good. Memories she made from it stay."""
    with _lock:
        ch = get(cid)
        if ch is None:
            raise ChatError("That chat isn't there any more.")
        if cid == active():
            if busy(signals):
                raise ChatError("Wait until I've finished answering, then delete it.")
            with store()._conn() as c:
                row = c.execute("SELECT id FROM chats WHERE id != ? ORDER BY updated DESC LIMIT 1", (cid,)).fetchone()
            if row:
                _swap(signals, row["id"], keep_current=False)
            else:                                  # the last one: leave a fresh chat behind
                _set(cid, titled=1)
                signals.history = []
                create(signals)
        from modules import team
        team.forget(cid)
        s = store()
        with s._lock, s._conn() as c:
            c.execute("DELETE FROM channel_history WHERE channel = ?", (cid,))
            c.execute("DELETE FROM chats WHERE id = ?", (cid,))
            c.execute("DELETE FROM channels WHERE name = ?", (cid,))
        _cursors.pop(cid, None)
        try:
            from modules import chat_archive
            chat_archive.forget(cid)
        except Exception as e:
            print(f"\033[90m[Chats] archive not cleared: {e}\033[0m")
    _push()
    return f"Deleted “{ch['title']}”."


def save_project(pid: Optional[str] = None, name=None, instructions=None, team=None) -> dict:
    """Make a project (no pid) or change one."""
    from modules import team as team_mod
    with _lock:
        old = project(pid) if pid else None
        if pid and old is None:
            raise ChatError("That project isn't there any more.")
        name = _clean(name, MAX_TITLE) if name is not None else (old or {}).get("name", "")
        if not name:
            raise ChatError("Give the project a name.")
        instructions = (str(instructions).strip()[:MAX_INSTRUCTIONS] if instructions is not None
                        else (old or {}).get("instructions", ""))
        roster = team_mod.clean_config(team if team is not None else (old or {}).get("team"))
        s, now = store(), time.time()
        with s._lock, s._conn() as c:
            if old:
                c.execute("UPDATE projects SET name = ?, instructions = ?, team = ?, updated = ? WHERE id = ?",
                          (name, instructions, json.dumps(roster, ensure_ascii=False), now, pid))
            else:
                if c.execute("SELECT COUNT(*) FROM projects").fetchone()[0] >= MAX_PROJECTS:
                    raise ChatError(f"You have {MAX_PROJECTS} projects. Delete some first.")
                pid = "p_" + secrets.token_hex(6)
                c.execute("INSERT INTO projects(id, name, instructions, team, created, updated)"
                          " VALUES (?, ?, ?, ?, ?, ?)",
                          (pid, name, instructions, json.dumps(roster, ensure_ascii=False), now, now))
    _push()
    return project(pid)


def delete_project(pid: str) -> str:
    """Delete the folder. Its chats are kept, outside any project."""
    p = project(pid)
    if p is None:
        raise ChatError("That project isn't there any more.")
    s = store()
    with _lock, s._lock, s._conn() as c:
        c.execute("UPDATE chats SET project_id = NULL WHERE project_id = ?", (pid,))
        c.execute("DELETE FROM projects WHERE id = ?", (pid,))
    _push()
    return f"Deleted the project “{p['name']}”. Its chats are still in your list."


def post(signals, cid: str, entry: dict) -> bool:
    """Add a message to a chat, open or not (a finished team run). False if the chat is gone."""
    with _lock:
        if get(cid) is None:
            return False
        if cid == active() and signals is not None:
            signals.history.append(entry)
            try:
                signals.save_history()
            except Exception:
                pass
        else:
            from modules import chat_archive
            chat_archive.record([entry], channel=cid)
            s = store()
            s.save_channel_history(cid, (s.channel_history(cid) + [entry])[-KEEP_STORED:])
        _set(cid, updated=time.time())
    _push()
    return True


# ----------------------------------------------------------------------------------------------
# names from the first message; what the memory reflection has read
# ----------------------------------------------------------------------------------------------
_GREETING = re.compile(r"^(?:(?:hey|hi|hello|yo|ok|okay)\b[\s,!.]*)?(?:(?:lumi|lux)\b[\s,!.:]*)?", re.I)


def title_from(text: str) -> str:
    """A short name for a chat from its first message; "" for a command or nothing useful."""
    t = re.sub(r"```.*?```", " code ", str(text or ""), flags=re.S)
    t = re.sub(r"https?://(?:www\.)?([^/\s]+)\S*", r"\1", t)
    t = _clean(t, 400)
    if not t or t.startswith("!"):
        return ""
    t = _GREETING.sub("", t, count=1).strip() or t
    t = re.split(r"(?<=[.!?])\s", t)[0].rstrip(".!,;: ")
    if len(t) > 46:
        t = t[:46].rsplit(" ", 1)[0].rstrip(".,;: ") + "…"
    return t[:1].upper() + t[1:]


def _on_history(kind, _start, msgs) -> None:
    if kind != "append":
        return
    said = [m for m in msgs if isinstance(m, dict) and m.get("role") in ("user", "assistant")
            and m.get("source") != "command" and not m.get("hidden")]
    if not said:
        return
    try:
        ch = open_chat()
        if ch is None:
            return
        fields = {"updated": time.time()}
        if not ch["titled"]:
            title = next((t for m in said if m["role"] == "user" for t in [title_from(m.get("content"))] if t), "")
            if title:
                fields.update(title=title, titled=1)
        _set(ch["id"], **fields)
        if "title" in fields:
            _push()
    except Exception as e:
        print(f"\033[90m[Chats] not updated: {e}\033[0m")


def install(signals) -> None:
    """Follow the live history: chats name themselves and move to the top when used."""
    global _signals
    _signals = signals
    add = getattr(signals, "add_history_listener", None)
    if callable(add):
        add(_on_history)


def _cursor(cid: str) -> Optional[int]:
    """The last message of this chat the memory reflection has read. Kept over a restart: what you said right before closing Lumi
    used to count as read."""
    if cid not in _cursors:
        try:
            kept = store().meta(f"reflected:{cid}")
            if kept is not None:
                _cursors[cid] = int(kept)
        except Exception:
            return None
    return _cursors.get(cid)


def reflected(history) -> Optional[int]:
    """How many of the open chat's messages the memory reflection has read; None when unknown."""
    mark = _cursor(active())
    if mark is None or (history and not _last_archived(history)):      # no archive: nothing to go by
        return None
    n = 0
    for i, m in enumerate(history):
        if isinstance(m, dict) and m.get("archive_id") and int(m["archive_id"]) <= mark:
            n = i + 1
    return n


def snapshot(signals) -> Tuple[str, list]:
    """(the open chat's id, a copy of its messages), never half of one chat and half of another."""
    with _lock:
        return active(), list(signals.history)


def mark_reflected(cid: str, history) -> None:
    last = _last_archived(history)
    if last:
        _cursors[cid] = max(last, _cursor(cid) or 0)
        try:
            store().set_meta(f"reflected:{cid}", _cursors[cid])
        except Exception as e:
            print(f"[Chats] couldn't keep how far memory has read: {type(e).__name__}")


# ----------------------------------------------------------------------------------------------
# her prompt
# ----------------------------------------------------------------------------------------------
def prompt_text() -> str:
    ch = open_chat()
    if not ch:
        return ""
    parts = []
    p = project(ch["project_id"])
    if p:
        body = p["instructions"] or "(no instructions yet)"
        parts.append(f"=== PROJECT: {p['name']} ===\nThis chat belongs to a project of the user's. Their "
                     f"instructions for it:\n{body}\n=== END PROJECT ===")
    if group_members():
        from modules import group_chat
        parts.append(group_chat.prompt_block(group_members(), _who_now()))
    return "\n\n".join(parts)


class ChatContext(Module):
    """Adds the open chat's project instructions and group members to her chat prompt."""

    def __init__(self, signals, enabled=True):
        super().__init__(signals, enabled)
        install(signals)

    def get_prompt_injection(self):
        return Injection(prompt_text(), 60)


# ----------------------------------------------------------------------------------------------
# !chat
# ----------------------------------------------------------------------------------------------
def command(signals, arg: str) -> str:
    """!chat lists your chats; !chat new [name]; !chat <name> opens one."""
    arg = arg.strip()
    hist = signals.history
    if arg and hist and isinstance(hist[-1], dict) and str(hist[-1].get("content", "")).lower().startswith("!chat"):
        hist.pop()                             # the command stays out of both chats
    got = listing()["chats"]
    if not arg:
        return ("Your chats: " + " · ".join(f"[{c['title']}]" if c["active"] else c["title"] for c in got[:12])
                + ". `!chat <name>` opens one, `!chat new` starts one.")
    m = re.match(r"new\b\s*(.*)$", arg, re.I)
    if m:
        try:
            return f"Started “{create(signals, title=m.group(1), force=True)['title']}”."
        except ChatError as e:
            return str(e)
    want = arg.lstrip("#").lower()
    hit = ([c for c in got if c["title"].lower() == want] or [c for c in got if want in c["title"].lower()])
    if not hit:
        return f"No chat called “{arg}”. `!chat` lists them."
    return switch(signals, hit[0]["id"], force=True)[1]


# ----------------------------------------------------------------------------------------------
# web app and Lumi Island
# ----------------------------------------------------------------------------------------------
PHONE_ACTIONS = ("open", "new")               # the phone picks or starts a chat; the rest is this PC's


def act(signals, data: dict, local: bool = True) -> str:
    """One change from the sidebar: {"action", "id", ...}. Raises ChatError."""
    action = str(data.get("action") or "")
    if not local and (action not in PHONE_ACTIONS or data.get("team")):
        raise ChatError("That can only be changed on this PC.")
    cid = str(data.get("id") or "")
    if action == "open":
        ok, msg = switch(signals, cid)
        if not ok:
            raise ChatError(msg)
        return msg
    if action == "new":
        create(signals, kind=str(data.get("kind") or "chat"), members=data.get("members"),
               project_id=data.get("project_id"), title=data.get("title") or "", team=bool(data.get("team")))
        return "Started a new chat."
    if action == "edit":
        fields = {k: data[k] for k in ("title", "project_id", "pinned", "team", "members") if k in data}
        edit(cid, **fields)
        return "Saved."
    if action == "delete":
        return delete(signals, cid)
    if action == "project_save":
        p = save_project(cid or None, data.get("name"), data.get("instructions"), data.get("team"))
        return p["id"]
    if action == "project_delete":
        return delete_project(cid)
    if action == "run":
        from modules import team
        return team.start(signals, active(), str(data.get("text") or ""))
    raise ChatError("Unknown action.")


def register(router, server) -> None:
    """GET /api/chats, POST /api/chats {action, ...}. Logged in, CSRF on changes. A phone may list
    chats, open one and start one."""
    from aiohttp import web
    from modules.socketIO import _json_error

    def payload(local: bool) -> dict:
        out = listing(private=local)
        if local:
            from modules import team
            out["run"] = team.latest(out["active"])
            out["roles"] = team.public_roles()
            out["people"] = [{"id": k, "name": v} for k, v in member_names().items()]
        return out

    async def get_list(request):
        if not server._current_user(request):
            return _json_error(401, "Not logged in.")
        loop = asyncio.get_running_loop()
        return web.json_response(await loop.run_in_executor(None, payload, bool(server._is_local(request))))

    async def get_recent(request):
        if not server._current_user(request):
            return _json_error(401, "Not logged in.")
        if not server._is_local(request):              # a phone gets the titles from /api/chats
            return _json_error(403, "Message previews are only shown on this PC.")
        return web.json_response({"chats": await asyncio.get_running_loop().run_in_executor(None, recent, server.signals)},
                                 headers={"Cache-Control": "no-store"})

    async def post_action(request):
        if not server._origin_ok(request):
            return _json_error(403, "Bad origin.")
        if not server._current_user(request):
            return _json_error(401, "Not logged in.")
        try:
            body = await request.json()
        except Exception:
            body = {}
        body = body if isinstance(body, dict) else {}
        ok, why = server._require_csrf(request, body)
        if not ok:
            return _json_error(403, why)
        local, loop = bool(server._is_local(request)), asyncio.get_running_loop()
        try:
            msg = await loop.run_in_executor(None, act, server.signals, body, local)
        except ChatError as e:
            return _json_error(409 if "Wait" in str(e) else 400, str(e))
        return web.json_response({"ok": True, "message": msg,
                                  **await loop.run_in_executor(None, payload, local)})

    async def get_thinking(request):
        """What a team run's agents thought (modules/team.py), on this PC only."""
        if not server._current_user(request):
            return _json_error(401, "Not logged in.")
        if not server._is_local(request):
            return _json_error(403, "That can only be seen on this PC.")
        from modules import team
        try:
            tid = int(request.query.get("id", ""))
        except ValueError:
            return _json_error(400, "id must be a run's number.")
        got = await asyncio.get_running_loop().run_in_executor(None, team.thoughts, tid)
        if got is None:
            return _json_error(404, "That run isn't kept any more.")
        return web.json_response({"id": tid, "thoughts": got, "steps": team.step_results(tid)})

    from modules import team as team_mod
    team_mod.on_thought(lambda p: server._emit_room_threadsafe("host", "team_thought", p))
    router.add_get("/api/chats/thinking", get_thinking)
    router.add_get("/api/chats", get_list)
    router.add_get("/api/chats/recent", get_recent)
    router.add_post("/api/chats", post_action)


def install_island(signals) -> None:
    """chats (list) and chat_open / chat_new for Lumi Island's chat tab."""
    from modules import hitl_server

    async def list_h(ws, data):
        await hitl_server.send(ws, {"type": "chats", "id": data.get("id"), **listing(private=False)})

    def changing(action):
        async def handler(ws, data):
            body = {"action": action, "id": data.get("chat")}
            ok = True
            try:
                msg = await asyncio.get_running_loop().run_in_executor(None, act, signals, body, False)
            except ChatError as e:
                ok, msg = False, str(e)
            await hitl_server.send(ws, {"type": "chat_ack", "id": data.get("id"), "ok": ok, "message": msg,
                                        **listing(private=False)})
        return handler

    hitl_server.register_handler("chats", list_h)
    hitl_server.register_handler("chat_open", changing("open"))
    hitl_server.register_handler("chat_new", changing("new"))
