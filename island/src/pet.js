// The desktop pet (pet.html). It has no socket of its own: the island page
// (island.js) sends it "pet-state" {state, tool} from Lumi's lumi_status, and
// main.rs sends "pet-moving" / "pet-arrived" around each glide.
(() => {
  'use strict';
  const $ = (id) => document.getElementById(id);
  const pet = $('pet');
  const SVG = (body) => `<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round">${body}</svg>`;
  // One icon per tool kind (modules/tool_status.py KINDS); a wrench for the rest.
  const ICONS = {
    thinking: SVG('<path d="M12 3v18M4.2 7.5l15.6 9M4.2 16.5l15.6-9"/>'),
    search: SVG('<circle cx="11" cy="11" r="6.5"/><path d="M16 16l4.5 4.5"/>'),
    browser: SVG('<circle cx="12" cy="12" r="9"/><path d="M3 12h18M12 3a14 14 0 0 1 0 18M12 3a14 14 0 0 0 0 18"/>'),
    music: SVG('<path d="M9 18V5l11-2v13"/><circle cx="6.5" cy="18" r="2.5"/><circle cx="17.5" cy="16" r="2.5"/>'),
    memory: SVG('<path d="M12 3l1.8 4.6L18.5 9l-4.7 1.4L12 15l-1.8-4.6L5.5 9l4.7-1.4z"/><path d="M18 15l.8 2 2 .8-2 .8-.8 2-.8-2-2-.8 2-.8z"/>'),
    library: SVG('<path d="M4 4h5v16H4zM10 4h5v16h-5zM16 5l4 1-3 14-4-1"/>'),
    file: SVG('<path d="M14 3H6v18h12V7z"/><path d="M14 3v4h4"/>'),
    terminal: SVG('<rect x="3" y="4" width="18" height="16" rx="2"/><path d="M7 9l3 3-3 3M13 15h4"/>'),
    code: SVG('<path d="M8 7l-5 5 5 5M16 7l5 5-5 5"/>'),
    calendar: SVG('<rect x="3" y="5" width="18" height="16" rx="2"/><path d="M3 10h18M8 3v4M16 3v4"/>'),
    mail: SVG('<rect x="3" y="5" width="18" height="14" rx="2"/><path d="M3 7l9 6 9-6"/>'),
    math: SVG('<path d="M5 8h6M8 5v6M14 8h5M5 17h6M14 15h5M14 19h5"/>'),
    screen: SVG('<rect x="3" y="4" width="18" height="12" rx="2"/><path d="M8 20h8M12 16v4"/>'),
    timer: SVG('<circle cx="12" cy="13" r="8"/><path d="M12 9v4l2.5 2M9 2h6"/>'),
    task: SVG('<rect x="4" y="4" width="16" height="16" rx="3"/><path d="M8 12l3 3 5-6"/>'),
    game: SVG('<path d="M6 8h12a4 4 0 0 1 4 4v1a3 3 0 0 1-5.4 1.8L15 13H9l-1.6 1.8A3 3 0 0 1 2 13v-1a4 4 0 0 1 4-4z"/><path d="M7 11v3M5.5 12.5h3"/>'),
    avatar: SVG('<circle cx="12" cy="8" r="4"/><path d="M4 21a8 8 0 0 1 16 0"/>'),
    jobs: SVG('<rect x="3" y="7" width="18" height="13" rx="2"/><path d="M9 7V5h6v2"/>'),
    sports: SVG('<circle cx="12" cy="12" r="9"/><path d="M12 7l4 3-1.5 5h-5L8 10z"/>'),
    tool: SVG('<path d="M14.7 6.3a4 4 0 0 0-5.4 5.4L3 18l3 3 6.3-6.3a4 4 0 0 0 5.4-5.4l-2.6 2.6-2.4-2.4z"/>'),
    failed: SVG('<path d="M12 3l10 18H2z"/><path d="M12 10v5M12 18v.5"/>'),
    pin: SVG('<path d="M12 21s-6-5.5-6-11a6 6 0 0 1 12 0c0 5.5-6 11-6 11z"/><circle cx="12" cy="10" r="2.2"/>'),
    roam: SVG('<path d="M4 12h16M14 6l6 6-6 6"/>'),
    cheer: SVG('<circle cx="12" cy="12" r="9"/><path d="M8 12.5l2.7 2.7L16 9.5"/>'),
  };
  const REACT_MS = 5000;     // how long a reaction to a terminal command stays up
  const MIN_SHOW_MS = 700;   // a quick tool still shows long enough to read

  let shownAt = 0, pendingTimer = null;
  let lastState = { state: 'idle' };
  let reactUntil = 0, reactTimer = null;
  // Lux on (modules/shadow.py): the pet is her, with her own stickers and lines.
  let lux = false, faceName = 'happy';
  let chatLux = false, voiceLux = false;   // chatLux: what pet-shadow last said; voiceLux: Duo speaker override
  const LUX_FACES = { wave: 'greeting' };   // her greeting sticker is the wave
  const SEASON_FACES = { happy: 'idle', wave: 'waving', thinking: 'thinking', curious: 'curious', laughing: 'laughing', smug: 'smug', annoyed: 'annoyed' };
  window.addEventListener('island-season', () => setFace(faceName));
  $('face').addEventListener('error', () => {
    const src = $('face').getAttribute('src');
    if (src.startsWith('seasonal/') && window.IslandSeason) window.IslandSeason.fail(src);     // her sticker again: island-season calls setFace
  });
  function setFace(name) {
    faceName = name;
    const img = $('face');
    const voice = pet.dataset.voice;
    const listening = name === 'happy'
      && (voice === 'listening' || voice === 'user_speaking')
      && !pet.classList.contains('busy');
    const fallback = lux ? `stickers/lux-${LUX_FACES[name] || name}.webp` : `stickers/${name}.webp`;
    const usual = listening ? `stickers/pet-${lux ? 'lux' : 'lumi'}-listening.webp` : fallback;
    // A seasonal look has its own picture for a few of these (seasonal_island.js); the others stay her stickers.
    // One that isn't there (Lumi's wave) stays her sticker too.
    const pose = listening ? 'listening' : SEASON_FACES[name];
    const src = (pose && window.IslandSeason && window.IslandSeason.pet(lux ? 'lux' : 'lumi', pose)) || usual;
    if (img.getAttribute('src') !== src) img.src = src;
    img.alt = lux ? 'Lux' : 'Lumi';
  }
  let heardLux = false;   // the first message just says who is on: no swap animation or bubble
  // quiet: a Duo hand-over (one sister finished, the other's turn): the swap, no bubble.
  function setLux(on, quiet) {
    const first = !heardLux;
    heardLux = true;
    if (on === lux) return;
    lux = on;
    pet.classList.toggle('lux', lux);
    setFace(faceName);
    if (first) return;
    pet.classList.remove('swap'); void pet.offsetWidth; pet.classList.add('swap');
    if (!quiet) show('note', '', lux ? 'smug' : 'happy', ICONS.roam, lux ? 'My turn now' : 'I\u2019m back');
  }

  // A command failed in your terminal. Drier the more in a row; she always
  // says which program and, when known, the exit code (so it isn't colour only).
  function react(r) {
    if (r.kind === 'recovered') return cheer(r);
    const streak = Math.max(1, Number(r.streak) || 1);
    const prog = String(r.program || '').slice(0, 32) || 'That';
    const code = Number.isInteger(r.exit) ? ` (exit ${r.exit})` : '';
    const line = lux
      ? (streak >= 3 ? `${streak} in a row. I'm telling.` : streak === 2 ? `${prog} again${code}? lol` : `${prog} failed${code}, ha`)
      : (streak >= 3 ? `${streak} in a row. Breathe.` : streak === 2 ? `${prog} again${code}?` : `${prog} failed${code}`);
    const face = streak >= 3 ? 'annoyed' : streak === 2 ? 'smug' : 'curious';
    clearTimeout(pendingTimer); clearTimeout(reactTimer);
    show('react', 'shake', face, ICONS.failed, line);
  }

  // The program that kept failing just worked. Bigger the more tries it took.
  function cheer(r) {
    const tries = Math.max(1, Number(r.tries) || 1);
    const prog = String(r.program || '').slice(0, 32) || 'It';
    const line = lux
      ? (tries >= 3 ? `Finally. I helped.` : `${prog} works. Obviously.`)
      : (tries >= 3 ? `Finally! ${prog} passed` : tries === 2 ? `${prog} works now!` : `${prog} passed!`);
    show('cheer', 'hop', tries >= 3 ? 'laughing' : 'happy', ICONS.cheer, line);
  }

  function show(state, motion, face, icon, line) {
    clearTimeout(pendingTimer); clearTimeout(reactTimer);
    pet.dataset.state = state;
    pet.classList.add('busy');
    pet.classList.remove('shake', 'hop'); void pet.offsetWidth; if (motion) pet.classList.add(motion);
    setFace(face);
    $('ico').innerHTML = icon;
    $('lbl').textContent = line;
    reactUntil = Date.now() + REACT_MS;
    reactTimer = setTimeout(() => { reactUntil = 0; pet.classList.remove('shake', 'hop'); apply(lastState); }, REACT_MS);
  }

  function apply(st) {
    const state = st && st.state ? st.state : 'idle';
    const busy = state === 'thinking' || state === 'tool_use';
    pet.dataset.state = state;
    pet.classList.toggle('busy', busy);
    setFace(busy ? 'thinking' : 'happy');
    if (!busy) { $('lbl').textContent = ''; return; }   // the bubble fades out
    const tool = state === 'tool_use' && st.tool ? st.tool : null;
    $('ico').innerHTML = tool ? (ICONS[tool.kind] || ICONS.tool) : ICONS.thinking;
    $('lbl').textContent = tool ? `${tool.label}…` : 'Thinking…';
    shownAt = Date.now();
  }

  function onState(st) {
    lastState = st || { state: 'idle' };
    if (Date.now() < reactUntil) return;          // the reaction finishes first, then this shows
    clearTimeout(pendingTimer);
    const wait = MIN_SHOW_MS - (Date.now() - shownAt);
    if (pet.classList.contains('busy') && wait > 0) pendingTimer = setTimeout(() => apply(st), wait);
    else apply(st);
  }

  // ── Voice (voice_session.py via island.js "pet-voice") ──────────
  // --lvl follows the real level: playback while she speaks, mic while you do. The
  // loop only runs while the level is non-zero or still settling; no idle loop.
  const MUTE_ICON = SVG('<rect x="9" y="3" width="6" height="11" rx="3"/><path d="M5 11a7 7 0 0 0 11.5 5.3M19 11a7 7 0 0 1-.6 2.8M12 18v3M3 3l18 18"/>');
  let lvl = 0, lvlTarget = 0, lvlRaf = 0;
  function lvlStep() {
    lvlRaf = 0;
    lvl += (lvlTarget - lvl) * 0.35;
    if (Math.abs(lvlTarget - lvl) < 0.004) lvl = lvlTarget;
    pet.style.setProperty('--lvl', lvl.toFixed(3));
    if (lvl !== lvlTarget || lvl !== 0) lvlRaf = requestAnimationFrame(lvlStep);
  }
  function setLevel(target) {
    lvlTarget = Math.max(0, Math.min(1, Number(target) || 0));
    if (!lvlRaf && (lvl !== lvlTarget)) lvlRaf = requestAnimationFrame(lvlStep);
  }
  let wasMuted = false;
  function onVoice(m) {
    const st = String(m.state || 'inactive');
    const previousVoice = pet.dataset.voice;
    pet.dataset.voice = st;
    const speaking = st === 'assistant_speaking';
    setLevel(speaking ? m.playback_level : st === 'user_speaking' ? m.mic_level : 0);
    // Duo: the sister who is talking wears her face; afterwards the chat-mode flag returns.
    const who = speaking ? String(m.speaker || '') : '';
    voiceLux = who === 'lux' || who === 'shadow';
    const wantLux = who === 'lumi' ? false : (voiceLux || chatLux);
    setLux(wantLux, true);
    if (previousVoice !== st) setFace(faceName);
    const muted = st === 'muted';
    if (muted) {
      show('note', '', faceName, MUTE_ICON, 'Muted');
      clearTimeout(reactTimer); reactUntil = 0;   // stays up while muted
      wasMuted = true;
    } else if (wasMuted) {
      wasMuted = false;
      apply(lastState);                            // the bubble goes back to thinking / tools / nothing
    }
  }

  const ev = window.__TAURI__ && window.__TAURI__.event;
  if (ev) {
    ev.listen('pet-state', (e) => onState(e.payload));
    ev.listen('pet-react', (e) => react(e.payload || {}));
    ev.listen('pet-moving', () => pet.classList.remove('settled'));
    ev.listen('pet-arrived', () => pet.classList.add('settled'));
    ev.listen('pet-shadow', (e) => {   // Lux
      chatLux = !!(e.payload && e.payload.active);
      setLux(voiceLux || chatLux, !!(e.payload && e.payload.quiet));
    });
    ev.listen('pet-voice', (e) => onVoice(e.payload || {}));
  }
  pet.classList.add('settled');
  $('face').addEventListener('animationend', (e) => { if (e.animationName === 'swap') pet.classList.remove('swap'); });

  // ── Moving her yourself ────────────────────────────────────────
  // The window lets clicks through except over her (main.rs checks the cursor
  // against this rectangle). Press and drag her: the OS moves the window, and
  // where you drop her is where she stays (main.rs emits pet-pinned to the
  // island). Double-click her: she goes back to roaming.
  const face = $('face');
  const core = window.__TAURI__ && window.__TAURI__.core;
  function reportHit() {
    const r = face.getBoundingClientRect();
    if (core) core.invoke('pet_hit', { rect: [r.left, r.top, r.right, r.bottom] }).catch(() => {});
  }
  window.addEventListener('resize', reportHit);
  face.addEventListener('load', reportHit);        // a seasonal picture is taller than a sticker
  reportHit();
  // Dragging: past 4 px the window follows the real cursor (moved by Island
  // itself, since this page's screen coordinates go stale once the window moves);
  // letting go pins her there.
  let press = null;
  face.addEventListener('dragstart', (e) => e.preventDefault());   // never drag the picture out as a file
  face.addEventListener('pointerdown', (e) => {
    if (e.button !== 0) return;
    e.preventDefault();
    press = { x: e.screenX, y: e.screenY, dragging: false };
    face.setPointerCapture(e.pointerId);
  });
  face.addEventListener('pointermove', (e) => {
    if (!press || press.dragging) return;
    if (Math.hypot(e.screenX - press.x, e.screenY - press.y) < 4) return;   // a click, not a drag yet
    press.dragging = true;
    pet.classList.add('held');
    if (core) core.invoke('pet_drag_begin').catch(() => {});
  });
  function release() {
    if (press && press.dragging && core) core.invoke('pet_drag_end').catch(() => {});
    press = null;
    pet.classList.remove('held');
  }
  face.addEventListener('pointerup', release);
  // Moving the window under the pointer cancels it and drops capture mid-drag, so
  // once she's being dragged only letting go ends it (Island watches the button).
  face.addEventListener('pointercancel', () => { if (press && !press.dragging) release(); });
  if (ev) ev.listen('pet-dropped', () => { press = null; pet.classList.remove('held'); });
  face.addEventListener('dblclick', () => {
    if (ev) ev.emitTo('island', 'pet-unpin').catch(() => {});
    show('note', '', 'wave', ICONS.roam, 'Back to roaming');
  });
  if (ev) {
    ev.listen('pet-pinned', () => {
      pet.classList.remove('held');
      show('note', '', 'happy', ICONS.pin, 'I’ll stay here');
    });
  }

  // For the browser preview: pet.html?state=tool_use&kind=search&label=Searching%20the%20web
  const q = new URLSearchParams(location.search);
  if (q.get('lux')) { lux = true; pet.classList.add('lux'); setFace(faceName); }
  if (q.get('cheer')) react({ kind: 'recovered', program: q.get('program'), tries: Number(q.get('cheer')) });
  else if (q.get('react')) react({ program: q.get('program'), exit: Number(q.get('exit')), streak: Number(q.get('react')) });
  else if (q.get('state')) onState({ state: q.get('state'), tool: q.get('kind') ? { kind: q.get('kind'), label: q.get('label') || 'Using a tool' } : null });
})();
