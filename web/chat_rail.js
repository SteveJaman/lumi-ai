/* Chat page hero and right rail (shared across themes).
 *
 * The hero is the night-skyline banner with a welcome line, framed on whoever is in the chat.
 * The rail holds who you're talking to (Lumi / Duo / Lux, through the chat's own switch),
 * what she's doing right now (from /api/status and the voice_state socket event: real levels,
 * flat when nobody is talking), shortcuts to the places you play and work with her, and the
 * health of the parts she runs on (the /api/status boot block). Nothing here is decorative
 * data: a part with no state says so.
 *
 * The rail opens on wide screens from the chat's bar. The hero shows only in an empty chat. */

import { showMinecraft } from './gameroom/page.js';
import { appOn } from './optional_apps.js';
import * as seasonal from './seasonal_manager.js';

const el = (tag, cls, text) => {
  const n = document.createElement(tag);
  if (cls) n.className = cls;
  if (text != null) n.textContent = text;
  return n;
};

const ART = '/web/art/';
const RAIL_KEY = 'lumi-chat-rail';   // 'shown' once you opened the companion panel
const BARS = 28;

const PERSONAS = {
  lumi:   { name: 'Lumi', art: 'card-lumi.webp', face: 'face-lumi.webp' },
  shadow: { name: 'Lux',  art: 'card-lux.webp',  face: 'face-lux.webp' },
};

const HERO_LINE = {
  lumi:   'Lumi is here. What are we doing today?',
  duo:    'Lumi and Lux are both listening. Talk to either, or both.',
  shadow: 'Lux is listening. Probably.',
};

const PLAY = [
  { view: 'games',    app: 'minecraft', label: 'Minecraft',    art: 'block-world-duo-thumb.webp' },
  { view: 'stage',    app: 'karaoke', label: 'Karaoke',      art: 'tile-karaoke.webp' },
  { view: 'pipeline', label: 'Agent office', art: 'tile-office.webp' },
  { view: 'memory',   label: 'Memories',     art: 'tile-memory.webp' },
];

const WORK = [
  { view: 'tasks',   label: 'Tasks',   icon: 'tasks' },
  { view: 'code',    label: 'Code',    icon: 'code' },
  { view: 'browser', label: 'Browser', icon: 'globe' },
];

// The boot block's parts, in the order you'd ask about them.
const PARTS = [
  { key: 'ollama', label: 'Language model' },
  { key: 'tts',    label: 'Voice' },
  { key: 'mic',    label: 'Microphone' },
  { key: 'vts',    label: 'VTube Studio' },
  { key: 'memory', label: 'Memory' },
];

const STATE_WORD = { ready: 'Online', error: 'Offline', loading: 'Starting', skipped: 'Off' };

function duoMode() {
  const bar = document.getElementById('duo-bar');
  return (bar && !bar.hidden && bar.dataset.mode) || 'lumi';
}

/** Hero banner + welcome line. Returns { setMode, teardown }. */
export function mountHero(wrap, { hostName }) {
  const hero = el('section', 'chat-hero');
  hero.setAttribute('aria-label', 'Welcome');
  const img = el('img', 'chat-hero-art');
  seasonal.sceneImage(img, 'hero-duo.webp', 'chat');
  img.alt = '';
  img.decoding = 'async';
  const card = el('div', 'chat-hero-card');
  const h = el('h2', 'chat-hero-title', hostName ? `Welcome back, ${hostName}` : 'Welcome back');
  const p = el('p', 'chat-hero-line', HERO_LINE.lumi);
  card.append(h, p);
  hero.append(img, card);
  // A season's little figure stands in the empty chat's banner where there's room (web/seasonal.css).
  // A look with a banner for the chat shows that instead, and needs no figure on it.
  let who = 'lumi', fig = null;
  const figure = () => {
    const own = seasonal.pageScene('chat', who);
    hero.classList.toggle('has-scene', !!own);
    seasonal.sceneImage(img, 'hero-duo.webp', 'chat', who);
    const src = own ? '' : seasonal.chibi(who);
    hero.classList.toggle('has-chibi', !!src);
    if (!src) { if (fig) fig.remove(); fig = null; return; }
    if (!fig) {
      fig = el('img', 'chat-hero-chibi');
      fig.alt = ''; fig.width = 140; fig.height = 142; fig.decoding = 'async'; fig.loading = 'lazy';
      fig.setAttribute('aria-hidden', 'true');
      fig.onerror = () => seasonal.broken(fig && fig.getAttribute('src'));
      hero.insertBefore(fig, card);
    }
    if (fig.getAttribute('src') !== src) fig.src = src;
  };
  const stopSeason = seasonal.on(figure);
  wrap.insertBefore(hero, wrap.querySelector('.cx-head').nextSibling);      // shown while the chat is empty

  return {
    setMode(mode) {
      hero.dataset.mode = mode;
      p.textContent = HERO_LINE[mode] || HERO_LINE.lumi;
      who = mode;
      figure();
    },
    teardown: stopSeason,
  };
}

