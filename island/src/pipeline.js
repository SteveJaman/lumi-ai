/*
 * Lumi Pipeline: her agents at work in her cyberpunk room, Sims-style.
 *
 * Shared by the web app (web/pipeline.js) and Lumi Island (island/src/pipeline.js);
 * scripts/sync_themes.py copies this file (and pixel-office/lumi-sprites.js) over.
 * The art lives in pixel-office/ next to this file: the room from Pixel Agents' tiles
 * and furniture (MIT, github.com/pixel-agents-hq/pixel-agents), and one RPG-Maker-style
 * walk sheet per Lumi, chars/<agent>-sheet.png (4 walk frames x down/up/right), from
 * scripts/lumi_pixel_art.py or scripts/generate_sprites.py. pixel-office/lumi-sprites.js
 * describes the layout. Her feet (the bottom-centre of the cell) stand on her tile's centre.
 *
 *   const pl = LumiPipeline.mount(wrapperEl, {
 *     base: '/web/pixel-office/',                 // where the baked art is
 *     onDecision: (id, 'approve' | 'decline') => {},
 *   });
 *   pl.update(agents);      // agent_update payload: {chat: {status, visual_state, task, progress, model, model_name}, ...}
 *   pl.setApprovals(list);  // [{id, tool, agent, preview}]
 *   pl.setMood(mood);       // {valence, arousal, frustration, curiosity, boredom}; normally from
 *                           // the backend's mood_update (window.lumiMood + the 'lumi-mood' event)
 *   pl.setPersona({mode, speaker});   // who's in the chat: mode lumi | shadow (Lux) | duo; speaker lumi | shadow | ''
 *   pl.setStyle('art' | 'pixel');     // the illustrated office (default) or the pixel one
 *   pl.setRoomArt(url | '');          // another picture of the same illustrated room (a holiday); '' is the usual one
 *   pl.setRoom(room | null);          // an agent team's room (one of modules/office_rooms.py's), or her own
 *   pl.destroy();
 *
 * Two offices, one simulation. The illustrated one (office/ next to pixel-office/, built by
 * scripts/build_office_art.py) is a painted room with one still per pose, eight per figure:
 * Lumi, Lux or a helper robot. room.js has its walk grid, seats, furniture outlines and pose
 * anchors. The Chat role is whichever sister is in the chat (in Duo Lumi has the desk and Lux
 * stands beside it); every other role is a helper. The pixel office is used when that art
 * can't load or the button in the corner picks it. Poses follow real state only: a raised hand is a
 * waiting approval, a celebration is a job that just went from working to idle. The sisters
 * are never mirrored. With prefers-reduced-motion nobody strolls, bobs or pulses, and a move
 * to a station happens at once.
 *
 * Rooms. Without a room this is Lumi's own office, with the six agents above. setRoom() turns it into
 * a project chat's room: Lumi leads, Lux checks, every other agent is a helper at a desk that fits its
 * work (seatRoom). The plan hangs on the whiteboard, a card per step. A step that starts takes its card,
 * or gets a folder from each agent whose result it needs; the last results go to Lumi, and the finished
 * answer lies on her desk. web/office_rooms.js picks the room and draws the cards around the picture.
 *
 * How it plays: a busy agent walks (BFS over the room's walk grid) to its station
 * and types, or reads while it searches; an idle one goes back to its seat. Its
 * monitors switch on while it works. An approval puts the permission bubble over its
 * head and Approve / Decline buttons above it; a finished task shows the green check
 * for 2 s; an error flashes it red.
 *
 * Ambient life (the Sims part): idle for IDLE_BEFORE_AMBIENT_S, a Lumi does things on
 * her own (BEHAVIOR_WEIGHTS): strolls across the room, looks around, stretches, gets
 * coffee and drinks it at her seat, tidies her desk, looks out of the window, checks the
 * server racks; naps slumped at her desk at night (22:00-06:00, after 2 min idle), has
 * a rice ball at lunch (12:00-14:00). A thought bubble shows what she's having, and her
 * halo glows like a plumbob: green when Lumi's mood is good, amber, red when she's
 * frustrated. Mood also sets the pace and the choices. The backend always wins: a new
 * task interrupts whatever she's doing. Ambient time only runs while the canvas is
 * drawn, so it stops while the page is hidden.
 *
 * Click a Lumi for a card: status, task, model, time in this state, her last
 * 5 changes (kept here, not on the server). Click elsewhere or Esc to close.
 *
 * Scale: the 320x192 room is laid out at 2x (a 640x384 "buffer" space); Lumis are 48x96
 * there (a tile and a half wide, three tall). Rendering is crisp and cached, after Pixel
 * Agents' sprite cache: every sprite frame, atlas piece, the floor and the bubbles are
 * scaled ONCE to the current zoom (nearest neighbour, imageSmoothingEnabled = false)
 * into offscreen canvases, and each frame only copies them to whole device pixels. The
 * cache is rebuilt when the zoom changes (a resize). The zoom snaps to a whole number of
 * device pixels per art pixel when one is close. It never drops below MIN_CSS_SCALE:
 * on a narrow canvas (the island) the view is cropped instead and a camera follows
 * whoever is busy or selected (drag to pan). Names, buttons and the card are at native
 * resolution. 30 fps while anyone walks or works, about 8 fps otherwise, nothing while
 * hidden.
 */
