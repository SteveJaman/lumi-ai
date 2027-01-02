"""
Web routes for the dashboard's Cove-style cards (host only: none is on the remote allowlist).

    GET  /api/calendar/feeds            the calendar links, without their secret parts
    POST /api/calendar/feeds            {"url"}    add a link (downloads it now)
    POST /api/calendar/feeds/remove     {"id"}
    GET  /api/sports/{league}           today's games (nba | nfl | cfb)
    POST /api/sports/pin                {"league", "id"} or {"unpin": true}
    POST /api/timers                    {"minutes", "label"?}
    POST /api/timers/cancel             {"id"}
    POST /api/shelf/upload              multipart "file" parts (50 MB each)
    GET  /api/shelf/file/{name}         download a shelf file
    POST /api/shelf                     {"action": delete|convert|keep|open|clip|clear_clips, ...}
    GET  /api/files/find?q=             search your Desktop, Documents, Downloads...
    POST /api/claude/reply              {"id", "text"}  resume a Claude Code session with a reply
    POST /api/ci                        {"action": rerun|deploy|repos|refresh, ...}  (button clicks only)
    GET  /api/holodex                   your Holodex channels and orgs
    GET  /api/holodex/org?name=Hololive everyone live / upcoming in one group (Holodex's org view)
    GET  /api/holodex/browse?what=      talents or clips of a group, or one talent
    POST /api/holodex                   {"action": add|remove|group_add|group_remove|orgs|groups|refresh, ...}
    GET  /api/connections               what is set up (hooks, GitHub token, mirrors, extension token)

Logged in for all; POSTs also check the origin and the CSRF token.
"""

from __future__ import annotations

import asyncio
import os


