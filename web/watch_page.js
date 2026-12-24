/* Watch a stream with live English subtitles: opened from the Holodex card (web/activity.js).
 * The video is YouTube's own player; the subtitles come from modules/live_translate.py, which listens to
 * this PC's speakers, so they also work for a video playing anywhere else (open it with no video id).
 * Lines are written with textContent. */

import { player } from './media_player.js';

const CSS = `
.wt { position:fixed; inset:0; z-index:1200; display:flex; flex-direction:column; background:#07090d; color:#fff; }
.wt-bar { display:flex; gap:10px; align-items:center; padding:10px 14px; min-width:0; }
.wt-title { flex:1; min-width:0; white-space:nowrap; overflow:hidden; text-overflow:ellipsis; font-weight:600; font-size:14px; }
.wt-bar button { min-height:36px; padding:0 14px; border-radius:8px; border:1px solid rgba(255,255,255,.28); background:none;
  color:#fff; font:inherit; font-size:13px; cursor:pointer; white-space:nowrap; }
.wt-bar button:hover { background:rgba(255,255,255,.12); }
.wt-bar button:focus-visible { outline:2px solid #fff; outline-offset:2px; }
.wt-bar button[aria-pressed="true"] { background:#fff; color:#07090d; border-color:#fff; }
.wt-stage { flex:1; min-height:0; }
.wt-stage iframe { width:100%; height:100%; border:0; display:block; }
.wt-none { height:100%; display:grid; place-items:center; padding:24px; text-align:center; color:rgba(255,255,255,.72); font-size:15px; line-height:1.5; }
.wt-subs { padding:12px 20px 18px; min-height:132px; display:flex; flex-direction:column; justify-content:flex-end; gap:6px; text-align:center; }
.wt-line { font-size:16px; line-height:1.35; color:rgba(255,255,255,.55); overflow-wrap:anywhere; }
.wt-line.now { font-size:clamp(20px, 2.4vw, 30px); color:#fff; font-weight:600; }
.wt-ja { font-size:14px; font-weight:400; color:rgba(255,255,255,.6); }
.wt-note { font-size:13.5px; color:rgba(255,255,255,.72); }
.wt-note.bad { color:#ff9b9b; }
.wt.no-ja .wt-ja { display:none; }
`;
const VID = /^[0-9A-Za-z_-]{6,20}$/;
let open = null;

function el(tag, cls, text) {
  const n = document.createElement(tag);
  if (cls) n.className = cls;
  if (text != null) n.textContent = text;
  return n;
}

export function openWatch({ api, socket, video = null }) {
  if (open) open();
  player.stop();                         // one thing plays at a time
  if (!document.getElementById('wt-style')) {
    const s = el('style'); s.id = 'wt-style'; s.textContent = CSS; document.head.appendChild(s);
  }
  const back = document.activeElement;
  const root = el('div', 'wt');
  root.setAttribute('role', 'dialog');
  root.setAttribute('aria-modal', 'true');
  root.setAttribute('aria-label', 'Watch with English subtitles');
  const bar = el('div', 'wt-bar');
  const subBtn = el('button', '', 'Start subtitles');
  const jaBtn = el('button', '', 'Japanese text');
  const yt = el('button', '', 'Open on YouTube');
  const x = el('button', '', 'Close');
  for (const b of [subBtn, jaBtn, yt, x]) b.type = 'button';
  const ok = video && VID.test(video.id || '');
  bar.append(el('div', 'wt-title', ok ? `${video.channel}: ${video.title}` : 'Subtitles for this PC’s sound'), subBtn, jaBtn);
  if (ok) bar.appendChild(yt);
  bar.appendChild(x);
  const stage = el('div', 'wt-stage');
  if (ok) {
    const f = el('iframe');
    f.src = `https://www.youtube.com/embed/${video.id}?autoplay=1`;
    f.allow = 'autoplay; encrypted-media; picture-in-picture; fullscreen';
    f.referrerPolicy = 'strict-origin-when-cross-origin';
    f.title = video.title || 'Stream';
    stage.appendChild(f);
  } else {
    stage.appendChild(el('div', 'wt-none', 'Play a Japanese video anywhere on this PC. Its English subtitles appear below.'));
  }
  const subs = el('div', 'wt-subs');
  subs.setAttribute('aria-live', 'polite');
  root.append(bar, stage, subs);
  document.body.appendChild(root);

  let st = { state: 'off', error: '' };
  let lines = [];
  let note = '';
  const running = () => st.state === 'on' || st.state === 'loading';
  let showJa = true;
  try { showJa = localStorage.getItem('lumi-watch-ja') !== '0'; } catch (_) {}
  function draw() {
    root.classList.toggle('no-ja', !showJa);
    jaBtn.setAttribute('aria-pressed', String(showJa));
    subBtn.textContent = running() ? 'Stop subtitles' : 'Start subtitles';
    subs.replaceChildren();
    const last = lines.slice(-2);
    last.forEach((l, i) => {
      const now = i === last.length - 1;
      const d = el('div', `wt-line${now ? ' now' : ''}`, l.en || '…');
      if (now) d.appendChild(el('div', 'wt-ja', l.ja));
      subs.appendChild(d);
    });
    const text = note || (st.state === 'error' ? `Subtitles stopped. ${st.error}`
      : st.state === 'loading' ? 'Loading the speech and translation models. This takes about 15 seconds.'
      : st.state === 'on' && !lines.length ? 'Listening. Lines appear 1 to 3 seconds after each phrase.'
      : st.state === 'off' ? 'Subtitles are off.' : '');
    if (text) subs.appendChild(el('div', `wt-note${note || st.state === 'error' ? ' bad' : ''}`, text));
  }
  async function act(action) {
    note = ''; subBtn.disabled = true;
    if (action === 'start') lines = [];
    try { st = await api('/api/translate', { method: 'POST', csrf: true, body: { action } }); }
    catch (e) { note = e.status === 404 ? 'Restart Lumi once to turn on subtitles.' : e.message; }
    subBtn.disabled = false; draw();
  }
  const onState = (s) => { st = { ...st, ...s }; draw(); };
  const onLine = (l) => {
    const i = lines.findIndex((r) => r.id === l.id);
    if (i >= 0) lines[i] = l; else lines = lines.concat(l).slice(-20);
    draw();
  };
  const sock = socket && socket();
  if (sock) { sock.on('translate_state', onState); sock.on('translate_line', onLine); }
  function close() {
    if (sock) { sock.off('translate_state', onState); sock.off('translate_line', onLine); }
    document.removeEventListener('keydown', onKey);
    if (running()) act('stop');
    root.remove(); open = null;
    if (back && back.focus) back.focus();
  }
  const onKey = (e) => { if (e.key === 'Escape') close(); };
  document.addEventListener('keydown', onKey);
  subBtn.onclick = () => act(running() ? 'stop' : 'start');
  jaBtn.onclick = () => { showJa = !showJa; try { localStorage.setItem('lumi-watch-ja', showJa ? '1' : '0'); } catch (_) {} draw(); };
  yt.onclick = () => window.open(`https://www.youtube.com/watch?v=${video.id}`, '_blank', 'noopener');
  x.onclick = close;
  open = close;
  draw();
  x.focus();
  act('start');
}
