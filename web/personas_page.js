/* Personas (nav "Personas", host only): who is in Lumi's chat (modules/personas.py).
 * Lumi (her profile; the full editor is the Persona page), Lux (LUX.md + LUX_LORE.md) and
 * personas you add: name, tagline, accent colour, personality, backstory and voice.
 * "Talk to her" hands the chat to that persona; Duo is Lumi and Lux together.
 * Everything from the server is written with textContent or as input values.
 */

const CSS = `
.ps { display:grid; grid-template-columns:minmax(220px, 300px) minmax(0, 1fr); gap:16px; align-items:start; }
.ps-list { display:flex; flex-direction:column; gap:8px; }
.ps-card { --c: var(--accent); display:grid; grid-template-columns:48px minmax(0,1fr); gap:10px; align-items:center;
  text-align:left; font:inherit; color:var(--text); background:var(--bg-elev); border:1px solid var(--border);
  border-radius:14px; padding:10px 12px; cursor:pointer; position:relative; min-height:68px; }
.ps-card:hover { border-color:color-mix(in srgb, var(--c) 55%, var(--border)); }
.ps-card.sel { border-color:var(--c); box-shadow:inset 3px 0 0 var(--c); }
.ps-card:focus-visible { outline:2px solid var(--c); outline-offset:2px; }
.ps-av { width:48px; height:48px; border-radius:50%; object-fit:cover; display:grid; place-items:center;
  font-weight:800; font-size:20px; color:#fff; background:var(--c); border:2px solid var(--c); }
.ps-name { font-weight:700; display:flex; align-items:center; gap:6px; }
.ps-tag { color:var(--text-dim); font-size:12px; overflow:hidden; text-overflow:ellipsis; white-space:nowrap; }
.ps-live { font-size:10px; font-weight:800; color:var(--c); border:1px solid var(--c); border-radius:999px; padding:0 6px; }
.ps-new { border-style:dashed; justify-content:center; grid-template-columns:1fr; text-align:center; color:var(--text-dim); }
.ps-detail { border:1px solid var(--border); border-radius:16px; background:var(--bg-elev); overflow:hidden; }
.ps-hero { --c: var(--accent); display:grid; grid-template-columns:88px minmax(0,1fr); gap:6px 16px; align-items:center;
  padding:18px 20px; background:linear-gradient(120deg, color-mix(in srgb, var(--c) 22%, transparent), transparent 70%);
  border-bottom:1px solid var(--border); }
.ps-hero .ps-av { width:88px; height:88px; font-size:36px; }
.ps-hero h2 { margin:0; font-size:24px; }
.ps-hero p { margin:4px 0 0; color:var(--text-dim); max-width:60ch; }
.ps-hero .ps-acts { grid-column:2; }
.ps-form { display:flex; flex-direction:column; gap:14px; padding:18px 20px; }
.ps-form label { display:flex; flex-direction:column; gap:6px; font-size:12px; font-weight:700; color:var(--text-dim); }
.ps-form input, .ps-form textarea, .ps-form select { font:inherit; font-size:14px; font-weight:400; color:var(--text);
  background:var(--bg); border:1px solid var(--border); border-radius:10px; padding:8px 10px; min-width:0; }
html[data-ds][data-surface="web"] .ps-form input[type="color"], .ps-form input[type="color"] { padding:3px !important; height:40px; width:100%; cursor:pointer; }
.ps-form input[type="color"]::-webkit-color-swatch-wrapper { padding:0; }
.ps-form input[type="color"]::-webkit-color-swatch { border:0; border-radius:7px; }
.ps-form textarea, html[data-ds][data-surface="web"] .ps-form textarea { min-height:180px !important; height:auto !important; resize:vertical; line-height:1.5; }
.ps-form .ps-ro { white-space:pre-wrap; font-weight:400; font-size:14px; color:var(--text); background:var(--bg);
  border:1px solid var(--border); border-radius:10px; padding:10px 12px; max-height:260px; overflow:auto; }
.ps-row { display:grid; grid-template-columns:minmax(0,1fr) 120px; gap:12px; }
.ps-acts { display:flex; flex-wrap:wrap; gap:8px; align-items:center; }
.ps-hint { color:var(--text-dim); font-size:12px; font-weight:400; }
.ps-msg { font-size:13px; }
.ps-msg.err { color:#e5534b; }
@media (max-width: 760px) {
  .ps { grid-template-columns:1fr; }
  .ps-hero { grid-template-columns:64px minmax(0,1fr); }
  .ps-hero .ps-av { width:64px; height:64px; font-size:26px; grid-row:span 1; }
  .ps-hero .ps-acts { grid-column:1 / -1; }
  .ps-row { grid-template-columns:1fr; }
}
`;

