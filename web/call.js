/* ============================================================
   Call mode panel (v1.3 M3). Server side: modules/call_mode.py.

   A call is the PC's own voice loop (its mic, its speakers, barge-in by
   modules/duplex.py) with a full-screen panel: timer, who is speaking,
   live captions, mute, hang up, and a push-to-talk fallback.

   On the PC itself the mic is the PC's and listens all the time. On a
   phone (over Tailscale) the panel is a remote control plus captions: the
   PC's mic and speakers carry the call; her voice also plays in the phone
   tab when "Hear her here" is on, and Push to talk sends a clip from the
   phone's mic (the same /api/voice_message path as the chat mic button).

   Esc minimises the panel to a red "On call" pill. It never hangs up.
   ============================================================ */

import { socket as getSocket } from './lumi-ui.js';

const NAMES = { lumi: 'Lumi', lux: 'Lux' };
const TAP_MS = 400;
const END_LINGER_MS = 6000;

const S = {
  me: null,            // { csrf, is_local }
  snap: null,          // last call_state
  snapAt: 0,           // Date.now() when it arrived
  open: false,
  minimized: false,
  starting: false,
  startError: '',
  avatarWho: '',
  avatarCleanup: null,
  modelChecked: {},
  rec: { recorder: null, stream: null, chunks: [], held: false, tap: false, downAt: 0, busy: false },
  lastFocus: null,
  endTimer: 0,
  enabled: false,
};
let els = null;
let timerId = 0;

const $ = (sel, root = document) => root.querySelector(sel);
const el = (tag, cls, text) => { const n = document.createElement(tag); if (cls) n.className = cls; if (text != null) n.textContent = text; return n; };

function cookie(name) {
  const m = document.cookie.split('; ').find((c) => c.startsWith(name + '='));
  return m ? decodeURIComponent(m.split('=').slice(1).join('=')) : '';
}

async function api(path, { method = 'GET', body } = {}) {
  const opts = { method, credentials: 'same-origin', headers: {}, cache: 'no-store' };
  if (body !== undefined) {
    opts.headers['Content-Type'] = 'application/json';
    opts.headers['X-CSRF-Token'] = (S.me && S.me.csrf) || cookie('lumi_csrf');
    opts.body = JSON.stringify(body);
  }
  const res = await fetch(path, opts);
  const data = await res.json().catch(() => ({}));
  if (!res.ok) { const e = new Error(data.error || `HTTP ${res.status}`); e.status = res.status; throw e; }
  return data;
}

export function fmtClock(sec) {
  const s = Math.max(0, Math.floor(sec || 0));
  const h = Math.floor(s / 3600), m = Math.floor((s % 3600) / 60), r = s % 60;
  const pad = (n) => String(n).padStart(2, '0');
  return h ? `${h}:${pad(m)}:${pad(r)}` : `${pad(m)}:${pad(r)}`;
}

function elapsedNow() {
  const sn = S.snap;
  if (!sn) return 0;
  if (sn.state !== 'active') return sn.duration_s || 0;
  return (sn.elapsed_s || 0) + (Date.now() - S.snapAt) / 1000;
}

