"""
Calendar awareness: Lumi knows what's next on your calendar from a local .ics file.

Two sources, merged:
  * LUMI_ICS_PATH in .env: an exported calendar file (Google Calendar export, Outlook "Save
    calendar", a class schedule...);
  * calendar links (after Cove's ICSFeeds): D2L, Canvas or Google "secret iCal" links, added on
    the dashboard (or LUMI_ICS_URLS, comma-separated). Downloaded every 30 min to
    data/tasks/ics_cache/; the links are kept in data/tasks/calendar_feeds.json and never shown
    in full or logged, because a calendar link is a password.

Read-only: Lumi only downloads the links you add; nothing about your calendar is sent anywhere.

For classes (after Cove): "CPE 3000 Lecture, 50 min left" while one is on, a heads-up notice 10
min before with the Join link (a Zoom / Teams / Meet / Collaborate link in the event), and a
"Due soon" list of assignments in the next 7 days (to-dos with a due date, or events whose title
says due / assignment / quiz / exam, or that take no time, as Canvas and D2L export them).

A small built-in parser, no new dependency. It understands what calendar exports use for
"what's next": VEVENT with SUMMARY / LOCATION / DTSTART / DTEND (UTC "Z", TZID=..., floating
local time, or all-day dates), RRULE with FREQ=DAILY or WEEKLY (INTERVAL, COUNT, UNTIL,
BYDAY), and EXDATE. Monthly/yearly repeats count only their first date.

The tool is calendar_next_event; the dashboard shows "Next: <event> in N min" within 24 h.
"""

from __future__ import annotations

import hashlib
import json
import os
import re
import threading
import time
from datetime import date, datetime, timedelta, timezone
from typing import Dict, Iterator, List, Optional
from urllib.parse import urlparse

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
FEEDS_PATH = os.path.join(ROOT, "data", "tasks", "calendar_feeds.json")
CACHE_DIR = os.path.join(ROOT, "data", "tasks", "ics_cache")
REFRESH_S = 30 * 60
MAX_FEED_BYTES = 5 * 1024 * 1024
MAX_FEEDS = 10
HEADS_UP = timedelta(minutes=10)
DUE_WINDOW = timedelta(days=7)
_URL_RE = re.compile(r"https://[^\s<>\"',;]+", re.I)
_JOIN_HOSTS = ("zoom.us", "teams.microsoft", "teams.live", "meet.google", "webex", "collaborate",
               "bbcollab", "d2l", "brightspace", "instructure", "gotomeeting")
_DUE_WORDS = re.compile(r"\b(due|assignment|homework|hw\d*|quiz|exam|test|project|lab report|deadline|submission)\b", re.I)

AGENT = "operate"
CONFIRM_TOOLS: set = set()
TASKS = {"calendar_next_event": "Checking your calendar"}
BADGE_WINDOW = timedelta(hours=24)
MAX_SCAN_DAYS = 400
DAYS = {"MO": 0, "TU": 1, "WE": 2, "TH": 3, "FR": 4, "SA": 5, "SU": 6}

TOOL_SCHEMAS = [
    {"type": "function", "function": {
        "name": "calendar_next_event",
        "description": "Get the user's next classes and events (title, start time, minutes away) and assignments due soon.",
        "parameters": {"type": "object", "properties": {
            "count": {"type": "integer", "description": "how many upcoming events, 1-10 (default 1)"}},
            "required": []}}},
]


def ics_path() -> Optional[str]:
    path = os.environ.get("LUMI_ICS_PATH", "").strip().strip('"')
    return path if path and os.path.isfile(path) else None


def available(ctx=None) -> bool:
    return ics_path() is not None or bool(feed_urls())


# ── calendar links ───────────────────────────────────────────────────

_feeds_lock = threading.Lock()


