"""Personas: who is in Lumi's chat.

- Lumi: her profile in config/lumi.yaml, edited on the Characters page's Lumi tab (shown here read only).
- Lux: LUX.md (who she is) and LUX_LORE.md (her past), editable here. LUX.md's
  `## Duo Pacing` settings are kept as they are when it is saved.
- Your own: data/tasks/personas.json. Each one has a name, a one-line tagline, an accent
  colour, a personality (her system prompt), a backstory and an optional Fish voice.

Who answers in the chat: "lumi", "duo" (Lumi and Lux, modules/duo.py), "shadow" (Lux) or
the id of one of yours. A persona of yours takes over chat turns the way Lux does (same
router-picked model, only the system prompt changes); agent mode stays Lumi. Duo is Lumi and
Lux only. Switching to Lumi, Duo or Lux (here, `!lux_on`, the Island) turns yours off.

Web: GET /api/personas, POST /api/personas (add), POST /api/personas/{id} (save),
DELETE /api/personas/{id}, POST /api/personas/active {id}. Host only (not in the remote
allowlist), logged in, same origin, CSRF.
"""

from __future__ import annotations

import json
import os
import re
import secrets
import threading
import time
from typing import Any, Dict, List, Optional

from constants import DATA_ROOT, WORKSPACE_ROOT

STORE_PATH = os.path.join(DATA_ROOT, "tasks", "personas.json")
MAX_CUSTOM = 24
LIMITS = {"name": 40, "tagline": 140, "personality": 8000, "backstory": 8000, "voice": 120}
COLOR = re.compile(r"^#[0-9a-fA-F]{6}$")
DEFAULT_COLOR = "#9d8cff"
BUILTIN_IDS = ("lumi", "shadow")
MODES = ("lumi", "duo", "shadow")
_RESERVED = {"lumi", "lux", "duo", "shadow", "both", "user", "you", "system", "assistant"}
_PACING = re.compile(r"(?ms)^##\s+(?:Duo Pacing|Prosody)\s*$.*?(?=^##\s|\Z)")   # settings blocks


def _settings_blocks(text: str) -> str:
    """LUX.md's settings sections (## Duo Pacing, ## Prosody), kept as they are on save."""
    return "\n\n".join(m.group(0).strip() for m in _PACING.finditer(text or ""))

_lock = threading.Lock()


# ---- store ----
def _load() -> Dict[str, Any]:
    try:
        with open(STORE_PATH, encoding="utf-8") as f:
            data = json.load(f)
    except (OSError, ValueError):
        data = {}
    if not isinstance(data, dict):
        data = {}
    custom = [p for p in data.get("custom") or [] if isinstance(p, dict) and p.get("id")]
    return {"active": str(data.get("active") or ""), "custom": custom}


def _save(data: Dict[str, Any]) -> None:
    os.makedirs(os.path.dirname(STORE_PATH), exist_ok=True)
    tmp = STORE_PATH + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(data, f, indent=2, ensure_ascii=False)
    os.replace(tmp, STORE_PATH)


def _write_text(path: str, text: str) -> None:
    """Atomic write that keeps the file's own line endings (CRLF on a Windows checkout)."""
    try:
        with open(path, encoding="utf-8", newline="") as f:
            eol = "\r\n" if "\r\n" in f.read() else "\n"
    except OSError:
        eol = "\n"
    tmp = path + ".tmp"
    with open(tmp, "w", encoding="utf-8", newline="") as f:
        f.write(text.replace("\r\n", "\n").replace("\n", eol))
    os.replace(tmp, path)


def _read(path: str) -> str:
    try:
        with open(path, encoding="utf-8") as f:
            return f.read()
    except OSError:
        return ""


def custom_list() -> List[Dict[str, Any]]:
    return _load()["custom"]


def get(pid: str) -> Optional[Dict[str, Any]]:
    return next((p for p in custom_list() if p.get("id") == pid), None)


# ---- who is talking ----
def active_custom() -> Optional[Dict[str, Any]]:
    """Your persona that has the chat, or None (Lumi, Duo or Lux has it)."""
    if os.environ.get("LUMI_PERSONAS", "1") == "0":
        return None
    from modules import shadow
    if shadow.active() or shadow.duo_on():
        return None
    pid = _load()["active"]
    return get(pid) if pid else None


def mode() -> str:
    """lumi / duo / shadow, or your persona's id."""
    p = active_custom()
    if p:
        return p["id"]
    from modules import shadow
    return shadow.mode()


def mode_for_status() -> str:
    """The one chat-mode value /api/status reports: your persona's id if it has the chat,
    else lumi / duo / shadow. Read only; same resolution as mode()."""
    return mode()