/* ---------------- panel DOM ---------------- */
function build() {
  if (els) return els;
  const panel = el('section', 'call-panel');
  panel.id = 'call-panel';
  panel.hidden = true;
  panel.setAttribute('role', 'dialog');
  panel.setAttribute('aria-modal', 'true');
  panel.setAttribute('aria-labelledby', 'call-who');

  const head = el('div', 'call-head');
  const who = el('div', 'call-who', 'Call');
  who.id = 'call-who';
  const timer = el('div', 'call-timer', '00:00');
  timer.setAttribute('role', 'timer');
  timer.setAttribute('aria-label', 'Call length');
  const min = el('button', 'call-min', '▾');
  min.type = 'button';
  min.setAttribute('aria-label', 'Minimise the call (stays connected)');
  min.title = 'Minimise (Esc). The call stays on.';
  head.append(who, timer, min);

  const status = el('div', 'call-status');
  const badge = el('span', 'call-badge is-wait', 'Connecting…');
  badge.setAttribute('role', 'status');
  const where = el('span', 'call-where', '');
  status.append(badge, where);

  const stage = el('div', 'call-stage');
  const avatar = el('div', 'call-avatar');
  avatar.setAttribute('aria-hidden', 'true');
  const wrap = el('div', 'call-portrait-wrap');
  const img = el('img', 'call-portrait');
  img.alt = '';
  img.src = '/web/Lumi.png';
  img.addEventListener('error', () => { img.style.visibility = 'hidden'; });
  wrap.append(img);
  stage.append(avatar, wrap);

  const line = el('div', 'call-line', '');
  line.setAttribute('aria-live', 'polite');

  const caps = el('div', 'call-captions');
  caps.setAttribute('aria-live', 'polite');
  caps.setAttribute('aria-label', 'Live captions');
  caps.tabIndex = 0;
  const capYou = el('div', 'call-cap is-you');
  const capHer = el('div', 'call-cap');
  caps.append(capYou, capHer);

  const error = el('div', 'call-error');
  error.setAttribute('role', 'alert');
  error.hidden = true;
  const note = el('p', 'call-note', '');

  const controls = el('div', 'call-controls');
  const mute = btn('call-mute', '🎙', 'Mute');
  mute.setAttribute('aria-pressed', 'false');
  const ptt = btn('call-ptt', '👆', 'Push to talk');
  ptt.title = 'Hold to talk, or tap once to start and again to send';
  const hang = btn('call-hang', '📞', 'Hang up');
  hang.classList.add('call-hang');
  const accept = btn('call-accept', '📞', 'Answer');
  accept.classList.add('call-accept');
  const decline = btn('call-decline', '✕', 'Decline');
  const close = btn('call-close', '✕', 'Close');
  controls.append(mute, ptt, hang);

  panel.append(head, status, stage, line, caps, error, note, controls);
  document.body.append(panel);

  const pill = el('button', 'call-pill');
  pill.type = 'button';
  pill.hidden = true;
  pill.setAttribute('aria-label', 'On a call. Open the call panel.');
  document.body.append(pill);

  els = { panel, who, timer, min, badge, where, stage, avatar, img, line, caps, capYou, capHer, error, note,
          controls, mute, ptt, hang, accept, decline, close, pill };

  min.addEventListener('click', minimise);
  pill.addEventListener('click', () => show());
  mute.addEventListener('click', () => act(S.snap && S.snap.muted ? 'unmute' : 'mute'));
  hang.addEventListener('click', () => act('end'));
  accept.addEventListener('click', () => act('accept'));
  decline.addEventListener('click', () => act('decline'));
  close.addEventListener('click', hide);
  wirePtt(ptt);
  panel.addEventListener('keydown', onKeydown);
  return els;
}

function btn(cls, icon, label) {
  const b = el('button', 'call-btn ' + cls);
  b.type = 'button';
  const i = el('span', 'ic', icon); i.setAttribute('aria-hidden', 'true');
  b.append(i, el('span', 'lb', label));
  return b;
}
function setLabel(b, icon, label) {
  b.querySelector('.ic').textContent = icon;
  b.querySelector('.lb').textContent = label;
}

function onKeydown(e) {
  if (e.key === 'Escape') {                    // never hang up silently: minimise, the pill stays red
    e.preventDefault();
    if (S.snap && S.snap.state === 'active') minimise(); else hide();
    return;
  }
  if (e.key !== 'Tab') return;
  const f = [...els.panel.querySelectorAll('button:not([disabled]):not([hidden]), [tabindex="0"]')]
    .filter((n) => n.offsetParent !== null);
  if (!f.length) return;
  const first = f[0], last = f[f.length - 1];
  if (e.shiftKey && document.activeElement === first) { e.preventDefault(); last.focus(); }
  else if (!e.shiftKey && document.activeElement === last) { e.preventDefault(); first.focus(); }
}

