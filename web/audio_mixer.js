/* The mic switch and the sound mixer (modules/audio_mixer.py), on this PC only: a phone gets no
   /api/audio, so neither button appears there. The mic button is in the sidebar (every page) and in the
   chat bar; the mixer opens from the chat bar. */
import { socket as getSocket } from './lumi-ui.js';

const el = (tag, cls, text) => { const n = document.createElement(tag); if (cls) n.className = cls; if (text != null) n.textContent = text; return n; };
const svg = (d) => `<svg viewBox="0 0 24 24" width="17" height="17" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true">${d}</svg>`;
const ICON = {
  mic: svg('<rect x="9" y="3" width="6" height="11" rx="3"/><path d="M5.5 11.5a6.5 6.5 0 0 0 13 0M12 18v3"/>'),
  off: svg('<path d="M15 9.5V6a3 3 0 0 0-5.7-1.3M9 9v2a3 3 0 0 0 4.6 2.5M5.5 11.5a6.5 6.5 0 0 0 10.4 5.2M18.5 11.5a6.5 6.5 0 0 1-.6 2.7M12 18v3M4 3l16 18"/>'),
  mixer: svg('<path d="M6 4v6M6 14v6M12 4v2M12 10v10M18 4v9M18 17v3M4 12h4M10 8h4M16 15h4"/>'),
  vol: svg('<path d="M4 9.5v5h3.5L12 18.5v-13L7.5 9.5zM15.5 9a4 4 0 0 1 0 6M18 6.5a8 8 0 0 1 0 11"/>'),
  mute: svg('<path d="M4 9.5v5h3.5L12 18.5v-13L7.5 9.5zM16 9.5l5 5M21 9.5l-5 5"/>'),
};

let csrf = '', mic = null, pop = null, busy = false, opener = null;

async function call(body) {
  const res = await fetch('/api/audio', body ? {
    method: 'POST', credentials: 'same-origin',
    headers: { 'Content-Type': 'application/json', 'X-CSRF-Token': csrf }, body: JSON.stringify(body),
  } : { credentials: 'same-origin' });
  const data = await res.json().catch(() => ({}));
  if (!res.ok) throw new Error(data.error || 'That didn’t work. Try again.');
  return data;
}

// ── the mic button ──
function paintMic() {
  document.querySelectorAll('.mic-switch').forEach((b) => {
    b.hidden = !mic || !mic.available;
    if (b.hidden) return;
    b.innerHTML = mic.muted ? ICON.off : ICON.mic;
    if (b.dataset.words) b.append(el('span', '', mic.muted ? 'Mic muted' : 'Mic on'));
    b.classList.toggle('is-muted', mic.muted);
    b.setAttribute('aria-pressed', String(mic.muted));
    b.setAttribute('aria-label', 'Mute my microphone');
    b.title = mic.muted ? 'Lumi can’t hear you. Click to turn your mic on.' : 'Lumi can hear you. Click to mute your mic.';
  });
}
async function toggleMic() {
  if (busy || !mic) return;
  busy = true;
  try { mic = (await call({ target: 'mic', muted: !mic.muted })).mic; paintMic(); }
  catch (e) { say(e.message); }
  finally { busy = false; }
}
function micButton(cls, words) {
  const b = el('button', `mic-switch ${cls}`);
  b.type = 'button';
  if (words) b.dataset.words = '1';
  b.addEventListener('click', toggleMic);
  return b;
}
function say(text) {
  const n = pop && pop.querySelector('.mx-note');
  if (n) { n.textContent = text; n.hidden = !text; return; }
  document.querySelectorAll('.mic-switch').forEach((b) => { b.title = text; });
}

// ── the mixer ──
function row({ name, volume, muted, onVolume, onMute }) {
  const r = el('div', 'mx-row'), head = el('span', 'mx-name', name), val = el('output', 'mx-val');
  const m = el('button', 'mx-mute'), s = el('input', 'mx-range');
  m.type = 'button';
  s.type = 'range'; s.min = 0; s.max = 100; s.value = volume;
  s.setAttribute('aria-label', `${name} volume`);
  const paint = () => {
    m.innerHTML = muted ? ICON.mute : ICON.vol;
    m.setAttribute('aria-label', `Mute ${name}`);
    m.setAttribute('aria-pressed', String(muted));
    m.title = muted ? `Unmute ${name}` : `Mute ${name}`;
    val.textContent = muted ? 'Muted' : `${s.value}%`;
    s.style.setProperty('--fill', `${s.value}%`);
    r.classList.toggle('is-muted', muted);
  };
  // while dragging: at most one request in flight, and the last position always lands
  let sending = false, next = null;
  const push = async () => {
    if (sending) return;
    sending = true;
    while (next !== null) { const v = next; next = null; try { await onVolume(v); say(''); } catch (e) { say(e.message); } }
    sending = false;
  };
  s.addEventListener('input', () => {
    if (muted) { muted = false; onMute(false).catch((e) => say(e.message)); }     // moving it means you want to hear it
    next = Number(s.value); paint(); push();
  });
  m.addEventListener('click', async () => {
    try { await onMute(!muted); muted = !muted; say(''); paint(); } catch (e) { say(e.message); }
  });
  paint();
  r.append(m, head, s, val);
  return r;
}
function group(title, rows) {
  const g = el('section', 'mx-group');
  g.append(el('h3', '', title), ...rows);
  return g;
}
const rowFor = (target) => (c) => row({
  ...c,
  onVolume: (volume) => call({ target, id: c.id, volume }),
  onMute: (muted) => call({ target, id: c.id, muted }),
});

