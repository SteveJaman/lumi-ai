"""Fish Audio voices for Lumi: a saved list, one of them active, switched live.

The active voice is the `reference_id` modules/tts.py sends to Fish Audio for every
sentence, read per sentence, so a switch takes effect on her next line with no restart.
The list lives in data/voices.json (per machine, not committed):

    {"active": "<32-hex id>", "voices": [{"id", "name", "cover", "sample"}, ...]}

Switching also writes FISH_REFERENCE_ID in .env, so the Integrations card, the
backchannel clip cache and the next start all agree.

Voices come from Fish Audio's model library (https://fish.audio/app/voice-library/).
Paste an id or a fish.audio link, or search the library with your API key
(`search_library`, GET https://api.fish.audio/model). Only read calls are made to
Fish Audio here; nothing is liked, saved or changed on your account.

Each persona can speak with her own saved voice (`cast`, `assign`): Lumi's is the active one
above; Lux's is kept in data/tasks/shadow_state.json and your own personas' in
data/tasks/personas.json, where tts.py already reads them. Empty means "same as Lumi".

Used by the web Voice page (`register`, /api/voices*) and the `!voice` chat command.
"""

from __future__ import annotations

import json
import os
import re
import threading
from typing import Any, Dict, List, Optional

import requests

from constants import DATA_ROOT

VOICES_PATH = os.path.join(DATA_ROOT, "voices.json")
API = "https://api.fish.audio"
COVER_BASE = "https://public-platform.r2.fish.audio/"
ID_RE = re.compile(r"(?<![0-9a-f])([0-9a-f]{32})(?![0-9a-f])", re.I)
MAX_VOICES = 200
MAX_NAME = 80
SEARCH_TIMEOUT_S = 20
SLOW_TIMEOUT_S = 60          # single-model lookups and "my voices" can take ~30-40 s

_lock = threading.RLock()
_state: Optional[Dict[str, Any]] = None


class VoiceError(Exception):
    """A message for the user."""


# ===============================================================
# Ids and names
# ===============================================================
def parse_id(text: Any) -> Optional[str]:
    """The 32-character voice id in `text`: a bare id or a fish.audio link."""
    m = ID_RE.search(str(text or ""))
    return m.group(1).lower() if m else None


def _clean_name(name: Any) -> str:
    s = re.sub(r"\s+", " ", str(name or "")).strip()
    return s[:MAX_NAME]


def _safe_url(url: Any) -> str:
    """Only https links on fish.audio's own hosts are kept (they're shown in the page)."""
    u = str(url or "").strip()
    if not u:
        return ""
    if not u.startswith("https://"):
        if not re.fullmatch(r"[A-Za-z0-9_./-]+", u) or ".." in u:
            return ""                                 # only a bare path like coverimage/<id>
        u = COVER_BASE + u.lstrip("/")
    return u if re.match(r"^https://([a-z0-9-]+\.)*fish\.audio/", u) else ""


# ===============================================================
# Store
# ===============================================================
def _env_ref() -> Optional[str]:
    return parse_id(os.getenv("FISH_REFERENCE_ID"))


def _load() -> Dict[str, Any]:
    global _state
    with _lock:
        if _state is not None:
            return _state
        data: Dict[str, Any] = {}
        try:
            with open(VOICES_PATH, "r", encoding="utf-8") as f:
                data = json.load(f)
        except (OSError, ValueError):
            data = {}
        voices = []
        seen = set()
        for v in (data.get("voices") if isinstance(data, dict) else None) or []:
            vid = parse_id(v.get("id")) if isinstance(v, dict) else None
            if vid and vid not in seen:
                seen.add(vid)
                voices.append({"id": vid, "name": _clean_name(v.get("name")) or f"Voice {vid[:6]}",
                               "cover": _safe_url(v.get("cover")), "sample": _safe_url(v.get("sample"))})
        active = parse_id(data.get("active")) if isinstance(data, dict) else None
        env = _env_ref()
        if env and env not in seen:                  # first run: the voice from .env starts the list
            voices.insert(0, {"id": env, "name": "My voice", "cover": "", "sample": ""})
            seen.add(env)
        if active not in seen:
            active = env or (voices[0]["id"] if voices else None)
        _state = {"active": active, "voices": voices}
        return _state


