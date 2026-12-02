"""
Calendar awareness: Lumi knows what's next on your calendar from a local .ics file.

Set LUMI_ICS_PATH in .env to an exported calendar file (Google Calendar export, Outlook
"Save calendar", a class schedule...). Read-only; nothing leaves the PC.

A small built-in parser, no new dependency. It understands what calendar exports use for
"what's next": VEVENT with SUMMARY / LOCATION / DTSTART / DTEND (UTC "Z", TZID=..., floating
local time, or all-day dates), RRULE with FREQ=DAILY or WEEKLY (INTERVAL, COUNT, UNTIL,
BYDAY), and EXDATE. Monthly/yearly repeats count only their first date.

The tool is calendar_next_event; the dashboard shows "Next: <event> in N min" within 24 h.
"""

from __future__ import annotations

import os
import time
from datetime import date, datetime, timedelta, timezone
from typing import Iterator, List, Optional

AGENT = "operate"
CONFIRM_TOOLS: set = set()
TASKS = {"calendar_next_event": "Checking your calendar"}
BADGE_WINDOW = timedelta(hours=24)
MAX_SCAN_DAYS = 400
DAYS = {"MO": 0, "TU": 1, "WE": 2, "TH": 3, "FR": 4, "SA": 5, "SU": 6}

TOOL_SCHEMAS = [
    {"type": "function", "function": {
        "name": "calendar_next_event",
        "description": "Get the next events from the user's local calendar file (title, start time, minutes away).",
        "parameters": {"type": "object", "properties": {
            "count": {"type": "integer", "description": "how many upcoming events, 1-10 (default 1)"}},
            "required": []}}},
]


def ics_path() -> Optional[str]:
    path = os.environ.get("LUMI_ICS_PATH", "").strip().strip('"')
    return path if path and os.path.isfile(path) else None


def available(ctx=None) -> bool:
    return ics_path() is not None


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
        if name == "BEGIN" and value.upper() == "VEVENT":
            cur = {"summary": "(no title)", "location": "", "exdates": set(), "rrule": None}
        elif name == "END" and value.upper() == "VEVENT":
            if cur is not None and cur.get("start") is not None and not cur.get("cancelled"):
                events.append(cur)
            cur = None
        elif cur is None:
            continue
        elif name == "SUMMARY":
            cur["summary"] = _unescape(value) or "(no title)"
        elif name == "LOCATION":
            cur["location"] = _unescape(value)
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
        elif name == "STATUS" and value.upper() == "CANCELLED":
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


def upcoming(events: List[dict], now: Optional[datetime] = None, count: int = 1) -> List[dict]:
    now = now or datetime.now().astimezone()
    found = []
    for ev in events:
        for occ in occurrences(ev, now, now.tzinfo):
            found.append({"title": ev["summary"], "location": ev.get("location", ""),
                          "start": occ, "all_day": not isinstance(ev["start"], datetime),
                          "now": occ <= now})
            break
    found.sort(key=lambda e: e["start"])
    return found[:count]


_cache = {"path": None, "mtime": None, "events": []}


def load_events(path: Optional[str] = None) -> List[dict]:
    path = path or ics_path()
    if not path:
        return []
    mtime = os.path.getmtime(path)
    if _cache["path"] != path or _cache["mtime"] != mtime:
        with open(path, "r", encoding="utf-8", errors="replace") as f:
            _cache.update(path=path, mtime=mtime, events=parse_ics(f.read()))
    return _cache["events"]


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
    """{"text": "Next: Lecture in 25 min", ...} for the dashboard, or None (nothing in 24 h)."""
    try:
        events = load_events()
    except OSError:
        return None
    now = now or datetime.now().astimezone()
    nxt = upcoming(events, now, 1)
    if not nxt or nxt[0]["start"] - now > BADGE_WINDOW:
        return None
    ev = nxt[0]
    mins = max(0, int((ev["start"] - now).total_seconds() // 60))
    if ev["now"]:
        text = f"Now: {ev['title']}"
    elif mins < 60:
        text = f"Next: {ev['title']} in {mins} min"
    else:
        text = f"Next: {ev['title']} in {mins // 60} h {mins % 60} min"
    return {"text": text, "title": ev["title"], "minutes": mins, "start": ev["start"].timestamp()}


async def run_tool(name: str, args, ctx) -> str:
    if name != "calendar_next_event":
        return f"Error: unknown calendar tool {name}."
    path = ics_path()
    if not path:
        return "Error: no calendar file. Set LUMI_ICS_PATH in .env to an exported .ics file."
    args = args if isinstance(args, dict) else {}
    try:
        count = max(1, min(10, int(args.get("count") or 1)))
    except (TypeError, ValueError):
        count = 1
    try:
        events = load_events(path)
    except OSError as e:
        return f"Error: couldn't read the calendar file ({e})."
    now = datetime.now().astimezone()
    nxt = upcoming(events, now, count)
    if not nxt:
        return "Nothing upcoming on the calendar."
    return "\n".join(describe(ev, now) for ev in nxt)