const el = (tag, props = {}, ...kids) => {
  const n = Object.assign(document.createElement(tag), props);
  kids.flat().forEach((k) => k != null && n.append(k));
  return n;
};

export function personaAvatar(p, cls = 'ps-av') {
  if (p.avatar) {
    const img = el('img', { className: cls, src: p.avatar, alt: '' });
    img.style.setProperty('--c', p.color || '');
    img.onerror = () => img.replaceWith(personaAvatar({ ...p, avatar: '' }, cls));
    return img;
  }
  const d = el('div', { className: cls, textContent: (p.name || '?').trim().charAt(0).toUpperCase() });
  d.setAttribute('aria-hidden', 'true');
  return d;
}

export async function renderPersonasPage(main, { api, navigate }) {
  if (!document.getElementById('ps-css')) document.head.append(el('style', { id: 'ps-css', textContent: CSS }));
  main.innerHTML = '';
  const page = el('div', { className: 'page' });
  const header = el('div', { className: 'page-header' },
    el('div', {},
      el('div', { className: 'page-title', textContent: 'Personas' }),
      el('div', { className: 'page-sub', textContent: 'Lumi, her sister Lux, and anyone you add. Pick who answers in the chat.' })));
  const body = el('div', { className: 'page-scroll' });
  const wrap = el('div', { className: 'ps' });
  const list = el('div', { className: 'ps-list', role: 'list' });
  const detail = el('div', { className: 'ps-detail' });
  wrap.append(list, detail);
  body.append(wrap);
  page.append(header, body);
  main.append(page);

  let data = { personas: [], active: 'lumi' };
  let voices = [];
  let selected = 'lumi';
  try { voices = (await api('/api/voices')).voices || []; } catch (_) { /* no voices yet */ }

  async function load() {
    try { data = await api('/api/personas'); } catch (e) {
      detail.replaceChildren(el('div', { className: 'empty', style: 'padding:24px', textContent: e.message || 'Couldn’t load personas.' }));
      return;
    }
    draw();
  }

  async function send(path, method, payload) {
    const res = await api(path, { method, body: payload, csrf: true });
    data = res;
    return res.message;
  }

  function draw() {
    list.replaceChildren();
    for (const p of data.personas) {
      const live = data.active === p.id || (data.active === 'duo' && (p.id === 'lumi' || p.id === 'shadow'));
      const card = el('button', { type: 'button', className: 'ps-card' + (p.id === selected ? ' sel' : '') },
        personaAvatar(p),
        el('div', { style: 'min-width:0' },
          el('div', { className: 'ps-name' }, p.name, live ? el('span', { className: 'ps-live', textContent: data.active === 'duo' ? 'duo' : 'live' }) : null),
          el('div', { className: 'ps-tag', textContent: p.tagline || 'No tagline yet' })));
      card.style.setProperty('--c', p.color);
      card.setAttribute('role', 'listitem');
      card.addEventListener('click', () => { selected = p.id; draw(); });
      list.append(card);
    }
    if (data.personas.filter((p) => !p.builtin).length < (data.limits?.max_custom ?? 24)) {
      const add = el('button', { type: 'button', className: 'ps-card ps-new' + (selected === 'new' ? ' sel' : ''), textContent: '+ New persona' });
      add.addEventListener('click', () => { selected = 'new'; draw(); });
      list.append(add);
    }
    const p = selected === 'new' ? null : data.personas.find((x) => x.id === selected) || data.personas[0];
    if (p) selected = p.id;
    drawDetail(p);
  }

  function voiceSelect(value, firstLabel) {
    const s = el('select');
    s.append(el('option', { value: '', textContent: firstLabel }));
    for (const v of voices) s.append(el('option', { value: v.id, textContent: v.name || v.id }));
    if (value && !voices.some((v) => v.id === value)) s.append(el('option', { value, textContent: value }));
    s.value = value || '';
    return s;
  }

  function drawDetail(p) {
    const isNew = !p;
    const draft = p || { id: 'new', name: '', tagline: '', color: '#9d8cff', personality: '', backstory: '', voice: '', editable: true };
    const msg = el('span', { className: 'ps-msg', role: 'status' });
    const say = (text, err = false) => { msg.textContent = text; msg.className = 'ps-msg' + (err ? ' err' : ''); };

    const heroActs = el('div', { className: 'ps-acts' });
    if (!isNew) {
      const live = data.active === draft.id;
      const talk = el('button', { type: 'button', className: 'btn btn-primary', textContent: live ? 'In the chat' : 'Talk to her', disabled: live });
      talk.addEventListener('click', async () => {
        try { say(await send('/api/personas/active', 'POST', { id: draft.id })); draw(); } catch (e) { say(e.message, true); }
      });
      heroActs.append(talk);
      if (draft.id === 'lumi' || draft.id === 'shadow') {
        const duo = el('button', { type: 'button', className: 'btn', textContent: data.active === 'duo' ? 'Duo is on' : 'Both (Duo)', disabled: data.active === 'duo' });
        duo.addEventListener('click', async () => {
          try { say(await send('/api/personas/active', 'POST', { id: 'duo' })); draw(); } catch (e) { say(e.message, true); }
        });
        heroActs.append(duo);
      }
      const chat = el('button', { type: 'button', className: 'btn', textContent: 'Open chat' });
      chat.addEventListener('click', () => navigate('chat'));
      heroActs.append(chat);
    }
    const hero = el('div', { className: 'ps-hero' },
      personaAvatar(draft),
      el('div', { style: 'min-width:0' },
        el('h2', { textContent: isNew ? 'New persona' : draft.name }),
        el('p', { textContent: isNew ? 'Give her a name and a personality. She answers in the chat when you pick her.' : (draft.tagline || '') })),
      heroActs);
    hero.style.setProperty('--c', draft.color);

    const form = el('form', { className: 'ps-form' });
    form.addEventListener('submit', (e) => e.preventDefault());

    if (!draft.editable) {                      // Lumi: read only here, the Persona page edits her
      form.append(
        el('label', {}, 'Personality', el('div', { className: 'ps-ro', textContent: draft.personality || '—' })),
        el('label', {}, 'Backstory', el('div', { className: 'ps-ro', textContent: draft.backstory || '—' })));
      const edit = el('button', { type: 'button', className: 'btn btn-primary', textContent: 'Edit Lumi’s full profile' });
      edit.addEventListener('click', () => navigate('persona'));
      form.append(el('div', { className: 'ps-acts' }, edit, msg));
      detail.replaceChildren(hero, form);
      return;
    }

    const custom = isNew || !draft.builtin;
    const inputs = {};
    if (custom) {
      inputs.name = el('input', { value: draft.name, maxLength: data.limits?.name ?? 40, required: true, placeholder: 'Nova' });
      inputs.color = el('input', { type: 'color', value: draft.color || '#9d8cff' });
      inputs.color.addEventListener('input', () => { hero.style.setProperty('--c', inputs.color.value); });
      form.append(
        el('div', { className: 'ps-row' }, el('label', {}, 'Name', inputs.name), el('label', {}, 'Accent', inputs.color)));
      inputs.tagline = el('input', { value: draft.tagline || '', maxLength: data.limits?.tagline ?? 140, placeholder: 'One line: who she is' });
      form.append(el('label', {}, 'Tagline', inputs.tagline));
    }
    inputs.personality = el('textarea', { value: draft.personality || '', maxLength: data.limits?.personality ?? 8000,
      placeholder: 'How she talks, what she cares about, what she never does. Write {host} for your name.' });
    inputs.backstory = el('textarea', { value: draft.backstory || '', maxLength: data.limits?.backstory ?? 8000,
      placeholder: 'Where she comes from. She brings it up when you ask about her past.' });
    inputs.voice = voiceSelect(draft.voice, draft.id === 'shadow' ? 'Lumi’s voice' : 'Lumi’s voice (default)');
    form.append(
      el('label', {}, 'Personality', el('span', { className: 'ps-hint', textContent: 'Her system prompt. {host} becomes your name.' }), inputs.personality),
      el('label', {}, 'Backstory', inputs.backstory),
      el('label', {}, 'Voice', el('span', { className: 'ps-hint', textContent: 'Fish Audio voices from the Voice page.' }), inputs.voice));

    const save = el('button', { type: 'submit', className: 'btn btn-primary', textContent: isNew ? 'Add persona' : 'Save' });
    const acts = el('div', { className: 'ps-acts' }, save);
    save.addEventListener('click', async () => {
      const payload = {};
      for (const [k, input] of Object.entries(inputs)) payload[k] = input.value;
      save.disabled = true;
      try {
        if (isNew) {
          say(await send('/api/personas', 'POST', payload));
          const made = data.personas.filter((x) => !x.builtin).find((x) => x.name === payload.name.trim());
          if (made) selected = made.id;
        } else {
          say(await send(`/api/personas/${encodeURIComponent(draft.id)}`, 'POST', payload));
        }
        draw();
      } catch (e) { say(e.message, true); save.disabled = false; }
    });
    if (custom && !isNew) {
      const del = el('button', { type: 'button', className: 'btn btn-danger', textContent: 'Delete' });
      del.addEventListener('click', async () => {
        if (!confirm(`Delete ${draft.name}? Her personality and backstory are removed.`)) return;
        try { await send(`/api/personas/${encodeURIComponent(draft.id)}`, 'DELETE', {}); selected = 'lumi'; draw(); } catch (e) { say(e.message, true); }
      });
      acts.append(del);
    }
    acts.append(msg);
    form.append(acts);
    detail.replaceChildren(hero, form);
  }

  await load();
}