function closeMixer(refocus) {
  if (!pop) return;
  pop.remove(); pop = null;
  document.removeEventListener('pointerdown', outside, true);
  document.removeEventListener('keydown', onKey, true);
  if (opener) { opener.setAttribute('aria-expanded', 'false'); if (refocus) opener.focus(); }
}
const outside = (e) => { if (pop && !pop.contains(e.target) && !(opener && opener.contains(e.target))) closeMixer(false); };
const onKey = (e) => { if (e.key === 'Escape') { e.stopPropagation(); closeMixer(true); } };

async function openMixer(btn) {
  if (pop) { closeMixer(true); return; }
  opener = btn;
  btn.setAttribute('aria-expanded', 'true');
  const box = pop = el('div', 'mx-pop');
  box.setAttribute('role', 'dialog');
  box.setAttribute('aria-label', 'Audio mixer');
  const note = el('p', 'mx-note'); note.setAttribute('role', 'status'); note.hidden = true;
  const body = el('div', 'mx-body');
  box.append(el('h2', '', 'Audio mixer'), note, body);
  document.body.append(box);
  const r = btn.getBoundingClientRect();
  box.style.bottom = `${Math.max(12, window.innerHeight - r.top + 10)}px`;
  box.style.left = `${Math.max(12, Math.min(r.left, window.innerWidth - box.offsetWidth - 12))}px`;
  box.style.maxHeight = `${Math.max(220, r.top - 22)}px`;
  document.addEventListener('pointerdown', outside, true);
  document.addEventListener('keydown', onKey, true);
  let state;
  try { state = await call(); } catch (e) { say(e.message); return; }
  if (pop !== box) return;                                    // closed while it loaded
  mic = state.mic; paintMic();
  body.append(group('On this PC', state.channels.map(rowFor('channel'))));
  const voice = window.lumiVoice;
  if (voice && voice.isOn()) {
    body.append(group('In this tab', [row({
      name: 'Her voice', volume: Math.round(voice.volume() * 100), muted: voice.muted(),
      onVolume: async (v) => voice.setVolume(v / 100),
      onMute: async (m) => voice.setMuted(m),
    })]));
  }
  body.append(state.apps.length ? group('Other apps', state.apps.map(rowFor('app')))
    : group('Other apps', [el('p', 'mx-empty', 'Apps show up here while they play sound.')]));
  const first = box.querySelector('.mx-range');
  if (first) first.focus({ preventScroll: true });
}

// ── placing them ──
function mountSidebar() {
  const out = document.getElementById('btn-logout');
  if (out && !document.querySelector('.mic-switch--side')) out.before(micButton('btn btn-ghost btn-sm mic-switch--side', false));
}
function mountChat() {
  const talk = document.getElementById('mic-toggle');
  if (!talk || document.getElementById('mixer-open')) return;
  const mix = el('button', 'mode-chip');
  mix.id = 'mixer-open'; mix.type = 'button';
  mix.innerHTML = `${ICON.mixer}<span>Mixer</span>`;
  mix.title = 'How loud Lumi, Lux, songs and your apps are';
  mix.setAttribute('aria-haspopup', 'dialog'); mix.setAttribute('aria-expanded', 'false');
  mix.addEventListener('click', () => openMixer(mix));
  talk.before(micButton('mode-chip', true));
  const think = document.getElementById('think-chip');
  (think || talk).before(mix);
  paintMic();
}

async function init() {
  try {
    const me = await (await fetch('/auth/me', { credentials: 'same-origin' })).json();
    if (!me || !me.user) return;
    csrf = me.csrf || '';
    mic = (await call()).mic;
  } catch (_) { return; }                                     // a phone, or the mixer is off
  mountSidebar(); mountChat(); paintMic();
  new MutationObserver(() => { mountChat(); if (pop && opener && !opener.isConnected) closeMixer(false); })
    .observe(document.getElementById('main-content') || document.body, { childList: true, subtree: true });
  const s = getSocket();
  if (s) s.on('mic_state', (m) => { mic = m; paintMic(); });  // the hotkey, a call, another tab
  document.addEventListener('visibilitychange', async () => {
    if (document.hidden) return;
    try { mic = (await call()).mic; paintMic(); } catch (_) { /* Lumi is restarting */ }
  });
}
if (document.readyState === 'loading') document.addEventListener('DOMContentLoaded', init); else init();
