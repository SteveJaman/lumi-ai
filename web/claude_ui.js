/* Shared pieces of the Claude panels (floating ✳ panel and the Claude page):
 * their styles, and the Code | Chat switch.
 *
 * Code = Claude Code CLI with read-only file tools. Chat = the same CLI with every tool off.
 * Both run on your Claude plan; /backend code|chat on the server (modules/claude_chat.py) does the work.
 */

const CSS = `
:root { --qc-base: #0b141c; --qc-ink: #e8f1f4; --qc-fill: var(--accent); --qc-on: #04201b; }
html[data-theme="light"] { --qc-base: #ffffff; --qc-ink: #14232b; --qc-fill: var(--accent-hi, #2B7268); --qc-on: #ffffff; }

/* floating panel: fully solid (a flat base colour under the theme tint, so nothing shows through) */
.qc-toggle { position:fixed; right:18px; bottom:18px; z-index:900; border-radius:999px; padding:9px 14px;
  border:1px solid var(--border-hi); background:var(--qc-fill); color:var(--qc-on); font-weight:700; cursor:pointer;
  box-shadow:0 4px 16px rgba(0,0,0,.25); }
.qc-panel { position:fixed; right:18px; bottom:66px; z-index:900; width:min(420px, calc(100vw - 36px));
  height:min(560px, calc(100vh - 120px)); display:none; flex-direction:column; border-radius:14px; overflow:hidden;
  border:1px solid var(--border-hi); background-color:var(--qc-base); background-image:linear-gradient(var(--bg-elev, transparent), var(--bg-elev, transparent));
  color:var(--text); box-shadow:0 12px 44px rgba(0,0,0,.45); opacity:1; backdrop-filter:none; }
.qc-panel.open { display:flex; }
body.view-claude .qc-toggle, body.view-claude .qc-panel { display:none !important; }

.qc-head { display:flex; gap:8px; align-items:center; flex-wrap:wrap; padding:10px 12px; border-bottom:1px solid var(--border); }
.qc-head .qc-title { font-weight:700; flex:1; min-width:80px; }
.qc-head select { background-color:var(--qc-base); color:var(--text); border:1px solid var(--border); border-radius:8px; padding:4px 6px; }
.qc-head select option { background:var(--qc-base); color:var(--text); }
.qc-log { flex:1; overflow-y:auto; padding:10px 12px; display:flex; flex-direction:column; gap:8px; font-size:14px; }
.qc-msg { padding:8px 10px; border-radius:10px; white-space:pre-wrap; word-break:break-word; max-width:92%; }
.qc-msg.me { align-self:flex-end; background:var(--accent-bg); }
.qc-msg.claude { align-self:flex-start; border:1px solid var(--border); }
.qc-msg.sys { align-self:center; color:var(--text-dim); font-size:12px; }
.qc-form { display:flex; gap:8px; padding:10px 12px; border-top:1px solid var(--border); }
.qc-form textarea { flex:1; resize:none; height:42px; border-radius:8px; border:1px solid var(--border); padding:8px;
  background:transparent; color:var(--text); font:inherit; }

.qc-sessions { padding:6px 12px; border-bottom:1px solid var(--border); }
.qc-sessions select { width:100%; background-color:var(--qc-base); color:var(--text); border:1px solid var(--border); border-radius:8px; padding:5px 8px; }
.qc-sessions select option { background:var(--qc-base); color:var(--text); }

.qc-edit { border:1px solid var(--border-hi, var(--border)); background:var(--qc-base); color:var(--text); opacity:.75; border-radius:8px; padding:4px 10px; font:inherit; font-size:12px; font-weight:600; cursor:pointer; }
.qc-edit.on { background:var(--qc-fill); color:var(--qc-on); opacity:1; }
.qc-edit[hidden] { display:none; }

/* Code | Chat switch */
.qc-seg { display:inline-flex; background:var(--qc-base); border:1px solid var(--border-hi, var(--border)); border-radius:8px; overflow:hidden; }
.qc-seg button { border:0; background:transparent; color:var(--text); padding:4px 10px; font:inherit; font-size:12px; font-weight:600; cursor:pointer; }
.qc-seg button.on { background:var(--qc-fill); color:var(--qc-on); }
.qc-seg button:not(.on) { opacity:.75; }
.qc-seg button:not(.on):hover { background:var(--accent-bg); opacity:1; }

/* Claude page: solid, slightly translucent cards */
.cp { display:grid; grid-template-columns: minmax(0,1fr) 300px; gap:14px; align-items:start; }
.cp-chat { display:flex; flex-direction:column; height:clamp(360px, calc(100vh - 190px), 680px); border:1px solid var(--border); border-radius:12px;
  background:color-mix(in srgb, var(--qc-base) 88%, transparent); backdrop-filter:blur(10px); overflow:hidden; }
.cp-chat .qc-log { min-height:0; }
.cp-side { display:flex; flex-direction:column; gap:10px; }
.cp-card { border:1px solid var(--border); border-radius:12px; padding:10px 12px; font-size:13px;
  background:color-mix(in srgb, var(--qc-base) 88%, transparent); backdrop-filter:blur(10px); }
.cp-card h4 { margin:0 0 6px; font-size:12px; letter-spacing:.06em; text-transform:uppercase; color:var(--text-dim); }
.cp-row { display:flex; gap:8px; justify-content:space-between; align-items:center; padding:3px 0; }
.cp-row span:first-child { color:var(--text-dim); }
.cp-muted { color:var(--text-dim); font-size:12px; }
.cp-bar { height:6px; border-radius:3px; background:var(--border); overflow:hidden; margin-top:4px; }
.cp-bar i { display:block; height:100%; background:var(--accent); }
.cp-card details summary { cursor:pointer; }
.cp-card pre { white-space:pre-wrap; word-break:break-word; max-height:260px; overflow:auto; font-size:12px; margin:6px 0 0; }
.cp-mem { list-style:none; margin:0; padding:0; display:grid; gap:6px; }
.cp-mem small { color:var(--text-dim); display:block; }
@media (max-width: 900px) { .cp { grid-template-columns: 1fr; } }
`;