def clean_url(url: str) -> str:
    """https URL of a calendar link (webcal:// becomes https://); raises ValueError otherwise."""
    u = str(url or "").strip()
    if u.lower().startswith("webcal://"):
        u = "https://" + u[9:]
    p = urlparse(u)
    if p.scheme != "https" or not p.hostname or len(u) > 2000:
        raise ValueError("A calendar link starts with https:// or webcal://.")
    return u


def feed_id(url: str) -> str:
    return hashlib.sha1(url.encode("utf-8")).hexdigest()[:12]


def _load_feeds() -> List[str]:
    try:
        with open(FEEDS_PATH, "r", encoding="utf-8") as f:
            urls = json.load(f).get("urls") or []
    except (OSError, ValueError, AttributeError):
        urls = []
    return [u for u in urls if isinstance(u, str)]


def feed_urls() -> List[str]:
    env = [u for u in os.environ.get("LUMI_ICS_URLS", "").split(",") if u.strip()]
    out = []
    for u in env + _load_feeds():
        try:
            u = clean_url(u)
        except ValueError:
            continue
        if u not in out:
            out.append(u)
    return out[:MAX_FEEDS]


def list_feeds() -> List[dict]:
    """The links without their secret parts: [{id, host, ok, events, checked}]."""
    out = []
    for u in feed_urls():
        fid = feed_id(u)
        st = _feed_status.get(fid, {})
        out.append({"id": fid, "host": urlparse(u).hostname, "ok": st.get("ok"), "error": st.get("error"),
                    "checked": st.get("checked"), "from_env": u not in _load_feeds()})
    return out


def _save_feeds(urls: List[str]) -> None:
    os.makedirs(os.path.dirname(FEEDS_PATH), exist_ok=True)
    tmp = FEEDS_PATH + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump({"urls": urls}, f, indent=1)
    os.replace(tmp, FEEDS_PATH)


def add_feed(url: str) -> dict:
    u = clean_url(url)
    with _feeds_lock:
        urls = _load_feeds()
        if u not in urls:
            if len(urls) >= MAX_FEEDS:
                raise ValueError(f"Up to {MAX_FEEDS} calendar links.")
            urls.append(u)
            _save_feeds(urls)
    fetch_feed(u)
    return next(f for f in list_feeds() if f["id"] == feed_id(u))


def remove_feed(fid: str) -> bool:
    with _feeds_lock:
        urls = _load_feeds()
        keep = [u for u in urls if feed_id(u) != fid]
        if len(keep) == len(urls):
            return False
        _save_feeds(keep)
    try:
        os.remove(os.path.join(CACHE_DIR, f"{fid}.ics"))
    except OSError:
        pass
    _feed_status.pop(fid, None)
    return True


_feed_status: Dict[str, dict] = {}


def fetch_feed(url: str, get=None) -> bool:
    """Download one link to the cache. Errors are recorded without the link itself."""
    fid = feed_id(url)
    try:
        if get is None:
            import requests
            get = requests.get
        r = get(url, timeout=20, stream=True, headers={"User-Agent": "Lumi-calendar/1"})
        if getattr(r, "status_code", 200) != 200:
            raise ValueError(f"HTTP {r.status_code}")
        data = b""
        for chunk in r.iter_content(64 * 1024):
            data += chunk
            if len(data) > MAX_FEED_BYTES:
                raise ValueError("the calendar is over 5 MB")
        text = data.decode("utf-8", "replace")
        if "BEGIN:VCALENDAR" not in text[:2000].upper():
            raise ValueError("that link didn't return a calendar")
        os.makedirs(CACHE_DIR, exist_ok=True)
        tmp = os.path.join(CACHE_DIR, f"{fid}.tmp")
        with open(tmp, "w", encoding="utf-8") as f:
            f.write(text)
        os.replace(tmp, os.path.join(CACHE_DIR, f"{fid}.ics"))
        _feed_status[fid] = {"ok": True, "error": None, "checked": time.time()}
        return True
    except Exception as e:
        msg = str(e).replace(url, "<link>")[:160]
        _feed_status[fid] = {"ok": False, "error": msg, "checked": time.time()}
        return False


