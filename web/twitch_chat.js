/* A Twitch channel's chat with 7TV, BetterTTV and FrankerFaceZ emotes. The 7TV extension doesn't run inside an embedded
 * chat, and other browsers may have no extensions, so Lumi draws the chat herself: this page reads it from Twitch's own chat server without an account, and asks the three emote
 * services for the channel's emotes. A message is sent only when you type and send it (modules/watch.py `say`), as you.
 * Everything from the chat is written with textContent; pictures come only from the four addresses below, built from checked ids.
 * Nothing of it reaches Lumi's chat, tools or memory, and nothing is kept. */

import { btn, el } from './home_shelves.js';

const CSS = `
.tc { display:flex; flex-direction:column; height:100%; min-height:0; position:relative; font-size:14px; }
.tc-rows { flex:1; min-height:0; overflow-y:auto; overscroll-behavior:contain; scrollbar-width:thin; padding:2px 4px; }
.tc-row { padding:3px 6px; line-height:1.55; overflow-wrap:anywhere; color:var(--text); border-radius:6px; } .tc-row.me { background:var(--accent-bg); } .tc-row.note { color:var(--text-dim); font-size:13px; } .tc-row.gone { opacity:.5; }
.tc-row b { font-weight:650; } .tc-row small { margin-right:5px; font-size:11.5px; font-weight:600; color:var(--text-dim); }
.tc-e { position:relative; display:inline-block; vertical-align:middle; min-height:28px; } .tc-e img { display:block; height:28px; width:auto; max-width:130px; } .tc-e img + img { position:absolute; inset:0; margin:auto; }
.tc-new { position:absolute; left:50%; bottom:62px; transform:translateX(-50%); }
.tc-say { flex:none; display:flex; gap:6px; padding:8px 0 0; } .tc-say input { flex:1; min-width:0; min-height:40px; box-sizing:border-box; padding:8px 12px; border:1px solid var(--border); border-radius:var(--shape-input, 10px); background:var(--bg-elev); color:var(--text); font:inherit; }
.tc-err { margin:6px 0 0; font-size:13px; }
.tc-pick { position:absolute; inset:auto 0 58px; max-height:min(320px, 80%); display:flex; flex-direction:column; gap:8px; padding:10px; border:1px solid var(--border); border-radius:12px; background:var(--bg-elev-solid, var(--bg-elev)); box-shadow:0 14px 40px rgba(0,0,0,.35); z-index:2; } .tc-pick[hidden] { display:none; }
.tc-pick input { min-height:36px; padding:6px 10px; border:1px solid var(--border); border-radius:8px; background:var(--bg); color:var(--text); font:inherit; } .tc-grid { display:grid; grid-template-columns:repeat(auto-fill, minmax(48px, 1fr)); gap:4px; overflow-y:auto; }
.tc-grid button { display:grid; place-items:center; height:44px; padding:4px; border:0; border-radius:8px; background:none; cursor:pointer; } .tc-grid button:hover, .tc-grid button:focus-visible { background:var(--bg-hover); outline:none; box-shadow:inset 0 0 0 2px var(--accent); } .tc-grid img { max-width:100%; max-height:34px; }
`;
const still = matchMedia('(prefers-reduced-motion:reduce)');
const url = {
  '7TV': (id) => (/^[0-9A-Za-z]{24,26}$/.test(id) ? `https://cdn.7tv.app/emote/${id}/2x${still.matches ? '_static' : ''}.webp` : ''),
  BetterTTV: (id) => (/^[0-9a-f]{24}$/.test(id) ? `https://cdn.betterttv.net/emote/${id}/2x.webp` : ''),
  FrankerFaceZ: (id) => (/^\d{1,9}$/.test(id) ? `https://cdn.frankerfacez.com/emote/${id}/1` : ''),
  Twitch: (id) => (/^[\w-]{1,80}$/.test(id) ? `https://static-cdn.jtvnw.net/emoticons/v2/${id}/${still.matches ? 'static' : 'default'}/dark/2.0` : ''),
};
const MOST = 200;

