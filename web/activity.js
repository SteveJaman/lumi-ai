/* Agent Activity Feed (dashboard) and Quick Claude (a chat panel on every page).
 *
 * mountActivity(el, {api, socket}) -> teardown   the dashboard section (host tabs only)
 * initQuickClaude({api, state})                  the floating "Claude" toggle (host tabs only)
 *
 * Feed data: socket.io "activity_update" (modules/activity_feed.py) after "activity_join";
 * approvals: "approval_request" / "approval_resolved" / "approval_expired", answered with
 * "activity_approval" {id, decision: approve|always|decline}. Every page-supplied string is
 * set with textContent, never innerHTML.
 */

const STYLE = `
.act { display:grid; gap:12px; margin-bottom:16px; }
.act-row { display:flex; gap:12px; flex-wrap:wrap; align-items:center; }
.act-card { border:1px solid var(--border); border-radius:12px; padding:12px 14px; background:var(--accent-bg); }
.act-card h4 { margin:0 0 6px; font-size:12px; letter-spacing:.06em; text-transform:uppercase; color:var(--text-dim); }
.act-badge { display:inline-flex; gap:6px; align-items:center; padding:4px 10px; border-radius:999px;
  border:1px solid var(--border); font-size:13px; }
.act-now b { color:var(--accent); }
.act-muted { color:var(--text-dim); font-size:12px; }
.act-result { border-left:4px solid var(--success, #3a9); }
.act-result.bad { border-left-color:var(--warn, #c63); }
.act-appr { display:flex; gap:8px; align-items:center; flex-wrap:wrap; padding:8px 0; border-top:1px dashed var(--border); }
.act-appr:first-of-type { border-top:0; }
.act-appr code { font-size:12px; }
.act-list { list-style:none; margin:0; padding:0; display:grid; gap:4px; font-size:13px; }
.act-list li { display:flex; gap:8px; justify-content:space-between; }
.act-bar { height:4px; border-radius:2px; background:var(--border); overflow:hidden; margin-top:3px; }
.act-bar i { display:block; height:100%; background:var(--accent); }
.act-k-error { color:var(--warn, #c63); } .act-k-done { color:var(--success, #3a9); }
.act-shelf { display:flex; gap:8px; overflow-x:auto; padding-bottom:4px; }
.act-shelf button { padding:0; border:1px solid var(--border); border-radius:8px; overflow:hidden; background:none;
  cursor:pointer; flex:0 0 auto; }
.act-shelf img { display:block; width:128px; height:80px; object-fit:cover; }
.qc-toggle { position:fixed; right:18px; bottom:18px; z-index:900; border-radius:999px; padding:9px 14px;
  border:1px solid var(--border-hi); background:var(--accent); color:#fff; font-weight:600; cursor:pointer;
  box-shadow:0 4px 16px rgba(0,0,0,.2); }
.qc-panel { position:fixed; right:18px; bottom:66px; z-index:900; width:min(420px, calc(100vw - 36px));
  height:min(560px, calc(100vh - 120px)); display:none; flex-direction:column; border-radius:14px;
  border:1px solid var(--border-hi); background:var(--bg); box-shadow:0 10px 40px rgba(0,0,0,.3); }
.qc-panel.open { display:flex; }
.qc-head { display:flex; gap:8px; align-items:center; padding:10px 12px; border-bottom:1px solid var(--border); }
.qc-head .qc-title { font-weight:700; flex:1; }
.qc-log { flex:1; overflow-y:auto; padding:10px 12px; display:flex; flex-direction:column; gap:8px; font-size:14px; }
.qc-msg { padding:8px 10px; border-radius:10px; white-space:pre-wrap; word-break:break-word; max-width:92%; }
.qc-msg.me { align-self:flex-end; background:var(--accent-bg); }
.qc-msg.claude { align-self:flex-start; border:1px solid var(--border); }
.qc-msg.sys { align-self:center; color:var(--text-dim); font-size:12px; }
.qc-form { display:flex; gap:8px; padding:10px 12px; border-top:1px solid var(--border); }
.qc-form textarea { flex:1; resize:none; height:42px; border-radius:8px; border:1px solid var(--border); padding:8px;
  background:transparent; color:var(--text); font:inherit; }
`;