def _save() -> None:
    with _lock:
        os.makedirs(os.path.dirname(VOICES_PATH), exist_ok=True)
        tmp = VOICES_PATH + ".tmp"
        with open(tmp, "w", encoding="utf-8") as f:
            json.dump(_state, f, indent=2, ensure_ascii=False)
        os.replace(tmp, VOICES_PATH)


def reload() -> None:
    """Forget the cached list (tests, or after editing data/voices.json by hand)."""
    global _state
    with _lock:
        _state = None


def active_id() -> Optional[str]:
    """The reference_id Fish Audio speaks with now."""
    try:
        return _load()["active"]
    except Exception:
        return _env_ref()


def list_voices() -> Dict[str, Any]:
    with _lock:
        st = _load()
        return {"active": st["active"], "voices": [dict(v) for v in st["voices"]]}


def _find(st, key: str) -> Optional[Dict[str, Any]]:
    """A saved voice by id, link, or (case-insensitive, then partial) name."""
    vid = parse_id(key)
    if vid:
        return next((v for v in st["voices"] if v["id"] == vid), None)
    k = _clean_name(key).lower()
    if not k:
        return None
    exact = [v for v in st["voices"] if v["name"].lower() == k]
    if exact:
        return exact[0]
    part = [v for v in st["voices"] if k in v["name"].lower()]
    return part[0] if len(part) == 1 else None


def find(key: str) -> Optional[Dict[str, Any]]:
    with _lock:
        v = _find(_load(), key)
        return dict(v) if v else None


def add(id_or_link: str, name: str = "", cover: str = "", sample: str = "",
        look_up=None) -> Dict[str, Any]:
    """Save a voice (or update its name). With no name, Fish Audio is asked for its title."""
    vid = parse_id(id_or_link)
    if not vid:
        raise VoiceError("That isn't a Fish Audio voice id. Paste the 32-character id or the voice's fish.audio link.")
    name = _clean_name(name)
    if not name:
        info = (look_up or lookup)(vid)
        name = _clean_name((info or {}).get("title")) or f"Voice {vid[:6]}"
        cover = cover or (info or {}).get("cover", "")
        sample = sample or (info or {}).get("sample", "")
    with _lock:
        st = _load()
        v = next((x for x in st["voices"] if x["id"] == vid), None)
        if v is None:
            if len(st["voices"]) >= MAX_VOICES:
                raise VoiceError(f"The list is full ({MAX_VOICES} voices). Remove one first.")
            v = {"id": vid, "name": name, "cover": "", "sample": ""}
            st["voices"].append(v)
        else:
            v["name"] = name
        v["cover"] = _safe_url(cover) or v.get("cover", "")
        v["sample"] = _safe_url(sample) or v.get("sample", "")
        if not st["active"]:
            st["active"] = vid
        _save()
        return dict(v)


def rename(key: str, name: str) -> Dict[str, Any]:
    name = _clean_name(name)
    if not name:
        raise VoiceError("Give the voice a name.")
    with _lock:
        v = _find(_load(), key)
        if v is None:
            raise VoiceError("That voice isn't in the list.")
        v["name"] = name
        _save()
        return dict(v)


def remove(key: str) -> None:
    with _lock:
        st = _load()
        v = _find(st, key)
        if v is None:
            raise VoiceError("That voice isn't in the list.")
        if v["id"] == st["active"]:
            raise VoiceError("That's the voice she's using. Switch to another one first.")
        users = [c["name"] for c in cast() if c["id"] != "lumi" and c["voice"] == v["id"]]
        if users:
            raise VoiceError(f"{' and '.join(users)} speak{'s' if len(users) == 1 else ''} with that voice. "
                             "Give them another one first.")
        st["voices"] = [x for x in st["voices"] if x["id"] != v["id"]]
        _save()


