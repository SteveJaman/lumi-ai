/* Subtitles for any sound on this PC (another program, a video file, a browser): opened from Watch. A video that plays in Lumi has
 * them under its own player (web/media_player.js); the lines are the same ones (web/subtitles.js). */

import { player } from './media_player.js';
import { subs } from './subtitles.js';

const CSS = `
.wt { position:fixed; inset:0; z-index:1200; display:flex; flex-direction:column; background:#07090d; color:#fff; }
.wt-bar { display:flex; gap:10px; align-items:center; padding:10px 14px; min-width:0; }
.wt-title { flex:1; min-width:0; white-space:nowrap; overflow:hidden; text-overflow:ellipsis; font-weight:600; font-size:14px; }
.wt-bar button { min-height:36px; padding:0 14px; border-radius:8px; border:1px solid rgba(255,255,255,.28); background:none;
  color:#fff; font:inherit; font-size:13px; cursor:pointer; white-space:nowrap; }
.wt-bar button:hover { background:rgba(255,255,255,.12); }
.wt-bar button:focus-visible { outline:2px solid #fff; outline-offset:2px; }
.wt-bar button[aria-pressed="true"] { background:#fff; color:#07090d; border-color:#fff; }
.wt-none { flex:1; min-height:0; display:grid; place-items:center; padding:24px; text-align:center; color:rgba(255,255,255,.72); font-size:15px; line-height:1.5; }
.wt .subs { flex:none; height:calc(var(--subs-size, 26px) * 7 + 30px); padding-bottom:22px; }
`;
let open = null;

function el(tag, cls, text) {
  const n = document.createElement(tag);
  if (cls) n.className = cls;
  if (text != null) n.textContent = text;
  return n;
}

export function openWatch({ api, socket }) {
  if (open) open();
  player.stop();                         // one thing plays at a time
  if (!document.getElementById('wt-style')) {
    const s = el('style'); s.id = 'wt-style'; s.textContent = CSS; document.head.appendChild(s);
  }
  subs.setup({ api, socket });
  const back = document.activeElement;
  const root = el('div', 'wt');
  root.setAttribute('role', 'dialog');
  root.setAttribute('aria-modal', 'true');
  root.setAttribute('aria-label', 'Subtitles for this PC’s sound');
  const bar = el('div', 'wt-bar'), subBtn = el('button'), setBtn = el('button', '', 'Settings'), x = el('button', '', 'Close');
  for (const b of [subBtn, setBtn, x]) b.type = 'button';
  bar.append(el('div', 'wt-title', 'Subtitles for this PC’s sound'), subBtn, setBtn, x);
  const text = el('div', 'subs');
  text.setAttribute('aria-live', 'polite');
  subs.wanted = () => true;
  root.append(bar, el('div', 'wt-none', 'Play anything on this PC: a video file, a stream, another browser. Its subtitles appear below.'), text);
  document.body.appendChild(root);
  function draw() {
    setBtn.textContent = subs.status() ? `Settings: ${subs.status()}` : 'Settings';
    text.style.setProperty('--subs-size', `${{ s: 20, m: 26, l: 34, xl: 44 }[subs.look().size]}px`);
    subBtn.textContent = subs.isOn() ? 'Stop subtitles' : 'Start subtitles';
    subs.draw(text);
  }
  const off = subs.on(draw);
  function close() {
    off();
    document.removeEventListener('keydown', onKey);
    subs.wanted = () => !!player.now();
    subs.set(false);
    root.remove(); open = null;
    if (back && back.focus) back.focus();
  }
  const onKey = (e) => { if (e.key === 'Escape' && !document.querySelector('.sset')) close(); };
  document.addEventListener('keydown', onKey);
  subBtn.onclick = () => subs.set(!subs.isOn());
  setBtn.onclick = () => subs.settings(setBtn);
  x.onclick = close;
  open = close;
  x.focus();
  subs.set(true);
  draw();
}