function injectStyle() {
  if (document.getElementById('act-style')) return;
  const s = document.createElement('style');
  s.id = 'act-style';
  s.textContent = STYLE;
  document.head.appendChild(s);
}

function el(tag, cls, text) {
  const n = document.createElement(tag);
  if (cls) n.className = cls;
  if (text !== undefined && text !== null) n.textContent = String(text);
  return n;
}

function ago(ts) {
  const s = Math.max(0, Date.now() / 1000 - ts);
  if (s < 60) return `${Math.round(s)}s ago`;
  if (s < 3600) return `${Math.round(s / 60)} min ago`;
  return `${Math.round(s / 3600)} h ago`;
}

const REASON = {
  task_complete: 'Done', turn_complete: 'Done', task_failed: 'Failed', model_stalled: 'Stalled',
  stagnant: 'Stuck', safety_cap: 'Step cap', time_budget: 'Out of time', error: 'Error',
};

export function mountActivity(root, { api, socket }) {
  injectStyle();
  const sock = socket && socket();
  root.innerHTML = '';
  const wrap = el('section', 'act');
  root.appendChild(wrap);
  let snap = null;
  let approvals = [];
  let dismissed = 0;

  async function ask(name) {
    try {
      await api('/api/screenshots/ask', { method: 'POST', csrf: true, body: { name } });
      flash(`Sent ${name} to Lumi: her answer is in the chat.`);
    } catch (e) { flash(`Couldn't send it: ${e.message}`); }
  }
  async function refreshShelf() {
    try {
      const r = await api('/api/screenshots/refresh', { method: 'POST', csrf: true, body: {} });
      if (snap) { snap.screenshots = r.items; draw(); }
      flash(r.new ? `${r.new} new screenshot(s).` : 'No new screenshots.');
    } catch (e) { flash(`Refresh failed: ${e.message}`); }
  }
  let flashMsg = '';
  function flash(msg) { flashMsg = msg; draw(); setTimeout(() => { if (flashMsg === msg) { flashMsg = ''; draw(); } }, 5000); }

  function draw() {
    wrap.innerHTML = '';
    const top = el('div', 'act-row');
    const ne = snap && snap.next_event;
    if (ne) top.appendChild(el('span', 'act-badge', `📅 ${ne.text}`));
    if (!sock || !sock.connected) top.appendChild(el('span', 'act-muted', 'Not connected'));
    if (flashMsg) top.appendChild(el('span', 'act-muted', flashMsg));
    if (top.childNodes.length) wrap.appendChild(top);

    // now
    const now = el('div', 'act-card act-now');
    now.appendChild(el('h4', '', 'Agent activity'));
    const cur = snap && snap.current;
    if (cur) {
      const line = el('div');
      line.appendChild(el('b', '', `Step ${cur.step || 0}`));
      line.appendChild(document.createTextNode(` · ${cur.task || 'choosing a task'}`));
      now.appendChild(line);
      if (cur.tool) now.appendChild(el('div', 'act-muted', `Running ${cur.tool} ${cur.tool_args || ''}`));
      now.appendChild(el('div', 'act-muted', `Goal: ${cur.goal || ''}`));
    } else {
      now.appendChild(el('div', 'act-muted', 'Idle. Turn on agent mode (!agent_on) and give Lumi a task.'));
    }
    wrap.appendChild(now);

    // result banner
    const res = snap && snap.result;
    if (res && res.time > dismissed) {
      const b = el('div', `act-card act-result${res.ok ? '' : ' bad'}`);
      const h = el('h4', '', `${REASON[res.reason] || res.reason} · ${res.steps} step(s), ${res.duration_s}s`);
      const x = el('button', 'btn btn-sm', 'Dismiss');
      x.style.float = 'right';
      x.onclick = () => { dismissed = res.time; draw(); };
      b.appendChild(x); b.appendChild(h);
      b.appendChild(el('div', '', res.text));
      wrap.appendChild(b);
    }

    // approvals
    if (approvals.length) {
      const a = el('div', 'act-card');
      a.appendChild(el('h4', '', `Waiting for you (${approvals.length})`));
      for (const r of approvals) {
        const row = el('div', 'act-appr');
        row.appendChild(el('code', '', r.tool));
        row.appendChild(el('span', 'act-muted', (r.preview || '').slice(0, 140)));
        const btn = (label, decision, cls) => {
          const b = el('button', `btn btn-sm ${cls || ''}`, label);
          b.onclick = () => {
            sock.emit('activity_approval', { id: r.id, decision });
            approvals = approvals.filter((x) => x.id !== r.id);
            draw();
          };
          row.appendChild(b);
        };
        btn('Approve', 'approve', 'btn-primary');
        if (r.can_always) btn('Always allow', 'always');
        btn('Deny', 'decline');
        a.appendChild(row);
      }
      wrap.appendChild(a);
    }

    // notices (Event API) and sessions
    const grid = el('div', 'act-row');
    grid.style.alignItems = 'stretch';
    const notes = el('div', 'act-card');
    notes.style.flex = '1 1 260px';
    notes.appendChild(el('h4', '', 'Notifications'));
    const nl = el('ul', 'act-list');
    for (const n of (snap && snap.notices) || []) {
      const li = el('li');
      const left = el('div');
      left.style.flex = '1';
      left.appendChild(el('span', `act-k-${n.kind}`, n.title));
      if (n.body) left.appendChild(el('div', 'act-muted', n.body));
      if (typeof n.progress === 'number') {
        const bar = el('div', 'act-bar');
        const fill = el('i');
        fill.style.width = `${n.progress}%`;
        bar.appendChild(fill);
        left.appendChild(bar);
      }
      li.appendChild(left);
      li.appendChild(el('span', 'act-muted', ago(n.time)));
      nl.appendChild(li);
    }
    if (!nl.childNodes.length) nl.appendChild(el('li', 'act-muted', 'None yet. Try: lumi-notify "Hello"'));
    notes.appendChild(nl);
    grid.appendChild(notes);

    const ses = el('div', 'act-card');
    ses.style.flex = '1 1 260px';
    ses.appendChild(el('h4', '', 'Recent agent runs'));
    const sl = el('ul', 'act-list');
    for (const s of (snap && snap.sessions) || []) {
      const li = el('li');
      li.appendChild(el('span', '', (s.goal || s.session_id || '').slice(0, 60)));
      li.appendChild(el('span', s.termination_reason === 'task_complete' ? 'act-k-done' : 'act-muted',
        `${REASON[s.termination_reason] || s.termination_reason} · ${s.steps}`));
      sl.appendChild(li);
    }
    if (!sl.childNodes.length) sl.appendChild(el('li', 'act-muted', 'No runs logged yet.'));
    ses.appendChild(sl);
    grid.appendChild(ses);
    wrap.appendChild(grid);

    // screenshot shelf
    const sh = el('div', 'act-card');
    const hd = el('div', 'act-row');
    hd.appendChild(el('h4', '', 'Screenshot shelf'));
    const rb = el('button', 'btn btn-sm', 'Refresh');
    rb.onclick = refreshShelf;
    hd.appendChild(rb);
    hd.appendChild(el('span', 'act-muted', 'Click one to have Lumi look at it.'));
    sh.appendChild(hd);
    const shelf = el('div', 'act-shelf');
    for (const s of (snap && snap.screenshots) || []) {
      const b = el('button');
      b.title = `${s.name} · ${ago(s.time)}`;
      const img = el('img');
      img.loading = 'lazy';
      img.alt = s.name;
      img.src = `/api/screenshots/file/${encodeURIComponent(s.name)}`;
      b.appendChild(img);
      b.onclick = () => ask(s.name);
      shelf.appendChild(b);
    }
    if (!shelf.childNodes.length) shelf.appendChild(el('span', 'act-muted', 'No screenshots yet (Win+Shift+S, then save, or PrtScn).'));
    sh.appendChild(shelf);
    wrap.appendChild(sh);
  }

  if (!sock) { draw(); return () => {}; }
  const onSnap = (s) => { if (s && s.type === 'activity_update') { snap = s; draw(); } };
  const onReq = (p) => {
    if (p && p.id && !approvals.some((a) => a.id === p.id)) {
      approvals.push({ id: String(p.id), tool: String(p.tool || ''), preview: String(p.preview || ''), can_always: !!p.can_always });
      draw();
    }
  };
  const drop = (p) => { approvals = approvals.filter((a) => a.id !== (p && p.id)); draw(); };
  const onConnect = () => { sock.emit('activity_join'); draw(); };
  const handlers = [['activity_update', onSnap], ['approval_request', onReq], ['approval_resolved', drop],
                    ['approval_expired', drop], ['connect', onConnect], ['disconnect', draw]];
  for (const [ev, fn] of handlers) sock.on(ev, fn);
  if (sock.connected) sock.emit('activity_join');
  draw();
  const tick = setInterval(draw, 30000);           // "x min ago" and the calendar badge stay fresh
  return () => {
    clearInterval(tick);
    try { sock.emit('activity_leave'); } catch (_) {}
    for (const [ev, fn] of handlers) sock.off(ev, fn);
  };
}

