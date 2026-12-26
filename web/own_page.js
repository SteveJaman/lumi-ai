/* The Characters page's "Their own" tab (host only): what Lumi and Lux keep about themselves (modules/inner_life.py),
 * and what they may do on their own. Kept apart from the Memory page, which is about you.
 * Everything from the server is written with textContent. */

import { el } from './claude_ui.js';

const CSS = `
.own { display:grid; gap:22px; max-width:880px; }
.own h2 { margin:0 0 4px; font-size:17px; }
.own p { margin:0; color:var(--text-dim); font-size:13px; line-height:1.5; max-width:68ch; }
.own-switches { display:grid; gap:2px; margin-top:12px; }
.own-switch { display:grid; grid-template-columns:auto minmax(0,1fr); gap:12px; align-items:start; padding:10px 0; cursor:pointer; }
.own-switch input { width:18px; height:18px; margin:2px 0 0; accent-color:var(--accent); }
.own-switch b { display:block; font-size:14px; font-weight:600; }
.own-bar .select { width:auto; }
.own-bar { display:flex; flex-wrap:wrap; gap:8px; align-items:center; margin:12px 0; }
.own-list { list-style:none; margin:0; padding:0; }
.own-item { padding:12px 0; border-top:1px solid var(--border); display:grid; grid-template-columns:minmax(0,1fr) auto; gap:4px 16px; }
.own .own-text { color:var(--text); font-size:14px; line-height:1.5; overflow-wrap:anywhere; }
.own-meta, .own-quote { color:var(--text-dim); font-size:12.5px; line-height:1.5; }
.own-meta b { color:var(--persona-lumi, var(--accent)); font-weight:600; }
.own-item[data-who="lux"] .own-meta b { color:var(--persona-lux, #FF5A64); }
.own-item[data-who="both"] .own-meta b { color:var(--text); }
.own-quote { grid-column:1; margin:2px 0 0; }
.own-acts { display:flex; gap:6px; align-items:start; grid-row:1 / span 2; grid-column:2; }
.own-form { grid-column:1 / -1; display:grid; gap:8px; }
.own-note { min-height:1.4em; font-size:13px; color:var(--text-dim); }
`;
const WHO = { lumi: 'Lumi', lux: 'Lux', both: 'Both' };
const KINDS = { opinion: 'Opinion', taste: 'Taste', interest: 'Curious about', plan: 'Plan', open: 'Undecided', joke: 'Running joke', moment: 'Something that happened' };
const BASIS = { meant: 'said and meant', played: 'said as a joke', happened: 'happened in a talk', yours: 'you wrote this' };
const SWITCHES = [
  ['talk', 'Talk to each other', 'Lumi and Lux carry on between themselves.'],
  ['reach_out', 'Start talking to you', 'When it has been quiet and one of them has something to say. Works on its own, whether or not they talk to each other. Never in a full-screen app, Gaming Mode, Focus or Do not disturb.'],
  ['own_memory', 'Remember their own opinions', 'They keep what they think, plan and joke about, without asking each time. They’re told to leave you out, and what mentions you is thrown away. Turning this off stops both keeping and using them. What is already there stays until you delete it. While it’s off, shared memories between them ask with a card again, as before.'],
  ['curiosity', 'Look things up while you’re away', 'At most two short web searches a day each, only for things they got curious about themselves. Your name is never searched, nor a subject you brought up in the last month.'],
  ['glance', 'Look at the window in front', 'They look only at games, videos, music and a few well-known sites. Never at mail, chats, documents, banks or sign-in pages. In Chrome and Edge a private window on one of those sites can’t always be told apart. At most once every ten minutes, on this PC only. The picture is thrown away at once, and what they saw is forgotten after a few minutes.'],
];

function when(t) {
  const d = (Date.now() / 1000 - t) / 86400;
  return d < 1 ? 'today' : d < 2 ? 'yesterday' : d < 14 ? `${Math.floor(d)} days ago` : new Date(t * 1000).toLocaleDateString();
}