export function injectClaudeStyles() {
  if (document.getElementById('claude-ui-style')) return;
  const s = document.createElement('style');
  s.id = 'claude-ui-style';
  s.textContent = CSS;
  document.head.appendChild(s);
}

export function el(tag, cls, text) {
  const n = document.createElement(tag);
  if (cls) n.className = cls;
  if (text !== undefined && text !== null) n.textContent = String(text);
  return n;
}

/** The Code | Chat switch. onPick('code'|'chat') is called on a click; set(backend) shows the current one. */
export function backendToggle(onPick) {
  const wrap = el('div', 'qc-seg');
  wrap.setAttribute('role', 'group');
  wrap.setAttribute('aria-label', 'Claude backend');
  const btns = {};
  for (const [id, label, tip] of [
    ['code', 'Code', 'Claude Code: can read files in the project folder'],
    ['chat', 'Chat', 'Claude chat: plain conversation, no tools'],
  ]) {
    const b = el('button', '', label);
    b.type = 'button';
    b.title = `${tip} (uses your Claude plan)`;
    b.onclick = () => onPick(id);
    btns[id] = b;
    wrap.appendChild(b);
  }
  const set = (backend) => {
    const cur = backend === 'chat' ? 'chat' : 'code';
    for (const [id, b] of Object.entries(btns)) {
      b.classList.toggle('on', id === cur);
      b.setAttribute('aria-pressed', String(id === cur));
    }
  };
  set('code');
  return { el: wrap, set };
}

/** The session picker: a <select> of your Lumi sessions. onPick(id) when you choose one. */
export function sessionPicker(onPick) {
  const wrap = el('div', 'qc-sessions');
  const sel = el('select');
  sel.title = 'Your Claude sessions. Each one is a named Claude Code session ("Lumi: ...") you can also resume with claude --resume.';
  sel.setAttribute('aria-label', 'Claude session');
  sel.onchange = () => onPick(sel.value);
  wrap.appendChild(sel);
  const set = (sessions, active) => {
    sel.innerHTML = '';
    const rows = sessions || [];
    if (!rows.length) {
      const o = el('option', '', 'No sessions yet');
      o.value = '';
      sel.appendChild(o);
    }
    for (const s of rows) {
      const o = el('option', '', `${s.title} · ${s.backend}${s.turns ? ` · ${s.turns}` : ''}`);
      o.value = s.id;
      sel.appendChild(o);
    }
    if (active) sel.value = active;
  };
  return { el: wrap, set };
}

/** Replace a chat log with the saved back-and-forth of a session. */
export function showHistory(log, items) {
  log.innerHTML = '';
  for (const m of items || []) log.appendChild(el('div', `qc-msg ${m.role === 'me' ? 'me' : 'claude'}`, m.text));
  log.scrollTop = log.scrollHeight;
}

/** The Edit switch: lets Claude Code create and change files (only meaningful in Code mode). */
export function editToggle(onPick) {
  const b = el('button', 'qc-edit', '✎ Edit');
  b.type = 'button';
  let on = true;
  b.onclick = () => onPick(!on);
  const set = (edit, backend) => {
    on = edit !== false;
    b.classList.toggle('on', on);
    b.setAttribute('aria-pressed', String(on));
    b.hidden = backend === 'chat';
    b.title = on ? 'Edits on: Claude can create and change files here (not secrets or protected files). Click for read-only.'
                 : 'Edits off: read-only. Click to let Claude change files.';
  };
  set(true, 'code');
  return { el: b, set };
}