/* ---------------- show / hide ---------------- */
function show() {
  build();
  S.lastFocus = document.activeElement;
  S.open = true;
  S.minimized = false;
  els.panel.hidden = false;
  els.pill.hidden = true;
  render();
  const target = !S.snap || S.snap.state === 'ringing' ? els.accept : els.hang;
  setTimeout(() => (target.offsetParent ? target : els.close).focus(), 0);
}

function minimise() {
  if (!els) return;
  S.open = false;
  S.minimized = true;
  els.panel.hidden = true;
  render();
  if (S.lastFocus && S.lastFocus.focus) { try { S.lastFocus.focus(); } catch (_) { /* gone */ } }
}

function hide() {
  if (!els) return;
  S.open = false;
  S.minimized = false;
  clearTimeout(S.endTimer);
  els.panel.hidden = true;
  els.pill.hidden = true;
  teardownAvatar();
  if (S.lastFocus && S.lastFocus.focus) { try { S.lastFocus.focus(); } catch (_) { /* gone */ } }
}

/* ---------------- render ---------------- */
function personaOf(sn) {
  const p = (sn && sn.persona) || { id: 'lumi', name: 'Lumi', image: '/web/Lumi.png' };
  return { id: p.id || 'lumi', name: p.name || NAMES[p.id] || 'Lumi', image: p.image || '/web/Lumi.png' };
}