def refresh_feeds() -> int:
    return sum(fetch_feed(u) for u in feed_urls())


# ── parsing ──────────────────────────────────────────────────────────

def _unfold(text: str) -> List[str]:
    out: List[str] = []
    for raw in text.replace("\r\n", "\n").replace("\r", "\n").split("\n"):
        if raw[:1] in (" ", "\t") and out:
            out[-1] += raw[1:]
        elif raw:
            out.append(raw)
    return out


def _split(line: str):
    """'DTSTART;TZID=America/New_York:20260105T090000' -> ('DTSTART', {'TZID': ...}, value)."""
    head, _, value = line.partition(":")
    parts = head.split(";")
    params = {}
    for p in parts[1:]:
        k, _, v = p.partition("=")
        params[k.upper()] = v.strip('"')
    return parts[0].upper(), params, value


def _unescape(v: str) -> str:
    return v.replace("\\n", " ").replace("\\N", " ").replace("\\,", ",").replace("\\;", ";").replace("\\\\", "\\").strip()


def parse_dt(value: str, params: dict, local_tz=None):
    """An aware datetime (or a date for all-day). Floating times are local."""
    value = value.strip()
    local_tz = local_tz or datetime.now().astimezone().tzinfo
    if params.get("VALUE") == "DATE" or (len(value) == 8 and value.isdigit()):
        return datetime.strptime(value[:8], "%Y%m%d").date()
    if value.endswith("Z"):
        return datetime.strptime(value[:15], "%Y%m%dT%H%M%S").replace(tzinfo=timezone.utc)
    naive = datetime.strptime(value[:15], "%Y%m%dT%H%M%S")
    tzid = params.get("TZID")
    if tzid:
        try:
            from zoneinfo import ZoneInfo
            return naive.replace(tzinfo=ZoneInfo(tzid))
        except Exception:
            pass
    return naive.replace(tzinfo=local_tz)


def parse_ics(text: str, local_tz=None) -> List[dict]:
    events, cur = [], None
    for line in _unfold(text):
        name, params, value = _split(line)
        if name == "BEGIN" and value.upper() in ("VEVENT", "VTODO"):
            cur = {"summary": "(no title)", "location": "", "exdates": set(), "rrule": None,
                   "description": "", "url": "", "todo": value.upper() == "VTODO"}
        elif name == "END" and value.upper() in ("VEVENT", "VTODO"):
            if cur is not None and cur.get("start") is not None and not cur.get("cancelled"):
                events.append(cur)
            cur = None
        elif cur is None:
            continue
        elif name == "SUMMARY":
            cur["summary"] = _unescape(value) or "(no title)"
        elif name == "LOCATION":
            cur["location"] = _unescape(value)
        elif name == "DESCRIPTION":
            cur["description"] = _unescape(value)[:2000]
        elif name == "URL":
            cur["url"] = value.strip()
        elif name == "DUE" and cur.get("todo"):
            try:
                cur["start"] = cur["end"] = parse_dt(value, params, local_tz)
            except ValueError:
                pass
        elif name in ("DTSTART", "DTEND"):
            try:
                cur["start" if name == "DTSTART" else "end"] = parse_dt(value, params, local_tz)
            except ValueError:
                pass
        elif name == "RRULE":
            cur["rrule"] = dict(p.split("=", 1) for p in value.split(";") if "=" in p)
        elif name == "EXDATE":
            for v in value.split(","):
                try:
                    cur["exdates"].add(_key(parse_dt(v, params, local_tz)))
                except ValueError:
                    pass
        elif name == "STATUS" and value.upper() in ("CANCELLED", "COMPLETED"):
            cur["cancelled"] = True
    return events


