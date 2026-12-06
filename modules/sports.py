"""
Live scores (after Cove's SportsMonitor): NBA, NFL and college football from ESPN's public
scoreboard (no account, no key). Pin one game and its score stays in the activity feed, with
the latest plays while it's live; a notice says the final score.

Polling only while it matters: every 30 s while the pinned game is live (or starts within the
hour), every 10 min otherwise, and not at all with nothing pinned. The pin is kept in
data/tasks/sports.json.

Tools: sports_scores (today's games), sports_pin (pin a team's game, or unpin).
"""

from __future__ import annotations

import json
import os
import threading
import time
from typing import Any, Dict, List, Optional

AGENT = "research"
CONFIRM_TOOLS: frozenset = frozenset()
TASKS = {"sports_scores": "Checking scores", "sports_pin": "Pinning a game"}
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
PIN_PATH = os.path.join(ROOT, "data", "tasks", "sports.json")
API = "https://site.api.espn.com/apis/site/v2/sports"
LEAGUES = {"nba": ("basketball", "nba", "NBA"), "nfl": ("football", "nfl", "NFL"),
           "cfb": ("football", "college-football", "College football")}
LIVE_POLL_S = 30
IDLE_POLL_S = 600
CACHE_S = 25

TOOL_SCHEMAS = [
    {"type": "function", "function": {
        "name": "sports_scores",
        "description": "Get today's NBA, NFL or college football games with live scores.",
        "parameters": {"type": "object", "properties": {
            "league": {"type": "string", "enum": list(LEAGUES), "description": "nba, nfl or cfb"},
            "team": {"type": "string", "description": "optional team name or abbreviation to filter"}},
            "required": ["league"]}}},
    {"type": "function", "function": {
        "name": "sports_pin",
        "description": "Pin a team's game today so its live score stays on the dashboard; team 'none' unpins.",
        "parameters": {"type": "object", "properties": {
            "league": {"type": "string", "enum": list(LEAGUES)},
            "team": {"type": "string", "description": "team name or abbreviation, or 'none'"}},
            "required": ["league", "team"]}}},
]


def available(ctx=None) -> bool:
    return True


class SportsError(Exception):
    pass


def _get(url: str, params=None) -> dict:
    import requests
    try:
        r = requests.get(url, params=params, timeout=10, headers={"User-Agent": "Lumi/1"})
    except requests.RequestException as e:
        raise SportsError(f"couldn't reach ESPN ({type(e).__name__})")
    if r.status_code != 200:
        raise SportsError(f"ESPN said HTTP {r.status_code}")
    try:
        return r.json()
    except ValueError:
        raise SportsError("ESPN sent something that isn't JSON")


def parse_game(ev: dict, league: str) -> dict:
    comp = (ev.get("competitions") or [{}])[0]
    teams = {}
    for t in comp.get("competitors") or []:
        team = t.get("team") or {}
        teams[t.get("homeAway", "home")] = {
            "abbr": team.get("abbreviation") or "", "name": team.get("displayName") or team.get("name") or "",
            "score": t.get("score") or "0", "logo": team.get("logo") or ""}
    st = (ev.get("status") or {}).get("type") or {}
    home, away = teams.get("home", {}), teams.get("away", {})
    return {"id": str(ev.get("id") or ""), "league": league, "name": ev.get("name") or "",
            "short": ev.get("shortName") or "", "home": home, "away": away,
            "state": st.get("state") or "pre", "detail": st.get("shortDetail") or st.get("detail") or "",
            "start": ev.get("date") or ""}


def score_line(g: dict) -> str:
    a, h = g.get("away") or {}, g.get("home") or {}
    if g.get("state") == "pre":
        return f"{a.get('abbr')} @ {h.get('abbr')} · {g.get('detail')}"
    return f"{a.get('abbr')} {a.get('score')} - {h.get('abbr')} {h.get('score')} · {g.get('detail')}"


_cache: Dict[str, tuple] = {}


def games(league: str, get=None) -> List[dict]:
    get = get or _get
    league = str(league or "").lower()
    if league not in LEAGUES:
        raise SportsError(f"league is one of {', '.join(LEAGUES)}")
    hit = _cache.get(league)
    if hit and time.time() - hit[0] < CACHE_S:
        return hit[1]
    sport, path, _ = LEAGUES[league]
    data = get(f"{API}/{sport}/{path}/scoreboard")
    rows = [parse_game(ev, league) for ev in data.get("events") or []]
    _cache[league] = (time.time(), rows)
    return rows


def plays(league: str, game_id: str, n: int = 5, get=None) -> List[str]:
    """The latest n plays, newest first (empty before tip-off or when ESPN has none)."""
    get = get or _get
    sport, path, _ = LEAGUES[league]
    data = get(f"{API}/{sport}/{path}/summary", {"event": game_id})
    items = data.get("plays") or []
    if not items:
        cur = ((data.get("drives") or {}).get("current") or {})
        items = cur.get("plays") or []
    texts = [str(p.get("text") or "").strip() for p in items if isinstance(p, dict)]
    return [t for t in texts if t][-n:][::-1]