/* Lux's profile (the Lumi profile page's Lux tab): LUX.md in sections, like Lumi's profile.
 * Overview (the text before the first heading), each "## section", her backstory (LUX_LORE.md)
 * and voice. Her Duo Pacing settings stay as they are on disk. modules/personas.py. */
const LUX_CSS = `
.lux-pf .persona-nav-item { display:flex; align-items:center; gap:6px; }
.lux-pf .persona-nav-item .lux-dot { width:6px; height:6px; border-radius:50%; background:#ff5a64; opacity:0; }
.lux-pf .persona-nav-item.dirty .lux-dot { opacity:1; }
.lux-pf-head { display:flex; gap:8px; align-items:center; margin-bottom:10px; }
.lux-pf-head input { flex:1; font:inherit; font-size:18px; font-weight:700; }
.lux-pf-help { color:var(--text-dim); font-size:12px; margin:0 0 8px; }
.lux-pf textarea, html[data-ds][data-surface="web"] .lux-pf textarea { width:100%; min-height:360px !important; height:auto !important;
  resize:vertical; line-height:1.55; font-family:var(--font-sans); }
.lux-pf-bar { display:flex; gap:8px; align-items:center; margin-top:10px; flex-wrap:wrap; }
.lux-pf-msg { font-size:13px; color:var(--text-dim); }
.lux-pf-msg.err { color:#e5534b; }
.lux-pf pre { white-space:pre-wrap; background:var(--bg); border:1px solid var(--border); border-radius:10px; padding:10px 12px; font-size:12px; }
`;