def reply_speaker() -> str:
    """The `speaker` a chat reply's history entry gets: "shadow" for Lux, your persona's id, or ""."""
    from modules import shadow
    if shadow.active():
        return "shadow"
    p = active_custom()
    return p["id"] if p else ""


def face(speaker: str) -> Dict[str, Any]:
    """For a client that draws the chat (the Island): your persona's name and colour by its
    speaker id; {} for Lumi, Lux or an id that no longer exists."""
    p = get(speaker) if speaker and speaker != "shadow" else None
    if not p:
        return {}
    return {"speaker_name": str(p.get("name") or "")[:40], "speaker_color": str(p.get("color") or "")}


def speaker_name(speaker: str, default: str = "Lumi") -> str:
    if speaker == "shadow":
        return "Lux"
    p = get(speaker) if speaker else None
    return p["name"] if p else default


def set_active(pid: str) -> str:
    """Hand the chat to lumi / duo / shadow (Lux) or one of yours."""
    from modules import shadow
    pid = str(pid or "").strip()
    if pid in MODES:
        with _lock:
            data = _load()
            data["active"] = ""
            _save(data)
        shadow.set_mode(pid)
        return {"lumi": "Just Lumi.", "duo": "Lumi and Lux are both here.", "shadow": "Lux has the mic."}[pid]
    p = get(pid)
    if not p:
        raise ValueError("There's no persona with that id.")
    shadow.set_mode("lumi")
    with _lock:
        data = _load()
        data["active"] = pid
        _save(data)
    return f"{p['name']} has the chat."


# ---- prompts ----
def custom_prompt(p: Dict[str, Any], host_name: str) -> str:
    host = host_name or "the user"
    name = p.get("name") or "Persona"
    head = f"You are {name}." + (f" {p['tagline']}" if p.get("tagline") else "")
    body = (p.get("personality") or "").strip() or "Be yourself: friendly, curious and brief."
    return (f"{head}\n\n{body}".replace("{host}", host).strip()
            + f"\n\nYou are talking with {host}. Messages from them are labelled as theirs; "
              f"reply only as {name}, in first person. You are not Lumi or Lux.")


def backstory_block(p: Dict[str, Any], host_name: str) -> str:
    body = (p.get("backstory") or "").replace("{host}", host_name or "the user").strip()
    return f"=== YOUR PAST (facts about you; tell it in your own words) ===\n{body}\n=== END YOUR PAST ===" if body else ""


def voice_for_active() -> str:
    p = active_custom()
    return str(p.get("voice") or "") if p else ""


# ---- editing ----
def _clean(body: Dict[str, Any], partial: bool) -> Dict[str, Any]:
    out: Dict[str, Any] = {}
    for key, cap in LIMITS.items():
        if key not in body:
            continue
        val = body[key]
        if not isinstance(val, str):
            raise ValueError(f"{key} must be text.")
        val = val.replace("\r\n", "\n").strip()
        if len(val) > cap:
            raise ValueError(f"{key} is too long ({cap} characters max).")
        out[key] = val
    if "color" in body:
        if not isinstance(body["color"], str) or not COLOR.match(body["color"]):
            raise ValueError("color must look like #a1b2c3.")
        out["color"] = body["color"].lower()
    if "name" in out or not partial:
        name = out.get("name", "")
        if not name:
            raise ValueError("Give her a name.")
        if name.lower() in _RESERVED:
            raise ValueError(f"{name} is taken; pick another name.")
    return out


def create(body: Dict[str, Any]) -> Dict[str, Any]:
    fields = _clean(body, partial=False)
    with _lock:
        data = _load()
        if len(data["custom"]) >= MAX_CUSTOM:
            raise ValueError(f"That's the limit ({MAX_CUSTOM} personas). Delete one first.")
        if any(p["name"].lower() == fields["name"].lower() for p in data["custom"]):
            raise ValueError("You already have a persona with that name.")
        p = {"id": "p_" + secrets.token_hex(4), "name": fields["name"], "tagline": "",
             "color": DEFAULT_COLOR, "personality": "", "backstory": "", "voice": "",
             "created": int(time.time())}
        p.update(fields)
        data["custom"].append(p)
        _save(data)
    return p


def update(pid: str, body: Dict[str, Any]) -> Dict[str, Any]:
    if pid == "shadow":
        return save_lux(body)
    if pid == "lumi":
        raise ValueError("Lumi is edited on her own tab of the Characters page.")
    fields = _clean(body, partial=True)
    with _lock:
        data = _load()
        p = next((x for x in data["custom"] if x["id"] == pid), None)
        if not p:
            raise ValueError("There's no persona with that id.")
        if "name" in fields and any(x is not p and x["name"].lower() == fields["name"].lower()
                                    for x in data["custom"]):
            raise ValueError("You already have a persona with that name.")
        p.update(fields)
        _save(data)
    return p


