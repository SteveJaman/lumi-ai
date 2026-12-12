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
    cheer: SVG('<circle cx="12" cy="12" r="9"/><path d="M8 12.5l2.7 2.7L16 9.5"/>'),
  };
  const REACT_MS = 5000;     // how long a reaction to a terminal command stays up
  const MIN_SHOW_MS = 700;   // a quick tool still shows long enough to read

  let shownAt = 0, pendingTimer = null;
  let lastState = { state: 'idle' };
  let reactUntil = 0, reactTimer = null;

  // A command failed in your terminal. Drier the more in a row; she always
  // says which program and, when known, the exit code (so it isn't colour only).
  function react(r) {
    if (r.kind === 'recovered') return cheer(r);
    const streak = Math.max(1, Number(r.streak) || 1);
    const prog = String(r.program || '').slice(0, 32) || 'That';
    const code = Number.isInteger(r.exit) ? ` (exit ${r.exit})` : '';
    const line = streak >= 3 ? `${streak} in a row. Breathe.`
      : streak === 2 ? `${prog} again${code}?`
      : `${prog} failed${code}`;
    const face = streak >= 3 ? 'annoyed' : streak === 2 ? 'smug' : 'curious';
    clearTimeout(pendingTimer); clearTimeout(reactTimer);
    show('react', 'shake', face, ICONS.failed, line);
  }

  // The program that kept failing just worked. Bigger the more tries it took.
  function cheer(r) {
    const tries = Math.max(1, Number(r.tries) || 1);
    const prog = String(r.program || '').slice(0, 32) || 'It';
    const line = tries >= 3 ? `Finally! ${prog} passed`
      : tries === 2 ? `${prog} works now!`
      : `${prog} passed!`;
    show('cheer', 'hop', tries >= 3 ? 'laughing' : 'happy', ICONS.cheer, line);
  }

  function show(state, motion, face, icon, line) {
    clearTimeout(pendingTimer); clearTimeout(reactTimer);
    pet.dataset.state = state;
    pet.classList.add('busy');
    pet.classList.remove('shake', 'hop'); void pet.offsetWidth; pet.classList.add(motion);
    $('face').src = `stickers/${face}.webp`;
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
    $('face').src = busy ? 'stickers/thinking.webp' : 'stickers/happy.webp';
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

  const ev = window.__TAURI__ && window.__TAURI__.event;
  if (ev) {
    ev.listen('pet-state', (e) => onState(e.payload));
    ev.listen('pet-react', (e) => react(e.payload || {}));
    ev.listen('pet-moving', () => pet.classList.remove('settled'));
    ev.listen('pet-arrived', () => pet.classList.add('settled'));
  }
  pet.classList.add('settled');
  // For the browser preview: pet.html?state=tool_use&kind=search&label=Searching%20the%20web
  const q = new URLSearchParams(location.search);
  if (q.get('cheer')) react({ kind: 'recovered', program: q.get('program'), tries: Number(q.get('cheer')) });
  else if (q.get('react')) react({ program: q.get('program'), exit: Number(q.get('exit')), streak: Number(q.get('react')) });
  else if (q.get('state')) onState({ state: q.get('state'), tool: q.get('kind') ? { kind: q.get('kind'), label: q.get('label') || 'Using a tool' } : null });
})();
