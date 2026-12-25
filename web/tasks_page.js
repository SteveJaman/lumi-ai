/* The Tasks page (nav "Tasks", host only): Lumi Duet's background tasks (modules/duet_agent.py).
 * Queue a task, watch her browser live while she works (frames only while this page is open,
 * about 3 a second), pause, steer, cancel, or Take Over: she pauses, the read-only guard lifts
 * and the browser is yours (click, type, scroll in the picture) until you hand it back.
 * Standing rules (allow / ask / deny per tool) are at the bottom.
 */

const CSS = `
.dt { display:grid; grid-template-columns:300px minmax(0,1fr); gap:14px; align-items:start; }
.dt-col { display:flex; flex-direction:column; gap:10px; min-width:0; }
.dt-card { border:1px solid var(--border); border-radius:12px; background:var(--bg-elev); padding:12px; }
.dt-card h3 { margin:0 0 8px; font-size:12px; letter-spacing:.05em; text-transform:uppercase; color:var(--text-dim); }
.dt-new textarea { width:100%; box-sizing:border-box; font:inherit; font-size:13px; color:var(--text); background:var(--bg);
  border:1px solid var(--border); border-radius:8px; padding:8px; resize:vertical; min-height:64px; }
.dt-new .row { display:flex; justify-content:flex-end; margin-top:6px; }
.dt-list { display:flex; flex-direction:column; gap:4px; max-height:460px; overflow:auto; }
.dt-item { display:grid; grid-template-columns:auto minmax(0,1fr); gap:8px; align-items:center; text-align:left;
  font:inherit; font-size:13px; color:var(--text); background:none; border:1px solid transparent; border-radius:8px;
  padding:7px 8px; cursor:pointer; }
.dt-item:hover { background:var(--bg); }
.dt-item.sel { border-color:var(--accent); background:var(--bg); }
.dt-item .g { overflow:hidden; text-overflow:ellipsis; white-space:nowrap; }
.dt-pill { font-size:10px; font-weight:700; letter-spacing:.04em; text-transform:uppercase; padding:2px 6px; border-radius:99px;
  background:var(--bg); border:1px solid var(--border); color:var(--text-dim); }
.dt-pill.running { color:color-mix(in srgb, #3ddc84 45%, var(--text)); border-color:#3ddc84; }
.dt-pill.done { color:color-mix(in srgb, #5aa9e6 45%, var(--text)); border-color:#5aa9e6; }
.dt-pill.failed, .dt-pill.cancelled { color:color-mix(in srgb, #e5534b 45%, var(--text)); border-color:#e5534b; }
.dt-pill.paused { color:color-mix(in srgb, #e5a50a 45%, var(--text)); border-color:#e5a50a; }
.dt-head { display:flex; gap:10px; align-items:flex-start; justify-content:space-between; flex-wrap:wrap; }
.dt-goal { font-size:15px; font-weight:600; overflow-wrap:anywhere; }
.dt-sub { font-size:12px; color:var(--text-dim); margin-top:3px; }
.dt-ctl { display:flex; gap:6px; flex-wrap:wrap; }
.dt-steer { display:grid; grid-template-columns:minmax(0,1fr) auto; gap:6px; margin-top:10px; }
.dt-steer input, .dt-type input { font:inherit; font-size:13px; color:var(--text); background:var(--bg); border:1px solid var(--border);
  border-radius:8px; padding:6px 8px; min-width:0; }
.dt-screen { position:relative; border:1px solid var(--border); border-radius:10px; overflow:hidden; background:#111;
  aspect-ratio:1280 / 800; outline:none; }
.dt-screen.mine { border-color:#e5a50a; box-shadow:0 0 0 2px rgba(229,165,10,.25); }
.dt-screen img { width:100%; height:100%; display:block; object-fit:contain; user-select:none; }
.dt-screen.mine img { cursor:pointer; }
.dt-empty { position:absolute; inset:0; display:grid; place-items:center; text-align:center; color:#aaa; font-size:13px; padding:20px; }
.dt-bar { display:flex; gap:10px; align-items:center; font-size:12px; color:var(--text-dim); margin:8px 0 0; min-height:18px; flex-wrap:wrap; }
.dt-lock { font-weight:600; color:#3ddc84; }
.dt-lock.off { color:#e5a50a; }
.dt-type { display:grid; grid-template-columns:minmax(0,1fr) auto auto; gap:6px; margin-top:8px; }
.dt-steps { display:flex; flex-direction:column; gap:5px; font-size:12px; max-height:340px; overflow:auto; }
.dt-step { display:grid; grid-template-columns:46px 56px minmax(0,1fr); gap:6px; }
.dt-step .t { color:var(--text-dim); }
.dt-step .d { font-weight:700; } .dt-step .d.allow { color:#3ddc84; } .dt-step .d.ask { color:#e5a50a; }
.dt-step .d.deny { color:#e5534b; } .dt-step .d.note { color:var(--text-dim); }
.dt-step .x { overflow-wrap:anywhere; } .dt-step.bad .x { color:#e5534b; }
.dt-result { white-space:pre-wrap; font-size:13px; line-height:1.5; overflow-wrap:anywhere; }
.dt-rules table { width:100%; border-collapse:collapse; font-size:13px; }
.dt-rules td { padding:4px 6px; border-top:1px solid var(--border); }
.dt-rules select { font:inherit; font-size:12px; color:var(--text); background:var(--bg); border:1px solid var(--border); border-radius:6px; padding:2px 4px; }
.dt-msg { font-size:12px; color:var(--text-dim); min-height:16px; }
.dt-msg.err { color:#e5534b; }
@media (max-width: 1000px) { .dt { grid-template-columns:1fr; } }
`;

