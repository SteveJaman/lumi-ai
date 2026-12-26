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
.own-bar { display:flex; flex-wrap:wrap; gap:8px; align-items:center; margin:12px 0; }
.own-list { list-style:none; margin:0; padding:0; }
.own-item { padding:12px 0; border-top:1px solid var(--border); display:grid; grid-template-columns:minmax(0,1fr) auto; gap:4px 16px; }
.own-text { margin:0; font-size:14px; line-height:1.5; overflow-wrap:anywhere; }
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
const BASIS = { meant: 'she meant it', played: 'said as a joke', happened: 'happened in a talk', yours: 'you wrote this' };
const SWITCHES = [
  ['talk', 'Talk to each other', 'Lumi and Lux carry on between themselves.'],
  ['reach_out', 'Start talking to you', 'When it has been quiet and one of them has something to say. Works on its own, whether or not they talk to each other. Never in a full-screen app, Gaming Mode, Focus or Do not disturb.'],
  ['own_memory', 'Remember their own opinions', 'They keep what they think, plan and joke about, without asking each time. Nothing about you goes in here. You can change or delete all of it below.'],
  ['curiosity', 'Look things up while you’re away', 'At most two short web searches a day each, only for things they got curious about themselves. Your name and what you say are never searched.'],
  ['glance', 'Look at the window in front', 'At most once every ten minutes, on this PC only. Never sign-in pages, banks, password managers, mail or private windows. The picture is thrown away at once; what they saw is forgotten after a few minutes.'],
];

function when(t) {
  const d = (Date.now() / 1000 - t) / 86400;
  return d < 1 ? 'today' : d < 2 ? 'yesterday' : d < 14 ? `${Math.floor(d)} days ago` : new Date(t * 1000).toLocaleDateString();
}

export function mountOwn(host, { api }) {
  if (!document.getElementById('own-style')) {
    const s = el('style'); s.id = 'own-style'; s.textContent = CSS; document.head.append(s);
  }
  const state = { items: [], who: '', editing: 0 };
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
    box.addEventListener('change', async () => {
      box.disabled = true;
      try { draw(await api('/api/inner_life/settings', { method: 'POST', body: { [key]: box.checked }, csrf: true })); say('Saved.'); }
      catch (e) { box.checked = !box.checked; say(e.message || 'That didn’t save. Try again.'); }
      box.disabled = false;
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
    cancel.addEventListener('click', () => { state.editing = 0; rows(); });
    f.addEventListener('submit', (e) => {
      e.preventDefault();
      act({ do: item ? 'edit' : 'add', id: item ? item.id : undefined, who: who.value, kind: kind.value, text: text.value, about: about.value }, 'Saved.');
    });
    setTimeout(() => text.focus(), 0);
    return f;
  }
  async function act(body, done) {
    try { state.editing = 0; draw(await api('/api/inner_life', { method: 'POST', body, csrf: true })); say(done); }
    catch (e) { say(e.message || 'That didn’t work. Try again.'); }
  }
  function rows() {
    list.replaceChildren();
    if (state.editing === -1) { const li = el('li', 'own-item'); li.append(form(null)); list.append(li); }
    const shown = state.items.filter((x) => !state.who || x.who === state.who);
    if (!shown.length && state.editing !== -1) list.append(el('li', 'own-item own-meta', 'Nothing yet. It fills up as they talk, or add something yourself.'));
    for (const x of shown) {
      const li = el('li', 'own-item'); li.dataset.who = x.who;
      if (state.editing === x.id) { li.append(form(x)); list.append(li); continue; }
      li.append(el('p', 'own-text', x.text));
      const acts = el('div', 'own-acts');
      const edit = el('button', 'btn btn-sm', 'Edit'); edit.type = 'button';
      edit.addEventListener('click', () => { state.editing = x.id; rows(); });
      const del = el('button', 'btn btn-sm btn-danger', 'Delete'); del.type = 'button';
      del.addEventListener('click', () => act({ do: 'delete', id: x.id }, 'Deleted.'));
      acts.append(edit, del);
      const meta = el('div', 'own-meta');
      meta.append(el('b', '', WHO[x.who]), `, ${(KINDS[x.kind] || x.kind).toLowerCase()}: ${x.about}. ${when(x.changed)}, ${BASIS[x.basis]}${x.times > 1 ? `, said ${x.times} times` : ''}.`);
      li.append(acts, meta);
      if (x.before) li.append(el('p', 'own-quote', `Used to think: ${x.before}`));
      if (x.quote) li.append(el('p', 'own-quote', `From: ${x.quote}`));
      list.append(li);
    }
    wipe.hidden = !state.items.length;
  }
  function draw(res) {
    state.items = res.items || [];
    for (const k of Object.keys(boxes)) { boxes[k].checked = !!res.settings[k]; boxes[k].disabled = false; }
    rows();
  }
  filter.addEventListener('change', () => { state.who = filter.value; rows(); });
  add.addEventListener('click', () => { state.editing = -1; rows(); });
  wipe.addEventListener('click', () => {
    if (confirm(`Delete all ${state.items.length} things Lumi and Lux keep about themselves? This can’t be undone.`)) act({ do: 'clear' }, 'All deleted.');
  });
  api('/api/inner_life').then(draw).catch((e) => say(e.message || 'Couldn’t load this. Reload the page.'));
  return { unsaved: () => false };
}
