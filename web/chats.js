/* Chats, group chats and projects (modules/chats.py), and the agent team (modules/team.py).
 *
 * - The sidebar list: New chat, your projects with their chats, then the rest by day, each with a
 *   menu (rename, pin, move, delete).
 * - The bar over the open chat: its name, its project, who is in it, Agent team on/off.
 * - The team panel above the message box while a run is going: the plan and each agent's step.
 * - The Projects page: instructions, who is on the team, and the project's chats.
 *
 * Everything goes through GET/POST /api/chats. A phone gets the list and may open or start a chat;
 * the server says so by leaving out `roles`, and the controls that would be refused aren't drawn. */
import { createTeamThinking } from './team_thinking.js';
import * as seasonal from './seasonal_manager.js';

const el = (tag, cls, text) => {
  const n = document.createElement(tag);
  if (cls) n.className = cls;
  if (text != null) n.textContent = text;
  return n;
};
const svg = (d) => `<svg viewBox="0 0 24 24" aria-hidden="true" fill="none" stroke="currentColor" stroke-width="1.9" stroke-linecap="round" stroke-linejoin="round">${d}</svg>`;
const ICON = {
  plus: svg('<path d="M12 5v14M5 12h14"/>'),
  group: svg('<circle cx="9" cy="8" r="3.2"/><path d="M3 19c.6-3.3 2.9-5 6-5s5.4 1.7 6 5"/><path d="M16 5.2a3 3 0 0 1 0 5.6M17.8 14.4c1.8.7 2.9 2.3 3.2 4.6"/>'),
  folder: svg('<path d="M3.5 7a2 2 0 0 1 2-2h3.7l2 2.2h7.3a2 2 0 0 1 2 2V17a2 2 0 0 1-2 2h-13a2 2 0 0 1-2-2z"/>'),
  more: svg('<circle cx="5.5" cy="12" r=".9"/><circle cx="12" cy="12" r=".9"/><circle cx="18.5" cy="12" r=".9"/>'),
  team: svg('<circle cx="12" cy="5.5" r="2.3"/><circle cx="5.5" cy="18" r="2.3"/><circle cx="18.5" cy="18" r="2.3"/><path d="M12 7.8v4.2M12 12l-5 4M12 12l5 4"/>'),
  chats: svg('<path d="M4 6.5h16M4 12h16M4 17.5h10"/>'),
  back: svg('<path d="M14.5 6l-6 6 6 6"/>'),
};
const FACE = { lumi: '/web/art/face-lumi.webp', shadow: '/web/art/face-lux.webp' };
const iconBtn = (cls, icon, label) => {
  const b = el('button', cls);
  b.type = 'button';
  b.innerHTML = ICON[icon];
  b.setAttribute('aria-label', label);
  b.title = label;
  return b;
};
const button = (cls, text, onClick) => {
  const b = el('button', cls, text);
  b.type = 'button';
  if (onClick) b.addEventListener('click', onClick);
  return b;
};

const LIVE = ['queued', 'running', 'paused'];
const STEP_WORD = { waiting: 'Waiting', running: 'Working', done: 'Done', failed: 'Stopped' };
const PHASE = { queued: 'Waiting to start', planning: 'Planning the work', working: 'Working', answering: 'Writing the answer' };
const COLLAPSE_KEY = 'lumi-projects-closed';

function dayGroup(ts) {
  const now = new Date(); now.setHours(0, 0, 0, 0);
  const days = (now.getTime() / 1000 - ts) / 86400;
  return days <= 0 ? 'Today' : days <= 1 ? 'Yesterday' : days <= 7 ? 'This week' : 'Older';
}