/* ── emotes ── */
const kept = new Map();                                    // an emote list, for ten minutes
async function read(address) {
  const had = kept.get(address);
  if (had && Date.now() - had.at < 600000) return had.d;
  const r = await fetch(address, { credentials: 'omit', referrerPolicy: 'no-referrer' });
  if (!r.ok) return null;                                  // the channel has none there
  const d = await r.json();
  kept.set(address, { at: Date.now(), d });
  return d;
}
/** name -> { src, from, over }: everyone's emotes first, so the channel's own win. */
export async function emotesOf(room) {
  const out = new Map(), put = (from, name, id, over) => { const src = url[from](String(id)); if (src && typeof name === 'string' && name && !/\s/.test(name)) out.set(name, { src, from, over: !!over }); };
  const seven = (set) => { for (const e of set?.emotes || []) put('7TV', e.name, e.id, (e.flags & 1) || (e.data?.flags & 256)); };
  const ffz = (d, only) => { for (const [id, s] of Object.entries(d?.sets || {})) if (!only || only.includes(Number(id))) for (const e of s.emoticons || []) if (!e.modifier) put('FrankerFaceZ', e.name, e.id); };
  const better = (list) => { for (const e of list || []) put('BetterTTV', e.code, e.id); };
  const got = await Promise.allSettled(['https://api.frankerfacez.com/v1/set/global', 'https://api.betterttv.net/3/cached/emotes/global', 'https://7tv.io/v3/emote-sets/global',
    `https://api.frankerfacez.com/v1/room/id/${room}`, `https://api.betterttv.net/3/cached/users/twitch/${room}`, `https://7tv.io/v3/users/twitch/${room}`].map(read));
  const [f, b, s, rf, rb, rs] = got.map((x) => (x.status === 'fulfilled' ? x.value : null));
  ffz(f, f?.default_sets); better(b); seven(s); ffz(rf); better(rb?.sharedEmotes); better(rb?.channelEmotes); seven(rs?.emote_set);
  return out;
}

/* ── Twitch's chat lines ── */
const UN = { ':': ';', s: ' ', '\\': '\\', r: '\r', n: '\n' };
/** One line of the chat server: { tags, who, what, text }. */
export function parse(line) {
  const m = /^(?:@(\S+) )?(?::(\S+) )?(\S+)(?: (?!:)([^:]*?))?(?: ?:(.*))?$/s.exec(line);
  if (!m) return null;
  const tags = {};
  for (const t of (m[1] || '').split(';')) { const i = t.indexOf('='); if (i > 0) tags[t.slice(0, i)] = t.slice(i + 1).replace(/\\(.)/g, (_, c) => UN[c] ?? c); }
  return { tags, who: (m[2] || '').split('!')[0], what: m[3], to: (m[4] || '').trim(), text: m[5] || '' };
}
/** A message as words and emotes: [{ text }] and [{ name, src, over }]. Twitch counts whole characters, not UTF-16 halves. */
export function pieces(text, tag, emotes) {
  const chars = [...text], at = new Map(), out = [];
  for (const one of (tag || '').split('/')) {
    const [id, where] = one.split(':');
    for (const r of (where || '').split(',')) { const [a, b] = r.split('-').map(Number); if (id && b >= a && b < chars.length) at.set(a, { end: b, src: url.Twitch(id) }); }
  }
  const words = (s) => { for (const w of s.split(/(\s+)/)) { const e = emotes.get(w); if (e) out.push({ name: w, src: e.src, over: e.over }); else if (w) { const last = out[out.length - 1]; if (last && 'text' in last) last.text += w; else out.push({ text: w }); } } };
  let from = 0;
  for (let i = 0; i < chars.length; i += 1) {
    const e = at.get(i);
    if (!e) continue;
    words(chars.slice(from, i).join(''));
    out.push({ name: chars.slice(i, e.end + 1).join(''), src: e.src, over: false });
    i = e.end; from = i + 1;
  }
  words(chars.slice(from).join(''));
  return out;
}
function image(e) {
  const i = el('img');
  i.alt = e.name; i.title = e.name; i.loading = 'lazy'; i.decoding = 'async'; i.referrerPolicy = 'no-referrer'; i.src = e.src;
  i.addEventListener('error', () => i.replaceWith(e.name));
  return i;
}
function write(row, parts) {
  let last = null;
  for (const p of parts) {
    if ('text' in p) { row.append(p.text); if (p.text.trim()) last = null; } else if (p.over && last) last.append(image(p));      // a 7TV overlay lies on the emote before it
    else { last = el('span', 'tc-e'); last.append(image(p)); row.append(last); }
  }
}