(function () {
  'use strict';

  // The team: every agent with a seat in office.js ("agents"), in its "order". It mirrors
  // ROSTER in modules/agent_tracker.py; a new agent there needs a seat here and, optionally,
  // chars/<id>-sheet.png (without one a placeholder in its accent is drawn). These two start
  // as today's team and are refilled from office.js once it loads (adoptRoster).
  const ORDER = ['chat', 'plan', 'research', 'browser', 'build', 'operate'];
  const NAMES = { chat: 'Chat', plan: 'Plan', research: 'Research', browser: 'Browser', build: 'Build', operate: 'Operate' };
  const LEGACY = { lead: 'chat', main: 'chat', office: 'build', minecraft: 'operate', system: 'operate' };
  const agentId = (id) => LEGACY[id] || id;
  function adoptRoster(meta) {
    const seats = meta.agents || {};
    const ids = Object.keys(seats).sort((a, b) => (seats[a].order ?? 99) - (seats[b].order ?? 99));
    if (!ids.length) return;
    ORDER.splice(0, ORDER.length, ...ids);
    for (const id of ids) NAMES[id] = seats[id].name || id.charAt(0).toUpperCase() + id.slice(1);
  }
  const STATUS_LABEL = { idle: 'Idle', thinking: 'Thinking', executing: 'Executing', waiting_approval: 'Needs you', waiting: 'Waiting', error: 'Error' };
  const READING_RE = /web_search|browse|research|search_files|read_file|read_window|reading|searching|triag|recall|library/i;
  const FAST_MS = 33, SLOW_MS = 120;
  const DONE_BUBBLE_S = 2;
  const HISTORY = 5;
  const PIXEL_RS = 2;                           // the pixel room is laid out at 2x
  const MIN_CSS_SCALE = 0.95;                   // css px per art px: never smaller (the camera crops instead)
  const ART_MIN_CSS_SCALE = 0.78;               // the same for the illustrated room
  const STYLE_KEY = 'lumi-office-style';        // 'art' | 'pixel', this viewer's choice
  const POSE_FADE_S = 0.12;                     // one pose melts into the next (or slides, sitting down and getting up)
  const SNAP = 0.18;                            // snap the zoom to a whole number of device px within this

  // ── ambient behaviour ─────────────────────────────────────────
  const IDLE_BEFORE_AMBIENT_S = 8;
  const SLEEP_AFTER_IDLE_S = 120;              // at night
  const NIGHT = [22, 6], LUNCH = [12, 14];      // local hours [from, to)
  const MAX_WALK_PX_S = 64;                     // room px/s; mood can speed her up, never to a run
  // Relative odds of each idle behaviour, per agent (before mood). Sleep and lunch
  // aren't in here: they depend on the clock (see pickBehavior).
  const BEHAVIOR_WEIGHTS = {
    chat:     { deskwork: 5, look: 3, stretch: 2, drink: 2, wander: 1.5, window: 0.5, rack: 0 },
    plan:     { wander: 3, look: 3, window: 2, drink: 1.5, stretch: 1, deskwork: 0, rack: 0.5 },
    research: { deskwork: 4, window: 3, look: 3, wander: 1.5, drink: 1, stretch: 1, rack: 0 },
    browser:  { look: 3, wander: 2, drink: 2, window: 1.5, stretch: 1, deskwork: 0, rack: 0 },
    build:    { deskwork: 5, drink: 2, stretch: 2, look: 1, wander: 1, window: 0.5, rack: 0 },
    operate:  { rack: 5, look: 2, stretch: 1.5, drink: 1, wander: 0.5, deskwork: 0, window: 0 },
    default:  { look: 3, wander: 2, drink: 1.5, stretch: 1.5, window: 1, deskwork: 0, rack: 0 },   // a new agent
  };
  const LUNCH_WEIGHT = 6;                       // added once per lunch window per agent
  const AMBIENT_LABEL = {
    wander: 'strolling around', look: 'looking around', stretch: 'stretching', drink: 'having coffee',
    deskwork: 'tidying up her desk', window: 'looking out the window', rack: 'watching the servers',
    eat: 'having a rice ball', sleep: 'dozing', books: 'looking along the shelves',
  };

  const rand = (a, b) => a + Math.random() * (b - a);
  const inHours = ([from, to], h) => (from <= to ? h >= from && h < to : h >= from || h < to);
  const clamp = (v, lo, hi) => Math.max(lo, Math.min(hi, v));

  let assetsPromise = null;
  function loadAssets(base) {
    if (assetsPromise) return assetsPromise;
    const img = (src) => new Promise((resolve, reject) => {
      const i = new Image();
      i.onload = () => resolve(i);
      i.onerror = () => reject(new Error(`couldn't load ${src}`));
      i.src = base + src;
    });
    const optional = (src) => img(src).catch(() => null);
    const script = (file, ready) => (ready() ? Promise.resolve(ready()) : new Promise((resolve, reject) => {
      const s = document.createElement('script');
      s.src = base + file;
      s.onload = () => (ready() ? resolve(ready()) : reject(new Error(`${file} is empty`)));
      s.onerror = () => reject(new Error(`couldn't load ${base}${file}`));
      document.head.appendChild(s);
    }));
    assetsPromise = Promise.all([
      script('office.js', () => window.LUMI_OFFICE), script('lumi-sprites.js', () => window.LumiSprites),
      img('floor.png'), img('atlas.png'), img('bubble-permission.png'), img('bubble-waiting.png'),
    ]).then(([meta, sprites, floor, atlas, bubblePerm, bubbleDone]) => {
      adoptRoster(meta);                          // who's on the team comes from the room's seats
      return Promise.all(ORDER.map((a) => optional(`chars/${a}-sheet.png`))).then((sheets) => {
        const chars = {};
        ORDER.forEach((a, i) => { chars[a] = sprites.loadAgent(a, sheets[i], meta.agents[a].accent); });
        const fake = ORDER.filter((a) => chars[a].placeholder);
        if (fake.length) console.warn(`[pipeline] no sprite sheet for ${fake.join(', ')}: drawing placeholders. Run scripts/lumi_pixel_art.py.`);
        return { meta, sprites, floor, atlas, bubblePerm, bubbleDone, chars };
      });
    });
    assetsPromise.catch(() => { assetsPromise = null; });
    return assetsPromise;
  }

  // The illustrated office: room.js, the room, every figure's poses and the props.
  let artPromise = null;
  function loadArt(base) {
    if (artPromise) return artPromise;
    const img = (src) => new Promise((resolve, reject) => {
      const i = new Image();
      i.onload = () => resolve(i);
      i.onerror = () => reject(new Error(`couldn't load ${src}`));
      i.src = base + src;
    });
    artPromise = new Promise((resolve, reject) => {
      if (window.LUMI_ROOM) { resolve(window.LUMI_ROOM); return; }
      const s = document.createElement('script');
      s.src = base + 'room.js';
      s.onload = () => (window.LUMI_ROOM ? resolve(window.LUMI_ROOM) : reject(new Error('room.js is empty')));
      s.onerror = () => reject(new Error(`couldn't load ${base}room.js`));
      document.head.appendChild(s);
    }).then((meta) => {
      const jobs = [];
      const figs = {}, props = {};
      for (const [name, f] of Object.entries(meta.figures)) {
        figs[name] = { ...f, poses: {} };
        for (const [pose, p] of Object.entries(f.poses)) {
          jobs.push(img(p.src).then((i) => { figs[name].poses[pose] = { ...p, img: i }; }));
        }
      }
      for (const [name, p] of Object.entries(meta.props)) jobs.push(img(p.src).then((i) => { props[name] = { ...p, img: i }; }));
      let room = null;
      jobs.push(img(meta.room).then((i) => { room = i; }));
      return Promise.all(jobs).then(() => { adoptRoster(meta); return { art: true, meta, room, figs, props }; });
    });
    artPromise.catch(() => { artPromise = null; });
    return artPromise;
  }

  // Which pose a figure holds. "raise" needs a real request and "celebrate" a real completion
  // (cheering); everything else follows what the simulation has it doing.
  function artPose({ status, cheering, doing, sits, board }) {
    if (doing === 'walk') return 'walk';
    if (status === 'waiting_approval') return 'raise';
    if (cheering) return 'celebrate';
    if (doing === 'type') return sits ? 'type' : board ? 'point' : 'read';
    if (doing === 'read') return 'read';
    return doing === 'sleep' ? 'doze' : 'stand';
  }

  // ── a team's room ──
  // Desks by kind of work (modules/office_rooms.py `kind`); whoever is left over gets a free desk, then a
  // spot on the floor as far from everyone else as there is.
  const DESK_FOR = { lead: 'chat', checker: 'browser', reviewer: 'browser', coder: 'build', researcher: 'research', writer: 'operate' };
  const KIND_ACCENT = { lead: '#7fdcff', checker: '#ff5a6e', library: '#ffd166', reviewer: '#ff8fd1', writer: '#ffb454' };
  const MORE_ACCENTS = ['#9be564', '#f0e06a', '#6fb1ff', '#f59ad0', '#5ce0c6', '#d3b1ff'];
  const spotAt = (s) => [s.x ?? s.col * 16 + 8, s.y ?? s.row * 16 + 8];
  function seatRoom(meta, members) {
    const desks = meta.agents, out = {}, left = [];
    const free = new Set(['research', 'browser', 'build', 'operate']);
    const taken = [desks.plan.work, desks.chat.work, desks.chat.rest].map(spotAt);
    const books = meta.spots && meta.spots.books && meta.spots.books[0];
    let shelf = books && members.some((m) => m.kind === 'library'), extra = 0;
    const sit = (m, base, seat) => {
      const accent = KIND_ACCENT[m.kind] || (seat.accent || MORE_ACCENTS[extra++ % MORE_ACCENTS.length]);
      out[m.id] = { glow: [], screens: [], ...seat, base, accent, name: m.name };
      taken.push(spotAt(seat.work), spotAt(seat.rest));
    };
    const atDesk = (m, base) => { free.delete(base); sit(m, base, desks[base]); };
    for (const m of members) {
      const base = DESK_FOR[m.kind];
      if (m.kind === 'lead') sit(m, 'chat', desks.chat);
      else if (base && free.has(base)) atDesk(m, base);
      else if (m.kind === 'library' && shelf) { shelf = false; sit(m, 'plan', { work: books, rest: desks.plan.rest }); }
      else left.push(m);
    }
    let floor = null;
    for (const m of left) {
      const desk = [...free][0];
      if (desk) { atDesk(m, desk); continue; }
      floor = floor || floorOf(meta.walk, desks.chat.rest);
      const room = ([c, r]) => Math.min(...taken.map(([x, y]) => Math.hypot(c * 16 + 8 - x, (r * 16 + 8 - y) * 0.7)));
      const [col, row] = floor.reduce((a, b) => (room(b) > room(a) ? b : a));
      const spot = { col, row, face: 'down', sit: false };
      sit(m, 'plan', { work: spot, rest: spot });
    }
    return out;
  }
  // The tiles she can walk to with room beside them.
  function floorOf(walk, from) {
    const seen = new Set([`${from.col},${from.row}`]), q = [[from.col, from.row]], out = [];
    const ok = (c, r) => !!walk[r] && walk[r][c] === '1';
    while (q.length) {
      const [c, r] = q.shift();
      if (ok(c, r) && ok(c - 1, r) && ok(c + 1, r)) out.push([c, r]);
      for (const [a, b] of [[c + 1, r], [c - 1, r], [c, r + 1], [c, r - 1]]) {
        if (ok(a, b) && !seen.has(`${a},${b}`)) { seen.add(`${a},${b}`); q.push([a, b]); }
      }
    }
    return out;
  }
  // What changes hands between two pictures of the same run: [{from, to, what: 'card' | 'folder'}].
  // from null: off the whiteboard. A step gets a folder from everyone whose result it needs, so the
  // checker's findings go back to the coder by themselves.
  function handovers(before, after) {
    if (!before || before.run !== after.run) return [];
    const was = new Map(before.steps.map((s) => [s.id, s.status])), by = new Map(after.steps.map((s) => [s.id, s]));
    const lead = (after.members.find((m) => m.kind === 'lead') || {}).id, out = [];
    const put = (from, to, what, step) => { if (from !== to && !out.some((h) => h.from === from && h.to === to)) out.push({ from, to, what, step }); };
    for (const s of after.steps) {
      if (s.status !== 'running' || was.get(s.id) === 'running') continue;
      if (!s.needs.length) put(null, s.agent, 'card', s.id);
      for (const n of s.needs) if (by.has(n)) put(by.get(n).agent, s.agent, 'folder', s.id);
    }
    if (after.phase === 'answering' && before.phase !== 'answering') {
      const used = new Set(after.steps.flatMap((s) => s.needs));
      for (const s of after.steps) if (!used.has(s.id)) put(s.agent, lead, 'folder', s.id);
    }
    return out;
  }

  // The thing in the little bubble by a busy agent's head: from what it's doing, else its role.
  const PROP_OF = [
    [/edit|write_file|run_command|terminal|code|pytest/i, 'laptop'],
    [/search_files|read_file|list_dir|folder|file/i, 'folder'],
    [/recall|memory|library|book/i, 'book'],
    [/web_search|browse|search|look/i, 'magnifier'],
    [/mail|calendar|write|draft|plan/i, 'pen'],
  ];
  const PROP_BY_ROLE = { chat: 'pen', plan: 'pen', research: 'magnifier', browser: 'magnifier', build: 'laptop', operate: 'folder' };
  function propFor(id, task) {
    const hit = PROP_OF.find(([re]) => re.test(task || ''));
    return hit ? hit[1] : PROP_BY_ROLE[id] || 'pen';
  }

  // A path of tiles, with the corners cut wherever the straight line stays on the floor.
  function straighten(walk, from, path, tile) {
    const free = (a, b) => {
      const n = Math.max(1, Math.ceil(Math.hypot(b.x - a.x, b.y - a.y) / (tile / 4)));
      for (let i = 1; i < n; i++) {
        const r = Math.floor((a.y + (b.y - a.y) * i / n) / tile), c = Math.floor((a.x + (b.x - a.x) * i / n) / tile);
        const t = path[path.length - 1];
        if (!(walk[r] && walk[r][c] === '1') && !(r === t.row && c === t.col)) return false;
      }
      return true;
    };
    const out = [];
    let at = from, i = 0;
    while (i < path.length) {
      let j = path.length - 1;
      while (j > i && !free(at, path[j])) j -= 1;
      out.push(path[j]); at = path[j]; i = j + 1;
    }
    return out;
  }

  // ── pathfinding over the walk grid (4-way BFS, like Pixel Agents' tileMap.ts) ──
  // `blocked` (optional): "col,row" keys to keep off (other Lumis' seats).
  function bfs(walk, from, to, blocked) {
    const rows = walk.length, cols = walk[0].length;
    const ok = (c, r) => r >= 0 && r < rows && c >= 0 && c < cols
      && ((walk[r][c] === '1' && !(blocked && blocked.has(`${c},${r}`))) || (c === to.col && r === to.row));
    const key = (c, r) => r * cols + c;
    const prev = new Map([[key(from.col, from.row), null]]);
    const q = [[from.col, from.row]];
    while (q.length) {
      const [c, r] = q.shift();
      if (c === to.col && r === to.row) break;
      for (const [dc, dr] of [[0, -1], [1, 0], [0, 1], [-1, 0]]) {
        const nc = c + dc, nr = r + dr, k = key(nc, nr);
        if (!prev.has(k) && ok(nc, nr)) { prev.set(k, key(c, r)); q.push([nc, nr]); }
      }
    }
    const end = key(to.col, to.row);
    if (!prev.has(end)) return [{ col: to.col, row: to.row }];     // unreachable: just go there
    const path = [];
    for (let k = end; k !== null && k !== key(from.col, from.row); k = prev.get(k)) {
      path.push({ col: k % cols, row: Math.floor(k / cols) });
    }
    return path.reverse();
  }

  // Mood -> how she moves, what she picks, and her halo's colour. Neutral without a mood.
  function moodFactors(m) {
    const num = (k, d) => (m && Number.isFinite(+m[k]) ? +m[k] : d);
    const valence = clamp(num('valence', 0.2), -1, 1);
    const arousal = clamp(num('arousal', 0.5), 0, 1);
    const frustration = clamp(num('frustration', 0), 0, 1);
    const boredom = clamp(num('boredom', 0), 0, 1);
    const plumbob = !m ? null
      : frustration > 0.55 || valence < -0.35 ? '#ff5a6e'
      : frustration > 0.3 || valence < 0.05 ? '#ffc46b'
      : '#5cf28a';
    return {
      speed: clamp(0.75 + 0.5 * arousal + 0.35 * frustration, 0.6, 1.4),   // pace
      restless: 1 + 2 * frustration,                                       // more pacing when frustrated
      curious: 1 + boredom,                                                // looks about when bored
      sleepy: arousal < 0.3 ? (0.3 - arousal) * 20 : 0,                    // naps by day when drained
      plumbob,
    };
  }

  function mount(wrapper, opts) {
    opts = opts || {};
    const base = opts.base || 'pixel-office/';
    const artBase = opts.art || base.replace(/pixel-office\/?$/, 'office/');
    let canvas = wrapper.querySelector('canvas');
    if (!canvas) { canvas = document.createElement('canvas'); canvas.id = 'pipeline-canvas'; wrapper.appendChild(canvas); }
    canvas.classList.add('lumi-pl-canvas');
    let overlay = wrapper.querySelector('.lumi-pl-overlay');
    if (!overlay) { overlay = document.createElement('div'); overlay.className = 'lumi-pl-overlay'; wrapper.appendChild(overlay); }
    const ctx = canvas.getContext('2d');

    let A = null;                        // assets once loaded
    let RS = PIXEL_RS, art = false, style = 'pixel', starting = 0;
    let persona = { mode: 'lumi', speaker: '' }, partner = null;   // partner: the other sister, in Duo
    const still = window.matchMedia ? window.matchMedia('(prefers-reduced-motion: reduce)') : { matches: false };
    let W = 640, H = 384, CW = 40, CH = 56, tint = null, tctx = null;
    const SEAT_HIDE = 13;                         // rows of a 56px cell below her knees
    let k = 1, cssScale = 1, viewW = 640, raf = 0, timer = 0, last = 0, visible = true, destroyed = false;
    let camX = 0, camTarget = 0, dragFrom = null, manualUntil = 0;
    const cache = new Map();             // "<key>" -> offscreen canvas pre-scaled at k
    let snapshot = {}, approvals = [];
    let ids = ORDER, seats = {}, room = null;    // who is in the picture: the six, or a team
    let flights = [];                    // cards and folders on their way (handovers)
    const pasts = new Map();             // "<room>:<id>" -> what the card remembers when you look at another room
    const nameOf = (a) => a.st.name || NAMES[a.id];
    const askerOf = (ap) => (room ? (ap.office || {}).member : agentId(ap.agent));
    let sim = 0;                         // ambient clock: only runs while drawn
    let mood = null, mf = moodFactors(null);
    const t0 = performance.now();
    const agents = {};
    let flickerUntil = 0, nextFlicker = 4;
    let light = null;                    // theme lighting (theme.json "room"), see setLighting
    let inspected = null, inspectEl = null, inspectAt = 0;

    function setLighting(room) {
      light = room && room.tint ? room : null;
      kick();
    }
    const onTheme = (e) => setLighting(e.detail && e.detail.manifest && e.detail.manifest.room);
    window.addEventListener('lumi-theme', onTheme);
    if (window.LumiThemes && window.LumiThemes.manifest()) setLighting(window.LumiThemes.manifest().room);

    function setMood(m) { mood = m && typeof m === 'object' ? m : null; mf = moodFactors(mood); kick(); }
    const onMood = (e) => setMood(e.detail);
    window.addEventListener('lumi-mood', onMood);
    if (window.lumiMood) setMood(window.lumiMood);     // the last mood_update this page heard

    // A spot's exact place on the floor: its own x/y (illustrated room), else its tile's centre.
    const spotX = (s) => s.x ?? s.col * 16 + 8;
    const spotY = (s) => s.y ?? s.row * 16 + 8;

    function makeAgent(id) {
      const st = seats[id] || { work: A.meta.partner, rest: A.meta.partner, screens: [], accent: '#ff7a8c' };
      const spot = st.rest;
      return {
        id, st, base: st.base || id, at: null, spot, target: spot, path: [],
        col: spot.col, row: spot.row, x: spotX(spot), y: spotY(spot),
        dir: spot.face, walking: false, frame: 0, frameT: 0,
        status: 'idle', vs: 'sitting', task: '', progress: 0, model: null, modelName: null,
        doneUntil: 0, cheerUntil: 0, headY: 0, shown: null, was: null, slide: null,
        idleSince: 0, beh: null, nextBeh: IDLE_BEFORE_AMBIENT_S + Math.random() * 6, lunchDay: '',
        since: Date.now(), history: [],
      };
    }

    // Zoom: device px per art (buffer) px. Fills the width when that's big enough; otherwise
    // MIN_CSS_SCALE with a camera over part of the room. Snapped to a whole number when close.
    function resize() {
      const cw = wrapper.clientWidth || W;
      const dpr = window.devicePixelRatio || 1;
      let css = Math.max(cw / W, art ? ART_MIN_CSS_SCALE : MIN_CSS_SCALE);
      let kk = css * dpr;
      const whole = Math.round(kk);
      if (!art && whole >= 1 && Math.abs(kk - whole) <= SNAP) kk = whole;
      css = kk / dpr;
      viewW = Math.min(W, cw / css);
      canvas.width = Math.round(cw * dpr); canvas.height = Math.round(H * kk);
      canvas.style.width = cw + 'px'; canvas.style.height = Math.round(H * css) + 'px';
      if (kk !== k) cache.clear();
      k = kk; cssScale = css;
      camX = Math.min(camX, W - viewW);
      kick();
    }

    // The sprite cache: an image region scaled once to the zoom, nearest neighbour.
    function scaled(key, img, sx, sy, sw, sh, factor) {
      const id = key;
      let c = cache.get(id);
      if (c) return c;
      c = document.createElement('canvas');
      c.width = Math.max(1, Math.round(sw * factor * k));
      c.height = Math.max(1, Math.round(sh * factor * k));
      const g = c.getContext('2d');
      g.imageSmoothingEnabled = art; g.imageSmoothingQuality = 'high';
      g.drawImage(img, sx, sy, sw, sh, 0, 0, c.width, c.height);
      cache.set(id, c);
      return c;
    }
    const X = (bx) => Math.round((bx - camX) * k);       // buffer -> device px
    const Y = (by) => Math.round(by * k);
    function blit(c, bx, by, flip) {
      if (!flip) { ctx.drawImage(c, X(bx), Y(by)); return; }
      ctx.save(); ctx.translate(X(bx) + c.width, Y(by)); ctx.scale(-1, 1); ctx.drawImage(c, 0, 0); ctx.restore();
    }
    // Vector extras (glow, bubbles, z z z) draw in buffer coordinates through this.
    const inBuffer = () => ctx.setTransform(k, 0, 0, k, -camX * k, 0);
    const inDevice = () => ctx.setTransform(1, 0, 0, 1, 0, 0);

    // Camera: centred on the selected Lumi, else the busy ones, else everyone; drag to pan.
    function aimCamera(dt) {
      if (viewW >= W - 0.5) { camX = 0; return false; }
      if (performance.now() >= manualUntil) {
        const asking = ids.map((id) => agents[id]).filter((a) => a.status === 'waiting_approval');
        const pick = inspected ? [agents[inspected]] : asking.length ? asking
          : ids.map((id) => agents[id]).filter((a) => busyOf(a));
        const list = pick.length ? pick : ids.map((id) => agents[id]);
        const fx = list.reduce((s, a) => s + a.x * RS, 0) / list.length;
        camTarget = clamp(fx - viewW / 2, 0, W - viewW);
      }
      const before = camX;
      camX += (camTarget - camX) * (still.matches ? 1 : Math.min(1, dt * 3));
      if (Math.abs(camTarget - camX) < 0.3) camX = camTarget;
      return Math.abs(camX - before) > 0.05;
    }

    // ── moving ───────────────────────────────────────────────────
    function busyOf(a) { return a.status !== 'idle'; }
    // In Duo the sister whose turn it is does the chat's work; the other one waits.
    const partnersTurn = () => !!partner && persona.speaker === 'shadow';
    const workOf = (a) => a.at || a.st.work;
    const atWork = (a) => busyOf(a)
      && !(a.id === 'chat' && partnersTurn() && (a.status === 'thinking' || a.status === 'executing'));
    const everyone = () => { const l = ids.map((id) => agents[id]); if (partner) l.push(partner); return l; };
    const kindIn = (a) => ((room.members.find((m) => m.id === a.id) || {}).kind);
    const figureOf = (a) => (room ? ({ lead: 'lumi', checker: 'lux' }[kindIn(a)] || 'helper') : a === partner ? 'lux' : a.id === 'chat' ? (persona.mode === 'shadow' ? 'lux' : 'lumi') : 'helper');
    const tileKey = (t) => `${t.col},${t.row}`;
    // Other Lumis' seats and stations, and where the others stand or are headed.
    function othersBlocked(a) {
      const s = new Set();
      for (const o of everyone()) {
        if (!o || o === a) continue;
        s.add(tileKey(o.st.work)); s.add(tileKey(o.st.rest)); s.add(`${o.col},${o.row}`); s.add(tileKey(o.target));
      }
      return s;
    }
    function goTo(a, spot) {
      a.target = spot;
      a.path = bfs(A.meta.walk, { col: a.col, row: a.row }, spot, othersBlocked(a));
      if (art && a.path.length) {
        const pts = a.path.map((p) => ({ ...p, x: p.col * 16 + 8, y: p.row * 16 + 8 }));
        Object.assign(pts[pts.length - 1], { x: spotX(spot), y: spotY(spot) });
        a.path = straighten(A.meta.walk, a, pts, 16);
      }
      if (still.matches && a.path.length) {        // reduced motion: be there, no walk
        a.path = []; a.x = spotX(spot); a.y = spotY(spot); a.col = spot.col; a.row = spot.row;
      }
      a.walking = a.path.length > 0;
      a.frame = 0; a.frameT = 0;
      if (!a.walking) { a.spot = spot; a.dir = spot.face || a.dir; }
    }

    function retarget(a) {
      const want = atWork(a) ? workOf(a) : a.st.rest;
      if (want === a.target) return;
      goTo(a, want);
    }

    function step(dt, now) {
      const speed = Math.min(MAX_WALK_PX_S, A.meta.timing.walk_px_s * mf.speed);
      for (const a of everyone()) {
        if (a.walking) {
          const next = a.path[0];
          const tx = spotX(next), ty = spotY(next);
          const dx = tx - a.x, dy = ty - a.y, d = Math.hypot(dx, dy);
          if (Math.abs(dx) > Math.abs(dy)) a.dir = dx > 0 ? 'right' : 'left';
          else if (d > 0) a.dir = dy > 0 ? 'down' : 'up';
          const mv = speed * dt;
          if (d <= mv) {
            a.x = tx; a.y = ty; a.col = next.col; a.row = next.row; a.path.shift();
            if (!a.path.length) { a.walking = false; a.dir = a.target.face || a.dir; a.spot = a.target; }
          } else {
            a.x += dx / d * mv; a.y += dy / d * mv;
            if (art) { a.col = Math.floor(a.x / 16); a.row = Math.floor(a.y / 16); }   // long straight legs: keep her tile current
          }
          a.frameT += dt;
          if (a.frameT >= A.meta.timing.walk_frame_s / mf.speed) { a.frameT = 0; a.frame = (a.frame + 1) % 64; }
        } else if (!still.matches) {
          a.frameT += dt;
          const ps = art ? {} : poseInfo(a);
          if (a.frameT >= (ps.frameS || A.meta.timing.type_frame_s)) { a.frameT = 0; a.frame = (a.frame + 1) % 64; }
        }
        ambient(a, dt);
      }
      if (now >= nextFlicker && !still.matches) { flickerUntil = now + 0.12; nextFlicker = now + 5 + Math.random() * 8; }
    }

    // ── ambient behaviour ────────────────────────────────────────
    // A behaviour is a short script of steps: {go: spot} | {pose, dur, look?}.
    function spotsOf(kind) { return (A.meta.spots && A.meta.spots[kind]) || []; }
    function freeSpot(a, kind) {
      const taken = othersBlocked(a);
      const list = spotsOf(kind).filter((s) => !taken.has(tileKey(s)));
      return list.length ? list[Math.floor(Math.random() * list.length)] : null;
    }
    // Anywhere on the floor at least 4 tiles away, so a stroll crosses the room.
    function wanderTile(a) {
      const walk = A.meta.walk, taken = othersBlocked(a);
      const far = art ? 6 : 4;
      const options = [];
      for (let r = 0; r < walk.length; r++) for (let c = 0; c < walk[0].length; c++) {
        if (walk[r][c] !== '1' || taken.has(`${c},${r}`)) continue;
        if (Math.abs(c - a.col) + Math.abs(r - a.row) >= far) options.push({ col: c, row: r });
      }
      if (!options.length) return null;
      const t = options[Math.floor(Math.random() * options.length)];
      return { col: t.col, row: t.row, face: ['down', 'left', 'right', 'up'][Math.floor(Math.random() * 4)], sit: false };
    }
    const deskOf = (a) => (a.st.work.sit ? a.st.work : a.st.rest);
    const pause = (lo, hi) => rand(lo, hi) / mf.speed;

    function plan(a, kind) {
      const rest = a.st.rest;
      switch (kind) {
        case 'wander': {
          const steps = [];
          const hops = 1 + Math.floor(Math.random() * (mf.restless > 2 ? 3 : 2));
          for (let i = 0; i < hops; i++) {
            const t = wanderTile(a);
            if (t) steps.push({ go: t }, { pose: 'idle', dur: pause(2, 5) / mf.restless * 1.5, look: Math.random() < 0.5 });
          }
          return steps.length ? [...steps, { go: rest }] : null;
        }
        case 'look':     return [{ pose: a.spot.sit ? 'sit' : 'idle', dur: pause(2.5, 4), look: true }];
        case 'stretch':  return [{ pose: 'stretch', dur: 3.2 }];
        case 'drink': {
          if (art) return [{ pose: 'drink', dur: pause(7, 11) }];
          const cup = freeSpot(a, 'coffee');
          return cup ? [{ go: { ...cup, sit: false } }, { pose: 'idle', dur: 1.5 }, { go: rest }, { pose: 'drink', dur: pause(7, 11) }] : null;
        }
        case 'deskwork': {
          const desk = deskOf(a);
          return [{ go: desk }, { pose: 'type', dur: pause(6, 12) }, ...(desk === rest ? [] : [{ go: rest }])];
        }
        case 'window': {
          const w = freeSpot(a, 'window');
          return w ? [{ go: { ...w, sit: false } }, { pose: 'idle', dur: pause(5, 9) }, { go: rest }] : null;
        }
        case 'books': {
          const s = freeSpot(a, 'books');
          return s ? [{ go: { ...s, sit: false } }, { pose: 'read', dur: pause(6, 10) }, { go: rest }] : null;
        }
        case 'rack': {
          const k = freeSpot(a, 'rack') || (a.st.work.sit ? null : a.st.work);
          return k ? [{ go: { ...k, sit: false } }, { pose: 'idle', dur: pause(8, 14) }, { go: rest }] : null;
        }
        case 'eat': {
          if (art) return [{ pose: 'eat', dur: pause(10, 14) }];
          const desk = deskOf(a);
          return [{ go: desk }, { pose: 'eat', dur: pause(10, 14) }, ...(desk === rest ? [] : [{ go: rest }])];
        }
        case 'sleep':    return [{ go: art ? rest : deskOf(a) }, { pose: 'sleep', dur: Infinity }];
      }
      return null;
    }

    function pickBehavior(a, idleFor) {
      const hour = new Date().getHours();
      if ((inHours(NIGHT, hour) && idleFor > SLEEP_AFTER_IDLE_S) || (mf.sleepy > 2 && idleFor > 60 && Math.random() < 0.3)) {
        return 'sleep';
      }
      if (still.matches) return null;
      const w = { ...(BEHAVIOR_WEIGHTS[a.base] || BEHAVIOR_WEIGHTS.default) };
      if (art) {                                   // no idle typing or stretching pose here; helpers don't eat
        w.deskwork = w.stretch = w.rack = 0; w.wander += 1; w.books = a.base === 'research' ? 3 : 1;
        if (figureOf(a) === 'helper') w.drink = 0;
      }
      w.wander *= mf.restless;
      w.look *= mf.curious; w.window *= mf.curious;
      const today = new Date().toDateString();
      if (inHours(LUNCH, hour) && a.lunchDay !== today && !(art && figureOf(a) === 'helper')) w.eat = LUNCH_WEIGHT;
      const kinds = Object.keys(w).filter((k) => w[k] > 0);
      let r = Math.random() * kinds.reduce((s, k) => s + w[k], 0);
      for (const k of kinds) { r -= w[k]; if (r <= 0) return k; }
      return kinds[kinds.length - 1];
    }

    function startBehavior(a, kind) {
      const steps = plan(a, kind);
      if (!steps) return false;
      if (kind === 'eat') a.lunchDay = new Date().toDateString();
      a.beh = { kind, steps, i: -1, until: 0, nextLook: 0, looks: 0 };
      nextStep(a);
      return true;
    }
    function nextStep(a) {
      const b = a.beh;
      b.i += 1;
      const s = b.steps[b.i];
      if (!s) { endBehavior(a); return; }
      if (s.go) goTo(a, s.go);
      else {
        b.until = sim + s.dur; b.nextLook = sim + 0.8; b.looks = 0; a.frame = 0;
        // Coffee and lunch face the room: she turns her chair round, so the mug shows.
        if ((s.pose === 'drink' || s.pose === 'eat') && a.dir === 'up') a.dir = 'down';
      }
    }
    function endBehavior(a) {
      a.beh = null;
      a.nextBeh = sim + rand(4, 10) / mf.speed;
      if (a.target !== a.st.rest && !busyOf(a)) goTo(a, a.st.rest);
      else if (!a.walking) a.dir = a.spot.face || a.dir;
    }
    function cancelBehavior(a) { a.beh = null; }

    function ambient(a, dt) {
      if (busyOf(a) || a.doneUntil > (performance.now() - t0) / 1000) return;
      const b = a.beh;
      if (!b) {
        if (a.walking) return;
        if (a.target !== a.st.rest) { goTo(a, a.st.rest); return; }     // the celebration is over
        const idleFor = sim - a.idleSince;
        if (idleFor >= IDLE_BEFORE_AMBIENT_S && sim >= a.nextBeh) {
          const kind = pickBehavior(a, idleFor);
          if (!kind || !startBehavior(a, kind)) a.nextBeh = sim + 3;
        }
        return;
      }
      const s = b.steps[b.i];
      if (!s) return endBehavior(a);
      if (s.go) { if (!a.walking) nextStep(a); return; }
      if (b.kind === 'sleep') {                          // wake up with the sun (or a lift in mood)
        if (!inHours(NIGHT, new Date().getHours()) && mf.sleepy <= 2) endBehavior(a);
        return;
      }
      if (s.look && sim >= b.nextLook && b.looks < 3) {
        a.dir = ['left', 'right', 'down', 'left'][(b.looks + Math.floor(Math.random() * 2)) % 4];
        b.looks += 1; b.nextLook = sim + rand(0.7, 1.2);
      }
      if (sim >= b.until) { if (s.look) a.dir = a.spot.face || a.dir; nextStep(a); }
    }

    // ── poses ────────────────────────────────────────────────────
    function working(a) {
      return !a.walking && atWork(a) && a.spot === workOf(a) && a.status !== 'waiting_approval' && a.status !== 'waiting' && a.status !== 'error';
    }
    function poseName(a) {
      if (a.walking) return 'walk';
      if (working(a)) return (a.vs === 'reading' || READING_RE.test(a.tool || a.task)) ? 'read' : 'type';
      const s = a.beh && a.beh.steps[a.beh.i];
      if (s && s.pose && !busyOf(a)) return s.pose;
      return a.spot.sit ? 'sit' : 'idle';
    }
    function poseInfo(a) { return A.chars[a.base].poses[poseName(a)]; }
    const SEATED = new Set(['sit', 'type', 'read', 'drink', 'eat', 'sleep']);
    const sitsNow = (a) => !a.walking && a.spot.sit && SEATED.has(poseName(a));

    function animating(now) {
      return flights.length > 0 || everyone().some((a) => a.walking || a.doneUntil > now || (a.was && a.was.until > now) || (a.slide && a.slide.until > now)
          || (!still.matches && (working(a) || a.status === 'error')))
        || (!still.matches && (approvals.length > 0 || art));
    }

    // ── drawing ──────────────────────────────────────────────────
    function drawAtlas(c, idx, x, y, flip) {
      const [sx, sy, w, h] = A.meta.rects[idx];
      blit(scaled(`atlas:${idx}`, A.atlas, sx, sy, w, h, RS), x * RS, y * RS, flip);
    }

    // Where her feet are, in buffer pixels.
    const feet = (a) => [Math.round(a.x * RS), Math.round((a.y + (sitsNow(a) ? A.meta.timing.sit_offset : 0)) * RS)];

    function drawShadow(c, a) {
      const [fx, fy] = feet(a);
      c.save();
      inBuffer();
      c.globalAlpha = 0.35;
      c.fillStyle = '#05060c';
      c.beginPath(); c.ellipse(fx, fy - 2, 13, 4, 0, 0, Math.PI * 2); c.fill();
      c.restore();
    }

    function drawAgent(c, a, now) {
      const name = poseName(a);
      const ch = A.chars[a.base];
      const pose = ch.poses[name];
      const col = pose.cols[a.frame % pose.cols.length];
      const rowIdx = A.sprites.ROW[a.dir] ?? 0;
      const sheet = ch.sheet;
      const [fx, fy] = feet(a);
      // Anchor: the cell's bottom-centre (her feet) on (fx, fy). Typing bobs her a pixel.
      const bob = (name === 'type' || name === 'read') && a.frame % 2 ? 1 : 0;
      const dx = Math.round(fx - CW / 2), top = fy - CH + bob;
      const flip = a.dir === 'left';
      if (!sitsNow(a)) drawShadow(c, a);
      // Seated facing the room (sofa, armchair): the seat hides her shins and boots.
      const sh = sitsNow(a) && a.dir !== 'up' ? CH - SEAT_HIDE : CH;
      const alarm = a.status === 'error' && Math.floor(now * 4) % 2 === 0 && alarmed(a);
      if (alarm) {                                    // flash red: tint the frame on a scratch canvas
        tctx.clearRect(0, 0, CW, CH);
        tctx.globalCompositeOperation = 'source-over';
        tctx.drawImage(sheet, col * CW, rowIdx * CH, CW, sh, 0, 0, CW, sh);
        tctx.globalCompositeOperation = 'source-atop';
        tctx.fillStyle = 'rgba(255,45,70,0.55)';
        tctx.fillRect(0, 0, CW, CH);
      }
      const key = `${a.base}:${col}:${rowIdx}:${sh}`;
      const frame = alarm
        ? scaled(`alarm:${key}`, tint, 0, 0, CW, sh, 1)
        : scaled(key, sheet, col * CW, rowIdx * CH, CW, sh, 1);
      if (alarm) cache.delete(`alarm:${key}`);        // tint changes: don't keep
      blit(frame, dx, top, flip);
      a.headY = top;
      drawHaloGlow(c, a, dx, top, now, name);
    }

    // ── drawing the illustrated figures ──────────────────────────
    const heightAt = (y) => {
      const [[y0, s0], [y1, s1]] = A.meta.figureAt;
      return Math.max(s0 * 0.9, s0 + (s1 - s0) * (y - y0) / (y1 - y0));
    };
    const cheering = (a, now) => a.cheerUntil > now;
    const sway = (v) => (still.matches ? 0 : v);

    // A step that failed flashes for a moment; the run goes on, so it doesn't for minutes.
    const alarmed = (a) => !room || Date.now() - a.since < 4000;
    function drawArtAgent(c, a, now) {
      const who = figureOf(a), fig = A.figs[who];
      const name = artPose({ status: a.status, cheering: cheering(a, now), doing: poseName(a), sits: !!a.spot.seat,
                             board: a.spot === A.meta.agents.plan.work });
      const p = fig.poses[name];
      const tall = heightAt(a.y) * fig.size, s = tall / fig.height;
      const seated = name === 'type' && a.spot.seat;
      const [gx, gy] = seated ? a.spot.seat : [a.x, a.y];
      const beat = now * 2 + everyone().indexOf(a) * 1.7;
      // One still per pose: walking is a hop and a lean, the helper hovers, everyone else breathes.
      let lift = 0, lean = 0, breathe = 1;
      if (fig.floats) lift = sway(Math.sin(beat) * tall * 0.018);
      else if (name === 'walk') lift = sway(Math.abs(Math.sin(now * 8)) * tall * 0.022);
      else if (name === 'celebrate') lift = sway(Math.abs(Math.sin(now * 7)) * tall * 0.05);
      else breathe = 1 + sway(Math.sin(beat) * 0.004);
      if (name === 'walk') lean = sway(Math.sin(now * 8) * 0.022);
      // Only the helper may be mirrored: a sister's hair, eyes and wing have a side.
      const flip = who === 'helper' && name === 'walk' && a.dir === 'left';

      c.save();
      inBuffer();
      c.imageSmoothingEnabled = true; c.imageSmoothingQuality = 'high';
      if (!seated) {
        c.save();
        c.globalAlpha = 0.34; c.fillStyle = '#05060c';
        c.beginPath(); c.ellipse(a.x, a.y - 1, tall * 0.2, tall * 0.045, 0, 0, Math.PI * 2); c.fill();
        c.restore();
      }
      if (fig.floats) {                             // the helper's light on the floor, in its role's colour
        c.save();
        c.globalCompositeOperation = 'screen';
        c.translate(gx, seated ? gy + tall * 0.1 : gy - 1); c.scale(1, 0.26);
        const g = c.createRadialGradient(0, 0, 1, 0, 0, tall * 0.34);
        g.addColorStop(0, a.st.accent); g.addColorStop(1, 'rgba(0,0,0,0)');
        c.globalAlpha = 0.6; c.fillStyle = g;
        c.fillRect(-tall * 0.34, -tall * 0.34, tall * 0.68, tall * 0.68);
        c.restore();
      }
      const put = (q, k2, x, y, up, turn, br, mirror, alpha) => {
        c.save();
        c.globalAlpha = alpha;
        c.translate(x, y - up); c.rotate(turn); c.scale(mirror ? -1 : 1, br);
        c.drawImage(q.img, -q.ax * k2, -q.ay * k2, q.w * k2, q.h * k2);
        c.restore();
      };
      const key = `${who}:${name}`;
      const top = gy - p.ay * s;
      if (a.shown && a.shown.key !== key && !still.matches) {
        // Same feet: melt. Sitting down or getting up: slide, or she'd be there twice for a moment.
        const moved = Math.abs(a.shown.y - gy) > tall * 0.06 || a.shown.key.split(':')[0] !== who;
        a.was = moved ? null : { ...a.shown, until: now + POSE_FADE_S };
        a.slide = moved ? { x: a.shown.x - gx, y: a.shown.top - top, until: now + POSE_FADE_S } : null;
      }
      const left = a.slide ? Math.max(0, (a.slide.until - now) / POSE_FADE_S) : 0;
      if (left) c.translate(a.slide.x * left, a.slide.y * left);
      put(p, s, gx, gy, lift, lean, breathe, flip, 1);
      if (a.was && a.was.until > now) {             // the last pose melts away over the new one
        put(a.was.p, a.was.s, a.was.x, a.was.y, a.was.lift, 0, 1, a.was.flip, (a.was.until - now) / POSE_FADE_S);
      }
      a.shown = { key, p, s, x: gx, y: gy, top, lift, flip };
      if (a.status === 'error') {                   // red over the figure only, on a scratch canvas
        const w = Math.ceil(p.w * s * k), h = Math.ceil(p.h * s * k);
        tint.width = w; tint.height = h;
        tctx.drawImage(p.img, 0, 0, w, h);
        tctx.globalCompositeOperation = 'source-in';
        tctx.fillStyle = '#ff2d46'; tctx.fillRect(0, 0, w, h);
        tctx.globalCompositeOperation = 'source-over';
        put({ ...p, img: tint }, s, gx, gy, lift, lean, breathe, flip, still.matches || !alarmed(a) ? 0.3 : Math.floor(now * 4) % 2 ? 0.12 : 0.5);
      }
      a.headY = gy - p.ay * s - lift;
      a.tall = tall;
      if (!fig.floats) {                            // the halo's glow: Lumi's mood when known, else her own
        const hy = a.headY + tall * 0.045, r = tall * 0.19;
        c.globalCompositeOperation = 'screen';
        c.globalAlpha = 0.22 + sway(0.08 * Math.sin(beat));
        const g = c.createRadialGradient(gx, hy, 1, gx, hy, r);
        g.addColorStop(0, mf.plumbob || (who === 'lux' ? '#ff5a6e' : '#7fdcff')); g.addColorStop(1, 'rgba(0,0,0,0)');
        c.fillStyle = g; c.fillRect(gx - r, hy - r * 0.6, r * 2, r * 1.2);
      }
      c.restore();
    }

    // ── a team's plan on the whiteboard, and what goes from hand to hand ──
    // One card per step: whose it is, what it is, and how it stands.
    function boardCards() {
      const [[x0, y0], , [x1, y1]] = A.meta.agents.plan.glow[0], steps = room.steps, n = steps.length;
      const cols = n <= 3 ? Math.max(n, 1) : Math.ceil(n / 2), rows = n <= 3 ? 1 : 2, gap = 5;
      const top = y0 + 21, w = Math.min(96, (x1 - x0 - 16 - gap * (cols - 1)) / cols), h = (y1 - 17 - top - gap * (rows - 1)) / rows;      // the lamp and screen on the desk start below
      return steps.map((s, i) => {
        const row = Math.floor(i / cols), inRow = Math.min(cols, n - row * cols);
        const left = (x0 + x1) / 2 - (inRow * w + (inRow - 1) * gap) / 2;
        return { s, x: left + (i % cols) * (w + gap), y: top + row * (h + gap), w, h };
      });
    }
    function fitText(c, text, width) {
      if (c.measureText(text).width <= width) return text;
      let t = text;
      while (t && c.measureText(`${t}…`).width > width) t = t.slice(0, -1);
      return `${t.trimEnd()}…`;
    }
    function wrapText(c, text, width, lines) {
      const out = [];
      let line = '';
      const words = text.split(/\s+/).filter(Boolean);
      for (let i = 0; i < words.length; i++) {
        const next = line ? `${line} ${words[i]}` : words[i];
        if (!line || c.measureText(next).width <= width) { line = next; continue; }
        if (out.length === lines - 1) { line = `${line} ${words.slice(i).join(' ')}`; break; }
        out.push(line); line = words[i];
      }
      if (line) out.push(line);
      return out.map((l) => fitText(c, l, width));
    }
    function drawBoard(c, now) {
      const [[x0, y0], , [x1]] = A.meta.agents.plan.glow[0];
      c.save();
      inBuffer();
      c.textBaseline = 'middle'; c.textAlign = 'center';
      c.fillStyle = '#2a3044'; c.font = '700 10.5px system-ui, "Segoe UI", sans-serif';
      const planning = room.status === 'running' && room.phase === 'planning';
      c.fillText(fitText(c, room.goal || room.project || room.title, x1 - x0 - 24), (x0 + x1) / 2, y0 + 11);
      if (!room.steps.length) {
        c.fillStyle = '#6a7189'; c.font = '500 9.5px system-ui, "Segoe UI", sans-serif';
        const note = planning ? 'Lumi is planning the steps' : room.status === 'queued' ? 'This team is next'
          : 'The next plan goes here';
        c.fillText(note, (x0 + x1) / 2, y0 + 62);
      }
      const big = room.steps.length <= 3 ? 1.15 : 1;     // fewer cards, bigger writing
      for (const { s, x, y, w, h } of boardCards()) {
        const now_ = s.status === 'running', bad = s.status === 'failed' || s.status === 'stopped', over = s.status === 'done';
        const accent = (agents[s.agent] ? agents[s.agent].st.accent : '#9aa3bd');
        c.fillStyle = 'rgba(20, 26, 44, 0.22)'; c.beginPath(); c.roundRect(x + 1, y + 2, w, h, 4); c.fill();
        c.fillStyle = over ? '#e3f7ec' : bad ? '#fde6e8' : '#ffffff';
        c.beginPath(); c.roundRect(x, y, w, h, 4); c.fill();
        c.save(); c.clip(); c.fillStyle = accent; c.fillRect(x, y, w, 4); c.restore();
        if (now_) { c.strokeStyle = accent; c.lineWidth = 1.6 + sway(0.6 * Math.sin(now * 4)); c.stroke(); }
        c.textAlign = 'left';
        c.fillStyle = '#1b2134'; c.font = `700 ${8 * big}px system-ui, "Segoe UI", sans-serif`;
        c.fillText(fitText(c, `${s.id}. ${s.name}`, w - 20), x + 5, y + 11);
        c.fillStyle = '#4c546c'; c.font = `400 ${7.4 * big}px system-ui, "Segoe UI", sans-serif`;
        wrapText(c, s.task, w - 10, Math.max(1, Math.floor((h - 16) / (8.6 * big)))).forEach((l, i) => c.fillText(l, x + 5, y + 20 * big + i * 8.6 * big));
        const mx = x + w - 9, my = y + 11;
        c.lineWidth = 1.6; c.lineCap = c.lineJoin = 'round';
        if (over) { c.strokeStyle = '#1f9d5f'; c.beginPath(); c.moveTo(mx - 3.4, my); c.lineTo(mx - 1, my + 2.6); c.lineTo(mx + 3.6, my - 2.8); c.stroke(); }
        else if (bad) { c.strokeStyle = '#d23a4e'; c.beginPath(); c.moveTo(mx - 2.6, my - 2.6); c.lineTo(mx + 2.6, my + 2.6); c.moveTo(mx + 2.6, my - 2.6); c.lineTo(mx - 2.6, my + 2.6); c.stroke(); }
        else if (now_) { c.fillStyle = accent; c.beginPath(); c.arc(mx, my, 3 + sway(0.8 * Math.sin(now * 4)), 0, Math.PI * 2); c.fill(); }
        c.textAlign = 'center';
      }
      c.restore();
    }
    const FLIGHT_S = 1.5;
    function startFlights(before, after) {
      if (still.matches) return;                   // nothing flies: the whiteboard says who has it
      const now = (performance.now() - t0) / 1000;
      handovers(before, after).forEach((h, i) => {
        if (agents[h.to]) flights.push({ ...h, t: now + i * 0.25 });
      });
    }
    // Where she holds things, in buffer px.
    function handsOf(a) {
      if (!art) { const [x, y] = feet(a); return [x, y - CH * 0.45]; }
      const [x] = figureXY(a), tall = a.tall || heightAt(a.y);
      return [x, (a.headY || a.y - tall) + tall * 0.5];
    }
    function drawFlights(c, now) {
      flights = flights.filter((f) => now < f.t + FLIGHT_S && agents[f.to]);
      for (const f of flights) {
        const p = clamp((now - f.t) / FLIGHT_S, 0, 1);
        if (now < f.t) continue;
        const e = p * p * (3 - 2 * p), [tx, ty] = handsOf(agents[f.to]);
        const card = art && !f.from ? boardCards().find((b) => b.s.id === f.step) : null;
        const [sx, sy] = f.from && agents[f.from] ? handsOf(agents[f.from]) : card ? [card.x + card.w / 2, card.y + card.h / 2] : [W / 2, H * 0.15];
        const x = sx + (tx - sx) * e, y = sy + (ty - sy) * e - Math.sin(e * Math.PI) * 46;
        c.save();
        inBuffer();
        c.translate(x, y); c.rotate(Math.sin(e * Math.PI * 2) * 0.14);
        c.globalAlpha = Math.min(1, p * 8, (1 - p) * 8);
        c.shadowColor = 'rgba(0, 0, 0, 0.45)'; c.shadowBlur = 6 * k; c.shadowOffsetY = 3 * k;
        if (f.what === 'folder' && art) {
          const q = A.props.folder, s = 30 / Math.max(q.w, q.h);
          c.imageSmoothingEnabled = true; c.imageSmoothingQuality = 'high';
          c.drawImage(q.img, -q.w * s / 2, -q.h * s / 2, q.w * s, q.h * s);
        } else {
          c.fillStyle = f.what === 'folder' ? '#f2c14e' : '#ffffff';
          c.beginPath(); c.roundRect(-11, -8, 22, 16, 2); c.fill();
          c.shadowColor = 'transparent'; c.fillStyle = agents[f.to].st.accent; c.fillRect(-11, -8, 22, 3);
        }
        c.restore();
      }
    }

    const trace = (c, pts) => { c.beginPath(); pts.forEach(([x, y], i) => (i ? c.lineTo(x, y) : c.moveTo(x, y))); c.closePath(); };

    // The painted room, then figures and furniture from back to front. A piece of furniture is the
    // room itself drawn again inside its outline, so its edges always line up.
    function renderArt(c, now) {
      const M = A.meta;
      const pic = roomPic || A.room;
      const paint = scaled(roomPic ? 'room-other' : 'room', pic, 0, 0, pic.width, pic.height, W / pic.width);
      blit(paint, 0, 0);
      for (const id of ids) {
        const a = agents[id];
        const glow = a.at ? M.agents.plan.glow : a.st.glow, board = a.at || a.base === 'plan';
        if (!working(a) || (room && board)) continue;      // a team's whiteboard has its plan on it
        c.save();
        inBuffer();
        c.globalCompositeOperation = 'screen';
        c.globalAlpha = (board || a.base === 'browser' ? 0.16 : 0.5) + sway(0.06 * Math.sin(now * 3));
        c.fillStyle = a.st.accent;
        for (const q of glow) { trace(c, q); c.fill(); }
        c.restore();
      }
      if (room) drawBoard(c, now);
      const items = M.furniture.map((f) => ({ z: f.z, f }));
      for (const a of everyone()) items.push({ z: a.y, a });
      items.sort((p, q) => p.z - q.z);
      let someone = false;
      for (const it of items) {
        if (it.a) { drawArtAgent(c, it.a, now); someone = true; continue; }
        if (!someone) continue;                     // nobody behind it: it's already in the room
        c.save();
        inBuffer(); trace(c, it.f.outline); c.clip(); inDevice();
        blit(paint, 0, 0);
        c.restore();
      }
    }

    // By a busy agent's head: what it's working with. Over a waiting one: "!"; a finished one: a tick.
    function drawArtBadge(c, a, now) {
      const asking = a.status === 'waiting_approval', done = !asking && a.cheerUntil > now;
      const busy = working(a), held = a.status === 'waiting' && !a.walking;
      if (!asking && !done && !busy && !held) return;
      const r = Math.max(9 / cssScale, a.tall * 0.085);
      const [fx] = figureXY(a);
      const x = clamp(fx + a.tall * 0.36, r + 1, W - r - 1), y = a.headY + r + 2 + (asking ? sway(Math.sin(now * 5) * 1.5) : 0);
      c.save();
      inBuffer();
      c.globalAlpha = done ? Math.min(1, (a.cheerUntil - now) / 0.4) : 1;
      c.fillStyle = asking ? '#ffd23f' : done ? '#3ddc8a' : 'rgba(248,250,255,0.95)';
      c.strokeStyle = asking || done ? '#141a2c' : a.st.accent; c.lineWidth = 1.5;
      c.beginPath(); c.arc(x, y, r, 0, Math.PI * 2); c.fill(); c.stroke();
      if (busy) {
        const p = A.props[propFor(a.base, a.tool || a.task)], f = r * 1.45 / Math.max(p.w, p.h);
        c.imageSmoothingEnabled = true; c.imageSmoothingQuality = 'high';
        c.drawImage(p.img, x - p.w * f / 2, y - p.h * f / 2, p.w * f, p.h * f);
      } else if (asking) {
        c.fillStyle = '#141a2c'; c.font = `800 ${r * 1.5}px system-ui, sans-serif`;
        c.textAlign = 'center'; c.textBaseline = 'middle'; c.fillText('!', x, y + r * 0.08);
      } else if (held) {                            // the run is waiting: two bars
        c.fillStyle = '#3a4260'; c.fillRect(x - r * 0.42, y - r * 0.42, r * 0.28, r * 0.84); c.fillRect(x + r * 0.14, y - r * 0.42, r * 0.28, r * 0.84);
      } else {
        c.strokeStyle = '#0b2417'; c.lineWidth = r * 0.26; c.lineCap = c.lineJoin = 'round';
        c.beginPath(); c.moveTo(x - r * 0.42, y); c.lineTo(x - r * 0.1, y + r * 0.34); c.lineTo(x + r * 0.46, y - r * 0.32); c.stroke();
      }
      c.restore();
    }
    // Where the figure is drawn: on her seat when she types there, else on her feet.
    function figureXY(a) {
      const seat = a.shown && a.shown.key.endsWith(':type') && a.spot.seat;
      return [seat ? a.spot.seat[0] : a.x, a.y];
    }

    // Her halo lights up like a plumbob: her accent, or Lumi's mood colour when known.
    function drawHaloGlow(c, a, dx, top, now, name) {
      const hy = top + (name === 'sleep' ? 11 : 4);
      const glow = 0.28 + 0.14 * Math.sin(now * 2.2 + ids.indexOf(a.id));
      c.save();
      inBuffer();
      c.globalCompositeOperation = 'lighter';
      c.globalAlpha = glow;
      const g = c.createRadialGradient(dx + CW / 2, hy, 1, dx + CW / 2, hy, 14);
      g.addColorStop(0, mf.plumbob || a.st.accent); g.addColorStop(1, 'rgba(0,0,0,0)');
      c.fillStyle = g;
      c.fillRect(dx + CW / 2 - 14, hy - 8, 28, 16);
      c.restore();
    }

    // Over everything: the thought bubble, coffee steam, z z z.
    function drawActivity(c, a, now) {
      const name = poseName(a);
      const [fx] = feet(a);
      const top = a.headY;
      if (name === 'sleep') {
        if (still.matches) return;
        c.save();
        inBuffer();
        c.textAlign = 'center'; c.textBaseline = 'middle';
        for (let i = 0; i < 3; i++) {
          const t = ((now * 0.3) + i / 3) % 1;
          const zx = fx + 10 + t * 16 + Math.sin(t * 6 + i) * 3, zy = top + 14 - t * 34;
          c.globalAlpha = Math.max(0, Math.sin(t * Math.PI)) * 0.95;
          c.font = `700 ${10 + Math.round(t * 8)}px ui-monospace, Consolas, monospace`;
          c.lineWidth = 3; c.strokeStyle = '#141a2c'; c.strokeText('z', zx, zy);
          c.fillStyle = '#e7eeff'; c.fillText('z', zx, zy);
        }
        c.restore();
        return;
      }
      if (name !== 'drink' && name !== 'eat') return;
      if (name === 'drink' && a.dir !== 'up' && !art) {              // steam off the mug
        c.save();
        inBuffer();
        for (let i = 0; i < 3; i++) {
          const t = ((now * 0.6) + i / 3) % 1;
          c.globalAlpha = Math.sin(t * Math.PI) * 0.7;
          c.fillStyle = '#e7f6ff';
          const sx = fx + (a.dir === 'left' ? 6 : -6) + Math.sin(t * 8 + i) * 2;
          c.fillRect(Math.round(sx), Math.round(top + 46 - t * 16), 2, 2);
        }
        c.restore();
      }
      // A Sims-style thought bubble with what she's having.
      const bx = fx + (art ? a.tall * 0.3 : 18), by = top + 4, bob = sway(Math.sin(now * 2) * 1.5);
      c.save();
      inBuffer();
      c.fillStyle = 'rgba(250,252,255,0.96)'; c.strokeStyle = '#141a2c'; c.lineWidth = 2;
      c.beginPath(); c.arc(bx - 8, by + 22 + bob, 2, 0, Math.PI * 2); c.fill(); c.stroke();
      c.beginPath(); c.arc(bx - 3, by + 16 + bob, 3, 0, Math.PI * 2); c.fill(); c.stroke();
      c.beginPath(); c.ellipse(bx + 8, by + bob, 13, 10, 0, 0, Math.PI * 2); c.fill(); c.stroke();
      const ix = bx + 2, iy = by - 5 + bob;
      if (name === 'drink') {                                // a teal mug
        c.fillStyle = '#141a2c'; c.fillRect(ix - 1, iy - 1, 11, 12);
        c.fillStyle = '#4fb3a8'; c.fillRect(ix, iy, 9, 10);
        c.fillStyle = '#f7f8fc'; c.fillRect(ix, iy + 4, 9, 2);
        c.fillStyle = '#6a4630'; c.fillRect(ix + 1, iy, 7, 2);
        c.fillStyle = '#141a2c'; c.fillRect(ix + 9, iy + 2, 3, 6);
        c.fillStyle = '#4fb3a8'; c.fillRect(ix + 10, iy + 3, 1, 4);
      } else {                                               // a rice ball
        c.fillStyle = '#141a2c';
        c.beginPath(); c.moveTo(ix + 5, iy - 2); c.lineTo(ix + 12, iy + 11); c.lineTo(ix - 2, iy + 11); c.closePath(); c.fill();
        c.fillStyle = '#fbfbf6';
        c.beginPath(); c.moveTo(ix + 5, iy); c.lineTo(ix + 10, iy + 10); c.lineTo(ix, iy + 10); c.closePath(); c.fill();
        c.fillStyle = '#1b2a22'; c.fillRect(ix + 2, iy + 6, 6, 4);
      }
      c.restore();
    }

    function render(now) {
      const M = A.meta;
      const bctx = ctx;
      const bob2 = still.matches ? 0 : now;
      inDevice();
      ctx.imageSmoothingEnabled = false;
      ctx.clearRect(0, 0, canvas.width, canvas.height);
      if (art) renderArt(bctx, now);
      else {
        blit(scaled('floor', A.floor, 0, 0, A.floor.width, A.floor.height, RS), 0, 0);
        const screensOn = new Set();
        for (const id of ids) if (working(agents[id])) for (const i of agents[id].st.screens) screensOn.add(i);
        const items = [];
        M.drawables.forEach((d, i) => items.push({ z: d.z, d, i }));
        for (const id of ids) items.push({ z: agents[id].y + 8.5, a: agents[id] });
        items.sort((p, q) => p.z - q.z);
        for (const it of items) {
          if (it.a) { drawAgent(bctx, it.a, now); continue; }
          const d = it.d;
          let idx = d.a;
          if (d.on && screensOn.has(it.i)) idx = d.on[Math.floor(bob2 / 0.3) % d.on.length];
          else if (d.flicker) idx = now < flickerUntil ? d.flicker[2] : d.flicker[0];
          else if (d.frames && d.fps) idx = d.frames[Math.floor(bob2 * d.fps) % d.frames.length];
          drawAtlas(bctx, idx, d.x, d.y, d.flip);
        }
      }
      // the theme's light over the room (Sakura washes it pink, Cyberpunk cyan)
      if (light) {
        const alpha = light.alpha ?? 0.15;
        bctx.save();
        inBuffer();
        bctx.globalCompositeOperation = light.blend || 'soft-light';
        bctx.globalAlpha = alpha;
        bctx.fillStyle = light.tint;
        bctx.fillRect(0, 0, W, H);
        if (light.glow) {
          const g = bctx.createRadialGradient(W / 2, 0, 16, W / 2, 0, W * 0.75);
          g.addColorStop(0, light.glow); g.addColorStop(1, 'rgba(0,0,0,0)');
          bctx.globalCompositeOperation = 'screen';
          bctx.globalAlpha = alpha * 0.9;
          bctx.fillStyle = g;
          bctx.fillRect(0, 0, W, H);
        }
        bctx.restore();
      }
      for (const a of everyone()) drawActivity(bctx, a, now);
      if (art) for (const a of everyone()) drawArtBadge(bctx, a, now);
      if (flights.length) drawFlights(bctx, now);
      // bubbles over everything (Pixel Agents' permission "..." and done check)
      for (const id of art ? [] : ids) {
        const a = agents[id];
        const b = a.status === 'waiting_approval' ? A.bubblePerm : a.doneUntil > now ? A.bubbleDone : null;
        if (!b) continue;
        const bob = a.status === 'waiting_approval' ? Math.floor(bob2 * 2) % 2 : 0;
        bctx.globalAlpha = a.doneUntil > now && a.status !== 'waiting_approval' ? Math.min(1, (a.doneUntil - now) / 0.5) : 1;
        const [fx] = feet(a);
        const bs = scaled(b === A.bubblePerm ? 'bubble:perm' : 'bubble:done', b, 0, 0, b.width, b.height, RS);
        blit(bs, fx - b.width * RS / 2, a.headY - b.height * RS + 6 - bob * RS);
        bctx.globalAlpha = 1;
      }
      inDevice();
      // names + progress at native resolution
      if (art) { drawArtLabels(); placeOverlay(); return; }
      const fs = Math.max(10, Math.round(7 * k));
      ctx.font = `700 ${fs}px ui-monospace, Consolas, monospace`;
      ctx.textAlign = 'center'; ctx.textBaseline = 'top';
      for (const id of ids) {
        const a = agents[id];
        const [fx, fy] = feet(a);
        const x = X(fx), y = Y(fy + 2);
        ctx.fillStyle = 'rgba(8,8,16,0.75)'; ctx.fillText(nameOf(a), x + 1, y + 1);
        ctx.fillStyle = a.st.accent; ctx.fillText(nameOf(a), x, y);
        if (busyOf(a) && a.progress > 0) {
          const bw = 28 * k, bh = Math.max(2, Math.round(k * 1.5)), by = y + fs + 2;
          ctx.fillStyle = 'rgba(255,255,255,0.15)'; ctx.fillRect(x - bw / 2, by, bw, bh);
          ctx.fillStyle = a.st.accent; ctx.fillRect(x - bw / 2, by, bw * Math.min(1, a.progress / 100), bh);
        }
      }
      placeOverlay();
    }

    // Names on a dark chip, so they read on the floor, a desk or any theme's light.
    function drawArtLabels() {
      const dpr = window.devicePixelRatio || 1;
      const fs = Math.round(Math.max(10.5, Math.min(13, 9.5 * cssScale)) * dpr), padX = fs * 0.5, h = Math.round(fs * 1.5);
      ctx.font = `700 ${fs}px system-ui, "Segoe UI", sans-serif`;
      ctx.textAlign = 'center'; ctx.textBaseline = 'middle';
      for (const a of everyone().sort((p, q) => p.y - q.y)) {
        const [fx, fy] = figureXY(a);
        const text = a === partner ? 'Lux' : nameOf(a);
        const w = Math.round(ctx.measureText(text).width + padX * 2);
        const bar = busyOf(a) && a.progress > 0;
        const x = X(fx), y = Math.min(Y(fy + 4), canvas.height - h - (bar ? fs * 0.5 : 0) - 2);
        ctx.fillStyle = 'rgba(10,12,20,0.82)';
        ctx.beginPath(); ctx.roundRect(x - w / 2, y, w, h, h / 2); ctx.fill();
        ctx.fillStyle = a.st.accent; ctx.fillText(text, x, y + h / 2 + 0.5);
        if (bar) {
          const bw = Math.max(w, 34 * dpr), bh = Math.max(3, Math.round(3 * dpr)), by = y + h + 2;
          ctx.fillStyle = 'rgba(10,12,20,0.82)'; ctx.fillRect(x - bw / 2, by, bw, bh);
          ctx.fillStyle = a.st.accent; ctx.fillRect(x - bw / 2, by, bw * Math.min(1, a.progress / 100), bh);
        }
      }
    }

    function loop(nowMs) {
      raf = 0; timer = 0;
      if (destroyed || !visible || document.hidden || !A) return;
      const now = (nowMs - t0) / 1000;
      const dt = last ? Math.min(0.1, now - last) : 0;
      last = now;
      sim += dt;
      step(dt, now);
      const panning = aimCamera(dt);
      render(now);
      const wait = animating(now) || panning || dragFrom ? FAST_MS : SLOW_MS;
      timer = setTimeout(() => { raf = requestAnimationFrame(loop); }, Math.max(0, wait - 16));
    }

    function kick() {
      if (destroyed || raf || !visible || document.hidden || !A) return;
      clearTimeout(timer); timer = 0;
      last = 0;
      raf = requestAnimationFrame(loop);
    }

    // ── approval overlay (HTML, over the waiting Lumi's head) ─────
    const cards = new Map();
    function placeOverlay() {
      if (!A) return;
      const byAgent = new Map();
      for (const ap of approvals) {
        const id = ids.includes(askerOf(ap)) ? askerOf(ap) : ids[0];
        if (!byAgent.has(id)) byAgent.set(id, []);
        byAgent.get(id).push(ap);
      }
      for (const [id, el] of cards) if (!byAgent.has(id)) { el.remove(); cards.delete(id); }
      const placed = [];
      for (const [id, list] of byAgent) {
        let el = cards.get(id);
        const first = list[0];
        if (!el) {
          el = document.createElement('div');
          el.className = 'lumi-pl-ask';
          el.innerHTML = '<div class="lumi-pl-tool"></div><div class="lumi-pl-btns">'
            + '<button type="button" class="lumi-pl-no">Decline</button>'
            + '<button type="button" class="lumi-pl-yes">Approve</button></div>';
          el.querySelector('.lumi-pl-yes').addEventListener('click', () => decide(el.dataset.req, 'approve'));
          el.querySelector('.lumi-pl-no').addEventListener('click', () => decide(el.dataset.req, 'decline'));
          overlay.appendChild(el);
          cards.set(id, el);
        }
        if (el.dataset.req !== first.id) {
          el.dataset.req = first.id;
          el.querySelector('.lumi-pl-tool').textContent =
            `${nameOf(agents[id])} wants: ${first.tool}${list.length > 1 ? ` (+${list.length - 1})` : ''}`;
          el.title = (first.preview || '').slice(0, 600);
        }
        const a = agents[id];
        const [fx] = feet(a);
        // Over her head, but always whole: kept inside the picture and off the card before it.
        const half = el.offsetWidth / 2, high = el.offsetHeight;
        const lx = clamp((fx - camX) * cssScale, half + 4, Math.max(half + 4, wrapper.clientWidth - half - 4));
        let ty = Math.max(high + 4, (a.headY - (art ? 6 : 20)) * cssScale);
        for (const p of placed) if (Math.abs(p.x - lx) < p.half + half + 4 && Math.abs(p.y - ty) < high + 4) ty = p.y + high + 6;
        placed.push({ x: lx, y: ty, half });
        const left = Math.round(lx) + 'px', top = Math.round(ty) + 'px';
        if (el.style.left !== left) el.style.left = left;
        if (el.style.top !== top) el.style.top = top;
      }
      placeAnswer();
      placeInspect();
    }
    // The finished answer lies on Lumi's desk; a click opens the chat it's in.
    let answerBtn = null;
    function placeAnswer() {
      const show = !!room && room.status === 'done' && !!opts.onAnswer;
      if (!answerBtn) {
        if (!show) return;
        answerBtn = document.createElement('button');
        answerBtn.type = 'button'; answerBtn.className = 'lumi-pl-answer';
        answerBtn.textContent = 'Read the answer';
        answerBtn.addEventListener('click', () => { if (room) opts.onAnswer(room.id); });
        overlay.appendChild(answerBtn);
      }
      answerBtn.hidden = !show;
      if (!show) return;
      const [dx, dy] = art ? [346, 196] : [spotX(A.meta.agents.chat.work) * RS, (spotY(A.meta.agents.chat.work) - 34) * RS];
      const half = answerBtn.offsetWidth / 2;
      const left = Math.round(clamp((dx - camX) * cssScale, half + 4, Math.max(half + 4, wrapper.clientWidth - half - 4))) + 'px';
      if (answerBtn.style.left !== left) answerBtn.style.left = left;
      const top = Math.round(dy * cssScale) + 'px';
      if (answerBtn.style.top !== top) answerBtn.style.top = top;
    }
    function decide(id, decision) {
      if (!id) return;
      approvals = approvals.filter((ap) => ap.id !== id);
      if (opts.onDecision) opts.onDecision(id, decision);
      placeOverlay();
    }

    // ── click to inspect ────────────────────────────────────────
    function hitAgent(ev) {
      if (!A) return null;
      const r = canvas.getBoundingClientRect();
      const bx = (ev.clientX - r.left) / cssScale + camX, by = (ev.clientY - r.top) / cssScale;
      let best = null;
      for (const id of ids) {
        const a = agents[id];
        const [fx, fy] = art ? figureXY(a) : feet(a), reach = art ? a.tall * 0.28 : 16;
        if (bx >= fx - reach && bx <= fx + reach && by >= a.headY + 6 && by <= fy && (!best || a.y > best.y)) best = a;
      }
      return best;
    }
    const ago = (ms) => {
      const s = Math.max(0, Math.round(ms / 1000));
      return s < 60 ? `${s}s` : s < 3600 ? `${Math.floor(s / 60)}m ${s % 60}s` : `${Math.floor(s / 3600)}h ${Math.floor(s % 3600 / 60)}m`;
    };
    const clock = (t) => new Date(t).toLocaleTimeString([], { hour: '2-digit', minute: '2-digit', second: '2-digit' });

    function openInspect(a) {
      inspected = a.id;
      if (!inspectEl) {
        inspectEl = document.createElement('div');
        inspectEl.className = 'lumi-pl-inspect';
        inspectEl.setAttribute('role', 'dialog');
        inspectEl.innerHTML = '<div class="lumi-pl-in-head"><span class="lumi-pl-in-name"></span>'
          + '<span class="lumi-pl-pill"></span></div>'
          + '<div class="lumi-pl-in-task"></div>'
          + '<dl class="lumi-pl-in-meta"><dt class="lumi-pl-in-what"></dt><dd class="lumi-pl-in-model"></dd>'
          + '<dt class="lumi-pl-in-when"></dt><dd class="lumi-pl-in-since"></dd></dl>'
          + '<div class="lumi-pl-in-more" hidden><div class="lumi-pl-in-label"></div><p></p></div>'
          + '<div class="lumi-pl-in-label lumi-pl-in-recent">Recent</div><ol class="lumi-pl-in-hist"></ol>';
        overlay.appendChild(inspectEl);
      }
      inspectAt = 0;
      inspectEl.hidden = false;
      inspectEl.setAttribute('aria-label', `${nameOf(a)} agent`);
      fillInspect(true);
      placeInspect();
    }
    function closeInspect() { inspected = null; if (inspectEl) inspectEl.hidden = true; }
    function fillInspect(force) {
      if (!inspected || !inspectEl) return;
      const t = Date.now();
      if (!force && t - inspectAt < 1000) return;                 // the card text once a second
      inspectAt = t;
      const a = agents[inspected];
      const q = (s) => inspectEl.querySelector(s);
      q('.lumi-pl-in-name').textContent = nameOf(a);
      q('.lumi-pl-in-name').style.color = a.st.accent;
      const pill = q('.lumi-pl-pill');
      pill.textContent = STATUS_LABEL[a.status] || a.status;
      pill.className = `lumi-pl-pill s-${STATUS_LABEL[a.status] ? a.status : 'idle'}`;
      const doing = !busyOf(a) && a.beh ? AMBIENT_LABEL[a.beh.kind] : '';
      q('.lumi-pl-in-task').textContent = a.task || (doing ? `(${doing})` : 'Nothing right now');
      const own = room && room.members.find((m) => m.id === a.id);
      q('.lumi-pl-in-what').textContent = own ? 'Step' : 'Model';
      q('.lumi-pl-in-model').textContent = !own ? a.modelName || '—'       // the model that really runs it
        : own.step ? `${own.step} of ${room.steps.length}` : '—';
      const took = own && own.last && own.seconds != null;
      q('.lumi-pl-in-when').textContent = took ? 'Took' : 'In this state';
      q('.lumi-pl-in-since').textContent = ago(took ? own.seconds * 1000 : t - a.since);
      // In a team's room: its result, or on this PC what it's thinking while it works.
      const thought = own && !own.result && opts.thought ? opts.thought(room, own) : '';
      const more = own ? own.result || thought || '' : '';
      q('.lumi-pl-in-more').hidden = !more;
      if (more) {
        q('.lumi-pl-in-more .lumi-pl-in-label').textContent = own.result ? 'Result' : 'Thinking';
        q('.lumi-pl-in-more p').textContent = more;
      }
      q('.lumi-pl-in-recent').hidden = q('.lumi-pl-in-hist').hidden = !!own;
      const ol = q('.lumi-pl-in-hist');
      ol.textContent = '';
      for (const h of a.history) {
        const li = document.createElement('li');
        const time = document.createElement('time'); time.textContent = clock(h.t);
        const st = document.createElement('b'); st.textContent = STATUS_LABEL[h.status] || h.status;
        li.append(time, st, document.createTextNode(h.task ? ` ${h.task}` : ''));
        ol.append(li);
      }
      if (!a.history.length) ol.append(Object.assign(document.createElement('li'), { textContent: 'No changes yet.' }));
    }
    function placeInspect() {
      if (!inspected || !inspectEl) return;
      fillInspect(false);
      const a = agents[inspected];
      const [fx] = feet(a);
      const w = inspectEl.offsetWidth || 220, ww = wrapper.clientWidth;
      const aside = art ? a.tall * 0.34 : 20;
      let left = Math.round((fx - camX + aside) * cssScale);
      if (left + w > ww - 4) left = Math.max(4, Math.round((fx - camX - aside) * cssScale - w));
      const top = Math.max(4, Math.min(Math.round(a.headY * cssScale), wrapper.clientHeight - inspectEl.offsetHeight - 4));
      inspectEl.style.left = left + 'px';
      inspectEl.style.top = top + 'px';
    }
    const onCanvasClick = (ev) => {
      const a = hitAgent(ev);
      if (a) { openInspect(a); kick(); } else closeInspect();
    };
    const onDocDown = (ev) => {
      if (!inspected) return;
      if (inspectEl && inspectEl.contains(ev.target)) return;
      if (ev.target === canvas) return;                           // the canvas click decides
      closeInspect();
    };
    const onKey = (ev) => { if (ev.key === 'Escape' && inspected) { closeInspect(); ev.stopPropagation(); } };
    const onHover = (ev) => {
      if (dragFrom) {
        const moved = (ev.clientX - dragFrom.x) / cssScale;
        if (Math.abs(moved) > 3) dragFrom.dragged = true;
        camTarget = camX = clamp(dragFrom.cam - moved, 0, Math.max(0, W - viewW));
        manualUntil = performance.now() + 10000;
        kick();
        return;
      }
      canvas.style.cursor = hitAgent(ev) ? 'pointer' : (viewW < W - 0.5 ? 'grab' : '');
    };
    const onDown = (ev) => { if (viewW < W - 0.5) dragFrom = { x: ev.clientX, cam: camX, dragged: false }; };
    const onUp = () => { setTimeout(() => { dragFrom = null; }, 0); };
    canvas.addEventListener('click', (ev) => { if (dragFrom && dragFrom.dragged) return; onCanvasClick(ev); });
    canvas.addEventListener('mousemove', onHover);
    canvas.addEventListener('pointerdown', onDown);
    window.addEventListener('pointerup', onUp);
    document.addEventListener('pointerdown', onDocDown, true);
    document.addEventListener('keydown', onKey, true);

    // ── public API ──────────────────────────────────────────────
    function apply() {
      if (!A) return;
      const now = (performance.now() - t0) / 1000;
      const view = room ? teamView() : snapshot;
      for (const id of ids) {
        const a = agents[id];
        const s = view[id];
        if (!s) continue;
        const was = a.status, wasTask = a.task;
        a.status = s.status || 'idle';
        a.vs = s.visual_state || '';
        a.task = s.task || '';
        a.tool = s.tool || '';
        a.at = s.at === 'plan' ? A.meta.agents.plan.work : null;
        a.progress = Number(s.progress) || 0;
        a.model = s.model || null;
        a.modelName = s.model_name || null;
        if (was !== a.status || (a.task && a.task !== wasTask)) {
          if (was !== a.status) a.since = Date.now();
          a.history.unshift({ t: Date.now(), status: a.status, task: a.task });
          a.history.length = Math.min(a.history.length, HISTORY);
        }
        if (was !== 'idle' && was !== 'error' && a.status === 'idle') {
          // The illustrated office celebrates finished work only, not an approval that was turned down.
          const finished = was === 'thinking' || was === 'executing';
          if (room && s.last !== 'done') { /* a step that failed, or a plan made: nothing to cheer */ }
          else if (!art) a.doneUntil = now + DONE_BUBBLE_S;
          else if (finished) a.doneUntil = a.cheerUntil = now + DONE_BUBBLE_S;
        } else if (a.status !== 'idle') a.cheerUntil = 0;
        const cheers = a.cheerUntil > now;         // she stays put for it, then goes back
        if (busyOf(a)) {
          if (a.beh) { cancelBehavior(a); if (!a.walking) a.dir = a.spot.face || a.dir; }   // the backend always wins
          retarget(a);
        } else if (was !== a.status) {
          a.idleSince = sim; a.nextBeh = sim + IDLE_BEFORE_AMBIENT_S;
          if (a.beh) cancelBehavior(a);
          if (cheers) { a.walking = false; a.path = []; } else retarget(a);
        } else if (!a.beh && !cheers) {
          retarget(a);
        }
      }
      fillInspect(true);
      kick();
    }
    function update(snap) { snapshot = snap || {}; if (!room) apply(); }
    const teamView = () => Object.fromEntries(room.members.map((m) => [m.id, m]));

    // Another room, or somebody joined or left the team: everyone takes their place at once. The same
    // people: they walk, and what one finished goes to the next.
    const crew = (r) => (r ? `${r.id}|${r.members.map((m) => `${m.id}:${m.kind}:${m.name}`).join('|')}` : '');
    function setRoom(next) {
      const before = room;
      if (before) remember();
      room = next || null;
      if (!A) return;
      if (crew(before) !== crew(room)) { recast(); return; }
      if (!room) return;
      apply();
      startFlights(before, room);
    }
    const keyOf = (id) => `${room ? room.id : ''}:${id}`;
    function remember() { for (const id of ids) if (agents[id]) pasts.set(keyOf(id), { since: agents[id].since, history: agents[id].history, lunchDay: agents[id].lunchDay }); }
    function recast() {
      closeInspect();
      partner = null; flights = [];
      for (const id of Object.keys(agents)) delete agents[id];
      ids = room ? room.members.map((m) => m.id) : ORDER;
      seats = room ? seatRoom(A.meta, room.members) : A.meta.agents;
      const view = room ? teamView() : snapshot;
      for (const id of ids) {                       // appear in place, no walk-in
        const a = agents[id] = makeAgent(id), s = view[id];
        Object.assign(a, pasts.get(keyOf(id)));
        if (!s || !s.status || s.status === 'idle') continue;
        a.at = s.at === 'plan' ? A.meta.agents.plan.work : null;
        const w = workOf(a);
        Object.assign(a, { status: s.status, target: w, spot: w, col: w.col, row: w.row, x: spotX(w), y: spotY(w), dir: w.face });
      }
      castPartner();
      apply();
    }
    function setApprovals(list) { approvals = (list || []).filter((ap) => ap && ap.id); placeOverlay(); kick(); }

    // ── who's in the chat ───────────────────────────────────────
    function setPersona(p) {
      const mode = p && (p.mode === 'shadow' || p.mode === 'duo') ? p.mode : 'lumi';
      const speaker = p && (p.speaker === 'shadow' || p.speaker === 'lumi') ? p.speaker : '';
      if (mode === persona.mode && speaker === persona.speaker) return;
      persona = { mode, speaker };
      castPartner();
      if (A && !room && !agents.chat.beh) retarget(agents.chat);
      kick();
    }
    function castPartner() {
      if (!A || !art || room || persona.mode !== 'duo') { partner = null; return; }
      if (!partner) partner = makeAgent('partner');
      const speaks = partnersTurn();
      if (speaks && partner.beh) cancelBehavior(partner);
      if (!speaks && partner.status !== 'idle') { partner.idleSince = sim; partner.nextBeh = sim + IDLE_BEFORE_AMBIENT_S; }
      partner.status = speaks ? 'thinking' : 'idle';
      partner.vs = speaks ? 'reading' : 'standing';
      if (!partner.beh) retarget(partner);
    }

    // ── which office ────────────────────────────────────────────
    function open(assets, want) {
      if (A) remember();
      A = assets; art = want === 'art'; style = want;
      RS = art ? 1 : PIXEL_RS;
      W = A.meta.W * RS; H = A.meta.H * RS;
      if (!art) { CW = A.chars[ORDER[0]].cw; CH = A.chars[ORDER[0]].ch; }
      tint = document.createElement('canvas'); tint.width = CW; tint.height = CH;
      tctx = tint.getContext('2d');
      cache.clear(); camX = 0;
      canvas.classList.toggle('lumi-pl-art', art);
      styleBtn.hidden = false;
      styleBtn.textContent = art ? 'Pixel office' : 'Illustrated office';
      styleBtn.title = art ? 'Switch to the pixel office' : 'Switch to the illustrated office';
      resize();
      recast();
    }
    function start(want) {
      const run = ++starting;
      const load = want === 'art' ? loadArt(artBase) : loadAssets(base);
      return load.then((assets) => { if (!destroyed && run === starting) open(assets, want); }).catch((e) => {
        if (destroyed || run !== starting) return null;
        if (want === 'art') {
          console.warn(`[pipeline] the illustrated office didn't load (${e.message}); using the pixel one`);
          return start('pixel');
        }
        const note = document.createElement('div');
        note.className = 'lumi-pl-error';
        note.textContent = `The office pictures didn't load (${e.message}). Reload to try again.`;
        overlay.appendChild(note);
        console.error('[pipeline]', e);
        return null;
      });
    }
    function setStyle(want) {
      const next = want === 'pixel' ? 'pixel' : 'art';
      try { localStorage.setItem(STYLE_KEY, next); } catch (_) { /* private window: this visit only */ }
      return next === style && A ? Promise.resolve() : start(next);
    }
    let roomPic = null, roomWant = '';
    function setRoomArt(url) {
      const want = String(url || '');
      if (want === roomWant) return;
      roomWant = want;
      const use = (pic) => { if (destroyed || want !== roomWant) return; roomPic = pic; cache.delete('room-other'); kick(); };
      if (!want) { use(null); return; }
      const i = new Image();
      i.onload = () => use(i);
      i.onerror = () => use(null);                 // the usual room stays
      i.src = want;
    }
    const styleBtn = document.createElement('button');
    styleBtn.type = 'button'; styleBtn.className = 'lumi-pl-style'; styleBtn.hidden = true;
    styleBtn.addEventListener('click', () => setStyle(art ? 'pixel' : 'art'));
    overlay.appendChild(styleBtn);
    const onStill = () => kick();
    if (still.addEventListener) still.addEventListener('change', onStill);
    let saved = null;
    try { saved = localStorage.getItem(STYLE_KEY); } catch (_) { /* no storage */ }
    start((opts.style || saved) === 'pixel' ? 'pixel' : 'art');

    const ro = typeof ResizeObserver !== 'undefined' ? new ResizeObserver(resize) : null;
    if (ro) ro.observe(wrapper); else window.addEventListener('resize', resize);
    const io = typeof IntersectionObserver !== 'undefined'
      ? new IntersectionObserver((es) => { visible = es.some((e) => e.isIntersecting); if (visible) kick(); })
      : null;
    if (io) io.observe(canvas);
    const onVis = () => { if (!document.hidden) kick(); };
    document.addEventListener('visibilitychange', onVis);

    return {
      update, setApprovals, setLighting, setMood, setPersona, setStyle, setRoom, setRoomArt,
      destroy() {
        destroyed = true;
        cancelAnimationFrame(raf); clearTimeout(timer);
        if (ro) ro.disconnect(); else window.removeEventListener('resize', resize);
        if (io) io.disconnect();
        document.removeEventListener('visibilitychange', onVis);
        document.removeEventListener('pointerdown', onDocDown, true);
        document.removeEventListener('keydown', onKey, true);
        canvas.removeEventListener('mousemove', onHover);
        canvas.removeEventListener('pointerdown', onDown);
        window.removeEventListener('pointerup', onUp);
        if (still.removeEventListener) still.removeEventListener('change', onStill);
        cache.clear();
        window.removeEventListener('lumi-theme', onTheme);
        window.removeEventListener('lumi-mood', onMood);
        overlay.textContent = '';
      },
      get _agents() { return agents; },              // for tests
      get _ready() { return !!A; },
      get _sim() { return sim; },
      _behave(id, kind) { const a = agents[id]; if (a && !busyOf(a)) { a.idleSince = sim - 999; return startBehavior(a, kind); } return false; },
      _pick(id, idleFor) { return pickBehavior(agents[id], idleFor); },
      _pose(id) { return agents[id] ? poseName(agents[id]) : null; },
      get _style() { return A ? style : null; },
      get _partner() { return partner; },
      get _room() { return room && room.id; },
      get _flights() { return flights; },
      _figure(id) { return figureOf(id === 'partner' ? partner : agents[id]); },
      _artPose(id) { const a = id === 'partner' ? partner : agents[id]; return a && a.shown ? a.shown.key.split(':')[1] : null; },
      get _mood() { return mf; },
      get _size() { return { W, H, CW, CH }; },
      get _view() { return { k, cssScale, viewW, camX, cached: cache.size }; },
    };
  }

  window.LumiPipeline = { mount, bfs, straighten, artPose, propFor, seatRoom, handovers, ORDER, BEHAVIOR_WEIGHTS, moodFactors };
})();