/** deps: { api, openModal, navigate, view(), onOpened(), focusInput(), socket } */
export function createChats(deps) {
  const { api, openModal, navigate, onOpened, focusInput } = deps;
  let data = null;              // the last /api/chats answer
  let projectId = '';           // the project the Projects page shows
  let sideList = null;          // the sidebar's list
  let head = null, panel = null;
  let hidRun = 0;               // a finished run you closed the panel of
  const thinking = createTeamThinking({ api });
  const rowOpen = new Map();    // panel rows you opened or closed yourself: 'run:row' -> open
  let timer = 0;

  const active = () => (data ? data.chats.find((c) => c.active) : null) || null;
  const local = () => !!(data && data.roles);
  const project = (id) => (data ? data.projects.find((p) => p.id === id) : null) || null;

  async function load() {
    try { data = await api('/api/chats'); } catch (_) { return; }
    document.documentElement.toggleAttribute('data-this-pc', local());     // the team's thoughts stay on this PC
    draw();
  }
  function soon() { clearTimeout(timer); timer = setTimeout(load, 200); }

  async function act(body, { opens = false } = {}) {
    const res = await api('/api/chats', { method: 'POST', body, csrf: true });
    const moved = data && res.active !== data.active;
    data = res;
    draw();
    if (moved || opens) onOpened();
    return res;
  }
  // For clicks with no dialog open: what went wrong shows in the list or the chat's bar.
  let noteTimer = 0;
  async function tryAct(body, opts) {
    try { return await act(body, opts); } catch (e) {
      const text = (e && e.message) || 'That didn’t work. Try again.';
      document.querySelectorAll('.cx-note').forEach((n) => { n.textContent = text; n.hidden = false; });
      clearTimeout(noteTimer);
      noteTimer = setTimeout(() => document.querySelectorAll('.cx-note').forEach((n) => { n.hidden = true; }), 5000);
      return null;
    }
  }

  async function newChat(body = {}) {
    const res = await tryAct({ action: 'new', ...body }, { opens: true });
    if (!res) return;
    if (deps.view() !== 'chat') navigate('chat');
    focusInput();
  }
  async function openChat(id) {
    if (!data || data.active !== id) { if (!(await tryAct({ action: 'open', id }, { opens: true }))) return false; }
    if (deps.view() !== 'chat') navigate('chat');
    return true;
  }

  // ── menus ──
  let openMenu = null;
  function closeMenu() {
    if (!openMenu) return;
    openMenu.node.remove();
    openMenu.anchor.setAttribute('aria-expanded', 'false');
    document.removeEventListener('pointerdown', openMenu.away, true);
    openMenu = null;
  }
  function menu(anchor, items) {
    const again = openMenu && openMenu.anchor === anchor;
    closeMenu();
    if (again) return;
    const node = el('div', 'cx-menu');
    node.setAttribute('role', 'menu');
    for (const it of items.filter(Boolean)) {
      const b = button('cx-menu-item' + (it.danger ? ' is-danger' : ''), it.label, () => { closeMenu(); it.run(); });
      b.setAttribute('role', 'menuitem');
      node.appendChild(b);
    }
    document.body.appendChild(node);
    const r = anchor.getBoundingClientRect();
    node.style.left = `${Math.max(8, Math.min(r.left, innerWidth - node.offsetWidth - 8))}px`;
    node.style.top = `${r.bottom + 4 + node.offsetHeight > innerHeight ? Math.max(8, r.top - node.offsetHeight - 4) : r.bottom + 4}px`;
    const away = (e) => { if (!node.contains(e.target) && !anchor.contains(e.target)) closeMenu(); };
    node.addEventListener('keydown', (e) => {
      const all = [...node.children], i = all.indexOf(document.activeElement);
      if (e.key === 'Escape') { closeMenu(); anchor.focus(); }
      else if (e.key === 'ArrowDown') { e.preventDefault(); all[(i + 1) % all.length].focus(); }
      else if (e.key === 'ArrowUp') { e.preventDefault(); all[(i + all.length - 1) % all.length].focus(); }
    });
    document.addEventListener('pointerdown', away, true);
    anchor.setAttribute('aria-expanded', 'true');
    openMenu = { node, anchor, away };
    node.firstElementChild.focus({ preventScroll: true });
  }
  function moreButton(label, items) {
    const b = iconBtn('cx-more', 'more', label);
    b.setAttribute('aria-haspopup', 'menu');
    b.setAttribute('aria-expanded', 'false');
    b.addEventListener('click', (e) => { e.stopPropagation(); menu(b, items()); });
    return b;
  }

  // ── dialogs ──
  /* build(body) fills the form and returns submit(), which may throw a message for the form. */
  function dialog(title, go, build, { danger = false } = {}) {
    const m = openModal({ title });
    const form = el('form', 'cx-form');
    const submit = build(form, m);
    const err = el('p', 'cx-err');
    err.setAttribute('role', 'alert');
    err.hidden = true;
    const row = el('div', 'cx-form-foot');
    const ok = el('button', danger ? 'btn btn-danger' : 'btn btn-primary', go);
    ok.type = 'submit';
    row.append(button('btn btn-ghost', 'Cancel', () => m.close()), ok);
    form.append(err, row);
    form.addEventListener('submit', async (e) => {
      e.preventDefault();
      ok.disabled = true;
      try { await submit(); m.close(); } catch (x) {
        err.textContent = (x && x.message) || 'That didn’t work. Try again.';
        err.hidden = false;
        ok.disabled = false;
      }
    });
    m.card.appendChild(form);
    const first = form.querySelector('input:not([type="checkbox"]), textarea');
    if (first) { first.focus(); if (first.select) first.select(); }
  }
  function field(form, label, node, hint) {
    const w = el('label', 'cx-field');
    w.append(el('span', 'cx-field-label', label), node);
    if (hint) w.append(el('span', 'cx-hint', hint));
    form.appendChild(w);
    return node;
  }
  const input = (value = '', placeholder = '', max = 80) => {
    const i = el('input', 'cx-input');
    i.type = 'text'; i.value = value; i.placeholder = placeholder; i.maxLength = max;
    return i;
  };

  function rename(c) {
    dialog('Rename chat', 'Save name', (form) => {
      const i = field(form, 'Name', input(c.title));
      return () => act({ action: 'edit', id: c.id, title: i.value });
    });
  }
  function removeChat(c) {
    dialog('Delete this chat?', 'Delete chat', (form) => {
      form.append(el('p', 'cx-text', `“${c.title}” and all its messages will be deleted. This can’t be undone. What Lumi remembers from it stays in her memory.`));
      return () => act({ action: 'delete', id: c.id });
    }, { danger: true });
  }
  function moveChat(c) {
    dialog('Move to a project', 'Move chat', (form) => {
      const s = el('select', 'cx-input');
      s.append(new Option('No project', ''), ...data.projects.map((p) => new Option(p.name, p.id)));
      s.value = c.project_id || '';
      field(form, 'Project', s, 'The chat follows the project’s instructions from its next message on.');
      return () => act({ action: 'edit', id: c.id, project_id: s.value || null });
    });
  }
  function people(form, chosen) {
    const set = el('fieldset', 'cx-people');
    set.append(el('legend', 'cx-field-label', 'Who’s in it'));
    for (const p of data.people) {
      const l = el('label', 'cx-person');
      const box = el('input');
      box.type = 'checkbox'; box.value = p.id; box.checked = chosen.includes(p.id);
      l.append(box, face(p), el('span', '', p.name));
      set.appendChild(l);
    }
    form.append(set, el('p', 'cx-hint', 'Pick 2 to 5. Make your own on the Characters page. Name someone in a message and only they answer; say “everyone” for all of them.'));
    return () => [...set.querySelectorAll('input:checked')].map((b) => b.value);
  }
  function newGroup(project_id = null) {
    dialog('New group chat', 'Start group chat', (form) => {
      const picked = people(form, ['lumi', 'shadow']);
      const name = field(form, 'Name (optional)', input('', 'Named after the members'));
      return async () => {
        await act({ action: 'new', kind: 'group', members: picked(), title: name.value, project_id }, { opens: true });
        if (deps.view() !== 'chat') navigate('chat');
        focusInput();
      };
    });
  }
  function editMembers(c) {
    dialog('Group members', 'Save members', (form) => {
      const picked = people(form, c.members.map((m) => m.id));
      return () => act({ action: 'edit', id: c.id, members: picked() });
    });
  }
  function newProject() {
    dialog('New project', 'Create project', (form) => {
      const name = field(form, 'Name', input('', 'Thesis, trip to Japan, my game…'));
      const about = el('textarea', 'cx-input');
      about.rows = 4; about.maxLength = 6000;
      about.placeholder = 'What it’s for, what to keep in mind, how you like the answers';
      field(form, 'Instructions (optional)', about, 'Lumi and the agent team follow these in every chat of the project.');
      return async () => {
        const res = await act({ action: 'project_save', name: name.value, instructions: about.value });
        showProject(res.message);
      };
    });
  }
  function removeProject(p) {
    dialog('Delete this project?', 'Delete project', (form) => {
      form.append(el('p', 'cx-text', `“${p.name}”, its instructions and its team will be deleted. Its chats stay in your list.`));
      return async () => { await act({ action: 'project_delete', id: p.id }); if (projectId === p.id) showProject(''); };
    }, { danger: true });
  }

  function chatMenu(c) {
    return [
      { label: 'Rename', run: () => rename(c) },
      { label: c.pinned ? 'Unpin' : 'Pin to the top', run: () => tryAct({ action: 'edit', id: c.id, pinned: !c.pinned }) },
      c.kind === 'group' && { label: 'Change members', run: () => editMembers(c) },
      data.projects.length ? { label: 'Move to a project', run: () => moveChat(c) } : null,
      { label: 'Delete', danger: true, run: () => removeChat(c) },
    ];
  }

  // ── the list ──
  function face(p) {
    if (FACE[p.id]) { const i = el('img', 'cx-face'); i.src = FACE[p.id]; i.alt = ''; return i; }
    return el('span', 'cx-face is-letter', (p.name || '?').slice(0, 1).toUpperCase());
  }
  function chatRow(c) {
    const row = el('div', 'cx-row');
    const on = c.active && deps.view() === 'chat';
    row.classList.toggle('is-active', on);
    const b = button('cx-open', null, () => { closeMenu(); openChat(c.id); });
    if (on) b.setAttribute('aria-current', 'page');
    b.title = c.title;
    if (c.kind === 'group') { const i = el('span', 'cx-kind'); i.innerHTML = ICON.group; b.append(i); }
    b.append(el('span', 'cx-title', c.title));
    row.append(b);
    if (local()) row.append(moreButton(`Options for ${c.title}`, () => chatMenu(c)));
    return row;
  }
  function closedProjects() {
    try { return JSON.parse(localStorage.getItem(COLLAPSE_KEY) || '[]'); } catch (_) { return []; }
  }
  function projectRow(p) {
    const wrap = el('div', 'cx-project');
    const chats = data.chats.filter((c) => c.project_id === p.id);
    const row = el('div', 'cx-row');
    const on = deps.view() === 'projects' && projectId === p.id;
    row.classList.toggle('is-active', on);
    const shut = closedProjects().includes(p.id);
    const kids = el('div', 'cx-kids');
    kids.hidden = shut || !chats.length;
    const fold = button('cx-fold', null, () => {
      const was = closedProjects();
      const next = was.includes(p.id) ? was.filter((x) => x !== p.id) : [...was, p.id];
      try { localStorage.setItem(COLLAPSE_KEY, JSON.stringify(next)); } catch (_) { /* just for this view */ }
      draw();
    });
    fold.innerHTML = ICON.folder;
    fold.setAttribute('aria-expanded', String(!kids.hidden));
    fold.setAttribute('aria-label', `${kids.hidden ? 'Show' : 'Hide'} the chats in ${p.name}`);
    fold.disabled = !chats.length;
    const b = button('cx-open', null, () => { if (local()) showProject(p.id); else if (chats[0]) openChat(chats[0].id); });
    b.append(el('span', 'cx-title', p.name));
    if (on) b.setAttribute('aria-current', 'page');
    row.append(fold, b);
    if (local()) {
      const add = iconBtn('cx-more', 'plus', `New chat in ${p.name}`);
      add.addEventListener('click', () => newChat({ project_id: p.id }));
      row.append(add, moreButton(`Options for ${p.name}`, () => [
        { label: 'Open project', run: () => showProject(p.id) },
        { label: 'New group chat here', run: () => newGroup(p.id) },
        { label: 'Delete', danger: true, run: () => removeProject(p) },
      ]));
    }
    kids.append(...chats.map(chatRow));
    wrap.append(row, kids);
    return wrap;
  }
  function fillList(box) {
    if (!data) { box.replaceChildren(); return; }
    const top = box.scrollTop;
    const out = [];
    const section = (title, action) => {
      const h = el('div', 'cx-h');
      h.append(el('h3', '', title));
      if (action) h.append(action);
      return h;
    };
    if (local()) {
      const add = iconBtn('cx-more', 'plus', 'New project');
      add.addEventListener('click', newProject);
      out.push(section('Projects', add));
      if (!data.projects.length) out.push(button('cx-empty', 'Group chats by project, with instructions and an agent team', newProject));
    } else if (data.projects.length) out.push(section('Projects'));
    out.push(...data.projects.map(projectRow));
    const loose = data.chats.filter((c) => !c.project_id);
    const pinned = loose.filter((c) => c.pinned);
    if (pinned.length) out.push(section('Pinned'), ...pinned.map(chatRow));
    let last = '';
    for (const c of loose.filter((x) => !x.pinned)) {
      const g = dayGroup(c.updated);
      if (g !== last) { out.push(section(g)); last = g; }
      out.push(chatRow(c));
    }
    box.replaceChildren(...out);
    box.scrollTop = top;
  }
  function newRow() {
    const row = el('div', 'cx-new');
    const b = button('cx-new-chat', null, () => newChat());
    b.innerHTML = ICON.plus;
    b.append(el('span', '', 'New chat'));
    const g = iconBtn('cx-new-group', 'group', 'New group chat');
    g.addEventListener('click', () => newGroup());
    row.append(b, g);
    return row;
  }
  /* Search chats: the ones whose name, or project's name, has what you type. */
  function search() {
    const m = openModal({ title: 'Search chats' });
    const i = input('', 'Name of a chat or project');
    i.type = 'search';
    i.setAttribute('aria-label', 'Name of a chat or project');
    const box = el('div', 'cx-list is-sheet');
    const find = () => {
      const q = i.value.trim().toLowerCase();
      const hits = (data ? data.chats : []).filter((c) => `${c.title} ${(project(c.project_id) || {}).name || ''}`.toLowerCase().includes(q));
      box.replaceChildren(...(hits.length ? hits.map((c) => {
        const row = chatRow(c), p = project(c.project_id);
        if (p) row.querySelector('.cx-open').append(el('span', 'cx-hint', p.name));
        row.querySelectorAll('.cx-more').forEach((b) => b.remove());
        return row;
      }) : [el('p', 'cx-hint', 'No chat has that in its name.')]));
    };
    i.addEventListener('input', find);
    i.addEventListener('keydown', (e) => { if (e.key === 'Enter') { const b = box.querySelector('.cx-open'); if (b) b.click(); } });
    box.addEventListener('click', (e) => { if (e.target.closest('.cx-open')) m.close(); });
    m.card.append(i, box);
    find();
    i.focus();
  }
  function listSheet() {
    const m = openModal({ title: 'Chats' });
    const box = el('div', 'cx-list is-sheet');
    const row = newRow();
    row.lastChild.hidden = !local();
    row.firstChild.addEventListener('click', () => m.close());
    m.card.append(row, el('p', 'cx-note'), box);
    m.card.querySelector('.cx-note').hidden = true;
    fillList(box);
    box.addEventListener('click', (e) => { if (e.target.closest('.cx-open')) m.close(); });
  }

  function mountSidebar() {
    const nav = document.getElementById('nav');
    if (!nav || sideList) return;
    const top = newRow();
    nav.before(top);
    const wrap = el('section', 'cx-side');
    wrap.setAttribute('aria-label', 'Your chats');
    const note = el('p', 'cx-note');
    note.setAttribute('role', 'status');
    note.hidden = true;
    sideList = el('div', 'cx-list');
    wrap.append(note, sideList);
    nav.after(wrap);
    load();
  }

  // ── over the open chat ──
  function mountHead(node, panelNode) {
    head = node;
    panel = panelNode;
    drawHead();
    drawPanel();
    load();
  }
  function drawHead() {
    if (!head || !head.isConnected) return;
    const c = active();
    const slot = head.querySelector('.cx-head-tools') || el('div', 'cx-head-tools');   // the companion-panel button lives here
    const all = iconBtn('cx-head-all', 'chats', 'All chats');
    all.addEventListener('click', listSheet);
    const names = el('div', 'cx-head-names');
    if (c) {
      const p = project(c.project_id);
      if (p) {
        const b = button('cx-crumb', p.name, () => { if (local()) showProject(p.id); });
        b.disabled = !local();
        names.append(b, el('span', 'cx-sep', '/'));
      }
      const t = button('cx-head-title', c.title, () => rename(c));
      t.title = 'Rename this chat';
      t.disabled = !local();
      names.append(t);
    }
    const kids = [head.querySelector('.back-home'), all, names].filter(Boolean);     // back to Home is web/app.js's
    if (c && c.kind === 'group') {
      const who = button('cx-members', null, () => editMembers(c));
      who.append(...c.members.map((m) => seasonal.face(face(m), m.id)), el('span', '', String(c.members.length)));
      who.title = c.members.map((m) => m.name).join(', ');
      who.setAttribute('aria-label', `Members: ${who.title}. Change`);
      who.disabled = !local();
      kids.push(who);
    }
    const note = el('p', 'cx-note');
    note.setAttribute('role', 'status');
    note.hidden = true;
    kids.push(note, slot);
    if (c && local()) {
      const team = button('cx-team', null, () => tryAct({ action: 'edit', id: c.id, team: !c.team }));
      team.innerHTML = ICON.team;
      team.append(el('span', '', 'Agent team'));
      team.setAttribute('aria-pressed', String(c.team));
      team.title = c.team ? 'On: an orchestrator plans what you ask and its agents do the parts'
        : 'Off: turn on to hand what you ask to a team of agents';
      kids.push(team, moreButton('Chat options', () => chatMenu(c)));
    }
    head.replaceChildren(...kids);
    window.dispatchEvent(new CustomEvent('lumi:chat', { detail: { chat: c } }));
  }
  function drawPanel() {
    if (!panel || !panel.isConnected) return;
    const run = data && data.run;
    const live = run && LIVE.includes(run.status);
    // A finished run is its answer in the chat, with the agents' thoughts folded above it (thinkingFor).
    panel.hidden = !run || run.status === 'done' || (!live && (run.id === hidRun || !(active() || {}).team));
    if (panel.hidden) { panel.replaceChildren(); return; }
    const h = el('div', 'cx-run-head');
    const done = run.steps.filter((s) => s.status === 'done').length;
    const word = run.status === 'paused' ? 'Paused' : live ? (run.waiting ? `Waiting: ${run.waiting}` : PHASE[run.phase] || 'Working')
      : run.status === 'cancelled' ? 'Cancelled' : 'Stopped';
    const t = el('div', 'cx-run-title', word);
    t.setAttribute('role', 'status');
    h.append(t);
    if (run.steps.length) h.append(el('span', 'cx-run-count', `${done} of ${run.steps.length} steps`));
    const ctl = el('div', 'cx-run-ctl');
    const duet = (action) => async () => {
      try { await api('/api/duet/action', { method: 'POST', body: { action, id: run.id }, csrf: true }); } catch (_) { /* the reload shows it */ }
      load();
    };
    if (live) ctl.append(button('btn btn-ghost btn-sm', run.status === 'paused' ? 'Resume' : 'Pause', duet(run.status === 'paused' ? 'resume' : 'pause')),
      button('btn btn-ghost btn-sm', 'Cancel run', duet('cancel')));
    else ctl.append(button('btn btn-ghost btn-sm', 'Close', () => { hidRun = run.id; drawPanel(); }));
    h.append(ctl);
    const list = el('ol', 'cx-steps');
    // Lumi plans and answers; the steps in between are her agents'. The row at work shows its thoughts.
    const has = new Set(run.thought || []);
    const at = (phase) => (live && run.phase === phase ? 'running' : 'done');
    const rows = run.steps.map((s) => ({ ...s, key: String(s.id) }));
    if (has.has('plan') || (live && run.phase === 'planning')) rows.unshift({ key: 'plan', name: 'Lumi', task: 'Plans the work', status: at('planning') });
    if (has.has('answer') || (live && run.phase === 'answering')) rows.push({ key: 'answer', name: 'Lumi', task: 'Writes the answer', status: at('answering') });
    for (const s of rows) {
      const li = el('li', 'cx-step');
      li.dataset.status = s.status;
      const line = el('div', 'cx-step-line');
      line.append(el('span', 'cx-dot'), el('b', '', s.name), el('span', 'cx-step-task', s.task),
        el('span', 'cx-step-state', s.seconds ? `${STEP_WORD[s.status]}, ${Math.round(s.seconds)} s` : STEP_WORD[s.status] || ''));
      const thinks = has.has(s.key) || (live && s.status === 'running');
      if (s.result || thinks) {
        const d = el('details'), key = `${run.id}:${s.key}`;
        d.open = rowOpen.has(key) ? rowOpen.get(key) : live && s.status === 'running';
        const sum = el('summary'); sum.append(line);
        sum.addEventListener('click', () => rowOpen.set(key, !d.open));
        d.append(sum);
        if (thinks) d.append(thinking.box(run.id, s.key));
        if (s.result) d.append(el('p', 'cx-step-result', s.result));
        d.addEventListener('toggle', () => thinking.settle());
        li.append(d);
      } else li.append(line);
      list.append(li);
    }
    const top = (panel.querySelector('.cx-steps') || {}).scrollTop || 0;
    panel.replaceChildren(h, list);
    list.scrollTop = top;
    thinking.settle();
  }

  // ── Projects page ──
  function showProject(id) {
    projectId = id || '';
    if (deps.view() === 'projects') { pageKey = ''; drawPage(); draw(); } else navigate('projects');
  }
  let page = null, pageKey = '';
  function renderProjects(main) {
    main.innerHTML = '';
    page = el('div', 'page cx-page');
    main.appendChild(page);
    pageKey = '';
    drawPage();
    load();
  }
  function drawPage() {
    if (!page || !page.isConnected || !data) return;
    const p = project(projectId);
    // Redrawn only when it is another page or its chats changed: never under your typing.
    const key = p ? p.id : 'all:' + JSON.stringify(data.projects.map((x) => [x.id, x.name, x.updated]));
    const chatsBox = page.querySelector('.cx-page-chats');
    if (key === pageKey) { if (p && chatsBox) fillProjectChats(chatsBox, p); return; }
    pageKey = key;
    page.replaceChildren();
    queueMicrotask(() => page.dispatchEvent(new Event('page-header', { bubbles: true })));      // its art and the strip under it (app.js)
    const h = el('div', 'page-header');
    const names = el('div');
    const body = el('div', 'page-scroll cx-page-body');
    if (!p) {
      names.append(el('h1', 'page-title', 'Projects'), el('div', 'page-subtitle', 'Chats that belong together, with their own instructions and agent team.'));
      h.append(names, button('btn btn-primary', 'New project', newProject));
      if (!data.projects.length) body.append(el('p', 'cx-text', 'No projects yet. Make one for anything you come back to: a class, a trip, a game you’re building.'));
      const grid = el('div', 'cx-grid');
      for (const x of data.projects) {
        const n = data.chats.filter((c) => c.project_id === x.id).length;
        const b = button('cx-tile', null, () => showProject(x.id));
        const i = el('span', 'cx-kind'); i.innerHTML = ICON.folder;
        b.append(i, el('b', '', x.name), el('span', 'cx-tile-text', x.instructions || 'No instructions yet'),
          el('span', 'cx-hint', n === 1 ? '1 chat' : `${n} chats`));
        grid.append(b);
      }
      body.append(grid);
      page.append(h, body);
      return;
    }
    const back = iconBtn('cx-more', 'back', 'All projects');
    back.addEventListener('click', () => showProject(''));
    names.append(el('h1', 'page-title', p.name));
    const left = el('div', 'cx-page-name');
    left.append(back, names);
    const acts = el('div', 'cx-page-acts');
    acts.append(button('btn btn-ghost', 'New group chat', () => newGroup(p.id)),
      button('btn btn-primary', 'New chat', () => newChat({ project_id: p.id })),
      moreButton('Project options', () => [{ label: 'Delete', danger: true, run: () => removeProject(p) }]));
    h.append(left, acts);

    const cols = el('div', 'cx-cols');
    const main = el('section'), side = el('form', 'cx-form cx-settings');
    main.append(el('h2', 'cx-h2', 'Chats'));
    const box = el('div', 'cx-page-chats');
    main.append(box);
    fillProjectChats(box, p);

    const name = field(side, 'Name', input(p.name));
    const about = el('textarea', 'cx-input');
    about.rows = 7; about.maxLength = 6000; about.value = p.instructions;
    about.placeholder = 'What it’s for, what to keep in mind, how you like the answers';
    field(side, 'Instructions', about, 'Followed in every chat of this project.');
    const set = el('fieldset', 'cx-team-set');
    set.append(el('legend', 'cx-field-label', 'Agent team'),
      el('p', 'cx-hint', 'The orchestrator splits a job between these. They can search, and read the files in Lumi’s folder. The Coder can also change files and run commands: you approve each one first.'));
    const off = new Set((p.team && p.team.off) || []);
    for (const r of data.roles) {
      const l = el('label', 'cx-agent');
      const c = el('input'); c.type = 'checkbox'; c.checked = !off.has(r.id); c.value = r.id; c.className = 'cx-role';
      const t = el('span'); t.append(el('b', '', r.name), el('span', 'cx-hint', r.about));
      l.append(c, t);
      set.append(l);
    }
    const mine = el('div', 'cx-custom');
    const addAgent = (a = {}) => {
      const w = el('div', 'cx-own');
      const n = input(a.name || '', 'Name, like Travel planner', 40);
      n.setAttribute('aria-label', 'Agent name');
      const j = el('textarea', 'cx-input'); j.rows = 2; j.maxLength = 1200; j.value = a.job || '';
      j.placeholder = 'What this agent does'; j.setAttribute('aria-label', 'What this agent does');
      const l = el('label', 'cx-check'); const web = el('input'); web.type = 'checkbox'; web.checked = !!a.web;
      l.append(web, el('span', '', 'Can search the web'));
      const l2 = el('label', 'cx-check'); const code = el('input'); code.type = 'checkbox'; code.checked = !!a.code;
      l2.append(code, el('span', '', 'Can change files and run commands (asks you first)'));
      const foot = el('div', 'cx-own-foot');
      foot.append(l, button('btn btn-ghost btn-sm', 'Remove', () => { w.remove(); add.disabled = false; }));
      w.append(n, j, l2, foot);
      w.read = () => ({ name: n.value, job: j.value, web: web.checked, code: code.checked });
      mine.append(w);
      add.disabled = mine.childElementCount >= 6;
      return n;
    };
    const add = button('btn btn-ghost btn-sm', 'Add your own agent', () => addAgent().focus());
    ((p.team && p.team.custom) || []).forEach((a) => addAgent(a));
    set.append(mine, add);
    const save = el('button', 'btn btn-primary', 'Save project'); save.type = 'submit';
    const said = el('span', 'cx-hint'); said.setAttribute('role', 'status');
    const foot = el('div', 'cx-form-foot'); foot.append(said, save);
    side.append(set, foot);
    side.addEventListener('submit', async (e) => {
      e.preventDefault();
      save.disabled = true;
      const own = [...mine.children].map((w) => w.read());
      if (own.some((a) => !a.name.trim() || !a.job.trim())) {
        said.textContent = 'Give each of your agents a name and a job.';
        save.disabled = false;
        return;
      }
      try {
        await act({ action: 'project_save', id: p.id, name: name.value, instructions: about.value,
          team: { off: [...set.querySelectorAll('.cx-role:not(:checked)')].map((c) => c.value), custom: own } });
        said.textContent = 'Saved';
        names.firstChild.textContent = name.value.trim();
      } catch (x) { said.textContent = (x && x.message) || 'Not saved. Try again.'; }
      save.disabled = false;
    });
    cols.append(main, side);
    body.append(cols);
    page.append(h, body);
  }
  function fillProjectChats(box, p) {
    const chats = data.chats.filter((c) => c.project_id === p.id);
    box.replaceChildren(...(chats.length ? chats.map(chatRow)
      : [el('p', 'cx-text', 'No chats here yet. Start one, turn on Agent team and give it a job.')]));
  }

  function draw() {
    closeMenu();
    if (sideList) fillList(sideList);
    drawHead();
    drawPanel();
    drawPage();
  }

  function listen(sock) {
    if (!sock) return;
    sock.on('chats_update', soon);
    thinking.listen(sock);
    sock.on('duet_update', () => { if (data && data.roles && (active() || {}).team) soon(); });
    sock.on('connect', soon);
  }

  return {
    mountSidebar, search, showAll: listSheet, mountHead, renderProjects, listen, newChat, openChat, load, draw,
    active, activeId: () => (data ? data.active : null),
    /** The team's thoughts, folded, for the answer of run `id`. */
    thinkingFor: (id) => thinking.forMessage(id),
    /** True when what you send in the open chat goes to the agent team. */
    teamOn: () => local() && !!(active() || {}).team,
    run: async (text) => { const res = await act({ action: 'run', text }); hidRun = 0; return res; },
  };
}