function render() {
  if (!els) return;
  const sn = S.snap;
  const p = personaOf(sn);
  const state = sn ? sn.state : (S.starting ? 'connecting' : 'idle');
  const local = !S.me || S.me.is_local !== false;

  els.who.textContent = state === 'ringing' ? `${p.name} is calling` : `Call with ${p.name}`;
  if (els.img.getAttribute('src') !== p.image) { els.img.style.visibility = 'visible'; els.img.src = p.image; }

  // badge
  let text = 'Connecting…', cls = 'is-wait';
  if (state === 'active') {
    if (sn.muted) { text = 'Muted'; cls = 'is-muted'; }
    else if (sn.mic === 'loading') { text = 'Loading the mic…'; cls = 'is-wait'; }
    else if (sn.mic === 'unavailable') { text = 'Mic unavailable'; cls = 'is-muted'; }
    else { text = 'On call'; cls = ''; }
  } else if (state === 'ringing') { text = 'Incoming call'; cls = 'is-wait'; }
  else if (state === 'ended') { text = endText(sn); cls = 'is-end'; }
  els.badge.textContent = text;
  els.badge.className = 'call-badge ' + cls;
  els.where.textContent = state === 'active'
    ? (local ? 'Using this PC’s mic and speakers' : 'The PC’s mic and speakers carry the call') : '';

  // stage + speaking line
  const speaking = !!(sn && sn.speaking), thinking = !!(sn && sn.thinking && !sn.speaking);
  els.stage.classList.toggle('is-speaking', speaking);
  els.stage.classList.toggle('is-thinking', thinking);
  let line = '';
  if (state === 'active') {
    line = speaking ? `${p.name} is speaking` : thinking ? `${p.name} is thinking…`
      : sn.muted ? 'You are muted. She can’t hear you.' : sn.mic === 'on' ? 'Listening…' : '';
  } else if (state === 'ringing') line = 'Answering opens the PC’s mic.';
  els.line.textContent = line;

  // captions
  els.capYou.hidden = !(sn && sn.caption_user);
  els.capHer.hidden = !(sn && sn.caption_her);
  if (sn && sn.caption_user) setCap(els.capYou, 'You', sn.caption_user);
  if (sn && sn.caption_her) setCap(els.capHer, p.name, sn.caption_her);
  els.caps.classList.toggle('is-empty', !(sn && (sn.caption_user || sn.caption_her)));
  if (!(sn && (sn.caption_user || sn.caption_her))) {
    els.capYou.hidden = false;
    els.capYou.className = 'call-cap is-empty';
    els.capYou.textContent = state === 'active' ? 'Captions appear here as you talk.' : '';
  } else {
    els.capYou.className = 'call-cap is-you';
  }

  // errors and notes
  const err = S.startError || (sn && sn.error) || (sn && sn.mic === 'unavailable' ? 'Mic unavailable on the PC. Use Push to talk.' : '');
  els.error.hidden = !err;
  els.error.textContent = err;
  els.note.textContent = state === 'active' && !local
    ? 'Phone: Push to talk sends a clip from this phone’s mic. Turn on “Hear her here” to play her voice in this tab.'
    : '';

  // controls (rebuilt only when the layout changes: a held push-to-talk button must stay in the DOM)
  const c = els.controls;
  const key = `${state}|${local}|${!!S.startError}`;
  if (c.dataset.layout !== key) {
    c.dataset.layout = key;
    c.className = 'call-controls' + (state === 'ringing' ? ' is-ringing' : state === 'ended' ? ' is-ended' : '');
    c.style.gridTemplateColumns = '';
    c.replaceChildren();
    if (state === 'ringing') {
      const row = el('div', 'call-ring-actions');
      row.append(els.accept, els.decline);
      c.append(row);
    } else if (state === 'ended') {
      setLabel(els.close, '✕', 'Close');
      c.append(els.close);
    } else if (state === 'connecting' || state === 'idle') {
      setLabel(els.close, '✕', S.startError ? 'Close' : 'Cancel');
      c.className = 'call-controls';
      c.append(...(S.startError ? [retryButton(), els.close] : [els.close]));
      c.style.gridTemplateColumns = S.startError ? '1fr 1fr' : '1fr';
    } else {
      c.append(els.mute, els.ptt);
      if (!local) c.append(voiceButton());
      c.append(els.hang);
      c.style.gridTemplateColumns = local ? '' : 'repeat(2, 1fr)';
    }
  }
  if (state === 'active') {
    setLabel(els.mute, sn.muted ? '🔇' : '🎙', sn.muted ? 'Unmute' : 'Mute');
    els.mute.setAttribute('aria-pressed', sn.muted ? 'true' : 'false');
    els.ptt.disabled = !!sn.muted || S.rec.sending;
    if (!local) voiceButton();
  }

  // pill
  els.pill.hidden = !(S.minimized && state === 'active');
  els.pill.textContent = '';
  if (state === 'active') {
    const t = el('span', 'call-pill-t', `📞 On call · ${fmtClock(elapsedNow())}`);
    els.pill.append(t);
  }
  document.querySelectorAll('.call-chip').forEach((b) => {
    b.classList.toggle('is-live', state === 'active');
    b.textContent = state === 'active' ? '📞 On call' : '📞 Call';
  });

  tickTimer();
  syncTimer(state);
  if (state === 'active' && S.open) mountAvatar(p.id);
}

// The clock ticks only while a call rings or runs: no wakeups the rest of the time.
function syncTimer(state) {
  const live = state === 'active' || state === 'ringing';
  if (live && !timerId) timerId = setInterval(tickTimer, 1000);
  else if (!live && timerId) { clearInterval(timerId); timerId = 0; }
}

// The Call chip goes back in after the chat view redraws; checked at most once a frame.
let chipQueued = false;
function queueChip() {
  if (chipQueued) return;
  chipQueued = true;
  requestAnimationFrame(() => { chipQueued = false; addChip(); });
}

function setCap(node, who, text) {
  node.replaceChildren();
  const b = el('b', '', who + ':');
  node.append(b, document.createTextNode(text));
}

function endText(sn) {
  if (sn.end_reason === 'missed') return 'Missed call';
  if (sn.end_reason === 'declined') return 'Call declined';
  if (sn.end_reason === 'max_length') return `Call ended · time limit · ${fmtClock(sn.duration_s)}`;
  return `Call ended · ${fmtClock(sn.duration_s)}`;
}

