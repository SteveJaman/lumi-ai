/* The Jobs page (nav "Jobs", host only): your resume, matching openings, and the application
 * tracker whose status follows your mail (modules/job_tracker.py, modules/job_search.py).
 * Everything from the server is written with textContent; links are opened only if http(s).
 */

const CSS = `
.jb { display:grid; grid-template-columns:minmax(0,1fr) 320px; gap:14px; align-items:start; }
.jb-main, .jb-side { display:flex; flex-direction:column; gap:12px; min-width:0; }
.jb-card { border:1px solid var(--border); border-radius:12px; padding:12px 14px; background:var(--bg-elev); }
.jb-card h3 { margin:0 0 8px; font-size:13px; letter-spacing:.05em; text-transform:uppercase; color:var(--text-dim); }
.jb-stats { display:flex; flex-wrap:wrap; gap:6px; }
.jb-chip { border:1px solid var(--border); background:transparent; color:var(--text); border-radius:999px; padding:4px 10px;
  font:inherit; font-size:12px; cursor:pointer; display:inline-flex; gap:6px; align-items:center; }
.jb-chip b { font-variant-numeric:tabular-nums; }
.jb-chip.on { background:var(--accent-bg); border-color:var(--accent); }
.jb-tabs { display:flex; gap:6px; margin-bottom:8px; }
.jb-list { display:flex; flex-direction:column; gap:8px; }
.jb-row { border:1px solid var(--border); border-radius:10px; padding:10px 12px; display:grid; grid-template-columns:minmax(0,1fr) auto; gap:6px 10px; }
.jb-row .t { font-weight:600; overflow:hidden; text-overflow:ellipsis; }
.jb-row .t a { color:inherit; text-decoration:none; } .jb-row .t a:hover { text-decoration:underline; }
.jb-row .s { color:var(--text-dim); font-size:12px; }
.jb-row .acts { display:flex; gap:6px; align-items:center; flex-wrap:wrap; justify-content:flex-end; }
.jb-row details { grid-column:1 / -1; font-size:12px; color:var(--text-dim); }
.jb-row details li { margin:2px 0; }
.jb-pill { font-size:11px; font-weight:700; border-radius:999px; padding:2px 8px; border:1px solid currentColor; }
.jb-st-saved { color:var(--text-dim); } .jb-st-applied { color:#5aa9e6; } .jb-st-interviewing { color:#c9a227; }
.jb-st-accepted { color:#3ddc84; } .jb-st-rejected { color:#e5534b; } .jb-st-ghosted { color:#9a8fb8; } .jb-st-withdrawn { color:var(--text-dim); }
.jb-score { font-weight:800; font-variant-numeric:tabular-nums; min-width:44px; text-align:center; border-radius:8px; padding:4px 6px; background:var(--accent-bg); }
.jb-new { font-size:10px; font-weight:800; color:var(--accent); margin-left:6px; }
.jb-skills { display:flex; flex-wrap:wrap; gap:4px; grid-column:1 / -1; }
.jb-skills span { font-size:11px; border-radius:6px; padding:1px 6px; background:var(--accent-bg); }
.jb-form { display:grid; gap:8px; }
.jb-form label { display:grid; gap:3px; font-size:12px; color:var(--text-dim); }
.jb-form input, .jb-form select, .jb-form textarea, .jb-row select, .jb-add input, .jb-add select {
  font:inherit; font-size:13px; color:var(--text); background:var(--bg); border:1px solid var(--border); border-radius:8px; padding:6px 8px; }
.jb-form textarea { resize:vertical; min-height:54px; }
.jb-check { display:flex !important; grid-auto-flow:column; align-items:center; gap:6px !important; }
.jb-add { display:grid; grid-template-columns:1.2fr 1.4fr 1fr auto auto; gap:6px; margin-bottom:10px; }
.jb-muted { color:var(--text-dim); font-size:12px; }
.jb-err { color:#e5534b; font-size:12px; }
.jb-empty { color:var(--text-dim); font-size:13px; padding:10px 2px; }
.jb-row.sel { border-color:var(--accent); background:var(--accent-bg); }
.jb-row > input[type=checkbox], .jb-bar input[type=checkbox] { width:16px; height:16px; margin:3px 0 0; accent-color:var(--accent); cursor:pointer; }
.jb-bar { display:flex; flex-wrap:wrap; gap:6px; align-items:center; padding:8px 10px; margin-bottom:8px; border:1px solid var(--border);
  border-radius:10px; background:var(--bg); position:sticky; top:0; z-index:2; }
.jb-bar .grow { flex:1; }
.jb-bar select, .jb-bar input[type=search] { font:inherit; font-size:12px; color:var(--text); background:var(--bg-elev); border:1px solid var(--border); border-radius:8px; padding:4px 6px; }
.jb-filters { display:flex; flex-wrap:wrap; gap:6px; align-items:center; margin:8px 0; }
.jb-filters select, .jb-filters input { font:inherit; font-size:12px; color:var(--text); background:var(--bg); border:1px solid var(--border); border-radius:8px; padding:4px 6px; }
.jb-src { font-size:10px; font-weight:700; text-transform:uppercase; letter-spacing:.04em; border-radius:6px; padding:1px 6px; background:var(--bg); border:1px solid var(--border); }
.jb-kit { grid-column:1 / -1; display:flex; flex-wrap:wrap; gap:6px; align-items:center; font-size:12px; }
.jb-kit a { color:var(--accent); }
.jb-kit pre { white-space:pre-wrap; font:inherit; font-size:12px; margin:6px 0 0; padding:8px; border-radius:8px; background:var(--bg); border:1px solid var(--border); width:100%; max-height:320px; overflow:auto; }
.jb-side { gap:8px; }
.jb-side .jb-card { padding:9px 12px; }
.jb-fold > h3 { cursor:pointer; user-select:none; display:flex; align-items:center; justify-content:space-between; margin-bottom:6px; }
.jb-fold > h3::after { content:'▾'; font-size:11px; transition:transform .15s; }
.jb-fold.shut > h3 { margin-bottom:0; }
.jb-fold.shut > h3::after { transform:rotate(-90deg); }
.jb-fold.shut > :not(h3) { display:none !important; }
.jb-sites { display:grid; grid-template-columns:1fr 1fr; gap:4px 10px; margin-top:6px; font-size:12px; }
.jb-sites a { color:var(--accent); text-decoration:none; overflow:hidden; text-overflow:ellipsis; white-space:nowrap; }
.jb-sites a:hover { text-decoration:underline; }
@media (max-width: 980px) { .jb { grid-template-columns:1fr; } .jb-add { grid-template-columns:repeat(2, minmax(0, 1fr)); } .jb-add > * { min-width:0; } }
`;