def register(router, server) -> None:
    from aiohttp import web
    from modules.socketIO import _json_error
    from modules import activity_feed, calendar_awareness, quick_timer, sports

    async def run(fn, *a):
        return await asyncio.get_running_loop().run_in_executor(None, fn, *a)

    async def body_of(request):
        if not server._current_user(request):
            return None, _json_error(401, "Not logged in.")
        if not server._origin_ok(request):
            return None, _json_error(403, "Bad origin.")
        try:
            body = await request.json()
        except Exception:
            body = {}
        body = body if isinstance(body, dict) else {}
        ok, why = server._require_csrf(request, body)
        if not ok:
            return None, _json_error(403, why or "Bad CSRF token.")
        return body, None

    async def feeds_list(request):
        if not server._current_user(request):
            return _json_error(401, "Not logged in.")
        return web.json_response({"feeds": calendar_awareness.list_feeds()})

    async def feeds_add(request):
        body, err = await body_of(request)
        if err:
            return err
        try:
            feed = await run(calendar_awareness.add_feed, str(body.get("url") or ""))
        except ValueError as e:
            return _json_error(400, str(e))
        activity_feed.touch()
        return web.json_response({"feed": feed, "feeds": calendar_awareness.list_feeds()})

    async def feeds_remove(request):
        body, err = await body_of(request)
        if err:
            return err
        ok = await run(calendar_awareness.remove_feed, str(body.get("id") or ""))
        activity_feed.touch()
        return web.json_response({"ok": ok, "feeds": calendar_awareness.list_feeds()})

    async def sports_games(request):
        if not server._current_user(request):
            return _json_error(401, "Not logged in.")
        try:
            rows = await run(sports.games, request.match_info.get("league", ""))
        except sports.SportsError as e:
            return _json_error(502, str(e))
        return web.json_response({"games": rows, "pinned": sports.snapshot_extra()})

    async def sports_pin(request):
        body, err = await body_of(request)
        if err:
            return err
        try:
            if body.get("unpin"):
                await run(sports.unpin)
            else:
                await run(sports.pin, str(body.get("league") or ""), str(body.get("id") or ""))
        except sports.SportsError as e:
            return _json_error(400, str(e))
        activity_feed.touch()
        return web.json_response({"pinned": sports.snapshot_extra()})

    async def timer_start(request):
        body, err = await body_of(request)
        if err:
            return err
        try:
            t = quick_timer.shared().start(float(body.get("minutes")) * 60, str(body.get("label") or ""))
        except (TypeError, ValueError) as e:
            return _json_error(400, str(e) if "timer" in str(e).lower() else "minutes must be a number.")
        activity_feed.touch()
        return web.json_response({"timer": t})

    async def timer_cancel(request):
        body, err = await body_of(request)
        if err:
            return err
        t = quick_timer.shared().cancel(str(body.get("id") or "0"))
        activity_feed.touch()
        return web.json_response({"ok": t is not None})

    # ── shelf, files, clipboard ──
    from modules import file_shelf, claude_hooks, github_ci, event_server

    def logged(request):
        return server._current_user(request)

    async def shelf_upload(request):
        if not logged(request):
            return _json_error(401, "Not logged in.")
        if not server._origin_ok(request):
            return _json_error(403, "Bad origin.")
        ok, why = server._require_csrf(request, {"csrf": request.headers.get("X-CSRF-Token", "")})
        if not ok:
            return _json_error(403, why or "Bad CSRF token.")
        try:
            reader = await request.multipart()
        except Exception:
            return _json_error(400, "Send the file as multipart/form-data.")
        saved = []
        async for part in reader:
            if part.name != "file" or not part.filename:
                continue
            chunks = []
            size = 0
            while True:
                chunk = await part.read_chunk(256 * 1024)
                if not chunk:
                    break
                size += len(chunk)
                if size > file_shelf.MAX_FILE:
                    return _json_error(413, "Files on the shelf are up to 50 MB.")
                chunks.append(chunk)
            try:
                saved.append(await run(file_shelf.save_stream, part.filename, chunks))
            except file_shelf.ShelfError as e:
                return _json_error(400, str(e))
        activity_feed.touch()
        return web.json_response({"saved": saved, "items": file_shelf.list_items()})

    async def shelf_file(request):
        if not logged(request):
            return _json_error(401, "Not logged in.")
        p = file_shelf.path_for(request.match_info.get("name", ""))
        if not p:
            return _json_error(404, "Not on the shelf.")
        return web.FileResponse(p, headers={"Content-Disposition": f'attachment; filename="{os.path.basename(p)}"',
                                            "X-Content-Type-Options": "nosniff", "Cache-Control": "private, no-store"})

    async def shelf_action(request):
        body, err = await body_of(request)
        if err:
            return err
        action = str(body.get("action") or "")
        try:
            if action == "delete":
                await run(file_shelf.delete, str(body.get("name") or ""))
                out = {}
            elif action == "convert":
                names = body.get("names") if isinstance(body.get("names"), list) else []
                out = {"made": await run(file_shelf.convert, [str(n) for n in names][:30], str(body.get("to") or ""))}
            elif action == "keep":
                out = {"item": await run(file_shelf.keep, str(body.get("path") or ""))}
            elif action == "open":
                if not server._is_local(request):
                    return _json_error(403, "Only on this PC.")
                await run(file_shelf.open_file, str(body.get("path") or ""))
                out = {}
            elif action == "clip":
                text = file_shelf.clip_text(str(body.get("id") or ""))
                if text is None:
                    return _json_error(404, "That clip is gone.")
                out = {"text": text}
            elif action == "clear_clips":
                file_shelf.clear_clips()
                out = {}
            else:
                return _json_error(400, "Unknown shelf action.")
        except file_shelf.ShelfError as e:
            return _json_error(400, str(e))
        except Exception as e:
            return _json_error(500, f"{type(e).__name__}: {str(e)[:160]}")
        activity_feed.touch()
        return web.json_response({"ok": True, **out, "items": file_shelf.list_items()})

    async def files_find(request):
        if not logged(request):
            return _json_error(401, "Not logged in.")
        q = request.query.get("q", "")[:100]
        return web.json_response({"results": await run(file_shelf.find, q)})

    # ── Claude Code reply, GitHub, connections ──
    async def claude_reply(request):
        body, err = await body_of(request)
        if err:
            return err
        try:
            out = await run(claude_hooks.reply, str(body.get("id") or ""), str(body.get("text") or ""))
        except ValueError as e:
            return _json_error(400, str(e))
        return web.json_response({"ok": True, **out})

    async def ci_action(request):
        body, err = await body_of(request)
        if err:
            return err
        action = str(body.get("action") or "")
        try:
            if action == "rerun":
                await run(github_ci.rerun_failed, str(body.get("repo") or ""), int(body.get("run_id") or 0))
                msg = "Re-running the failed jobs."
            elif action == "deploy":
                msg = f"Started {await run(github_ci.run_deploy, str(body.get('repo') or ''), str(body.get('branch') or 'main'))}."
            elif action == "repos":
                names = body.get("repos") if isinstance(body.get("repos"), list) else []
                msg = "Repos: " + ", ".join(await run(github_ci.set_repos, names))
            elif action == "refresh":
                msg = "Checking GitHub."
            else:
                return _json_error(400, "Unknown action.")
        except (github_ci.GitHubError, ValueError) as e:
            return _json_error(400, str(e))
        github_ci.poke()
        return web.json_response({"ok": True, "message": msg})

    async def sources_get(request):
        if not logged(request) or not server._is_local(request):
            return _json_error(401, "Host only.")
        from modules import notification_mirror
        import lumi_platform
        ok = lumi_platform.feature_available("notification_mirror")
        return web.json_response({"sources": notification_mirror.sources(), "all": notification_mirror.mirrors_all(),
                                  "unavailable": "" if ok else lumi_platform.unavailable_reason("notification_mirror")})

    async def sources_set(request):
        body, err = await body_of(request)
        if err:
            return err
        if not server._is_local(request):
            return _json_error(401, "Host only.")
        from modules import notification_mirror, activity_feed
        try:
            state = notification_mirror.set_source(str(body.get("source") or ""), body.get("on") is True)
        except ValueError as e:
            return _json_error(400, str(e))
        activity_feed.touch()
        return web.json_response({"sources": state})

    async def connections(request):
        if not logged(request) or not server._is_local(request):
            return _json_error(401, "Host only.")
        settings = os.path.join(os.path.expanduser("~"), ".claude", "settings.json")
        try:
            hooked = "lumi_claude_hook.py" in open(settings, encoding="utf-8").read()
        except OSError:
            hooked = False
        from modules import notification_mirror
        import lumi_platform
        from lumi_platform import extras as lp_extras

        def _uniq_extras():
            seen = set()
            for s in lp_extras.skipped():
                if s["extra"] not in seen:
                    seen.add(s["extra"])
                    yield s
        return web.json_response({
            "claude_hooks": hooked, "github": bool(github_ci.token()), "github_repos": github_ci.repos(),
            "notifications": notification_mirror.mirrors_all(), "clipboard": file_shelf.clipboard_enabled(),
            "calendar_links": len(calendar_awareness.feed_urls()),
            "extension_token": event_server.extension_token(),
            # what this device can't do yet, and the extras start-up left out (lumi_platform)
            "platform": lumi_platform.os_label(),
            "unavailable": [r["reason"] for r in lumi_platform.report() if not r["available"]],
            "not_installed": [{"label": s["label"], "hint": s["hint"]} for s in _uniq_extras()]})

    from modules import holodex

    async def holo_get(request):
        if not logged(request):
            return _json_error(401, "Not logged in.")
        if request.query.get("now") == "1":       # who is live, from the last check: no request to Holodex
            return web.json_response({**holo_state(), "now": holodex.snapshot_extra()})
        return web.json_response(await asyncio.get_running_loop().run_in_executor(None, holo_state, True))

    def holo_state(names=False):
        out = {**holodex.load_config(), "key": bool(holodex.api_key()), "shown": holodex.shown_groups()}
        return {**out, "all_groups": holodex.org_names()} if names else out

    async def holo_post(request):
        body, err = await body_of(request)
        if err:
            return err
        action = str(body.get("action") or "")
        loop = asyncio.get_running_loop()
        try:
            if action == "refresh":             # wait for it, so the button can say how it went
                if not holodex.api_key():
                    return _json_error(400, "Add HOLODEX_API_KEY to .env first.")
                await loop.run_in_executor(None, holodex.refresh)
                return web.json_response({**holo_state(), "error": (holodex.snapshot_extra() or {}).get("error")})
            if action in ("group_add", "group_remove"):
                fn = holodex.add_group if action == "group_add" else holodex.remove_group
                await loop.run_in_executor(None, fn, str(body.get("group") or ""))
                return web.json_response(holo_state())
            if action == "add":
                holodex.add_channel(str(body.get("channel") or ""))
            elif action == "remove":
                holodex.remove_channel(str(body.get("channel") or ""))
            elif action == "orgs":
                holodex.set_orgs(body.get("orgs") if isinstance(body.get("orgs"), list) else [])
            elif action == "groups":
                holodex.set_groups(body.get("groups") if isinstance(body.get("groups"), list) else [])
            else:
                return _json_error(400, "Unknown action.")
        except ValueError as e:
            return _json_error(400, str(e))
        holodex.poke()
        return web.json_response(holo_state())

    async def holo_org(request):
        if not logged(request):
            return _json_error(401, "Not logged in.")
        if not holodex.api_key():
            return _json_error(400, "Add HOLODEX_API_KEY to .env first.")
        loop = asyncio.get_running_loop()
        try:
            return web.json_response(await loop.run_in_executor(
                None, lambda: holodex.org_streams(request.query.get("name", ""),
                                                  fresh=request.query.get("fresh") == "1")))
        except ValueError as e:
            return _json_error(400, str(e))
        except holodex.HolodexError as e:
            return _json_error(502, str(e))

    async def holo_browse(request):                 # groups' members and clips, from Holodex's own API
        if not logged(request):
            return _json_error(401, "Not logged in.")
        if not holodex.api_key():
            return _json_error(400, "Add HOLODEX_API_KEY to .env first.")
        q = request.query
        try:
            offset = int(q.get("offset") or 0) if str(q.get("offset") or "0").isdigit() else 0
            return web.json_response(await asyncio.to_thread(holodex.browse, q.get("what", ""), q.get("org", ""), q.get("id", ""), q.get("lang", ""), offset))
        except ValueError as e:
            return _json_error(400, str(e))
        except holodex.HolodexError as e:
            return _json_error(502, str(e))

    router.add_get("/api/holodex", holo_get)
    router.add_get("/api/holodex/browse", holo_browse)
    router.add_get("/api/holodex/org", holo_org)
    router.add_post("/api/holodex", holo_post)
    router.add_post("/api/shelf/upload", shelf_upload)
    router.add_get("/api/shelf/file/{name}", shelf_file)
    router.add_post("/api/shelf", shelf_action)
    router.add_get("/api/files/find", files_find)
    router.add_post("/api/claude/reply", claude_reply)
    router.add_post("/api/ci", ci_action)
    router.add_get("/api/connections", connections)
    router.add_get("/api/notifications/sources", sources_get)
    router.add_post("/api/notifications/sources", sources_set)

    router.add_get("/api/calendar/feeds", feeds_list)
    router.add_post("/api/calendar/feeds", feeds_add)
    router.add_post("/api/calendar/feeds/remove", feeds_remove)
    router.add_get("/api/sports/{league}", sports_games)
    router.add_post("/api/sports/pin", sports_pin)
    router.add_post("/api/timers", timer_start)
    router.add_post("/api/timers/cancel", timer_cancel)
