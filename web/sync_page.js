/* Claude and Codex conversations, live: one page for both (the Claude and Codex tabs of web/coding_page.js).
 *
 * Backend: modules/desk_sync.py, this PC only. The list is GET /api/sync/list; an open conversation is one event
 * stream (/api/sync/stream): a snapshot, then ordered changes. A reconnect continues from the last one seen.
 * What you send gets its ID here, so a retry after a lost answer can't send it twice. Drafts, unsent text and
 * your reading place stay in this browser, per conversation. Everything from files is text, never HTML.
 */

import { el } from './claude_ui.js';
import { looksLikeMarkdown, renderMarkdown } from './md.js';

const APP = { claude: 'Claude', codex: 'ChatGPT' };
const NAME = { claude: 'Claude', codex: 'Codex' };
const CONN = { live: 'Live', watching: 'Watching', continue: 'Continue here', off: 'Reconnecting' };
const MARK = { queued: 'Goes next', sending: 'Sending…', unsure: 'Checking whether it arrived…', failed: 'Not sent', lost: 'Not sent' };
const COMMANDS = { claude: ['/model', '/edit', '/usage', '/cost'], codex: ['/model', '/effort', '/usage', '/limits'] };
const OPEN_KEY = 'lumi-sync-open';

const store = {
  get(k) { try { return localStorage.getItem(k) || ''; } catch (_) { return ''; } },
  set(k, v) { try { if (v) localStorage.setItem(k, v); else localStorage.removeItem(k); } catch (_) { /* storage off: this visit only */ } },
};
const json = (s, d) => { try { return JSON.parse(s) || d; } catch (_) { return d; } };

/** The next time the tab opens, it opens on this conversation ("codex:<id>"). */
export function openConversationAt(key) { store.set(OPEN_KEY + key.split(':')[0], key); }

/** Items as the page shows them: messages, and the steps between two messages folded into one block. */
export function blocks(items) {
  const out = [];
  for (const it of items) {
    const last = out[out.length - 1];
    if (it.kind !== 'tool') out.push({ key: it.id, kind: it.kind, items: [it] });
    else if (last && last.kind === 'tool') last.items.push(it);
    else out.push({ key: `steps:${it.id}`, kind: 'tool', items: [it] });
  }
  return out;
}

/** Text after a change: a piece already here, or one that doesn't fit, says so with null (ask for a snapshot). */
export function addDelta(text, at, piece) {
  if (at === text.length) return text + piece;
  return at < text.length && text.startsWith(piece, at) ? text : null;
}

export function stepsLabel(items) {
  const now = items.find((i) => i.state === 'running');
  if (now) return now.text;
  const bad = items.filter((i) => i.state === 'failed').length;
  return `${items.length} step${items.length === 1 ? '' : 's'}${bad ? `, ${bad} failed` : ''}`;
}

export function ago(ts) {
  const s = Math.max(0, Date.now() / 1000 - ts);
  return s < 60 ? 'Now' : s < 3600 ? `${Math.floor(s / 60)} min ago` : s < 86400 ? `${Math.floor(s / 3600)} h ago`
    : new Date(ts * 1000).toLocaleDateString([], { month: 'short', day: 'numeric' });
}
const span = (s) => (s < 60 ? `${Math.max(0, Math.floor(s))} s` : `${Math.floor(s / 60)} min ${Math.floor(s % 60)} s`);
const uuid = () => (crypto.randomUUID ? crypto.randomUUID() : '10000000-1000-4000-8000-100000000000'.replace(/[018]/g, (c) => (c ^ (crypto.getRandomValues(new Uint8Array(1))[0] & (15 >> (c / 4)))).toString(16)));

function btn(label, cls, onClick) {
  const b = el('button', `btn ${cls || ''}`, label);
  b.type = 'button';
  b.addEventListener('click', onClick);
  return b;
}

/** Mounts one provider's conversations. Rejects when the server has none (off, or an older Lumi): the caller shows
 *  the quick chat then. Returns the teardown. */
