/* Home, the personal hub: what waits for you, what the agents are doing and what came in, then your chats and
 * today, then your feeds and Steam. Everything comes from state the app already has:
 *   approvals, runs, notices   the activity feed (web/activity.js hands its snapshot to feed(); one subscription)
 *   background tasks           GET /api/duet
 *   chats                      GET /api/chats/recent (this PC, with the start of the last message) or /api/chats
 *   today                      the snapshot's next_event, due_soon and timers, and Google Calendar when connected
 *   brief                      GET /api/brief (modules/daily_brief.py latest(), read only)
 * A percentage shows only for a job that reports one or a team with a written plan; a run that only counts its
 * steps shows the step. A paired device gets the chats: the rest is on the PC running Lumi. */

import { mountFeeds, mountSteam, twRow, ytRow } from './home_shelves.js';
import { watch } from './media_player.js';
import { openTaskAt } from './tasks_page.js';
import { appOn } from './optional_apps.js';
import { openConversationAt } from './sync_page.js';
import * as seasonal from './seasonal_manager.js';
import { mountMail } from './home_mail.js';
import { mountToday } from './home_today.js';

const el = (tag, cls, text) => {
  const n = document.createElement(tag);
  if (cls) n.className = cls;
  if (text != null) n.textContent = text;
  return n;
};
const button = (label, cls, onClick, k) => {
  const b = el('button', cls, label);
  b.type = 'button';
  if (k) b.dataset.k = k;
  b.addEventListener('click', onClick);
  return b;
};

const FACE = { lumi: '/web/art/face-lumi.webp', shadow: '/web/art/face-lux.webp' };
const LIVE = ['running', 'queued', 'paused'];
const STATUS = { running: 'Working', queued: 'Waiting for a turn', paused: 'Paused', done: 'Done', failed: 'Failed', cancelled: 'Cancelled' };
const REASON = { task_complete: 'Finished', turn_complete: 'Finished', task_failed: 'Couldn’t finish', model_stalled: 'Stalled',
  stagnant: 'Got stuck', safety_cap: 'Reached the step limit', time_budget: 'Ran out of time', error: 'Stopped by an error' };
const OPEN_KEY = 'lumi-home-more';
let dismissed = 0;                      // the finished run you closed, kept while the app is open

const words = (tool) => String(tool || '').replace(/_/g, ' ');
const title = (tool) => words(tool).replace(/^./, (c) => c.toUpperCase());
const clock = (ts) => new Date(ts * 1000).toLocaleTimeString([], { hour: 'numeric', minute: '2-digit' });
function ago(ts) {
  const s = Math.max(0, Date.now() / 1000 - ts);
  if (s < 60) return 'Now';
  if (s < 3600) return `${Math.floor(s / 60)} min ago`;
  if (s < 86400) return `${Math.floor(s / 3600)} h ago`;
  return s < 86400 * 7 ? `${Math.floor(s / 86400)} d ago` : new Date(ts * 1000).toLocaleDateString();
}
function day(ts) {
  const d = new Date(ts * 1000), now = new Date();
  if (d.toDateString() === now.toDateString()) return clock(ts);
  return `${d.toLocaleDateString([], ts - now / 1000 < 86400 * 6 ? { weekday: 'short' } : { month: 'short', day: 'numeric' })} ${clock(ts)}`;
}
const left = (ends) => {
  const s = Math.max(0, Math.round(ends - Date.now() / 1000));
  return s >= 3600 ? `${Math.floor(s / 3600)}:${String(Math.floor(s % 3600 / 60)).padStart(2, '0')}:${String(s % 60).padStart(2, '0')}`
    : `${Math.floor(s / 60)}:${String(s % 60).padStart(2, '0')}`;
};

/* Redraws a box only when what it shows changed, never under a pressed pointer (that click would be lost),
   and gives the keyboard its place back (data-k). */
function painter(box, signal) {
  let shown = null, held = false, late = null;
  const paint = (key, build) => {
    const k = JSON.stringify(key);
    if (k === shown) { late = null; return; }
    if (held) { late = [key, build]; return; }
    shown = k;
    const at = box.contains(document.activeElement) ? document.activeElement.dataset.k : '';
    box.replaceChildren(...build().filter(Boolean));
    if (at) [...box.querySelectorAll('[data-k]')].find((n) => n.dataset.k === at)?.focus();
  };
  const free = () => setTimeout(() => { held = false; if (late) { const l = late; late = null; paint(...l); } }, 0);
  box.addEventListener('pointerdown', () => { held = true; });
  window.addEventListener('pointerup', free, { signal });
  window.addEventListener('pointercancel', free, { signal });
  return paint;
}

function card(title, cls) {
  const box = el('section', `home-tile ${cls}`), head = el('div', 'home-head'), h = el('h2', 'home-tile-h', title), body = el('div', 'home-body');
  h.id = `home-${cls}`;
  box.setAttribute('aria-labelledby', h.id);
  head.append(h);
  box.append(head, body);
  return { box, head, body, h };
}