def set_active(key: str, write_env=None) -> Dict[str, Any]:
    """Make a saved voice (by id, link or name) the one she speaks with, from her next line.
    An id or link that isn't saved yet is added first."""
    with _lock:
        st = _load()
        v = _find(st, key)
    if v is None:
        if not parse_id(key):
            raise VoiceError(f"No saved voice is called {str(key)!r}.")
        v = add(key)
    with _lock:
        st = _load()
        st["active"] = v["id"]
        _save()
    os.environ["FISH_REFERENCE_ID"] = v["id"]
    try:
        if write_env is None:
            from modules.integrations import _write_env_var as write_env
        write_env("FISH_REFERENCE_ID", v["id"])
    except Exception:
        pass                                          # the list is the source of truth anyway
    return dict(v)


# ===============================================================
# Who speaks with which voice
# ===============================================================
def cast() -> List[Dict[str, Any]]:
    """Lumi, Lux and your own personas with the voice id each speaks with ("" = same as Lumi)."""
    out = [{"id": "lumi", "name": "Lumi", "voice": active_id() or ""}]
    try:
        from modules import shadow
        out.append({"id": "shadow", "name": "Lux", "voice": shadow.voice_id()})
    except Exception:
        pass
    try:
        from modules import personas
        for p in personas.custom_list():
            out.append({"id": p["id"], "name": p.get("name") or p["id"], "voice": str(p.get("voice") or "")})
    except Exception:
        pass
    return out


def assign(persona: str, key: str) -> Dict[str, Any]:
    """Give one persona a saved voice (by id, link or name); for anyone but Lumi, an empty key
    means she speaks with Lumi's voice again. Heard from her next line."""
    persona = str(persona or "").strip()
    key = str(key or "").strip()
    if persona == "lumi":
        if not key:
            raise VoiceError("Lumi always needs a voice. Pick one of yours.")
        set_active(key)
        return {"persona": "lumi", "voice": active_id() or ""}
    vid = ""
    if key:
        v = find(key)
        if v is None:
            raise VoiceError("Save that voice to your list first.")
        vid = v["id"]
    if persona in ("shadow", "lux"):
        from modules import shadow
        shadow.set_voice(vid)
        return {"persona": "shadow", "voice": vid}
    from modules import personas
    if not personas.get(persona) or persona in ("lumi", "shadow"):
        raise VoiceError("There's no persona with that id.")
    try:
        personas.update(persona, {"voice": vid})
    except ValueError as e:
        raise VoiceError(str(e))
    return {"persona": persona, "voice": vid}


# ===============================================================
# Fish Audio library (read only)
# ===============================================================
def _api_key() -> Optional[str]:
    key = os.getenv("FISH_API_KEY")
    if key:
        return key
    try:
        from modules.integrations import _read_env
        return _read_env().get("FISH_API_KEY")
    except Exception:
        return None


def _get(path: str, params=None, timeout=SEARCH_TIMEOUT_S, http=None):
    key = _api_key()
    if not key:
        raise VoiceError("Add your Fish Audio API key in Integrations first.")
    try:
        r = (http or requests).get(API + path, params=params, timeout=timeout,
                                   headers={"Authorization": f"Bearer {key}"})
    except requests.exceptions.Timeout:
        raise VoiceError("Fish Audio took too long to answer. Try again.")
    except requests.exceptions.RequestException as e:
        raise VoiceError(f"Couldn't reach Fish Audio ({e.__class__.__name__}).")
    if r.status_code in (401, 403):
        raise VoiceError("Fish Audio refused the API key. Check it in Integrations.")
    if r.status_code == 404:
        return None
    if r.status_code >= 400:
        raise VoiceError(f"Fish Audio answered HTTP {r.status_code}.")
    try:
        return r.json()
    except ValueError:
        raise VoiceError("Fish Audio sent something that isn't JSON.")