def _key(dt) -> str:
    if isinstance(dt, datetime):
        return dt.astimezone(timezone.utc).strftime("%Y%m%dT%H%M%S")
    return dt.strftime("%Y%m%d")


def _as_dt(d, local_tz) -> datetime:
    if isinstance(d, datetime):
        return d
    return datetime(d.year, d.month, d.day, tzinfo=local_tz)


def occurrences(ev: dict, after: datetime, local_tz=None) -> Iterator[datetime]:
    """Start times (aware datetimes) of this event that end after `after`, in order."""
    local_tz = local_tz or after.tzinfo
    start = ev["start"]
    first = _as_dt(start, local_tz)
    end = ev.get("end")
    length = (_as_dt(end, local_tz) - first) if end is not None else (
        timedelta(days=1) if not isinstance(start, datetime) else timedelta(0))
    rule = ev.get("rrule") or {}
    freq = rule.get("FREQ", "").upper()
    if freq not in ("DAILY", "WEEKLY"):
        if first + length > after or first >= after:
            yield first
        return
    interval = max(1, int(rule.get("INTERVAL", "1") or 1))
    count = int(rule["COUNT"]) if rule.get("COUNT", "").isdigit() else None
    until = None
    if rule.get("UNTIL"):
        try:
            until = _as_dt(parse_dt(rule["UNTIL"], {}, local_tz), local_tz)
        except ValueError:
            pass
    if freq == "WEEKLY":
        byday = [DAYS[d[-2:]] for d in rule.get("BYDAY", "").split(",") if d[-2:] in DAYS] or [first.weekday()]
    n = 0
    limit = after + timedelta(days=MAX_SCAN_DAYS)
    day = first
    while day <= limit:
        if freq == "DAILY":
            candidates = [day]
            step = timedelta(days=interval)
        else:
            week_start = day - timedelta(days=day.weekday())
            candidates = sorted(week_start + timedelta(days=d) for d in byday)
            candidates = [c for c in candidates if c >= first]
            step = timedelta(weeks=interval)
        for occ in candidates:
            if until is not None and occ > until:
                return
            n += 1
            if count is not None and n > count:
                return
            if _key(occ if isinstance(start, datetime) else occ.date()) in ev["exdates"]:
                continue
            if occ + length > after or occ >= after:
                yield occ
        day = (day - timedelta(days=day.weekday()) + step) if freq == "WEEKLY" else day + step
        if freq == "WEEKLY":
            day = day.replace(hour=first.hour, minute=first.minute, second=first.second)


def join_link(ev: dict) -> Optional[str]:
    """The meeting link in an event (URL, location or description): a known meeting host first."""
    links = []
    for field in ("url", "location", "description"):
        links += _URL_RE.findall(ev.get(field) or "")
    links = [l.rstrip(").]") for l in links]
    for l in links:
        if any(h in (urlparse(l).hostname or "") for h in _JOIN_HOSTS):
            return l
    return links[0] if links else None


def is_due(ev: dict) -> bool:
    """An assignment-style item: a to-do, a zero-length event, or an all-day / untimed one whose
    title says so ("HW 3 due"). A timed "Exam 2, 9-10:15" stays a class you attend."""
    if ev.get("todo"):
        return True
    start, end = ev.get("start"), ev.get("end")
    timed = isinstance(start, datetime)
    if timed and end is not None and end == start:
        return True
    if timed and end is not None:
        return False
    return bool(_DUE_WORDS.search(ev.get("summary") or ""))


def _length(ev: dict, local_tz) -> timedelta:
    start, end = ev["start"], ev.get("end")
    if end is None:
        return timedelta(days=1) if not isinstance(start, datetime) else timedelta(0)
    return _as_dt(end, local_tz) - _as_dt(start, local_tz)


