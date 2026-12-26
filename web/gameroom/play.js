/* For somebody you invited: one table, opened by the key behind the # of the link (it isn't sent anywhere but in the header). */
import { el, face, button, mountTable } from './table.js';
const root = document.getElementById('room');
if (matchMedia('(prefers-color-scheme: light)').matches) document.documentElement.dataset.theme = 'light';
const key = location.hash.slice(1) || sessionStorage.getItem('lumi-play') || '';
if (location.hash) { sessionStorage.setItem('lumi-play', key); history.replaceState(null, '', location.pathname); }
let library = [];
async function call(url, body) {
  const r = await fetch(url, { method: body ? 'POST' : 'GET', headers: { 'X-Play-Key': key, 'Content-Type': 'application/json' }, body: body ? JSON.stringify(body) : undefined, credentials: 'omit', cache: 'no-store' });
  const d = await r.json().catch(() => ({})); if (!r.ok) throw Object.assign(new Error(d.error || 'That didn’t work.'), { status: r.status }); if (d.library) library = d.library; return d;
}
function sit(m) {
  const box = el('div', 'hello'), pics = el('div', 'pics'); m.seats.filter((s) => s.kind !== 'open').forEach((s) => pics.append(face(s, 'talk', 64)));
  const free = m.seats.some((s) => s.kind === 'open'); const f = el('form'), l = el('label', '', 'Your name'), i = el('input', 'input'), err = el('p', 'gr-said bad'); err.hidden = true;
  i.maxLength = 20; i.required = true; i.autocomplete = 'nickname'; i.value = m.me || ''; l.append(i); const b = el('button', 'btn btn-primary', free ? 'Sit down and play' : 'Watch the match'); f.append(l, b);
  f.addEventListener('submit', async (e) => { e.preventDefault(); b.disabled = true; try { await call('/api/play', { do: 'sit', name: i.value }); play(); } catch (x) { err.textContent = x.message; err.hidden = false; b.disabled = false; } });
  box.append(pics, el('h1', '', `You’re invited to ${library[0]?.name || 'a game'}`), el('p', 'dim', `At the table: ${m.seats.filter((s) => s.kind !== 'open').map((s) => s.name).join(', ')}. ${library[0]?.rules || ''}`), f, err); root.replaceChildren(box); i.focus();
}
function play() {
  mountTable(root, { guest: true, get: (v) => call(`/api/play?since=${v}`), post: (b) => call('/api/play', b), game: (id) => library.find((g) => g.id === id), leave: () => location.reload(), open: () => location.reload() });
}
try { const m = await call('/api/play'); if (m.me && (m.seat != null || !m.seats.some((s) => s.kind === 'open'))) play(); else sit(m); }
catch (e) { const box = el('div', 'hello'); box.append(el('h1', '', 'This table isn’t open'), el('p', '', key ? e.message : 'Open the whole link you were sent, with everything after the #.')); if (key && e.status !== 403) box.append(button('btn', 'Try again', () => location.reload())); root.replaceChildren(box); }