let _retry = null;
function retryButton() {
  if (!_retry) {
    _retry = btn('call-retry', '↻', 'Try again');
    _retry.addEventListener('click', () => startCall());
  }
  return _retry;
}
let _voiceBtn = null;
function voiceButton() {
  if (!_voiceBtn) {
    _voiceBtn = btn('call-voice', '🔊', 'Hear her here');
    _voiceBtn.setAttribute('aria-pressed', 'false');
    _voiceBtn.addEventListener('click', () => {
      const v = window.lumiVoice;
      if (!v) return;
      v.set(!v.isOn());
      render();
    });
  }
  const on = !!(window.lumiVoice && window.lumiVoice.isOn());
  _voiceBtn.setAttribute('aria-pressed', on ? 'true' : 'false');
  setLabel(_voiceBtn, on ? '🔊' : '🔈', on ? 'Hearing her' : 'Hear her here');
  _voiceBtn.disabled = !window.lumiVoice;
  return _voiceBtn;
}

function tickTimer() {
  if (!els) return;
  const t = fmtClock(elapsedNow());
  els.timer.textContent = t;
  if (!els.pill.hidden) {
    const span = els.pill.querySelector('.call-pill-t');
    if (span) span.textContent = `📞 On call · ${t}`;
  }
}

/* ---------------- avatar (host only: the model files are host only) ---------------- */
async function hasModel(who) {
  if (who in S.modelChecked) return S.modelChecked[who];
  let ok = false;
  if (S.me && S.me.is_local !== false) {
    const urls = who === 'lux' ? ['/api/avatar/live2d/lux/status']
      : ['/api/avatar/live2d/status', '/api/avatar/status'];
    for (const u of urls) {
      try {
        const r = await fetch(u, { credentials: 'same-origin', cache: 'no-store' });
        if (r.ok && (await r.json()).model) { ok = true; break; }
      } catch (_) { /* next */ }
    }
  }
  S.modelChecked[who] = ok;
  return ok;
}

async function mountAvatar(who) {
  if (S.avatarWho === who) return;
  teardownAvatar();
  S.avatarWho = who;
  if (!(await hasModel(who)) || S.avatarWho !== who) return;
  try {
    const live2d = await import('/web/live2d-stage.js');
    const cleanup = await live2d.mount(els.avatar, { socket: getSocket(), who });
    if (S.avatarWho !== who || !S.open) { if (typeof cleanup === 'function') cleanup(); return; }
    if (typeof cleanup === 'function') {
      S.avatarCleanup = cleanup;
      els.stage.classList.add('has-avatar');
    }
  } catch (_) {
    els.stage.classList.remove('has-avatar');       // the portrait stays
  }
}

function teardownAvatar() {
  if (S.avatarCleanup) { try { S.avatarCleanup(); } catch (_) { /* gone */ } }
  S.avatarCleanup = null;
  S.avatarWho = '';
  if (els) { els.stage.classList.remove('has-avatar'); els.avatar.replaceChildren(); }
}

/* ---------------- actions ---------------- */
async function act(action, extra = {}) {
  try {
    const sn = await api('/api/call', { method: 'POST', body: { action, ...extra } });
    applySnap(sn);
    return sn;
  } catch (e) {
    S.startError = action === 'start' ? `Couldn’t start the call: ${e.message}` : '';
    if (action !== 'start' && els) { els.error.hidden = false; els.error.textContent = `${action} failed: ${e.message}`; }
    render();
    return null;
  }
}

async function startCall() {
  build();
  S.starting = true;
  S.startError = '';
  S.snap = null;
  show();
  if (S.me && S.me.is_local === false && window.lumiVoice) window.lumiVoice.set(true);   // phone: hear her in this tab
  const sn = await act('start');
  S.starting = false;
  if (!sn) render();
}

function applySnap(sn) {
  if (!sn || typeof sn !== 'object') return;
  const prev = S.snap && S.snap.state;
  S.snap = sn;
  S.snapAt = Date.now();
  S.startError = '';
  build();
  if (sn.state === 'ringing' && !S.open) show();
  if (sn.state === 'ended' && prev !== 'ended') {
    stopRecording(true);
    clearTimeout(S.endTimer);
    if (S.open) S.endTimer = setTimeout(() => { if (S.snap && S.snap.state === 'ended') hide(); }, END_LINGER_MS);
    else { S.minimized = false; }
    announceEnded(sn);
  }
  render();
}