def upcoming(events: List[dict], now: Optional[datetime] = None, count: int = 1,
             classes_only: bool = False) -> List[dict]:
    now = now or datetime.now().astimezone()
    found = []
    for ev in events:
        if classes_only and is_due(ev):
            continue
        for occ in occurrences(ev, now, now.tzinfo):
            length = _length(ev, now.tzinfo)
            found.append({"title": ev["summary"], "location": ev.get("location", ""),
                          "start": occ, "end": occ + length, "all_day": not isinstance(ev["start"], datetime),
                          "now": occ <= now, "join": join_link(ev), "due": is_due(ev)})
            break
    found.sort(key=lambda e: e["start"])
    return found[:count]


def due_soon(events: List[dict], now: Optional[datetime] = None, window: timedelta = DUE_WINDOW,
             limit: int = 8) -> List[dict]:
    """Assignments due from now to now + window, soonest first."""
    now = now or datetime.now().astimezone()
    out = []
    for ev in events:
        if not is_due(ev):
            continue
        for occ in occurrences(ev, now, now.tzinfo):
            if occ < now:
                continue
            if occ - now > window:
                break
            out.append({"title": ev["summary"], "due": occ.timestamp(), "text": _rel(occ, now)})
            break
    out.sort(key=lambda e: e["due"])
    return out[:limit]