def delete(pid: str) -> str:
    if pid in BUILTIN_IDS:
        raise ValueError("Lumi and Lux can't be deleted.")
    with _lock:
        data = _load()
        p = next((x for x in data["custom"] if x["id"] == pid), None)
        if not p:
            raise ValueError("There's no persona with that id.")
        data["custom"] = [x for x in data["custom"] if x["id"] != pid]
        if data["active"] == pid:
            data["active"] = ""
        _save(data)
    return f"{p['name']} was deleted."


def save_lux(body: Dict[str, Any]) -> Dict[str, Any]:
    """Lux's personality (LUX.md, keeping its Duo Pacing section), past (LUX_LORE.md), voice."""
    from modules import shadow
    for key in ("personality", "backstory", "voice"):
        if key in body and not isinstance(body[key], str):
            raise ValueError(f"{key} must be text.")
    with _lock:
        if "personality" in body:
            text = body["personality"].replace("\r\n", "\n").strip()
            if not text:
                raise ValueError("Lux needs a personality.")
            if len(text) > LIMITS["personality"]:
                raise ValueError(f"personality is too long ({LIMITS['personality']} characters max).")
            pacing = _settings_blocks(_read(shadow.PERSONA_PATH))
            text = _PACING.sub("", text).strip()
            _write_text(shadow.PERSONA_PATH, text + "\n" + ("\n" + pacing + "\n" if pacing else ""))
        if "backstory" in body:
            lore = body["backstory"].replace("\r\n", "\n").strip()
            if len(lore) > LIMITS["backstory"]:
                raise ValueError(f"backstory is too long ({LIMITS['backstory']} characters max).")
            _write_text(shadow.LORE_PATH, lore + "\n")
    if "voice" in body:
        shadow.set_voice(body["voice"])
    return lux()


# ---- Lux's profile: LUX.md in sections (the Lumi profile page's Lux tab) ----
PROFILE_LIMITS = {"sections": 20, "title": 80, "body": 6000, "total": 30000}
_HEAD = re.compile(r"(?m)^##\s+(.+?)\s*$")


def lux_profile() -> Dict[str, Any]:
    """LUX.md as {intro, sections: [{title, body}], pacing}, with her backstory and voice.
    `pacing` is the `## Duo Pacing` settings block, kept as is."""
    from modules import shadow
    text = _read(shadow.PERSONA_PATH).replace("\r\n", "\n")
    text = re.sub(r"^#\s+[^\n]*\n", "", text.lstrip(), count=1)          # the "# Lux" title
    heads = list(_HEAD.finditer(text))
    intro = text[:heads[0].start()] if heads else text
    sections, pacing = [], ""
    for i, h in enumerate(heads):
        body = text[h.end():heads[i + 1].start() if i + 1 < len(heads) else len(text)].strip("\n")
        if h.group(1).strip().lower() == "duo pacing":
            pacing = body.strip()
        else:
            sections.append({"title": h.group(1).strip(), "body": body.rstrip()})
    return {"intro": intro.strip(), "sections": sections, "pacing": pacing,
            "backstory": _read(shadow.LORE_PATH).strip(), "voice": shadow.voice_id()}


def save_lux_profile(body: Dict[str, Any]) -> Dict[str, Any]:
    """Write LUX.md back from {intro, sections}; her Duo Pacing block stays as it is on disk.
    backstory and voice are saved too when given."""
    from modules import shadow
    intro = body.get("intro", "")
    sections = body.get("sections")
    if not isinstance(intro, str) or not isinstance(sections, list):
        raise ValueError("intro must be text and sections a list.")
    if len(sections) > PROFILE_LIMITS["sections"]:
        raise ValueError(f"At most {PROFILE_LIMITS['sections']} sections.")
    parts, total = [], len(intro)
    for sec in sections:
        if not isinstance(sec, dict) or not isinstance(sec.get("title"), str) or not isinstance(sec.get("body"), str):
            raise ValueError("Each section needs a title and a body.")
        title = " ".join(sec["title"].split())
        if not title:
            raise ValueError("A section has no title.")
        if len(title) > PROFILE_LIMITS["title"] or len(sec["body"]) > PROFILE_LIMITS["body"]:
            raise ValueError(f"Section \"{title[:40]}\" is too long.")
        if title.lower() == "duo pacing":
            continue                                   # settings, kept from disk
        total += len(sec["body"])
        parts.append(f"## {title}\n{sec['body'].replace(chr(13), '').strip()}")
    if total > PROFILE_LIMITS["total"]:
        raise ValueError("Her profile is too long.")
    if not intro.strip() and not parts:
        raise ValueError("Lux needs a personality.")
    pacing = _settings_blocks(_read(shadow.PERSONA_PATH))
    text = "# Lux\n\n" + intro.replace("\r", "").strip() + "\n\n" + "\n\n".join(parts) + "\n"
    if pacing:
        text += "\n" + pacing + "\n"
    with _lock:
        _write_text(shadow.PERSONA_PATH, text)
    rest = {k: body[k] for k in ("backstory", "voice") if k in body}
    if rest:
        save_lux(rest)
    return lux_profile()


