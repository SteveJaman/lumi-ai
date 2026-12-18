/* The Codex page (nav "Codex"): chat with OpenAI Codex on your ChatGPT plan, beside your plan's
 * usage, the environment and your Codex threads on this PC.
 *
 * Backend: modules/codex_chat.py. /api/codex_chat sends a message or a slash command,
 * /api/codex_chat/environment gives the folder, models, sign-in and plan limits,
 * /api/codex_chat/threads lists the Codex app's threads (read only; one from Lumi's folder can
 * continue here). Codex is read-only here. Everything from files is written with textContent.
 */

import { injectClaudeStyles, el, showHistory, msgNode } from './claude_ui.js';

const CSS = `
.cx-banner { margin:0 0 10px; padding:9px 12px; border-radius:10px; border:1px solid var(--border-hi, var(--border)); font-size:13px; }
.cx-banner.warn { border-color:var(--warn, #d9a441); }
.cx-limit { margin-top:8px; }
.cx-limit .cp-row span:last-child { font-variant-numeric:tabular-nums; }
.cx-limit .cp-bar i.hot { background:var(--warn, #d9a441); }
.cx-limit .cp-bar i.full { background:var(--danger, #e5534b); }
`;

function injectStyles() {
  injectClaudeStyles();
  if (document.getElementById('codex-ui-style')) return;
  const s = document.createElement('style');
  s.id = 'codex-ui-style';
  s.textContent = CSS;
  document.head.appendChild(s);
}

const EFFORTS = ['default', 'low', 'medium', 'high', 'xhigh'];

function option(value, label) {
  const o = el('option', '', label);
  o.value = value;
  return o;
}