def _rel(when: datetime, now: datetime) -> str:
    mins = int((when - now).total_seconds() // 60)
    if mins < 60:
        return f"in {mins} min"
    if when.astimezone(now.tzinfo).date() == now.date():
        return "today " + when.astimezone(now.tzinfo).strftime("%I:%M %p").lstrip("0")
    if when.astimezone(now.tzinfo).date() == now.date() + timedelta(days=1):
        return "tomorrow " + when.astimezone(now.tzinfo).strftime("%I:%M %p").lstrip("0")
    return when.astimezone(now.tzinfo).strftime("%a %b %d").replace(" 0", " ")


_cache: Dict[str, tuple] = {}         # file path -> (mtime, events)


def _parse_file(path: str) -> List[dict]:
    mtime = os.path.getmtime(path)
    hit = _cache.get(path)
    if not hit or hit[0] != mtime:
        with open(path, "r", encoding="utf-8", errors="replace") as f:
            hit = _cache[path] = (mtime, parse_ics(f.read()))
    return hit[1]


def load_events(path: Optional[str] = None) -> List[dict]:
    """The calendar file's events plus every downloaded calendar link's."""
    if path:
        return _parse_file(path)
    out: List[dict] = []
    own = ics_path()
    if own:
        out += _parse_file(own)
    for u in feed_urls():
        cached = os.path.join(CACHE_DIR, f"{feed_id(u)}.ics")
        if os.path.isfile(cached):
            try:
                out += _parse_file(cached)
            except OSError:
                pass
    return out


def describe(ev: dict, now: datetime) -> str:
    mins = int((ev["start"] - now).total_seconds() // 60)
    when = ev["start"].astimezone(now.tzinfo)
    if ev["now"]:
        rel = "happening now"
    elif ev["all_day"]:
        rel = "all day " + ("today" if when.date() == now.date() else when.strftime("%a %b %d"))
    elif mins < 60:
        rel = f"in {mins} min"
    elif mins < 24 * 60:
        rel = f"in {mins // 60} h {mins % 60} min"
    else:
        rel = f"in {mins // (24 * 60)} days"
    at = "" if ev["all_day"] else f" at {when.strftime('%a %b %d, %I:%M %p').replace(' 0', ' ')}"
    loc = f" ({ev['location']})" if ev.get("location") else ""
    return f"{ev['title']}{loc}: {rel}{at}"


def badge(now: Optional[datetime] = None) -> Optional[dict]:
    """{"text": "Next: Lecture in 25 min", ...} for the dashboard, or None (nothing in 24 h).
    While a timed class is on: "Now: CPE 3000 Lecture, 50 min left". Assignments don't count."""
    try:
        events = load_events()
    except OSError:
        return None
    now = now or datetime.now().astimezone()
    nxt = upcoming(events, now, 1, classes_only=True)
    if not nxt or nxt[0]["start"] - now > BADGE_WINDOW:
        return None
    ev = nxt[0]
    mins = max(0, int((ev["start"] - now).total_seconds() // 60))
    left = None
    if ev["now"]:
        if not ev["all_day"] and ev["end"] > now:
            left = int((ev["end"] - now).total_seconds() // 60)
            text = f"Now: {ev['title']}, {left} min left"
        else:
            text = f"Now: {ev['title']}"
    elif mins < 60:
        text = f"Next: {ev['title']} in {mins} min"
    else:
        text = f"Next: {ev['title']} in {mins // 60} h {mins % 60} min"
    out = {"text": text, "title": ev["title"], "minutes": mins, "start": ev["start"].timestamp(),
           "left": left}
    if ev.get("join") and (ev["now"] or ev["start"] - now <= timedelta(minutes=15)):
        out["join"] = ev["join"]
    return out


def due_badge(now: Optional[datetime] = None) -> List[dict]:
    try:
        return due_soon(load_events(), now)
    except OSError:
        return []


# ── background: refresh links, heads-up before a class ───────────────

_announced: set = set()


def heads_up(now: Optional[datetime] = None, notify=None) -> List[str]:
    """Notices for classes starting within 10 min (once each). Returns their titles."""
    now = now or datetime.now().astimezone()
    out = []
    try:
        events = load_events()
    except OSError:
        return out
    for ev in upcoming(events, now, 5, classes_only=True):
        if ev["all_day"] or ev["now"] or ev["start"] - now > HEADS_UP:
            continue
        key = (ev["title"], ev["start"].timestamp())
        if key in _announced:
            continue
        _announced.add(key)
        mins = max(1, int((ev["start"] - now).total_seconds() // 60))
        body = "Join from the dashboard." if ev.get("join") else (ev.get("location") or "")
        if notify is None:
            from modules import activity_feed
            notify = activity_feed.notify
        notify(f"{ev['title']} in {mins} min", body, "attention", f"class-{int(key[1])}")
        out.append(ev["title"])
    return out


class Monitor(threading.Thread):
    """Refreshes calendar links every 30 min and checks for heads-ups every minute."""

    def __init__(self):
        super().__init__(name="calendar-monitor", daemon=True)
        self._stop = threading.Event()

    def run(self):
        last_refresh = 0.0
        while not self._stop.is_set():
            if feed_urls() and time.time() - last_refresh >= REFRESH_S:
                last_refresh = time.time()
                try:
                    refresh_feeds()
                except Exception:
                    pass
            try:
                heads_up()
            except Exception:
                pass
            self._stop.wait(60)

    def stop(self):
        self._stop.set()


_monitor: Optional[Monitor] = None


def install() -> None:
    global _monitor
    if _monitor is None:
        _monitor = Monitor()
        _monitor.start()


async def run_tool(name: str, args, ctx) -> str:
    if name != "calendar_next_event":
        return f"Error: unknown calendar tool {name}."
    if not available():
        return ("Error: no calendar yet. Add a calendar link on the dashboard, or set LUMI_ICS_PATH in "
                ".env to an exported .ics file.")
    args = args if isinstance(args, dict) else {}
    try:
        count = max(1, min(10, int(args.get("count") or 1)))
    except (TypeError, ValueError):
        count = 1
    try:
        events = load_events()
    except OSError as e:
        return f"Error: couldn't read the calendar ({e})."
    now = datetime.now().astimezone()
    nxt = upcoming(events, now, count, classes_only=True)
    lines = [describe(ev, now) for ev in nxt] or ["Nothing upcoming on the calendar."]
    due = due_soon(events, now)
    if due:
        lines.append("Due soon: " + "; ".join(f"{d['title']} ({d['text']})" for d in due))
    return "\n".join(lines)
