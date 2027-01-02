// Lumi Island: hidden sliver -> peek on hover -> open on click, with three
// mini-apps (Home, Chat, Calendar) and tool approvals that take over until
// answered. Everything arrives over Lumi's local socket (modules/hitl_server.py
// + modules/island_bridge.py): status, chat messages and calendar changes are
// PUSHED, so nothing here polls. Timers that exist: a reconnect timer while
// Lumi is unreachable, per-request timeouts while a request is in flight, and
// short UI debounces.
(() => {
  'use strict';

  const DEFAULT_WS = 'ws://127.0.0.1:5090/hitl';
  const MAX_BACKOFF = 10000;
  const MORPH_MS = 360;
  const LEAVE_MS = 450;
  const BLUR_CLOSE_MS = 1500;
  const SIZES = { hidden: [200, 8], peek: [330, 58], open: [480, 590], approval: [440, 310],
                  capture: [440, 96], flash: [330, 46],     // Quick Capture bar; a notice line
                  karaoke: [440, 104] };                    // lyrics while she sings (modules/karaoke.py)
  const HOME_OPEN_H = 640;         // Home grows the open island a little (Rust fit allows up to 700)
  // The window keeps one width (the widest state) and only its height changes.
  // Tauri resizes and then re-centres a window in two separate steps; with the
  // width changing too, the island (centred in the window) jumped sideways for a
  // frame on every hover. The width morph is all CSS inside this fixed window.
  const WIN_W = Math.max(...Object.values(SIZES).map(([w]) => w));
  const STATUS_TEXT = {
    idle: 'Here with you', thinking: 'Thinking…', tool_use: 'Using a tool…', speaking: 'Speaking…',
    gaming: 'Gaming mode', offline: 'Offline', connecting: 'Connecting…',
  };
  const DANGER = /^(run_command|run_in_terminal|write_file|delete_file|send_email|delete_event|browser_submit)$/;
  // Approvals that aren't "run this tool" (modules/shared_memory_gate.py, modules/live_browser.py).
  const ASK_TEXT = {
    share_memory: ['Lumi wants to remember', 'a memory both sisters share'],
    browser_domain: ['Lumi wants to visit', 'a new website'],
    browser_submit: ['Lumi wants to send', 'a form on a website'],
  };
  const MAX_UNREAD_SHOWN = 3;
  const HOUR_PX = 44;

  const $ = (id) => document.getElementById(id);
  const island = $('island');
  const pad = (n) => String(n).padStart(2, '0');

  // ── Window sizing (Rust: island/src-tauri/src/main.rs) ─────────
  function fit(w, h) {
    const invoke = window.__TAURI__ && window.__TAURI__.core && window.__TAURI__.core.invoke;
    if (invoke) invoke('fit', { width: w, height: h }).catch(() => {});
  }
  // Another PC (your desktop, over Tailscale): saved from the gear panel. When set,
  // it wins over everything else and the hello carries the pairing code.
  const REMOTE_KEY = 'lumi-island-remote';
  function loadRemote() {
    try { const r = JSON.parse(localStorage.getItem(REMOTE_KEY) || 'null'); return r && r.host ? r : null; } catch (_) { return null; }
  }
  function saveRemote(r) {
    try { if (r) localStorage.setItem(REMOTE_KEY, JSON.stringify(r)); else localStorage.removeItem(REMOTE_KEY); } catch (_) {}
  }
  let remote = loadRemote();
  const hostForUrl = (h) => (h.includes(':') && !h.startsWith('[') ? `[${h}]` : h);

  // ?ws=... is for opening the page in a browser during development; the app
  // itself gets the address from Lumi through its environment (island_ws_url).
  async function getWsUrl() {
    if (remote) return `ws://${hostForUrl(remote.host)}:${remote.port || 5090}/hitl`;
    const q = new URLSearchParams(location.search).get('ws');
    if (q) return q;
    const invoke = window.__TAURI__ && window.__TAURI__.core && window.__TAURI__.core.invoke;
    if (!invoke) return DEFAULT_WS;
    try { return (await invoke('island_ws_url')) || DEFAULT_WS; } catch (_) { return DEFAULT_WS; }
  }
  async function getToken() {
    const invoke = window.__TAURI__ && window.__TAURI__.core && window.__TAURI__.core.invoke;
    if (!invoke) return '';
    try { return await invoke('island_token'); } catch (_) { return ''; }
  }

  // ── State ──────────────────────────────────────────────────────
  let state = 'hidden';            // hidden | peek | open | approval
  let app = 'home';                // home | media | chat | calendar | pipeline
  let hovering = false;
  let beforeApproval = 'hidden';
  let leaveTimer = null, blurTimer = null;

  let ws = null, ready = false, retry = 500, reconnectTimer = null, lastClose = 0;
  let conn = 'connecting';         // connecting | online | offline
  let lumiState = 'idle';          // idle | thinking | tool_use | speaking
  let thinker = null;              // who is thinking ("lumi" / "shadow" / your persona's id), from lumi_status
  let thinkerFace = null;          // your persona's {speaker_name, speaker_color} while she thinks
  let talker = '';                 // Duo: whose line is playing, for the office
  let lumiTool = null;             // {tool, kind, label} while tool_use (modules/tool_status.py)
  // The desktop pet (pet.html). `allowed` is Lumi's Floating Lumi switch (desktop_pet.py,
  // the same one as in web Settings); `pin` is where you dragged her, kept on this PC.
  const PIN_KEY = 'lumi-island-pet-pin';
  const pet = { allowed: true, spot: 'corner', panel: null, window: null, shown: null, pin: null, shadow: false };
  try {
    const p = JSON.parse(localStorage.getItem(PIN_KEY) || 'null');
    if (Array.isArray(p) && p.length === 2 && p.every(Number.isFinite)) pet.pin = p;
  } catch (_) {}
  let gaming = false;
  let queue = [];                  // pending approvals
  let home = { snapshot: null, today: null };
  // Settings → General → Display in the web client; pushed to us when changed.
  let prefs = { time_format: '12h', units: 'imperial', location: '', place: '', has_location: false };
  let wx = { weather: null, error: null, code: null };
  let clockTimer = null;

  const effStatus = () => (conn !== 'online' ? conn : (gaming && lumiState === 'idle' ? 'gaming' : lumiState));

  const heightOf = (st, a = app) => (st === 'open' && a === 'home' ? HOME_OPEN_H : SIZES[st][1]);
  const islandClass = (st) => `island ${st}${app === 'home' ? ' tall' : ''}${island.classList.contains('danger') ? ' danger' : ''}`;

  // Voice presence: the desktop pet reacts to voice_state (pet.js "pet-voice"). While a
  // session is live and the island is minimized she is shown even if Floating Lumi is
  // off; petSync recomputes visibility from the saved setting, so it restores itself.
  const voice = { msg: null, force: false };
  function voiceSync() {
    const m = voice.msg;
    const force = !!(m && m.session_on) && (state === 'hidden' || state === 'peek');
    if (force !== voice.force) { voice.force = force; petSync(); }
    const t = petApi();
    if (t && m && pet.shown) t.event.emitTo('pet', 'pet-voice', m).catch(() => {});
  }

  function setState(next) {
    if (next === state) return;
    const h = heightOf(next);
    const ch = heightOf(state);
    const grows = h >= ch;
    if (grows) fit(WIN_W, h);                     // room first, then animate into it
    state = next;
    island.className = islandClass(next);
    $('approval').inert = next !== 'approval';
    $('capture').inert = next !== 'capture';
    $('karaoke').inert = next !== 'karaoke';
    if (!grows) setTimeout(() => { if (state === next) fit(WIN_W, h); }, MORPH_MS);
    syncVideo();
    syncClock();
    voiceSync();
    if (next === 'open' && app === 'chat') focusComposer();
    if (next === 'open' && app === 'home') loadChecklist(true);
    if (next === 'open' && app === 'duel') mdCommand();
  }

  // Where the island rests when nothing is open: an approval first, then the lyrics while she sings.
  // Rules live in island_state.js (window.IslandState); the old expressions stay as a fallback.
  const stateCtx = (x) => ({ queueLength: queue.length, karaokeOn: kara.on, hovering, voiceActive: false, minimized: false, ...x });
  const restState = () => (window.IslandState
    ? window.IslandState.restState(stateCtx())
    : (queue.length ? 'approval' : kara.on ? 'karaoke' : hovering ? 'peek' : 'hidden'));
  const goState = (event, x, fallback) =>
    setState(window.IslandState ? window.IslandState.next(state, event, stateCtx(x)) : fallback);
  function collapse() { setState(restState()); }

  // ── Status, video ──────────────────────────────────────────────
  function render() {
    const s = effStatus();
    island.dataset.status = s;
    const authFailed = conn === 'offline' && lastClose === 4401;
    $('status').textContent = authFailed ? (remote ? 'Pairing code rejected' : 'Restart from Lumi settings')
      : conn === 'offline' && remote ? `Can't reach ${remote.host}`
      : s === 'tool_use' && lumiTool ? `${lumiTool.label}…` : STATUS_TEXT[s];
    updateTyping();
    syncVideo();
    petSync();
    if (conn !== 'online') {
      ++duelRequest;
      duel = null;
      duelAction = duelError = '';
      mdRender();
    }
  }

  // ── Desktop pet ────────────────────────────────────────────────
  // A second, click-through window (pet.html, main.rs pet_*). This page owns the
  // socket, so it forwards Lumi's state to the pet and moves it when Lumi's
  // bridge says (pet_place: corner / coding / chat). Hidden in Gaming Mode, when
  // offline, and when this island is paired to another PC (the spot is about
  // that PC's screen, not this one).
  const reduceMotion = window.matchMedia ? window.matchMedia('(prefers-reduced-motion: reduce)') : { matches: false };
  function petApi() { const t = window.__TAURI__; return t && t.core && t.event ? t : null; }
  function petWanted() { return (pet.allowed || voice.force) && !remote && conn === 'online' && !gaming; }
  function petMove(instant) {
    const t = petApi();
    if (t && pet.shown) t.core.invoke('pet_move', {
      spot: pet.pin ? 'pinned' : pet.spot, instant: !!instant || reduceMotion.matches,
      panel: pet.panel, windowRect: pet.window,       // only for "terminal": beside VS Code's terminal
      at: pet.pin,                                    // only for "pinned": where you dropped her
    }).catch(() => {});
  }
  function petSync() {
    const sw = $('pet-on');
    if (sw) {
      sw.checked = pet.allowed;
      sw.disabled = remote || conn !== 'online';
      $('pet-sub').textContent = remote ? 'Only on the PC running Lumi'
        : pet.pin ? 'Pinned. Double-click her to let her roam' : 'On your desktop. Drag her to pin her';
    }
    const t = petApi();
    if (!t) return;
    const want = petWanted();
    if (want !== pet.shown) {
      pet.shown = want;
      t.core.invoke('pet_show', { show: want }).catch(() => {});
      if (want) petMove(true);                    // appear in place, glide from then on
    }
    if (want) t.event.emitTo('pet', 'pet-state', { state: lumiState, tool: lumiTool }).catch(() => {});
    if (want) t.event.emitTo('pet', 'pet-shadow', { active: petIsLux(), quiet: true }).catch(() => {});
    if (want && voice.msg) t.event.emitTo('pet', 'pet-voice', voice.msg).catch(() => {});
  }
  // In Duo the pet is whoever is talking, then the other sister once she's done (pet_speaker);
  // otherwise it follows the Lumi / Lux switch.
  function petIsLux() {
    return pet.duoMode === 'duo' && pet.duoFace ? pet.duoFace === 'shadow' : !!pet.shadow;
  }
  function petSpeaker(msg) {
    if (pet.duoMode !== 'duo') { pet.duoFace = null; return; }
    const who = msg.speaker === 'shadow' ? 'shadow' : 'lumi';
    talker = msg.done ? '' : who;
    castOffice();
    pet.duoFace = msg.done ? (who === 'shadow' ? 'lumi' : 'shadow') : who;
    const t = petApi();
    if (t && pet.shown) t.event.emitTo('pet', 'pet-shadow', { active: petIsLux(), quiet: true }).catch(() => {});
  }
  // The mic button (modules/audio_mixer.py), next to her tabs. Only the PC's own island has it:
  // a push reaches every island, so one without the button ignores it.
  let mic = null;
  function micSync(msg, pushed) {
    if (pushed && !mic) return;
    mic = msg && msg.available ? { muted: !!msg.muted } : null;
    const b = $('mic');
    b.hidden = !mic || remote;
    if (!mic) return;
    b.setAttribute('aria-pressed', String(mic.muted));
    b.title = mic.muted ? 'Lumi can’t hear you. Click to turn your mic on.' : 'Lumi can hear you. Click to mute your mic.';
  }
  // Lux (modules/shadow.py): the Home switch, a red-dark accent, a tinted pet.
  function shadowSync(msg) {
    if (msg && typeof msg.active === 'boolean') pet.shadow = msg.active;
    const shadowOn = !!pet.shadow;
    document.documentElement.classList.toggle('shadow', shadowOn);
    if (msg && msg.mode) pet.duoMode = msg.mode;
    if (pet.duoMode !== 'duo') { pet.duoFace = null; talker = ''; }
    castOffice();
    document.querySelectorAll('#duo-seg button').forEach((b) =>
      b.setAttribute('aria-pressed', String(b.dataset.mode === (pet.duoMode || 'lumi'))));
    const sw = $('shadow-on');
    if (sw) {
      sw.checked = shadowOn;
      sw.disabled = remote || conn !== 'online';
      $('shadow-sub').textContent = remote ? 'Only on the PC running Lumi'
        : shadowOn ? 'She has the mic. Lumi is in the basement' : 'Her bratty little sister, same model';
    }
    const t = petApi();
    if (t) t.event.emitTo('pet', 'pet-shadow', { active: petIsLux() }).catch(() => {});
  }

  // ── Stage (modules/stage.py): the Streamer Mode switch and the Karaoke shelf ──
  let stage = null;
  function stageSync(msg) {
    if (msg && msg.stream) stage = msg;
    const sw = $('stream-on');
    if (!sw) return;
    const s = stage && stage.stream;
    const where = s ? [s.twitch && `twitch.tv/${s.twitch}`, s.youtube && 'YouTube'].filter(Boolean).join(' + ') : '';
    sw.checked = !!(s && s.active);
    sw.disabled = remote || conn !== 'online' || !where;
    $('stream-sub').textContent = remote ? 'Only on the PC running Lumi'
      : !where ? 'Set channels on the web Stage page first'
      : s.active ? `Reading ${where} chat` : `Off. Reads ${where}`;
    if (mx.shelf === 'karaoke' && !$('mx-search').value.trim()) drawKaraokeShelf();
  }
  function drawKaraokeShelf() {
    const ul = $('mx-lib-list');
    const k = stage && stage.karaoke;
    if (!k) return emptyLine(ul, online() ? 'Loading songs…' : 'Lumi is offline.');
    ul.replaceChildren();
    if (k.playing) {
      const stop = row({ title: `Singing ${k.playing.title}`, subtitle: 'Tap to stop' },
        [['Stop', '■', () => stageCmd('karaoke_stop')]]);
      stop.classList.add('mx-row-feature');
      ul.append(stop);
    }
    for (const s of k.songs || []) {
      ul.append(row({ title: s.title, subtitle: s.lyrics ? 'Lyrics' : 'No lyrics' },
        k.playing ? [] : [['Sing', '▶', () => stageCmd('karaoke_play', { song: s.title })]]));
    }
    if (!ul.children.length) emptyLine(ul, 'No songs yet. Add audio and an .lrc to Documents\\Lumi Songs.');
  }
  async function stageCmd(type, data = {}) {
    try {
      const r = await req(type, data, 20000);
      if (r.error) throw new Error(r.error);
      stageSync(r);
      if (r.message) feed(r.message, 1, 'ok');
    } catch (e) { feed(`Couldn’t: ${e.message}`, 1, 'error'); }
    setTimeout(() => req('stage_get').then(stageSync).catch(() => {}), 1500);   // the song starts a moment later
  }

  // ── Karaoke ──────────────────────────────────────────────────
  // karaoke_start {title, lines: [{t, text, words: [{t, w}]}], at (epoch ms), duration};
  // the highlight is timed here from `at`, so nothing streams per word.
  const kara = { on: false, lines: [], at: 0, dur: 0, line: -2, raf: 0 };
  function karaLineEl(el, line, now) {
    el.textContent = '';
    if (!line) return;
    if (!line.words || !line.words.length) { el.textContent = line.text; return; }
    line.words.forEach((w) => {
      const s = document.createElement('span');
      s.textContent = w.w + ' ';
      s.dataset.t = w.t;
      el.appendChild(s);
    });
  }
  function karaTick() {
    if (!kara.on) return;
    const now = (Date.now() - kara.at) / 1000;
    let i = -1;
    while (i + 1 < kara.lines.length && kara.lines[i + 1].t <= now) i++;
    if (i !== kara.line) {
      kara.line = i;
      karaLineEl($('kara-now'), kara.lines[i], now);
      karaLineEl($('kara-next'), kara.lines[i + 1], now);
      if (i < 0 && !kara.lines.length) $('kara-now').textContent = 'No lyric file for this one.';
    }
    $('kara-now').querySelectorAll('span').forEach((s) => s.classList.toggle('sung', +s.dataset.t <= now));
    if (kara.dur) $('kara-prog').style.transform = `scaleX(${Math.min(1, Math.max(0, now / kara.dur))})`;
    kara.raf = requestAnimationFrame(karaTick);
  }
  function karaStart(msg) {
    cancelAnimationFrame(kara.raf);
    Object.assign(kara, { on: true, lines: Array.isArray(msg.lines) ? msg.lines : [], at: +msg.at || Date.now(),
                          dur: +msg.duration || 0, line: -2 });
    $('kara-title').textContent = msg.title || 'Karaoke';
    if (state === 'hidden' || state === 'peek' || state === 'flash') goState('karaoke_start', null, 'karaoke');
    karaTick();
  }
  function karaStop() {
    kara.on = false;
    cancelAnimationFrame(kara.raf);
    if (state === 'karaoke') goState('karaoke_stop', null, restState());
  }

  function petPlace(msg) {
    if (!msg) return;
    pet.allowed = msg.enabled !== false;
    const where = (p) => JSON.stringify([p.spot, p.panel || null, p.window || null]);
    const moved = msg.spot && where(msg) !== where(pet);
    if (msg.spot) { pet.spot = msg.spot; pet.panel = msg.panel || null; pet.window = msg.window || null; }
    petSync();
    if (moved) petMove(false);
  }

  function syncVideo() {
    const v = $('vid');
    const want = state !== 'hidden' && effStatus() !== 'gaming' && !document.hidden;
    if (want) { const p = v.play(); if (p && p.catch) p.catch(() => {}); } else if (!v.paused) v.pause();
  }
  document.addEventListener('visibilitychange', () => { syncVideo(); });

  // ── Request / response over the socket ─────────────────────────
  let seq = 0;
  const pending = new Map();
  function req(type, data = {}, timeout = 10000) {
    return new Promise((resolve, reject) => {
      if (!ws || !ready) return reject(new Error('offline'));
      const id = ++seq;
      const t = setTimeout(() => { pending.delete(id); reject(new Error('timeout')); }, timeout);
      pending.set(id, { resolve, reject, t });
      ws.send(JSON.stringify({ type, id, ...data }));
    });
  }
  const mail = window.IslandMail({ $, req });
  $('open-mail').addEventListener('click', () => openApp('mail'));

  function failAll(err) {
    for (const [, p] of pending) { clearTimeout(p.t); p.reject(err); }
    pending.clear();
  }

  // ── Connection ─────────────────────────────────────────────────
  async function connect() {
    reconnectTimer = null;
    conn = 'connecting'; render();
    const [token, url] = await Promise.all([getToken(), getWsUrl()]);
    let sock;
    try { sock = new WebSocket(url); } catch (_) { scheduleReconnect(); return; }
    ws = sock; ready = false;

    sock.onopen = () => {
      runtimeSeq = -1;                              // a fresh connection: the first runtime_state is the truth
      sock.send(JSON.stringify(remote ? { type: 'hello', pair: remote.code || '' } : { type: 'hello', token }));
    };
    sock.onmessage = (e) => {
      let msg;
      try { msg = JSON.parse(e.data); } catch (_) { return; }
      if (msg && typeof msg === 'object') onMessage(msg);
    };
    sock.onclose = (ev) => {
      if (ws === sock) ws = null;
      ready = false; lastClose = ev.code;
      failAll(new Error('offline'));
      conn = 'offline'; lumiState = 'idle';
      runtime = null; renderRuntime();                        // no trail from a backend that is gone
      if (queue.length) { queue = []; renderApproval(); }     // Lumi fell back to the terminal
      render();
      // A rejected pairing code won't get better by retrying (and five tries
      // lock this device out): wait until a new code is saved in the gear panel.
      if (remote && ev.code === 4401) return;
      scheduleReconnect();
    };
    sock.onerror = () => { try { sock.close(); } catch (_) {} };
  }
  function scheduleReconnect() {
    if (reconnectTimer) return;
    reconnectTimer = setTimeout(connect, retry);
    retry = Math.min(retry * 2, MAX_BACKOFF);
  }

  function onMessage(msg) {
    if (msg.id != null && pending.has(msg.id)) {
      const p = pending.get(msg.id);
      pending.delete(msg.id); clearTimeout(p.t);
      return msg.type === 'error' ? p.reject(new Error(msg.message || 'error')) : p.resolve(msg);
    }
    switch (msg.type) {
      case 'hello_ok':
        ready = true; retry = 500; lastClose = 0; conn = 'online';
        gaming = !!msg.gaming;
        render(); loadHome(); loadChat(); loadUiState(); briefLoad();
        req('pet_get').then(petPlace).catch(() => {});
        req('shadow_get').then(shadowSync).catch(() => {});
        req('mic_get').then((r) => micSync(r)).catch(() => {});
        req('stage_get').then(stageSync).catch(() => {});
        mdCommand();
        req('office_get').then((r) => { rooms = r.rooms || []; if (office) office.set(rooms); }).catch(() => {});
        if (app === 'calendar') loadCalendar();
        if (app === 'mail') mail.load();
        onFocusOnline();
        flushCaptures();
        loadShortcuts();
        loadChecklist(true);
        flushNotes();
        island.dataset.gaming = String(gaming);
        if (app === 'media') mediaOpen();
        req('get_activity').then(setActivity).catch(() => {});
        break;
      case 'activity_update':                      // modules/activity_feed.py
        setActivity(msg);
        break;
      case 'brief':                                // modules/daily_brief.py: a new brief
        briefShow(msg.brief, true);
        if (state !== 'open') app = 'home';          // opening the island shows it
        notice(`${msg.brief.icon || '✦'} ${msg.brief.title}: open the island to read it`, 'ok');
        break;
      case 'duet_update':                          // modules/duet_agent.py: a task moved on
        if (app === 'tasks') tasksRefresh();
        break;
      case 'shortcuts_update':                     // added or removed on another island or the web API
        setShortcuts(msg.shortcuts);
        break;
      case 'media_state':                          // now playing changed (modules/media_bridge.py)
        setMedia(msg.state);
        break;
      case 'theme_update':
        ui.theme = msg.theme || ui.theme; applyTheme();
        break;
      case 'season_update':                        // the web app's seasonal choice (modules/season_sync.py)
        applySeason(msg.season);
        break;
      case 'hybrid_mode_update':
        ui.hybrid = msg; renderBrain();
        break;
      case 'mood_update':                          // Lumi's mood, for the Pipeline's Lumis
        applyMood(msg.mood);
        break;
      case 'knowledge_ingest_start':
        if (msg.source !== 'island' && !focus.running) feed(`Lumi is reading ${msg.file}…`, 0.5);
        break;
      case 'knowledge_ingest_finish':
        if (msg.source !== 'island' && !focus.running) feed(msg.ok ? `Lumi learned ${msg.file} · ${msg.chunks} passages` : `Couldn't learn ${msg.file}: ${msg.error}`, 1, msg.ok ? 'ok' : 'error');
        break;
      case 'overlay_annotation':
      case 'overlay_annotation_clear':
        // Desktop overlay (LUMI_DESKTOP_OVERLAY=1): hand the event to the overlay window.
        if (invoke) invoke('overlay_show', { payload: JSON.stringify(msg) }).catch(() => {});
        break;
      case 'lumi_status':
        if (STATUS_TEXT[msg.state]) {
          lumiState = msg.state; lumiTool = msg.tool || null;
          thinker = msg.state === 'thinking' ? (msg.speaker || null) : null;
          thinkerFace = thinker && msg.speaker_name ? { name: msg.speaker_name, color: msg.speaker_color } : null;
          if (thinker) petSpeaker({ speaker: thinker, done: false });   // Duo: her face, thinking
          render();
        }
        break;
      case 'pet_place':
        petPlace(msg);
        break;
      case 'pet_speaker':                          // Duo: who is talking (desktop_pet.speaker)
        petSpeaker(msg);
        break;
      case 'karaoke_start':
        karaStart(msg);
        req('stage_get').then(stageSync).catch(() => {});
        break;
      case 'karaoke_stop':
        karaStop();
        req('stage_get').then(stageSync).catch(() => {});
        break;
      case 'shadow_state':
        if (!msg.id) shadowSync(msg);              // replies to our own requests resolve req()
        break;
      case 'pet_react':                            // a terminal command failed (desktop_pet.terminal_failed)
        if (pet.shown && petApi()) petApi().event.emitTo('pet', 'pet-react', msg).catch(() => {});
        break;
      case 'agent_update':
        agents = msg.agents || agents; renderPipeline();
        break;
      case 'office_rooms':                         // a room for each chat with an agent team (office_rooms.py)
        if (office) office.set(msg.rooms); else rooms = msg.rooms || [];
        break;
      case 'runtime_state':
        applyRuntime(msg);
        break;
      case 'voice_state':                          // voice_session.py: authoritative voice state
        voice.msg = msg; voiceSync();
        if (window.IslandSeason) window.IslandSeason.voice(msg.state);
        break;
      case 'lumi_mode':
        gaming = !!msg.gaming; render();
        island.dataset.gaming = String(gaming);   // the Media tab drops blur and animation
        if (gaming && focus.running) endFocus('gaming');
        break;
      case 'snapshot':
        home.snapshot = msg.snapshot; renderHome();
        cal.cache.clear();                       // calendar may have changed
        if (state === 'open' && app === 'calendar') loadCalendar(true);
        break;
      case 'checklist_changed': loadChecklist(); break;
      case 'mail_changed':if (state === 'open' && app === 'mail') mail.load(); break;
      case 'prefs': applyPrefs(msg.prefs); break;
      case 'chat_message': addMessage(msg.message); break;
      case 'chat_edit': editMessage(msg.message); break;
      case 'chat_reset': loadChat(); break;
      case 'mic_state': micSync(msg, true); break;   // the hotkey, the web app or a call
      case 'chats_update': loadChats(); break;      // a chat opened, renamed or deleted elsewhere
      case 'approval_request':
        if (msg.id && !queue.some((r) => r.id === msg.id)) {   // re-sent on reconnect
          queue.push({ id: String(msg.id), tool: String(msg.tool || ''), preview: String(msg.preview || ''),
                       can_always: !!msg.can_always,
                       office: msg.office, agent: msg.agent || 'chat' });   // pipeline.js maps old names (lead, main) itself
          renderApproval();
        }
        break;
      case 'approval_resolved':                    // answered from another screen (web app)
      case 'approval_expired': {
        const n = queue.length;
        queue = queue.filter((r) => r.id !== msg.id);
        if (queue.length !== n) renderApproval();
        break;
      }
    }
  }

  // ── Header and tabs ────────────────────────────────────────────
  function setApp(name) {
    // The gear's panel covers the apps: picking any tab (even the current one)
    // closes it, so a tab always takes one click to show its app.
    if (!$('settings').hidden) closeSettings();
    const before = heightOf(state);
    app = name;
    const after = heightOf(state);
    if (after !== before) {                       // Home is a little taller than the other apps
      if (after > before) fit(WIN_W, after);
      else setTimeout(() => { if (heightOf(state) === after) fit(WIN_W, after); }, MORPH_MS);
    }
    island.className = islandClass(state);
    document.querySelectorAll('.tab').forEach((b) => b.setAttribute('aria-selected', String(b.dataset.app === name)));
    toggleMore(false);
    toggleChatList(false);
    const extra = $('more-menu').querySelector(`.tab[data-app="${name}"]`);      // a page from More names itself there
    $('more-name').textContent = !extra ? 'More' : extra.textContent.trim();
    $('more').classList.toggle('on', !!extra);
    document.querySelectorAll('.app').forEach((s) => s.classList.toggle('on', s.id === `app-${name}`));
    syncClock();
    if (name === 'home') { loadHome(); renderHub(); loadShortcuts(); loadChecklist(true); }
    if (name === 'chat') { scrollMsgs(true); if (state === 'open') focusComposer(); }
    if (name === 'calendar') loadCalendar();
    if (name === 'mail') mail.load();
    if (name === 'pipeline') renderPipeline();
    if (name === 'media') mediaOpen(); else mediaClose();
    if (name === 'claude' && state === 'open') { $('cl-input').focus(); claudeStatus(); }
    if (name === 'tasks') tasksOpen(); else tasksClose();
    if (name === 'duel') mdCommand();
  }
  function toggleMore(on) {
    $('more-menu').hidden = !on;
    $('more').setAttribute('aria-expanded', String(on));
    if (on) $('more-menu').querySelector('button').focus();
  }
  $('more').addEventListener('click', () => toggleMore($('more-menu').hidden));
  document.addEventListener('pointerdown', (e) => {
    if (!$('more-menu').hidden && !e.target.closest('#more-menu, #more')) toggleMore(false);
  });
  // Esc closes the menu or the chat list before it closes the island.
  document.addEventListener('keydown', (e) => {
    const menu = !$('more-menu').hidden, list = !$('chat-list').hidden;
    if (e.key !== 'Escape' || !(menu || list)) return;
    e.preventDefault(); e.stopImmediatePropagation();
    if (menu) { toggleMore(false); $('more').focus(); } else { toggleChatList(false); $('chat-pick').focus(); }
  }, true);
  function openApp(name) { setApp(name); goState('open_app', null, queue.length ? 'approval' : 'open'); }

  // ── Lumi's brain: theme sync, Cloud Escalation, drag-and-drop learning ──
  // Theme: follows the desktop ("Sync with Desktop", the default) or keeps its own
  // choice; both live in this island's localStorage. Cloud Escalation and the
  // privacy badge mirror the desktop (hybrid_mode_update). Files dropped on the
  // island are sent in chunks over this socket (knowledge_upload_*), so a Surface
  // paired over Tailscale teaches the desktop's Lumi just like the desktop does.
  const SYNC_KEY = 'lumi-island-theme-sync', LOCAL_KEY = 'lumi-island-theme-local';
  const store = {
    get(k, d) { try { const v = localStorage.getItem(k); return v === null ? d : v; } catch (_) { return d; } },
    set(k, v) { try { localStorage.setItem(k, v); } catch (_) {} },
  };
  let ui = { theme: 'default', themes: [], hybrid: null };
  const themeSync = () => store.get(SYNC_KEY, '1') === '1';
  if (window.LumiThemes) {
    window.LumiThemes.init({ base: 'themes/', surface: 'island', host: island,
                             initial: themeSync() ? null : store.get(LOCAL_KEY, null) });
  }

  // Lumi's mood (modules/mood_sync.py): kept on window so the Pipeline tab starts with
  // it when it mounts, and announced to it while it's on screen (pipeline.js listens).
  function applyMood(m) {
    window.lumiMood = m || null;
    window.dispatchEvent(new CustomEvent('lumi-mood', { detail: window.lumiMood }));
  }

  // Kept on window too, for seasonal_island.js if it loads after the answer.
  function applySeason(choice) {
    window.lumiSeasonChoice = choice || null;
    if (window.IslandSeason) window.IslandSeason.web(window.lumiSeasonChoice);
  }

  function wantedTheme() { return themeSync() ? ui.theme : store.get(LOCAL_KEY, ui.theme); }
  function applyTheme() {
    const id = wantedTheme();
    if (window.LumiThemes && id && window.LumiThemes.current() !== id) window.LumiThemes.apply(id);
    renderBrain();
  }
  function renderBrain() {
    const pick = $('theme-pick');
    if (pick && ui.themes.length && pick.options.length !== ui.themes.length) {
      pick.textContent = '';
      for (const t of ui.themes) { const o = el('option', null, t.name); o.value = t.id; pick.append(o); }
    }
    if (pick) pick.value = wantedTheme();
    const sync = $('theme-sync');
    if (sync) sync.checked = themeSync();
    const h = ui.hybrid;
    const sw = $('hybrid'), badge = $('privacy'), sub = $('hybrid-sub');
    if (h && sw) {
      sw.checked = !!h.enabled;
      sw.disabled = !(ws && ready);
      badge.textContent = h.badge;
      badge.className = `privacy ${h.fully_local ? 'is-local' : 'is-cloud'}`;
      sub.textContent = h.enabled
        ? (h.cloud_problem ? `Not ready: ${h.cloud_problem}` : `Hard prompts go to ${h.cloud_model}`)
        : 'Off: everything runs on your PC';
    }
  }
  async function loadUiState() {
    try {
      const s = await req('ui_state');
      ui = { theme: s.theme, themes: s.themes || [], hybrid: s.hybrid };
      applyTheme();
      if ('mood' in s) applyMood(s.mood);
      if ('season' in s) applySeason(s.season);
    } catch (_) { /* older Lumi without themes: keep the default */ }
  }
  $('theme-pick').addEventListener('change', async (e) => {
    const id = e.target.value;
    if (themeSync()) {
      try { const s = await req('theme_set', { theme: id }); ui.theme = s.theme; } catch (_) {}
    } else {
      store.set(LOCAL_KEY, id);
    }
    applyTheme();
  });
  $('theme-sync').addEventListener('change', (e) => {
    store.set(SYNC_KEY, e.target.checked ? '1' : '0');
    if (!e.target.checked) store.set(LOCAL_KEY, window.LumiThemes ? window.LumiThemes.current() : ui.theme);
    applyTheme();
  });
  $('hybrid').addEventListener('change', async (e) => {
    const on = e.target.checked;
    e.target.disabled = true;
    try { const h = await req('hybrid_set', { enabled: on }); ui.hybrid = h; } catch (_) { e.target.checked = !on; }
    renderBrain();
  });

  // Feed progress (this island's uploads and anyone else's ingests).
  let feedTimer = null;
  function feed(text, pct, kind) {
    const f = $('feed');
    if (!f) return;
    clearTimeout(feedTimer);
    f.hidden = false;
    f.className = `feed${kind ? ' f-' + kind : ''}`;
    f.querySelector('.feed-text').textContent = text;
    f.querySelector('.feed-bar i').style.width = `${Math.round(Math.max(0, Math.min(1, pct)) * 100)}%`;
    if (kind === 'ok' || kind === 'error') feedTimer = setTimeout(() => { f.hidden = true; }, 6000);
  }

  const CHUNK = 36 * 1024;                     // raw bytes per message: base64 stays under the 64 KB socket cap
  function b64(buf) {
    let s = '';
    const bytes = new Uint8Array(buf);
    for (let i = 0; i < bytes.length; i += 0x8000) s += String.fromCharCode.apply(null, bytes.subarray(i, i + 0x8000));
    return btoa(s);
  }
  async function uploadOne(file) {
    const begin = await req('knowledge_upload_begin', { name: file.name, size: file.size });
    if (!begin.ok) throw new Error(begin.error || 'refused');
    for (let off = 0; off < file.size; off += CHUNK) {
      const part = await file.slice(off, off + CHUNK).arrayBuffer();
      const r = await req('knowledge_upload_chunk', { upload: begin.upload, data: b64(part) }, 30000);
      if (!r.ok) throw new Error(r.error || 'upload failed');
      feed(`Feeding Lumi ${file.name}…`, 0.85 * (off + part.byteLength) / file.size);
    }
    feed(`Lumi is reading ${file.name}…`, 0.92);
    const done = await req('knowledge_upload_end', { upload: begin.upload }, 300000);
    if (!done.ok) throw new Error(done.error || 'indexing failed');
    return done.result;
  }
  async function feedFiles(files) {
    if (!(ws && ready)) { feed('Not connected to Lumi', 0, 'error'); return; }
    let learned = 0, chunks = 0;
    const errors = [];
    for (const f of files) {
      try { const r = await uploadOne(f); learned++; chunks += r.chunks; } catch (e) { errors.push(`${f.name}: ${e.message}`); }
    }
    if (learned) feed(`Lumi learned ${learned} file${learned === 1 ? '' : 's'} · ${chunks} passages${errors.length ? ` (${errors.length} skipped)` : ''}`, 1, 'ok');
    else feed(`Nothing learned: ${errors.join('; ')}`, 1, 'error');
  }
  let dragDepth = 0;
  const hasFiles = (e) => [...((e.dataTransfer && e.dataTransfer.types) || [])].includes('Files');
  island.addEventListener('dragenter', (e) => {
    if (!hasFiles(e)) return;
    dragDepth++;
    island.classList.add('dropping');
    if (state !== 'open') openApp('home');
  });
  island.addEventListener('dragleave', (e) => {
    if (!hasFiles(e)) return;
    dragDepth = Math.max(0, dragDepth - 1);
    if (!dragDepth) island.classList.remove('dropping');
  });
  island.addEventListener('dragover', (e) => { if (hasFiles(e)) e.preventDefault(); });
  island.addEventListener('drop', (e) => {
    if (!hasFiles(e)) return;
    e.preventDefault();
    dragDepth = 0;
    island.classList.remove('dropping');
    const files = [...e.dataTransfer.files];
    if (files.length) { setApp('home'); feedFiles(files); }
  });

  $('avatar').addEventListener('click', () => (state === 'open' ? collapse() : openApp(app)));
  document.querySelectorAll('.tab').forEach((b) => b.addEventListener('click', () => openApp(b.dataset.app)));
  $('collapse').addEventListener('click', collapse);
  $('mic').addEventListener('click', async (e) => {
    const b = e.currentTarget;
    if (!mic || b.disabled) return;
    b.disabled = true;
    try {
      const r = await req('mic_set', { muted: !mic.muted });
      if (r.error) throw new Error(r.error);
      micSync(r);
    } catch (err) { feed(err.message === 'offline' ? 'Lumi isn’t running' : (err.message || 'Couldn’t switch the mic'), 0, 'warn'); }
    b.disabled = false;
  });
  // A click on the sliver or on the peek card (not one of its buttons) opens it.
  island.addEventListener('click', (e) => {
    if ((state === 'hidden' || state === 'peek' || state === 'karaoke') && !e.target.closest('button, input, select, textarea, a')) openApp(app);
  });

  island.addEventListener('mouseenter', () => {
    hovering = true; clearTimeout(leaveTimer);
    if (state === 'hidden') goState('hover_in', null, 'peek');     // the lyrics stay up while she sings
  });
  island.addEventListener('mouseleave', () => {
    hovering = false; clearTimeout(leaveTimer);
    leaveTimer = setTimeout(() => { if (state === 'peek' && !hovering) goState('hover_out', { hovering: false }, restState()); }, LEAVE_MS);
  });
  // An open island stays put while you work in it; it tucks away on Esc, the
  // collapse button, or once you click back into your game.
  window.addEventListener('blur', () => {
    clearTimeout(blurTimer);
    if (state === 'capture') { closeCapture(); return; }       // clicked into another app
    if (state !== 'open') return;
    blurTimer = setTimeout(() => {
      if (state === 'open' && !document.hasFocus() && !$('input').value.trim() && $('settings').hidden) collapse();
    }, BLUR_CLOSE_MS);
  });
  window.addEventListener('focus', () => clearTimeout(blurTimer));
  document.addEventListener('keydown', (e) => {
    if (e.key !== 'Escape') return;
    if (state === 'capture') closeCapture();
    else if (state === 'open') collapse();
  });

  // ── Home ───────────────────────────────────────────────────────
  async function loadHome() {
    try {
      const res = await req('get_home');
      home.snapshot = res.snapshot;
      if (res.prefs) prefs = { ...prefs, ...res.prefs };
      if (STATUS_TEXT[res.state]) lumiState = res.state;
      render();
    } catch (_) { /* offline: keep what we have */ }
    renderHome();
    syncClock();
    loadToday();
    loadWeather(false);
  }

  // ── Now: time, day, weather ────────────────────────────────────
  const is12 = () => prefs.time_format !== '24h';
  const timeOpts = () => (is12() ? { hour: 'numeric', minute: '2-digit', hour12: true }
                                 : { hour: '2-digit', minute: '2-digit', hour12: false, hourCycle: 'h23' });
  function renderNow() {
    const d = new Date();
    const parts = new Intl.DateTimeFormat([], timeOpts()).formatToParts(d);
    $('clock-t').textContent = parts.filter((p) => p.type !== 'dayPeriod').map((p) => p.value).join('').trim();
    $('clock-ap').textContent = (parts.find((p) => p.type === 'dayPeriod') || {}).value || '';
    $('date').textContent = d.toLocaleDateString([], { weekday: 'long', month: 'long', day: 'numeric' });
  }
  // One tick a minute, and only while Home is actually on screen.
  function syncClock() {
    clearTimeout(clockTimer); clockTimer = null;
    if (state !== 'open' || app !== 'home') return;
    renderNow();
    clockTimer = setTimeout(syncClock, 60000 - (Date.now() % 60000) + 50);
  }
  async function loadWeather(force) {
    try {
      const res = await req('get_weather', { refresh: !!force });
      wx = { weather: res.weather, error: res.error || null, code: res.code || null };
    } catch (_) { return; }
    renderWeather();
  }
  function renderWeather() {
    const w = wx.weather;
    if (!w) {
      const none = wx.code === 'not_configured';
      $('wx-icon').textContent = none ? '' : '\u2601\uFE0F';
      $('wx-temp').textContent = none ? 'No weather' : 'Weather offline';
      $('wx-text').textContent = '';
      $('wx-sub').textContent = none ? 'Add your city in Lumi: Settings, then General, then Display.' : (wx.error || '');
      return;
    }
    $('wx-icon').textContent = w.icon;
    $('wx-temp').textContent = `${w.temp}${w.unit}`;
    $('wx-text').textContent = w.text;
    const bits = [];
    if (w.high != null && w.low != null) bits.push(`H ${w.high}\u00B0  L ${w.low}\u00B0`);
    if (w.precip != null) bits.push(`Rain ${w.precip}%`);
    if (w.feels != null) bits.push(`Feels ${w.feels}\u00B0`);
    bits.push((w.place || '').split(', ').slice(0, 2).join(', '));      // "Kennesaw, Georgia", not the country too
    $('wx-sub').textContent = bits.filter(Boolean).join('  \u00B7  ') + (w.stale ? '  (old reading)' : '');
  }
  function applyPrefs(p) {
    if (!p) return;
    const placeChanged = p.place !== prefs.place || p.units !== prefs.units || p.has_location !== prefs.has_location;
    prefs = { ...prefs, ...p };
    syncClock(); renderHome(); drawCal();
    if (placeChanged) loadWeather(true);
  }

  async function loadToday() {
    const t = startOfDay(new Date());
    try {
      const res = await req('get_calendar', { start: ymd(t), end: ymd(addDays(t, 1)) });
      home.today = res.error ? null : res.events;
    } catch (_) { return; }
    renderHome();
  }

  function untilText(start, allDay) {
    const mins = Math.round((start - Date.now()) / 60000);
    if (allDay) return 'All day';
    if (mins <= 0) return 'Happening now';
    if (mins < 60) return `In ${mins} min`;
    if (mins < 1440) return `In ${Math.floor(mins / 60)} h ${mins % 60} min`;
    return start.toLocaleDateString([], { weekday: 'long', month: 'short', day: 'numeric' });
  }

  function renderHome() {
    const s = home.snapshot;
    const note = $('home-note');
    const ul = $('unread');
    ul.replaceChildren();
    const todayList = $('today');
    todayList.replaceChildren();
    $('today-card').hidden = !(s && s.connected && s.connected.google);
    if (home.today) {
      // the event already shown as "Next up" isn't listed a second time
      const up = s && s.connected && s.connected.google ? s.next_event : null;
      const isUp = (e) => up && e.title === up.title && Date.parse(e.start) === Date.parse(up.start);
      const left = home.today.filter((e) => (evBounds(e)[1] > new Date() || e.all_day) && !isUp(e));
      if (!left.length) todayList.append(li('empty', 'Nothing else today.'));
      for (const e of left.slice(0, 5)) {
        const [st, en] = evBounds(e);
        const row = document.createElement('li');
        const time = document.createElement('time');
        time.textContent = e.all_day ? 'All day' : `${clock(st)} – ${clock(en)}`;
        row.append(time, span('t', e.title));
        todayList.append(row);
      }
    }
    if (!s || !s.connected || !s.connected.google) {
      $('next-title').textContent = 'No calendar yet';
      $('next-sub').textContent = '';
      $('unread-count').textContent = '';
      ul.append(li('empty', 'Nothing to show.'));
      note.textContent = 'Connect Google in Lumi (Settings, then Connections) to see your day here.';
      return;
    }
    note.textContent = '';
    const ev = s.next_event;
    if (ev) {
      const start = ev.all_day ? new Date(`${ev.start.slice(0, 10)}T00:00:00`) : new Date(ev.start);
      $('next-title').textContent = ev.title;
      const when = ev.all_day ? start.toLocaleDateString([], { weekday: 'short', month: 'short', day: 'numeric' })
                              : clock(start);
      $('next-sub').textContent = [untilText(start, ev.all_day), when, ev.location].filter(Boolean).join('  ·  ');
    } else {
      $('next-title').textContent = 'Nothing scheduled';
      $('next-sub').textContent = 'Your calendar is clear.';
    }
    $('unread-count').textContent = String(s.unread_count || 0);     // the list is folded: say how many
    if (!s.unread.length) ul.append(li('empty', 'Inbox zero.'));
    for (const m of s.unread.slice(0, MAX_UNREAD_SHOWN)) {
      const item = document.createElement('li');
      item.append(span('from', m.from), span('subj', m.subject));
      ul.append(item);
    }
  }
  function span(cls, text) { const n = document.createElement('span'); n.className = cls; n.textContent = text; return n; }
  function li(cls, text) { const n = document.createElement('li'); n.className = cls; n.textContent = text; return n; }

  // ── Chat ───────────────────────────────────────────────────────
  let msgs = [];
  // "Load older messages" (modules/chat_archive.py): archived pages, kept apart from `msgs`
  // (which reloads on every chat_reset) and drawn above it. Their n is negative.
  let older = [], olderDone = false, olderBusy = false, olderChat = null;
  const liveFirstAid = () => { const m = msgs.find((x) => x.aid); return m ? m.aid : Infinity; };
  function shownOlder() {
    if (older.length && chats && olderChat !== chats.active) { older = []; olderDone = false; }
    const first = liveFirstAid();
    return older.filter((m) => m.aid < first);
  }
  function olderButton(firstAid) {
    const b = document.createElement('button');
    b.type = 'button'; b.className = 'load-older'; b.textContent = 'Load older messages';
    b.addEventListener('click', () => loadOlder(firstAid, b));
    return b;
  }
  async function loadOlder(before, btn) {
    if (olderBusy || olderDone || !before) return;
    olderBusy = true; btn.disabled = true; btn.textContent = 'Loading…';
    try {
      const res = await req('chat_history', { before_id: before, limit: 50 });
      if (!res.ok) throw new Error(res.error);
      if (!older.length) olderChat = chats ? chats.active : null;
      older = res.messages.concat(older);
      olderDone = !res.has_more;
      const el = $('msgs');
      const fromBottom = el.scrollHeight - el.scrollTop;
      drawMsgs(false);
      el.scrollTop = el.scrollHeight - fromBottom;          // the same message stays in view
    } catch (_) {
      btn.disabled = false; btn.textContent = 'Couldn’t load. Try again';
    } finally { olderBusy = false; }
  }
  const TAGS = /\[[A-Za-z_ ]{2,24}\]\s*/g;                 // [happy], [sighing]: Lumi's emotion tags
  const LONG = 420;

  // Stickers, as in the web chat (web/app.js keeps the same lists): yours come from the message,
  // Lumi's from her mood, always when she answers one of yours, else on about a third of replies.
  const STICKER_NAMES = new Set(['happy', 'laughing', 'smug', 'curious', 'thinking', 'annoyed', 'sleepy',
    'flustered', 'wave', 'lost', 'brb', 'yes-or-no',
    'neutral', 'love', 'sad', 'angry', 'surprised', 'confused', 'greeting', 'working', 'resting',
    'lux-happy', 'lux-laughing', 'lux-smug', 'lux-curious', 'lux-thinking', 'lux-annoyed',
    'lux-sleepy', 'lux-flustered', 'lux-angry', 'lux-surprised', 'lux-gaming', 'lux-brb',
    'lux-neutral', 'lux-love', 'lux-sad', 'lux-confused', 'lux-greeting', 'lux-yes-or-no',
    'lux-working', 'lux-resting']);
  function stickerOf(name, lux) {                        // the same mood in the speaker's set
    const plain = name.replace(/^lux-/, '');
    if (lux && plain === 'lost') return 'lux-confused';   // she has no "lost" picture
    if (lux) return STICKER_NAMES.has(`lux-${plain}`) ? `lux-${plain}` : name;
    return STICKER_NAMES.has(plain) ? plain : name;
  }
  const MOOD_STICKERS = {
    happy: 'happy', delighted: 'happy', excited: 'happy', grateful: 'happy',
    hopeful: 'happy', optimistic: 'happy',
    laughing: 'laughing', chuckling: 'laughing',
    confident: 'smug', proud: 'smug', sarcastic: 'smug', satisfied: 'smug',
    curious: 'curious', uncertain: 'curious',
    surprised: 'surprised', gasping: 'surprised',
    confused: 'confused',
    doubtful: 'thinking', determined: 'thinking',
    angry: 'angry', shouting: 'angry', screaming: 'angry',
    frustrated: 'annoyed', upset: 'annoyed', disdainful: 'annoyed',
    contemptuous: 'annoyed', disgusted: 'annoyed',
    sad: 'sad', depressed: 'sad', lonely: 'sad', disappointed: 'sad', regretful: 'sad', sobbing: 'sad', unhappy: 'sad',
    moved: 'love', sympathetic: 'love', compassionate: 'love', empathetic: 'love',
    calm: 'neutral', indifferent: 'neutral',
    bored: 'sleepy', yawning: 'sleepy', snoring: 'sleepy', relaxed: 'sleepy',
    embarrassed: 'flustered', nervous: 'flustered', ashamed: 'flustered',
  };
  const STICKER_LINE = /\s*\*sends an? [a-z -]+ (?:Lumi|Lux) sticker\*\s*$/i;   // the line a sticker adds for Lumi
  function stickerHash(str) {
    let h = 2166136261;
    for (let i = 0; i < str.length; i++) { h ^= str.charCodeAt(i); h = Math.imul(h, 16777619); }
    return h >>> 0;
  }
  const moodTags = (m) => [...m.content.matchAll(/\[([A-Za-z_ ]{2,24})\]/g)].map((x) => x[1].trim().toLowerCase());
  function stickerFor(m, tags) {
    if (m.role === 'user') return STICKER_NAMES.has(m.sticker) ? m.sticker : null;
    let pick = null;
    for (const t of tags) if (MOOD_STICKERS[t]) pick = MOOD_STICKERS[t];
    const i = msgs.indexOf(m);
    const prev = i > 0 ? msgs[i - 1] : null;
    const lux = m.speaker === 'shadow';
    if (prev && prev.role === 'user' && STICKER_NAMES.has(prev.sticker)) return stickerOf(pick || prev.sticker, lux);
    if (!pick) return null;
    return stickerHash(m.content) % 3 === 0 ? stickerOf(pick, lux) : null;
  }

  function shownText(m, sticker) {
    let t = m.content.replace(TAGS, '').trim();
    if (m.role === 'user' && sticker) t = t.replace(STICKER_LINE, '').trim();
    if (m.role === 'user' && t.length > LONG) t = t.slice(0, 260).trimEnd() + '…  (long message)';
    return t || (sticker ? '' : '…');
  }
  // A messenger row: Lumi on the left with her picture and name (her mood after it), you on the
  // right; a run from one sender shares one picture, name and tail (island.css, .m + .m).
  // Your own persona (modules/personas.py): her initial on her colour, as the web chat draws her.
  function personaFace(name, color) {
    const c = /^#[0-9a-f]{3,8}$/i.test(color || '') ? color : '#7c8aa5';
    const ch = (String(name || '?').trim()[0] || '?').toUpperCase().replace(/[&<>"']/g, '');
    const svg = `<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 40 40"><circle cx="20" cy="20" r="20" fill="${c}"/>`
      + `<text x="20" y="26" font-family="system-ui,sans-serif" font-size="18" font-weight="700" fill="#fff" text-anchor="middle">${ch || '?'}</text></svg>`;
    return 'data:image/svg+xml;charset=utf-8,' + encodeURIComponent(svg);
  }
  // Lumi's or Lux's picture; a seasonal look may have its own (seasonal_island.js).
  function sisterFace(img, isLux) {
    const usual = isLux ? 'lux.png' : 'lumi-avatar.png';
    if (window.IslandSeason) window.IslandSeason.face(img, isLux ? 'lux' : 'lumi', usual);
    else { img.src = usual; img.dataset.seasonWho = isLux ? 'lux' : 'lumi'; img.dataset.seasonUsual = usual; }   // it catches up when the look loads
  }
  function bubble(m) {
    const row = document.createElement('div');
    row.className = `m ${m.role}`;
    row.dataset.n = m.n;
    const tags = moodTags(m);
    const body = document.createElement('div');
    body.className = 'mb';
    if (m.role === 'assistant') {
      const own = m.speaker && m.speaker !== 'shadow' && m.speaker_name;
      const img = document.createElement('img');
      if (own) img.src = personaFace(m.speaker_name, m.speaker_color);
      else sisterFace(img, m.speaker === 'shadow');
      img.alt = ''; img.draggable = false;
      row.append(img);
      const name = document.createElement('div');
      name.className = 'nm';
      if (m.speaker === 'shadow') row.classList.add('from-shadow');
      if (own) {
        row.classList.add('from-persona');
        row.dataset.speaker = m.speaker;
        if (/^#[0-9a-f]{3,8}$/i.test(m.speaker_color || '')) row.style.setProperty('--pc', m.speaker_color);
      }
      name.textContent = own ? m.speaker_name : m.speaker === 'shadow' ? 'Lux' : 'Lumi';
      if (tags.length) name.append(span('md', tags[0]));
      body.append(name);
    }
    const sticker = stickerFor(m, tags);
    const text = shownText(m, sticker);
    if (text) {
      const b = document.createElement('div');
      b.className = 'bub';
      const tail = document.createElement('i');
      tail.className = 'tail'; tail.setAttribute('aria-hidden', 'true');
      b.append(tail, document.createTextNode(text));
      body.append(b);
    }
    if (sticker) {
      const st = document.createElement('img');
      st.className = 'stk'; st.src = `stickers/${sticker}.webp`; st.alt = `${sticker} sticker`; st.draggable = false;
      body.append(st);
    }
    row.append(body);
    return row;
  }
  const nearBottom = () => { const el = $('msgs'); return el.scrollHeight - el.scrollTop - el.clientHeight < 80; };
  function scrollMsgs(force) { const el = $('msgs'); if (force || nearBottom()) el.scrollTop = el.scrollHeight; }

  function drawMsgs(toBottom = true) {
    const el = $('msgs');
    el.replaceChildren();
    const old = shownOlder();
    const firstAid = old.length ? old[0].aid : (msgs.find((x) => x.aid) || {}).aid;
    if (firstAid && !olderDone) el.append(olderButton(firstAid));
    if (!msgs.length && !old.length) el.append(Object.assign(document.createElement('div'), { className: 'empty-chat', textContent: 'Say hi to Lumi.' }));
    for (const m of old) el.append(bubble(m));
    for (const m of msgs) el.append(bubble(m));
    updateTyping();
    if (toBottom) scrollMsgs(true);
  }
  // Lumi can be too busy to answer (at boot, say): keep asking while connected, or the tab stays
  // blank. A newer call takes over from an older one; a reconnect starts again by itself.
  const CHAT_RETRY_MS = 2000;
  let chatLoad = 0, chatRetry = null;
  async function loadChat() {
    const mine = ++chatLoad;
    clearTimeout(chatRetry);
    if (!$('msgs').childElementCount) $('msgs').append(el('div', 'empty-chat', 'Loading your messages\u2026'));
    let next;
    try {
      next = (await req('get_chat', { limit: 40 })).messages;
      if (!Array.isArray(next)) throw new Error('no messages');
    } catch (_) {
      if (mine !== chatLoad || !ready) return;
      chatRetry = setTimeout(loadChat, CHAT_RETRY_MS);
      return;
    }
    if (mine !== chatLoad) return;
    // Once older pages show, what slid off the front of the live list joins them.
    if (older.length) {
      const first = (next.find((x) => x.aid) || {}).aid || Infinity;
      const have = new Set(older.map((m) => m.aid));
      for (const m of msgs) if (m.aid && m.aid < first && !have.has(m.aid)) older.push({ ...m, n: m.aid - 1e12 });
    }
    msgs = next;
    drawMsgs();
    loadChats();
  }
  // Your chats and projects (modules/chats.py), the same list as the web app.
  let chats = null;
  const openChat = () => ((chats && chats.chats) || []).find((c) => c.active) || null;
  function toggleChatList(on) {
    $('chat-list').hidden = !on;
    $('chat-pick').setAttribute('aria-expanded', String(on));
    if (on) { drawChatList(); const cur = $('chat-list').querySelector('[aria-current]'); if (cur) cur.focus(); }
  }
  function chatRow(c) {
    const b = el('button', 'cl-row', c.title || 'New chat');
    b.type = 'button';
    if (c.active) b.setAttribute('aria-current', 'true');
    if (c.kind === 'group') b.append(el('small', '', c.members.map((m) => m.name).join(', ')));
    b.addEventListener('click', () => { toggleChatList(false); if (!c.active) changeChat('chat_open', { chat: c.id }); });
    return b;
  }
  function drawChatList() {
    const box = $('chat-list'), all = (chats && chats.chats) || [];
    box.replaceChildren();
    const section = (title, list) => { if (list.length) box.append(el('h4', '', title), ...list.map(chatRow)); };
    section('Pinned', all.filter((c) => c.pinned && !c.project_id));
    section('Chats', all.filter((c) => !c.pinned && !c.project_id));
    for (const p of (chats && chats.projects) || []) section(p.name, all.filter((c) => c.project_id === p.id));
    if (!all.length) box.append(el('p', 'cl-none', conn === 'online' ? 'No chats yet.' : 'Lumi is offline.'));
  }
  function drawChats() {
    const c = openChat(), group = !!c && c.kind === 'group';
    $('chat-title').textContent = c ? c.title || 'New chat' : 'Chat';
    $('duo-seg').hidden = group;
    $('input').placeholder = group ? `Message ${c.members.map((m) => m.name).join(', ')}` : 'Message Lumi';
    if (!$('chat-list').hidden) drawChatList();
  }
  async function loadChats() {
    try { chats = await req('chats'); } catch (_) { return; }
    drawChats();
  }
  async function changeChat(type, data) {
    try {
      const res = await req(type, data);
      if (!res.ok) throw new Error(res.message);
      chats = res; drawChats();                // the messages themselves reload on chat_reset
      older = []; olderDone = false;
      focusComposer();
    } catch (e) { notice(e.message === 'offline' ? 'Lumi is offline.' : e.message, 'error'); }
  }
  $('chat-pick').addEventListener('click', () => toggleChatList($('chat-list').hidden));
  $('chat-new').addEventListener('click', () => { toggleChatList(false); changeChat('chat_new'); });

  // A reply streaming in: its bubble grows sentence by sentence (or appears, if its first
  // sentence was too short to show).
  function editMessage(m) {
    if (!m) return;
    const i = msgs.findIndex((x) => x.n === m.n);
    if (i < 0) return addMessage(m);
    const stick = nearBottom();
    msgs[i] = m;
    const old = $('msgs').querySelector(`.m[data-n="${m.n}"]`);
    if (old) old.replaceWith(bubble(m)); else drawMsgs(false);
    if (stick) scrollMsgs(true);
  }
  function addMessage(m) {
    if (!m || msgs.some((x) => x.n === m.n)) return;
    const stick = nearBottom();
    msgs.push(m);
    msgs.sort((a, b) => a.n - b.n);
    const el = $('msgs');
    const empty = el.querySelector('.empty-chat');
    if (empty) empty.remove();
    const typing = el.querySelector('.typing');
    const node = bubble(m);
    node.classList.add('pop');                  // only live messages pop in
    el.insertBefore(node, typing);
    if (stick) scrollMsgs(true);
    updateTyping();
  }
  function updateTyping() {
    const el = $('msgs');
    const has = el.querySelector('.typing');
    const want = (lumiState === 'thinking' || lumiState === 'tool_use') && conn === 'online';
    const isLux = thinker ? thinker === 'shadow' : document.documentElement.classList.contains('shadow');
    const setFace = (im) => {
      if (!thinkerFace) { sisterFace(im, isLux); return; }
      delete im.dataset.seasonWho; im.classList.remove('is-season');
      const face = personaFace(thinkerFace.name, thinkerFace.color);
      if (im.getAttribute('src') !== face) im.src = face;
    };
    if (want && has) { const im = has.querySelector('img'); if (im) setFace(im); }
    if (want && !has) {
      const row = document.createElement('div');
      row.className = 'm assistant typing pop';
      const img = document.createElement('img'); img.alt = '';
      setFace(img);
      const body = document.createElement('div'); body.className = 'mb';
      const b = document.createElement('div'); b.className = 'bub';
      b.append(document.createElement('i'), document.createElement('i'), document.createElement('i'));
      body.append(b);
      row.append(img, body);
      el.append(row);
      scrollMsgs(false);
    } else if (!want && has) has.remove();
  }
  function focusComposer() { setTimeout(() => { if (app === 'chat' && state === 'open') $('input').focus(); }, MORPH_MS); }

  const input = $('input');
  const sendBtn = $('send');
  function autoGrow() { input.style.height = 'auto'; input.style.height = Math.min(input.scrollHeight, 96) + 'px'; }
  let typingSentAt = 0;
  input.addEventListener('input', () => {
    autoGrow(); sendBtn.disabled = !input.value.trim();
    // Duo: typing holds Lumi and Lux's next line (one ping every 2 s at most).
    if (input.value.trim() && ws && ready && Date.now() - typingSentAt > 2000) {
      typingSentAt = Date.now();
      ws.send(JSON.stringify({ type: 'chat_typing' }));
    }
  });
  input.addEventListener('keydown', (e) => {
    if (e.key === 'Enter' && !e.shiftKey && !e.isComposing) { e.preventDefault(); $('composer').requestSubmit(); }
  });
  $('composer').addEventListener('submit', async (e) => {
    e.preventDefault();
    const text = input.value.trim();
    if (!text) return;
    sendBtn.disabled = true;
    try {
      const res = await req('chat_send', { text });
      if (!res.ok) throw new Error(res.error || 'Not sent');
      input.value = ''; autoGrow();
    } catch (err) {
      const old = input.placeholder;
      input.placeholder = err.message === 'offline' ? 'Lumi is offline.' : err.message;
      setTimeout(() => { input.placeholder = old; }, 2500);
    }
    sendBtn.disabled = !input.value.trim();
    input.focus();
  });
  sendBtn.disabled = true;

  // ── Daily brief (modules/daily_brief.py) ───────────────────────
  // One card on Home: the latest brief (morning, evening, welcome back or "now"). Items open
  // what they're about: a task in the Tasks tab, a note as a question in the chat, an event's
  // Join link or the calendar. "Got it" folds it to its title line.
  let brief = null, briefSettings = null;
  const briefAgo = (t) => new Date(t * 1000).toLocaleTimeString([], timeOpts());
  function briefShow(b, fresh) {
    brief = b || null;
    const card = $('brief-card');
    $('brief-title').textContent = b ? `${b.icon || '✦'} ${b.title} · ${briefAgo(b.time)}` : 'Brief';
    $('brief-intro').textContent = b ? b.intro : 'No brief yet today. Ask for one, or set when they come.';
    const body = $('brief-body');
    body.replaceChildren();
    for (const s of (b && b.sections) || []) {
      const sec = document.createElement('div');
      sec.className = 'brief-sec';
      const h = document.createElement('h4'); h.textContent = s.label;
      const ul = document.createElement('ul');
      for (const it of s.items || []) {
        const li = document.createElement('li');
        const el = document.createElement(it.action ? 'button' : 'div');
        if (it.action) { el.type = 'button'; el.addEventListener('click', () => briefAct(it.action)); }
        el.className = `brief-item ${it.kind || ''}`;
        el.textContent = it.text;
        if (it.sub) { const sm = document.createElement('small'); sm.textContent = it.sub; el.append(sm); }
        li.append(el); ul.append(li);
      }
      sec.append(h, ul); body.append(sec);
    }
    const read = !!(b && b.dismissed);
    card.classList.toggle('read', read);
    card.classList.toggle('fresh', !!fresh);
    card.classList.toggle('none', !b);                   // nothing to read: only its times form can show it
    $('brief-dismiss').hidden = !b || read;
    $('brief-now').textContent = read ? 'Show it again' : 'Brief me now';
  }
  async function briefLoad() {
    try {
      const res = await req('brief_latest');
      briefSettings = res.settings || null;
      briefShow(res.brief, false);
    } catch (_) { /* offline */ }
  }
  async function briefAct(a) {
    if (a.type === 'task') { dtPick = Number(a.id) || null; dtSeq = -1; openApp('tasks'); }
    else if (a.type === 'app') openApp(a.app);
    else if (a.type === 'open' && /^https:\/\//.test(a.url || '')) openLink(a.url);
    else if (a.type === 'ask' && a.text) {
      try {
        const res = await req('chat_send', { text: a.text });
        if (!res.ok) throw new Error(res.error || 'Not sent');
        openApp('chat');
      } catch (e) { notice(e.message === 'offline' ? 'Lumi is offline.' : e.message, 'error'); }
    }
  }
  $('brief-now').addEventListener('click', async () => {
    if (brief && brief.dismissed) { brief.dismissed = false; return briefShow(brief, false); }
    const btn = $('brief-now');
    btn.disabled = true; btn.textContent = 'Putting it together…';
    try { briefShow((await req('brief_now', {}, 90000)).brief, true); }
    catch (e) { notice(e.message === 'offline' ? 'Lumi is offline.' : 'No brief right now.', 'error'); briefShow(brief, false); }
    btn.disabled = false;
  });
  $('brief-dismiss').addEventListener('click', () => {
    if (!brief) return;
    brief.dismissed = true;
    briefShow(brief, false);
    req('brief_dismiss', { brief: brief.id }).catch(() => {});
  });
  $('brief-gear').addEventListener('click', () => {
    const f = $('brief-set'), open = f.hidden;
    f.hidden = !open;
    $('brief-gear').setAttribute('aria-expanded', String(open));
    if (open && briefSettings) {
      $('bs-morning').value = briefSettings.morning === 'off' ? '' : briefSettings.morning;
      $('bs-evening').value = briefSettings.evening === 'off' ? '' : briefSettings.evening;
      $('bs-idle').value = briefSettings.idle_return_min || 0;
    }
  });
  $('brief-set').addEventListener('submit', async (e) => {
    e.preventDefault();
    const settings = { morning: $('bs-morning').value || 'off', evening: $('bs-evening').value || 'off',
                       idle_return_min: $('bs-idle').value || 'off' };
    try {
      const res = await req('brief_settings', { settings });
      if (!res.ok) throw new Error(res.error);
      briefSettings = res.settings;
      $('brief-set').hidden = true; $('brief-gear').setAttribute('aria-expanded', 'false');
      notice(res.text, 'ok');
    } catch (err) { notice(err.message === 'offline' ? 'Lumi is offline.' : err.message, 'error'); }
  });

  // ── Calendar ───────────────────────────────────────────────────
  const cal = { view: 'month', cursor: new Date(), seq: 0, cache: new Map(), events: [], error: null };
  const startOfDay = (d) => new Date(d.getFullYear(), d.getMonth(), d.getDate());
  const addDays = (d, n) => new Date(d.getFullYear(), d.getMonth(), d.getDate() + n);
  const ymd = (d) => `${d.getFullYear()}-${pad(d.getMonth() + 1)}-${pad(d.getDate())}`;
  const clock = (d) => d.toLocaleTimeString([], timeOpts());
  const sameDay = (a, b) => ymd(a) === ymd(b);
  const MONTHS = Array.from({ length: 12 }, (_, i) => new Date(2000, i, 1).toLocaleDateString([], { month: 'long' }));
  const WEEKDAYS = Array.from({ length: 7 }, (_, i) => new Date(2023, 0, 1 + i).toLocaleDateString([], { weekday: 'short' }));   // Sunday first

  function calRange() {
    const c = cal.cursor, today = startOfDay(new Date());
    switch (cal.view) {
      case 'list': return [today, addDays(today, 14)];
      case 'day': { const s = startOfDay(c); return [s, addDays(s, 1)]; }
      case 'month': { const first = new Date(c.getFullYear(), c.getMonth(), 1); const s = addDays(first, -first.getDay()); return [s, addDays(s, 42)]; }
      default: return [new Date(c.getFullYear(), 0, 1), new Date(c.getFullYear() + 1, 0, 1)];
    }
  }
  function evBounds(ev) {
    if (ev.all_day) return [new Date(`${ev.start.slice(0, 10)}T00:00:00`), new Date(`${(ev.end || ev.start).slice(0, 10)}T00:00:00`)];
    const s = new Date(ev.start);
    return [s, new Date(ev.end || ev.start)];
  }
  function indexByDay(events) {
    const map = new Map();
    for (const ev of events) {
      const [s, e] = evBounds(ev);
      let d = startOfDay(s);
      const last = e > s ? new Date(e.getTime() - 1) : s;       // an end exactly at midnight belongs to the day before
      for (let n = 0; d <= last && n < 400; n++, d = addDays(d, 1)) {
        const k = ymd(d);
        if (!map.has(k)) map.set(k, []);
        map.get(k).push(ev);
      }
    }
    for (const list of map.values()) list.sort((a, b) => (b.all_day - a.all_day) || evBounds(a)[0] - evBounds(b)[0]);
    return map;
  }

  async function loadCalendar(force = false) {
    const [s, e] = calRange();
    const key = `${ymd(s)}:${ymd(e)}`;
    const cached = cal.cache.get(key);
    if (cached && !force && Date.now() - cached.t < 60000) { cal.events = cached.events; cal.error = null; return drawCal(); }
    const mine = ++cal.seq;
    if (cached) { cal.events = cached.events; cal.error = null; } else { cal.events = []; cal.error = { loading: true }; }
    drawCal();
    try {
      const res = await req('get_calendar', { start: ymd(s), end: ymd(e), refresh: force }, 15000);
      if (mine !== cal.seq) return;
      if (res.error) { cal.error = res; cal.events = []; }
      else {
        cal.error = null; cal.events = res.events;
        cal.cache.set(key, { t: Date.now(), events: res.events });
        while (cal.cache.size > 10) cal.cache.delete(cal.cache.keys().next().value);
      }
    } catch (err) {
      if (mine !== cal.seq) return;
      cal.error = { error: err.message === 'offline' ? 'Lumi is offline.' : 'Lumi didn’t answer.', code: 'offline' };
    }
    drawCal();
  }

  function calTitle() {
    const c = cal.cursor;
    if (cal.view === 'list') return 'Next 14 days';
    if (cal.view === 'day') return c.toLocaleDateString([], { weekday: 'short', month: 'short', day: 'numeric' });
    if (cal.view === 'month') return `${MONTHS[c.getMonth()]} ${c.getFullYear()}`;
    return String(c.getFullYear());
  }
  function calStep(dir) {
    const c = cal.cursor;
    if (cal.view === 'day') cal.cursor = addDays(c, dir);
    else if (cal.view === 'month') cal.cursor = new Date(c.getFullYear(), c.getMonth() + dir, 1);
    else if (cal.view === 'year') cal.cursor = new Date(c.getFullYear() + dir, c.getMonth(), 1);
    loadCalendar();
  }
  function calGo(view, date) { cal.view = view; if (date) cal.cursor = date; loadCalendar(); }

  function drawCal() {
    $('cal-title').textContent = calTitle();
    document.querySelectorAll('#cal-views button').forEach((b) => b.setAttribute('aria-selected', String(b.dataset.view === cal.view)));
    $('cal-prev').disabled = $('cal-next').disabled = cal.view === 'list';
    const body = $('cal-body');
    const scroll = body.scrollTop;
    const err = cal.error;
    if (err && err.loading) return body.replaceChildren(msg('Loading…'));
    if (err) return body.replaceChildren(errBox(err));
    body.replaceChildren(...(({ list: drawList, day: drawDay, month: drawMonth, year: drawYear })[cal.view])());
    if (cal.view === 'day') body.scrollTop = dayScrollTarget();
    else body.scrollTop = scroll;
  }
  function msg(text, hint) {
    const d = document.createElement('div'); d.className = 'cal-msg'; d.textContent = text;
    if (hint) d.append(Object.assign(document.createElement('span'), { className: 'hint', textContent: hint }));
    return d;
  }
  function errBox(err) {
    const d = msg(err.error, err.code === 'not_connected' ? 'In Lumi: Settings, then Connections, then Connect Google.' : '');
    if (err.code !== 'not_connected') {
      const b = Object.assign(document.createElement('button'), { type: 'button', textContent: 'Try again' });
      b.addEventListener('click', () => loadCalendar(true));
      d.append(document.createElement('br'), b);
    }
    return d;
  }
  const el = (tag, cls, text) => { const n = document.createElement(tag); if (cls) n.className = cls; if (text != null) n.textContent = text; return n; };

  // List
  function drawList() {
    const byDay = indexByDay(cal.events);
    const days = [...byDay.keys()].sort();
    if (!days.length) return [msg('Nothing on the calendar for the next 14 days.')];
    const out = [];
    const today = startOfDay(new Date());
    for (const k of days) {
      const d = new Date(`${k}T00:00:00`);
      if (d < today) continue;
      const sec = el('section', 'lday');
      const diff = Math.round((d - today) / 86400000);
      const label = d.toLocaleDateString([], { weekday: 'long', month: 'short', day: 'numeric' });
      sec.append(el('h4', '', diff === 0 ? `Today · ${label}` : diff === 1 ? `Tomorrow · ${label}` : label));
      for (const ev of byDay.get(k)) {
        const [s, e] = evBounds(ev);
        const row = el('div', 'lev' + (ev.all_day ? ' all' : ''));
        row.append(el('time', '', ev.all_day ? 'All day' : `${clock(s)} – ${clock(e)}`));
        const main = el('div');
        main.append(el('div', 't', ev.title));
        if (ev.location) main.append(el('div', 'loc', ev.location));
        row.append(main);
        sec.append(row);
      }
      out.push(sec);
    }
    return out.length ? out : [msg('Nothing on the calendar for the next 14 days.')];
  }

  // Day
  function dayEvents() { return indexByDay(cal.events).get(ymd(cal.cursor)) || []; }
  function dayScrollTarget() {
    const timed = dayEvents().filter((e) => !e.all_day);
    const hour = sameDay(cal.cursor, new Date()) ? new Date().getHours() - 1
      : timed.length ? evBounds(timed[0])[0].getHours() - 1 : 8;
    return Math.max(0, hour) * HOUR_PX;
  }
  function drawDay() {
    const events = dayEvents();
    const wrap = el('div', 'dayview');
    const allDay = events.filter((e) => e.all_day);
    if (allDay.length) {
      const strip = el('div', 'allday');
      for (const ev of allDay) strip.append(el('span', 'chip', ev.title));
      wrap.append(strip);
    }
    const grid = el('div', 'grid');
    for (let h = 0; h < 24; h++) {
      const row = el('div', 'hour');
      row.append(el('span', '', is12() ? new Date(2000, 0, 1, h).toLocaleTimeString([], { hour: 'numeric', hour12: true }) : `${pad(h)}:00`));
      grid.append(row);
    }
    const dayStart = startOfDay(cal.cursor), dayEnd = addDays(dayStart, 1);
    const items = events.filter((e) => !e.all_day).map((ev) => {
      const [s, e] = evBounds(ev);
      return { ev, s: new Date(Math.max(s, dayStart)), e: new Date(Math.min(Math.max(e, new Date(s.getTime() + 20 * 60000)), dayEnd)) };
    }).sort((a, b) => a.s - b.s);
    // side-by-side columns for overlapping events
    let cluster = [], clusterEnd = 0;
    const flush = () => {
      const cols = [];
      for (const it of cluster) {
        let c = cols.findIndex((end) => end <= it.s);
        if (c < 0) { c = cols.length; cols.push(0); }
        cols[c] = it.e; it.col = c;
      }
      for (const it of cluster) it.cols = cols.length;
      cluster = []; clusterEnd = 0;
    };
    for (const it of items) { if (cluster.length && it.s >= clusterEnd) flush(); cluster.push(it); clusterEnd = Math.max(clusterEnd, it.e); }
    flush();
    for (const it of items) {
      const top = ((it.s - dayStart) / 3600000) * HOUR_PX;
      const box = el('div', 'ev');
      box.style.top = `${top}px`;
      box.style.height = `${Math.max(22, ((it.e - it.s) / 3600000) * HOUR_PX - 2)}px`;
      box.style.left = `calc(${(it.col / it.cols) * 100}% + 2px)`;
      box.style.width = `calc(${100 / it.cols}% - 4px)`;
      box.append(el('b', '', it.ev.title), el('small', '', `${clock(it.s)} – ${clock(it.e)}${it.ev.location ? ' · ' + it.ev.location : ''}`));
      grid.append(box);
    }
    if (sameDay(dayStart, new Date())) {
      const now = new Date();
      const line = el('div', 'nowline');
      line.style.top = `${((now - dayStart) / 3600000) * HOUR_PX}px`;
      grid.append(line);
    }
    wrap.append(grid);
    if (!events.length) wrap.prepend(msg('Nothing planned.'));
    return [wrap];
  }

  // Month
  function drawMonth() {
    const byDay = indexByDay(cal.events);
    const [start] = calRange();
    const out = [];
    const head = el('div', 'mhead');
    for (const w of WEEKDAYS) head.append(el('div', '', w.slice(0, 3)));
    const grid = el('div', 'mgrid');
    const today = new Date();
    for (let i = 0; i < 42; i++) {
      const d = addDays(start, i);
      const cell = el('button', 'mcell' + (d.getMonth() !== cal.cursor.getMonth() ? ' other' : '') + (sameDay(d, today) ? ' today' : ''));
      cell.type = 'button';
      cell.setAttribute('aria-label', d.toLocaleDateString([], { weekday: 'long', month: 'long', day: 'numeric' }));
      cell.append(el('span', 'mnum', String(d.getDate())));
      const list = byDay.get(ymd(d)) || [];
      const shown = list.length > 2 ? 1 : list.length;           // keep every cell the same height
      for (const ev of list.slice(0, shown)) cell.append(el('span', 'mev' + (ev.all_day ? ' all' : ''), ev.title));
      if (list.length > shown) cell.append(el('span', 'more-ev', `+${list.length - shown} more`));
      cell.addEventListener('click', () => calGo('day', d));
      grid.append(cell);
    }
    out.push(head, grid);
    return out;
  }

  // Year
  function drawYear() {
    const byDay = indexByDay(cal.events);
    const y = cal.cursor.getFullYear();
    const grid = el('div', 'ygrid');
    const today = new Date();
    for (let m = 0; m < 12; m++) {
      const box = el('div', 'ym');
      const title = el('h5', '', MONTHS[m].slice(0, 3));
      title.addEventListener('click', () => calGo('month', new Date(y, m, 1)));
      box.append(title);
      const days = el('div', 'yd');
      const first = new Date(y, m, 1);
      for (let i = 0; i < first.getDay(); i++) days.append(el('i'));
      const count = new Date(y, m + 1, 0).getDate();
      for (let d = 1; d <= count; d++) {
        const date = new Date(y, m, d);
        const n = (byDay.get(ymd(date)) || []).length;
        const b = el('button', (n ? `e${Math.min(n, 3)}` : '') + (sameDay(date, today) ? ' today' : ''), String(d));
        b.type = 'button';
        b.title = n ? `${date.toLocaleDateString([], { month: 'short', day: 'numeric' })}: ${n} event${n > 1 ? 's' : ''}` : date.toLocaleDateString([], { month: 'short', day: 'numeric' });
        b.addEventListener('click', () => calGo('day', date));
        days.append(b);
      }
      box.append(days);
      grid.append(box);
    }
    return [grid];
  }

  $('cal-prev').addEventListener('click', () => calStep(-1));
  $('cal-next').addEventListener('click', () => calStep(1));
  $('cal-today').addEventListener('click', () => { cal.cursor = new Date(); loadCalendar(); });
  document.querySelectorAll('#cal-views button').forEach((b) => b.addEventListener('click', () => calGo(b.dataset.view)));

  // ── Approvals ──────────────────────────────────────────────────
  function renderApproval() {
    const cur = queue[0];
    if (!cur) {
      island.classList.remove('danger');
      renderPipeline();
      if (state !== 'approval') return;                      // answered on a Pipeline card: stay where we are
      return goState('approval_answered', { previous: beforeApproval },
        beforeApproval === 'open' ? 'open' : hovering ? 'peek' : 'hidden');
    }
    const danger = DANGER.test(cur.tool);
    island.classList.toggle('danger', danger);
    const ask = ASK_TEXT[cur.tool];
    const verb = ask ? ask[0] : 'Lumi wants to run';
    $('eyebrow').textContent = danger ? `${verb} · check carefully` : verb;
    $('tool').textContent = ask ? ask[1] : (cur.tool || 'unknown tool');
    const pv = cur.preview || '(no details)';
    $('preview').textContent = pv.trimStart().startsWith('{') ? pv.replace(/\\n/g, '\n') : pv;
    $('preview').scrollTop = 0;
    $('always').hidden = !cur.can_always;           // never offered for commands, writes, mail, money
    $('ask-more').hidden = queue.length < 2;
    $('ask-more').textContent = `+${queue.length - 1}`;
    renderPipeline();
    if (state === 'open' && app === 'pipeline' && office && office.shows(cur)) return;      // answered on the agent's card instead
    if (state !== 'approval') beforeApproval = state;
    goState('approval_arrive', null, 'approval');
  }
  function respond(decision, id) {
    const i = id ? queue.findIndex((r) => r.id === id) : 0;
    const cur = i >= 0 ? queue.splice(i, 1)[0] : null;
    if (cur && ws && ready) ws.send(JSON.stringify({ type: 'approval_response', id: cur.id, decision }));
    renderApproval();
  }

  // ── Agent Activity Feed strip (Pipeline tab, collapsible) ──────
  const REASON = { task_complete: 'Done', turn_complete: 'Done', task_failed: 'Failed', model_stalled: 'Stalled',
                   stagnant: 'Stuck', safety_cap: 'Step cap', time_budget: 'Out of time', error: 'Error' };
  function setActivity(snap) {
    if (!snap || !snap.type) return;
    const sum = $('act-sum'), list = $('act-list');
    const cur = snap.current, res = snap.result;
    sum.className = '';
    if (cur) {
      sum.textContent = `Step ${cur.step || 0} · ${cur.tool ? `running ${cur.tool}` : (cur.task || 'choosing a task')}`;
    } else if (res && Date.now() / 1000 - res.time < 600) {
      sum.textContent = `${REASON[res.reason] || res.reason}: ${res.text}`;
      sum.className = res.ok ? 'ok' : 'bad';
    } else {
      sum.textContent = snap.next_event ? snap.next_event.text : 'Agent idle';
    }
    list.textContent = '';
    const row = (title, right) => {
      const li = document.createElement('li');
      const b = document.createElement('b'); b.textContent = title;
      const r = document.createElement('span'); r.textContent = right || '';
      li.append(b, r); list.append(li);
    };
    if (snap.next_event && (cur || res)) row(snap.next_event.text, '');
    for (const n of (snap.notices || []).slice(0, 5)) {
      row(n.title, typeof n.progress === 'number' ? `${Math.round(n.progress)}%` : n.kind);
    }
    for (const s of (snap.sessions || []).slice(0, 5)) {
      row((s.goal || s.session_id || '').slice(0, 40), REASON[s.termination_reason] || s.termination_reason);
    }
  }

  // ── Assistants tab: Claude (Claude Code or chat, modules/claude_chat.py), Codex (modules/codex_chat.py), and whatever comes next ──
  // Another one is a line here and one in modules/island_bridge.py (cli_chat); only Claude has the Code/Chat, Edit and model controls.
  const ASSISTANTS = {
    claude: { name: 'Claude', about: 'Claude Code or chat, on your Claude plan', commands: '/model, /new, /usage' },
    codex: { name: 'Codex', about: 'on your ChatGPT plan, read only', commands: '/model, /effort, /new, /usage' },
  };
  for (const [id, a] of Object.entries(ASSISTANTS)) {
    const b = el('button', '', a.name);
    b.type = 'button';
    b.id = `cl-t-${id}`;
    b.title = `${a.name}: ${a.about}`;
    b.addEventListener('click', () => claudeSwitch(id));
    $('cl-target').append(b);
  }
  document.querySelector('.tab[data-app="claude"]').title = `Assistants: ${Object.values(ASSISTANTS).map((a) => a.name).join(', ')}`;
  let claudeBusy = false;
  let claudeTarget = 'claude';          // an id from ASSISTANTS: the same tab, a different backend
  function claudeTargetUI(t) {
    claudeTarget = ASSISTANTS[t] ? t : 'claude';
    const other = claudeTarget !== 'claude', { name, commands } = ASSISTANTS[claudeTarget];
    for (const k of Object.keys(ASSISTANTS)) {
      const btn = $('cl-t-' + k);
      btn.classList.toggle('on', k === claudeTarget);
      btn.setAttribute('aria-pressed', String(k === claudeTarget));
    }
    $('cl-mode').hidden = other;
    $('cl-model').hidden = other;
    $('cl-web').hidden = other;
    $('cl-edit').hidden = other || claudeBackendNow === 'chat';
    $('cl-input').placeholder = `Ask ${name}…`;
    $('cl-input').setAttribute('aria-label', `Ask ${name}`);
    const empty = $('cl-msgs').querySelector('.empty-chat');
    if (empty) empty.textContent = `Ask ${name} anything. ${commands}`;
  }
  let claudeBackendNow = 'code';
  function claudeMsg(who, text) {
    const box = $('cl-msgs');
    const empty = box.querySelector('.empty-chat');
    if (empty) empty.remove();
    const row = document.createElement('div');
    row.className = `m ${who}`;
    const b = document.createElement('div'); b.className = 'bub'; b.textContent = text;
    row.append(b); box.append(row);
    box.scrollTop = box.scrollHeight;
    return row;
  }
  let claudeEdit = true;
  function claudeEditState(edit, b) {
    claudeEdit = edit !== false;
    const btn = $('cl-edit');
    btn.classList.toggle('on', claudeEdit);
    btn.setAttribute('aria-pressed', String(claudeEdit));
    btn.hidden = claudeTarget !== 'claude' || b === 'chat';
  }
  function claudeBackend(b) {
    const cur = b === 'chat' ? 'chat' : 'code';
    claudeBackendNow = cur;
    for (const id of ['code', 'chat']) {
      const btn = $('cl-' + id);
      btn.classList.toggle('on', id === cur);
      btn.setAttribute('aria-pressed', String(id === cur));
    }
  }
  function claudeSessions(list, active) {
    const sel = $('cl-sess');
    sel.textContent = '';
    for (const x of list || []) {
      const o = document.createElement('option');
      o.value = x.id;
      o.textContent = `${x.title}${x.backend ? ` · ${x.backend}` : ''}${x.turns ? ` · ${x.turns}` : ''}`;
      sel.append(o);
    }
    if (!sel.options.length) { const o = document.createElement('option'); o.value = ''; o.textContent = 'No sessions yet'; sel.append(o); }
    if (active) sel.value = active;
  }
  function claudeHistory(items) {
    $('cl-msgs').textContent = '';
    for (const m of items || []) claudeMsg(m.role === 'me' ? 'user' : 'assistant', m.text);
  }
  let claudeLoaded = false;
  function claudeStatus() {
    if (claudeLoaded) return;
    claudeLoaded = true;
    claudeSay('/history');                     // the saved chat of the active session, plus the status
  }
  function claudeSwitch(t) {
    if (claudeBusy || t === claudeTarget) return;
    claudeTargetUI(t);
    $('cl-msgs').textContent = '';
    claudeSay('/history');                     // that backend's own saved chat and sessions
  }
  async function claudeSay(text) {
    if (!text || claudeBusy) return;
    claudeBusy = true;
    if (!text.startsWith('/')) claudeMsg('user', text);
    const who = ASSISTANTS[claudeTarget].name;
    const wait = claudeMsg('sys', `${who} is thinking…`);
    try {
      const r = await req('claude_chat', { text, target: claudeTarget }, 330000);       // Claude Code or Codex may take minutes
      wait.remove();
      if (Array.isArray(r.history)) claudeHistory(r.history);
      if (r.ok && r.text) claudeMsg(r.command ? 'sys' : 'assistant', r.text + (r.command || !r.tokens ? '' : `\n— ${r.model}, ${r.tokens} tokens`));
      else if (!r.ok) claudeMsg('sys', r.error || `${who} failed.`);
      if (r.pinned && claudeTarget === 'claude') $('cl-model').value = r.pinned;
      if (r.backend && claudeTarget === 'claude') { claudeBackend(r.backend); claudeEditState(r.edit, r.backend); }
      if (r.sessions) claudeSessions(r.sessions, r.active);
    } catch (e) { wait.remove(); claudeMsg('sys', e.message === 'offline' ? 'Not connected to Lumi.' : `Error: ${e.message}`); }
    claudeBusy = false;
  }
  // ── Tasks (Lumi Duet, modules/duet_agent.py) ────────────────────
  // While this tab is open: the task list every 1.5 s and her browser about 3 frames a second
  // (pulled, so nothing streams when the tab is closed). Take over: she pauses, the read-only
  // guard lifts, and clicks and the wheel on the picture go to her browser until you hand it back.
  let dtSnap = null, dtPick = null, dtStateTimer = null, dtFrameTimer = null, dtSeq = -1, dtOpen = false;
  const DT_WORD = { queued: 'queued', running: 'working', paused: 'paused', done: 'done', failed: 'stopped', cancelled: 'cancelled' };
  const dtTime = (t) => (t ? new Date(t * 1000).toLocaleTimeString([], { hour: '2-digit', minute: '2-digit' }) : '');
  function dtMine() { return !!(dtSnap && dtSnap.selected && dtSnap.takeover === dtSnap.selected.id); }
  function tasksOpen() {
    if (dtOpen) return;
    dtOpen = true;
    tasksRefresh();
    dtStateTimer = setInterval(tasksRefresh, 1500);
    dtFrameLoop();
  }
  function tasksClose() {
    dtOpen = false;
    clearInterval(dtStateTimer); clearTimeout(dtFrameTimer);
    dtStateTimer = dtFrameTimer = null;
  }
  async function tasksRefresh() {
    try {
      dtSnap = await req('duet_state', dtPick ? { task: dtPick } : {});
      tasksRender();
    } catch (e) { $('dt-status').textContent = e.message === 'offline' ? 'Not connected to Lumi.' : `Error: ${e.message}`; }
  }
  function tasksRender() {
    const s = dtSnap;
    if (!s || !s.enabled) { $('dt-status').textContent = 'Background tasks are off (LUMI_DUET=0).'; return; }
    const sel = $('dt-sel');
    const t = s.selected;
    const opts = s.tasks.map((x) => `${x.id}|${x.status}|${x.goal}`).join('\n');
    if (sel.dataset.k !== opts) {
      sel.dataset.k = opts;
      sel.textContent = '';
      if (!s.tasks.length) sel.append(new Option('No tasks yet', ''));
      for (const x of s.tasks) {
        const goal = String(x.goal || '').replace(/\s+/g, ' ').trim();       // a pasted brief is one short line here
        const o = new Option(`${goal.length > 44 ? `${goal.slice(0, 43).trimEnd()}…` : goal} (${DT_WORD[x.status] || x.status})`, String(x.id));
        o.title = goal.slice(0, 400);
        sel.append(o);
      }
    }
    if (t) sel.value = String(t.id);
    const mine = dtMine();
    const live = t && ['queued', 'running', 'paused'].includes(t.status);
    const paused = t && (t.status === 'paused' || (s.paused || []).includes(t.id));
    $('dt-pause').hidden = !live || mine;
    $('dt-pause').textContent = paused ? 'Resume' : 'Pause';
    $('dt-take').hidden = !(t && t.status === 'running' && s.current === t.id);
    $('dt-take').textContent = mine ? 'Hand back' : 'Take over';
    $('dt-take').classList.toggle('on', mine);
    $('dt-cancel').hidden = !live;
    const bits = t ? [DT_WORD[t.status] || t.status] : [];
    if (t && t.started) bits.push(`started ${dtTime(t.started)}`);
    if (t && t.finished) bits.push(`finished ${dtTime(t.finished)}`);
    if (mine) bits.push('you have the browser');
    $('dt-status').textContent = t ? bits.join(' · ') : 'Give Lumi a task below; she works on it in the background.';
    const b = s.browser;
    $('dt-live').classList.toggle('mine', mine);
    $('dt-live').hidden = !(t && (t.status === 'running' || mine));   // a finished task: room for the result
    $('dt-lock').className = 'dt-lock' + (mine ? ' mine' : '');
    $('dt-lock').textContent = mine ? 'Yours: click and scroll in the picture'
      : (b && b.guard ? 'Read-only: no forms can be sent' : (b && (b.busy || b.title)) || '');
    const result = t && (t.result || (t.error ? `Stopped: ${t.error.replace(/_/g, ' ')}` : ''));
    $('dt-result').hidden = !result;
    $('dt-result').textContent = result || '';
    const list = $('dt-steps');
    list.textContent = '';
    for (const st of (t ? t.steps : []).slice(-8).reverse()) {
      const li = document.createElement('li');
      const kind = st.kind === 'note' ? 'note' : (st.decision || '');
      li.className = kind + (st.ok ? '' : ' bad');
      const tag = document.createElement('b'); tag.textContent = kind;
      const txt = document.createElement('span');
      txt.textContent = st.tool ? `${st.tool}: ${st.summary}` : st.summary;
      txt.title = txt.textContent;
      li.append(tag, txt);
      list.append(li);
    }
    $('dt-input').placeholder = mine ? 'Type into her page (Enter sends it with Enter)' : live ? 'Steer her (a note for her next step), or start with + for a new task' : 'Give Lumi a background task…';
  }
  async function dtFrameLoop() {
    if (!dtOpen) return;
    const t = dtSnap && dtSnap.selected;
    const want = state === 'open' && !document.hidden && t && (t.status === 'running' || dtMine());
    if (want) {
      try {
        const f = await req('duet_frame', { seq: dtSeq });
        if (f.jpeg) {
          dtSeq = f.seq;
          $('dt-img').src = `data:image/jpeg;base64,${f.jpeg}`;
          $('dt-img').hidden = false; $('dt-empty').hidden = true;
        } else if (f.error) { $('dt-empty').textContent = f.error; }
      } catch (_) { /* next pull */ }
    }
    if (dtOpen) dtFrameTimer = setTimeout(dtFrameLoop, want ? 330 : 1000);
  }
  async function dtAct(data) {
    try {
      const r = await req('duet_action', data);
      $('dt-status').textContent = r.message || '';
      tasksRefresh();
      return r.ok;
    } catch (e) { $('dt-status').textContent = `Error: ${e.message}`; return false; }
  }
  $('dt-sel').addEventListener('change', () => {
    dtPick = Number($('dt-sel').value) || null;
    dtSeq = -1; $('dt-img').hidden = true; $('dt-empty').hidden = false;
    tasksRefresh();
  });
  $('dt-pause').addEventListener('click', () => dtAct({ action: $('dt-pause').textContent === 'Resume' ? 'resume' : 'pause', id: dtSnap.selected.id }));
  $('dt-take').addEventListener('click', () => dtAct({ action: dtMine() ? 'hand_back' : 'take_over', id: dtSnap.selected.id }));
  $('dt-cancel').addEventListener('click', () => dtAct({ action: 'cancel', id: dtSnap.selected.id }));
  $('dt-composer').addEventListener('submit', async (e) => {
    e.preventDefault();
    let text = $('dt-input').value.trim();
    if (!text) return;
    const t = dtSnap && dtSnap.selected;
    const live = t && ['queued', 'running', 'paused'].includes(t.status);
    let ok;
    if (dtMine()) {                                // you have the browser: type into the page
      dtInput({ type: 'text', text });
      dtInput({ type: 'key', key: 'Enter' });
      ok = true;
    } else if (live && !text.startsWith('+')) ok = await dtAct({ action: 'steer', id: t.id, text });
    else {
      text = text.replace(/^\+\s*/, '');
      ok = await dtAct({ action: 'add', text });
      if (ok) dtPick = null;
    }
    if (ok) $('dt-input').value = '';
  });
  $('dt-input').addEventListener('keydown', (e) => {
    if (e.key === 'Enter' && !e.shiftKey) { e.preventDefault(); $('dt-composer').requestSubmit(); }
  });
  function dtInput(ev) { if (dtMine()) req('duet_input', { event: ev }).catch(() => {}); }
  $('dt-img').addEventListener('click', (e) => {
    if (!dtMine()) return;
    const vp = (dtSnap.browser && dtSnap.browser.viewport) || { width: 1280, height: 800 };
    const r = e.currentTarget.getBoundingClientRect();
    const k = Math.min(r.width / vp.width, r.height / vp.height);
    const x = (e.clientX - r.left - (r.width - vp.width * k) / 2) / k;
    const y = (e.clientY - r.top - (r.height - vp.height * k) / 2) / k;
    if (x >= 0 && y >= 0 && x <= vp.width && y <= vp.height) dtInput({ type: 'click', x: Math.round(x), y: Math.round(y) });
  });
  $('dt-live').addEventListener('wheel', (e) => {
    if (!dtMine()) return;
    e.preventDefault();
    dtInput({ type: 'scroll', dy: Math.round(e.deltaY) });
  }, { passive: false });

  $('cl-composer').addEventListener('submit', (e) => {
    e.preventDefault();
    const t = $('cl-input').value.trim(); $('cl-input').value = '';
    claudeSay(t);
  });
  $('cl-input').addEventListener('keydown', (e) => {
    if (e.key === 'Enter' && !e.shiftKey) { e.preventDefault(); $('cl-composer').requestSubmit(); }
  });
  $('cl-model').addEventListener('change', () => claudeSay(`/model ${$('cl-model').value}`));
  claudeTargetUI('claude');
  $('cl-edit').addEventListener('click', () => claudeSay(`/edit ${claudeEdit ? 'off' : 'on'}`));
  $('cl-code').addEventListener('click', async () => { await claudeSay('/backend code'); claudeSay('/history'); });
  $('cl-chat').addEventListener('click', async () => { await claudeSay('/backend chat'); claudeSay('/history'); });
  $('cl-sess').addEventListener('change', () => { if ($('cl-sess').value) claudeSay(`/switch ${$('cl-sess').value}`); });
  $('cl-new').addEventListener('click', () => { $('cl-msgs').textContent = ''; claudeSay('/new'); });
  $('cl-web').addEventListener('click', () => openLink('https://claude.ai/new'));

  // ── Pipeline (pixel office: pipeline.js) ───────────────────────
  // The canvas shows each agent walking to its station and animating; an
  // agent that needs approval walks to the front, waves, and gets
  // Approve / Decline buttons above its head (same respond() as the
  // full-screen approval view). The list below keeps each agent's task.
  // The team as of modules/agent_tracker.py ROSTER; each agent_update also carries label and order.
  const AGENTS = [['chat', 'Chat'], ['plan', 'Plan'], ['research', 'Research'], ['browser', 'Browser'],
                  ['build', 'Build'], ['operate', 'Operate']];
  const STATUS_LABEL = { idle: 'Idle', thinking: 'Thinking', executing: 'Executing', waiting_approval: 'Needs you', error: 'Error' };
  let agents = {};
  let pixel = null;
  let office = null, rooms = [];             // LumiOffice (office_rooms.js) and the last list of rooms

  // ── What she is doing right now (modules/runtime_state.py) ─────────
  // The backend sends the real trail of stages; nothing here is timed or simulated. A message older than
  // the last one shown (seq) is dropped, a closed connection clears it, and a finished trail leaves the
  // screen LINGER_S after the backend's own finished_at (the server clock, so this PC's clock can't skew it).
  const LINGER_S = 6;
  const WHO = { lumi: 'Lumi', shadow: 'Lux' };
  let runtime = null, runtimeSeq = -1, runtimeTimer = null;

  function applyRuntime(msg) {
    if (typeof msg.seq !== 'number' || msg.seq < runtimeSeq) return;       // stale
    runtimeSeq = msg.seq; runtime = msg; renderRuntime();
    clearTimeout(runtimeTimer);
    if (msg.outcome && msg.finished_at && !msg.speaking && !msg.approval) {
      const left = (msg.finished_at + LINGER_S - msg.now) * 1000;
      runtimeTimer = setTimeout(() => { if (runtime === msg) { runtime = null; renderRuntime(); } }, Math.max(0, left));
    }
  }

  function renderRuntime() {
    const ol = $('run-trail');
    if (ol) {
      const show = !!(runtime && runtime.active && runtime.stages && runtime.stages.length);
      ol.hidden = !show;
      ol.textContent = '';
      if (show) {
        const who = WHO[runtime.character] || (runtime.character ? String(runtime.character) : '');
        runtime.stages.forEach((st, i) => {
          const last = i === runtime.stages.length - 1;
          const end = ['complete', 'error', 'cancelled'].includes(st.id);
          const li = el('li', (last && !end ? 'now ' : '') + (end ? `end-${st.id}` : ''));
          if (i === 0 && who) li.append(el('span', 'who', who), document.createTextNode(' '));
          li.append(document.createTextNode(st.detail && !end ? `${st.label} · ${st.detail}` : st.label));
          if (st.id === 'inference' && runtime.model) li.append(document.createTextNode(` · ${runtime.model}`));
          if (last) li.setAttribute('aria-current', 'step');
          ol.append(li);
        });
      }
    }
    renderLegend();
  }

  // Models in use right now: what the backend reports, never a fixed list of names.
  function renderLegend() {
    const box = $('pipe-legend');
    if (!box) return;
    const names = new Set();
    if (runtime && runtime.active && runtime.model) names.add(runtime.model);
    if (conn === 'online') {                              // a backend that is gone has no models running
      for (const a of Object.values(agents)) if (a && a.status && a.status !== 'idle' && a.model_name) names.add(a.model_name);
    }
    box.hidden = names.size === 0;
    box.textContent = '';
    for (const n of names) { const sp = el('span', ''); sp.append(el('i', 'lg'), document.createTextNode(n)); box.append(sp); }
  }

  // Which sister has the lead desk: the Lumi / Duo / Lux switch, and in Duo who is talking.
  function castOffice() {
    if (pixel) pixel.setPersona({ mode: pet.duoMode === 'duo' ? 'duo' : pet.shadow ? 'shadow' : 'lumi', speaker: thinker || talker });
  }

  // Out of the office into the chat that team belongs to.
  function openTeamChat(id) {
    const cur = openChat();
    openApp('chat');
    if (!cur || cur.id !== id) changeChat('chat_open', { chat: id });
  }

  function renderPipeline() {
    renderLegend();
    if (!pixel && window.LumiPipeline && app === 'pipeline') {
      pixel = window.LumiPipeline.mount($('pipe'), {
        base: 'pixel-office/',
        art: 'office/',
        onDecision: (id, decision) => respond(decision, id),
        onAnswer: openTeamChat,
      });
      office = window.LumiOffice.mount({ strip: $('of-strip'), now: $('of-now'), list: $('pipe-tasks'), openChat: openTeamChat });
      office.set(rooms);
      office.attach(pixel);
      const roomArt = () => pixel.setRoomArt(window.IslandSeason ? window.IslandSeason.scene('office-room.webp') : '');
      window.addEventListener('island-season', roomArt);
      roomArt();
    }
    const view = {};
    for (const [id] of AGENTS) {
      const a = agents[id] || { status: 'idle', task: '', progress: 0 };
      const req = queue.find((r) => !r.office && r.agent === id);
      view[id] = req ? { ...a, status: 'waiting_approval', visual_state: 'waving' } : a;
    }
    if (office) {
      castOffice();
      office.draw(view, queue, AGENTS.map(([id, name]) => {
        const a = view[id];
        return { name, status: STATUS_LABEL[a.status] || 'Idle', cls: STATUS_LABEL[a.status] ? a.status : 'idle', task: a.task || a.model_name || '' };
      }));
    }
    const open = queue.length;
    $('pipe-note').textContent = conn !== 'online' ? 'Not connected' : open ? `${open} waiting for you` : '';
  }

  // ── Connection settings (the gear) ─────────────────────────────
  const CODE_RE = /^[A-Z2-9]{4}(-?[A-Z2-9]{4}){3}$/;
  function openSettings() {
    $('set-host').value = remote ? remote.host : '';
    $('set-port').value = remote ? String(remote.port || 5090) : '';
    $('set-code').value = remote ? remote.code || '' : '';
    $('set-msg').textContent = remote ? `Connected to ${remote.host}` : 'Using Lumi on this PC.';
    $('set-msg').classList.remove('bad');
    $('settings').hidden = false;
    mdCommand();
    $('gear').setAttribute('aria-expanded', 'true');
    toggleMore(false);
    $('set-cancel').focus();
  }
  function closeSettings() { $('settings').hidden = true; $('gear').setAttribute('aria-expanded', 'false'); }
  function reconnect() {
    clearTimeout(reconnectTimer); reconnectTimer = null; retry = 500;
    const old = ws; ws = null; ready = false;
    if (old) { old.onclose = null; try { old.close(); } catch (_) {} }
    failAll(new Error('offline'));
    conn = 'connecting'; render(); connect();
  }
  $('gear').addEventListener('click', () => ($('settings').hidden ? openSettings() : closeSettings()));
  $('set-cancel').addEventListener('click', closeSettings);
  $('set-local').addEventListener('click', () => { remote = null; saveRemote(null); closeSettings(); reconnect(); });
  $('set-save').addEventListener('click', () => {
    const host = $('set-host').value.trim().replace(/^wss?:\/\//, '').replace(/\/.*$/, '').replace(/:\d+$/, '');
    const port = parseInt($('set-port').value.trim() || '5090', 10);
    const code = $('set-code').value.trim().toUpperCase().replace(/\s+/g, '');
    const bad = (t) => { $('set-msg').textContent = t; $('set-msg').classList.add('bad'); };
    if (!host) { remote = null; saveRemote(null); closeSettings(); return reconnect(); }
    if (!/^[A-Za-z0-9.:\-\[\]]{1,253}$/.test(host)) return bad('That host doesn\u2019t look right. Use an address like 100.101.102.103.');
    if (!(port > 0 && port < 65536)) return bad('The port should be a number like 5090.');
    if (!CODE_RE.test(code)) return bad('Enter the pairing code from Lumi\u2019s web app (like ABCD-EFGH-JKMN-PQRS).');
    remote = { host, port, code };
    saveRemote(remote);
    closeSettings();
    reconnect();
  });
  document.addEventListener('keydown', (e) => { if (e.key === 'Escape' && !$('settings').hidden) { e.stopPropagation(); closeSettings(); } }, true);
  $('approve').addEventListener('click', () => respond('approve'));
  $('always').addEventListener('click', () => respond('always'));
  $('decline').addEventListener('click', () => respond('decline'));

  // ── Notices ────────────────────────────────────────────────────
  // A short line, gone after 4 s: in the capture bar's hint while it's open,
  // floating over the app when the island is open, else the island briefly
  // shows just this line. Approvals are never covered by one.
  const NOTICE_MS = 4000;
  let noticeTimer = null;
  function notice(text, kind = 'ok') {
    clearTimeout(noticeTimer);
    if (state === 'capture') {
      const h = $('qc-hint');
      h.textContent = text; h.className = `qc-hint ${kind}`;
      noticeTimer = setTimeout(() => { if (state === 'capture' && !$('qc-input').value.trim()) closeCapture(); }, NOTICE_MS);
      return;
    }
    if (state === 'approval') return;
    const n = $('notice');
    n.textContent = text; n.className = `notice ${kind} on`;
    if (state !== 'open') goState('notice', null, 'flash');
    noticeTimer = setTimeout(() => {
      n.className = 'notice';
      if (state === 'flash') goState('notice_done', null, restState());
    }, NOTICE_MS);
  }

  const tauriInvoke = () => window.__TAURI__ && window.__TAURI__.core && window.__TAURI__.core.invoke;
  const online = () => conn === 'online' && !!ws && ready;

  // ── Quick Capture ──────────────────────────────────────────────
  // The global hotkey (Rust: set_capture_shortcut) focuses the window and
  // fires "quick-capture". A link goes to the library, an existing absolute
  // file path is uploaded like a drag-and-drop, anything else is a memory.
  // Offline, captures wait in localStorage and are sent on the next hello_ok.
  // Captured text is never logged.
  const PENDING_KEY = 'lumi-island-quick-capture-pending';
  const HOTKEY_KEY = 'lumi-island-capture-hotkey';
  const HINT = 'Paste a link, text, or a file path. Enter to send.';
  let capPrev = null, flushing = false;

  function openCapture() {
    if (state === 'approval') return;                    // an approval waits for an answer first
    if (state !== 'capture') {
      capPrev = { state: state === 'flash' ? (hovering ? 'peek' : 'hidden') : state };
      if (!$('settings').hidden) closeSettings();
      clearTimeout(noticeTimer);
      $('qc-input').value = '';
      $('qc-hint').textContent = HINT; $('qc-hint').className = 'qc-hint';
      goState('capture_start', null, 'capture');
    }
    setTimeout(() => $('qc-input').focus(), 30);
  }
  function closeCapture() {
    if (state !== 'capture') return;
    clearTimeout(noticeTimer);
    const prev = (capPrev && capPrev.state) || 'hidden';
    capPrev = null;
    goState('capture_end', { previous: prev }, prev === 'open' ? 'open' : hovering || prev === 'peek' ? 'peek' : 'hidden');
    // Back to the tab that was showing, not to whatever app is behind the island.
    const tab = document.querySelector(`.tab[data-app="${app}"]`);
    if (tab && state !== 'hidden') tab.focus({ preventScroll: true });
  }

  const URL_RE = /^https?:\/\/[^\s/$.?#][^\s]*$/i;
  const PATH_RE = /^(?:[A-Za-z]:[\\/]|\\\\|\/)/;
  const unquote = (t) => t.replace(/^(["'])(.*)\1$/, '$2');
  const baseName = (p) => p.split(/[\\/]/).filter(Boolean).pop() || p;

  // {kind: 'link', url} | {kind: 'file', path, name, data} | {kind: 'text', text}
  async function classify(raw) {
    const t = raw.trim();
    if (URL_RE.test(t)) {
      try { const u = new URL(t); if (u.protocol === 'http:' || u.protocol === 'https:') return { kind: 'link', url: t }; } catch (_) {}
    }
    const path = unquote(t);
    const invoke = tauriInvoke();
    if (PATH_RE.test(path) && !/[\r\n]/.test(path) && invoke) {
      try {
        const data = await invoke('read_capture_file', { path });
        return { kind: 'file', path, name: baseName(path), data };
      } catch (e) {
        const why = String((e && e.message) || e);
        if (why !== 'missing') throw new Error(why);    // there is a file, Lumi just can't take it
      }
    }
    return { kind: 'text', text: t };                  // includes paths to nothing
  }

  async function sendCapture(item) {
    if (item.kind === 'file') {
      await uploadOne(new File([item.data], item.name));
      return `Added to library: ${item.name}`;
    }
    const r = item.kind === 'link'
      ? await req('quick_capture', { kind: 'link', url: item.url }, 120000)
      : await req('quick_capture', { kind: 'text', text: item.text }, 30000);
    if (!r.ok) throw new Error(r.error || 'not saved');
    return item.kind === 'link' ? `Added to library: ${r.name}` : 'Saved to memory';
  }

  function stashedCaptures() {
    try { const v = JSON.parse(localStorage.getItem(PENDING_KEY) || '[]'); return Array.isArray(v) ? v : []; } catch (_) { return []; }
  }
  function setStashedCaptures(list) {
    try { if (list.length) localStorage.setItem(PENDING_KEY, JSON.stringify(list)); else localStorage.removeItem(PENDING_KEY); } catch (_) {}
  }
  // A file is stashed by its path and read again when it's sent.
  const stashable = (item) => (item.kind === 'file' ? { kind: 'file', path: item.path }
    : item.kind === 'link' ? { kind: 'link', url: item.url } : { kind: 'text', text: item.text });

  async function submitCapture() {
    const input = $('qc-input'), btn = $('qc-send');
    const raw = input.value.trim();
    if (!raw || btn.disabled) return;
    btn.disabled = true;
    try {
      const item = await classify(raw);
      if (!online()) {
        setStashedCaptures([...stashedCaptures(), { ...stashable(item), at: Date.now() }]);
        input.value = '';
        notice('Lumi is offline — saved locally', 'warn');
        return;
      }
      const text = await sendCapture(item);
      input.value = '';
      notice(text, 'ok');
    } catch (e) {
      notice(`Couldn't save: ${(e && e.message) || e}`, 'error');
    } finally {
      btn.disabled = false;
    }
  }

  // Sent in order, one combined notice. A capture that fails for good is
  // dropped (and counted); one cut off by a disconnect waits for next time.
  async function flushCaptures() {
    if (flushing) return;
    let list = stashedCaptures();
    if (!list.length) return;
    flushing = true;
    let ok = 0, failed = 0;
    try {
      while (list.length && online()) {
        const p = list[0];
        try {
          const item = p.kind === 'file' ? await classify(p.path) : p;
          await sendCapture(item);
          ok++;
        } catch (e) {
          if (!online() || /offline|timeout/.test(String(e && e.message))) break;
          failed++;
        }
        list = list.slice(1);
        setStashedCaptures(list);
      }
    } finally {
      flushing = false;
    }
    if (ok || failed) {
      const n = ok + failed;
      notice(failed ? `Saved ${ok} of ${n} offline capture${n === 1 ? '' : 's'}; ${failed} couldn't be saved`
                    : `Saved ${ok} capture${ok === 1 ? '' : 's'} from while Lumi was offline`, failed ? 'warn' : 'ok');
    }
  }

  $('qc-form').addEventListener('submit', (e) => { e.preventDefault(); submitCapture(); });
  $('qc-input').addEventListener('input', () => { clearTimeout(noticeTimer); });

  // The hotkey: the saved one (or the default), re-registered on every start.
  async function applyHotkey(accel) {
    const invoke = tauriInvoke();
    if (!invoke) return { ok: false, text: 'The shortcut only works in the island app.' };
    try {
      const got = await invoke('set_capture_shortcut', { accel });
      const wanted = accel || 'Alt+Space';
      return { ok: true, got, text: got === wanted ? `Quick Capture: ${got}` : `${wanted} is taken; using ${got}.` };
    } catch (e) { return { ok: false, text: String((e && e.message) || e) }; }
  }
  $('set-hotkey-save').addEventListener('click', async () => {
    const accel = $('set-hotkey').value.trim();
    const r = await applyHotkey(accel);
    if (r.ok) store.set(HOTKEY_KEY, accel);
    $('hotkey-msg').textContent = r.text;
    $('hotkey-msg').classList.toggle('bad', !r.ok);
  });
  // Floating Lumi: the switch is Lumi's (desktop_pet.set_enabled), so the web app shows the same.
  $('stream-on').addEventListener('change', async (e) => {
    const want = e.target.checked;
    e.target.disabled = true;
    try {
      const r = await req('stream_set', { on: want }, 20000);
      if (r.error) throw new Error(r.error);
      stageSync(r);
      if (r.message) feed(r.message, 1, 'ok');
    } catch (err) { feed(`Streamer Mode: ${err.message}`, 1, 'error'); stageSync(); }
  });
  // Future Sight (modules/master_duel_app.py): community combos and counters. Only asks when you do;
  // a newer request supersedes an older one.
  let duel = null, duelRequest = 0, duelAction = '', duelError = '';
  // The saved guide on screen and what is picked in it (docs/future-sight/api.md, Island).
  let mdGuide = null, mdGuideKey = '', mdVariants = [], mdDrawn = '', mdVersion = 0;
  let mdAt = { deck: '', tab: 'combos', combo: '', step: 0, counter: '', card: '', picked: false };
  // Cards are only looked up while the page is in front of you.
  const mdShown = () => !!$('island')?.classList?.contains('open') && !!$('app-duel')?.classList?.contains('on');
  const MD_LINKS = { arrow: '→', plus: '+', equals: '=', or: 'or' };

  // Card facts and pictures: two requests at a time, the last 60 kept.
  const mdFactsKept = new Map(), mdWaiting = [];
  let mdBusy = 0;
  function mdPump() {
    while (mdBusy < 2 && mdWaiting.length) {
      const { id, done } = mdWaiting.shift();
      mdBusy++;
      req('md_get', { card: id }, 60000).then((r) => r.card || null, () => null).then((card) => {
        mdBusy--;
        if (!card || card.unavailable) mdFactsKept.delete(id);     // asked again next time
        done(card);
        mdPump();
      });
    }
  }
  function mdFacts(id) {
    let kept = mdFactsKept.get(id);
    if (kept) mdFactsKept.delete(id);
    else kept = new Promise((done) => { mdWaiting.push({ id, done }); });
    mdFactsKept.set(id, kept);
    if (mdFactsKept.size > 60) mdFactsKept.delete(mdFactsKept.keys().next().value);
    mdPump();
    return kept;
  }

  function mdEl(tag, text = '', cls = '') {
    const e = document.createElement(tag);
    if (text) e.textContent = text;
    if (cls) e.className = cls;
    return e;
  }
  function mdPicture(img, id) {
    img.hidden = true;
    if (id && mdShown()) mdFacts(id).then((card) => {
      if (card?.picture) { img.src = card.picture; img.hidden = false; }
    });
  }
  // The name stays under the picture, so a missing picture still says which card it is.
  function mdTile(card, note = '', choke = false) {
    const b = mdEl('button', '', choke ? 'mdc-tile mdc-choke' : 'mdc-tile');
    b.type = 'button';
    b.setAttribute('aria-label', [card.name, note].filter(Boolean).join(', '));
    const img = mdEl('img');
    img.alt = '';
    mdPicture(img, card.id);
    b.append(img, mdEl('span', card.name), ...(note ? [mdEl('small', note)] : []));
    return b;
  }
  function mdPick(tile, card, counter = '') {
    tile.addEventListener('click', () => { mdAt.card = card.id; if (counter) mdAt.counter = counter; mdCardPanel(); });
    return tile;
  }
  function mdRow(title, tiles) {
    if (!tiles.length) return [];
    const row = mdEl('div', '', 'mdc-row');
    row.append(...tiles);
    return [mdEl('h5', title), row];
  }
  function mdChain(cards) {
    return cards.flatMap((c, i) => [mdPick(mdTile(c, c.label), c),
      ...(i + 1 < cards.length && c.link ? [mdEl('span', MD_LINKS[c.link] || '', 'mdc-link')] : [])]);
  }

  function mdCombo() {
    return mdGuide?.combos.find((c) => c.id === mdAt.combo) || mdGuide?.combos[0] || null;
  }
  function mdComboView(combo) {
    if (!combo) return [mdEl('p', 'No combo has been submitted for this deck.')];
    if (mdAt.step) {
      const step = combo.steps[mdAt.step - 1];
      const branches = combo.alternatives.filter((a) => a.after === mdAt.step);
      return [...mdRow(`Step ${step.number}`, mdChain(step.cards)),
        ...branches.map((a) => mdEl('p', `Alternative route from here${a.label ? `, ${a.label}` : ''}: `
          + a.steps.map((s) => s.cards.map((c) => c.name).join(', ')).join('; ')))];
    }
    const end = combo.end.slice(0, 8);
    return [...mdRow('Opening', mdChain(combo.start)), ...mdRow('Also needs', mdChain(combo.required)),
      ...mdRow('Final board', end.map((c) => mdPick(mdTile(c), c))),
      ...(combo.end.length > end.length ? [mdEl('p', `${combo.end.length - end.length} more on the full page.`)] : []),
      ...(combo.vs.length ? [mdEl('p', `Its author marked it against: ${combo.vs.join(', ')}.`)] : []),
      ...(combo.warning ? [mdEl('p', `Author’s warning: ${combo.warning}`, 'mdc-warn')] : [])];
  }
  function mdCounterView() {
    const counters = mdGuide.counters.slice(0, 12), points = mdGuide.chokepoints.slice(0, 8);
    const more = mdGuide.counters.length - counters.length + mdGuide.chokepoints.length - points.length;
    if (!counters.length && !points.length) return [mdEl('p', 'No counters have been submitted for this deck.')];
    const tiles = (list, choke) => list.map((c) => mdPick(mdTile(c.card,
      [choke ? '' : c.impact === 'Unrated' ? 'Unrated' : `${c.impact} impact`, c.label].filter(Boolean).join(' · '),
      choke), c.card, c.id));
    return [...mdRow('Counter cards', tiles(counters)), ...mdRow('Choke points: interrupt these', tiles(points, true)),
      ...(more > 0 ? [mdEl('p', `${more} more on the full page.`)] : [])];
  }
  function mdCardPanel() {
    const panel = $('md-card'), id = mdAt.card;
    panel.hidden = !id;
    if (!id) return panel.replaceChildren();
    const close = mdEl('button', 'Close', 'fbtn');
    close.type = 'button';
    close.addEventListener('click', () => { mdAt.card = mdAt.counter = ''; mdCardPanel(); });
    panel.replaceChildren(mdEl('p', 'Loading card…'), close);
    mdFacts(id).then((card) => {
      if (mdAt.card !== id) return;
      if (!card?.found) {
        return panel.replaceChildren(mdEl('h4', card?.name || ''), mdEl('p', !card || card.unavailable
          ? 'Card facts are unavailable right now.' : 'No facts found for this card.'), close);
      }
      const has = (v) => v !== null && v !== undefined && v !== '';
      const facts = [card.type, card.race, card.attribute,
        has(card.level) && `Level ${card.level}`, has(card.rank) && `Rank ${card.rank}`,
        has(card.link) && `Link ${card.link}`, has(card.scale) && `Scale ${card.scale}`,
        has(card.atk) && `ATK ${card.atk}`, has(card.def) && `DEF ${card.def}`].filter(Boolean).join(' · ');
      const img = mdEl('img');
      img.alt = card.name;
      img.hidden = !card.picture;
      if (card.picture) img.src = card.picture;
      panel.replaceChildren(img, mdEl('h4', card.name), mdEl('p', facts), mdEl('p', card.text || ''),
        mdEl('small', `Card facts: ${card.source}`), close);
    });
  }

  // Draws the guide; unchanged content is left alone, so focus and scrolling stay put.
  function mdView() {
    const rich = !!(duel?.on && mdGuide && mdGuide.deck.name === duel.deck);
    const combo = rich ? mdCombo() : null;
    const combos = rich && mdAt.tab === 'combos';
    $('md-tabs').hidden = $('md-view').hidden = !rich;
    $('md-nav').hidden = !(combos && combo);
    $('md-variants').hidden = !rich || !mdVariants.length;
    const key = JSON.stringify([rich && mdVersion, mdAt.tab, mdAt.combo, mdAt.step, mdShown()]);
    if (key === mdDrawn) return rich;
    mdDrawn = key;
    if (!rich) {
      $('md-thumb').hidden = $('md-card').hidden = true;
      $('md-view').replaceChildren();
      return rich;
    }
    $('md-tab-combos').setAttribute('aria-selected', String(combos));
    $('md-tab-counters').setAttribute('aria-selected', String(!combos));
    mdPicture($('md-thumb'), mdGuide.card?.id);
    $('md-variants').replaceChildren(mdEl('small', 'Variants'), ...mdVariants.map((name) => {
      const b = mdEl('button', name, 'fbtn');
      b.type = 'button';
      b.addEventListener('click', () => mdCommand('md_set', { deck: name }));
      return b;
    }));
    if (combo) {
      $('md-combo').replaceChildren(...mdGuide.combos.map((c) => new Option(c.title, c.id)));
      $('md-combo').value = combo.id;
      $('md-combo').hidden = mdGuide.combos.length < 2;
      $('md-title').textContent = combo.title;
      $('md-stepno').textContent = mdAt.step ? `Step ${mdAt.step} of ${combo.step_count}`
        : `Overview · ${combo.step_count} steps`;
      $('md-prev').disabled = !mdAt.step;
      $('md-next').disabled = mdAt.step >= combo.step_count;
    }
    $('md-view').replaceChildren(...(combos ? mdComboView(combo) : mdCounterView()));
    mdCardPanel();
    return rich;
  }

  // The guide of the deck on screen, asked for again when the summary of it changes.
  async function mdLoad() {
    const deck = duel?.on && duel.age ? duel.deck : '';     // age: there is a saved guide
    if (!deck || !mdShown()) return;
    const key = JSON.stringify([deck, duel.age, duel.combos, duel.counters, duel.chokepoints]);
    if (key === mdGuideKey) return;
    mdGuideKey = key;
    try {
      const reply = await req('md_get', { guide: deck }, 20000);
      if (key !== mdGuideKey || duel?.deck !== deck || reply.guide?.deck.name !== deck) return;
      const changed = mdGuide?.deck.name !== deck;
      mdGuide = reply.guide;
      mdVersion++;
      if (!mdGuide.combos.some((c) => c.id === mdAt.combo)) Object.assign(mdAt, { combo: '', step: 0, picked: false });
      mdAt.step = Math.min(mdAt.step, mdCombo()?.step_count || 0);
      mdRender();
      if (!changed) return;
      const found = await req('md_get', { suggest: deck }, 10000);
      if (duel?.deck !== deck) return;
      mdVariants = (found.suggestions || []).find((s) => s.name === deck)?.variants || [];
      mdVersion++;
      mdView();
    } catch (_) { /* the short lines stay; opening the page again asks again */ }
  }

  // The web page may have moved on: a quiet look that keeps what is on screen.
  async function mdSync() {
    if (remote || conn !== 'online' || duelAction || !mdShown()) return;
    const ticket = duelRequest;
    try {
      const reply = await req('md_get', {}, 10000);
      if (ticket !== duelRequest || duelAction || !('on' in reply)) return;
      if (reply.deck === duel?.deck) Object.assign(reply, { answer: duel.answer, matches: duel.matches });
      // Unchanged: nothing is redrawn, so an open list or a focused button stays.
      const seen = (s) => JSON.stringify([s?.on, s?.deck, s?.age, s?.saved, s?.combos, s?.counters, s?.chokepoints]);
      const same = seen(reply) === seen(duel);
      duel = reply;
      if (same) mdLoad();
      else mdRender();
    } catch (_) { /* the next look tries again */ }
  }

  // Deck names as you type, from Lumi's saved list. Nothing is picked until you pick it.
  let mdFound = [], mdActive = -1, mdTyped = 0, mdTimer = null;
  function mdSuggest(list = [], note = '') {
    mdFound = list;
    mdActive = -1;
    $('md-suggest').hidden = !list.length;
    $('md-suggest-note').textContent = note;
    $('md-search').setAttribute('aria-expanded', String(!!list.length));
    $('md-search').setAttribute('aria-activedescendant', '');
    $('md-suggest').replaceChildren(...list.map((s, i) => {
      const li = mdEl('li');
      li.id = `mdc-opt-${i}`;
      li.setAttribute('role', 'option');
      li.setAttribute('aria-selected', 'false');
      const img = mdEl('img');
      img.alt = '';
      mdPicture(img, s.card?.id);
      const meta = [s.favorite && 'Favorite', s.saved && 'Saved',
        s.variants?.length && `Variants: ${s.variants.join(', ')}`].filter(Boolean).join(' · ');
      li.append(img, mdEl('span', s.name), mdEl('small', meta));
      li.addEventListener('mousedown', (e) => e.preventDefault());      // the box keeps the focus
      li.addEventListener('click', () => mdChoose(s.name));
      return li;
    }));
  }
  function mdChoose(name) {
    ++mdTyped;
    clearTimeout(mdTimer);
    mdSuggest();
    $('md-search').value = '';
    $('md-clear').hidden = true;
    return mdCommand('md_set', { deck: name });
  }
  function mdType() {
    const q = $('md-search').value.trim(), ticket = ++mdTyped;
    clearTimeout(mdTimer);
    $('md-clear').hidden = !q;
    if (!q) return mdSuggest();
    mdTimer = setTimeout(async () => {
      $('md-suggest-note').textContent = 'Searching…';
      try {
        const reply = await req('md_get', { suggest: q }, 10000);
        if (ticket !== mdTyped) return;
        const list = reply.suggestions || [];
        mdSuggest(list, reply.error || (list.length ? '' : 'No saved deck name matches. Search looks it up.'));
      } catch (err) {
        if (ticket === mdTyped) mdSuggest([], err.message);
      }
    }, 150);
  }
  function mdKey(e) {
    if (e.key === 'Escape') {
      if (!mdFound.length && !$('md-search').value) return;      // the Island's own Escape
      e.preventDefault();
      e.stopPropagation();
      if (!mdFound.length) $('md-search').value = '';
      $('md-clear').hidden = !$('md-search').value;
      ++mdTyped;
      clearTimeout(mdTimer);
      mdSuggest();
    } else if ((e.key === 'ArrowDown' || e.key === 'ArrowUp') && mdFound.length) {
      e.preventDefault();
      const down = e.key === 'ArrowDown';
      mdActive = mdActive < 0 ? (down ? 0 : mdFound.length - 1)
        : (mdActive + (down ? 1 : -1) + mdFound.length) % mdFound.length;
      const options = Array.from($('md-suggest').children);
      options.forEach((li, i) => li.setAttribute('aria-selected', String(i === mdActive)));
      $('md-search').setAttribute('aria-activedescendant', `mdc-opt-${mdActive}`);
      options[mdActive].scrollIntoView?.({ block: 'nearest' });
    }
  }

  function mdRender() {
    if (duel?.deck !== mdAt.deck) {
      mdAt = { deck: duel?.deck, tab: mdAt.tab, combo: '', step: 0, counter: '', card: '', picked: false };
      mdGuide = null;
      mdGuideKey = '';
      mdVariants = [];
    }
    if (!duel) mdGuideKey = '';
    const local = !remote && conn === 'online';
    const enabled = local && !!duel && duelAction !== 'md_set';
    const ready = enabled && !!duel.on && !duelAction;
    $('md-pick').value = duel?.on ? 'on' : 'off';
    $('md-pick').disabled = !enabled;
    $('md-toggle').disabled = !enabled;
    $('md-toggle').textContent = duel?.on ? 'Disable' : 'Enable';
    $('md-toggle').setAttribute('aria-pressed', String(!!duel?.on));
    const saved = duel?.saved || [];
    const names = duel?.deck && !saved.includes(duel.deck) ? [duel.deck, ...saved] : saved;
    $('md-deck').replaceChildren(...(duel?.deck ? [] : [new Option('No deck chosen', '')]),
      ...names.map((name) => new Option(name, name)));
    $('md-deck').value = duel?.deck || '';
    $('md-deck').disabled = !ready || !names.length;
    $('md-search').disabled = $('md-find').disabled = !ready;
    $('md-lumi').disabled = $('md-lux').disabled = !ready || !duel.deck;
    $('md-guide').disabled = !local || !duel?.on;
    $('md-web').disabled = !!remote;
    $('md-sub').textContent = remote ? 'Only on Lumi’s PC' : 'Combos and counters';
    $('md-progress').textContent = remote ? 'Only on Lumi’s PC' : !local ? 'Offline'
      : duelAction ? 'Looking it up…'
      : !duel ? ''
      : !duel.on ? 'Future Sight is off.'
      : !duel.deck ? 'Search for a deck.'
      : duel.age ? 'Saved guide ' + duel.age + ' · player submissions, not verified.' : '';
    $('md-error').textContent = duelError;
    $('md-error').hidden = !duelError;

    $('md-matches').replaceChildren(...(ready ? duel.matches || [] : []).map((name) => {
      const b = document.createElement('button');
      b.type = 'button';
      b.className = 'fbtn';
      b.textContent = name;
      b.addEventListener('click', () => mdCommand('md_set', { deck: name }));
      return b;
    }));

    const groups = [['Combos', duel?.combos], ['Counters', duel?.counters], ['Choke points', duel?.chokepoints]]
      .filter(([, lines]) => lines?.length);
    if (!duel?.on || !local) mdSuggest();
    const rich = mdView();
    $('md-results').hidden = !duel?.on || (!groups.length && !duel.answer && !rich);
    $('md-summary').textContent = duel?.deck || '';
    $('md-answer').textContent = duel?.answer || '';
    // The short lines, until the guide itself is here to draw.
    $('md-data').replaceChildren(...(rich ? [] : groups).flatMap(([title, lines]) => [title, ...lines].map((text, i) => {
      const p = document.createElement(i ? 'p' : 'h4');
      p.textContent = text;
      return p;
    })));
    mdLoad();
  }

  async function mdCommand(type = 'md_get', data = {}) {
    if (remote || conn !== 'online' || (type === 'md_get' && duelAction)) return;
    const ticket = ++duelRequest;
    duelError = '';
    duelAction = type;
    mdRender();
    try {
      const reply = await req(type, data, 60000);        // a deck not saved yet is downloaded
      if (ticket !== duelRequest) return;
      // The web page changed the deck while this was being answered: the answer is about the other one.
      if (reply.context?.deck && reply.context.deck !== reply.deck) delete reply.answer;
      if ('on' in reply) duel = reply;
      if (reply.error) duelError = reply.error;
      if (type === 'md_get' || reply.error) mdGuideKey = '';      // a refresh elsewhere may have changed it
    } catch (err) {
      if (ticket !== duelRequest) return;
      duelError = err.message;
      if (type === 'md_get') duel = null;
    } finally {
      if (ticket === duelRequest) {
        duelAction = '';
        mdRender();
      }
    }
  }

  $('md-toggle').addEventListener('click', () => mdCommand('md_set', { choice: duel.on ? 'off' : 'on' }));
  $('md-pick').addEventListener('change', (e) => mdCommand('md_set', { choice: e.target.value }));
  $('md-deck').addEventListener('change', (e) => mdCommand('md_set', { deck: e.target.value }));
  $('md-form').addEventListener('submit', (e) => {
    e.preventDefault();
    if (mdFound[mdActive]) return mdChoose(mdFound[mdActive].name);
    const text = $('md-search').value.trim();
    ++mdTyped;
    clearTimeout(mdTimer);
    mdSuggest();
    if (text) return mdCommand('md_set', { search: text });
  });
  $('md-search').addEventListener('input', mdType);
  $('md-search').addEventListener('keydown', mdKey);
  $('md-search').addEventListener('blur', () => { ++mdTyped; clearTimeout(mdTimer); mdSuggest(); });
  $('md-clear').addEventListener('click', () => { $('md-search').value = ''; mdType(); $('md-search').focus(); });
  const mdTabs = [[$('md-tab-combos'), 'combos', $('md-tab-counters')],
    [$('md-tab-counters'), 'counters', $('md-tab-combos')]];
  for (const [b, tab, other] of mdTabs) {
    b.addEventListener('click', () => { Object.assign(mdAt, { tab, card: '', counter: '' }); mdView(); });
    b.addEventListener('keydown', (e) => {
      if (e.key !== 'ArrowLeft' && e.key !== 'ArrowRight') return;
      other.click();
      other.focus();
    });
  }
  $('md-combo').addEventListener('change', (e) => {
    Object.assign(mdAt, { combo: e.target.value, step: 0, card: '', picked: true });
    mdView();
  });
  for (const [id, by] of [['md-prev', -1], ['md-next', 1]]) {
    $(id).addEventListener('click', () => {
      const combo = mdCombo();
      if (!combo) return;
      Object.assign(mdAt, { combo: combo.id, picked: true, card: '',
        step: Math.max(0, Math.min(combo.step_count, mdAt.step + by)) });
      mdView();
    });
  }
  for (const who of ['lumi', 'lux']) {
    // What is picked on screen goes with the question; the server keeps no Island context.
    $('md-' + who).addEventListener('click', () => {
      const picked = mdGuide?.deck.name !== duel.deck ? {}
        : mdAt.tab === 'counters' ? (mdAt.counter ? { counter: mdAt.counter } : {})
        : mdAt.picked ? { combo: mdCombo().id, ...(mdAt.step ? { step: mdAt.step } : {}) } : {};
      return mdCommand('md_ask', { who, deck: duel.deck, ...picked });
    });
  }
  $('md-guide').addEventListener('click', () => openLink(duel.link));
  $('md-web').addEventListener('click', () => openLink('http://127.0.0.1:5000/#/masterduel'));
  $('duo-seg').addEventListener('click', async (e) => {
    const b = e.target.closest('button[data-mode]');
    if (!b) return;
    try {
      const r = await req('shadow_set', { mode: b.dataset.mode });
      if (r.error) throw new Error(r.error);
      shadowSync(r);
    } catch (err) { feed(err.message || 'Couldn’t switch', 0, 'warn'); }
  });
  $('shadow-on').addEventListener('change', async (e) => {
    const want = e.target.checked;
    e.target.disabled = true;
    try {
      const r = await req('shadow_set', { active: want });
      if (r.error) throw new Error(r.error);
      pet.shadow = !!r.active;
    } catch (_) { /* unchanged: shadowSync puts the switch back */ }
    shadowSync();
  });
  $('pet-on').addEventListener('change', async (e) => {
    const want = e.target.checked;
    e.target.disabled = true;
    try {
      const r = await req('pet_set', { enabled: want });
      if (r.error) throw new Error(r.error);
      pet.allowed = r.active !== false && want;
    } catch (_) { /* unchanged: petSync puts the switch back */ }
    petSync();
  });
  setInterval(mdSync, 4000);        // Future Sight, while its page is open
  // Dragged (main.rs pet_drag, then the window settles): she stays there. Double-click: roam again.
  if (window.__TAURI__ && window.__TAURI__.event) {
    window.__TAURI__.event.listen('pet-pinned', (e) => {
      const p = e.payload;
      if (!Array.isArray(p) || p.length !== 2) return;
      pet.pin = p.map(Math.round);
      store.set(PIN_KEY, JSON.stringify(pet.pin));
      petSync();
    });
    window.__TAURI__.event.listen('pet-unpin', () => {
      pet.pin = null;
      try { localStorage.removeItem(PIN_KEY); } catch (_) {}
      petSync();
      petMove(false);
    });
  }
  $('gear').addEventListener('click', () => {
    $('set-hotkey').value = store.get(HOTKEY_KEY, '');
    $('hotkey-msg').textContent = ''; $('hotkey-msg').classList.remove('bad');
  });
  if (window.__TAURI__ && window.__TAURI__.event) window.__TAURI__.event.listen('quick-capture', openCapture);
  applyHotkey(store.get(HOTKEY_KEY, ''));

  // ── Focus Mode ─────────────────────────────────────────────────
  // Started by the user only. While it runs (not while paused) Lumi's
  // heartbeat and screen sampler are paused (heartbeat_set_paused, which
  // expires on its own a few minutes after the block would end), and
  // others' learning notices are held back. At the end: the day's count
  // (localStorage, one key per day) and a one-line summary card.
  const FOCUS_PREFIX = 'lumi-island-focus-';
  const PAUSE_GRACE_MIN = 5;
  let focus = { running: false, paused: false, minutes: 0, endsAt: 0, left: 0, activeMs: 0, since: 0, tick: null };

  const focusKey = (d = new Date()) => FOCUS_PREFIX + ymd(d);
  const focusCount = () => parseInt(store.get(focusKey(), '0'), 10) || 0;
  function pruneFocusDays() {
    const keep = new Set([...Array(14)].map((_, i) => focusKey(addDays(new Date(), -i))));
    try {
      for (let i = localStorage.length - 1; i >= 0; i--) {
        const k = localStorage.key(i);
        if (k && /^lumi-island-focus-\d{4}-\d{2}-\d{2}$/.test(k) && !keep.has(k)) localStorage.removeItem(k);
      }
    } catch (_) {}
  }
  const mmss = (ms) => { const s = Math.max(0, Math.ceil(ms / 1000)); return `${pad(Math.floor(s / 60))}:${pad(s % 60)}`; };
  const remaining = () => (focus.paused ? focus.left : focus.endsAt - Date.now());

  function backendPause(paused, minutes) {
    if (!online()) return;
    req('heartbeat_set_paused', { paused, minutes: Math.min(180, Math.ceil(minutes || 0) + PAUSE_GRACE_MIN), perception: true })
      .catch(() => {});
  }
  function onFocusOnline() {
    if (gaming && focus.running) return endFocus('gaming');
    if (focus.running && !focus.paused) backendPause(true, remaining() / 60000);
  }

  function renderFocus() {
    const n = focusCount();
    $('focus-today').textContent = `${n} block${n === 1 ? '' : 's'} today.`;
    $('focus-idle').hidden = focus.running;
    $('focus-run').hidden = !focus.running;
    const chip = $('focus-chip');
    chip.hidden = !focus.running;
    if (!focus.running) return;
    const left = mmss(remaining());
    $('focus-time').textContent = left;
    $('focus-pause').textContent = focus.paused ? 'Resume' : 'Pause';
    chip.textContent = focus.paused ? `Focus paused · ${left}` : `Focus · ${left}`;
    chip.classList.toggle('paused', focus.paused);
  }

  function startFocus(minutes) {
    if (focus.running) return;
    if (gaming) return notice("Focus can't start while Gaming Mode is on", 'warn');
    const now = Date.now();
    focus = { running: true, paused: false, minutes, endsAt: now + minutes * 60000, left: 0, activeMs: 0, since: now, tick: null };
    $('focus-result').hidden = true;
    backendPause(true, minutes);
    focus.tick = setInterval(() => { if (remaining() <= 0) endFocus('done'); else renderFocus(); }, 1000);
    renderFocus();
  }
  function pauseFocus() {
    if (!focus.running) return;
    const now = Date.now();
    if (focus.paused) {                                   // resume
      focus.paused = false; focus.endsAt = now + focus.left; focus.since = now;
      backendPause(true, focus.left / 60000);
    } else {                                              // a break: Lumi's proactive side comes back
      focus.paused = true; focus.left = focus.endsAt - now; focus.activeMs += now - focus.since;
      backendPause(false, 0);
    }
    renderFocus();
  }
  async function endFocus(reason) {
    if (!focus.running) return;
    clearInterval(focus.tick);
    const now = Date.now();
    if (!focus.paused) focus.activeMs += now - focus.since;
    const activeMin = focus.activeMs / 60000;
    focus = { ...focus, running: false, paused: false, tick: null };
    backendPause(false, 0);
    if (reason === 'done') store.set(focusKey(), String(focusCount() + 1));
    renderFocus();
    if (reason === 'gaming') notice('Focus stopped — Gaming Mode on.', 'warn');
    const dur = activeMin >= 1 ? `${Math.round(activeMin)} min` : `${Math.max(1, Math.round(focus.activeMs / 1000))} s`;
    const out = $('focus-result');
    out.hidden = false;
    out.textContent = `Focus block ${reason === 'done' ? 'complete' : 'stopped'} — ${dur}.`;
    if (!online()) return;
    try {
      const r = await req('focus_summary', { minutes: activeMin }, 30000);
      if (r.summary) out.textContent = `You were working on: ${r.summary.replace(/[.!?]*$/, '')}.`;
    } catch (_) { /* keep the plain line */ }
  }

  document.querySelectorAll('#focus-idle .fbtn').forEach((b) => b.addEventListener('click', () => startFocus(+b.dataset.min)));
  $('focus-pause').addEventListener('click', pauseFocus);
  $('focus-stop').addEventListener('click', () => endFocus('stopped'));
  pruneFocusDays();
  renderFocus();

  // ── Home: shortcuts, quick notes, today's checklist ────────────
  // Shortcuts live on Lumi's PC (modules/shortcuts_manager.py, data/shortcuts.json)
  // and are cached here so the grid still works while Lumi is offline. A tile
  // opens in the default browser through Rust (open_external_url), never in the
  // island. Notes go to Lumi's memory (quick_note); offline they wait in
  // localStorage like Quick Capture. The checklist is this island's own: the
  // items are kept, the ticks reset every day.
  const SC_CACHE_KEY = 'lumi-island-shortcuts';
  const NOTES_PENDING_KEY = 'lumi-island-notes-pending';
  const CHECK_ITEMS_KEY = 'lumi-island-checklist';
  const CHECK_DONE_PREFIX = 'lumi-island-checks-';
  const DEFAULT_CHECKS = ['Drink water', 'Check emails', 'Review today\'s plan', 'Stretch for 5 minutes'];
  const NOTE_LABEL = { idea: 'Idea', homework: 'Homework', grocery: 'Grocery' };
  const TILE_TINTS = ['--teal', '--ice', '--pink', '--violet', '--amber'];
  let hubEditing = false;
  const CHECKS_SHOWN = 3;
  let checksAll = false;

  const readJson = (k, d) => { try { const v = JSON.parse(localStorage.getItem(k) || 'null'); return v == null ? d : v; } catch (_) { return d; } };
  const writeJson = (k, v) => { try { localStorage.setItem(k, JSON.stringify(v)); } catch (_) {} };
  let shortcuts = (readJson(SC_CACHE_KEY, []) || []).filter((s) => s && s.id && s.url);

  function setShortcuts(list) {
    if (!Array.isArray(list)) return;
    shortcuts = list.filter((s) => s && s.id && typeof s.url === 'string');
    writeJson(SC_CACHE_KEY, shortcuts);
    renderGrid();
  }
  async function loadShortcuts() {
    if (!online()) return renderGrid();
    try { setShortcuts((await req('get_shortcuts')).shortcuts); } catch (_) { renderGrid(); }
  }

  const hostOf = (u) => { try { return new URL(u).hostname.replace(/^www\./, ''); } catch (_) { return u; } };
  function tintFor(text) {
    let h = 0;
    for (const ch of String(text)) h = (h * 31 + ch.codePointAt(0)) >>> 0;
    return `var(${TILE_TINTS[h % TILE_TINTS.length]})`;
  }

  async function openLink(url) {
    const invoke = tauriInvoke();
    try {
      if (invoke) await invoke('open_external_url', { url });
      else window.open(url, '_blank', 'noopener,noreferrer');      // opened as a page in a browser (development)
    } catch (e) {
      notice(String((e && e.message) || e), 'error');
    }
  }

  function renderGrid() {
    const ul = $('hub-grid');
    ul.textContent = '';
    ul.classList.toggle('editing', hubEditing);
    for (const s of shortcuts) {
      const li = document.createElement('li');
      li.className = 'hub-cell';
      const b = document.createElement('button');
      b.type = 'button';
      b.className = 'hub-tile';
      b.style.setProperty('--tint', tintFor(s.title || s.url));
      b.title = `${s.title} — ${hostOf(s.url)}`;
      b.setAttribute('aria-label', hubEditing ? `Remove ${s.title}` : `Open ${s.title} in your browser`);
      const icon = span('hub-icon', (s.title || hostOf(s.url)).trim().charAt(0).toUpperCase() || '•');
      icon.setAttribute('aria-hidden', 'true');
      b.append(icon, span('hub-name', s.title || hostOf(s.url)));
      b.addEventListener('click', () => (hubEditing ? removeShortcut(s) : openLink(s.url)));
      if (hubEditing) {
        const x = span('hub-x', '×');
        x.setAttribute('aria-hidden', 'true');
        b.append(x);
      }
      li.append(b);
      ul.append(li);
    }
    const li = document.createElement('li');
    li.className = 'hub-cell';
    const add = document.createElement('button');
    add.type = 'button';
    add.className = 'hub-tile hub-tile-add';
    add.setAttribute('aria-label', 'Add a shortcut');
    const plus = span('hub-icon', '+');
    plus.setAttribute('aria-hidden', 'true');
    add.append(plus, span('hub-name', 'Add'));
    add.addEventListener('click', openAddForm);
    li.append(add);
    ul.append(li);
  }

  function openAddForm() {
    if (hubEditing) setEditing(false);
    $('hub-add').hidden = false;
    $('hub-add-msg').textContent = ''; $('hub-add-msg').className = 'hub-msg';
    setTimeout(() => $('hub-add-title').focus(), 30);
  }
  function closeAddForm() {
    $('hub-add').hidden = true;
    $('hub-add-title').value = ''; $('hub-add-url').value = '';
  }
  async function saveShortcut() {
    const title = $('hub-add-title').value.trim();
    const url = $('hub-add-url').value.trim();
    const msg = $('hub-add-msg');
    if (!url) { msg.textContent = 'Enter a link.'; msg.className = 'hub-msg bad'; return; }
    if (!online()) { msg.textContent = 'Lumi is offline. Shortcuts are saved on her PC.'; msg.className = 'hub-msg bad'; return; }
    $('hub-add-save').disabled = true;
    try {
      const r = await req('shortcut_add', { title, url });
      if (!r.ok) throw new Error(r.error || 'not saved');
      setShortcuts(r.shortcuts);
      closeAddForm();
      notice(`Added ${r.shortcut.title}`, 'ok');
    } catch (e) {
      msg.textContent = (e && e.message) || String(e); msg.className = 'hub-msg bad';
    } finally {
      $('hub-add-save').disabled = false;
    }
  }
  async function removeShortcut(s) {
    if (!online()) return notice('Lumi is offline — shortcuts are changed on her PC', 'warn');
    try {
      const r = await req('shortcut_delete', { sid: s.id });
      if (r.shortcuts) setShortcuts(r.shortcuts);
      if (!r.ok) throw new Error(r.error || 'not removed');
      notice(`Removed ${s.title}`, 'ok');
    } catch (e) {
      notice(`Couldn't remove it: ${(e && e.message) || e}`, 'error');
    }
  }
  function setEditing(on) {
    hubEditing = !!on;
    $('hub-edit').textContent = hubEditing ? 'Done' : 'Edit';
    $('hub-edit').setAttribute('aria-pressed', String(hubEditing));
    renderGrid();
  }

  // Quick notes. The kind shown is a guess (the server makes the same one);
  // a "hw:" / "buy:" / "idea:" prefix picks it outright.
  function guessKind(t) {
    const m = /^\s*(idea|hw|homework|todo|grocery|groceries|buy|shopping)\s*[:-]/i.exec(t);
    if (m) { const w = m[1].toLowerCase(); return w === 'idea' ? 'idea' : ['hw', 'homework', 'todo'].includes(w) ? 'homework' : 'grocery'; }
    if (/\b(homework|hw|assignment|essay|quiz|exam|midterm|final|lab \d+|due|canvas|chapter|problem set|pset|study|project)\b/i.test(t)) return 'homework';
    if (/\b(buy|grocer(y|ies)|milk|eggs|bread|rice|chicken|beef|fruit|veggies|vegetables|cheese|butter|coffee|snacks|toilet paper|shopping list|pick up)\b/i.test(t)) return 'grocery';
    return 'idea';
  }
  function showKind() {
    const k = guessKind($('hub-note-input').value);
    const el = $('hub-note-kind');
    el.dataset.kind = k; el.textContent = NOTE_LABEL[k];
  }
  async function sendNote(text) {
    const r = await req('quick_note', { text }, 30000);
    if (!r.ok) throw new Error(r.error || 'not saved');
    return r.kind;
  }
  async function submitNote() {
    const input = $('hub-note-input'), btn = $('hub-note-send');
    const text = input.value.trim();
    if (!text || btn.disabled) return;
    if (!online()) {
      writeJson(NOTES_PENDING_KEY, [...readJson(NOTES_PENDING_KEY, []), { text, at: Date.now() }]);
      input.value = ''; showKind();
      return notice('Lumi is offline — saved here, sending when she\'s back', 'warn');
    }
    btn.disabled = true;
    try {
      const kind = await sendNote(text);
      input.value = ''; showKind();
      notice(`Saved to Lumi's memory · ${NOTE_LABEL[kind] || 'Note'}`, 'ok');
    } catch (e) {
      notice(`Couldn't save: ${(e && e.message) || e}`, 'error');
    } finally {
      btn.disabled = false;
    }
  }
  let flushingNotes = false;
  async function flushNotes() {
    if (flushingNotes) return;
    let list = readJson(NOTES_PENDING_KEY, []);
    if (!Array.isArray(list) || !list.length) return;
    flushingNotes = true;
    let ok = 0;
    try {
      while (list.length && online()) {
        try { await sendNote(String(list[0].text || '')); ok++; } catch (e) {
          if (!online() || /offline|timeout/.test(String(e && e.message))) break;
        }
        list = list.slice(1);
        if (list.length) writeJson(NOTES_PENDING_KEY, list); else localStorage.removeItem(NOTES_PENDING_KEY);
      }
    } finally {
      flushingNotes = false;
    }
    if (ok) notice(`Saved ${ok} note${ok === 1 ? '' : 's'} from while Lumi was offline`, 'ok');
  }

  // Daily checklist
  const checkItems = () => {
    const v = readJson(CHECK_ITEMS_KEY, null);
    return Array.isArray(v) ? v : DEFAULT_CHECKS.map((text, i) => ({ id: `d${i}`, text }));
  };
  const doneKey = () => CHECK_DONE_PREFIX + ymd(new Date());
  const doneSet = () => new Set(readJson(doneKey(), []));
  function pruneCheckDays() {
    const keep = new Set([...Array(7)].map((_, i) => CHECK_DONE_PREFIX + ymd(addDays(new Date(), -i))));
    try {
      for (let i = localStorage.length - 1; i >= 0; i--) {
        const k = localStorage.key(i);
        if (k && k.startsWith(CHECK_DONE_PREFIX) && !keep.has(k)) localStorage.removeItem(k);
      }
    } catch (_) {}
  }
  // Today's Google events and tasks come from Lumi (modules/workspace_hub.py checklist) and go above the
  // island's own items. Titles stay in memory here, never in localStorage.
  let google = { items: [], reconnect: [] };
  function showGoogle(r) {
    if (r.error) { if (r.code === 'not_connected' || r.code === 'remote') google = { items: [], reconnect: [] }; }
    else google = { items: r.items || [], reconnect: r.reconnect || [] };
    renderChecks();
  }
  async function loadChecklist(refresh) {
    if (!online()) return;
    try { showGoogle(await req('get_checklist', { refresh: !!refresh }, 30000)); } catch (_) { /* keep what it showed */ }
  }
  async function toggleGoogle(item, on) {
    item.done = on;                                   // shown at once, put back if the write fails
    renderChecks();
    try {
      const r = await req('set_check', { key: item.key, done: on }, 30000);
      if (r.error) throw new Error(r.error);
      showGoogle(r);
    } catch (e) {
      item.done = !on;
      renderChecks();
      notice(`Couldn't save that: ${(e && e.message) || e}`, 'error');
    }
  }
  const checkTime = (i) => (i.kind === 'event' && !i.all_day
    ? `${new Date(i.start).toLocaleTimeString([], { hour: 'numeric', minute: '2-digit' })} ` : '');
  $('hub-reconnect').addEventListener('click', () => openLink('http://127.0.0.1:5000/#/home'));  // sign-in is a web page

  function renderChecks() {
    const ticked = doneSet();
    const items = [...google.items.map((i) => ({ id: i.key, text: checkTime(i) + i.title, google: i })), ...checkItems()];
    const done = new Set(items.filter((it) => (it.google ? it.google.done : ticked.has(it.id))).map((it) => it.id));
    $('hub-reconnect').hidden = !google.reconnect.length;
    const ul = $('hub-list');
    ul.textContent = '';
    $('hub-more').hidden = items.length <= CHECKS_SHOWN;
    $('hub-more').textContent = checksAll ? 'Show less' : `View all (${items.length})`;
    $('hub-more').setAttribute('aria-expanded', String(checksAll));
    for (const it of checksAll ? items : items.slice(0, CHECKS_SHOWN)) {
      const li = document.createElement('li');
      li.className = `hub-check${done.has(it.id) ? ' done' : ''}`;
      const label = document.createElement('label');
      const box = Object.assign(document.createElement('input'), { type: 'checkbox', checked: done.has(it.id) });
      box.addEventListener('change', () => (it.google ? toggleGoogle(it.google, box.checked) : toggleCheck(it.id, box.checked)));
      label.title = it.text;                          // the card is half width
      label.append(box, span('hub-check-text', it.text));
      const del = Object.assign(document.createElement('button'), { type: 'button', className: 'hub-check-del', textContent: '×' });
      del.setAttribute('aria-label', `Remove "${it.text}" from the list`);
      del.addEventListener('click', () => removeCheck(it.id));
      li.append(label);
      if (!it.google) li.append(del);                  // Google's items are removed at Google
      ul.append(li);
    }
    const n = items.filter((it) => done.has(it.id)).length;
    $('hub-progress').textContent = items.length ? `${n}/${items.length}` : 'empty';
    $('hub-meter').style.width = items.length ? `${Math.round((n / items.length) * 100)}%` : '0';
    $('hub-progress').classList.toggle('all', !!items.length && n === items.length);
  }
  function toggleCheck(id, on) {
    const d = doneSet();
    if (on) d.add(id); else d.delete(id);
    writeJson(doneKey(), [...d]);
    renderChecks();
  }
  function removeCheck(id) {
    writeJson(CHECK_ITEMS_KEY, checkItems().filter((it) => it.id !== id));
    renderChecks();
  }
  function addCheck(text) {
    const t = text.replace(/\s+/g, ' ').trim().slice(0, 80);
    if (!t) return;
    writeJson(CHECK_ITEMS_KEY, [...checkItems(), { id: `c${Date.now().toString(36)}`, text: t }]);
    checksAll = true;                                 // show what was just added
    renderChecks();
  }

  function greeting() {
    const h = new Date().getHours();
    return h < 5 ? 'Up late' : h < 12 ? 'Good morning' : h < 17 ? 'Good afternoon' : 'Good evening';
  }
  function renderHub() {
    $('hub-hello').textContent = greeting();
    renderGrid();
    renderChecks();
  }

  // "Open in Lumi": the web app's main pages, on her PC only (like Master Duel's full page).
  document.querySelectorAll('[data-web]').forEach((b) => b.addEventListener('click', () => (remote
    ? notice('Lumi’s web app only opens on her PC', 'warn')
    : openLink(`http://127.0.0.1:5000/#/${b.dataset.web}`))));
  $('next-cal').addEventListener('click', () => openApp('calendar'));
  $('hub-more').addEventListener('click', () => { checksAll = !checksAll; renderChecks(); });
  // Shortcuts and Unread start folded and stay how you left them.
  document.querySelectorAll('#app-home details.fold').forEach((d) => {
    d.open = store.get(`lumi-island-${d.id}`, '') === '1';
    d.addEventListener('toggle', () => store.set(`lumi-island-${d.id}`, d.open ? '1' : ''));
  });
  $('hub-edit').addEventListener('click', () => setEditing(!hubEditing));
  $('hub-add').addEventListener('submit', (e) => { e.preventDefault(); saveShortcut(); });
  $('hub-add-cancel').addEventListener('click', closeAddForm);
  $('hub-add').addEventListener('keydown', (e) => { if (e.key === 'Escape') { e.stopPropagation(); closeAddForm(); } });
  $('hub-note').addEventListener('submit', (e) => { e.preventDefault(); submitNote(); });
  $('hub-note-input').addEventListener('input', showKind);
  $('hub-check-add').addEventListener('submit', (e) => {
    e.preventDefault();
    addCheck($('hub-check-input').value);
    $('hub-check-input').value = '';
  });
  pruneCheckDays();

  // ── Media: a watch-style player ────────────────────────────────
  // Backend: modules/media_bridge.py (Spotify only). State is PUSHED (media_state) while this tab is open; a
  // media_get every 15 s keeps the bridge polling. Progress is drawn locally
  // between pushes. Three panes: Library | Now playing | Up next, moved with the
  // dots, ←/→, a sideways scroll or a swipe. The mouse wheel over the island is
  // the volume crown. Gaming Mode (data-gaming) drops the blur and animations.
  const RING = 2 * Math.PI * 56;
  let mx = { state: null, art: '', view: 1, shelf: 'playlists', lib: null, heartbeat: null, tick: null,
             volPending: 0, volTimer: null, volShowTimer: null, searchTimer: null };

  const msClock = (ms) => { const s = Math.max(0, Math.floor((ms || 0) / 1000)); return `${Math.floor(s / 60)}:${pad(s % 60)}`; };
  const svgUse = (d) => `<svg viewBox="0 0 24 24" aria-hidden="true">${d}</svg>`;
  const PLAY_D = '<path d="M7 4v16l13-8z"/>', PAUSE_D = '<path d="M6 4h4v16H6zM14 4h4v16h-4z"/>';

  function mediaOpen() {
    mediaHeartbeat();
    clearInterval(mx.heartbeat);
    mx.heartbeat = setInterval(mediaHeartbeat, 15000);
    clearInterval(mx.tick);
    mx.tick = setInterval(drawProgress, 1000);
    mediaView(mx.view, true);
  }
  function mediaClose() {
    clearInterval(mx.heartbeat); mx.heartbeat = null;
    clearInterval(mx.tick); mx.tick = null;
  }
  async function mediaHeartbeat() {
    if (!online()) return drawMedia();
    try { const r = await req('media_get'); if (r.ok !== false) setMedia(r.state); } catch (_) { /* pushes still arrive */ }
  }

  function setMedia(st) {
    if (!st) return;
    if (st.art !== undefined) mx.art = st.art || '';
    mx.state = { ...st, _recv: Date.now() };
    drawMedia();
  }

  function mxMsg(text, bad) {
    const m = $('mx-msg');
    m.textContent = text || '';
    m.classList.toggle('bad', !!bad);
    clearTimeout(mxMsg.t);
    if (text) mxMsg.t = setTimeout(() => { m.textContent = ''; }, 4000);
  }

  function drawMedia() {
    const st = mx.state;
    const has = !!(st && st.source);
    const art = $('mx-art');
    const imgOk = has && /^data:image\/(png|jpeg);base64,/.test(mx.art);
    art.replaceChildren();
    if (imgOk) { const img = document.createElement('img'); img.src = mx.art; img.alt = ''; art.append(img); }
    else art.innerHTML = svgUse('<path d="M9 18V5l12-2v13"/><circle cx="6" cy="18" r="3"/><circle cx="18" cy="16" r="3"/>');
    $('mx-bg').style.backgroundImage = imgOk ? `url("${mx.art}")` : 'none';
    $('mx-title').textContent = has ? st.title || 'Unknown' : (online() ? 'Nothing playing' : 'Lumi is offline');
    $('mx-artist').textContent = has ? [st.artists, st.album].filter(Boolean).join(' · ') : '';
    const sp = (st && st.spotify) || {};
    $('mx-src').textContent = !has ? (sp.connected ? 'Spotify · nothing playing' : 'Connect Spotify in Lumi’s Settings')
      : `${st.app || 'Media'}${st.device ? ' · ' + st.device : ''}`;
    // ticker: scroll only when the title doesn't fit
    const tk = $('mx-ticker'), title = $('mx-title');
    requestAnimationFrame(() => tk.classList.toggle('scroll', title.scrollWidth > tk.clientWidth + 4));

    const can = (st && st.can) || {};
    const playing = has && st.playing;
    $('mx-play').innerHTML = svgUse(playing ? PAUSE_D : PLAY_D);
    $('mx-play').setAttribute('aria-label', playing ? 'Pause' : 'Play');
    for (const [id, ok] of [['mx-play', can.control], ['mx-prev', can.prev && can.control], ['mx-next', can.next && can.control],
                            ['mx-shuffle', can.shuffle], ['mx-repeat', can.repeat], ['mx-like', can.like]]) {
      $(id).disabled = !ok;
    }
    $('mx-shuffle').setAttribute('aria-pressed', String(!!(st && st.shuffle)));
    const rep = (st && st.repeat) || 'off';
    $('mx-repeat').setAttribute('aria-pressed', String(rep !== 'off'));
    $('mx-repeat-one').hidden = rep !== 'track';
    $('mx-like').setAttribute('aria-pressed', String(!!(st && st.liked)));
    $('mx-like').textContent = st && st.liked ? '✓' : '+';
    $('mx-like').title = st && st.liked ? 'In your Liked Songs' : 'Save to Liked Songs';
    const vol = st && st.volume;
    $('mx-volnum').textContent = vol == null ? '—' : `${vol}%`;
    const vr = $('mx-volrange');
    vr.disabled = vol == null;
    if (vol != null && !mx.volDrag) { vr.value = vol; vr.style.setProperty('--p', `${vol}%`); }
    island.classList.toggle('mx-playing', !!playing && st.source === 'spotify');   // the record spins for music, not a video thumbnail
    drawProgress();
    if (sp.needs_reconnect && !mxMsg.shownReconnect) {
      mxMsg.shownReconnect = true;
      mxMsg('Reconnect Spotify in Settings → Connections to use Liked Songs and podcasts.');
    }
  }

  function drawProgress() {
    const st = mx.state;
    const ring = $('mx-ring');
    $('app-media').classList.toggle('mx-live', !!(st && st.source && !st.duration_ms));
    if (!st || !st.duration_ms) {
      ring.style.strokeDashoffset = String(RING);
      $('mx-pos').textContent = st && st.source && !st.duration_ms ? 'Live' : '0:00';
      $('mx-dur').textContent = st && st.duration_ms ? msClock(st.duration_ms) : '';
      return;
    }
    const pos = Math.min(st.duration_ms, st.progress_ms + (st.playing ? Date.now() - st._recv : 0));
    ring.style.strokeDasharray = String(RING);
    ring.style.strokeDashoffset = String(RING * (1 - pos / st.duration_ms));
    $('mx-pos').textContent = msClock(pos);
    $('mx-dur').textContent = msClock(st.duration_ms);
  }

  async function mediaCmd(action, value) {
    if (!online()) return mxMsg('Lumi is offline.', true);
    try {
      const r = await req('media_cmd', { action, value }, 20000);
      if (r.ok === false) throw new Error(r.error || 'That didn’t work.');
      setMedia(r.state);
      if (r.message) mxMsg(r.message);
      return true;
    } catch (e) { mxMsg(e.message, true); return false; }
  }

  // views
  function mediaView(i, instant) {
    mx.view = Math.max(0, Math.min(2, i));
    const views = $('mx-views');
    views.classList.toggle('instant', !!instant);
    views.style.transform = `translateX(${-mx.view * 100 / 3}%)`;
    document.querySelectorAll('.mx-dot').forEach((d) => {
      const on = +d.dataset.view === mx.view;
      d.classList.toggle('on', on); d.setAttribute('aria-selected', String(on));
    });
    document.querySelectorAll('.mx-pane').forEach((p, n) => { p.inert = n !== mx.view; });
    if (mx.view === 0) loadLibrary();
    if (mx.view === 2) loadUpNext();
  }

  function row(item, actions) {
    const li = document.createElement('li');
    li.className = 'mx-row';
    const art = document.createElement('span');
    art.className = 'mx-row-art';
    art.textContent = (item.title || '?').trim().charAt(0).toUpperCase();
    const text = document.createElement('span');
    text.className = 'mx-row-text';
    text.append(span('mx-row-title', item.title || ''), span('mx-row-sub', item.subtitle || item.kind || ''));
    li.append(art, text);
    for (const [label, glyph, fn] of actions) {
      const b = document.createElement('button');
      b.type = 'button'; b.className = 'mx-row-btn'; b.textContent = glyph;
      b.setAttribute('aria-label', `${label}: ${item.title}`); b.title = label;
      b.addEventListener('click', fn);
      li.append(b);
    }
    return li;
  }
  function emptyLine(ul, text) { ul.replaceChildren(li('mx-empty', text)); }

  async function loadLibrary() {
    const ul = $('mx-lib-list');
    if (!online()) return emptyLine(ul, 'Lumi is offline.');
    const q = $('mx-search').value.trim();
    if (mx.shelf === 'karaoke' && !q) {
      drawKaraokeShelf();
      return req('stage_get').then(stageSync).catch(() => {});
    }
    if (!mx.lib || q) emptyLine(ul, q ? 'Searching…' : 'Loading your library…');
    try {
      const r = await req('media_library', { q }, 20000);
      if (r.ok === false) throw new Error(r.error);
      if (!r.connected) return emptyLine(ul, 'Connect Spotify in Lumi’s Settings → Connections to browse your library.');
      if (!q) mx.lib = r;
      drawLibrary(q ? r.results : null);
    } catch (e) { emptyLine(ul, `Couldn’t load: ${e.message}`); }
  }
  function drawLibrary(results) {
    if (!results && mx.shelf === 'karaoke') return loadLibrary();
    const ul = $('mx-lib-list');
    const items = results || (mx.lib && mx.lib[mx.shelf]) || [];
    ul.replaceChildren();
    if (!results && mx.shelf === 'liked' && items.length) {
      const all = row({ title: 'Play Liked Songs', subtitle: `${items.length} recent saves`, kind: 'playlist' },
        [['Play', '▶', () => mediaCmd('play_liked')]]);
      all.classList.add('mx-row-feature');
      ul.append(all);
    }
    for (const it of items) {
      const acts = [['Play', '▶', async () => { if (await mediaCmd('play_uri', it.uri)) mediaView(1); }]];
      if (it.kind === 'track' || it.kind === 'episode') acts.push(['Add to queue', '+', () => mediaCmd('queue_uri', it.uri)]);
      ul.append(row(it, acts));
    }
    if (!ul.children.length) emptyLine(ul, results ? 'No matches.' : 'Nothing here yet.');
  }

  async function loadUpNext() {
    const qu = $('mx-queue'), dv = $('mx-devices');
    if (!online()) { emptyLine(qu, 'Lumi is offline.'); dv.replaceChildren(); return; }
    emptyLine(qu, 'Loading…');
    try {
      const r = await req('media_next', {}, 20000);
      if (r.ok === false) throw new Error(r.error);
      if (!r.connected) { emptyLine(qu, 'Spotify isn’t connected.'); dv.replaceChildren(); return; }
      qu.replaceChildren();
      for (const it of (r.queue || []).slice(0, 20)) {
        qu.append(row(it, [['Play now', '▶', async () => { if (await mediaCmd('play_uri', it.uri)) { mediaView(1); } }]]));
      }
      if (!qu.children.length) emptyLine(qu, r.queue_error ? `Couldn’t read the queue: ${r.queue_error}` : 'Nothing queued. Add songs from the library.');
      dv.replaceChildren();
      for (const d of r.devices || []) {
        const item = row({ title: d.name, subtitle: d.active ? `${d.type} · playing here` : d.type, kind: 'device' },
          d.active ? [] : [['Play on this device', '⇄', async () => { if (await mediaCmd('transfer', d.id)) loadUpNext(); }]]);
        if (d.active) item.classList.add('mx-row-feature');
        dv.append(item);
      }
      if (!dv.children.length) emptyLine(dv, 'Open Spotify on a device to see it here.');
    } catch (e) { emptyLine(qu, `Couldn’t load: ${e.message}`); }
  }

  // volume crown: the wheel anywhere on the island, summed so a fast spin is one request
  function showVolBubble(v) {
    const b = $('mx-vol');
    b.textContent = `${v}%`;
    b.classList.add('on');
    clearTimeout(mx.volShowTimer);
    mx.volShowTimer = setTimeout(() => b.classList.remove('on'), 900);
  }
  island.addEventListener('wheel', (e) => {
    if (app !== 'media' || state !== 'open' || mx.view !== 1) return;
    if (Math.abs(e.deltaX) > Math.abs(e.deltaY)) return;       // sideways: the pane swipe below
    const st = mx.state;
    if (!st || st.volume == null) return;
    e.preventDefault();
    mx.volPending += e.deltaY < 0 ? 5 : -5;
    const target = Math.max(0, Math.min(100, st.volume + mx.volPending));
    showVolBubble(target);
    const vr = $('mx-volrange'); vr.value = target; vr.style.setProperty('--p', `${target}%`); $('mx-volnum').textContent = `${target}%`;
    clearTimeout(mx.volTimer);
    mx.volTimer = setTimeout(async () => {
      mx.volPending = 0;
      await mediaCmd('volume', String(target));
    }, 180);
  }, { passive: false });
  $('mx-volrange').addEventListener('input', (e) => {
    const vr = e.target, v = +vr.value;
    mx.volDrag = true;
    vr.style.setProperty('--p', `${v}%`); $('mx-volnum').textContent = `${v}%`;
    clearTimeout(mx.volTimer);
    mx.volTimer = setTimeout(async () => { await mediaCmd('volume', String(v)); mx.volDrag = false; }, 180);
  });

  // sideways scroll / swipe between panes
  let swipeX = null, swipeLock = 0;
  $('mx-views').addEventListener('wheel', (e) => {
    if (Math.abs(e.deltaX) <= Math.abs(e.deltaY) || Math.abs(e.deltaX) < 12 || Date.now() < swipeLock) return;
    e.preventDefault();
    swipeLock = Date.now() + 450;
    mediaView(mx.view + (e.deltaX > 0 ? 1 : -1));
  }, { passive: false });
  $('mx-views').addEventListener('pointerdown', (e) => { if (e.target.closest('button, input')) return; swipeX = e.clientX; });
  window.addEventListener('pointerup', (e) => {
    if (swipeX == null) return;
    const dx = e.clientX - swipeX; swipeX = null;
    if (Math.abs(dx) > 50) mediaView(mx.view + (dx < 0 ? 1 : -1));
  });
  $('app-media').addEventListener('keydown', (e) => {
    if (e.target.matches('input')) return;
    if (e.key === 'ArrowRight') { e.preventDefault(); mediaView(mx.view + 1); }
    else if (e.key === 'ArrowLeft') { e.preventDefault(); mediaView(mx.view - 1); }
    else if (e.key === ' ' && mx.view === 1 && !e.target.matches('button')) { e.preventDefault(); mediaCmd('toggle'); }
  });
  document.querySelectorAll('.mx-dot').forEach((d) => d.addEventListener('click', () => mediaView(+d.dataset.view)));
  $('mx-play').addEventListener('click', () => mediaCmd('toggle'));
  $('mx-prev').addEventListener('click', () => mediaCmd('previous'));
  $('mx-next').addEventListener('click', () => mediaCmd('next'));
  $('mx-shuffle').addEventListener('click', () => mediaCmd('shuffle'));
  $('mx-repeat').addEventListener('click', () => mediaCmd('repeat'));
  $('mx-like').addEventListener('click', () => mediaCmd('like'));
  document.querySelectorAll('.mx-chip').forEach((c) => c.addEventListener('click', () => {
    mx.shelf = c.dataset.shelf;
    document.querySelectorAll('.mx-chip').forEach((o) => { o.classList.toggle('on', o === c); o.setAttribute('aria-selected', String(o === c)); });
    $('mx-search').value = '';
    if (mx.lib) drawLibrary(); else loadLibrary();
  }));
  $('mx-search').addEventListener('input', () => {
    clearTimeout(mx.searchTimer);
    mx.searchTimer = setTimeout(() => { if ($('mx-search').value.trim()) loadLibrary(); else drawLibrary(); }, 400);
  });
  drawMedia();

  // ── Go ─────────────────────────────────────────────────────────
  setApp('home');
  drawCal();
  renderHome();
  render();
  fit(WIN_W, SIZES.hidden[1]);
  connect();
})();