/** The right rail. Returns { update(status), setMode(mode), teardown() }. */
export function mountRail(page, { icons, navigate, canSee, socket }) {
  const rail = el('aside', 'chat-rail');
  rail.setAttribute('aria-label', 'Lumi at a glance');

  // ── Who you're talking to ──
  const who = el('div', 'rail-who');
  const cards = {};
  for (const [mode, p] of Object.entries(PERSONAS)) {
    const b = el('button', 'rail-persona');
    b.type = 'button';
    b.dataset.mode = mode;
    const img = el('img');
    seasonal.sceneImage(img, p.art);
    img.alt = '';
    b.append(img, el('span', 'rail-persona-name', p.name));
    b.setAttribute('aria-label', `Talk to ${p.name}`);
    b.addEventListener('click', () => pick(mode));
    cards[mode] = b;
  }
  const both = el('button', 'rail-both', 'Both');
  both.type = 'button';
  both.title = 'Lumi and Lux together (Duo)';
  both.addEventListener('click', () => pick('duo'));
  who.append(cards.lumi, both, cards.shadow);

  function pick(mode) {
    const btn = document.querySelector(`#duo-bar button[data-mode="${mode}"]`);
    if (btn) btn.click();
  }

  // ── What she's doing ──
  const now = el('section', 'rail-card rail-now');
  const face = el('img', 'rail-now-face');
  face.alt = '';
  const nameRow = el('div', 'rail-now-head');
  const name = el('div', 'rail-now-name');
  const presence = el('span', 'rail-presence');
  nameRow.append(name, presence);
  const wave = el('div', 'rail-wave');
  wave.setAttribute('aria-hidden', 'true');
  const bars = [];
  for (let i = 0; i < BARS; i++) { const s = el('span'); wave.appendChild(s); bars.push(s); }
  const mood = el('div', 'rail-now-mood');
  const nowText = el('div', 'rail-now-text');
  nowText.append(nameRow, mood);
  const nowTop = el('div', 'rail-now-top');
  nowTop.append(face, nowText);
  now.append(nowTop, wave);

  // ── Places ──
  const play = el('section', 'rail-section');
  play.append(el('h3', 'rail-h', 'Play and create'));
  const tiles = el('div', 'rail-tiles');
  for (const t of PLAY) {
    if (!canSee(t.view) || !appOn(t.app)) continue;
    const b = el('button', 'rail-tile');
    b.type = 'button';
    const img = el('img');
    img.alt = '';
    img.loading = 'lazy';
    seasonal.sceneImage(img, t.art);
    b.append(img, el('span', '', t.label));
    b.addEventListener('click', () => { if (t.app === 'minecraft') showMinecraft(); navigate(t.view); });
    tiles.appendChild(b);
  }
  play.appendChild(tiles);

  const work = el('section', 'rail-section');
  work.append(el('h3', 'rail-h', 'Work with her'));
  const tools = el('div', 'rail-tools');
  for (const t of WORK) {
    if (!canSee(t.view)) continue;
    const b = el('button', 'rail-tool');
    b.type = 'button';
    const ic = el('span', 'rail-tool-icon');
    ic.innerHTML = icons[t.icon] || '';
    b.append(ic, el('span', '', t.label));
    b.addEventListener('click', () => navigate(t.view));
    tools.appendChild(b);
  }
  work.appendChild(tools);

  // ── Health ──
  const health = el('section', 'rail-card rail-health');
  health.append(el('h3', 'rail-h', 'System'));
  const rows = {};
  for (const p of PARTS) {
    const r = el('div', 'rail-part');
    const dot = el('span', 'rail-dot');
    const label = el('span', 'rail-part-label', p.label);
    const val = el('span', 'rail-part-val', '…');
    r.append(dot, label, val);
    rows[p.key] = { r, dot, val };
    health.appendChild(r);
  }

  rail.append(who, now, play.childElementCount > 1 && tiles.childElementCount ? play : el('span'),
              tools.childElementCount ? work : el('span'), health);
  page.appendChild(rail);

  // ── Live state ──
  let mode = duoMode();
  let status = {};
  let voice = null;           // last voice_state, null until one arrives
  let ollama = null;          // true/false once /api/models answered

  function setPart(key, st, detail) {
    const row = rows[key];
    if (!row) return;
    row.dot.dataset.state = st || 'unknown';
    row.val.textContent = detail || STATE_WORD[st] || 'Unknown';
  }

  function renderNow() {
    const speaker = voice && voice.state === 'assistant_speaking'
      ? (voice.speaker === 'shadow' || voice.speaker === 'lux' ? 'shadow' : 'lumi')
      : (mode === 'shadow' ? 'shadow' : (status.thinking_speaker === 'shadow' ? 'shadow' : 'lumi'));
    const p = PERSONAS[speaker];
    seasonal.face(face, speaker, ART + p.face);
    name.textContent = p.name;
    now.dataset.persona = speaker;
    let word = 'Here with you', st = 'idle';
    if (status.boot && status.boot.complete === false) { word = 'Waking up'; st = 'loading'; }
    if (status.ai_thinking) { word = 'Thinking'; st = 'busy'; }
    if (status.ai_speaking) { word = 'Speaking'; st = 'speaking'; }
    if (voice && voice.session_on) {
      const vw = { listening: 'Listening', user_speaking: 'Hearing you', processing: 'Thinking',
                   assistant_speaking: 'Speaking', interrupted: 'Stopped for you', muted: 'Muted',
                   connecting: 'Connecting', disconnected: 'Mic offline' }[voice.state];
      if (vw) { word = vw; st = voice.state; }
    }
    presence.textContent = word;
    presence.dataset.state = st;
    const m = document.getElementById('mood-label');
    mood.textContent = m && m.textContent ? `Mood: ${m.textContent}` : '';
  }

  // Bars follow the real level: hers while she speaks, yours while you do. Flat otherwise.
  let level = 0, target = 0, raf = 0;
  const phase = Array.from({ length: BARS }, (_, i) => Math.sin(i * 1.7) * 0.5 + 0.5);
  function frame() {
    level += (target - level) * 0.25;
    const t = performance.now() / 260;
    for (let i = 0; i < BARS; i++) {
      const wobble = 0.55 + 0.45 * Math.sin(t + phase[i] * 6.28);
      const h = 0.08 + Math.min(1, level * (0.4 + phase[i] * 0.9) * wobble);
      bars[i].style.transform = `scaleY(${h.toFixed(3)})`;
    }
    if (Math.abs(target - level) > 0.004 || target > 0.01) raf = requestAnimationFrame(frame);
    else { raf = 0; level = target; }
  }
  function setLevel(v) {
    target = Math.max(0, Math.min(1, v || 0));
    if (!raf && !window.matchMedia?.('(prefers-reduced-motion: reduce)').matches) raf = requestAnimationFrame(frame);
    if (window.matchMedia?.('(prefers-reduced-motion: reduce)').matches) {
      for (let i = 0; i < BARS; i++) bars[i].style.transform = `scaleY(${(0.08 + target * 0.6).toFixed(3)})`;
    }
  }

  const onVoice = (v) => {
    if (!v || typeof v !== 'object') return;
    voice = v;
    const lvl = v.state === 'assistant_speaking' ? v.playback_level
      : v.state === 'user_speaking' ? v.mic_level : 0;
    wave.dataset.who = v.state === 'user_speaking' ? 'you' : 'her';
    setLevel(lvl);
    renderNow();
  };
  const sock = socket && socket();
  if (sock) sock.on('voice_state', onVoice);

  function update(s) {
    status = s || {};
    const boot = status.boot || {};
    for (const key of ['tts', 'mic', 'vts']) {
      const b = boot[key];
      setPart(key, b && b.state, b && b.state === 'ready' && key === 'tts' ? 'Online' : null);
    }
    const memBoot = boot.memory;
    setPart('memory', memBoot && memBoot.state, memBoot && memBoot.state === 'ready' ? memBoot.detail : null);
    if (ollama === null) {
      ollama = 'checking';
      fetch('/api/models', { credentials: 'same-origin' })
        .then((r) => { ollama = r.ok; setPart('ollama', r.ok ? 'ready' : 'error'); })
        .catch(() => { ollama = false; setPart('ollama', 'error'); });
    }
    renderNow();
  }

  function setMode(m) {
    mode = m;
    for (const [k, b] of Object.entries(cards)) b.setAttribute('aria-pressed', String(m === k || m === 'duo'));
    both.setAttribute('aria-pressed', String(m === 'duo'));
    rail.dataset.mode = m;
    renderNow();
  }

  setMode(mode);

  // The panel is optional: a toggle in the chat's bar opens it, remembered on this browser.
  const toggle = el('button', 'chat-rail-toggle', 'Companion');
  toggle.type = 'button';
  toggle.setAttribute('aria-controls', 'chat-rail');
  rail.id = 'chat-rail';
  const applyRail = (hidden, save) => {
    rail.hidden = hidden;
    toggle.setAttribute('aria-pressed', String(!hidden));
    toggle.title = hidden ? 'Show companion panel' : 'Hide companion panel';
    if (save) { try { localStorage.setItem(RAIL_KEY, hidden ? 'hidden' : 'shown'); } catch (_) {} }
  };
  toggle.addEventListener('click', () => applyRail(!rail.hidden, true));
  let railSaved = null;
  try { railSaved = localStorage.getItem(RAIL_KEY); } catch (_) {}
  applyRail(railSaved !== 'shown', false);
  page.querySelector('.cx-head-tools').appendChild(toggle);

  return {
    update, setMode,
    teardown() {
      if (sock) sock.off('voice_state', onVoice);
      if (raf) cancelAnimationFrame(raf);
      toggle.remove();
    },
  };
}

/** Watch the chat's own Lumi / Duo / Lux switch and tell the hero and rail. */
export function followMode(cb) {
  const bar = document.getElementById('duo-bar');
  if (!bar) return () => {};
  const fire = () => cb(duoMode());
  const mo = new MutationObserver(fire);
  mo.observe(bar, { attributes: true, attributeFilter: ['data-mode', 'hidden'] });
  fire();
  return () => mo.disconnect();
}