/* Where a notice came from, by the id its own module gives it. Feed updates are new videos and streams, not messages. */
const SOURCES = [
  [/^live-(tw-|Twitch$)/, 'twitch', 'Twitch', true], [/^live-(yt-|YouTube$)/, 'youtube', 'YouTube', true], [/^holo-/, 'holodex', 'Holodex', true],
  [/^claude-/, 'claude', 'Claude Code'], [/^codex-/, 'codex', 'Codex'], [/^duet\d/, 'tasks', 'Tasks'], [/^timer-/, 'timer', 'Timer'],
  [/^screenshot$/, 'screenshots', 'Screenshots'], [/^brief$/, 'brief', 'Daily brief'],
];
export function notifications(snap, feeds) {
  const out = [];
  for (const n of (snap && snap.notices) || []) {
    if (typeof n.progress === 'number' && n.progress < 100) continue;                    // a job at work: it's under Agent progress
    const [, src, name, feed] = SOURCES.find(([re]) => re.test(n.id)) || [0, 'lumi', 'Lumi', false];
    out.push({ id: n.id, src, name, feed: !!feed, title: n.title, body: n.body || '', time: n.time, kind: n.kind, sticky: !!n.sticky,
      same: feed ? `live|${src}|${n.title.replace(/ is live( on \w+)?$/, '').toLowerCase()}` : `${src}|${n.title}|${n.body || ''}` });
  }
  for (const n of (snap && snap.os_notifications) || []) {
    const from = n.src || (/discord/i.test(n.app || '') ? 'discord' : '');
    out.push({ id: '', src: from || `win:${n.app}`, name: { discord: 'Discord', x: 'X' }[from] || n.app || 'Windows', feed: false, title: n.title || '',
      body: n.body || '', time: n.time, kind: 'info', same: `win|${n.app}|${n.title}|${n.body}` });
  }
  const since = Date.now() / 1000 - 86400;                                               // what your channels put out today
  for (const v of (feeds && feeds.youtube.videos) || []) {
    const t = Date.parse(v.at || '') / 1000;
    if (t > since) out.push({ id: '', src: 'youtube', name: 'YouTube', feed: true, title: v.live ? `${v.channel} is live` : `New video from ${v.channel}`, body: v.title, time: t,
      kind: 'info', video: v, same: v.live ? `live|youtube|${v.channel.toLowerCase()}` : `v|${v.id}` });
  }
  for (const s of (feeds && feeds.twitch.streams) || []) {
    const t = Date.parse(s.since || '') / 1000;
    if (t > since) out.push({ id: '', src: 'twitch', name: 'Twitch', feed: true, title: `${s.name} is live`, body: s.title || '', time: t, kind: 'info', stream: s,
      same: `live|twitch|${s.name.toLowerCase()}` });
  }
  const seen = new Set();
  return out.sort((a, b) => !!b.sticky - !!a.sticky || b.time - a.time).filter((n) => !seen.has(n.same) && seen.add(n.same));
}