function announceEnded(sn) {
  window.dispatchEvent(new CustomEvent('lumi:call_ended', { detail: sn }));
}

/* ---------------- push to talk ---------------- */
const RECORDER_MIME = ['audio/webm;codecs=opus', 'audio/webm', 'audio/ogg;codecs=opus', 'audio/mp4'];
const EXT = { 'audio/webm': 'webm', 'audio/ogg': 'ogg', 'audio/mp4': 'mp4' };

function pttError(msg) {
  S.rec.held = false; S.rec.tap = false;
  els.ptt.classList.remove('is-rec');
  setLabel(els.ptt, '👆', 'Push to talk');
  els.error.hidden = false;
  els.error.textContent = msg;
  api('/api/call', { method: 'POST', body: { action: 'error', message: msg } }).catch(() => {});
}

async function startRecording() {
  const r = S.rec;
  if (r.busy || (r.recorder && r.recorder.state === 'recording')) return;
  if (!navigator.mediaDevices || typeof navigator.mediaDevices.getUserMedia !== 'function' || typeof MediaRecorder === 'undefined') {
    pttError('Mic unavailable: this browser can’t record. Use the PC’s mic.');
    return;
  }
  r.held = true;
  r.busy = true;
  api('/api/call', { method: 'POST', body: { action: 'interrupt' } }).catch(() => {});   // barge-in: stop her now
  let stream;
  try {
    stream = await navigator.mediaDevices.getUserMedia({ audio: true });
  } catch (e) {
    r.busy = false;
    pttError('Mic unavailable: allow the microphone for this site in your browser settings.');
    return;
  }
  r.busy = false;
  if (!r.held) { stream.getTracks().forEach((t) => t.stop()); return; }
  const mime = RECORDER_MIME.find((t) => typeof MediaRecorder.isTypeSupported === 'function' && MediaRecorder.isTypeSupported(t)) || '';
  let rec;
  try { rec = mime ? new MediaRecorder(stream, { mimeType: mime }) : new MediaRecorder(stream); }
  catch (e) { stream.getTracks().forEach((t) => t.stop()); pttError(`Mic unavailable: ${e.message}`); return; }
  r.chunks = []; r.recorder = rec; r.stream = stream;
  rec.addEventListener('dataavailable', (ev) => { if (ev.data.size > 0) r.chunks.push(ev.data); });
  rec.addEventListener('stop', () => uploadClip(rec, mime));
  rec.start();
  els.ptt.classList.add('is-rec');
  setLabel(els.ptt, '⏺', r.tap ? 'Tap to send' : 'Recording… release');
}

function stopRecording(discard = false) {
  const r = S.rec;
  r.held = false; r.tap = false;
  if (r.recorder && r.recorder.state === 'recording') {
    r.discard = discard;
    r.recorder.stop();
  } else if (r.stream) { r.stream.getTracks().forEach((t) => t.stop()); r.stream = null; }
  if (els) { els.ptt.classList.remove('is-rec'); if (!r.recorder || r.recorder.state !== 'recording') setLabel(els.ptt, '👆', 'Push to talk'); }
}