def find_team(rows: List[dict], team: str) -> Optional[dict]:
    q = str(team or "").strip().lower()
    if not q:
        return None
    for g in rows:
        for side in ("home", "away"):
            t = g[side]
            if q == t.get("abbr", "").lower() or q in t.get("name", "").lower():
                return g
    return None


# ── the pinned game ──────────────────────────────────────────────────

_lock = threading.Lock()
_pinned: Dict[str, Any] = {}


def _load_pin() -> Optional[dict]:
    try:
        with open(PIN_PATH, "r", encoding="utf-8") as f:
            p = json.load(f)
        return p if isinstance(p, dict) and p.get("league") in LEAGUES and p.get("id") else None
    except (OSError, ValueError):
        return None


def _save_pin(p: Optional[dict]) -> None:
    os.makedirs(os.path.dirname(PIN_PATH), exist_ok=True)
    if p is None:
        try:
            os.remove(PIN_PATH)
        except OSError:
            pass
        return
    tmp = PIN_PATH + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(p, f)
    os.replace(tmp, PIN_PATH)


def pin(league: str, game_id: str) -> dict:
    league = str(league or "").lower()
    rows = games(league)
    g = next((r for r in rows if r["id"] == str(game_id)), None)
    if g is None:
        raise SportsError("that game isn't on today's scoreboard")
    _save_pin({"league": league, "id": g["id"]})
    with _lock:
        _pinned.clear()
        _pinned.update(game=g, plays=[], final_told=g["state"] == "post")
    _wake.set()
    return g


def unpin() -> None:
    _save_pin(None)
    with _lock:
        _pinned.clear()
    _changed()


def refresh_pinned(get=None, notify=None) -> Optional[dict]:
    """Re-read the pinned game; says the final score once. Returns the game or None."""
    p = _load_pin()
    if not p:
        with _lock:
            _pinned.clear()
        return None
    _cache.pop(p["league"], None)
    g = next((r for r in games(p["league"], get) if r["id"] == p["id"]), None)
    if g is None:                      # off today's scoreboard: the pin is done
        unpin()
        return None
    pl = []
    if g["state"] == "in":
        try:
            pl = plays(p["league"], g["id"], 5, get)
        except SportsError:
            pl = list(_pinned.get("plays") or [])
    with _lock:
        told = _pinned.get("final_told", False) if _pinned.get("game", {}).get("id") == g["id"] else False
        _pinned.update(game=g, plays=pl, final_told=told or g["state"] == "post")
    if g["state"] == "post" and not told:
        if notify is None:
            from modules import activity_feed
            notify = activity_feed.notify
        notify(f"Final: {score_line(g).split(' · ')[0]}", g["name"], "done", f"sports-{g['id']}")
    else:
        _changed()
    return g


def snapshot_extra() -> Optional[dict]:
    with _lock:
        g = _pinned.get("game")
        if not g:
            return None
        return {"line": score_line(g), "league": g["league"], "state": g["state"], "id": g["id"],
                "name": g["name"], "plays": list(_pinned.get("plays") or [])}


def _changed() -> None:
    try:
        from modules import activity_feed
        activity_feed.touch()
    except Exception:
        pass


_wake = threading.Event()


class Monitor(threading.Thread):
    def __init__(self):
        super().__init__(name="sports-monitor", daemon=True)

    def run(self):
        while True:
            wait = None
            if _load_pin():
                try:
                    g = refresh_pinned()
                    wait = LIVE_POLL_S if g and g["state"] == "in" else IDLE_POLL_S
                    if g and g["state"] == "pre" and _starts_within(g, 3600):
                        wait = LIVE_POLL_S
                except Exception:
                    wait = IDLE_POLL_S
            _wake.wait(wait)
            _wake.clear()


def _starts_within(g: dict, seconds: float) -> bool:
    from datetime import datetime
    try:
        start = datetime.fromisoformat(str(g.get("start")).replace("Z", "+00:00")).timestamp()
    except ValueError:
        return False
    return start - time.time() <= seconds


_monitor: Optional[Monitor] = None


def install() -> None:
    global _monitor
    if _monitor is None:
        _monitor = Monitor()
        _monitor.start()


async def run_tool(name: str, args, ctx=None) -> str:
    import asyncio
    args = args if isinstance(args, dict) else {}
    league = str(args.get("league") or "").lower()
    loop = asyncio.get_running_loop()
    try:
        if name == "sports_scores":
            rows = await loop.run_in_executor(None, games, league)
            if args.get("team"):
                g = find_team(rows, str(args["team"]))
                rows = [g] if g else []
            if not rows:
                return f"No {LEAGUES.get(league, ('', '', league))[2]} games found today."
            return "\n".join(score_line(g) for g in rows[:16])
        if name == "sports_pin":
            team = str(args.get("team") or "").strip()
            if team.lower() in ("none", "off", "unpin", ""):
                unpin()
                return "Unpinned the game."
            rows = await loop.run_in_executor(None, games, league)
            g = find_team(rows, team)
            if not g:
                return f"{team} doesn't play today in {LEAGUES.get(league, ('', '', league))[2]}."
            await loop.run_in_executor(None, pin, league, g["id"])
            return f"Pinned {g['name']}: {score_line(g)}."
    except SportsError as e:
        return f"Error: {e}."
    return f"Error: unknown sports tool {name}."