function injectStyle() {
  if (document.getElementById('jb-style')) return;
  const s = document.createElement('style');
  s.id = 'jb-style';
  s.textContent = CSS;
  document.head.appendChild(s);
}

function el(tag, cls, text) {
  const n = document.createElement(tag);
  if (cls) n.className = cls;
  if (text !== undefined && text !== null) n.textContent = String(text);
  return n;
}

function link(url, text) {
  const ok = /^https?:\/\//i.test(url || '');
  const a = el(ok ? 'a' : 'span', '', text);
  if (ok) { a.href = url; a.target = '_blank'; a.rel = 'noopener noreferrer'; }
  return a;
}

function ago(ts) {
  if (!ts) return 'never';
  const s = Math.max(0, Date.now() / 1000 - ts);
  if (s < 3600) return `${Math.max(1, Math.round(s / 60))}m ago`;
  if (s < 86400) return `${Math.round(s / 3600)}h ago`;
  return `${Math.round(s / 86400)}d ago`;
}

export async function renderJobsPage(main, { api, state }) {
  injectStyle();
  main.innerHTML = '';
  const page = el('div', 'page');
  const header = el('div', 'page-header');
  const titles = el('div');
  titles.append(el('h1', 'page-title', 'Jobs'),
    el('div', 'page-sub', 'Openings that match your resume, and a tracker that follows each application through your mail.'));
  const tools = el('div');
  tools.style.cssText = 'display:flex;gap:8px;margin-left:auto';
  const searchBtn = el('button', 'btn btn-primary btn-sm', 'Search jobs');
  const checkBtn = el('button', 'btn btn-sm', 'Check mail now');
  tools.append(checkBtn, searchBtn);
  header.style.display = 'flex';
  header.append(titles, tools);
  const body = el('div', 'page-scroll');
  const grid = el('div', 'jb');
  const mainCol = el('div', 'jb-main');
  const side = el('div', 'jb-side');
  grid.append(mainCol, side);
  body.appendChild(grid);
  page.append(header, body);
  main.appendChild(page);

  let data = null;
  let tab = 'tracker';
  let filter = 'all';
  let msg = '';
  const picked = { matches: new Set(), apps: new Set() };
  const mf = { source: 'all', min: 0, q: '', onlyNew: false };
  const previews = {};                               // app id -> { file, text } while a kit preview is open
  const fillNotes = {};                              // app id -> what the last form fill did

  async function bulk(target, op, extra) {
    const ids = [...picked[target]];
    if (!ids.length) return;
    if (op === 'delete' && !confirm(`Stop tracking ${ids.length} application(s)?`)) return;
    try {
      const r = await call('/api/jobs/app', { action: 'bulk', target, op, ids, ...(extra || {}) });
      const b = r.bulk || {};
      msg = `Done: ${b.done} of ${ids.length}${b.kits_queued ? ` · ${b.kits_queued} kit(s) being written by Claude` : ''}`
        + `${b.errors && b.errors.length ? ` · ${b.errors.join('; ')}` : ''}`;
      picked[target].clear();
      if (target === 'matches' && op === 'kit') tab = 'tracker';
    } catch (e) { msg = e.message; }
    draw();
  }

  function shownMatches() {
    const q = mf.q.trim().toLowerCase();
    return data.matches.filter((m) => (mf.source === 'all' || m.source === mf.source) && m.score >= mf.min
      && (!mf.onlyNew || m.new) && (!q || `${m.title} ${m.company} ${m.location}`.toLowerCase().includes(q)));
  }

  function shownApps() {
    return data.apps.filter((a) => filter === 'all' || a.status === filter);
  }

  // the select-all checkbox plus the actions for what's selected
  function selectBar(target, shown, actions) {
    const bar = el('div', 'jb-bar');
    const set = picked[target];
    for (const id of [...set]) if (!shown.some((x) => x.id === id)) set.delete(id);   // drop ones filtered away
    const all = el('input');
    all.type = 'checkbox';
    all.title = 'Select all shown';
    all.checked = shown.length > 0 && shown.every((x) => set.has(x.id));
    all.indeterminate = !all.checked && set.size > 0;
    all.onchange = () => { if (all.checked) shown.forEach((x) => set.add(x.id)); else set.clear(); draw(); };
    bar.append(all, el('span', 'jb-muted', set.size ? `${set.size} selected` : `Select all ${shown.length}`));
    bar.appendChild(el('span', 'grow'));
    for (const a of actions) {
      if (a.node) { bar.appendChild(a.node); continue; }
      const b = el('button', `btn btn-sm${a.primary ? ' btn-primary' : ''}`, a.label);
      b.disabled = !set.size;
      if (a.title) b.title = a.title;
      b.onclick = a.run;
      bar.appendChild(b);
    }
    return bar;
  }

  function checkbox(target, id, row) {
    const c = el('input');
    c.type = 'checkbox';
    c.checked = picked[target].has(id);
    c.setAttribute('aria-label', 'Select');
    if (c.checked) row.classList.add('sel');
    c.onchange = () => { if (c.checked) picked[target].add(id); else picked[target].delete(id); draw(); };
    return c;
  }

  function kitLine(a) {
    const k = (data.kits || {})[a.id];
    const line = el('div', 'jb-kit');
    const make = (label) => {
      const b = el('button', 'btn btn-sm', label);
      b.title = 'Claude writes a resume and cover letter tailored to this job, from your real resume, for you to review';
      b.onclick = async () => {
        try {
          const r = await call('/api/jobs/app', { action: 'bulk', target: 'apps', op: 'kit', ids: [a.id] });
          const errs = (r.bulk && r.bulk.errors) || [];
          msg = errs.length ? errs.join('; ') : `Claude is writing a kit for ${a.company}.`;
        } catch (e) { msg = e.message; }
        draw();
      };
      return b;
    };
    if (!k) { line.append(el('span', 'jb-muted', 'Application kit:'), make('✳ Make resume + cover letter')); return line; }
    if (k.state === 'queued' || k.state === 'running') {
      line.appendChild(el('span', 'jb-muted', k.state === 'running' ? '✳ Claude is writing your kit…' : '✳ Kit queued…'));
      return line;
    }
    if (k.state === 'error') { line.append(el('span', 'jb-err', `Kit failed: ${k.error || 'unknown error'}`), make('Retry')); return line; }
    line.appendChild(el('span', 'jb-muted', `Kit ready ${ago(k.at)}:`));
    const base = `/api/jobs/kit/${encodeURIComponent(a.id)}/`;
    for (const [file, label] of [['resume.docx', 'Resume .docx'], ['cover_letter.docx', 'Cover letter .docx']]) {
      const l = el('a', '', label);
      l.href = base + file;
      l.setAttribute('download', '');
      line.appendChild(l);
    }
    for (const [file, label] of [['resume.md', 'Preview resume'], ['cover_letter.md', 'Preview letter'], ['notes.md', 'What to check']]) {
      const b = el('button', 'btn btn-sm', (previews[a.id] && previews[a.id].file === file) ? 'Close' : label);
      b.onclick = async () => {
        if (previews[a.id] && previews[a.id].file === file) { delete previews[a.id]; draw(); return; }
        try { const r = await api(`${base}${file}?view=1`); previews[a.id] = { file, text: r.text }; } catch (e) { msg = e.message; }
        draw();
      };
      line.appendChild(b);
    }
    line.appendChild(make('Redo'));
    if (previews[a.id]) line.appendChild(el('pre', '', previews[a.id].text));
    return line;
  }

  // "Fill application": Lumi fills the form in a browser window and stops before Submit
  function fillButton(a) {
    const b = el('button', 'btn btn-sm', fillNotes[a.id] ? 'Fill this page again' : '📝 Fill application');
    b.title = a.url ? 'Open the application form in a browser window and fill in your details. Lumi stops before Submit: you check it and submit.'
      : 'Add the posting\'s link to use this';
    b.disabled = !a.url;
    b.onclick = async () => {
      b.disabled = true; b.textContent = 'Filling…';
      try {
        const r = await api('/api/jobs/fill', { method: 'POST', csrf: true, body: { id: a.id } });
        fillNotes[a.id] = r.message;
      } catch (e) { fillNotes[a.id] = `Couldn't fill: ${e.message}`; }
      draw();
    };
    return b;
  }

  let hsDraft = {};                      // the Add a Handshake job form survives redraws until it's added

  async function call(path, payload) {
    const r = await api(path, { method: 'POST', csrf: true, body: payload || {} });
    if (r && r.apps) data = r;
    return r;
  }

  async function load() {
    try { data = await api('/api/jobs'); msg = ''; } catch (e) { msg = `Couldn't load the tracker: ${e.message}`; }
    draw();
  }

  function draw() {
    mainCol.innerHTML = '';
    side.innerHTML = '';
    if (!data) { mainCol.appendChild(el('div', 'jb-err', msg || 'Loading…')); return; }
    if (msg) mainCol.appendChild(el('div', 'jb-muted', msg));

    // ── status chips ──
    const statsCard = el('div', 'jb-card');
    const chips = el('div', 'jb-stats');
    const mk = (id, label, n) => {
      const c = el('button', `jb-chip${filter === id ? ' on' : ''}`);
      c.type = 'button';
      c.append(el('span', id === 'all' ? '' : `jb-st-${id}`, label), el('b', '', n));
      c.onclick = () => { filter = id; tab = 'tracker'; draw(); };
      return c;
    };
    chips.appendChild(mk('all', 'All', data.stats.total));
    for (const s of data.statuses) if (data.stats[s]) chips.appendChild(mk(s, data.labels[s], data.stats[s]));
    statsCard.appendChild(chips);
    mainCol.appendChild(statsCard);

    // ── tabs ──
    const card = el('div', 'jb-card');
    const tabs = el('div', 'jb-tabs');
    for (const [id, label] of [['tracker', `Applications (${data.apps.length})`], ['matches', `Matches (${data.matches.length})`]]) {
      const b = el('button', `btn btn-sm${tab === id ? ' btn-primary' : ''}`, label);
      b.onclick = () => { tab = id; draw(); };
      tabs.appendChild(b);
    }
    card.appendChild(tabs);
    card.appendChild(tab === 'tracker' ? trackerView() : matchesView());
    mainCol.appendChild(card);

    sideView();
  }

  function trackerView() {
    const wrap = el('div');
    const add = el('form', 'jb-add');
    const co = el('input'); co.placeholder = 'Company'; co.required = true; co.setAttribute('aria-label', 'Company');
    const ti = el('input'); ti.placeholder = 'Job title'; ti.setAttribute('aria-label', 'Job title');
    const url = el('input'); url.placeholder = 'Link (optional)'; url.setAttribute('aria-label', 'Link to the job');
    const st = el('select'); st.setAttribute('aria-label', 'Status');
    for (const s of ['applied', 'saved', 'interviewing']) { const o = el('option', '', data.labels[s]); o.value = s; st.appendChild(o); }
    const go = el('button', 'btn btn-sm', 'Track');
    go.type = 'submit';
    add.append(co, ti, url, st, go);
    add.onsubmit = async (e) => {
      e.preventDefault();
      try { await call('/api/jobs/app', { action: 'add', company: co.value, title: ti.value, url: url.value, status: st.value }); msg = ''; }
      catch (err) { msg = err.message; }
      draw();
    };
    wrap.appendChild(add);

    const apps = shownApps();
    const to = el('select');
    to.setAttribute('aria-label', 'New status for the selected');
    for (const s of data.statuses) { const o = el('option', '', `Mark ${data.labels[s].toLowerCase()}`); o.value = s; to.appendChild(o); }
    const setBtn = el('button', 'btn btn-sm', 'Set');
    setBtn.disabled = !picked.apps.size;
    setBtn.onclick = () => bulk('apps', 'status', { status: to.value });
    const pair = el('span');
    pair.style.cssText = 'display:inline-flex;gap:4px';
    pair.append(to, setBtn);
    if (apps.length) {
      wrap.appendChild(selectBar('apps', apps, [
        { node: pair },
        { label: '✳ Make kits', primary: true, title: 'Claude writes a tailored resume and cover letter for each selected application', run: () => bulk('apps', 'kit') },
        { label: 'Stop tracking', run: () => bulk('apps', 'delete') },
      ]));
    }
    const list = el('div', 'jb-list');
    if (!apps.length) {
      list.appendChild(el('div', 'jb-empty', data.apps.length ? 'Nothing with this status.'
        : 'No applications yet. Track one above, press Track on a match, or just apply: "thank you for applying" emails are picked up automatically.'));
    }
    for (const a of apps) {
      const row = el('div', 'jb-row');
      row.style.gridTemplateColumns = 'auto minmax(0,1fr) auto';
      row.appendChild(checkbox('apps', a.id, row));
      const left = el('div');
      const t = el('div', 't');
      t.append(link(a.url, a.company), el('span', 'jb-muted', a.title ? `  ·  ${a.title}` : ''));
      left.append(t, el('div', 's', `Added ${ago(a.created)} · last activity ${ago(a.last_activity)} · via ${a.source}`));
      const acts = el('div', 'acts');
      const pill = el('span', `jb-pill jb-st-${a.status}`, data.labels[a.status]);
      const sel = el('select');
      sel.setAttribute('aria-label', `Status of ${a.company}`);
      for (const s of data.statuses) { const o = el('option', '', data.labels[s]); o.value = s; o.selected = s === a.status; sel.appendChild(o); }
      sel.onchange = async () => { try { await call('/api/jobs/app', { action: 'status', id: a.id, status: sel.value }); } catch (e) { msg = e.message; } draw(); };
      const del = el('button', 'btn btn-sm', '✕');
      del.title = 'Stop tracking';
      del.onclick = async () => {
        if (!confirm(`Stop tracking ${a.company}?`)) return;
        try { await call('/api/jobs/app', { action: 'delete', id: a.id }); } catch (e) { msg = e.message; }
        draw();
      };
      acts.append(pill, sel, del);
      const hist = el('details');
      hist.appendChild(el('summary', '', `History (${a.history.length})`));
      const ul = el('ul');
      for (const h of [...a.history].reverse()) {
        ul.appendChild(el('li', '', `${new Date(h.at * 1000).toLocaleDateString()} · ${data.labels[h.status] || h.status} · ${h.by}${h.note ? ` · ${h.note}` : ''}`));
      }
      hist.appendChild(ul);
      const kl = kitLine(a);
      kl.appendChild(fillButton(a));
      if (fillNotes[a.id]) { const n = el('div', 'jb-muted', fillNotes[a.id]); n.style.width = '100%'; kl.appendChild(n); }
      row.append(left, acts, kl, hist);
      list.appendChild(row);
    }
    wrap.appendChild(list);
    return wrap;
  }

  function matchesView() {
    const wrap = el('div');
    const errs = Object.entries(data.search_errors || {});
    wrap.appendChild(el('div', 'jb-muted', data.searched_at
      ? `Searched ${ago(data.searched_at)} · ${data.scanned} openings scanned${errs.length ? ` · ${errs.length} source(s) failed` : ''}`
      : 'Not searched yet. Add your resume, then press Search jobs.'));
    const art = data.artifact || {};
    if (typeof art.url === 'string' && art.url.startsWith('https://claude.ai/')) {
      const line = el('div', 'jb-muted');
      const a = el('a', '', 'Open the dashboard on Claude ↗');
      a.href = art.url; a.target = '_blank'; a.rel = 'noopener';
      line.append(a, document.createTextNode(art.published_at ? ` · published ${ago(art.published_at)}` : ''));
      wrap.appendChild(line);
    }
    for (const [k, v] of errs.slice(0, 4)) wrap.appendChild(el('div', 'jb-err', `${k}: ${v}`));

    // ── filters: pick a group, then "select all" selects that group ──
    const fl = el('div', 'jb-filters');
    const src = el('select');
    src.setAttribute('aria-label', 'Source');
    const sources = [...new Set(data.matches.map((m) => m.source))].sort();
    for (const s of ['all', ...sources]) {
      const n = s === 'all' ? data.matches.length : data.matches.filter((m) => m.source === s).length;
      const o = el('option', '', `${s === 'all' ? 'All sources' : s} (${n})`); o.value = s; o.selected = mf.source === s; src.appendChild(o);
    }
    src.onchange = () => { mf.source = src.value; draw(); };
    const min = el('select');
    min.setAttribute('aria-label', 'Minimum score');
    for (const v of [0, 40, 60, 75, 90]) { const o = el('option', '', v ? `${v}%+` : 'Any score'); o.value = v; o.selected = mf.min === v; min.appendChild(o); }
    min.onchange = () => { mf.min = Number(min.value); draw(); };
    const q = el('input');
    q.type = 'search'; q.placeholder = 'Filter: title, company, place'; q.value = mf.q;
    q.onchange = () => { mf.q = q.value; draw(); };
    const nw = el('input'); nw.type = 'checkbox'; nw.checked = mf.onlyNew;
    nw.onchange = () => { mf.onlyNew = nw.checked; draw(); };
    const nl = el('label', 'jb-check jb-muted'); nl.append(nw, el('span', '', 'New only'));
    fl.append(src, min, q, nl);
    wrap.appendChild(fl);

    const shown = shownMatches();
    if (shown.length) {
      wrap.appendChild(selectBar('matches', shown, [
        { label: 'Save', run: () => bulk('matches', 'save') },
        { label: 'Applied', title: 'I applied to these: track them and watch my mail', run: () => bulk('matches', 'applied') },
        { label: '✳ Make kits', primary: true, title: 'Save these and have Claude write a tailored resume and cover letter for each', run: () => bulk('matches', 'kit') },
        { label: 'Hide', run: () => bulk('matches', 'hide') },
      ]));
    }
    const list = el('div', 'jb-list');
    list.style.marginTop = '8px';
    for (const m of shown) {
      const row = el('div', 'jb-row');
      row.style.gridTemplateColumns = 'auto auto minmax(0,1fr) auto';
      const score = el('div', 'jb-score', `${m.score}%`);
      const mid = el('div');
      const t = el('div', 't');
      t.appendChild(link(m.url, `${m.title} ↗`));
      if (m.new) t.appendChild(el('span', 'jb-new', 'NEW'));
      const s = el('div', 's', `${m.company} · ${m.location || 'location n/a'}${m.remote ? ' · remote' : ''} · `);
      s.appendChild(el('span', 'jb-src', m.via === 'alert' ? `${m.source} alert` : m.via === 'pasted' ? `${m.source} · added by you` : m.source));
      mid.append(t, s);
      const acts = el('div', 'acts');
      if (m.tracked) acts.appendChild(el('span', 'jb-muted', 'Tracked'));
      else {
        const save = el('button', 'btn btn-sm', 'Save');
        save.onclick = async () => { try { await call('/api/jobs/app', { action: 'track', job_id: m.id, status: 'saved' }); } catch (e) { msg = e.message; } draw(); };
        const applied = el('button', 'btn btn-sm btn-primary', 'Applied');
        applied.title = 'I applied: track it and watch my mail for replies';
        applied.onclick = async () => { try { await call('/api/jobs/app', { action: 'track', job_id: m.id, status: 'applied' }); } catch (e) { msg = e.message; } draw(); };
        acts.append(save, applied);
      }
      const hide = el('button', 'btn btn-sm', 'Hide');
      hide.onclick = async () => { try { await call('/api/jobs/app', { action: 'hide', job_id: m.id }); } catch (e) { msg = e.message; } draw(); };
      acts.appendChild(hide);
      row.append(checkbox('matches', m.id, row), score, mid, acts);
      if (m.matched && m.matched.length) {
        const sk = el('div', 'jb-skills');
        for (const s of m.matched) sk.appendChild(el('span', '', s));
        row.appendChild(sk);
      }
      list.appendChild(row);
    }
    if (!shown.length && data.matches.length) list.appendChild(el('div', 'jb-empty', 'Nothing matches these filters.'));
    if (!data.matches.length && data.searched_at) list.appendChild(el('div', 'jb-empty', 'No good matches yet. Try more titles, add company boards to watch, or loosen the location.'));
    wrap.appendChild(list);
    return wrap;
  }

  function sideView() {
    const p = data.profile;
    // ── resume ──
    const rc = el('div', 'jb-card');
    rc.appendChild(el('h3', '', 'Resume'));
    rc.appendChild(el('div', 'jb-muted', data.resume && data.resume.name
      ? `${data.resume.name} · read ${ago(data.resume.at)}` : 'No resume yet. Upload a .pdf, .docx or .txt; it stays on this PC.'));
    const file = el('input');
    file.type = 'file'; file.setAttribute('aria-label', 'Resume file');
    file.accept = '.pdf,.docx,.txt,.md';
    file.style.marginTop = '8px';
    file.onchange = async () => {
      const f = file.files && file.files[0];
      if (!f) return;
      const fd = new FormData();
      fd.append('file', f, f.name);
      try {
        const res = await fetch('/api/jobs/resume', { method: 'POST', body: fd, credentials: 'same-origin',
          headers: state.csrf ? { 'X-CSRF-Token': state.csrf } : {} });
        const j = await res.json().catch(() => ({}));
        if (!res.ok) throw new Error(j.error || `HTTP ${res.status}`);
        msg = `Read your resume: ${j.profile.skills.length} skills, ${j.profile.titles.length} target titles. Check them, then Search jobs.`;
        await load();
        return;
      } catch (e) { msg = `Upload failed: ${e.message}`; }
      draw();
    };
    rc.appendChild(file);
    side.appendChild(rc);

    // ── applicant info (what the form filler types in) ──
    const ai = el('div', 'jb-card');
    ai.appendChild(el('h3', '', 'Applicant info'));
    ai.appendChild(el('div', 'jb-muted', 'What 📝 Fill application types into forms. Filled from your resume where possible; '
      + 'it never answers demographic, disability, veteran, salary or other sensitive questions.'));
    const af = el('form', 'jb-form');
    af.style.marginTop = '8px';
    const ap = p.applicant || {};
    const inputs = {};
    for (const [k, label, ph] of [['first_name', 'First name'], ['last_name', 'Last name'], ['email', 'Email'], ['phone', 'Phone'],
      ['location', 'City, state', 'Atlanta, GA'], ['linkedin', 'LinkedIn URL'], ['github', 'GitHub URL'],
      ['handshake', 'Handshake profile URL', 'app.joinhandshake.com/profiles/…'], ['website', 'Portfolio / website'],
      ['school', 'School'], ['degree', 'Degree', "Bachelor's"], ['major', 'Major'], ['grad_date', 'Graduation', 'May 2027']]) {
      const i = el('input'); i.value = ap[k] || ''; if (ph) i.placeholder = ph;
      const l = el('label', '', label); l.appendChild(i); af.appendChild(l); inputs[k] = i;
    }
    for (const [k, label] of [['work_authorized', 'Authorized to work in the US?'], ['needs_sponsorship', 'Need visa sponsorship?']]) {
      const s = el('select');
      for (const [v, t] of [['', 'Leave for me'], ['yes', 'Yes'], ['no', 'No']]) { const o = el('option', '', t); o.value = v; o.selected = (ap[k] || '') === v; s.appendChild(o); }
      const l = el('label', '', label); l.appendChild(s); af.appendChild(l); inputs[k] = s;
    }
    const asave = el('button', 'btn btn-sm btn-primary', 'Save');
    asave.type = 'submit';
    af.appendChild(asave);
    af.onsubmit = async (e) => {
      e.preventDefault();
      const applicant = {};
      for (const [k, i] of Object.entries(inputs)) applicant[k] = i.value;
      try { await call('/api/jobs/profile', { profile: { applicant } }); msg = 'Applicant info saved.'; } catch (err) { msg = err.message; }
      await load();
    };
    ai.appendChild(af);
    side.appendChild(ai);

    // ── preferences ──
    const pc = el('div', 'jb-card');
    pc.appendChild(el('h3', '', 'What to look for'));
    const f = el('form', 'jb-form');
    const field = (label, input) => { const l = el('label', '', label); l.appendChild(input); f.appendChild(l); return input; };
    const ta = (v) => { const t = el('textarea'); t.value = v; return t; };
    const skills = field('Skills (comma separated)', ta((p.skills || []).join(', ')));
    const titlesIn = field('Target titles', ta((p.titles || []).join(', ')));
    const loc = el('input'); loc.value = p.location || ''; loc.placeholder = 'e.g. Atlanta, GA';
    field('Location', loc);
    const lvl = el('select');
    for (const [v, t] of [['intern', 'Internships'], ['entry', 'Entry level'], ['any', 'Any level']]) { const o = el('option', '', t); o.value = v; o.selected = p.level === v; lvl.appendChild(o); }
    field('Level', lvl);
    const remote = el('input'); remote.type = 'checkbox'; remote.checked = p.remote_ok !== false;
    const rl = el('label', 'jb-check'); rl.append(remote, el('span', '', 'Include remote (US) jobs')); f.appendChild(rl);
    const auto = el('input'); auto.type = 'checkbox'; auto.checked = p.auto_search !== false;
    const al = el('label', 'jb-check'); al.append(auto, el('span', '', 'Search by itself twice a day')); f.appendChild(al);
    const ghost = el('input'); ghost.type = 'number'; ghost.min = 3; ghost.max = 120; ghost.value = p.ghost_days || 21;
    field('Ghosted after (days without a reply)', ghost);
    const w = p.watchlist || {};
    const gh = field('Greenhouse boards to watch (e.g. stripe, airbnb)', ta((w.greenhouse || []).join(', ')));
    const lv = field('Lever boards (e.g. palantir)', ta((w.lever || []).join(', ')));
    const ash = field('Ashby boards (e.g. ramp)', ta((w.ashby || []).join(', ')));
    const save = el('button', 'btn btn-sm btn-primary', 'Save');
    save.type = 'submit';
    f.appendChild(save);
    f.onsubmit = async (e) => {
      e.preventDefault();
      const list = (t) => t.value.split(',').map((x) => x.trim()).filter(Boolean);
      try {
        await call('/api/jobs/profile', { profile: { skills: list(skills), titles: list(titlesIn), location: loc.value, level: lvl.value,
          remote_ok: remote.checked, auto_search: auto.checked, ghost_days: Number(ghost.value),
          watchlist: { greenhouse: list(gh), lever: list(lv), ashby: list(ash) } } });
        msg = 'Saved.';
      } catch (err) { msg = err.message; }
      await load();
    };
    pc.appendChild(f);
    side.appendChild(pc);

    // ── how it stays live ──
    const lc = el('div', 'jb-card');
    lc.appendChild(el('h3', '', 'Live status'));
    lc.appendChild(el('div', 'jb-muted', `Mail checked ${ago(data.mail_checked_at)}. Every 30 minutes Lumi reads your recent Gmail/KSU mail and moves applications when a company replies; rejected, ghosted, interviewing and accepted pop up on the Island.`));
    if (!data.adzuna) lc.appendChild(el('div', 'jb-muted', 'Tip: for local (non-remote) jobs anywhere in the US, add free ADZUNA_APP_ID and ADZUNA_APP_KEY keys to .env.'));
    side.appendChild(lc);

    // ── sign-up links for the common job sites (you make the accounts; Lumi never logs in) ──
    const sc = el('div', 'jb-card');
    sc.appendChild(el('h3', '', 'Sign up on job sites'));
    sc.appendChild(el('div', 'jb-muted', 'Free accounts, with your resume email; then turn on job alerts. Lumi never signs in.'));
    const sl = el('div', 'jb-sites');
    for (const [name, url, note, home] of [
      ['Handshake', 'https://app.joinhandshake.com/register', 'students and new grads; sign in with your school (KSU)',
        'https://app.joinhandshake.com/home'],
      ['LinkedIn', 'https://www.linkedin.com/signup', 'jobs, recruiters, Easy Apply'],
      ['Indeed', 'https://secure.indeed.com/auth', 'the biggest general job board'],
      ['Glassdoor', 'https://www.glassdoor.com/', 'jobs plus company reviews and salaries'],
      ['ZipRecruiter', 'https://www.ziprecruiter.com/', 'general job board'],
      ['Simplify', 'https://simplify.jobs/', 'new-grad and intern tech roles'],
      ['Wellfound', 'https://wellfound.com/jobs', 'startup jobs'],
      ['Dice', 'https://www.dice.com/', 'tech jobs'],
      ['Built In', 'https://builtin.com/jobs', 'tech jobs by city'],
      ['EmployGeorgia', 'https://employgeorgia.com/', 'Georgia\'s state job bank'],
      ['USAJOBS', 'https://www.usajobs.gov/', 'US federal jobs']]) {
      const a = link(url, name);
      a.title = note;                                // the note shows on hover
      sl.appendChild(a);
      if (home) { const h = link(home, `${name} home`); h.title = 'Already signed up: your Handshake home page'; sl.appendChild(h); }
    }
    sc.appendChild(sl);
    side.appendChild(sc);

    // ── LinkedIn, Handshake, Indeed… through their job-alert emails ──
    const ac = el('div', 'jb-card');
    ac.appendChild(el('h3', '', 'LinkedIn, Handshake, Indeed'));
    const counts = Object.entries(data.alerts || {});
    ac.appendChild(el('div', 'jb-muted', counts.length
      ? `From your job alerts (last 30 days): ${counts.map(([s, n]) => `${s} ${n}`).join(', ')}. Read ${ago(data.alerts_checked_at)}.`
      : 'No job-alert emails read yet.'));
    ac.appendChild(el('div', 'jb-muted', 'Turn on job alerts sent to the mail Lumi reads; every listing lands in Matches, scored. '
      + 'Lumi never logs in to these sites.'));
    const ul = el('ul', 'jb-muted');
    ul.style.cssText = 'margin:4px 0 0;padding-left:16px';
    for (const [name, url] of [['LinkedIn: Jobs → search → "Set alert"', 'https://www.linkedin.com/jobs/'],
      ['Handshake: Jobs → search → "Save search" with email on', 'https://app.joinhandshake.com/stu/postings'],
      ['Indeed: search → "Get new jobs for this search by email"', 'https://www.indeed.com/'],
      ['Glassdoor / ZipRecruiter job alerts work too', '']]) {
      const li = el('li');
      li.appendChild(url ? link(url, name) : el('span', '', name));
      ul.appendChild(li);
    }
    ac.appendChild(ul);
    side.appendChild(ac);

    // ── a Handshake job you copy over yourself (Lumi never opens Handshake) ──
    const hc = el('div', 'jb-card');
    hc.appendChild(el('h3', '', 'Add a Handshake job'));
    hc.appendChild(el('div', 'jb-muted', 'Found one on Handshake? Copy it over and it joins Matches, scored against your resume. '
      + 'Paste the description too: the score and the ✳ kit use it. If the posting says "Apply externally", add that '
      + 'link and Fill can fill the company\'s page; a job you apply to on Handshake itself you send there.'));
    const hf = el('form', 'jb-form');
    hf.style.marginTop = '8px';
    const hin = {};
    for (const [k, label, ph, req] of [['url', 'Handshake job link', 'app.joinhandshake.com/jobs/12345', true],
      ['title', 'Job title', 'Software Engineer Intern', true], ['company', 'Company', '', true],
      ['location', 'Location (optional)', 'Atlanta, GA'], ['apply_url', 'Apply externally link (optional)', 'https://…']]) {
      const i = el('input'); i.placeholder = ph; i.required = !!req; i.value = hsDraft[k] || '';
      i.oninput = () => { hsDraft[k] = i.value; };
      const l = el('label', '', label); l.appendChild(i); hf.appendChild(l); hin[k] = i;
    }
    const ht = el('textarea'); ht.placeholder = 'Paste the job description (optional)'; ht.rows = 4;
    ht.value = hsDraft.text || ''; ht.oninput = () => { hsDraft.text = ht.value; };
    const hl = el('label', '', 'Description'); hl.appendChild(ht); hf.appendChild(hl); hin.text = ht;
    const hgo = el('button', 'btn btn-sm btn-primary', 'Add to Matches');
    hgo.type = 'submit';
    hf.appendChild(hgo);
    hf.onsubmit = async (e) => {
      e.preventDefault();
      const body = { action: 'handshake' };
      for (const [k, i] of Object.entries(hin)) body[k] = i.value;
      try {
        await call('/api/jobs/app', body);
        msg = `Added ${body.title} at ${body.company} to Matches.`;
        tab = 'matches';
        hsDraft = {};
      } catch (err) { msg = err.message; }
      draw();
    };
    hc.appendChild(hf);
    side.appendChild(hc);

    // ── kits ──
    const kc = el('div', 'jb-card');
    kc.appendChild(el('h3', '', 'Application kits'));
    kc.appendChild(el('div', 'jb-muted', 'Select jobs, press ✳ Make kits: Claude writes a tailored resume and cover letter from '
      + 'your resume\'s facts, [brackets] where something is missing. You review and apply; Lumi never submits.'));
    side.appendChild(kc);
    foldSide();
  }

  // Each side card folds under its title; what you leave open is remembered on this browser.
  const FOLD_KEY = 'lumi.jobs.open';
  const OPEN_BY_DEFAULT = ['Resume', 'Add a Handshake job'];
  function foldSide() {
    let open;
    try { open = JSON.parse(localStorage.getItem(FOLD_KEY)); } catch { open = null; }
    if (!Array.isArray(open)) open = OPEN_BY_DEFAULT;
    for (const card of side.querySelectorAll(':scope > .jb-card')) {
      const h = card.querySelector(':scope > h3');
      if (!h) continue;
      const name = h.textContent;
      card.classList.add('jb-fold');
      card.classList.toggle('shut', !open.includes(name));
      h.tabIndex = 0;
      h.setAttribute('role', 'button');
      const toggle = () => {
        card.classList.toggle('shut');
        const now = [...side.querySelectorAll(':scope > .jb-fold:not(.shut) > h3')].map((x) => x.textContent);
        try { localStorage.setItem(FOLD_KEY, JSON.stringify(now)); } catch { /* private mode */ }
      };
      h.onclick = toggle;
      h.onkeydown = (e) => { if (e.key === 'Enter' || e.key === ' ') { e.preventDefault(); toggle(); } };
    }
  }

  searchBtn.onclick = async () => {
    searchBtn.disabled = true; searchBtn.textContent = 'Searching…';
    try { const r = await call('/api/jobs/search'); msg = `Found ${r.found} match(es).`; tab = 'matches'; }
    catch (e) { msg = e.message; }
    searchBtn.disabled = false; searchBtn.textContent = 'Search jobs';
    draw();
  };
  checkBtn.onclick = async () => {
    checkBtn.disabled = true;
    try {
      const r = await call('/api/jobs/check');
      msg = r.mail_error ? `Mail: ${r.mail_error}`
        : `Checked: ${r.changes} update(s), ${r.ghosted} newly ghosted, ${r.alert_jobs || 0} new listing(s) from job alerts.`;
    } catch (e) { msg = e.message; }
    checkBtn.disabled = false;
    draw();
  };

  await load();
  let ticks = 0;
  const timer = setInterval(() => {                 // keep it live: every 5 s while Claude writes a kit, else every minute
    if (!document.body.contains(page)) { clearInterval(timer); return; }
    ticks += 1;
    const busy = data && Object.values(data.kits || {}).some((k) => k.state === 'queued' || k.state === 'running');
    if ((busy || ticks % 12 === 0) && !document.hidden && !page.querySelector('form :focus, .jb-filters :focus')) load();
  }, 5000);
}
