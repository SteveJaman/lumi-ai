"""The Game Room by itself, for working on it: the real rules, matches, web page and API, without Lumi running.

    python scripts/gameroom_dev.py --port 5199 [--model]

Its records go to a temporary folder. Without --model the sisters play like computer opponents (their matches say so) and stay
quiet, so no graphics card is needed. Open http://127.0.0.1:5199/dev#<game> to start one at once: ?players=me,bot  me,lumi  lumi,lux
"""

import argparse
import asyncio
import os
import sys
import tempfile

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
os.chdir(ROOT)

PAGE = """<!doctype html><html lang="en" data-theme="%s"><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1"><title>Game Room (dev)</title>
<link rel="stylesheet" href="/web/style.css"><link rel="stylesheet" href="/web/gameroom/gameroom.css"><style>body{margin:0;overflow:auto}#root{padding:16px;height:100vh;box-sizing:border-box}</style>
<div id="root" class="gr"></div><script type="module">
import { mountTable } from '/web/gameroom/table.js';
const j = async (u, b) => { const r = await fetch(u, b ? { method: 'POST', body: JSON.stringify(b), headers: { 'Content-Type': 'application/json' } } : {}); const d = await r.json(); if (!r.ok) throw Object.assign(new Error(d.error), { status: r.status }); return d; };
const lobby = await j('/api/gameroom'), q = new URLSearchParams(location.search), g = lobby.games.find((x) => x.id === (location.hash.slice(1) || 'ultimate'));
const who = (q.get('players') || 'me,bot').split(',').map((w) => w === 'bot' ? { who: 'bot', level: q.get('level') || 'easy' } : w); while (who.length < g.seats[0]) who.push({ who: 'bot', level: q.get('level') || 'easy' });
const opts = Object.fromEntries([...q].filter(([k]) => g.options.some((o) => o.key === k)).map(([k, v]) => [k, g.options.find((o) => o.key === k).choices.map((c) => c[0]).find((c) => String(c) === v)]));
let id = q.get('match') || (await j('/api/gameroom', { do: 'start', game: g.id, seats: who.slice(0, g.seats[1]), opts, reveal: true })).id, t;
const open = (m) => { t?.close(); id = m; t = mountTable(document.getElementById('root'), { get: (v) => j(`/api/gameroom/match?id=${id}&since=${v}`), post: (b) => j('/api/gameroom', { id, ...b }), game: (x) => lobby.games.find((y) => y.id === x), leave: () => location.reload(), open }); window.table = t; };
open(id);
</script></html>"""


ROOM = """<!doctype html><html lang="en" data-theme="%s"><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1"><title>Game Room (dev)</title>
<link rel="stylesheet" href="/web/style.css"><style>body{margin:0;overflow:auto}</style><div class="page" style="height:100vh"><div class="page-scroll gr-host"><div id="root"></div></div></div><script type="module">
import { mountGameRoom } from '/web/gameroom/page.js';
const api = async (u, o = {}) => { const r = await fetch(u, { method: o.method || 'GET', headers: { 'Content-Type': 'application/json' }, body: o.body ? JSON.stringify(o.body) : undefined }); const d = await r.json(); if (!r.ok) throw Object.assign(new Error(d.error), { status: r.status }); return d; };
mountGameRoom(document.getElementById('root'), { api });
</script></html>"""


class Server:                                   # what routes.py needs of modules/socketIO.py
    def _current_user(self, r): return {"username": "sam"}
    def _is_local(self, r): return True
    def _origin_ok(self, r): return True
    def _require_csrf(self, r, b): return True, None


def main():
    p = argparse.ArgumentParser()
    p.add_argument("--port", type=int, default=5199)
    p.add_argument("--model", action="store_true")
    a = p.parse_args()
    from aiohttp import web
    from modules.gameroom import guests, mind, night, room, routes, settings, store
    tmp = tempfile.mkdtemp(prefix="gameroom-")
    store.PATH, settings.PATH, guests.PATH = (os.path.join(tmp, x) for x in ("g.db", "s.json", "i.json"))
    r = room.Room()
    if not a.model:
        settings.save({"commentary": "quiet"})
        mind.decide = lambda m, seat, try_it, talk, rng: (m.game.bot(m.view(seat), seat, "medium", rng), "bot", "")
    app = web.Application(client_max_size=2 ** 20)
    routes.register(app.router, Server(), r)
    night.shared(r)
    app.router.add_get("/dev", lambda q: web.Response(text=PAGE % (q.query.get("theme") if q.query.get("theme") in ("light", "dark") else "dark"), content_type="text/html"))

    app.router.add_get("/dev/room", lambda q: web.Response(text=ROOM % ("light" if q.query.get("theme") == "light" else "dark"), content_type="text/html"))

    async def file(q):
        path = os.path.normpath(os.path.join(ROOT, "web", q.match_info["tail"]))
        return web.FileResponse(path, headers={"Cache-Control": "no-store"}) if path.startswith(os.path.join(ROOT, "web") + os.sep) and os.path.isfile(path) else web.Response(status=404)
    app.router.add_get("/web/{tail:.*}", file)
    asyncio.set_event_loop(asyncio.new_event_loop())
    web.run_app(app, host="127.0.0.1", port=a.port, print=lambda *_: print(f"http://127.0.0.1:{a.port}/dev  records in {tmp}", flush=True))


if __name__ == "__main__":
    main()