def _item(m: Dict[str, Any], saved: set) -> Dict[str, Any]:
    # A sample's stable clip is platform.r2.fish.audio/task/<task_id>.mp3 (search results give it as
    # "audio"; a single-model lookup gives a signed link that expires in an hour, so build it).
    sample = ""
    for s in m.get("samples") or []:
        if not isinstance(s, dict):
            continue
        tid = parse_id(s.get("task_id"))
        sample = f"https://platform.r2.fish.audio/task/{tid}.mp3" if tid else str(s.get("audio") or "")
        if "X-Amz-" in sample:
            sample = ""
        if sample:
            break
    return {
        "id": str(m.get("_id") or ""),
        "title": _clean_name(m.get("title")) or "Untitled",
        "author": _clean_name((m.get("author") or {}).get("nickname")),
        "description": str(m.get("description") or "").strip()[:240],
        "languages": [str(x) for x in (m.get("languages") or [])][:4],
        "tags": [str(x) for x in (m.get("tags") or [])][:6],
        "likes": int(m.get("like_count") or 0),
        "uses": int(m.get("task_count") or 0),
        "cover": _safe_url(m.get("cover_image")),
        "sample": _safe_url(sample),
        "saved": str(m.get("_id") or "") in saved,
    }


SORTS = ("task_count", "score", "created_at")


def search_library(query: str = "", page: int = 1, mine: bool = False, sort: str = "task_count",
                   language: str = "", page_size: int = 12, http=None) -> Dict[str, Any]:
    """One page of Fish Audio's voice library (or your own voices with mine=True)."""
    page = max(1, min(int(page or 1), 100))
    page_size = max(1, min(int(page_size or 12), 30))
    params: Dict[str, Any] = {"page_size": page_size, "page_number": page,
                              "sort_by": sort if sort in SORTS else "task_count"}
    q = _clean_name(query)
    if q:
        params["title"] = q
    if mine:
        params["self"] = "true"
    if language and re.fullmatch(r"[a-z]{2}(-[A-Za-z]{2})?", language):
        params["language"] = language
    data = _get("/model", params, timeout=SLOW_TIMEOUT_S if mine else SEARCH_TIMEOUT_S, http=http) or {}
    with _lock:
        saved = {v["id"] for v in _load()["voices"]}
    items = [_item(m, saved) for m in data.get("items") or [] if isinstance(m, dict) and parse_id(m.get("_id"))]
    return {"items": items, "total": int(data.get("total") or len(items)), "page": page, "page_size": page_size}


def lookup(vid: str, http=None) -> Optional[Dict[str, Any]]:
    """Title, cover and sample of one voice, or None if Fish Audio doesn't know it or is slow."""
    vid = parse_id(vid)
    if not vid:
        return None
    try:
        m = _get(f"/model/{vid}", timeout=SLOW_TIMEOUT_S, http=http)
    except VoiceError:
        return None
    if not isinstance(m, dict):
        return None
    it = _item(m, set())
    return {"title": it["title"], "cover": it["cover"], "sample": it["sample"]}


def import_mine(http=None) -> Dict[str, Any]:
    """Save every voice owned by the API key's Fish Audio account that isn't saved yet.
    Saved voices keep the names you gave them; nothing is removed or switched."""
    added, found, full, page = 0, 0, False, 1
    while True:
        res = search_library(mine=True, page=page, page_size=30, sort="created_at", http=http)
        for it in res["items"]:
            found += 1
            with _lock:
                st = _load()
                if any(v["id"] == it["id"].lower() for v in st["voices"]):
                    continue
                if len(st["voices"]) >= MAX_VOICES:
                    full = True
                    continue
            add(it["id"], it["title"], it["cover"], it["sample"])
            added += 1
        if not res["items"] or page * res["page_size"] >= res["total"] or page >= 100:
            return {"added": added, "found": found, "full": full}
        page += 1