const STATUS_WORD = { queued: 'Queued', running: 'Working', paused: 'Paused', done: 'Done', failed: 'Stopped', stopped: 'Stopped', cancelled: 'Cancelled' };
const RULE_TOOLS = ['web_search', 'browse_url', 'browser_read', 'browser_scroll', 'browser_back', 'recall_memory',
  'search_library', 'save_report', 'write_file', 'run_command', 'send_email'];

function injectStyle() {
  if (document.getElementById('dt-style')) return;
  const s = document.createElement('style');
  s.id = 'dt-style';
  s.textContent = CSS;
  document.head.appendChild(s);
}

function el(tag, cls, text) {
  const n = document.createElement(tag);
  if (cls) n.className = cls;
  if (text !== undefined && text !== null) n.textContent = String(text);
  return n;
}

function clock(t) {
  return t ? new Date(t * 1000).toLocaleTimeString([], { hour: '2-digit', minute: '2-digit' }) : '';
}

let wanted = null;             // what the page opens on: a task id, a "run:..." or "new" (the box to write one in)
export function openTaskAt(ref) { wanted = ref; }

export async function renderTasksPage(main, { api, setTeardown }) {
  injectStyle();
  main.innerHTML = '';
  const page = el('div', 'page');
  const header = el('div', 'page-header');
  const titles = el('div');
  titles.append(el('h1', 'page-title', 'Tasks'),
    el('div', 'page-sub', "Background tasks Lumi works on while you do something else. She only reads (search, pages, memory); anything that writes or sends asks you first."));
  header.append(titles);
  const body = el('div', 'page-scroll');
  const grid = el('div', 'dt');
  const left = el('div', 'dt-col');
  const right = el('div', 'dt-col');
  grid.append(left, right);
  body.append(grid);
  page.append(header, body);
  main.append(page);

  // ── left: new task + list ──
  const newCard = el('div', 'dt-card dt-new');
  const goal = el('textarea');
  goal.setAttribute('aria-label', 'New task');
  goal.placeholder = 'e.g. Find three cheap flights from Atlanta to Tokyo in March and compare them';
  const addRow = el('div', 'row');
  const addBtn = el('button', 'btn btn-primary btn-sm', 'Give Lumi this task');
  addRow.append(addBtn);
  const addMsg = el('div', 'dt-msg');
  newCard.append(el('h3', '', 'New task'), goal, addRow, addMsg);
  const listCard = el('div', 'dt-card');
  const list = el('div', 'dt-list');
  listCard.append(el('h3', '', 'Tasks'), list);
  left.append(newCard, listCard);

  // ── right: the selected task ──
  const taskCard = el('div', 'dt-card');
  const head = el('div', 'dt-head');
  const headText = el('div');
  const goalEl = el('div', 'dt-goal', 'No task yet');
  const subEl = el('div', 'dt-sub');
  headText.append(goalEl, subEl);
  const ctl = el('div', 'dt-ctl');
  const pauseBtn = el('button', 'btn btn-sm', 'Pause');
  const takeBtn = el('button', 'btn btn-sm', 'Take over');
  const cancelBtn = el('button', 'btn btn-sm', 'Cancel');
  ctl.append(pauseBtn, takeBtn, cancelBtn);
  head.append(headText, ctl);
  const steer = el('div', 'dt-steer');
  const steerIn = el('input');
  steerIn.setAttribute('aria-label', 'A note for her next step');
  steerIn.placeholder = 'Steer her: a note she gets with her next step (e.g. "only nonstop flights")';
  const steerBtn = el('button', 'btn btn-sm', 'Steer');
  steer.append(steerIn, steerBtn);
  const msg = el('div', 'dt-msg');
  taskCard.append(head, steer, msg);

  const liveCard = el('div', 'dt-card');
  const screen = el('div', 'dt-screen');
  screen.tabIndex = 0;
  const img = el('img');
  img.alt = "Lumi's browser";
  img.draggable = false;
  img.style.display = 'none';
  const empty = el('div', 'dt-empty', "Her browser shows here while a task uses it.");
  screen.append(img, empty);
  const bar = el('div', 'dt-bar');
  const lock = el('span', 'dt-lock');
  const where = el('span');
  bar.append(lock, where);
  const typeRow = el('div', 'dt-type');
  const typeIn = el('input');
  typeIn.placeholder = 'Type into the page (click a box in the picture first)';
  const typeBtn = el('button', 'btn btn-sm', 'Type');
  const enterBtn = el('button', 'btn btn-sm', 'Type + Enter');
  typeRow.append(typeIn, typeBtn, enterBtn);
  typeRow.style.display = 'none';
  liveCard.append(el('h3', '', 'Her browser, live'), screen, bar, typeRow);

  const stepsCard = el('div', 'dt-card');
  const steps = el('div', 'dt-steps');
  stepsCard.append(el('h3', '', 'What she did'), steps);
  const resultCard = el('div', 'dt-card');
  const result = el('div', 'dt-result');
  resultCard.append(el('h3', '', 'Result'), result);
  resultCard.style.display = 'none';

  const rulesCard = el('div', 'dt-card dt-rules');
  const rulesBody = el('div');
  const rulesMsg = el('div', 'dt-msg');
  rulesCard.append(el('h3', '', 'Standing rules'),
    el('div', 'dt-sub', 'Checked before every tool call. Writing, running commands and sending can be made stricter, never allowed.'),
    rulesBody, rulesMsg);
  right.append(taskCard, liveCard, resultCard, stepsCard, rulesCard);

  // ── state ──
  let selected = null;          // task id picked in the list (null: the running one)
  let run = null;               // an agent-mode run picked instead ("run:...")
  if (wanted === 'new') setTimeout(() => goal.focus(), 0);
  else if (String(wanted || '').startsWith('run:')) run = wanted;
  else if (wanted) selected = Number(wanted);
  wanted = null;
  let snap = null;
  let stopped = false;
  let stateTimer = null, frameTimer = null;
  let seq = -1;
  let objectUrl = null;
  let viewport = { width: 1280, height: 800 };
  let rulesKey = '';

  async function doAction(data, btn, out = msg) {
    if (btn) btn.disabled = true;
    try {
      const r = await api('/api/duet/action', { method: 'POST', body: data, csrf: true });
      out.className = 'dt-msg';
      out.textContent = r.message || '';
      await refresh();
      return true;
    } catch (e) {
      out.className = 'dt-msg err';
      out.textContent = e.message;
      return false;
    } finally {
      if (btn) btn.disabled = false;
    }
  }

  function renderList() {
    list.innerHTML = '';
    const chat = snap.chat_runs || [];
    if (!snap.tasks.length && !chat.length) { list.append(el('div', 'dt-sub', 'Nothing yet. Give her a task above.')); return; }
    const sel = snap.selected && snap.selected.id;
    for (const t of snap.tasks) {
      const b = el('button', 'dt-item' + (t.id === sel ? ' sel' : ''));
      b.append(el('span', 'dt-pill ' + t.status, STATUS_WORD[t.status] || t.status), el('span', 'g', `#${t.id} ${t.goal}`));
      b.title = t.goal;
      b.addEventListener('click', () => { selected = t.id; run = null; refresh(); });
      if (run) b.classList.remove('sel');
      list.append(b);
    }
    if (chat.length) list.append(el('div', 'dt-sub', 'From the chat, in agent mode'));
    for (const r of chat) {
      const b = el('button', 'dt-item' + (r.ref === run ? ' sel' : ''));
      b.append(el('span', 'dt-pill ' + r.status, STATUS_WORD[r.status] || r.status), el('span', 'g', r.goal));
      b.title = r.goal;
      b.addEventListener('click', () => { run = r.ref; refresh(); });
      list.append(b);
    }
  }

  function renderRun(r) {
    goalEl.textContent = r.goal;
    subEl.textContent = [STATUS_WORD[r.status] || r.status, `started ${clock(r.started)}`, r.finished && `finished ${clock(r.finished)}`,
      `${r.steps} step${r.steps === 1 ? '' : 's'}`].filter(Boolean).join(', ');
    ctl.style.display = '';
    takeBtn.style.display = 'none';
    pauseBtn.textContent = 'Pause';
    pauseBtn.style.display = r.can.includes('pause') ? '' : 'none';
    cancelBtn.style.display = r.can.includes('cancel') ? '' : 'none';
    steer.style.display = r.can.includes('steer') ? '' : 'none';
    resultCard.style.display = r.result ? '' : 'none';
    result.textContent = r.result;
    steps.replaceChildren(el('div', 'dt-sub', 'The steps of a run from the chat are in its activity card there.'));
  }

  function renderTask() {
    const picked = run && (snap.chat_runs || []).find((r) => r.ref === run);
    if (picked) { renderRun(picked); return; }
    const t = snap.selected;
    const mine = t && snap.takeover === t.id;
    ctl.style.display = steer.style.display = t ? '' : 'none';
    if (!t) { goalEl.textContent = 'No task yet'; subEl.textContent = ''; resultCard.style.display = 'none'; steps.innerHTML = ''; return; }
    goalEl.textContent = `#${t.id} ${t.goal}`;
    const bits = [STATUS_WORD[t.status] || t.status];
    if (t.started) bits.push(`started ${clock(t.started)}`);
    if (t.finished) bits.push(`finished ${clock(t.finished)}`);
    if (t.steering) bits.push(`${t.steering} note${t.steering > 1 ? 's' : ''} waiting for her`);
    if (mine) bits.push('you have the browser');
    subEl.textContent = bits.join(' · ');
    const live = t.status === 'running' || t.status === 'queued' || t.status === 'paused';
    pauseBtn.style.display = live && !mine ? '' : 'none';
    pauseBtn.textContent = t.status === 'paused' || (snap.paused || []).includes(t.id) ? 'Resume' : 'Pause';
    cancelBtn.style.display = live ? '' : 'none';
    takeBtn.style.display = t.status === 'running' && snap.current === t.id ? '' : 'none';
    takeBtn.textContent = mine ? 'Hand back' : 'Take over';
    takeBtn.className = 'btn btn-sm' + (mine ? ' btn-primary' : '');
    steer.style.display = live ? '' : 'none';

    const text = t.result || (t.error ? `Stopped: ${t.error.replace(/_/g, ' ')}` : '');
    resultCard.style.display = text ? '' : 'none';
    result.textContent = text;

    steps.innerHTML = '';
    if (!t.steps.length) steps.append(el('div', 'dt-sub', t.status === 'queued' ? 'Waiting for her turn.' : 'No steps yet.'));
    for (const s of t.steps.slice().reverse()) {
      const row = el('div', 'dt-step' + (s.ok ? '' : ' bad'));
      const d = s.kind === 'note' ? 'note' : (s.decision || '');
      row.append(el('span', 't', clock(s.time)), el('span', 'd ' + d, d === 'note' ? 'note' : d),
        el('span', 'x', s.tool ? `${s.tool}: ${s.summary}` : s.summary));
      steps.append(row);
    }
  }

  function renderLive() {
    const b = snap.browser;
    const t = snap.selected;
    const mine = t && snap.takeover === t.id;
    screen.classList.toggle('mine', !!mine);
    typeRow.style.display = mine ? '' : 'none';
    if (!b) { lock.textContent = ''; where.textContent = "Her browser isn't available."; return; }
    viewport = b.viewport || viewport;
    if (mine) { lock.className = 'dt-lock off'; lock.textContent = 'Yours: click, type and scroll in the picture'; }
    else if (b.guard) { lock.className = 'dt-lock'; lock.textContent = 'Read-only: no forms can be sent'; }
    else lock.textContent = '';
    where.textContent = b.busy || b.title || b.url || (b.open ? 'Idle' : 'Not open');
    if (!b.open && seq > 0) { img.style.display = 'none'; empty.style.display = ''; }
  }

  function renderRules() {
    const key = JSON.stringify(snap.rules);
    if (key === rulesKey) return;
    rulesKey = key;
    rulesBody.innerHTML = '';
    const table = el('table');
    const tools = [...new Set([...RULE_TOOLS, ...Object.keys(snap.rules)])];
    for (const tool of tools) {
      const tr = el('tr');
      const readOnly = snap.read_only.includes(tool);
      const sel = el('select');
      sel.setAttribute('aria-label', `Rule for ${tool}`);
      const def = readOnly ? 'allow' : 'ask';
      for (const [v, label] of [['', `Default (${def})`], ['allow', 'Allow'], ['ask', 'Ask first'], ['deny', 'Deny']]) {
        const o = el('option', '', label);
        o.value = v;
        if (v === 'allow' && !readOnly && tool !== 'save_report') o.disabled = true;
        sel.append(o);
      }
      sel.value = snap.rules[tool] || '';
      sel.addEventListener('change', () => doAction({ action: 'rule', tool, decision: sel.value || 'reset' }, sel, rulesMsg));
      const cell = el('td');
      cell.append(sel);
      tr.append(el('td', '', tool), cell);
      table.append(tr);
    }
    rulesBody.append(table);
  }

  async function refresh() {
    try {
      const q = selected ? `?task=${selected}` : '';
      snap = await api('/api/duet' + q);
      if (!snap.enabled) { goalEl.textContent = 'Background tasks are off (LUMI_DUET=0).'; return; }
      renderList(); renderTask(); renderLive(); renderRules();
    } catch (e) {
      msg.className = 'dt-msg err';
      msg.textContent = `Can't reach Lumi: ${e.message}`;
    }
  }

  // Frames: only while this page is open and visible, and a task is running or yours.
  async function pullFrame() {
    if (stopped) return;
    const t = snap && snap.selected;
    const want = !document.hidden && t && (t.status === 'running' || snap.takeover === t.id);
    if (want) {
      try {
        const res = await fetch(`/api/browser/frame?seq=${seq}`, { credentials: 'same-origin', cache: 'no-store' });
        const n = Number(res.headers.get('X-Frame-Seq') || -1);
        if (res.status === 200 && n !== seq) {
          seq = n;
          const blob = await res.blob();
          if (objectUrl) URL.revokeObjectURL(objectUrl);
          objectUrl = URL.createObjectURL(blob);
          img.src = objectUrl;
          img.style.display = '';
          empty.style.display = 'none';
        }
      } catch (_) { /* next pull */ }
    }
    if (!stopped) frameTimer = setTimeout(pullFrame, want ? 330 : 1000);
  }

  async function loopState() {
    if (stopped) return;
    await refresh();
    if (!stopped) stateTimer = setTimeout(loopState, document.hidden ? 5000 : 1500);
  }

  // ── controls ──
  addBtn.addEventListener('click', async () => {
    const text = goal.value.trim();
    if (!text) return;
    if (await doAction({ action: 'add', text }, addBtn, addMsg)) { goal.value = ''; selected = null; run = null; }
  });
  goal.addEventListener('keydown', (e) => { if (e.key === 'Enter' && (e.ctrlKey || e.metaKey)) addBtn.click(); });
  pauseBtn.addEventListener('click', () => {
    doAction({ action: pauseBtn.textContent === 'Resume' ? 'resume' : 'pause', id: run || snap.selected.id }, pauseBtn);
  });
  cancelBtn.addEventListener('click', () => {
    if (confirm(run ? 'Cancel this run?' : `Cancel task #${snap.selected.id}?`)) doAction({ action: 'cancel', id: run || snap.selected.id }, cancelBtn);
  });
  takeBtn.addEventListener('click', () => {
    const t = snap.selected;
    doAction({ action: snap.takeover === t.id ? 'hand_back' : 'take_over', id: t.id }, takeBtn);
  });
  const sendSteer = async () => {
    const text = steerIn.value.trim();
    if (text && await doAction({ action: 'steer', id: run || snap.selected.id, text }, steerBtn)) steerIn.value = '';
  };
  steerBtn.addEventListener('click', sendSteer);
  steerIn.addEventListener('keydown', (e) => { if (e.key === 'Enter') sendSteer(); });

  // Your input while you have the browser (Take over), through the Browser page's input route.
  const mineNow = () => snap && snap.selected && snap.takeover === snap.selected.id;
  async function input(ev) {
    if (!mineNow()) return;
    try { await api('/api/browser/input', { method: 'POST', body: ev, csrf: true }); }
    catch (e) { msg.className = 'dt-msg err'; msg.textContent = e.message; }
  }
  img.addEventListener('click', (e) => {
    if (!mineNow()) return;
    const r = img.getBoundingClientRect();
    const scale = Math.min(r.width / viewport.width, r.height / viewport.height);
    const w = viewport.width * scale, h = viewport.height * scale;
    const x = (e.clientX - r.left - (r.width - w) / 2) / scale;
    const y = (e.clientY - r.top - (r.height - h) / 2) / scale;
    if (x < 0 || y < 0 || x > viewport.width || y > viewport.height) return;
    screen.focus();
    input({ type: 'click', x: Math.round(x), y: Math.round(y) });
  });
  screen.addEventListener('wheel', (e) => {
    if (!mineNow()) return;
    e.preventDefault();
    input({ type: 'scroll', dy: Math.round(e.deltaY) });
  }, { passive: false });
  const KEYS = new Set(['Enter', 'Backspace', 'Tab', 'Escape', 'ArrowUp', 'ArrowDown', 'ArrowLeft', 'ArrowRight',
    'PageUp', 'PageDown', 'Home', 'End', 'Delete']);
  screen.addEventListener('keydown', (e) => {
    if (!mineNow()) return;
    if (KEYS.has(e.key)) { e.preventDefault(); input({ type: 'key', key: e.key }); }
    else if (e.key.length === 1 && !e.ctrlKey && !e.metaKey && !e.altKey) { e.preventDefault(); input({ type: 'text', text: e.key }); }
  });
  const typeIt = async (enter) => {
    const text = typeIn.value;
    if (text) await input({ type: 'text', text });
    if (enter) await input({ type: 'key', key: 'Enter' });
    typeIn.value = '';
  };
  typeBtn.addEventListener('click', () => typeIt(false));
  enterBtn.addEventListener('click', () => typeIt(true));
  typeIn.addEventListener('keydown', (e) => { if (e.key === 'Enter') typeIt(true); });

  setTeardown(() => {
    stopped = true;
    clearTimeout(stateTimer);
    clearTimeout(frameTimer);
    if (objectUrl) URL.revokeObjectURL(objectUrl);
  });
  await loopState();
  pullFrame();
}