export async function renderCodexPage(main, { api }) {
  injectStyles();
  main.innerHTML = '';

  const page = el('div', 'page');
  const header = el('div', 'page-header');
  const titles = el('div');
  titles.append(el('div', 'page-title', 'Codex'),
    el('div', 'page-sub', 'Chat with Codex on your ChatGPT plan. It reads Lumi\u2019s folder and changes nothing.'));
  header.appendChild(titles);
  const body = el('div', 'page-scroll');
  const banner = el('div', 'cx-banner');
  banner.hidden = true;
  const layout = el('div', 'cp');
  body.append(banner, layout);
  page.append(header, body);
  main.appendChild(page);

  // ── chat column ──
  const chat = el('div', 'cp-chat');
  const bar = el('div', 'qc-head');
  const model = el('select');
  model.title = 'Model (/model). Default is the one the Codex app is set to.';
  model.setAttribute('aria-label', 'Codex model');
  const effort = el('select');
  effort.title = 'Reasoning effort (/effort). Higher thinks longer and uses more of your plan.';
  effort.setAttribute('aria-label', 'Reasoning effort');
  for (const e of EFFORTS) effort.appendChild(option(e, e === 'default' ? 'effort: default' : `effort: ${e}`));
  const fresh = el('button', 'btn btn-sm', 'New');
  const usage = el('button', 'btn btn-sm', 'Usage');
  bar.append(el('span', 'qc-title', 'Conversation'), model, effort, fresh, usage);

  const pickWrap = el('div', 'qc-sessions');
  const picker = el('select');
  picker.setAttribute('aria-label', 'Codex session');
  picker.title = 'Your Codex sessions from Lumi. Each is a real Codex thread (codex resume <id>).';
  pickWrap.appendChild(picker);

  const log = el('div', 'qc-log');
  const form = el('form', 'qc-form');
  const input = el('textarea');
  input.placeholder = 'Ask Codex\u2026 (/new, /sessions, /model, /effort, /usage)';
  input.setAttribute('aria-label', 'Message to Codex');
  const send = el('button', 'btn btn-primary', 'Send');
  send.type = 'submit';
  form.append(input, send);
  chat.append(bar, pickWrap, log, form);
  layout.appendChild(chat);

  const side = el('div', 'cp-side');
  layout.appendChild(side);

  let env = null, threads = [], threadsErr = '', viewing = null;
  const add = (who, text) => {
    log.appendChild(msgNode(who, text));
    log.scrollTop = log.scrollHeight;
  };
  const row = (a, b) => {
    const r = el('div', 'cp-row');
    r.append(el('span', '', a), el('span', '', b || '\u2014'));
    return r;
  };
  const ago = (t) => {
    const s = Math.max(0, Date.now() / 1000 - t);
    return s < 3600 ? `${Math.max(1, Math.round(s / 60))} min ago` : s < 86400 ? `${Math.round(s / 3600)} h ago`
      : new Date(t * 1000).toLocaleDateString([], { month: 'short', day: 'numeric' });
  };
  const resets = (t) => {
    if (!t) return '';
    const d = new Date(t * 1000);
    const sameDay = d.toDateString() === new Date().toDateString();
    return sameDay ? d.toLocaleTimeString([], { hour: 'numeric', minute: '2-digit' })
      : d.toLocaleString([], { weekday: 'short', hour: 'numeric', minute: '2-digit' });
  };

  function setModels(e) {
    const cur = e.pinned || 'default';
    model.innerHTML = '';
    model.appendChild(option('default', `model: default${e.default_model ? ` (${e.default_model})` : ''}`));
    for (const m of e.models || []) {
      const o = option(m.slug, m.name);
      o.title = m.description || '';
      model.appendChild(o);
    }
    if (![...model.options].some((o) => o.value === cur)) model.appendChild(option(cur, cur));
    model.value = cur;
  }

  function setSessions(sessions, active) {
    picker.innerHTML = '';
    const rows = sessions || [];
    if (!rows.length) picker.appendChild(option('', 'No sessions yet'));
    for (const s of rows) picker.appendChild(option(s.id, `${s.title}${s.turns ? ` \u00b7 ${s.turns}` : ''}`));
    if (active) picker.value = active;
  }

  function showBanner(e) {
    let text = '', warn = true;
    if (e.cli === false) text = 'Codex isn\u2019t installed on this PC. Install the Codex app (or the codex CLI) and sign in with ChatGPT.';
    else if (e.auth === 'apikey') text = 'Codex is signed in with an API key. Lumi only uses your ChatGPT plan: sign in with ChatGPT in the Codex app.';
    else if (!e.auth) text = 'Codex isn\u2019t signed in. Open the Codex app and sign in with ChatGPT.';
    else if (e.limits && e.limits.reached) text = 'Your plan\u2019s Codex limit is reached for now. It resets at the time shown under Plan usage.';
    else warn = false;
    banner.hidden = !text;
    banner.className = `cx-banner${warn ? ' warn' : ''}`;
    banner.textContent = text;
  }

  // ── side cards ──
  function limitRow(label, w) {
    const box = el('div', 'cx-limit');
    const pct = Math.max(0, Math.min(100, Number(w.used_percent || 0)));
    box.appendChild(row(label, `${Math.round(pct)}% used`));
    const track = el('div', 'cp-bar');
    const fill = el('i', pct >= 100 ? 'full' : pct >= 80 ? 'hot' : '');
    fill.style.width = `${pct}%`;
    track.appendChild(fill);
    box.appendChild(track);
    if (w.resets_at) box.appendChild(el('div', 'cp-muted', `Resets ${resets(w.resets_at)}`));
    return box;
  }

  function drawPlan(e) {
    const card = el('div', 'cp-card');
    card.appendChild(el('h4', '', 'Plan usage'));
    const lim = e.limits;
    if (!lim) {
      card.appendChild(el('div', 'cp-muted', 'Shows after your first Codex message (read from Codex\u2019s own logs).'));
      return card;
    }
    if (lim.plan) card.appendChild(row('Plan', `ChatGPT ${lim.plan[0].toUpperCase()}${lim.plan.slice(1)}`));
    if (lim.primary) card.appendChild(limitRow(lim.primary.window_minutes === 300 ? '5-hour window' : 'Short window', lim.primary));
    if (lim.secondary) card.appendChild(limitRow(lim.secondary.window_minutes === 10080 ? 'Weekly' : 'Long window', lim.secondary));
    if (lim.as_of) card.appendChild(el('div', 'cp-muted', `As of ${ago(lim.as_of)}, including the Codex app.`));
    return card;
  }

  async function loadThreads() {
    try { threads = (await api('/api/codex_chat/threads')).threads || []; threadsErr = ''; }
    catch (err) { threadsErr = /not found/i.test(err.message) ? 'Restart Lumi to load Codex threads.' : `Couldn\u2019t list them: ${err.message}`; }
    drawSide();
  }

  async function openThread(t) {
    viewing = t;
    log.innerHTML = '';
    add('sys', `Codex \u00b7 ${t.title}\n${t.folder}`);
    try {
      const r = await api(`/api/codex_chat/threads/history?thread=${encodeURIComponent(t.thread)}`);
      for (const m of r.history || []) add(m.role === 'me' ? 'me' : 'claude', m.text);
      if (!(r.history || []).length) add('sys', 'No messages to show.');
    } catch (err) { add('sys', `Couldn\u2019t open it: ${err.message}`); }
    const vb = el('div', 'qc-msg sys cp-viewbar');
    if (t.here) {
      vb.appendChild(document.createTextNode('This thread is from Lumi\u2019s folder. '));
      const go = el('button', 'btn btn-sm btn-primary', 'Continue here');
      go.onclick = async () => {
        try {
          const r = await api('/api/codex_chat/threads/continue', { method: 'POST', csrf: true, body: { thread: t.thread, title: t.title } });
          viewing = null;
          showHistory(log, r.history || []);
          add('sys', r.text);
          refresh();
        } catch (err) { add('sys', `Couldn\u2019t continue it: ${err.message}`); }
      };
      vb.appendChild(go);
    } else {
      vb.appendChild(document.createTextNode('Read only here. Continue it in the Codex app, or in a terminal in that folder: '));
      vb.appendChild(el('code', 'act-code', `codex resume ${t.thread}`));
    }
    const back = el('button', 'btn btn-sm', 'Back to my chat');
    back.onclick = () => { viewing = null; say('/history'); };
    vb.appendChild(back);
    log.appendChild(vb);
    log.scrollTop = log.scrollHeight;
    drawSide();
  }

  function drawThreads() {
    const card = el('div', 'cp-card');
    const head = el('div', 'cp-dhead');
    head.appendChild(el('h4', '', 'Codex threads'));
    const re = el('button', 'btn btn-sm btn-ghost', '\u21bb');
    re.title = 'Refresh';
    re.setAttribute('aria-label', 'Refresh Codex threads');
    re.onclick = loadThreads;
    head.appendChild(re);
    card.appendChild(head);
    card.appendChild(el('div', 'cp-muted', 'Your threads on this PC, from the Codex app, terminals and Lumi.'));
    const list = el('ul', 'cp-dlist');
    for (const t of threads.slice(0, 12)) {
      const li = el('li');
      const b = el('button', `cp-dsess${viewing && viewing.thread === t.thread ? ' on' : ''}`);
      b.type = 'button';
      b.appendChild(el('span', 'cp-dtitle', t.title));
      b.appendChild(el('span', 'cp-dmeta', `${t.folder_name} \u00b7 ${ago(t.updated)}${t.app ? ' \u00b7 Codex app' : ''}${t.here ? ' \u00b7 this folder' : ''}`));
      b.onclick = () => openThread(t);
      li.appendChild(b);
      list.appendChild(li);
    }
    if (!threads.length) list.appendChild(el('li', 'cp-muted', threadsErr || 'No Codex threads found in ~/.codex/sessions.'));
    card.appendChild(list);
    return card;
  }

  function drawSide() {
    side.innerHTML = '';
    const e = env || {};
    side.appendChild(drawPlan(e));
    side.appendChild(drawThreads());

    const where = el('div', 'cp-card');
    where.appendChild(el('h4', '', 'Environment'));
    where.append(row('Computer', e.computer), row('Folder', e.folder_name), row('Branch', e.branch),
      row('Sign-in', e.auth === 'chatgpt' ? 'ChatGPT plan' : e.auth === 'apikey' ? 'API key (not used)' : 'not signed in'),
      row('Access', 'read only'));
    side.appendChild(where);

    const ctx = el('div', 'cp-card');
    ctx.appendChild(el('h4', '', 'Context'));
    const pct = Number(e.context_pct || 0);
    ctx.appendChild(row('Used', `${pct}%`));
    const track = el('div', 'cp-bar');
    const fill = el('i');
    fill.style.width = `${pct}%`;
    track.appendChild(fill);
    ctx.appendChild(track);
    const u = e.usage || {};
    const total = (u.input_tokens || 0) + (u.output_tokens || 0);
    ctx.appendChild(el('div', 'cp-muted', u.turns
      ? `${u.turns} message(s), ${total.toLocaleString()} tokens on your plan`
      : 'No messages yet in this conversation.'));
    side.appendChild(ctx);

    const ins = el('div', 'cp-card');
    ins.appendChild(el('h4', '', 'Instructions'));
    const det = el('details');
    det.appendChild(el('summary', '', e.instructions_file ? `${e.instructions_file} (project rules)` : 'No AGENTS.md found'));
    det.appendChild(el('pre', '', e.instructions || 'This folder has no AGENTS.md or CLAUDE.md.'));
    ins.appendChild(det);
    side.appendChild(ins);
  }

  async function refresh() {
    try {
      env = await api('/api/codex_chat/environment');
      setModels(env);
      effort.value = EFFORTS.includes(env.effort) ? env.effort : 'default';
      setSessions(env.sessions, env.active);
      showBanner(env);
      drawSide();
    } catch (err) {
      add('sys', `Couldn\u2019t load Codex: ${err.message}`);
    }
  }

  let busy = false;
  async function say(text) {
    if (!text || busy) return;
    busy = true;
    send.disabled = true;
    if (viewing) { viewing = null; log.innerHTML = ''; }
    if (!text.startsWith('/')) add('me', text);
    const wait = el('div', 'qc-msg sys', text.startsWith('/') ? '\u2026' : 'Codex is working\u2026');
    log.appendChild(wait);
    try {
      const r = await api('/api/codex_chat', { method: 'POST', csrf: true, body: { text } });
      wait.remove();
      if (Array.isArray(r.history)) showHistory(log, r.history);
      if (r.ok && r.text) add(r.command ? 'sys' : 'claude', r.text + (r.command || !r.tokens ? '' : `\n\u2014 ${r.model}, ${r.tokens.toLocaleString()} tokens`));
      else if (!r.ok) add('sys', r.error);
    } catch (err) {
      wait.remove();
      add('sys', `Error: ${err.message}`);
    }
    busy = false;
    send.disabled = false;
    refresh();
  }

  form.onsubmit = (e) => {
    e.preventDefault();
    const t = input.value.trim();
    input.value = '';
    say(t);
  };
  input.onkeydown = (e) => {
    if (e.key === 'Enter' && !e.shiftKey) { e.preventDefault(); form.requestSubmit(); }
  };
  model.onchange = () => say(`/model ${model.value}`);
  effort.onchange = () => say(`/effort ${effort.value}`);
  picker.onchange = () => { if (picker.value) say(`/switch ${picker.value}`); };
  fresh.onclick = () => { log.innerHTML = ''; say('/new'); };
  usage.onclick = () => say('/usage');

  drawSide();
  await refresh();
  say('/history');
  loadThreads();
}