# ===============================================================
# Chat: !voice
# ===============================================================
def command(arg: str) -> str:
    """`!voice` lists the saved voices; `!voice <name, id or link>` switches."""
    arg = (arg or "").strip()
    st = list_voices()
    if not arg:
        names = [("* " if v["id"] == st["active"] else "  ") + v["name"] for v in st["voices"]]
        return ("Voices (the * one is on):\n" + "\n".join(names) +
                "\nSay !voice <name> to switch, or add more under Characters, Voices.") if names else \
            "No voices saved yet. Add one under Characters, Voices, or !voice <fish.audio id>."
    try:
        v = set_active(arg)
    except VoiceError as e:
        return str(e)
    return f"Voice switched to {v['name']}."


# ===============================================================
# Web routes (/api/voices*)
# ===============================================================
def register(router, server) -> None:
    """/api/voices*: the web Voice page. Host only, logged in, CSRF on every change."""
    import asyncio
    from aiohttp import web
    from modules.socketIO import _json_error

    def gate(request):
        if not server._current_user(request):
            return _json_error(401, "Not logged in.")
        if not server._is_local(request):
            return _json_error(403, "Voices are only managed on this PC.")
        return None

    async def body_of(request):
        err = gate(request)
        if err:
            return None, err
        if not server._origin_ok(request):
            return None, _json_error(403, "Bad origin.")
        try:
            body = await request.json()
        except Exception:
            body = {}
        body = body if isinstance(body, dict) else {}
        ok, why = server._require_csrf(request, body)
        if not ok:
            return None, _json_error(403, why)
        return body, None

    async def run(fn, *a, **kw):
        return await asyncio.get_running_loop().run_in_executor(None, lambda: fn(*a, **kw))

    async def guarded(fn, *a, **kw):
        try:
            return web.json_response(await run(fn, *a, **kw))
        except VoiceError as e:
            return _json_error(400, str(e))

    def listing():
        return {**list_voices(), "cast": cast()}

    async def get_list(request):
        return gate(request) or web.json_response(listing())

    async def get_library(request):
        err = gate(request)
        if err:
            return err
        q = request.query
        page = q.get("page", "1")
        return await guarded(search_library, q.get("q", ""), page=int(page) if page.isdigit() else 1,
                             mine=q.get("mine") == "1", sort=q.get("sort", "task_count"),
                             language=q.get("lang", ""))

    async def post_add(request):
        body, err = await body_of(request)
        if err:
            return err

        def do():
            v = add(body.get("id", ""), body.get("name", ""), body.get("cover", ""), body.get("sample", ""))
            if body.get("activate"):
                v = set_active(v["id"])
            return {"voice": v, **listing()}
        return await guarded(do)

    async def post_import(request):
        _, err = await body_of(request)
        if err:
            return err
        return await guarded(lambda: {**import_mine(), **listing()})

    async def post_active(request):
        body, err = await body_of(request)
        if err:
            return err
        return await guarded(lambda: {"voice": set_active(body.get("id", "")), **listing()})

    async def post_rename(request):
        body, err = await body_of(request)
        if err:
            return err
        return await guarded(lambda: {"voice": rename(body.get("id", ""), body.get("name", "")), **listing()})

    async def post_remove(request):
        body, err = await body_of(request)
        if err:
            return err

        def do():
            remove(body.get("id", ""))
            return listing()
        return await guarded(do)

    router.add_get("/api/voices", get_list)
    router.add_get("/api/voices/library", get_library)
    router.add_post("/api/voices/add", post_add)
    router.add_post("/api/voices/import", post_import)
    router.add_post("/api/voices/active", post_active)
    router.add_post("/api/voices/rename", post_rename)
    router.add_post("/api/voices/remove", post_remove)

    async def post_assign(request):
        body, err = await body_of(request)
        if err:
            return err

        def do():
            assign(body.get("persona", ""), body.get("id", ""))
            return listing()
        return await guarded(do)
    router.add_post("/api/voices/assign", post_assign)