/* The jobs at work, one shape for every kind. `percent` only from a job that reports it, or done/total of a plan. */
export function jobs(snap, duet) {
  const out = [], cur = snap && snap.current;
  if (cur && cur.goal != null) {
    const run = ((duet && duet.chat_runs) || []).find((r) => r.status === 'running');
    const task = String(cur.task || '').replace(/^#\d+ /, '');
    out.push({ key: 'run', title: cur.goal || 'Agent run', who: 'Lumi', status: 'Working', step: cur.step || 0, ref: run ? run.ref : '',
      now: cur.tool ? `Using ${words(cur.tool)}` : task && !String(cur.goal).startsWith(task.replace(/…$/, '')) ? task : 'Choosing the next step', since: cur.tool_since || cur.since,
      past: (cur.recent || []).slice(0, 2).map((r) => ({ text: title(r.name), ok: r.ok, time: r.time })) });
  }
  const sel = duet && duet.selected;
  for (const t of ((duet && duet.tasks) || []).filter((x) => LIVE.includes(x.status)).sort((a, b) => (b.status === 'running') - (a.status === 'running'))) {
    const p = t.progress, steps = sel && sel.id === t.id ? sel.steps || [] : [];
    out.push({ key: `task${t.id}`, title: t.goal, who: t.kind === 'team' ? 'Agent team' : 'Lumi', status: STATUS[t.status], ref: t.id,
      ...(p && p.total > 0 ? { done: p.done, total: p.total, percent: Math.round(100 * p.done / p.total) } : {}),
      now: t.status !== 'running' ? '' : (p && p.now) || '', since: t.started || t.created,
      past: steps.slice(-2).reverse().map((s) => ({ text: s.tool ? `${title(s.tool)}: ${s.summary}` : s.summary, ok: !!s.ok, time: s.time })) });
  }
  for (const n of (snap && snap.notices) || []) {
    if (typeof n.progress === 'number' && n.progress < 100) out.push({ key: n.id, title: n.title, who: 'On this PC', status: 'Working', ref: '', percent: Math.round(n.progress), now: n.body || '', since: n.time, past: [] });
  }
  return out;
}

export function mount(root, { api, socket, navigate, canSee, isLocal, chats, openModal, setArt }) {
  const stop = new AbortController(), { signal } = stop, timers = [];
  const every = (ms, fn) => timers.push(setInterval(() => { if (document.visibilityState === 'visible') fn(); }, ms));
  const listeners = [];
  const on = (sock, name, fn) => { if (sock) { sock.on(name, fn); listeners.push([sock, name, fn]); } };
  const sock = socket && socket();
  const post = (path, body) => api(path, { method: 'POST', csrf: true, body });
  const link = (label, onClick) => button(label, 'home-link', onClick);

  const hub = el('div', 'home-hub'), grid = el('div', 'home-grid');
  root.prepend(hub);
  let snap = null, approvals = [], decide = () => {}, connected = !!(sock && sock.connected), duet = null, feeds = null, calendar = null, mode = '';

  // ── Recent chat (every device) ──
  const talk = card('Recent chat', 'is-chats'), talkList = el('div', 'home-list'), talkNote = el('p', 'home-sub cx-note'), paintChats = painter(talkList, signal);
  talkNote.hidden = true;
  talkNote.setAttribute('role', 'status');                      // chats.js writes here when a chat can't open now
  talk.head.append(link('All chats', () => chats.showAll()));
  talk.body.append(talkList, talkNote);
  const cast = document.getElementById('dash-cast');
  if (cast) talk.body.append(cast);
  let chatRows = null, chatError = '';
  async function loadChats() {
    try {
      // A Lumi started before /api/chats/recent existed answers 404: the titles then. Any other refusal is said as it is.
      const r = await (isLocal ? api('/api/chats/recent').catch((e) => { if (e.status === 404) return api('/api/chats').then((x) => ({ ...x, titles: true })); throw e; }) : api('/api/chats').then((x) => ({ ...x, titles: true })));
      chatRows = !r.titles ? r.chats : [...r.chats].sort((a, b) => b.updated - a.updated).slice(0, 3);
      chatError = '';
    } catch (e) { chatError = e.message || 'Your chats didn’t load.'; }
    drawChats();
  }
  function face(m) {
    if (!FACE[m.id]) return el('span', 'home-face', (m.name || '?').trim().charAt(0).toUpperCase());
    const i = el('img', 'home-face');
    i.alt = '';
    return seasonal.face(i, m.id, FACE[m.id]);
  }
  function drawChats() {
    paintChats([chatRows, chatError, chatRows && chatRows.map((c) => ago(c.updated))], () => {
      if (chatError && !chatRows) return [el('p', 'home-sub', chatError), button('Try again', 'btn btn-sm', loadChats, 'again')];
      if (!chatRows) return [el('p', 'home-sub', 'Loading…')];
      if (!chatRows.length) return [el('p', 'home-sub', 'No chats yet. Say hello and it will show here.')];
      const rows = chatRows.map((c) => {
        const b = button('', 'home-row', () => chats.openChat(c.id), `chat${c.id}`), faces = el('span', 'home-faces'), text = el('span', 'home-text');
        const who = c.members.length ? c.members : [{ id: 'lumi', name: 'Lumi' }];
        faces.append(...who.slice(0, 2).map(face));
        const sub = c.preview ? `${c.preview.who}: ${c.preview.text}` : c.members.map((m) => m.name).join(', ');
        text.append(el('strong', '', c.title), el('span', 'home-sub', sub));
        b.append(faces, text, el('time', 'home-time', ago(c.updated)));
        b.title = c.title;
        return b;
      });
      return chatError ? [...rows, el('p', 'home-sub', `${chatError} These are from before.`)] : rows;
    });
  }
  on(sock, 'chats_update', () => setTimeout(loadChats, 250));

  if (!isLocal) {
    hub.append(talk.box);
    loadChats();
    every(60000, loadChats);
    return { update(s) { setArt(s.chat_mode); }, feed() {}, teardown };
  }

  // ── Waiting for you ──
  const wait = card('Waiting for you', 'is-wait'), paintWait = painter(wait.body, signal);
  wait.box.hidden = true;
  wait.box.setAttribute('aria-live', 'polite');
  function drawWait() {
    wait.box.hidden = !approvals.length;
    paintWait(approvals, () => approvals.map((r) => {
      const row = el('div', 'home-ask'), text = el('div', 'home-text'), acts = el('div', 'home-acts');
      text.append(el('strong', '', title(r.tool)));
      if (r.preview) { const p = el('pre', 'home-preview', r.preview); p.tabIndex = 0; text.append(p); }
      const b = (label, decision, cls) => {
        const x = button(label, `btn ${cls}`, () => decide(r.id, decision), `${r.id}${decision}`);
        x.setAttribute('aria-label', `${label}: ${words(r.tool)}`);
        return x;
      };
      acts.append(b('Approve', 'approve', 'btn-primary'));
      if (r.can_always) acts.append(b('Always allow', 'always', ''));
      acts.append(b('Deny', 'decline', ''));
      row.append(text, acts);
      return row;
    }));
  }

  // ── Agent progress ──
  const work = card('Agent progress', 'is-work'), paintWork = painter(work.body, signal);
  if (canSee('tasks')) work.head.append(link('View tasks', () => navigate('tasks')));
  const openTask = (ref) => { openTaskAt(ref); navigate('tasks'); };
  function drawWork() {
    const list = jobs(snap, duet), res = snap && !snap.current && snap.result && snap.result.time > dismissed ? snap.result : null;
    const past = [...((duet && duet.tasks) || []), ...((duet && duet.chat_runs) || [])].filter((t) => t.finished && !LIVE.includes(t.status))
      .sort((a, b) => b.finished - a.finished).slice(0, 1);
    const off = duet && duet.enabled === false;
    paintWork([list, res, list.length || res ? 0 : past, approvals.length, connected, off, Math.floor(Date.now() / 60000)], () => [
      connected ? null : el('p', 'home-sub', 'Not connected to Lumi. This fills in when she’s back.'),
      ...list.slice(0, 2).map((j, i) => jobView(j, i === 0)),
      list.length > 2 ? el('p', 'home-sub', `${list.length - 2} more running or waiting.`) : null,
      ...(res ? result(res) : []),
      ...(list.length || res ? [] : idle(past, off)),
    ]);
  }
  function jobView(j, first) {
    const box = el('article', 'home-job'), top = el('div', 'home-line'), name = el('h3', '', j.title), counted = j.percent != null;
    name.title = j.title;
    if (j.ref && canSee('tasks')) {
      const go = button('', 'home-open', () => openTask(j.ref), `open${j.key}`);
      go.append(name);
      go.setAttribute('aria-label', `Open this run: ${j.title}`);
      top.append(go);
    } else top.append(name);
    box.append(top);
    if (counted) {
      const bar = el('div', 'home-track'), fill = el('i');
      top.append(el('strong', 'home-pct', `${j.percent}%`));
      bar.setAttribute('role', 'progressbar');
      bar.setAttribute('aria-label', j.title);
      bar.setAttribute('aria-valuemin', '0');
      bar.setAttribute('aria-valuemax', '100');
      bar.setAttribute('aria-valuenow', String(j.percent));
      fill.style.width = `${j.percent}%`;
      bar.append(fill);
      box.append(bar);
    }
    const foot = el('div', 'home-line');
    const at = j.total ? `${j.done} of ${j.total} steps finished` : j.step ? `Step ${j.step}` : '';
    foot.append(el('span', 'home-sub', first ? at : [at, j.now].filter(Boolean).join(' · ')),
      el('span', 'home-sub', `${j.who} · ${approvals.length && j.key === 'run' ? 'Waiting for you' : j.status}`));
    box.append(foot);
    const steps = el('ol', 'home-steps');
    if (first && j.now) steps.append(stepRow('now', j.now, 'Now'));
    if (first) steps.append(...j.past.map((p) => stepRow(p.ok ? 'ok' : 'bad', p.text, ago(p.time))));
    if (steps.childNodes.length) box.append(steps);
    return box;
  }
  function stepRow(state, text, time) {
    const li = el('li', '', null), t = el('span', 'home-step', text);
    li.dataset.state = state;
    t.title = text;
    li.append(el('span', 'home-mark', state === 'ok' ? '✓' : state === 'bad' ? '!' : '↳'), t, el('time', 'home-time', time));
    li.firstChild.setAttribute('aria-label', state === 'ok' ? 'Done' : state === 'bad' ? 'Failed' : 'Now');
    li.firstChild.setAttribute('role', 'img');
    return li;
  }
  function result(r) {
    const box = el('article', 'home-job'), top = el('div', 'home-line'), name = el('h3', '', r.goal || 'Agent run');
    name.title = r.goal || '';
    top.append(name, el('strong', r.ok ? 'home-good' : 'home-bad', REASON[r.reason] || words(r.reason)));
    const foot = el('div', 'home-line');
    foot.append(el('span', 'home-sub', `${r.steps} step${r.steps === 1 ? '' : 's'}, ${Math.round(r.duration_s)} s`), el('time', 'home-time', ago(r.time)));
    box.append(top, r.text ? el('p', 'home-answer', r.text) : '', foot, button('Dismiss', 'btn btn-sm', () => { dismissed = r.time; drawWork(); }, 'dismiss'));
    return [box];
  }
  function idle(past, off) {
    const out = [el('p', 'home-calm', !snap && !duet ? 'Checking what’s running…' : 'Nothing is running right now.')];
    if (off) out.push(el('p', 'home-sub', 'Background tasks are turned off.'));
    else if (canSee('tasks')) out.push(button('Give Lumi a task', 'btn btn-sm', () => openTask('new'), 'new'));
    if (past.length) {
      const list = el('ol', 'home-steps');
      list.append(...past.map((t) => {
        const li = stepRow(t.status === 'done' || t.status === 'completed' ? 'ok' : 'bad', t.goal, ago(t.finished)), b = button(t.goal, 'home-step', () => openTask(t.ref || t.id), `past${t.ref || t.id}`);
        b.title = `${t.goal} (${STATUS[t.status] || words(t.status)})`;
        li.children[1].replaceWith(b);
        return li;
      }));
      out.push(list);
    }
    return out;
  }
  // Claude and Codex, live or used today (web/sync_page.js); nothing here when there are none
  const agents = el('div', 'home-agents'), paintAgents = painter(agents, signal);
  let talks = [];
  agents.hidden = true;
  work.box.append(agents);
  async function loadTalks() {
    if (!canSee('code')) return;
    try { talks = (await api('/api/sync/recent')).rows; } catch (_) { talks = []; }
    drawTalks();
  }
  function drawTalks() {
    agents.hidden = !talks.length;
    paintAgents([talks, talks.map((t) => ago(t.updated))], () => [...talks.map((t) => {
      const b = button('', 'home-row', () => { openConversationAt(t.key); navigate(t.provider); }, t.key), text = el('span', 'home-text'), who = t.provider === 'codex' ? 'Codex' : 'Claude';
      const doing = t.state === 'waiting' ? 'Waiting for you' : t.state === 'working' ? 'Working' : '';
      text.append(el('strong', '', t.title), el('span', 'home-sub', [doing, who, t.folder_name].filter(Boolean).join(', ')));
      b.append(text, el('time', 'home-time', ago(t.updated)));
      b.title = t.title;
      return b;
    }), link('All conversations', () => navigate(talks[0].provider))]);
  }

  async function loadDuet() {
    try { duet = await api('/api/duet'); } catch (_) { /* keep what it last said */ }
    drawWork();
  }
  let soon = 0;
  on(sock, 'duet_update', () => { clearTimeout(soon); soon = setTimeout(loadDuet, 300); });

  // ── Notifications ──
  const news = card('Notifications', 'is-news'), paintNews = painter(news.body, signal);
  let sheet = null;
  news.head.append(link('See all', () => showAll()));
  function where(n) {
    if (n.video) return () => watch(ytRow(n.video));
    if (n.stream) return () => watch(twRow(n.stream));
    if (n.feed) return () => feedTo(n.src);
    if (n.src === 'tasks' && canSee('tasks')) return () => openTask(Number(n.id.slice(4)));
    if ((n.src === 'claude' || n.src === 'codex') && canSee('code')) return () => navigate(n.src);
    if (n.src === 'brief') return () => openMore(brief.box);
    return null;                                                // Windows tells Lumi nothing to open
  }
  function noteRow(n, full) {
    const go = where(n), row = go ? button('', 'home-row', () => { if (sheet) sheet.modal.close(); go(); }, `${n.same}`) : el('div', 'home-row');
    const mark = el('span', 'home-src', n.name.charAt(0).toUpperCase()), text = el('span', 'home-text'), top = el('span', 'home-from', n.name);
    mark.dataset.src = n.src.split(':')[0];
    mark.setAttribute('aria-hidden', 'true');
    if (n.feed) top.append(el('span', 'home-tag', 'Feed'));
    text.append(top, el('span', full ? 'home-say full' : 'home-say', n.title));
    if (n.body && (full || n.feed)) text.append(el('span', `home-sub${full ? ' full' : ''}`, n.body));
    if (n.kind === 'error' || n.kind === 'attention') row.dataset.kind = n.kind;
    row.append(mark, text, el('time', 'home-time', ago(n.time)));
    return row;
  }
  let chosen = null, choosing = false;                                        // null: a phone, or not heard yet
  const loadSources = async () => {
    try { chosen = await api('/api/notifications/sources'); } catch (_) { return; }
    drawNews();
  };
  async function choose(source, turnOn) {
    if (choosing) return;
    choosing = true;
    try { chosen.sources = (await post('/api/notifications/sources', { source, on: turnOn })).sources; } catch (_) { /* the switch stays as it was */ }
    choosing = false;
    drawNews();
  }
  const SOURCE_TABS = [['twitch', 'Twitch'], ['youtube', 'YouTube'], ['holodex', 'Holodex'], ['discord', 'Discord'], ['x', 'X']];
  const SOCIAL = ['discord', 'x'];                                            // on and off here is the Windows reader itself
  const MUTES = [[5, '5 min'], [10, '10 min'], [15, '15 min'], [30, '30 min'], [60, '1 hour'], [300, '5 hours'], [480, '8 hours']];
  const QUIET_KEY = 'lumi.notifications.quiet';                               // source -> 0 (off) or when its mute ends
  let quiet = {};
  try { quiet = JSON.parse(localStorage.getItem(QUIET_KEY)) || {}; } catch (_) { /* no storage: everything on */ }
  const silenced = (src) => quiet[src] === 0 || quiet[src] > Date.now();
  function hush(src, until) {
    if (until == null) delete quiet[src]; else quiet[src] = until;
    try { localStorage.setItem(QUIET_KEY, JSON.stringify(quiet)); } catch (_) { /* kept until the page closes */ }
    drawNews();
  }
  every(15000, () => { if (Object.values(quiet).some((until) => until)) drawNews(); });
  function sourceControls(only, name) {
    const lost = connected ? null : el('p', 'home-sub', 'Not connected to Lumi: nothing new arrives until she’s back.');
    if (!only) return [lost];
    const social = SOCIAL.includes(only);
    if (social && chosen && chosen.unavailable) return [lost, el('p', 'home-sub', chosen.unavailable)];
    const row = el('div', 'hs-tabs home-switches'), muted = quiet[only] > Date.now();
    const is = social ? !!(chosen && (chosen.sources[only] || chosen.all)) : quiet[only] !== 0;
    const b = button(`${name}: ${is ? 'on' : 'off'}`, '', () => (social ? choose(only, !is) : hush(only, is ? 0 : null)), `s${only}`);
    b.setAttribute('aria-pressed', String(is));
    b.disabled = social && (!chosen || !!chosen.all);
    row.append(b);
    if (is && muted) {
      const until = new Date(quiet[only]).toLocaleTimeString([], { hour: 'numeric', minute: '2-digit' });
      row.append(el('span', 'home-sub', `Muted until ${until}`), button('Unmute', '', () => hush(only, null), `u${only}`));
    } else if (is) {
      const pick = el('select', 'home-mute');
      pick.setAttribute('aria-label', `Mute ${name} for a while`);
      pick.dataset.k = `m${only}`;
      pick.append(new Option('Mute for…', ''), ...MUTES.map(([minutes, label]) => new Option(label, minutes)));
      pick.addEventListener('change', () => { if (pick.value) hush(only, Date.now() + Number(pick.value) * 60000); });
      row.append(pick);
    }
    return [lost, row, social ? el('p', 'home-sub', 'Uses Windows notifications from the Discord app or your browser. No sign-in; kept in memory.') : null];
  }
  function drawNews() {
    const list = notifications(snap, feeds).filter((n) => !silenced(n.src));
    paintNews([list.slice(0, 3), JSON.stringify(quiet), Math.floor(Date.now() / 60000)], () => [
      ...list.slice(0, 3).map((n) => noteRow(n)),
      list.length ? null : el('p', 'home-calm', snap ? 'You’re all caught up.' : 'Waiting for the activity feed…'),
    ]);
    if (sheet) sheet.draw();
  }
  function showAll() {
    const modal = openModal({ title: 'Notifications', onClose: () => { sheet = null; } }), bar = el('div', 'hs-tabs'), box = el('div', 'home-list home-all'), state = el('div');
    bar.setAttribute('role', 'group');
    bar.setAttribute('aria-label', 'Filter by source');
    const paintBar = painter(bar, signal), paintBox = painter(box, signal), paintState = painter(state, signal);
    let only = '';
    modal.card.classList.add('home-sheet');
    modal.card.append(bar, state, box);
    const draw = () => {
      const list = notifications(snap, feeds), from = [...new Map([...list.map((n) => [n.src, n.name]), ...SOURCE_TABS])];
      if (only && !from.some(([id]) => id === only)) only = '';
      paintBar([from, only, from.map(([id]) => silenced(id))], () => [['', 'All'], ...from].map(([id, name]) => {
        const b = button(name, '', () => { only = id; draw(); }, `f${id}`);
        if (id && silenced(id)) b.dataset.quiet = '';
        b.setAttribute('aria-pressed', String(id === only));
        return b;
      }));
      const shown = list.filter((n) => (only ? n.src === only : !silenced(n.src)));   // its own tab still shows what a muted one sent
      paintBox([shown, Math.floor(Date.now() / 60000)], () => (shown.length ? shown.map((n) => noteRow(n, true)) : [el('p', 'home-calm', 'Nothing yet.')]));
      paintState([only, JSON.stringify(quiet), silenced(only), chosen && JSON.stringify(chosen), connected], () => sourceControls(only, new Map(from).get(only)));
    };
    sheet = { modal, draw };
    draw();
    loadSources();
  }

  // ── Today ──
  const today = card('Today', 'is-today'), days = el('div', 'home-list'), paintDay = painter(days, signal), clocks = el('div', 'home-list'), paintClocks = painter(clocks, signal), set = el('div', 'home-timers'), said = el('p', 'home-sub');
  if (canSee('workspace')) today.head.append(link('Agenda', () => navigate('workspace')));
  said.setAttribute('role', 'status');
  const begin = async (minutes, b) => {
    b.disabled = true;
    try { await post('/api/timers', { minutes, label: '' }); said.textContent = `${minutes} minute timer started.`; }
    catch (e) { said.textContent = e.message; }
    b.disabled = false;
  };
  const five = button('5 min', 'btn btn-sm', () => begin(5, five)), more25 = button('25 min', 'btn btn-sm', () => begin(25, more25));
  set.append(el('span', 'home-sub', 'Start a timer'), five, more25, button('Other', 'btn btn-sm', () => openMore('[data-home=timers]', 'input')));
  // Today's Google events and tasks from every account, tickable here and in the Island.
  const checks = el('div', 'home-list home-checks'), paintChecks = painter(checks, signal), ticked = el('p', 'home-sub');
  let list = { items: [], reconnect: [] }, asked = 0;
  ticked.setAttribute('role', 'status');
  today.body.append(days, checks, ticked, clocks, set, said);
  async function loadChecks(refresh) {
    if (!canSee('workspace')) return;
    const mine = ++asked;
    try {
      const r = await api(`/api/workspace/checklist${refresh ? '?refresh=1' : ''}`);
      if (mine === asked) { list = r; drawChecks(); }                                 // an older answer never unticks a newer tick
    } catch (_) { /* keep what it showed */ }
  }
  function drawChecks() {
    paintChecks([list.items, list.reconnect], () => [
      ...list.items.map((i) => {
        const row = el('label', 'home-row'), box = el('input'), text = el('span', 'home-text');
        box.type = 'checkbox';
        box.checked = i.done;
        box.dataset.k = i.key;
        box.addEventListener('change', () => tick(i, box));
        text.append(el('span', 'home-say', i.title),
          el('span', 'home-sub', i.kind === 'task' ? 'Task' : i.all_day ? 'All day' : clock(Date.parse(i.start) / 1000)));
        text.firstChild.title = i.title;
        row.append(box, text);
        return row;
      }),
      ...list.reconnect.map((a) => button(`Reconnect to show tasks (${a.label})`, 'home-link', () => navigate('integrations'), `re-${a.id}`)),
    ]);
  }
  async function tick(item, box) {
    const done = box.checked;
    item.done = done;                                 // shown at once, put back if the write fails
    const mine = ++asked;
    drawChecks();
    try {
      const r = await post('/api/workspace/checklist', { key: item.key, done });
      ticked.textContent = '';
      if (mine === asked) { list = r; drawChecks(); }
    } catch (e) {
      item.done = box.checked = !done;
      drawChecks();
      ticked.textContent = `Couldn't save that: ${e.message}`;
    }
  }
  on(sock, 'checklist_changed', () => loadChecks());
  function agenda() {
    const out = [], ev = snap && snap.next_event, now = Date.now() / 1000;
    if (ev) out.push({ time: ev.start, title: ev.title || ev.text, now: ev.start <= now, join: /^https:\/\//i.test(ev.join || '') ? ev.join : '', note: ev.start <= now && ev.left != null ? `${ev.left} min left` : '' });
    for (const e of (calendar && calendar.events) || []) {
      const t = Date.parse(e.all_day ? `${e.start}T00:00` : e.start) / 1000;
      if (Number.isFinite(t) && !out.some((x) => x.title === e.title && Math.abs(x.time - t) < 300)) out.push({ time: t, title: e.title, all: e.all_day, now: !e.all_day && t <= now, note: e.location || '' });
    }
    out.sort((a, b) => a.time - b.time);
    const due = ((snap && snap.due_soon) || []).map((d) => ({ time: d.due, title: d.title, due: true, note: d.text ? `Due ${d.text}` : 'Due' }));
    const events = out.slice(0, due.length ? 3 : 4);
    return [...events, ...due.slice(0, 4 - Math.min(events.length, 2))].slice(0, 4);
  }
  function drawDay() {
    const list = agenda(), state = !calendar ? '' : calendar.error;
    paintDay([list, state, !!snap, Math.floor(Date.now() / 60000)], () => [
      ...list.map((e) => {
        const row = el('div', 'home-row'), text = el('span', 'home-text');
        if (e.due) row.dataset.kind = 'due';
        text.append(el('span', 'home-say', e.title));
        if (e.note) text.append(el('span', 'home-sub', e.note));
        row.append(el('time', 'home-when', e.all ? 'All day' : e.now ? 'Now' : day(e.time)), text);
        text.firstChild.title = e.title;
        if (e.join) row.append(button('Join', 'btn btn-sm btn-primary', () => window.open(e.join, '_blank', 'noopener'), 'join'));
        return row;
      }),
      list.length ? null : el('p', 'home-calm', snap || calendar ? 'Nothing coming up.' : 'Loading…'),
      state === 'off' && !list.length ? button('Connect Google Calendar', 'home-link', () => navigate('integrations'), 'connect') : null,
      state === 'off' && !list.length ? button('Add a class link', 'home-link', () => openMore('[data-home=classes]', 'input'), 'classes') : null,
      state && state !== 'off' ? el('p', 'home-sub', `Google Calendar: ${state}`) : null,
    ]);
    const running = (snap && snap.timers) || [];
    paintClocks(running, () => running.map((t) => {
      const row = el('div', 'home-row'), text = el('span', 'home-text'), at = el('time', 'home-when', left(t.ends_at));
      at.dataset.ends = t.ends_at;
      text.append(el('span', 'home-say', t.label || 'Timer'));
      const x = button('Cancel', 'btn btn-sm', async () => {
        x.disabled = true;
        try { await post('/api/timers/cancel', { id: String(t.id) }); said.textContent = ''; } catch (e) { said.textContent = e.message; x.disabled = false; }
      }, `t${t.id}`);
      x.setAttribute('aria-label', `Cancel ${t.label || 'timer'}`);
      row.append(at, text, x);
      return row;
    }));
  }
  async function loadCalendar() {
    if (!canSee('workspace')) { calendar = { events: [] }; drawDay(); return; }
    try { calendar = await api('/api/workspace/calendar?days=1'); }
    catch (e) { calendar = { events: (calendar && calendar.events) || [], error: /isn.t connected/i.test(e.message || '') ? 'off' : e.message || 'no answer' }; }
    drawDay();
  }

  // ── Everything else, folded ──
  const more = el('details', 'home-more'), inside = el('div', 'home-more-in'), brief = card('Daily brief', 'is-brief');
  more.append(el('summary', '', 'Daily brief, classes, Claude Code and connections'), inside);
  try { more.open = localStorage.getItem(OPEN_KEY) === '1'; } catch (_) { /* no storage: closed */ }
  more.addEventListener('toggle', () => { try { localStorage.setItem(OPEN_KEY, more.open ? '1' : '0'); } catch (_) { /* fine */ } });
  inside.append(brief.box, document.getElementById('dash-activity'));
  function openMore(target, focus) {
    more.open = true;
    const box = typeof target === 'string' ? inside.querySelector(target) : target;
    if (!box) return;
    box.scrollIntoView({ block: 'center', behavior: matchMedia('(prefers-reduced-motion: reduce)').matches ? 'auto' : 'smooth' });
    const at = focus ? box.querySelector(focus) : null;
    if (at) at.focus({ preventScroll: true });
    else { box.tabIndex = -1; box.focus({ preventScroll: true }); }
  }
  async function loadBrief() {
    let r = null;
    try { r = await api('/api/brief'); } catch (_) { /* said below */ }
    const b = r && r.brief, out = [];
    if (b) out.push(el('p', 'home-calm', b.title || 'Your brief'), b.intro ? el('p', 'home-answer', b.intro) : '', b.time ? el('p', 'home-sub', ago(b.time)) : '');
    else out.push(el('p', 'home-calm', !r ? 'The brief didn’t load.' : r.enabled ? 'No brief yet' : 'Briefs are off'),
      el('p', 'home-sub', !r ? 'Refresh Home to try again.' : r.enabled ? 'Morning and evening briefs arrive the first time you sit down. Write !brief in the chat to get one now.' : 'Write !brief settings in the chat to turn them on.'));
    brief.body.replaceChildren(...out);
  }

  // ── Feeds and Steam ──
  let stopSteam = null, feed = null;
  const row2 = [];
  if (appOn('videos') || appOn('holodex')) {
    const c = card('Watch', 'is-feeds');
    row2.push(c.box);
    feed = mountFeeds(c, { api, navigate, socket, onData: (d) => { feeds = d; drawNews(); } });
  }
  if (appOn('steam')) {
    const c = card('Steam', 'is-steam');
    row2.push(c.box);
    stopSteam = mountSteam(c, { api, navigate });
  }
  let openWatch = null;
  function feedTo(site) {
    if (!feed) return;
    if (openWatch) openWatch(true);
    feed.filter(site);
    hub.querySelector('.is-feeds').scrollIntoView({ block: 'center' });
  }

  /** A wide row that starts as a short preview and opens in place; the choice is remembered. */
  function fold(box, id) {
    const key = `lumi.home.open.${id}`;
    const show = (open, keep) => {
      box.classList.toggle('is-shut', !open);
      b.textContent = open ? 'Show less' : 'Show all';
      b.setAttribute('aria-expanded', String(open));
      if (keep) { try { localStorage.setItem(key, open ? '1' : '0'); } catch (_) { /* fine */ } }
    };
    const b = button('', 'btn btn-sm home-fold', () => show(box.classList.contains('is-shut'), true), `fold-${id}`);
    box.querySelector('.home-head').append(b);
    let open = false;
    try { open = localStorage.getItem(key) === '1'; } catch (_) { /* no storage: short */ }
    show(open);
    return show;
  }

  const gmail = mountMail({ api, sock, on, navigate, canSee, card, link, button, el, painter, signal, ago });

  const hubTop = mountToday({ api, sock, on, navigate, canSee, card, link, button, el, painter, signal });
  const lead = el('div', 'home-col'), pair = el('div', 'home-pair');
  if (canSee('workspace')) today.body.prepend(hubTop.month);
  pair.append(talk.box, news.box);
  lead.append(work.box, pair);
  grid.append(lead, today.box);
  const wide = [...(canSee('workspace') ? [gmail.box] : []), ...row2];
  if (canSee('workspace')) fold(gmail.box, 'gmail');
  for (const box of row2) { const show = fold(box, box.classList.contains('is-feeds') ? 'watch' : 'steam'); if (box.classList.contains('is-feeds')) openWatch = show; }
  hub.append(hubTop.now, wait.box, grid, ...wide, more);
  const drawAll = () => { drawWait(); drawWork(); drawNews(); drawDay(); };
  drawAll();
  loadDuet(); loadTalks(); loadChats(); loadCalendar(); loadBrief(); loadSources(); loadChecks(true); gmail.load(); hubTop.start();
  every(1000, hubTop.tick);
  every(600000, hubTop.refresh);
  every(60000, gmail.load);
  every(60000, loadChecks);
  every(15000, loadDuet);
  every(60000, loadTalks);
  every(30000, () => { drawAll(); drawChats(); });                                     // "3 min ago"
  every(300000, loadCalendar);
  timers.push(setInterval(() => { for (const t of clocks.querySelectorAll('[data-ends]')) t.textContent = left(Number(t.dataset.ends)); }, 1000));

  function teardown() {
    stop.abort();
    clearTimeout(soon);
    timers.forEach(clearInterval);
    for (const [s, name, fn] of listeners) s.off(name, fn);
    if (sheet) sheet.modal.close();
    if (feed) feed.stop();
    if (stopSteam) stopSteam();
    hub.remove();
  }
  return {
    /** Each status poll: who is in the chat. */
    update(s) { if (s.chat_mode !== mode) { mode = s.chat_mode; setArt(mode); } },
    /** Each change of the activity feed (web/activity.js): snapshot, approvals, and how to answer one. */
    feed(state) {
      ({ snap, approvals, decide, connected } = state);
      if (feed) feed.holodex(snap && snap.holodex);
      drawAll();
    },
    teardown,
  };
}