export async function renderLuxProfile(wrap, { api, voices = [] }) {
  if (!document.getElementById('lux-pf-css')) document.head.append(el('style', { id: 'lux-pf-css', textContent: LUX_CSS }));
  wrap.classList.add('lux-pf');
  wrap.replaceChildren(el('div', { className: 'empty', style: 'padding:24px', textContent: 'Loading Lux…' }));
  let data;
  try { data = await api('/api/personas/shadow/profile'); } catch (e) {
    wrap.replaceChildren(el('div', { className: 'empty', style: 'padding:24px', textContent: e.message || 'Couldn’t load Lux.' }));
    return;
  }
  let active = 'intro';
  const dirty = new Set();
  const side = el('aside', { className: 'persona-sidebar' });
  const panel = el('div', { className: 'persona-fields' });
  wrap.replaceChildren(side, el('div', { className: 'persona-main' }, panel));

  const items = () => [
    { id: 'intro', label: 'Overview' },
    ...data.sections.map((s, i) => ({ id: `s${i}`, label: s.title || 'Untitled' })),
    { id: 'backstory', label: 'Backstory' },
    { id: 'voice', label: 'Voice & pacing' },
  ];

  function drawSide() {
    side.replaceChildren();
    for (const it of items()) {
      const n = el('div', { className: 'persona-nav-item' + (it.id === active ? ' active' : '') + (dirty.has(it.id) ? ' dirty' : '') },
        el('span', { textContent: it.label }), el('span', { className: 'lux-dot' }));
      n.addEventListener('click', () => { active = it.id; drawSide(); drawPanel(); });
      side.append(n);
    }
    const add = el('div', { className: 'persona-nav-item persona-nav-raw', textContent: '+ Add section' });
    add.addEventListener('click', () => {
      data.sections.push({ title: 'New section', body: '' });
      active = `s${data.sections.length - 1}`;
      dirty.add(active);
      drawSide(); drawPanel();
    });
    side.append(add);
  }

  const msg = el('span', { className: 'lux-pf-msg', role: 'status' });
  const say = (t, err = false) => { msg.textContent = t; msg.className = 'lux-pf-msg' + (err ? ' err' : ''); };

  async function save() {
    try {
      const res = await api('/api/personas/shadow/profile', { method: 'POST', csrf: true, body: {
        intro: data.intro, sections: data.sections, backstory: data.backstory, voice: data.voice } });
      data = await api('/api/personas/shadow/profile');
      dirty.clear();
      say(res.message || 'Saved.');
      drawSide(); drawPanel();
    } catch (e) { say(e.message, true); }
  }

  function textBox(value, onInput) {
    const ta = el('textarea', { value: value || '', spellcheck: true });
    ta.addEventListener('input', () => { onInput(ta.value); dirty.add(active); drawSide(); });
    return ta;
  }

  function drawPanel() {
    panel.replaceChildren();
    const bar = el('div', { className: 'lux-pf-bar' });
    const saveBtn = el('button', { type: 'button', className: 'btn btn-primary', textContent: 'Save Lux' });
    saveBtn.addEventListener('click', save);
    bar.append(saveBtn);
    if (active === 'intro') {
      panel.append(el('h2', { className: 'persona-section-title', textContent: 'Overview' }),
        el('p', { className: 'lux-pf-help', textContent: 'Who she is, in a few lines. {host} becomes your name.' }),
        textBox(data.intro, (v) => { data.intro = v; }));
    } else if (active === 'backstory') {
      panel.append(el('h2', { className: 'persona-section-title', textContent: 'Backstory' }),
        el('p', { className: 'lux-pf-help', textContent: 'Her past (LUX_LORE.md). She brings it up when you ask about it.' }),
        textBox(data.backstory, (v) => { data.backstory = v; }));
    } else if (active === 'voice') {
      const sel = el('select');
      sel.append(el('option', { value: '', textContent: 'Lumi’s voice' }));
      for (const v of voices) sel.append(el('option', { value: v.id, textContent: v.name || v.id }));
      if (data.voice && !voices.some((v) => v.id === data.voice)) sel.append(el('option', { value: data.voice, textContent: data.voice }));
      sel.value = data.voice || '';
      sel.addEventListener('change', () => { data.voice = sel.value; dirty.add('voice'); drawSide(); });
      panel.append(el('h2', { className: 'persona-section-title', textContent: 'Voice & pacing' }),
        el('label', { className: 'lux-pf-help', textContent: 'Her Fish Audio voice (from the Voice page)' }), sel,
        el('p', { className: 'lux-pf-help', style: 'margin-top:14px', textContent: 'Duo pacing (LUX.md, kept as it is when you save):' }),
        el('pre', { textContent: data.pacing || '—' }));
    } else {
      const i = Number(active.slice(1));
      const sec = data.sections[i];
      if (!sec) { active = 'intro'; drawPanel(); return; }
      const title = el('input', { value: sec.title, maxLength: 80, 'aria-label': 'Section title' });
      title.addEventListener('input', () => { sec.title = title.value; dirty.add(active); drawSide(); });
      const del = el('button', { type: 'button', className: 'btn btn-sm', textContent: 'Remove section' });
      del.addEventListener('click', () => {
        if (!confirm(`Remove "${sec.title}" from Lux's profile? It's gone once you save.`)) return;
        data.sections.splice(i, 1);
        active = 'intro';
        dirty.add('intro');
        drawSide(); drawPanel();
      });
      panel.append(el('div', { className: 'lux-pf-head' }, title, del),
        textBox(sec.body, (v) => { sec.body = v; }));
    }
    bar.append(msg);
    panel.append(bar);
  }

  drawSide();
  drawPanel();
}
