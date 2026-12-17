"""
Boot-time wiring for the Cove-style features: the local Event API, the Island's copy of the
Agent Activity Feed, the Screenshot Shelf watcher, the calendar badge and the phone relay.
main.py calls install() once; each piece fails soft (Lumi boots without it).
"""

from __future__ import annotations

from typing import List, Optional

from modules import activity_feed

_watcher = None


def _island_push(snap: dict) -> None:
    from modules import hitl_server
    hitl_server.broadcast_threadsafe(snap)     # the Island renders "activity_update"


def check_screenshots() -> List[str]:
    """Look for new captures now (the dashboard's Refresh button)."""
    if _watcher is None:
        from modules import screenshot_shelf
        fresh = screenshot_shelf.scan()
        if fresh:
            activity_feed.notify("New screenshot", fresh[0], "info", "screenshot")
        return fresh
    return _watcher.check_now()


def install(signals=None) -> None:
    global _watcher
    from modules import event_server, screenshot_shelf, calendar_awareness, phone_relay
    from modules import claude_hooks, quick_timer, sports, system_status
    from modules import github_ci, notification_mirror, file_shelf, holodex
    activity_feed.register(_island_push)
    activity_feed.add_extra("screenshots", screenshot_shelf.list_recent)
    activity_feed.add_extra("next_event", calendar_awareness.badge)
    activity_feed.add_extra("due_soon", calendar_awareness.due_badge)
    activity_feed.add_extra("claude", claude_hooks.snapshot_extra)
    activity_feed.add_extra("timers", quick_timer.snapshot_extra)
    activity_feed.add_extra("sports", sports.snapshot_extra)
    activity_feed.add_extra("system", system_status.snapshot_extra)
    activity_feed.add_extra("ci", github_ci.snapshot_extra)
    activity_feed.add_extra("os_notifications", notification_mirror.snapshot_extra)
    activity_feed.add_extra("shelf", file_shelf.snapshot_extra)
    activity_feed.add_extra("holodex", holodex.snapshot_extra)
    event_server.start()
    try:
        from modules import chat_cards
        chat_cards.install(signals)           # approvals, agent runs, timers as chat cards (v1.2)
    except Exception as e:
        print(f"[cards] chat cards not started ({type(e).__name__}: {e}).")
    for name, start in (("calendar links", calendar_awareness.install), ("sports", sports.install),
                        ("camera/mic and battery", system_status.install), ("GitHub CI", github_ci.install),
                        ("notification mirror", notification_mirror.install), ("clipboard shelf", file_shelf.install),
                        ("Holodex", holodex.install)):
        try:
            start()
        except Exception as e:
            print(f"[activity] {name} monitor not started ({type(e).__name__}: {e}).")
    try:
        _watcher = screenshot_shelf.Watcher(
            lambda names: activity_feed.notify("New screenshot", names[0], "info", "screenshot"))
        _watcher.start()
    except Exception as e:
        print(f"[shelf] screenshot watcher not started ({e}).")
    try:
        from modules import job_tracker
        job_tracker.install(signals)          # resume matches + application status popups
    except Exception as e:
        print(f"[jobs] tracker not started ({type(e).__name__}: {e}).")
    try:
        from modules import trading_scanner
        trading_scanner.install()             # weekday preview scans; never orders anything
    except Exception as e:
        print(f"[signals] scanner not started ({type(e).__name__}: {e}).")
    try:
        from modules import updater
        updater.install(signals)              # installed copies take releases when idle
    except Exception as e:
        print(f"[update] updater not started ({type(e).__name__}: {e}).")
    try:
        phone_relay.install()
    except Exception as e:
        print(f"[phone] relay not started ({type(e).__name__}: {e}).")