/* ── Quick Claude ─────────────────────────────────────────────────── */

let _qc = null;

export function initQuickClaude({ api, state }) {
  if (_qc || !state.isLocal) return;           // host only: it runs Claude Code on this PC
  injectStyle();
  const toggle = el('button', 'qc-toggle', '✳ Claude');
  toggle.title = 'Quick Claude: chat with your Claude Code (Ctrl+Shift+K)';
  const panel = el('div', 'qc-panel');
  const head = el('div', 'qc-head');
  head.appendChild(el('span', 'qc-title', 'Quick Claude'));
  const model = el('select');
  for (const m of ['auto', 'haiku', 'sonnet', 'opus']) {
    const o = el('option', '', m);
    o.value = m;
    model.appendChild(o);
  }
  model.title = '/model: haiku is cheapest, opus strongest. Also used for Lumi\'s Claude Code hand-offs.';
  const open = el('a', 'btn btn-sm', 'claude.ai ↗');
  open.href = 'https://claude.ai/new';
  open.target = '_blank';
  open.rel = 'noopener noreferrer';
  const fresh = el('button', 'btn btn-sm', 'New');
  const close = el('button', 'btn btn-sm', '✕');
  head.append(model, fresh, open, close);
  const log = el('div', 'qc-log');
  const form = el('form', 'qc-form');
  const input = el('textarea');
  input.placeholder = 'Ask Claude… (/model, /new, /usage)';
  const send = el('button', 'btn btn-primary', 'Send');
  send.type = 'submit';
  form.append(input, send);
  panel.append(head, log, form);
  document.body.append(panel, toggle);

  const add = (who, text) => {
    log.appendChild(el('div', `qc-msg ${who}`, text));
    log.scrollTop = log.scrollHeight;
  };
  let busy = false;
  async function say(text) {
    if (!text || busy) return;
    busy = true;
    send.disabled = true;
    if (!text.startsWith('/')) add('me', text);
    const wait = el('div', 'qc-msg sys', 'Claude is thinking…');
    log.appendChild(wait);
    try {
      const r = await api('/api/claude_chat', { method: 'POST', csrf: true, body: { text } });
      wait.remove();
      if (r.ok) add(r.command ? 'sys' : 'claude', r.text + (r.command || !r.tokens ? '' : `\n— ${r.model}, ${r.tokens.toLocaleString()} tokens`));
      else add('sys', r.error);
      if (r.pinned) model.value = r.pinned;
    } catch (e) { wait.remove(); add('sys', `Error: ${e.message}`); }
    busy = false;
    send.disabled = false;
  }
  form.onsubmit = (e) => { e.preventDefault(); const t = input.value.trim(); input.value = ''; say(t); };
  input.onkeydown = (e) => { if (e.key === 'Enter' && !e.shiftKey) { e.preventDefault(); form.requestSubmit(); } };
  model.onchange = () => say(`/model ${model.value}`);
  fresh.onclick = () => { log.innerHTML = ''; say('/new'); };
  const flip = (force) => {
    const on = force ?? !panel.classList.contains('open');
    panel.classList.toggle('open', on);
    if (on) {
      input.focus();
      api('/api/claude_chat').then((s) => {
        model.value = s.pinned || 'auto';
        if (!s.available) add('sys', 'Claude Code isn\'t installed on this PC (npm install -g @anthropic-ai/claude-code).');
      }).catch(() => {});
    }
  };
  toggle.onclick = () => flip();
  close.onclick = () => flip(false);
  document.addEventListener('keydown', (e) => {
    if (e.ctrlKey && e.shiftKey && (e.key === 'K' || e.key === 'k')) { e.preventDefault(); flip(); }
  });
  _qc = { flip };
}