export async function mountSync(host, { api, provider, quick, openTab }) {
  const post = (path, body) => api(`/api/sync/${path}`, { method: 'POST', csrf: true, body });
  const loading = el('p', 'cp-muted', 'Finding your conversations…');
  host.append(loading);
  let list = await api(`/api/sync/list?provider=${provider}`);
  loading.remove();
  const stop = new AbortController(), { signal } = stop;
  const phone = matchMedia('(max-width: 900px)'), calm = matchMedia('(prefers-reduced-motion: reduce)');

  const root = el('div', 'sy');
  const side = el('div', 'sy-side'), view = el('section', 'sy-view');
  view.setAttribute('aria-label', 'Conversation');
  root.append(side, view);
  host.append(root);

  // the room between the top of this page and the bottom of the window (or the phone's keyboard)
  const vv = window.visualViewport;
  function fit() {
    const top = root.getBoundingClientRect().top;
    const h = (vv ? vv.height + vv.offsetTop : innerHeight) - Math.max(0, top) - (phone.matches ? 8 : 20);
    root.style.setProperty('--sy-h', `${Math.max(300, Math.round(h))}px`);
  }

  // ── the list ──
  const head = el('div', 'sy-tools'), search = el('input', 'sy-search'), pick = el('select', 'sy-pick'), rowsBox = el('div', 'sy-rows');
  search.type = 'search'; search.placeholder = 'Search conversations';
  search.setAttribute('aria-label', 'Search conversations');
  pick.setAttribute('aria-label', 'Project');
  head.append(btn('New conversation', 'btn-primary sy-new', () => openNew()), search, pick);
  const foot = el('div', 'sy-foot');
  foot.append(el('p', 'cp-muted', provider === 'codex'
    ? 'Codex conversations on this PC. ChatGPT’s ordinary chats stay on chatgpt.com.'
    : 'Claude Code sessions on this PC. Claude’s ordinary chats stay on claude.ai.'), btn('Quick chat', 'btn-sm', () => quick()));
  side.append(head, rowsBox, foot);

  let key = '', signed = '';
  function drawProjects() {
    const was = pick.value, seen = new Map();
    for (const r of list.rows) seen.set(r.folder, r.folder_name);
    pick.replaceChildren(new Option('All projects', ''), ...[...seen].map(([f, n]) => new Option(n, f)));
    pick.value = seen.has(was) ? was : '';
  }
  function drawRows() {
    const q = search.value.trim().toLowerCase();
    const rows = list.rows.filter((r) => (!pick.value || r.folder === pick.value) && (!q || `${r.title} ${r.folder_name}`.toLowerCase().includes(q)));
    const sign = JSON.stringify([rows.map((r) => [r.key, r.title, r.state, r.owner, r.pinned, ago(r.updated)]), key]);
    if (sign === signed) return;
    signed = sign;
    const at = rowsBox.contains(document.activeElement) ? document.activeElement.dataset.key : '';
    const made = rows.slice(0, 60).map((r) => {
      const b = el('button', 'sy-row');
      b.type = 'button';
      b.dataset.key = r.key;
      b.title = r.title;
      if (r.key === key) b.setAttribute('aria-current', 'true');
      const top = el('span', 'sy-row-top'), meta = el('span', 'sy-row-meta');
      top.append(el('span', 'sy-row-title', r.title), el('time', 'sy-time', ago(r.updated)));
      if (r.state !== 'idle') { const s = el('span', 'sy-state', r.state === 'waiting' ? 'Waiting for you' : 'Working'); s.dataset.state = r.state; meta.append(s); }
      meta.append(el('span', '', [r.pinned ? 'Pinned' : '', r.folder_name, r.owner === 'desktop' ? `open in ${APP[provider]}` : ''].filter(Boolean).join(', ')));
      b.append(top, meta);
      b.addEventListener('click', () => open(r.key));
      return b;
    });
    rowsBox.replaceChildren(...(made.length ? made : [el('p', 'cp-muted', list.rows.length ? 'Nothing matches.' : 'No conversations here yet. Start one above.')]));
    if (at) [...rowsBox.children].find((n) => n.dataset.key === at)?.focus({ preventScroll: true });
  }
  async function loadList() {
    try { list = await api(`/api/sync/list?provider=${provider}`); } catch (_) { return; }
    if (signal.aborted) return;
    drawProjects(); drawRows();
  }
  search.addEventListener('input', drawRows);
  pick.addEventListener('change', drawRows);

  // ── the open conversation ──
  const address = (k) => history.replaceState(history.state, '', `#/${k ? k.replace(':', '/') : 'code'}`);   // a reload comes back to it
  let shut = () => {};
  function clear() {
    shut();
    shut = () => {};
    view.replaceChildren();
  }
  function showList() {
    clear();
    key = '';
    address('');
    root.classList.remove('is-open');
    document.body.classList.remove('sy-reading');
    view.append(el('p', 'sy-empty', 'Pick a conversation, or start a new one.'));
    drawRows(); fit();
  }
  function show() {
    root.classList.add('is-open');
    document.body.classList.add('sy-reading');
    drawRows(); fit();
  }
  const back = () => { const was = key; showList(); [...rowsBox.children].find((n) => n.dataset.key === was)?.focus(); };
  const backButton = () => { const b = btn('‹', 'sy-back', back); b.setAttribute('aria-label', 'All conversations'); return b; };

  function openNew() {
    clear();
    key = '';
    address('');
    const bar = el('div', 'sy-head'), names = el('div', 'sy-names'), form = el('form', 'sy-start'), input = el('textarea', 'sy-input'), where = el('select', 'sy-pick'), note = el('p', 'cp-muted');
    names.append(el('h2', 'sy-title', `New ${NAME[provider]} conversation`));
    bar.append(backButton(), names);
    where.setAttribute('aria-label', 'Project');
    for (const f of [list.home, ...list.projects]) where.append(new Option(f.replace(/[\\/]+$/, '').split(/[\\/]/).pop(), f));
    input.rows = 5; input.maxLength = 8000; input.placeholder = `What should ${NAME[provider]} look at?`;
    input.setAttribute('aria-label', 'First message');
    input.value = store.get(`lumi-sync-draft:new:${provider}`);
    input.addEventListener('input', () => store.set(`lumi-sync-draft:new:${provider}`, input.value));
    note.textContent = provider === 'codex' ? 'It runs on your ChatGPT plan and can read the project, not change it.' : 'It runs on your Claude plan. It can edit files only in Lumi’s folder, and only when Edit is on.';
    note.setAttribute('role', 'status');
    const go = el('button', 'btn btn-primary', 'Start');
    go.type = 'submit';
    let cid = uuid();
    form.append(input, where, go, note);
    form.addEventListener('submit', async (e) => {
      e.preventDefault();
      const text = input.value.trim();
      if (!text || go.disabled) return;
      go.disabled = true; note.textContent = 'Starting…';
      try {
        const r = await post('new', { provider, text, cid, folder: where.value });
        store.set(`lumi-sync-draft:new:${provider}`, '');
        if (!signal.aborted && form.isConnected) open(r.key);
        loadList();
      } catch (err) { note.textContent = err.message; go.disabled = false; if (err.status) cid = uuid(); }   // no answer at all: the same ID, so it can't start twice
    });
    input.addEventListener('keydown', (e) => { if (e.key === 'Enter' && !e.shiftKey && !e.isComposing && !phone.matches) { e.preventDefault(); form.requestSubmit(); } });
    view.append(bar, form);
    show();
    input.focus();
  }

  function open(k) {
    clear();
    key = k;
    address(k);
    shut = conversation(k);
    show();
  }

  function conversation(k) {
    const items = new Map(), nodes = new Map();
    let meta = null, sends = {}, out = json(store.get(`lumi-sync-out:${k}`), {}), cursor = '', es = null, tries = 0, timer = 0, ended = false;
    let bottom = true, missed = 0, unread = '', first = true, last = Date.now() / 1000, up = false, busyTimer = 0;

    const bar = el('div', 'sy-head'), names = el('div', 'sy-names'), title = el('h2', 'sy-title', '…'), sub = el('p', 'sy-sub'), pill = el('span', 'sy-conn');
    const openIn = btn(`Open in ${APP[provider]}`, 'btn-sm', openDesktop), more = btn('Details', 'btn-sm', () => toggleInfo());
    names.append(title, sub);
    pill.setAttribute('role', 'status');
    more.setAttribute('aria-expanded', 'false');
    bar.append(backButton(), names, pill, openIn, more);
    const info = el('div', 'sy-info');
    info.hidden = true;
    const log = el('div', 'sy-log'), flow = el('div', 'sy-flow'), jump = btn('Jump to latest', 'btn-sm sy-jump', () => toEnd(true));
    log.tabIndex = 0;
    log.setAttribute('role', 'log');
    log.setAttribute('aria-live', 'off');                    // the words of an answer as they come would drown a screen reader
    log.setAttribute('aria-label', 'Messages');
    log.append(flow);
    jump.hidden = true;
    const say = el('p', 'sr-only');
    say.setAttribute('role', 'status');
    const wrap = el('div', 'sy-logwrap');
    wrap.append(log, jump);
    const work = el('div', 'sy-work'), gate = el('div', 'sy-gate'), form = el('form', 'sy-form'), input = el('textarea', 'sy-input'), acts = el('div', 'sy-acts'), hint = el('p', 'sy-hint');
    work.hidden = true;
    hint.setAttribute('role', 'status');
    input.rows = 1; input.maxLength = 8000;
    input.placeholder = `Message ${NAME[provider]}`;
    input.setAttribute('aria-label', `Message to ${NAME[provider]}`);
    const send = el('button', 'btn btn-primary', 'Send'), steer = btn('Steer now', '', () => submit('steer')), halt = btn('Stop', '', stopIt);
    send.type = 'submit';
    steer.title = 'Adds this to the answer being written';
    acts.append(halt, steer, send);
    form.append(input, acts);
    view.append(bar, info, wrap, work, gate, form, hint, say);

    // drafts and sizes
    const grow = () => { input.style.height = 'auto'; input.style.height = `${Math.min(input.scrollHeight + 2, 200)}px`; };
    const setDraft = (t) => { input.value = t; store.set(`lumi-sync-draft:${k}`, t); grow(); };
    input.value = store.get(`lumi-sync-draft:${k}`);
    input.addEventListener('input', () => { store.set(`lumi-sync-draft:${k}`, input.value); grow(); });
    input.addEventListener('keydown', (e) => {
      if (e.key === 'Enter' && !e.shiftKey && !e.isComposing && !phone.matches) { e.preventDefault(); form.requestSubmit(); }
    });
    form.addEventListener('submit', (e) => { e.preventDefault(); submit(meta && meta.state !== 'idle' ? 'next' : 'send'); });

    // reading place
    let anchor = null;
    const atEnd = () => log.scrollHeight - log.scrollTop - log.clientHeight < 60;
    let was = 0;
    function keep() {
      const up = log.scrollTop < was - 2;                    // only you scrolling up leaves the end, not a longer answer
      was = log.scrollTop;
      bottom = atEnd() || (bottom && !up);
      anchor = null;
      if (!bottom) {
        const y = log.getBoundingClientRect().top;
        for (const n of flow.children) { const r = n.getBoundingClientRect(); if (r.bottom > y + 4) { anchor = [n, r.top - y]; break; } }
      }
    }
    function hold() {
      if (bottom) log.scrollTop = log.scrollHeight;
      else if (anchor && anchor[0].isConnected) log.scrollTop += anchor[0].getBoundingClientRect().top - log.getBoundingClientRect().top - anchor[1];
    }
    function read() {
      if (!bottom || document.visibilityState !== 'visible' || !items.size) return;
      missed = 0;
      jump.hidden = true;
      store.set(`lumi-sync-read:${k}`, [...items.keys()].pop());
    }
    function toEnd(smooth) {
      bottom = true;
      log.scrollTo({ top: log.scrollHeight, behavior: smooth && !calm.matches ? 'smooth' : 'auto' });
      read();
    }
    let tall = 0;
    log.addEventListener('scroll', () => { if (tall !== log.clientHeight) { tall = log.clientHeight; hold(); return; } keep(); if (bottom) read(); else jump.hidden = false; drawJump(); }, { passive: true });
    const drawJump = () => { jump.hidden = bottom; jump.textContent = missed ? `Jump to latest (${missed} new)` : 'Jump to latest'; };
    const sized = new ResizeObserver(() => { tall = log.clientHeight; hold(); });                   // rotation, the keyboard, a longer draft
    sized.observe(log);

    // messages
    function fill(node, it) {
      const box = node.lastChild;
      box.replaceChildren();
      box.classList.toggle('chat-md', it.kind === 'agent' && looksLikeMarkdown(it.text));
      if (box.classList.contains('chat-md')) renderMarkdown(box, it.text); else box.textContent = it.text;
      if (it.state === 'streaming') node.dataset.live = ''; else delete node.dataset.live;
    }
    function message(cls, who, it) {
      const n = el('article', `sy-msg ${cls}`), h = el('span', 'sr-only', who);
      n.append(h, el('div', 'sy-text'));
      fill(n, it);
      return n;
    }
    function steps(b) {
      const n = el('details', 'sy-steps'), s = el('summary', '', ''), ol = el('ol');
      s.append(el('span', '', ''), el('span', 'sy-time', ''));
      n.append(s, ol);
      return n;
    }
    function drawSteps(n, b) {
      const now = b.items.find((i) => i.state === 'running');
      n.firstChild.firstChild.textContent = stepsLabel(b.items);
      n.firstChild.lastChild.textContent = '';
      if (now) n.dataset.since = now.at; else delete n.dataset.since;
      n.lastChild.replaceChildren(...b.items.map((i) => {
        const li = el('li', '', i.text);
        li.dataset.state = i.state;
        li.append(el('span', 'sy-time', i.state === 'running' ? 'now' : i.state === 'done' ? (i.secs ? `${i.secs} s` : 'done') : i.state));
        return li;
      }));
    }
    function draw() {
      const want = [], all = [...items.values()];
      for (const b of blocks(all)) {
        const sign = JSON.stringify(b.items);
        let have = nodes.get(b.key);
        if (!have) {
          const it = b.items[0];
          const n = b.kind === 'tool' ? steps(b) : b.kind === 'user' ? message('is-me', 'You', it) : b.kind === 'agent' ? message('is-agent', NAME[provider], it) : el('p', 'sy-note', it.text);
          have = { n, sign: '' };
          nodes.set(b.key, have);
        }
        if (have.sign !== sign) {
          have.sign = sign;
          if (b.kind === 'tool') drawSteps(have.n, b); else if (b.kind !== 'note') fill(have.n, b.items[0]);
        }
        want.push(have.n);
        if (unread && b.items.some((i) => i.id === unread) && all[all.length - 1].id !== unread) { line.textContent = 'New since you were here'; want.push(line); }
      }
      if (meta && meta.earlier) want.unshift(early);
      want.push(...waiting());
      if (!want.length) want.push(el('p', 'sy-note', 'No messages yet.'));
      let at = flow.firstChild;
      for (const n of want) { if (n === at) at = at.nextSibling; else flow.insertBefore(n, at); }
      while (at) { const next = at.nextSibling; at.remove(); at = next; }
      hold();
    }
    const line = el('p', 'sy-new-line'), early = el('p', 'sy-note', `Earlier messages are in ${APP[provider]}.`);

    // what you sent that isn't in the history yet
    const saveOut = () => store.set(`lumi-sync-out:${k}`, Object.keys(out).length ? JSON.stringify(out) : '');
    function drop(cid, toDraft) {
      const o = out[cid];
      delete out[cid]; nodes.delete(`out:${cid}`); saveOut();
      if (toDraft && o && !input.value.trim()) setDraft(o.text);
    }
    function waiting() {
      const list = [];
      for (const [cid, o] of Object.entries(out).sort((a, b) => a[1].at - b[1].at)) {
        const s = sends[cid] || { state: o.state || 'sending', note: o.note || '' };
        const sign = JSON.stringify([s.state, s.note, up]);
        let have = nodes.get(`out:${cid}`);
        if (!have || have.sign !== sign) {
          const n = message('is-me is-out', 'You', { kind: 'user', text: o.text }), f = el('div', 'sy-out');
          const note = s.note || MARK[s.state] || '';
          f.append(el('span', '', s.state === 'waiting' ? note : MARK[s.state] && s.note && s.state !== 'queued' ? `${MARK[s.state]}. ${s.note}` : note));
          if (s.state === 'waiting' || s.state === 'queued') f.append(btn('Take back', 'btn-sm', () => takeBack(cid)));
          if (s.state === 'failed' || s.state === 'lost') f.append(btn('Try again', 'btn-sm', () => again(cid)), btn('Discard', 'btn-sm', () => { drop(cid); draw(); }));
          n.dataset.state = s.state;
          n.append(f);
          have = { n, sign };
          nodes.set(`out:${cid}`, have);
        }
        list.push(have.n);
      }
      return list;
    }
    async function deliver(cid) {
      const o = out[cid];
      delete o.state; delete o.note;
      draw();
      try {
        const r = await post('send', { key: k, text: o.text, cid, mode: o.mode });
        if (!sends[cid] && out[cid]) sends[cid] = { state: r.state, note: r.note };
        settle(cid);
      } catch (err) {
        if (!out[cid]) return;
        Object.assign(o, { state: 'failed', note: err.status ? err.message : 'Lumi didn’t answer.', same: !err.status });
        if (err.status) sends[cid] = { state: 'failed', note: err.message };
        saveOut();
      }
      draw();
    }
    function submit(mode) {
      const text = input.value.trim();
      if (!text || !meta) return;
      if (text.startsWith('/')) { command(text); return; }
      if (!meta.can.send) return;
      const cid = uuid();
      out[cid] = { text, mode, at: Date.now() };
      saveOut();
      setDraft('');
      bottom = true;
      deliver(cid);
    }
    function again(cid) {
      const o = out[cid];
      if (o.same) { deliver(cid); return; }                   // nobody knows if it arrived: the same ID can't arrive twice
      drop(cid);
      const n = uuid();
      out[n] = { text: o.text, mode: meta && meta.state !== 'idle' ? 'next' : 'send', at: Date.now() };
      saveOut();
      deliver(n);
    }
    async function takeBack(cid) {
      try { await post('unqueue', { key: k, cid }); } catch (err) { tell(err.message); }
    }
    function settle(cid) {
      const s = sends[cid];
      if (s && s.state === 'done') drop(cid);
      if (s && s.state === 'cancelled') drop(cid, true);
    }
    async function stopIt() {
      halt.disabled = true;
      try { await post('stop', { key: k }); } catch (err) { tell(err.message); }
      halt.disabled = false;
    }
    async function command(text) {
      const word = text.split(/\s/)[0].toLowerCase();
      if (word === '/new') { setDraft(''); openNew(); return; }
      if (!COMMANDS[provider].includes(word)) { tell(`Here you can use ${COMMANDS[provider].join(', ')} and /new. The rest are in Quick chat.`); return; }
      setDraft('');
      try { const r = await api(`/api/${provider}_chat`, { method: 'POST', csrf: true, body: { text } }); tell(r.text || r.error); if (!info.hidden) drawInfo(); } catch (err) { tell(err.message); }
    }
    let told = 0;
    function tell(text) { hint.textContent = text; clearTimeout(told); told = setTimeout(drawMeta, 9000); }

    // what this conversation allows now
    function drawMeta() {
      clearTimeout(told);
      const conn = up || !meta ? (meta ? meta.conn : 'off') : 'off';
      pill.textContent = CONN[conn] + (conn === 'off' && meta ? `, last update ${ago(last).toLowerCase()}` : '');
      pill.dataset.conn = conn;
      if (!meta) return;
      const c = meta.can, busy = meta.state !== 'idle';
      title.textContent = title.title = meta.title;
      sub.textContent = `${NAME[provider]}, ${meta.folder_name}`;
      sub.title = meta.folder;
      openIn.hidden = !c.open;
      work.hidden = !busy;
      work.dataset.state = meta.state;
      drawWork();
      const wasForm = !form.hidden;
      form.hidden = !c.send;
      gate.hidden = c.send;
      halt.hidden = !c.stop;
      steer.hidden = !c.steer;
      send.textContent = busy ? 'Send next' : 'Send';
      hint.textContent = c.send && meta.owner === 'desktop' ? `${APP[provider]} runs this one, with the permissions set there. Stop or steer it there.` : meta.note || '';
      hint.classList.toggle('is-bad', !!meta.note && !(c.send && meta.owner === 'desktop'));
      if (!c.send) drawGate();
      if (!wasForm && c.send) grow();
    }
    function drawWork() {
      if (!meta || meta.state === 'idle') return;
      const run = [...items.values()].reverse().find((i) => i.kind === 'tool' && i.state === 'running');
      const secs = meta.turn_started ? span(Date.now() / 1000 - meta.turn_started) : '';
      work.textContent = meta.state === 'waiting' ? `${NAME[provider]} is waiting for your answer. Answer it in ${APP[provider]}.` : [run ? run.text : 'Working', secs].filter(Boolean).join(', ');
      for (const n of flow.querySelectorAll('[data-since]')) n.firstChild.lastChild.textContent = span(Date.now() / 1000 - Number(n.dataset.since));
    }
    function drawGate() {
      const c = meta.can, box = [];
      if (!meta.project_ok) {
        box.push(el('p', '', `You’re only watching. Lumi writes in ${meta.folder_name} once you turn it on.`),
          btn(`Turn on ${meta.folder_name}`, 'btn-primary', (e) => act(e.target, 'project', { folder: meta.folder, on: true })));
      } else if (c.claim) {
        box.push(el('p', '', provider === 'codex' ? 'Your messages go into this same conversation. If ChatGPT has it open, they join its queue and run with the permissions set there. Otherwise Lumi runs them read only.'
          : 'Your messages go into this same conversation, and Lumi runs them. Close it in Claude first if it’s open there.'),
          btn('Continue here', 'btn-primary', (e) => act(e.target, 'claim', { key: k })));
      } else {
        box.push(el('p', '', `Claude has this session open, so Lumi only shows it. Answer it there, or close it there to continue here.`),
          el('p', 'cp-muted', 'On your phone: type /remote-control in that session on the desktop and open it in the Claude app. Its link gives access to the session, so keep it to yourself.'));
      }
      gate.replaceChildren(...box);
    }
    async function act(b, path, body) {
      b.disabled = true;
      try { await post(path, body); loadList(); setTimeout(() => { if (!form.hidden) input.focus(); }, 300); } catch (err) { tell(err.message); }
      b.disabled = false;
    }
    async function openDesktop() {
      openIn.disabled = true;
      try {
        const r = await post('open', { key: k });               // Lumi lets go of it first
        tell(r.text);
        if (provider === 'codex') location.assign(`codex://threads/${k.split(':')[1]}`);
      } catch (err) { tell(err.message); }
      openIn.disabled = false;
    }

    // details, on demand
    function toggleInfo() {
      info.hidden = !info.hidden;
      more.setAttribute('aria-expanded', String(!info.hidden));
      if (!info.hidden) drawInfo();
    }
    async function drawInfo() {
      const row = (a, b) => { const r = el('div', 'cp-row'); r.append(el('span', '', a), typeof b === 'string' ? el('span', '', b) : b); return r; };
      const u = (meta && meta.usage) || {}, desk = meta && meta.owner === 'desktop', box = [];
      box.push(row('Folder', meta ? meta.folder : ''));
      if (u.context) box.push(row('Context used', `${u.context.toLocaleString()} tokens${u.window ? ` of ${u.window.toLocaleString()}` : ''}`));
      if (u.model) box.push(row('Last model', u.model));
      const pin = btn(meta && meta.pinned ? 'Unpin' : 'Pin', 'btn-sm', async () => { await post('pin', { key: k, on: !meta.pinned }); meta.pinned = !meta.pinned; loadList(); drawInfo(); });
      const line = el('div', 'sy-info-acts');
      line.append(pin, btn('Changes', 'btn-sm', () => openTab('changes')));
      if (meta && meta.project_ok && meta.folder.toLowerCase() !== list.home.toLowerCase()) line.append(btn(`Turn off ${meta.folder_name}`, 'btn-sm', (e) => act(e.target, 'project', { folder: meta.folder, on: false })));
      info.replaceChildren(...box, line);
      let env;
      try { env = await api(`/api/${provider}_chat/environment`); } catch (_) { return; }
      if (!info.isConnected) return;
      const choose = (label, options, value, cmd) => {
        const s = el('select', 'sy-pick');
        s.setAttribute('aria-label', label);
        for (const [v, t] of options) s.append(new Option(t, v));
        s.value = value;
        s.addEventListener('change', () => command(`${cmd} ${s.value}`));
        return row(label, s);
      };
      const set = [];
      if (provider === 'codex') {
        set.push(choose('Model', [['default', 'Default'], ...(env.models || []).map((m) => [m.slug, m.name])], env.pinned || 'default', '/model'),
          choose('Effort', ['default', 'low', 'medium', 'high', 'xhigh'].map((e) => [e, e]), env.effort || 'default', '/effort'), row('Access', 'Read only'));
        const l = env.limits;
        if (l && l.primary) set.push(row('Plan, short window', `${Math.round(l.primary.used_percent || 0)}% used`));
        if (l && l.secondary) set.push(row('Plan, weekly', `${Math.round(l.secondary.used_percent || 0)}% used`));
      } else {
        set.push(choose('Model', ['auto', 'haiku', 'sonnet', 'opus'].map((m) => [m, m]), env.pinned || 'auto', '/model'),
          choose('Edit files', [['off', 'Off'], ['on', 'On, in Lumi’s folder']], env.edit ? 'on' : 'off', '/edit'));
      }
      if (desk) set.push(el('p', 'cp-muted', `These are for messages Lumi runs. ${APP[provider]} uses its own settings.`));
      info.replaceChildren(...box, ...set, line);
    }

    // the stream
    function event(id, d) {
      if (id) cursor = id;
      beat = Date.now();
      last = beat / 1000;
      if (d.t === 'snapshot') {
        const had = new Set(items.keys());
        items.clear();
        d.items.forEach((i) => items.set(i.id, i));
        meta = d.meta; sends = d.sends;
        for (const cid of Object.keys(out)) {
          const said = d.items.some((i) => i.cid === cid);
          if (said) drop(cid);
          else if (!sends[cid] && !out[cid].state && Date.now() - out[cid].at > 4000) Object.assign(out[cid], { state: 'failed', note: 'Lumi didn’t confirm it.', same: true });
          else settle(cid);
        }
        if (first) {
          const seen = store.get(`lumi-sync-read:${k}`);
          unread = seen && items.has(seen) && [...items.keys()].pop() !== seen ? seen : '';
        } else if (!bottom) missed += d.items.filter((i) => !had.has(i.id) && i.kind !== 'tool').length;
        draw(); drawMeta(); drawJump();
        if (first) {
          first = false;
          requestAnimationFrame(() => {
            if (unread && line.isConnected) { log.scrollTop += line.getBoundingClientRect().top - log.getBoundingClientRect().top - 40; keep(); drawJump(); if (bottom) read(); } else toEnd();
          });
        }
        return;
      }
      if (d.t === 'item') {
        const it = d.item, fresh = !items.has(it.id);
        items.set(it.id, it);
        if (it.cid && out[it.cid]) drop(it.cid);
        if (fresh && !bottom && it.kind !== 'tool') missed += 1;
        if (it.kind === 'agent' && it.state === 'done') say.textContent = `${NAME[provider]} answered.`;
        later();
      } else if (d.t === 'delta') {
        const it = items.get(d.id), text = it ? addDelta(it.text, d.at, d.text) : null;
        if (text === null) { cursor = ''; connect(); return; }
        it.text = text;
        later();
      } else if (d.t === 'send') {
        sends[d.cid] = { state: d.state, note: d.note };
        settle(d.cid);
        later();
      } else if (d.t === 'meta') {
        meta = d.meta;
        drawMeta();
        const r = list.rows.find((x) => x.key === k);
        if (r && (r.state !== meta.state || r.owner !== meta.owner)) { Object.assign(r, { state: meta.state, owner: meta.owner, updated: meta.updated }); drawRows(); }
      }
    }
    let due = 0, beat = 0;                                      // Lumi says something at least every 15 s
    const quiet = () => Date.now() - beat > 35000;
    function later() {                                          // many small pieces, one redraw
      if (due) return;
      due = setTimeout(() => { due = 0; if (ended) return; draw(); drawWork(); drawJump(); read(); }, 60);
    }
    function connect() {
      clearTimeout(timer);
      if (es) es.close();
      es = new EventSource(`/api/sync/stream?key=${encodeURIComponent(k)}${cursor ? `&cursor=${encodeURIComponent(cursor)}` : ''}`);
      beat = Date.now();
      es.onopen = () => { up = true; tries = 0; beat = Date.now(); drawMeta(); };
      es.addEventListener('beat', () => { beat = Date.now(); last = beat / 1000; });
      es.onmessage = (e) => { try { event(e.lastEventId, JSON.parse(e.data)); } catch (err) { console.warn('sync', err); } };
      es.onerror = () => {
        up = false;
        es.close();
        drawMeta();
        timer = setTimeout(async () => {
          try { await api('/api/sync/recent'); } catch (err) {  // why it's gone: signed out, or this conversation
            if (err.status === 401) { tell('Signed out of Lumi. Sign in again to go on; your draft is kept.'); return; }
          }
          if (!ended) connect();
        }, Math.min(15000, 800 * 2 ** tries++) * (0.8 + Math.random() * 0.4));
      };
    }
    const wake = () => { if (document.visibilityState === 'visible') { if (!up || quiet()) { up = false; tries = 0; connect(); } read(); } };
    document.addEventListener('visibilitychange', wake);
    window.addEventListener('online', wake);
    busyTimer = setInterval(() => {
      if (up && quiet()) { up = false; connect(); }              // the PC slept, or the network went without a word
      if (up) drawWork(); else drawMeta();
    }, 1000);
    connect();
    grow();
    return () => {
      ended = true;
      clearTimeout(timer); clearTimeout(due); clearTimeout(told); clearInterval(busyTimer);
      if (es) es.close();
      sized.disconnect();
      document.removeEventListener('visibilitychange', wake);
      window.removeEventListener('online', wake);
    };
  }

  // ── start ──
  const scroller = host.closest('.page-scroll');
  window.addEventListener('resize', fit, { signal });
  if (vv) { vv.addEventListener('resize', fit, { signal }); vv.addEventListener('scroll', fit, { signal }); }
  if (scroller) scroller.addEventListener('scroll', () => { if (!vv || vv.height > innerHeight * 0.8) return; fit(); }, { signal });
  const poll = setInterval(() => { if (document.visibilityState === 'visible') loadList(); }, 20000);
  drawProjects();
  const here = /^#\/(claude|codex)\/(.+)$/.exec(location.hash);
  const want = store.get(OPEN_KEY + provider) || (here && here[1] === provider ? `${provider}:${here[2]}` : '');
  store.set(OPEN_KEY + provider, '');
  if (want) open(want); else if (!phone.matches && list.rows.length) open(list.rows[0].key); else showList();
  requestAnimationFrame(fit);
  return () => { stop.abort(); clearInterval(poll); clear(); document.body.classList.remove('sy-reading'); };
}