# ---- what the web app shows ----
def _first_line(text: str) -> str:
    for line in (text or "").splitlines():
        line = line.strip().lstrip("#-* ").strip()
        if line:
            return line
    return ""


def _short(text: str, cap: int = 110) -> str:
    """Her first sentence or two, cut at a word (never mid-word)."""
    text = " ".join((text or "").split())
    if len(text) <= cap:
        return text
    cut = text[:cap]
    end = max(cut.rfind(". "), cut.rfind("! "), cut.rfind("? "))
    if end >= 40:
        return cut[:end + 1]
    return cut.rsplit(" ", 1)[0].rstrip(",;:") + "…"


def lumi() -> Dict[str, Any]:
    from constants import AI_NAME, YAML_PATH
    try:
        import yaml
        with open(YAML_PATH, encoding="utf-8") as f:
            prof = yaml.safe_load(f) or {}
    except Exception:
        prof = {}
    pers = prof.get("personality")
    core = ""
    if isinstance(pers, dict):
        core = str(pers.get("core_trait_summary") or pers.get("description") or "").strip()
    elif isinstance(pers, str):
        core = pers.strip()
    backstory = prof.get("backstory") or ""
    if not isinstance(backstory, str):
        backstory = json.dumps(backstory, ensure_ascii=False, indent=1)
    return {"id": "lumi", "name": AI_NAME or "Lumi", "builtin": True, "editable": False,
            "tagline": _short(_first_line(core)) or "The big sister. Dry, patient, yours.",
            "color": "#7ee0c3", "avatar": "/web/Lumi-avatar.png",
            "personality": core, "backstory": backstory.strip(), "voice": ""}


def lux() -> Dict[str, Any]:
    from modules import shadow
    text = _PACING.sub("", _read(shadow.PERSONA_PATH)).strip()
    return {"id": "shadow", "name": "Lux", "builtin": True, "editable": True,
            "tagline": "The little sister. A brat, keeping score, always winning.",
            "color": "#ff5a64", "avatar": "/web/Lux.png",
            "personality": text, "backstory": _read(shadow.LORE_PATH).strip(), "voice": shadow.voice_id()}


def listing() -> Dict[str, Any]:
    custom = [{**p, "builtin": False, "editable": True, "avatar": ""} for p in custom_list()]
    return {"active": mode(), "personas": [lumi(), lux(), *custom],
            "limits": {**LIMITS, "max_custom": MAX_CUSTOM}}


# ---- web routes ----
def register(router, server) -> None:
    import asyncio
    from aiohttp import web
    from modules.socketIO import _json_error

    async def run(fn, *args):
        return await asyncio.get_running_loop().run_in_executor(None, fn, *args)

    async def get_all(request):
        if not server._current_user(request):
            return _json_error(401, "Not logged in.")
        return web.json_response(await run(listing))

    def guarded(fn):
        async def handler(request):
            if not server._origin_ok(request):
                return _json_error(403, "Bad origin.")
            if not server._current_user(request):
                return _json_error(401, "Not logged in.")
            try:
                body = await request.json() if request.can_read_body else {}
            except Exception:
                body = {}
            body = body if isinstance(body, dict) else {}
            ok, why = server._require_csrf(request, body)
            if not ok:
                return _json_error(403, why)
            body.pop("csrf", None)
            try:
                msg = await run(fn, request.match_info.get("pid", ""), body)
            except ValueError as e:
                return _json_error(400, str(e))
            return web.json_response({"ok": True, "message": msg, **(await run(listing))})
        return handler

    router.add_get("/api/personas", get_all)

    async def get_lux_profile(request):
        if not server._current_user(request):
            return _json_error(401, "Not logged in.")
        return web.json_response(await run(lux_profile))

    router.add_get("/api/personas/shadow/profile", get_lux_profile)
    router.add_post("/api/personas/shadow/profile",
                    guarded(lambda _pid, b: (save_lux_profile(b), "Lux's profile was saved.")[1]))
    router.add_post("/api/personas", guarded(lambda _pid, b: f"{create(b)['name']} was added."))
    router.add_post("/api/personas/active", guarded(lambda _pid, b: set_active(str(b.get("id") or ""))))
    router.add_post("/api/personas/{pid}", guarded(lambda pid, b: (update(pid, b), "Saved.")[1]))
    router.add_delete("/api/personas/{pid}", guarded(lambda pid, _b: delete(pid)))
