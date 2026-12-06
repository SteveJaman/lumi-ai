"""Calendar awareness (modules/calendar_awareness.py): built-in ICS parser and the tool."""
import asyncio
from datetime import datetime, timedelta, timezone
from zoneinfo import ZoneInfo

import pytest

from modules import calendar_awareness as cal

NY = ZoneInfo("America/New_York")


@pytest.fixture(autouse=True)
def _no_real_calendar_links(tmp_path, monkeypatch):
    """Keep this PC's own class-calendar links (data/tasks/calendar_feeds.json) out of the tests."""
    monkeypatch.setattr(cal, "FEEDS_PATH", str(tmp_path / "calendar_feeds.json"))


def ics(*events):
    body = "".join("BEGIN:VEVENT\r\n" + e.strip().replace("\n", "\r\n") + "\r\nEND:VEVENT\r\n" for e in events)
    return "BEGIN:VCALENDAR\r\nVERSION:2.0\r\n" + body + "END:VCALENDAR\r\n"


def at(*a):
    return datetime(*a, tzinfo=NY)


def test_utc_tzid_and_folded_summary():
    text = ics("SUMMARY:Very long\n  meeting title\nDTSTART:20260105T140000Z\nDTEND:20260105T150000Z",
               "SUMMARY:Lab\nDTSTART;TZID=America/New_York:20260105T100000")
    evs = cal.parse_ics(text, NY)
    assert evs[0]["summary"] == "Very long meeting title"
    assert evs[0]["start"] == datetime(2026, 1, 5, 14, tzinfo=timezone.utc)
    assert evs[1]["start"] == at(2026, 1, 5, 10)


def test_next_event_and_ongoing():
    evs = cal.parse_ics(ics("SUMMARY:A\nDTSTART;TZID=America/New_York:20260105T090000\n"
                            "DTEND;TZID=America/New_York:20260105T100000",
                            "SUMMARY:B\nDTSTART;TZID=America/New_York:20260105T120000"), NY)
    nxt = cal.upcoming(evs, at(2026, 1, 5, 9, 30), 2)
    assert [e["title"] for e in nxt] == ["A", "B"] and nxt[0]["now"]
    assert cal.upcoming(evs, at(2026, 1, 5, 10, 30))[0]["title"] == "B"
    assert cal.upcoming(evs, at(2026, 1, 6)) == []


def test_weekly_byday_with_exdate_and_until():
    evs = cal.parse_ics(ics(
        "SUMMARY:CS 3305\nDTSTART;TZID=America/New_York:20260105T110000\n"
        "RRULE:FREQ=WEEKLY;BYDAY=MO,WE;UNTIL=20260131T000000Z\n"
        "EXDATE;TZID=America/New_York:20260107T110000"), NY)
    # Mon Jan 5 has passed; Wed Jan 7 is excluded; next is Mon Jan 12
    assert cal.upcoming(evs, at(2026, 1, 5, 12))[0]["start"] == at(2026, 1, 12, 11)
    assert cal.upcoming(evs, at(2026, 1, 12, 12))[0]["start"] == at(2026, 1, 14, 11)
    assert cal.upcoming(evs, at(2026, 2, 1)) == []                      # past UNTIL


def test_daily_interval_and_count():
    evs = cal.parse_ics(ics("SUMMARY:Pill\nDTSTART;TZID=America/New_York:20260101T080000\n"
                            "RRULE:FREQ=DAILY;INTERVAL=2;COUNT=3"), NY)
    assert cal.upcoming(evs, at(2026, 1, 2))[0]["start"] == at(2026, 1, 3, 8)
    assert cal.upcoming(evs, at(2026, 1, 5, 9)) == []                    # 1st, 3rd, 5th only


def test_all_day_and_cancelled():
    evs = cal.parse_ics(ics("SUMMARY:Holiday\nDTSTART;VALUE=DATE:20260119",
                            "SUMMARY:Gone\nSTATUS:CANCELLED\nDTSTART:20260119T150000Z"), NY)
    assert len(evs) == 1
    nxt = cal.upcoming(evs, at(2026, 1, 19, 13))[0]
    assert nxt["all_day"] and nxt["now"]
    assert "all day today" in cal.describe(nxt, at(2026, 1, 19, 13)) or "happening now" in cal.describe(nxt, at(2026, 1, 19, 13))


def test_describe_minutes():
    ev = {"title": "Lecture", "location": "J-201", "start": at(2026, 1, 5, 10), "all_day": False, "now": False}
    assert cal.describe(ev, at(2026, 1, 5, 9, 35)).startswith("Lecture (J-201): in 25 min")


def test_badge_window(tmp_path, monkeypatch):
    f = tmp_path / "c.ics"
    f.write_text(ics("SUMMARY:Lecture\nDTSTART;TZID=America/New_York:20260105T100000"), encoding="utf-8")
    monkeypatch.setenv("LUMI_ICS_PATH", str(f))
    cal._cache.update(path=None, mtime=None, events=[])
    assert cal.badge(at(2026, 1, 5, 9, 35))["text"] == "Next: Lecture in 25 min"
    assert cal.badge(at(2026, 1, 3, 9)) is None                         # more than 24 h away
    monkeypatch.setenv("LUMI_ICS_PATH", str(tmp_path / "missing.ics"))
    assert cal.badge() is None and not cal.available()


def test_tool(tmp_path, monkeypatch):
    soon = datetime.now().astimezone() + timedelta(minutes=30)
    f = tmp_path / "c.ics"
    f.write_text(ics(f"SUMMARY:Standup\nDTSTART:{soon.astimezone(timezone.utc):%Y%m%dT%H%M%S}Z"), encoding="utf-8")
    monkeypatch.setenv("LUMI_ICS_PATH", str(f))
    out = asyncio.run(cal.run_tool("calendar_next_event", {"count": 3}, None))
    assert out.startswith("Standup: in 2") or out.startswith("Standup: in 3")
    monkeypatch.delenv("LUMI_ICS_PATH")
    assert "LUMI_ICS_PATH" in asyncio.run(cal.run_tool("calendar_next_event", {}, None))


def test_schema_is_short():
    desc = cal.TOOL_SCHEMAS[0]["function"]["description"]
    assert desc.count(". ") < 2 and len(desc) < 200


@pytest.mark.parametrize("bad", ["not a calendar", "BEGIN:VEVENT\r\nSUMMARY:x\r\nEND:VEVENT", ""])
def test_bad_input_is_harmless(bad):
    assert cal.upcoming(cal.parse_ics(bad, NY), at(2026, 1, 1)) == []