export function mountOwn(host, { api }) {
  if (!document.getElementById('own-style')) {
    const s = el('style'); s.id = 'own-style'; s.textContent = CSS; document.head.append(s);
  }
  // open: the one form being written, { id (-1 for a new one), node, dirty() }. drawn: the list's rows by key, kept between redraws.
  const state = { items: [], who: '', open: null, drawn: new Map() };
  const root = el('div', 'own');
  const may = el('section');
  const switches = el('div', 'own-switches');
  may.append(el('h2', '', 'What they may do on their own'), switches);
  const boxes = {};
  for (const [key, label, about] of SWITCHES) {
    const row = el('label', 'own-switch');
    const box = el('input'); box.type = 'checkbox'; box.id = `own-${key}`; box.disabled = true;
    const text = el('span');
    text.append(el('b', '', label), el('p', '', about));
    row.append(box, text);
    switches.append(row);
    boxes[key] = box;
    // Not disabled while saving: a disabled box drops the keyboard focus.
    let saving = false;
    box.addEventListener('click', (e) => { if (saving) e.preventDefault(); });
    box.addEventListener('change', async () => {
      saving = true;
      try { draw(await api('/api/inner_life/settings', { method: 'POST', body: { [key]: box.checked }, csrf: true })); say('Saved.'); }
      catch (e) { box.checked = !box.checked; say(e.message || 'That didn’t save. Try again.'); }
      saving = false;
    });
  }
  const mine = el('section');
  const bar = el('div', 'own-bar');
  const filter = el('select', 'select');
  filter.setAttribute('aria-label', 'Whose');
  for (const [v, t] of [['', 'Lumi and Lux'], ['lumi', 'Lumi'], ['lux', 'Lux'], ['both', 'Shared by both']]) filter.add(new Option(t, v));
  const add = el('button', 'btn btn-sm', 'Add one'); add.type = 'button';
  const wipe = el('button', 'btn btn-sm btn-danger', 'Delete all'); wipe.type = 'button';
  bar.append(filter, add, wipe);
  const note = el('div', 'own-note'); note.setAttribute('role', 'status');
  const list = el('ul', 'own-list');
  mine.append(el('h2', '', 'What they keep about themselves'),
    el('p', '', 'Their opinions, plans and jokes, taken from their own words. These are theirs, not facts about you or the world.'), bar, note, list);
  root.append(may, mine);
  host.append(root);
  const say = (t) => { note.textContent = t || ''; };

  function form(item) {
    const f = el('form', 'own-form');
    const text = el('textarea', 'textarea'); text.rows = 2; text.maxLength = 240; text.required = true; text.value = item ? item.text : '';
    text.setAttribute('aria-label', 'What she thinks');
    const about = el('input', 'input'); about.maxLength = 60; about.value = item ? item.about : ''; about.placeholder = 'Subject, a word or two';
    about.setAttribute('aria-label', 'Subject');
    const who = el('select', 'select'); who.setAttribute('aria-label', 'Whose');
    for (const k of Object.keys(WHO)) who.add(new Option(WHO[k], k));
    const kind = el('select', 'select'); kind.setAttribute('aria-label', 'Kind');
    for (const k of Object.keys(KINDS)) kind.add(new Option(KINDS[k], k));
    if (item) { kind.value = item.kind; who.value = item.who; who.disabled = true; }
    const row = el('div', 'own-bar');
    const save = el('button', 'btn btn-sm btn-primary', 'Save'); save.type = 'submit';
    const cancel = el('button', 'btn btn-sm', 'Cancel'); cancel.type = 'button';
    row.append(who, kind, save, cancel);
    f.append(text, about, row);
    const values = () => JSON.stringify([text.value, about.value, item ? kind.value : '']);
    const first = values();
    const open = { id: item ? item.id : -1, node: f, text, dirty: () => values() !== first };
    let saving = false;
    cancel.addEventListener('click', () => close(open));
    f.addEventListener('submit', async (e) => {
      e.preventDefault();
      if (saving) return;
      saving = true;
      const res = await send({ do: item ? 'edit' : 'add', id: item ? item.id : undefined, who: who.value, kind: kind.value, text: text.value, about: about.value });
      saving = false;
      if (!res) return;                              // it stays open, with what you wrote
      close(open, res);
      say('Saved.');
    });
    return open;
  }
  const lost = (node) => { const a = document.activeElement; return !a || a === document.body || !!node?.contains(a); };
  const toEdit = (id) => {                           // that item's Edit button, or Add one when it isn't listed
    const b = state.drawn.get(id)?.li.querySelector('.own-edit');
    (b || add).focus();
  };
  /** Is it fine to drop what's being written? */
  const mayDrop = () => !state.open?.dirty() || confirm('Discard your unsaved changes?');
  function start(item) {
    const id = item ? item.id : -1;
    if (state.open?.id !== id) {
      if (!mayDrop()) return;
      state.open = form(item);
      rows();
    }
    state.open.text.focus();
  }
  /** Close that form (unless another has been opened since) and give the focus back. */
  function close(open, res) {
    const mine = state.open === open;
    const move = mine && lost(open.node);
    if (mine) state.open = null;
    if (res) draw(res); else rows();
    if (move) toEdit(open.id);
  }
  async function send(body) {
    try { return await api('/api/inner_life', { method: 'POST', body, csrf: true }); }
    catch (e) { say(e.message || 'That didn’t work. Try again.'); return null; }
  }
  async function remove(x) {
    if (!confirm(`Delete “${x.text}”? This can’t be undone.`)) return;
    const li = state.drawn.get(x.id)?.li;
    const at = shown().findIndex((y) => y.id === x.id);
    const later = shown().slice(at + 1).map((y) => y.id);
    const res = await send({ do: 'delete', id: x.id });
    if (!res) return;
    const move = lost(li);
    draw(res);
    say('Deleted.');
    if (move) toEdit(later.find((id) => state.drawn.has(id)));
  }
  // What's listed: the chosen filter, and always the one being edited, so its text is never taken away.
  const shown = () => state.items.filter((x) => !state.who || x.who === state.who || state.open?.id === x.id);

  function row(x) {
    const li = el('li', 'own-item'); li.dataset.who = x.who;
    li.append(el('p', 'own-text', x.text));
    const acts = el('div', 'own-acts');
    const edit = el('button', 'btn btn-sm own-edit', 'Edit'); edit.type = 'button';
    edit.addEventListener('click', () => start(x));
    const del = el('button', 'btn btn-sm btn-danger', 'Delete'); del.type = 'button';
    del.addEventListener('click', () => remove(x));
    acts.append(edit, del);
    const meta = el('div', 'own-meta');
    meta.append(el('b', '', WHO[x.who]), `, ${(KINDS[x.kind] || x.kind).toLowerCase()}: ${x.about} (${when(x.changed)}, ${BASIS[x.basis]}${x.times > 1 ? `, said ${x.times} times` : ''})`);
    li.append(acts, meta);
    if (x.before) li.append(el('p', 'own-quote', `Used to think: ${x.before}`));
    if (x.quote) li.append(el('p', 'own-quote', `From: ${x.quote}`));
    return li;
  }
  // Only rows that changed are rebuilt, and the open form's row is never rebuilt or moved: moving it would drop the focus.
  function rows() {
    const want = [];                                 // [key, what it shows, build]
    const open = state.open;
    const holder = () => { const li = el('li', 'own-item'); li.dataset.who = state.items.find((x) => x.id === open.id)?.who || ''; li.append(open.node); return li; };
    if (open?.id === -1) want.push([-1, open, holder]);
    for (const x of shown()) {
      if (open?.id === x.id) want.push([x.id, open, holder]);
      else want.push([x.id, JSON.stringify([x, when(x.changed)]), () => row(x)]);
    }
    if (open && open.id !== -1 && !state.items.some((x) => x.id === open.id)) want.unshift([open.id, open, holder]);   // gone meanwhile
    if (!want.length) want.push(['empty', '', () => el('li', 'own-item own-meta', 'Nothing yet. It fills up as they talk, or add something yourself.')]);
    const next = new Map();
    for (const [key, sig, build] of want) {
      const old = state.drawn.get(key);
      next.set(key, old && old.sig === sig ? old : { sig, li: build() });
    }
    const keep = new Set([...next.values()].map((d) => d.li));
    for (const li of [...list.children]) if (!keep.has(li)) li.remove();
    [...next.values()].forEach(({ li }, i) => { if (list.children[i] !== li) list.insertBefore(li, list.children[i] || null); });
    state.drawn = next;
    wipe.hidden = !state.items.length;
  }
  function draw(res) {
    state.items = res.items || [];
    for (const k of Object.keys(boxes)) { boxes[k].checked = !!res.settings[k]; boxes[k].disabled = false; }
    rows();
  }
  filter.addEventListener('change', () => { state.who = filter.value; rows(); });
  add.addEventListener('click', () => start(null));
  wipe.addEventListener('click', async () => {
    try { draw(await api('/api/inner_life')); } catch (_) { /* ask with the count on screen */ }
    const n = state.items.length;
    if (!n) return;
    if (!confirm(`Delete ${n === 1 ? 'the one thing' : `all ${n} things`} Lumi and Lux keep about themselves? This can’t be undone.`)) return;
    const res = await send({ do: 'clear' });
    if (!res) return;
    if (state.open && state.open.id !== -1) state.open = null;   // an edit of something now deleted; a new note stays
    draw(res);
    say('All deleted.');
    if (lost(wipe)) add.focus();
  });
  api('/api/inner_life').then(draw).catch((e) => say(e.message || 'Couldn’t load this. Reload the page.'));
  return { unsaved: () => !!state.open?.dirty() };
}