async function uploadClip(rec, requested) {
  const r = S.rec;
  if (r.stream) r.stream.getTracks().forEach((t) => t.stop());
  r.stream = null;
  const type = rec.mimeType || requested || 'audio/webm';
  const blob = new Blob(r.chunks, { type });
  r.chunks = [];
  els.ptt.classList.remove('is-rec');
  if (r.discard) { r.discard = false; setLabel(els.ptt, '👆', 'Push to talk'); return; }
  if (blob.size < 1000) { setLabel(els.ptt, '👆', 'Push to talk'); return; }
  r.sending = true;
  els.ptt.disabled = true;
  setLabel(els.ptt, '…', 'Sending');
  try {
    const fd = new FormData();
    fd.append('audio', blob, `clip.${EXT[type.split(';')[0]] || 'webm'}`);
    const res = await fetch('/api/voice_message', {
      method: 'POST', credentials: 'same-origin',
      headers: { 'X-CSRF-Token': (S.me && S.me.csrf) || cookie('lumi_csrf') }, body: fd,
    });
    const data = await res.json().catch(() => ({}));
    if (!res.ok) throw new Error(data.error || `HTTP ${res.status}`);
    els.error.hidden = true;
  } catch (e) {
    els.error.hidden = false;
    els.error.textContent = `Push to talk failed: ${e.message}`;
  } finally {
    r.sending = false;
    els.ptt.disabled = !!(S.snap && S.snap.muted);
    setLabel(els.ptt, '👆', 'Push to talk');
  }
}

function wirePtt(b) {
  b.addEventListener('pointerdown', (e) => {
    if (e.button !== 0 || b.disabled) return;
    e.preventDefault();
    const r = S.rec;
    if (r.tap) { stopRecording(); return; }                 // second tap sends it
    b.setPointerCapture && b.setPointerCapture(e.pointerId);
    r.downAt = Date.now();
    startRecording();
  });
  b.addEventListener('pointerup', () => {
    const r = S.rec;
    if (r.tap || !r.held) return;
    if (Date.now() - r.downAt < TAP_MS) {                    // a tap: keep recording until the next tap
      r.tap = true;
      setLabel(b, '⏺', 'Tap to send');
      return;
    }
    stopRecording();
  });
  b.addEventListener('pointercancel', () => { if (!S.rec.tap) stopRecording(); });
  b.addEventListener('contextmenu', (e) => e.preventDefault());
  // Keyboard: Enter / Space toggles (a click with no pointer: detail === 0).
  b.addEventListener('click', (e) => {
    if (e.detail !== 0 || b.disabled) return;
    const r = S.rec;
    if (r.held) stopRecording(); else { r.tap = true; startRecording(); }
  });
}

/* ---------------- entry point (the Call chip in the chat bar) ---------------- */
function addChip() {
  const mic = $('#mic-toggle');
  if (!mic || $('#call-open') || !S.enabled) return;
  const b = el('button', 'mode-chip call-chip', '📞 Call');
  b.id = 'call-open';
  b.type = 'button';
  b.title = 'Start a voice call (mic stays open, no hold-to-talk)';
  b.addEventListener('click', () => {
    const st = S.snap && S.snap.state;
    if (st === 'active' || st === 'ringing') show(); else startCall();
  });
  mic.after(b);
  render();
}

async function init() {
  try { S.me = await (await fetch('/auth/me', { credentials: 'same-origin' })).json(); } catch (_) { return; }
  if (!S.me || !S.me.user) return;
  let first;
  try { first = await api('/api/call'); } catch (e) { return; }      // 404: call mode is off, no button
  S.enabled = true;
  S.snap = first.state === 'idle' ? null : first;
  S.snapAt = Date.now();
  build();
  const sock = getSocket();
  if (sock) {
    const join = () => sock.emit('call_join');
    sock.on('connect', join);
    if (sock.connected) join();
    sock.on('call_state', applySnap);
    sock.on('call_ended', (d) => window.dispatchEvent(new CustomEvent('lumi:call_hangup', { detail: d })));
  }
  new MutationObserver(queueChip).observe($('#main-content') || document.body, { childList: true, subtree: true });
  addChip();
  if (S.snap && S.snap.state === 'ringing') show();
  if (S.snap && S.snap.state === 'active') { S.minimized = true; render(); }
  syncTimer(S.snap && S.snap.state);
  window.lumiCall = { open: () => (S.snap && S.snap.state === 'active' ? show() : startCall()), show, hide, state: () => S.snap };
}

if (document.readyState === 'loading') document.addEventListener('DOMContentLoaded', init);
else init();
