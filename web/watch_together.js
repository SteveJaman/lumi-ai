/* Watch together (modules/watch_together.py): the "Together" tab beside the player on the Watch pages. Lumi, Lux or both
 * watch with you, off until you switch it on here. This page only tells Lumi what plays and shows what she said. */
import { btn, el } from './home_shelves.js';
import { platformOf, player } from './media_player.js';
import { subs } from './subtitles.js';

const CSS = `
.wt { display:grid; gap:12px; align-content:start; padding:2px 2px 12px; font-size:14px; } .wt p { margin:0; } .wt .hs-sub { line-height:1.45; }
.wt-row { display:flex; align-items:center; justify-content:space-between; gap:12px; min-height:40px; } .wt-row input[type=checkbox] { width:18px; height:18px; margin:0; accent-color:var(--accent); }
.wt-row select { min-height:36px; padding:0 10px; border:1px solid var(--border); border-radius:9px; background:var(--bg-elev); color:var(--text); font:inherit; font-size:13.5px; }
.wt-said { display:grid; gap:8px; } .wt-said p { padding:9px 12px; border-radius:12px; background:var(--accent-bg, rgba(255,255,255,.08)); line-height:1.4; }
.wt form { display:flex; gap:8px; } .wt-acts { display:flex; flex-wrap:wrap; gap:8px; }
@media (max-width:760px) { .wt-row, .wt-row select { min-height:44px; } }
`;
const OFTEN = [['rarely', 'Rarely'], ['sometimes', 'Sometimes'], ['often', 'Often']], WHO = [['lumi', 'Lumi'], ['lux', 'Lux'], ['both', 'Both']];
let api = null, st = null, told = '', said = '', socketSeen = null;
const listeners = new Set();
const tell = () => { for (const fn of [...listeners]) fn(); };
async function post(body) {
  st = await api('/api/together', { method: 'POST', csrf: true, body });
  tell();
  return st;
}

/** Once for the page: tells Lumi what plays, only while this is on. */
export function setupTogether(deps) {
  ({ api } = deps);
  if (!document.getElementById('wt-style')) { const s = el('style'); s.id = 'wt-style'; s.textContent = CSS; document.head.append(s); }
  const wire = () => { const s = deps.socket(); if (s && s !== socketSeen) { socketSeen = s; s.on('together_state', (d) => { st = { ...st, ...d }; tell(); }); } };
  const now = () => {
    if (!st?.settings.on) { told = ''; return; }
    wire();
    const v = player.ended() ? null : player.now(), key = v ? `${v.kind}:${v.id}:${v.title}` : '';
    if (key === told) return;
    told = key;
    post({ action: 'now', item: v ? { kind: v.kind, id: v.id, title: v.title, who: v.who, live: !!v.live || v.kind === 'tw', site: platformOf(v) } : { ended: player.ended() } }).catch(() => { told = ''; });
  };
  player.on(now);
  listeners.add(now);
  api('/api/together').then((d) => { st = d; wire(); tell(); }).catch(() => {});
}
export const togetherReady = () => !!st;

/** The tab. Redrawn only when something changed, so a question you're typing stays. */
export function mountTogether(host) {
  const box = el('div', 'wt'), err = el('p', 'hs-sub err'), list = el('div', 'wt-said'), acts = el('div', 'wt-acts'), form = el('form'), q = el('input', 'wb-field'), go = btn('Ask', 'btn');
  const on = el('input'), who = el('select'), often = el('select'), reads = el('input'), voice = el('input');
  const row = (label, input) => { const l = el('label', 'wt-row', label); l.append(input); return l; };
  const act = async (fn, b) => { err.textContent = ''; if (b) b.disabled = true; try { return await fn(); } catch (e) { err.textContent = e.message; return null; } finally { if (b) b.disabled = false; } };
  const change = (d) => act(() => post({ action: 'settings', settings: d }));
  for (const i of [on, reads, voice]) i.type = 'checkbox';
  for (const [s, list2] of [[who, WHO], [often, OFTEN]]) s.append(...list2.map(([v, t]) => { const o = el('option', '', t); o.value = v; return o; }));
  on.onchange = () => change({ on: on.checked });
  who.onchange = () => change({ who: who.value });
  often.onchange = () => change({ often: often.value });
  reads.onchange = () => change({ subtitles: reads.checked });
  voice.onchange = () => change({ voice: voice.checked });
  q.placeholder = 'Ask about the video';
  q.setAttribute('aria-label', 'Ask about the video');
  q.maxLength = 400;
  go.type = 'submit';
  form.append(q, go);
  form.onsubmit = async (e) => { e.preventDefault(); if (q.value.trim() && await act(() => post({ action: 'ask', text: q.value }), go)) q.value = ''; };
  const hush = btn('', 'btn btn-sm', () => act(() => post({ action: st.quiet ? 'talk' : 'hush' }), hush));
  const keep = btn('Remember this', 'btn btn-sm', async () => { const d = await act(() => post({ action: 'remember' }), keep); if (d) { said = `Kept: ${d.answer}`; draw(); } });
  keep.title = 'Keeps one line in her memory: what you watched, and when.';
  acts.append(hush, keep);
  const note = el('p', 'hs-sub'), more = el('div', 'wt'), about = el('p', 'hs-sub', 'She hears the video through the subtitles; she doesn’t see it. What’s said in it stays on this PC, is never kept, and can’t make her do anything.');
  list.setAttribute('aria-live', 'polite');
  more.append(row('Who', who), row('How often they speak', often), row('Speak out loud', voice), row('Let them read the subtitles', reads), list, form, acts, note);
  box.append(row('Watch together', on), more, err, about);
  function draw() {
    if (!st) return;
    const s = st.settings;
    on.checked = s.on; who.value = s.who; often.value = s.often; reads.checked = s.subtitles; voice.checked = s.voice;
    more.hidden = !s.on;
    more.style.display = s.on ? '' : 'none';
    hush.textContent = st.quiet ? 'Talk again' : 'Quiet for 15 minutes';
    list.replaceChildren(...st.said.map((t) => el('p', '', t)));
    note.textContent = said || (s.subtitles && !subs.shows() ? 'No subtitles are being written right now, so they only know the title. Choose Always on in the subtitle settings if you want them to follow a language you understand.' : '');
  }
  listeners.add(draw);
  draw();
  host.replaceChildren(box);
  return () => listeners.delete(draw);
}