/** opts: login, me(), canSay(), ask() for the permission, send(text). Returns { stop, draw }. */
export function mountTwitchChat(host, { login, me, canSay, ask, send }) {
  if (!document.getElementById('tc-style')) { const s = el('style'); s.id = 'tc-style'; s.textContent = CSS; document.head.append(s); }
  const root = el('div', 'tc'), rows = el('div', 'tc-rows'), down = btn('Newest messages', 'btn btn-sm tc-new', () => { stuck = true; bottom(); }), foot = el('div'), err = el('p', 'hs-sub err tc-err'), pick = el('div', 'tc-pick');
  rows.tabIndex = 0;
  rows.setAttribute('role', 'log');
  rows.setAttribute('aria-live', 'off');                    // a busy chat would never stop talking
  rows.setAttribute('aria-label', `Chat of ${login}`);
  down.hidden = pick.hidden = true;
  root.append(rows, down, pick, foot, err);
  host.replaceChildren(root);
  let ws = null, gone = false, stuck = true, emotes = new Map(), wait = 1000, retry = 0, queue = [], flush = 0, shownAs = null;
  const bottom = () => { rows.scrollTop = rows.scrollHeight; down.hidden = true; };
  rows.addEventListener('scroll', () => { stuck = rows.scrollHeight - rows.scrollTop - rows.clientHeight < 60; if (stuck) down.hidden = true; }, { passive: true });
  function put(row) {
    queue.push(row);
    if (queue.length > MOST) queue.shift();
    if (!flush) flush = setTimeout(() => {
      flush = 0;
      const y = rows.scrollTop, tall = rows.scrollHeight;
      rows.append(...queue.splice(0));
      if (stuck) { while (rows.childElementCount > MOST) rows.firstChild.remove(); bottom(); } else {
        while (rows.childElementCount > MOST * 3) rows.firstChild.remove();
        rows.scrollTop = Math.max(0, y + Math.min(0, rows.scrollHeight - tall));
        down.hidden = false;
      }
    }, 120);
  }
  const note = (text) => put(el('div', 'tc-row note', text));
  function message(m) {
    const act = /^\u0001ACTION (.*)\u0001$/s.exec(m.text), text = act ? act[1] : m.text, row = el('div', 'tc-row'), name = el('b', '', m.tags['display-name'] || m.who), badges = m.tags.badges || '';
    row.dataset.id = m.tags.id || ''; row.dataset.user = m.tags['user-id'] || '';
    if (/^#[0-9a-f]{6}$/i.test(m.tags.color || '')) name.style.color = `color-mix(in oklab, ${m.tags.color} 62%, var(--text))`;      // readable on any theme
    for (const [k, label] of [['broadcaster/', 'Host'], ['moderator/', 'Mod'], ['vip/', 'VIP']]) if (badges.includes(k)) { row.append(el('small', '', label)); break; }
    row.append(name, act ? ' ' : ': ');
    write(row, pieces(text, m.tags.emotes, emotes));
    if (me() && text.toLowerCase().includes(me().toLowerCase())) row.classList.add('me');
    put(row);
  }
  const remove = (test) => { for (const r of [...rows.children, ...queue]) if (test(r)) { r.classList.add('gone'); r.replaceChildren(el('span', '', 'Message removed')); } };
  function connect() {
    if (gone) return;
    const mine = ws = new WebSocket('wss://irc-ws.chat.twitch.tv');
    mine.onopen = () => { for (const s of ['CAP REQ :twitch.tv/tags twitch.tv/commands', `NICK justinfan${10000 + Math.floor(Math.random() * 80000)}`, `JOIN #${login}`]) mine.send(s); };
    mine.onmessage = (e) => {
      if (mine !== ws || typeof e.data !== 'string') return;
      for (const line of e.data.split('\r\n')) {
        const m = line && parse(line);
        if (!m) continue;
        if (m.what === 'PING') mine.send('PONG :tmi.twitch.tv');
        else if (m.what === 'PRIVMSG') message(m);
        else if (m.what === 'USERNOTICE') { if (m.tags['system-msg']) note(m.tags['system-msg']); if (m.text) message({ ...m, who: m.tags.login || '' }); }
        else if (m.what === 'CLEARMSG') remove((r) => r.dataset.id && r.dataset.id === m.tags['target-msg-id']);
        else if (m.what === 'CLEARCHAT') { const u = m.tags['target-user-id']; if (u) remove((r) => r.dataset.user === u); else { queue = []; rows.replaceChildren(); note('A moderator cleared the chat.'); } }
        else if (m.what === 'ROOMSTATE' && /^\d+$/.test(m.tags['room-id'] || '')) { if (wait !== 0) { wait = 0; note(`Reading the chat of ${login}.`); emotesOf(m.tags['room-id']).then((x) => { if (!gone) { emotes = x; if (!pick.hidden) grid(''); } }); } }
        else if (m.what === 'RECONNECT') mine.close();
      }
    };
    mine.onclose = () => { if (gone || mine !== ws) return; if (wait === 0) note('The chat was cut off. Connecting again…'); wait = Math.min(30000, Math.max(1000, wait * 2)); retry = setTimeout(connect, wait); };
  }

  /* ── writing ── */
  function grid(find) {
    const box = pick.querySelector('.tc-grid'), text = find.toLowerCase(), all = [...emotes].filter(([n]) => n.toLowerCase().includes(text)).reverse().slice(0, 240);
    box.replaceChildren(...(all.length ? all.map(([name, e]) => { const b = btn('', '', () => { insert(name); }); b.setAttribute('aria-label', name); b.title = `${name} (${e.from})`; b.append(image({ name, src: e.src })); return b; }) : [el('p', 'hs-sub', 'No emote with that name.')]));
  }
  let field = null;
  function insert(name) {
    const a = field.selectionStart, before = field.value.slice(0, a), after = field.value.slice(field.selectionEnd), text = `${before && !/\s$/.test(before) ? ' ' : ''}${name} `;
    field.value = before + text + after;
    field.focus();
    field.selectionStart = field.selectionEnd = a + text.length;
  }
  function draw() {
    const can = canSay();
    if (can === shownAs) return;                            // keep what you're typing
    shownAs = can;
    if (!can) { foot.className = 'tc-say'; foot.replaceChildren(btn('Write in this chat', 'btn btn-sm', ask)); return; }
    const form = el('form', 'tc-say'), open = btn('Emotes', 'btn btn-sm', () => { pick.hidden = !pick.hidden; open.setAttribute('aria-expanded', String(!pick.hidden)); if (!pick.hidden) { grid(''); pick.querySelector('input').focus(); } }), go = el('button', 'btn btn-sm btn-primary', 'Send');
    field = el('input'); field.maxLength = 500; field.placeholder = 'Say something as you'; field.setAttribute('aria-label', `Message to the chat of ${login}`); field.autocomplete = 'off';
    go.type = 'submit'; open.setAttribute('aria-expanded', 'false');
    let tab = null;                                         // Tab goes through the emotes that start with what you typed
    field.addEventListener('keydown', (e) => {
      if (e.key !== 'Tab' || e.shiftKey) { if (e.key !== 'Shift') tab = null; return; }
      const a = field.selectionStart, word = /\S+$/.exec(field.value.slice(0, a))?.[0];
      if (!tab) { if (!word) return; const w = word.toLowerCase(), all = [...emotes.keys()].filter((n) => n.toLowerCase().startsWith(w)).sort((x, y) => x.length - y.length); if (!all.length) return; tab = { all, i: -1, at: a - word.length, len: word.length }; }
      e.preventDefault();
      tab.i = (tab.i + 1) % tab.all.length;
      const n = tab.all[tab.i];
      field.setRangeText(n, tab.at, tab.at + tab.len, 'end');
      tab.len = n.length;
    });
    form.addEventListener('submit', async (e) => {
      e.preventDefault();
      const text = field.value.trim();
      if (!text) return;
      go.disabled = true; err.textContent = '';
      try { await send(text); field.value = ''; stuck = true; bottom(); } catch (x) { err.textContent = x.message; }
      go.disabled = false; field.focus();
    });
    form.append(field, open, go);
    const find = el('input'); find.type = 'search'; find.placeholder = 'Find an emote'; find.setAttribute('aria-label', 'Find an emote'); find.addEventListener('input', () => grid(find.value.trim()));
    pick.replaceChildren(find, el('div', 'tc-grid'));
    pick.addEventListener('keydown', (e) => { if (e.key === 'Escape') { e.stopPropagation(); pick.hidden = true; open.setAttribute('aria-expanded', 'false'); field.focus(); } });
    foot.className = ''; foot.replaceChildren(form);
  }
  draw();
  connect();
  return { draw, stop() { gone = true; clearTimeout(retry); clearTimeout(flush); ws?.close(); root.remove(); } };
}
