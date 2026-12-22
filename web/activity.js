/* Agent Activity Feed (dashboard) and Quick Claude (a chat panel on every page).
 *
 * mountActivity(el, {api, socket, kind}) -> teardown
 *     kind 'dashboard' (default): agent activity, Claude Code, notifications, runs, timers,
 *                                 classes, Holodex
 *     kind 'quick': the Quick access drawer: screenshot shelf, file shelf, clipboard, connections
 * initQuickClaude({api, state, quick})           the bottom-right quick dock (host tabs only): Quick
 *                                                Claude plus jumps into the Quick access drawer
 *
 * Feed data: socket.io "activity_update" (modules/activity_feed.py) after "activity_join";
 * approvals: "approval_request" / "approval_resolved" / "approval_expired", answered with
 * "activity_approval" {id, decision: approve|always|decline}. Every page-supplied string is
 * set with textContent, never innerHTML.
 */

import { openWatch } from './watch_page.js';
import { injectClaudeStyles } from './claude_ui.js';
import { enableHoldDrag } from './pin_lists.js';
import * as places from './places.js';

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
.act-appr .btn { min-height:44px; min-width:44px; }
.act-appr .btn:focus-visible { outline:2px solid var(--accent); outline-offset:2px; }
.act-appr-text { flex-basis:100%; white-space:pre-wrap; font-size:13px; line-height:1.45; overflow-wrap:anywhere; }
.act-list { list-style:none; margin:0; padding:0; display:grid; gap:4px; font-size:13px; }
.act-list li { display:flex; gap:8px; justify-content:space-between; }
.act-bar { height:4px; border-radius:2px; background:var(--border); overflow:hidden; margin-top:3px; }
.act-bar i { display:block; height:100%; background:var(--accent); }
.act-k-error { color:var(--warn, #c63); } .act-k-done { color:var(--success, #3a9); }
.act-shelf { display:flex; gap:8px; overflow-x:auto; padding-bottom:4px; }
.act-shelf button { padding:0; border:1px solid var(--border); border-radius:8px; overflow:hidden; background:none;
  cursor:pointer; flex:0 0 auto; }
.act-shelf img { display:block; width:128px; height:80px; object-fit:cover; }
.act-k-attention { color:var(--warn, #e0a030); font-weight:600; }
.act-dot { display:inline-block; width:8px; height:8px; border-radius:50%; margin-right:4px; }
.act-dot.cam { background:#34c759; } .act-dot.mic { background:#ff9f0a; }
.act-form { display:flex; gap:6px; flex-wrap:wrap; align-items:center; margin-top:6px; }
.act-form input, .act-form select { padding:4px 8px; border-radius:6px; border:1px solid var(--border);
  background:transparent; color:inherit; font-size:13px; }
.act-x { background:none; border:0; color:var(--text-dim); cursor:pointer; padding:0 4px; }
.act-live { font-variant-numeric: tabular-nums; }
.act-drop { border:1px dashed var(--border); border-radius:10px; padding:10px; text-align:center; cursor:pointer; font-size:13px; }
.act-drop.over { border-color:var(--accent); background:rgba(127,127,255,.08); }
.act-list li.act-col { flex-direction:column; align-items:stretch; }
.act-scroll { max-height:220px; overflow-y:auto; }
.act-code { font-family:ui-monospace,monospace; font-size:12px; user-select:all; word-break:break-all; }
.hx-head { display:flex; align-items:center; gap:12px; flex-wrap:wrap; margin-bottom:12px; }
.hx-head h4 { margin:0; }
.hx-tabs { display:flex; gap:4px; }
.hx-tab { display:inline-flex; align-items:center; gap:6px; padding:5px 12px; border-radius:999px; border:1px solid transparent;
  background:none; color:var(--text-dim); font:inherit; font-size:13px; font-weight:600; cursor:pointer; }
.hx-tab:hover { background:var(--bg-hover); }
.hx-tab.on { color:var(--text); background:var(--bg-elev); border-color:var(--border); }
.hx-count { min-width:20px; padding:0 6px; border-radius:999px; font-size:11.5px; line-height:18px; text-align:center;
  background:var(--bg-inset); color:var(--text-dim); }
.hx-tab[data-tab="live"].on .hx-count { background:#e5484d; color:#fff; }
.hx-src { color:var(--text-mute); font-size:12px; margin-left:auto; }
.hx-groups { display:flex; gap:6px; flex-wrap:wrap; margin:-2px 0 14px; }
.hx-chip { padding:4px 12px; border-radius:999px; border:1px solid var(--border); background:none; color:var(--text-dim);
  font:inherit; font-size:12.5px; cursor:pointer; }
.hx-chip:hover { background:var(--bg-hover); color:var(--text); }
.hx-chip.on { background:var(--accent); border-color:var(--accent); color:#fff; font-weight:600; }
.hx-grid { display:grid; grid-template-columns:repeat(auto-fill, minmax(210px, 1fr)); gap:18px 14px; }
.hx-video { display:block; color:inherit; text-decoration:none; min-width:0; border-radius:10px; }
.hx-video:hover .hx-thumb img { transform:scale(1.03); }
.hx-video:hover .hx-title { color:var(--accent); }
.hx-thumb { position:relative; aspect-ratio:16/9; border-radius:10px; overflow:hidden; background:var(--bg-inset); }
.hx-thumb img { width:100%; height:100%; object-fit:cover; display:block; transition:transform .2s ease; }
.hx-thumb img.hx-thumb-avatar { object-fit:contain; padding:14%; }
.hx-topic { position:absolute; top:6px; left:6px; max-width:70%; padding:2px 7px; border-radius:5px; font-size:11px;
  background:rgba(0,0,0,.66); color:#fff; white-space:nowrap; overflow:hidden; text-overflow:ellipsis; }
.hx-badge { position:absolute; right:6px; bottom:6px; padding:2px 6px; border-radius:5px; font-size:11.5px; font-weight:600;
  background:rgba(0,0,0,.72); color:#fff; font-variant-numeric:tabular-nums; }
.hx-badge.live { background:#e5484d; }
.hx-meta { display:flex; gap:10px; margin-top:9px; align-items:flex-start; }
.hx-avatar { width:32px; height:32px; border-radius:50%; flex:0 0 auto; object-fit:cover; background:var(--bg-inset); }
.hx-avatar--blank { display:inline-flex; align-items:center; justify-content:center; font-weight:600; color:var(--text-dim); }
.hx-text { min-width:0; }
.hx-title { font-size:13.5px; font-weight:600; line-height:1.35; color:var(--text);
  display:-webkit-box; -webkit-line-clamp:2; -webkit-box-orient:vertical; overflow:hidden; }
.hx-channel { font-size:12.5px; color:var(--accent); margin-top:2px; white-space:nowrap; overflow:hidden; text-overflow:ellipsis; }
.hx-line { font-size:12px; color:var(--text-mute); margin-top:1px; }
.hx-line.live { color:#e5484d; }
.hx-empty { color:var(--text-mute); font-size:13px; padding:18px 0; text-align:center; }
.hx-all { margin-top:12px; }
.hx-more { margin-top:12px; }
.hx-watch { position:absolute; left:6px; bottom:6px; padding:5px 9px; border:0; border-radius:6px; background:rgba(0,0,0,.78);
  color:#fff; font:inherit; font-size:11.5px; font-weight:600; cursor:pointer; opacity:0; transition:opacity .15s; }
.hx-video:hover .hx-watch, .hx-watch:focus-visible { opacity:1; }
.hx-watch:hover { background:#000; }
@media (hover: none) { .hx-watch { opacity:1; } }
.hx-spin { animation:hx-spin 1s linear infinite; }
@keyframes hx-spin { to { transform:rotate(360deg); } }
@media (prefers-reduced-motion: reduce) { .hx-spin { animation:none; opacity:.5; } }
@media (prefers-reduced-motion: reduce) { .hx-thumb img { transition:none; } }
`;

function injectStyle() {
  injectClaudeStyles();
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

let _joined = 0;                 // dashboard and Quick access can both be open: leave only when both close

export function mountActivity(root, { api, socket, csrf, kind = 'dashboard' }) {
  injectStyle();
  const quick = kind === 'quick';
  const sock = socket && socket();
  root.innerHTML = '';
  const wrap = el('section', 'act');
  root.appendChild(wrap);
  const tools = el('section', 'act');      // built once: its inputs keep focus across snapshots
  root.appendChild(tools);
  let snap = null;
  let approvals = [];
  let dismissed = 0;

  const post = (path, body) => api(path, { method: 'POST', csrf: true, body });
  const mmss = (s) => {
    s = Math.max(0, Math.round(s));
    return s >= 3600 ? `${Math.floor(s / 3600)}h ${String(Math.floor(s % 3600 / 60)).padStart(2, '0')}m`
      : `${Math.floor(s / 60)}:${String(s % 60).padStart(2, '0')}`;
  };

  // ── timers ──
  const tCard = el('div', 'act-card');
  tCard.appendChild(el('h4', '', 'Timers'));
  const tList = el('ul', 'act-list');
  tCard.appendChild(tList);
  const tForm = el('div', 'act-form');
  for (const m of [5, 10, 25]) {
    const b = el('button', 'btn btn-sm', `${m} min`);
    b.onclick = () => startTimer(m, '');
    tForm.appendChild(b);
  }
  const tMin = el('input'); tMin.type = 'number'; tMin.min = '0.1'; tMin.step = '0.5'; tMin.placeholder = 'min'; tMin.style.width = '70px';
  const tLabel = el('input'); tLabel.placeholder = 'label (optional)'; tLabel.maxLength = 60;
  const tGo = el('button', 'btn btn-sm btn-primary', 'Start');
  tGo.onclick = () => { if (tMin.value) startTimer(Number(tMin.value), tLabel.value); };
  tForm.append(tMin, tLabel, tGo);
  tCard.appendChild(tForm);
  async function startTimer(minutes, label) {
    try { await post('/api/timers', { minutes, label }); tMin.value = ''; tLabel.value = ''; }
    catch (e) { flash(`Timer: ${e.message}`); }
  }
  function drawTimers() {
    tList.innerHTML = '';
    const now = Date.now() / 1000;
    for (const t of (snap && snap.timers) || []) {
      const li = el('li');
      li.appendChild(el('span', '', t.label));
      const right = el('span', 'act-live', mmss(t.ends_at - now));
      const x = el('button', 'act-x', '✕');
      x.title = 'Cancel';
      x.onclick = async () => { try { await post('/api/timers/cancel', { id: String(t.id) }); } catch (_) {} };
      right.appendChild(x);
      li.appendChild(right);
      tList.appendChild(li);
    }
    if (!tList.childNodes.length) tList.appendChild(el('li', 'act-muted', 'No timers. Or ask Lumi: "set a 10 minute timer".'));
  }

  // ── classes: due soon + calendar links ──
  const cCard = el('div', 'act-card');
  cCard.appendChild(el('h4', '', 'Classes and due dates'));
  const dueList = el('ul', 'act-list');
  cCard.appendChild(dueList);
  const feedList = el('ul', 'act-list');
  cCard.appendChild(feedList);
  const cForm = el('div', 'act-form');
  const cUrl = el('input'); cUrl.placeholder = 'Calendar link (D2L, Canvas, Google iCal: https:// or webcal://)';
  cUrl.style.flex = '1'; cUrl.type = 'password'; cUrl.autocomplete = 'off';
  const cAdd = el('button', 'btn btn-sm', 'Add link');
  cAdd.onclick = async () => {
    if (!cUrl.value.trim()) return;
    try { const r = await post('/api/calendar/feeds', { url: cUrl.value.trim() }); cUrl.value = ''; drawFeeds(r.feeds); }
    catch (e) { flash(`Calendar link: ${e.message}`); }
  };
  cForm.append(cUrl, cAdd);
  cCard.appendChild(cForm);
  cCard.appendChild(el('div', 'act-muted', 'A calendar link works like a password: Lumi keeps it on this PC and only shows its site.'));
  function drawDue() {
    dueList.innerHTML = '';
    for (const d of (snap && snap.due_soon) || []) {
      const li = el('li');
      li.appendChild(el('span', '', d.title));
      li.appendChild(el('span', 'act-muted', `due ${d.text}`));
      dueList.appendChild(li);
    }
    if (!dueList.childNodes.length) dueList.appendChild(el('li', 'act-muted', 'Nothing due in the next 7 days.'));
  }
  function drawFeeds(feeds) {
    feedList.innerHTML = '';
    for (const f of feeds || []) {
      const li = el('li');
      li.appendChild(el('span', f.ok === false ? 'act-k-error' : 'act-muted',
        `🔗 ${f.host}${f.ok === false ? ` (${f.error || 'failed'})` : ''}${f.from_env ? ' (.env)' : ''}`));
      if (!f.from_env) {
        const x = el('button', 'act-x', '✕');
        x.title = 'Remove this link';
        x.onclick = async () => { try { const r = await post('/api/calendar/feeds/remove', { id: f.id }); drawFeeds(r.feeds); } catch (_) {} };
        li.appendChild(x);
      }
      feedList.appendChild(li);
    }
  }
  api('/api/calendar/feeds').then((r) => drawFeeds(r.feeds)).catch(() => {});

  // ── Holodex: who you follow is live (modules/holodex.py) ──
  // Laid out like holodex.net: Live / Upcoming tabs over a grid of 16:9 thumbnails, each with
  // its topic and a live-time badge, then avatar, title, channel and "Live now · N watching".
  const sCard = el('div', 'act-card hx');
  const hHead = el('div', 'hx-head');
  hHead.appendChild(el('h4', '', 'Holodex'));
  const hTabs = el('div', 'hx-tabs');
  hTabs.setAttribute('role', 'tablist');
  let hTab = 'live', hAll = false;
  const tabBtn = (id, label) => {
    const b = el('button', 'hx-tab');
    b.type = 'button';
    b.setAttribute('role', 'tab');
    b.dataset.tab = id;
    b.append(document.createTextNode(label), el('span', 'hx-count', '0'));
    b.onclick = () => { hTab = id; hAll = false; drawSports(); };
    hTabs.appendChild(b);
    return b;
  };
  const tLive = tabBtn('live', 'Live'), tUp = tabBtn('upcoming', 'Upcoming');
  const hSrc = el('span', 'hx-src');
  const hRe = el('button', 'btn btn-sm btn-ghost', '↻');
  hRe.title = 'Refresh';
  hRe.setAttribute('aria-label', 'Refresh Holodex');
  hRe.onclick = async () => {
    if (hRe.disabled) return;
    hRe.disabled = true; hRe.classList.add('hx-spin');
    try {
      if (hGroup) await loadGroup(hGroup, true);
      else {
        const r = await post('/api/holodex', { action: 'refresh' });
        if (r.error) flash(`Holodex: ${r.error}`);
      }
    } catch (e) { flash(`Holodex: ${e.message}`); }
    hRe.disabled = false; hRe.classList.remove('hx-spin');
    drawSports(true);
  };
  const hSub = el('button', 'btn btn-sm btn-ghost', 'Subtitles');
  hSub.title = 'English subtitles for Japanese playing on this PC';
  hSub.onclick = () => openWatch({ api, socket });
  hHead.append(hTabs, hSrc, hSub, hRe);
  sCard.appendChild(hHead);
  // Group switcher, like Holodex's org menu: your favorites, or one whole group.
  const hGroups = el('div', 'hx-groups');
  hGroups.setAttribute('role', 'group');
  hGroups.setAttribute('aria-label', 'Show');
  sCard.appendChild(hGroups);
  let hGroup = '';
  try { hGroup = localStorage.getItem('lumi-holo-group') || ''; } catch (_) {}
  const groupData = new Map();               // org -> {at, data} | {at, error}
  async function loadGroup(org, force) {
    const hit = groupData.get(org);
    if (hit && !force && Date.now() - hit.at < 150000) return;
    groupData.set(org, { at: Date.now(), loading: true, data: hit && hit.data });
    drawSports();
    // A failed check keeps the streams already on the card and says so, with Try again.
    try { groupData.set(org, { at: Date.now(), data: await api(`/api/holodex/org?name=${encodeURIComponent(org)}${force ? '&fresh=1' : ''}`) }); }
    catch (e) { groupData.set(org, { at: Date.now(), error: e.message, data: hit && hit.data }); }
    drawSports();
  }
  function pickGroup(org) {
    hGroup = org; hAll = false;
    try { localStorage.setItem('lumi-holo-group', org); } catch (_) {}
    if (org) loadGroup(org); else drawSports();
  }
  function drawGroups(h) {
    hGroups.innerHTML = '';
    const names = shownGroups || (h.groups || []).map((g) => g.name);
    const list = [{ name: '', label: 'Favorites' }].concat(names.map((n) => ({ name: n, label: n })));
    if (hGroup && !list.some((g) => g.name === hGroup)) list.push({ name: hGroup, label: hGroup });
    for (const g of list) {
      const b = el('button', `hx-chip${g.name === hGroup ? ' on' : ''}`, g.label);
      b.type = 'button';
      b.setAttribute('aria-pressed', String(g.name === hGroup));
      b.onclick = () => pickGroup(g.name);
      hGroups.appendChild(b);
    }
  }
  const hBody = el('div', 'hx-body');
  sCard.appendChild(hBody);
  const hChans = el('ul', 'act-list');
  const hForm = el('div', 'act-form');
  const hIn = el('input'); hIn.placeholder = 'Add a channel (UC… id or YouTube link)'; hIn.style.flex = '1'; hIn.maxLength = 200;
  const hAdd = el('button', 'btn btn-sm', 'Add');
  hAdd.onclick = () => { if (hIn.value.trim()) holo({ action: 'add', channel: hIn.value.trim() }).then((ok) => { if (ok) hIn.value = ''; }); };
  hForm.append(hIn, hAdd);
  const hOrgs = el('ul', 'act-list');
  const gForm = el('div', 'act-form');
  const gIn = el('input'); gIn.placeholder = 'Add a group (start typing its name)'; gIn.style.flex = '1'; gIn.maxLength = 40;
  const gNames = el('datalist'); gNames.id = 'hx-group-names'; gIn.setAttribute('list', gNames.id);
  const gAdd = el('button', 'btn btn-sm', 'Add group');
  let shownGroups = null;                    // the chips, as last saved (null until read)
  gAdd.onclick = async () => {
    const name = gIn.value.trim();
    if (!name) { gIn.focus(); return; }
    const before = shownGroups || [];
    if (!await holo({ action: 'group_add', group: name })) return;
    gIn.value = '';
    // The server answers with Holodex's own spelling of what you typed.
    pickGroup(shownGroups.find((g) => !before.includes(g)) || shownGroups.find((g) => g.toLowerCase() === name.toLowerCase()) || hGroup);
  };
  gIn.onkeydown = (e) => { if (e.key === 'Enter') gAdd.click(); };
  hIn.onkeydown = (e) => { if (e.key === 'Enter') hAdd.click(); };
  gForm.append(gIn, gAdd, gNames);
  const hDetails = el('details', 'hx-more');
  hDetails.appendChild(el('summary', 'act-muted', 'Channels and groups'));
  hDetails.append(el('div', 'act-muted', 'Extra channels'), hChans, hForm,
    el('div', 'act-muted', 'Groups on this card'), hOrgs, gForm);
  sCard.appendChild(hDetails);
  async function holo(body) {
    try { drawHoloCfg(body ? await post('/api/holodex', body) : await api('/api/holodex')); return true; }
    catch (e) { flash(`Holodex: ${e.message}`); return false; }
  }
  function drawHoloCfg(c) {
    hChans.innerHTML = '';
    for (const id of c.channels || []) {
      const li = el('li');
      li.appendChild(el('span', 'act-code', id));
      const x = el('button', 'act-x', '✕');
      x.setAttribute('aria-label', `Remove channel ${id}`);
      x.onclick = () => holo({ action: 'remove', channel: id });
      li.appendChild(x);
      hChans.appendChild(li);
    }
    shownGroups = c.shown || c.groups || [];
    if (c.all_groups) gNames.replaceChildren(...c.all_groups.map((n) => { const o = el('option'); o.value = n; return o; }));
    if (!(c.channels || []).length) hChans.appendChild(el('li', 'act-muted', 'None.'));
    hOrgs.innerHTML = '';
    for (const o of shownGroups) {
      const li = el('li');
      li.appendChild(el('span', '', o));
      const x = el('button', 'act-x', '✕');
      x.title = `Remove ${o}`;
      x.setAttribute('aria-label', x.title);
      x.onclick = async () => { if (await holo({ action: 'group_remove', group: o }) && hGroup === o) pickGroup(''); };
      li.appendChild(x);
      hOrgs.appendChild(li);
    }
    if (!shownGroups.length) hOrgs.appendChild(el('li', 'act-muted', 'None.'));
    drawSports();
  }
  const VID = /^[0-9A-Za-z_-]{6,20}$/;
  const PHOTO = /^https:\/\/[^/]*(ggpht|googleusercontent|ytimg)\.com\//;
  const elapsed = (t) => {
    const s = Math.max(0, Math.floor(Date.now() / 1000 - t));
    const h = Math.floor(s / 3600), m = Math.floor(s % 3600 / 60), x = s % 60;
    return `${h}:${String(m).padStart(2, '0')}:${String(x).padStart(2, '0')}`;
  };
  const until = (t) => {
    const d = Math.round((t - Date.now() / 1000) / 60);
    if (d <= 0) return 'Starting soon';
    if (d < 60) return `In ${d} min`;
    const when = new Date(t * 1000);
    const day = when.toDateString() === new Date().toDateString() ? '' : `${when.toLocaleDateString([], { weekday: 'short' })} `;
    return `${day}${when.toLocaleTimeString([], { hour: 'numeric', minute: '2-digit' })}`;
  };
  const topicName = (t) => String(t || '').replace(/_/g, ' ').replace(/^./, (c) => c.toUpperCase());
  function videoCard(r, live) {
    const a = el('a', 'hx-video');
    if (r.id && VID.test(r.id)) { a.href = `https://www.youtube.com/watch?v=${r.id}`; a.target = '_blank'; a.rel = 'noopener'; }
    a.title = `${r.title}\n${r.channel}`;
    const th = el('div', 'hx-thumb');
    if (r.id && VID.test(r.id)) {
      const img = el('img'); img.src = `https://i.ytimg.com/vi/${r.id}/mqdefault.jpg`; img.alt = ''; img.loading = 'lazy';
      // No medium thumbnail yet: try the large one, then the channel avatar.
      img.onerror = () => {
        if (!img.dataset.retry) { img.dataset.retry = '1'; img.src = `https://i.ytimg.com/vi/${r.id}/hqdefault.jpg`; }
        else if (PHOTO.test(r.photo || '') && img.src !== r.photo) { img.src = r.photo; img.classList.add('hx-thumb-avatar'); }
        else img.remove();
      };
      th.appendChild(img);
    }
    if (r.topic) th.appendChild(el('span', 'hx-topic', topicName(r.topic)));
    const badge = el('span', `hx-badge${live ? ' live' : ''}`);
    const tell = () => { badge.textContent = live ? (r.start ? elapsed(r.start) : 'LIVE') : until(r.start); };
    tell(); hClocks.push(tell);
    th.appendChild(badge);
    if (live && r.id && VID.test(r.id)) {
      const watch = el('button', 'hx-watch', 'Watch with subtitles');
      watch.type = 'button';
      watch.onclick = (e) => { e.preventDefault(); e.stopPropagation(); openWatch({ api, socket, video: r }); };
      th.appendChild(watch);
    }
    a.appendChild(th);
    const meta = el('div', 'hx-meta');
    if (PHOTO.test(r.photo || '')) {
      const av = el('img', 'hx-avatar'); av.src = r.photo; av.alt = ''; av.loading = 'lazy';
      meta.appendChild(av);
    } else {
      meta.appendChild(el('span', 'hx-avatar hx-avatar--blank', (r.channel || '?').slice(0, 1)));
    }
    const text = el('div', 'hx-text');
    text.appendChild(el('div', 'hx-title', r.title));
    text.appendChild(el('div', 'hx-channel', r.channel));
    const line = el('div', `hx-line${live ? ' live' : ''}`);
    const say = () => { line.textContent = live ? `Live now${r.viewers ? ` · ${r.viewers.toLocaleString()} watching` : ''}` : `Starts ${until(r.start).replace(/^In /, 'in ')}`; };
    say(); hClocks.push(say);
    text.appendChild(line);
    meta.appendChild(text);
    a.appendChild(meta);
    return a;
  }
  // The activity feed pushes often (every agent step). Rebuilding the card each time swapped the
  // button out from under the pointer, and that click was lost. So: rebuild only when something it
  // shows changed, never while the pointer is down on it; otherwise only the times move.
  let hClocks = [], hShown = '', hPressed = false, hLate = false;
  sCard.addEventListener('pointerdown', () => { hPressed = true; });
  const hRelease = () => {
    if (!hPressed) return;
    setTimeout(() => { hPressed = false; if (hLate) { hLate = false; drawSports(); } }, 0);   // after the click
  };
  window.addEventListener('pointerup', hRelease);
  window.addEventListener('pointercancel', hRelease);
  function drawSports(force) {
    const h = snap && snap.holodex;
    const g0 = hGroup ? groupData.get(hGroup) : null;
    if (h && g0 && !g0.loading && Date.now() - g0.at > 150000) loadGroup(hGroup);      // keep a group current
    const sig = JSON.stringify([hTab, hAll, hGroup, shownGroups, h && [h.groups, h.error, h.source, h.favorites, !!h.checked],
      g0 ? [g0.error, !!g0.data, g0.data && [g0.data.live, g0.data.upcoming]] : h && [h.live, h.upcoming]]);
    if (!force && sig === hShown) { for (const f of hClocks) f(); return; }
    if (hPressed) { hLate = true; return; }
    hShown = sig; hClocks = [];
    hBody.innerHTML = '';
    if (!h) {
      hTabs.hidden = true;
      hBody.appendChild(el('div', 'act-muted', 'Sign in at holodex.net, open the account icon → Account Settings, copy your API key into .env as HOLODEX_API_KEY, then restart Lumi.'));
      return;
    }
    hTabs.hidden = false;
    drawGroups(h);
    let view = h;
    if (hGroup) {
      const g = groupData.get(hGroup);
      if (!g) { loadGroup(hGroup); return; }
      if (g.error) {
        const row = el('div', 'act-row');
        const again = el('button', 'btn btn-sm', 'Try again');
        again.onclick = () => loadGroup(hGroup, true);
        row.append(el('span', 'act-k-error', `${hGroup}: ${g.error}`), again);
        hBody.appendChild(row);
        if (!g.data) return;
      }
      if (!g.data) { hBody.appendChild(el('div', 'hx-empty', `Loading ${hGroup}…`)); return; }
      view = { ...g.data, checked: true };
    }
    const live = view.live || [], up = view.upcoming || [];
    tLive.lastChild.textContent = String(live.length);
    tUp.lastChild.textContent = String(up.length);
    for (const b of [tLive, tUp]) {
      const on = b.dataset.tab === hTab;
      b.classList.toggle('on', on);
      b.setAttribute('aria-selected', String(on));
    }
    hSrc.textContent = hGroup ? `Everyone in ${hGroup}`
      : ({ favorites: `${h.favorites} favorites`, channels: 'Your channels', orgs: 'Your saved groups' }[h.source] || '');
    if (h.error && !hGroup) hBody.appendChild(el('div', 'act-k-error', h.error));
    const rows = hTab === 'live' ? live : up;
    if (!rows.length) {
      hBody.appendChild(el('div', 'hx-empty', !view.checked ? 'Checking…'
        : hTab === 'live' ? (hGroup ? `Nobody in ${hGroup} is live right now.` : 'Nobody you follow is live right now.')
        : 'Nothing scheduled soon.'));
      return;
    }
    const LIMIT = 8;
    const grid = el('div', 'hx-grid');
    for (const r of hAll ? rows : rows.slice(0, LIMIT)) grid.appendChild(videoCard(r, hTab === 'live'));
    hBody.appendChild(grid);
    if (rows.length > LIMIT) {
      const more = el('button', 'btn btn-sm btn-ghost hx-all', hAll ? 'Show less' : `Show all ${rows.length}`);
      more.onclick = () => { hAll = !hAll; drawSports(); };
      hBody.appendChild(more);
    }
  }
  holo();

  // ── file shelf: drop files, convert, find files on this PC ──
  const fCard = el('div', 'act-card');
  fCard.appendChild(el('h4', '', 'File shelf'));
  const fDrop = el('div', 'act-drop', 'Drop files here or click to add (50 MB each)');
  const picker = el('input'); picker.type = 'file'; picker.multiple = true; picker.style.display = 'none';
  fDrop.onclick = () => picker.click();
  fDrop.ondragover = (e) => { e.preventDefault(); fDrop.classList.add('over'); };
  fDrop.ondragleave = () => fDrop.classList.remove('over');
  fDrop.ondrop = (e) => { e.preventDefault(); fDrop.classList.remove('over'); upload(e.dataTransfer.files); };
  picker.onchange = () => { upload(picker.files); picker.value = ''; };
  fCard.append(fDrop, picker);
  const fList = el('ul', 'act-list act-scroll');
  fCard.appendChild(fList);
  const picked = new Set();
  const fConv = el('div', 'act-form');
  fConv.appendChild(el('span', 'act-muted', 'Convert ticked:'));
  for (const to of ['pdf', 'png', 'jpg', 'webp', 'pages']) {
    const b = el('button', 'btn btn-sm', to === 'pages' ? 'PDF → images' : to.toUpperCase());
    b.onclick = () => shelfDo({ action: 'convert', names: [...picked], to }, (r) => `Made ${(r.made || []).join(', ')}`);
    fConv.appendChild(b);
  }
  fCard.appendChild(fConv);
  const fFind = el('div', 'act-form');
  const fq = el('input'); fq.placeholder = 'Find a file on this PC (name words)'; fq.style.flex = '1'; fq.maxLength = 100;
  const fGo = el('button', 'btn btn-sm', 'Find');
  const fRes = el('ul', 'act-list act-scroll');
  fGo.onclick = async () => {
    fRes.innerHTML = '';
    if (!fq.value.trim()) return;
    fRes.appendChild(el('li', 'act-muted', 'Searching…'));
    try {
      const r = await api(`/api/files/find?q=${encodeURIComponent(fq.value.trim())}`);
      fRes.innerHTML = '';
      for (const h of r.results || []) {
        const li = el('li');
        const left = el('div'); left.style.flex = '1';
        left.appendChild(el('span', '', h.name));
        left.appendChild(el('div', 'act-muted', h.folder));
        const k = el('button', 'btn btn-sm', 'Shelf');
        k.title = 'Copy it to the shelf';
        k.onclick = () => shelfDo({ action: 'keep', path: h.path }, () => `Copied ${h.name} to the shelf.`);
        const o = el('button', 'btn btn-sm', 'Open');
        o.onclick = () => shelfDo({ action: 'open', path: h.path }, () => `Opened ${h.name}.`);
        li.append(left, k, o);
        fRes.appendChild(li);
      }
      if (!fRes.childNodes.length) fRes.appendChild(el('li', 'act-muted', 'Nothing found.'));
    } catch (e) { fRes.innerHTML = ''; fRes.appendChild(el('li', 'act-k-error', e.message)); }
  };
  fq.onkeydown = (e) => { if (e.key === 'Enter') fGo.click(); };
  fFind.append(fq, fGo);
  fCard.append(fFind, fRes);
  async function upload(files) {
    if (!files || !files.length) return;
    const fd = new FormData();
    for (const f of files) fd.append('file', f, f.name);
    try {
      const res = await fetch('/api/shelf/upload', { method: 'POST', credentials: 'same-origin',
        headers: { 'X-CSRF-Token': (csrf && csrf()) || '' }, body: fd });
      const r = await res.json().catch(() => ({}));
      if (!res.ok) throw new Error(r.error || `HTTP ${res.status}`);
      flash(`Added ${(r.saved || []).length} file(s) to the shelf.`);
    } catch (e) { flash(`Upload failed: ${e.message}`); }
  }
  async function shelfDo(body, msg) {
    try { const r = await post('/api/shelf', body); if (msg) flash(msg(r)); return r; }
    catch (e) { flash(e.message); return null; }
  }
  function drawShelf() {
    fList.innerHTML = '';
    const files = (snap && snap.shelf && snap.shelf.files) || [];
    for (const name of [...picked]) if (!files.some((f) => f.name === name)) picked.delete(name);
    for (const f of files) {
      const li = el('li');
      const tick = el('input'); tick.type = 'checkbox'; tick.checked = picked.has(f.name);
      tick.onchange = () => { if (tick.checked) picked.add(f.name); else picked.delete(f.name); };
      const a = el('a', '', f.name);
      a.href = `/api/shelf/file/${encodeURIComponent(f.name)}`;
      a.style.flex = '1';
      const x = el('button', 'act-x', '✕'); x.title = 'Delete';
      x.onclick = () => shelfDo({ action: 'delete', name: f.name });
      li.append(tick, a, el('span', 'act-muted', `${Math.max(1, Math.round(f.size / 1024))} KB`), x);
      fList.appendChild(li);
    }
    if (!files.length) fList.appendChild(el('li', 'act-muted', 'The shelf is empty.'));
  }

  // ── clipboard history (opt-in: LUMI_CLIPBOARD_SHELF=1) ──
  const kCard = el('div', 'act-card');
  const kHead = el('div', 'act-row');
  kHead.appendChild(el('h4', '', 'Clipboard'));
  const kClear = el('button', 'btn btn-sm', 'Clear');
  kClear.onclick = () => shelfDo({ action: 'clear_clips' });
  kHead.appendChild(kClear);
  kCard.appendChild(kHead);
  const kList = el('ul', 'act-list act-scroll');
  kCard.appendChild(kList);
  function drawClips() {
    kList.innerHTML = '';
    const clips = snap && snap.shelf ? snap.shelf.clips : null;
    if (clips == null) {
      kList.appendChild(el('li', 'act-muted', 'Off. Set LUMI_CLIPBOARD_SHELF=1 in .env to keep recent copies (in memory; passwords are skipped).'));
      return;
    }
    for (const c of clips) {
      const li = el('li');
      const t = el('span', '', c.preview); t.style.flex = '1';
      const b = el('button', 'btn btn-sm', 'Copy');
      b.onclick = async () => {
        const r = await shelfDo({ action: 'clip', id: c.id });
        if (r && typeof r.text === 'string') {
          try { await navigator.clipboard.writeText(r.text); flash('Copied.'); } catch (_) { flash('The browser blocked the copy.'); }
        }
      };
      li.append(t, b);
      kList.appendChild(li);
    }
    if (!clips.length) kList.appendChild(el('li', 'act-muted', 'Nothing copied yet.'));
  }

  // ── reply to a Claude Code session ──
  let replyTo = null;
  const rCard = el('div', 'act-card');
  rCard.style.display = 'none';
  const rHead = el('h4');
  const rText = el('textarea'); rText.rows = 3; rText.maxLength = 8000; rText.style.width = '100%';
  rText.placeholder = 'Your reply; Claude Code continues the session in its folder.';
  const rForm = el('div', 'act-form');
  const rSend = el('button', 'btn btn-sm btn-primary', 'Send');
  const rCancel = el('button', 'btn btn-sm', 'Cancel');
  rCancel.onclick = () => { replyTo = null; rCard.style.display = 'none'; };
  rSend.onclick = async () => {
    if (!replyTo || !rText.value.trim()) return;
    try {
      await post('/api/claude/reply', { id: replyTo.id, text: rText.value.trim() });
      flash(`Sent to Claude Code · ${replyTo.project}`);
      rText.value = ''; replyTo = null; rCard.style.display = 'none';
    } catch (e) { flash(`Reply: ${e.message}`); }
  };
  rForm.append(rSend, rCancel);
  rCard.append(rHead, rText, rForm);
  function openReply(r) {
    replyTo = r;
    rHead.textContent = `Reply to Claude Code · ${r.project}`;
    rCard.style.display = '';
    rText.focus();
  }

  // ── connections: what is set up ──
  const nCard = el('div', 'act-card');
  const nHead = el('div', 'act-row');
  nHead.appendChild(el('h4', '', 'Connections'));
  const nRe = el('button', 'btn btn-sm', 'Check');
  nHead.appendChild(nRe);
  nCard.appendChild(nHead);
  const nList = el('ul', 'act-list');
  nCard.appendChild(nList);
  async function drawConnections() {
    nList.innerHTML = '';
    let c;
    try { c = await api('/api/connections'); } catch (e) { nList.appendChild(el('li', 'act-muted', e.message)); return; }
    const row = (ok, label, how) => {
      const li = el('li');
      li.appendChild(el('span', ok ? 'act-k-done' : 'act-muted', `${ok ? '✓' : '○'} ${label}`));
      if (!ok && how) li.appendChild(el('span', 'act-code', how));
      nList.appendChild(li);
    };
    row(c.claude_hooks, 'Claude Code hooks', 'python scripts\\install_claude_hooks.py');
    row(c.github, `GitHub CI${c.github ? ` (${(c.github_repos || []).join(', ')})` : ''}`, 'GITHUB_TOKEN=... in .env');
    row(c.notifications, 'Notification mirror', 'LUMI_MIRROR_NOTIFICATIONS=1 in .env');
    row(c.clipboard, 'Clipboard history', 'LUMI_CLIPBOARD_SHELF=1 in .env');
    row(c.calendar_links > 0, `Calendar links (${c.calendar_links})`, 'add one in Classes and due dates');
    // What this device can't do yet (lumi_platform), and features whose extra isn't installed.
    for (const reason of (c.unavailable || [])) nList.appendChild(el('li', 'act-muted', `○ ${reason}`));
    for (const x of (c.not_installed || [])) row(false, `${x.label}: not installed`, x.hint);
    const li = el('li', 'act-col');
    li.appendChild(el('span', '', 'Browser extension pairing token (extension/ folder, paste in its popup):'));
    const tok = el('span', 'act-code', '•••••• click to show');
    tok.style.cursor = 'pointer';
    tok.onclick = () => { tok.textContent = c.extension_token; };
    li.appendChild(tok);
    nList.appendChild(li);
  }
  nRe.onclick = drawConnections;
  if (quick) drawConnections();

  if (quick) {
    fCard.dataset.qa = 'files'; kCard.dataset.qa = 'clipboard'; nCard.dataset.qa = 'connections';
    tools.append(fCard, kCard, nCard);
  } else {
    const tRow = el('div', 'act-row');
    tRow.style.alignItems = 'stretch';
    for (const c of [tCard, cCard]) { c.style.flex = '1 1 260px'; tRow.appendChild(c); }
    tools.append(rCard, tRow, sCard);
  }
  function drawTools() {
    if (quick) { drawShelf(); drawClips(); } else { drawTimers(); drawDue(); drawSports(); }
  }
  drawTools();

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
    if (quick) {
      if (flashMsg) wrap.appendChild(el('div', 'act-muted', flashMsg));
      wrap.appendChild(screenshotCard());
      return;
    }
    const top = el('div', 'act-row');
    const ne = snap && snap.next_event;
    if (ne) {
      const b = el('span', 'act-badge', `📅 ${ne.text}`);
      if (ne.join && /^https:\/\//i.test(ne.join)) {
        const j = el('button', 'btn btn-sm btn-primary', 'Join');
        j.onclick = () => window.open(ne.join, '_blank', 'noopener');
        b.appendChild(j);
      }
      top.appendChild(b);
    }
    const sys = (snap && snap.system) || {};
    if ((sys.camera || []).length) {
      const d = el('span', 'act-badge'); d.appendChild(el('i', 'act-dot cam'));
      d.appendChild(document.createTextNode(`Camera: ${sys.camera.join(', ')}`)); top.appendChild(d);
    }
    if ((sys.mic || []).length) {
      const d = el('span', 'act-badge'); d.appendChild(el('i', 'act-dot mic'));
      d.appendChild(document.createTextNode(`Mic: ${sys.mic.join(', ')}`)); top.appendChild(d);
    }
    if (sys.battery) top.appendChild(el('span', 'act-badge', `${sys.battery.plugged ? '⚡' : '🔋'} ${sys.battery.percent}%`));
    for (const d of sys.bluetooth || []) top.appendChild(el('span', 'act-badge', `🎧 ${d.name} ${d.percent}%`));
    const sp = snap && snap.sports;
    if (sp) top.appendChild(el('span', 'act-badge', `🏀 ${sp.line}`));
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

    // Claude Code on this PC (modules/claude_hooks.py)
    const cc = (snap && snap.claude) || { live: [], recap: [] };
    const cl = el('div', 'act-card');
    cl.appendChild(el('h4', '', 'Claude Code'));
    const ll = el('ul', 'act-list');
    for (const s of cc.live || []) {
      const li = el('li');
      const left = el('div');
      left.appendChild(el('b', '', s.project));
      left.appendChild(el('span', s.state === 'attention' ? 'act-k-attention' : 'act-live', ` · ${s.status}`));
      if (s.prompt) left.appendChild(el('div', 'act-muted', s.prompt));
      li.appendChild(left);
      li.appendChild(el('span', 'act-muted', ago(s.started)));
      ll.appendChild(li);
    }
    if (!ll.childNodes.length) ll.appendChild(el('li', 'act-muted', 'No Claude Code session running.'));
    cl.appendChild(ll);
    if ((cc.recap || []).length) {
      cl.appendChild(el('div', 'act-muted', 'Today'));
      const rl = el('ul', 'act-list');
      for (const r of cc.recap) {
        const li = el('li');
        const left = el('div');
        left.style.flex = '1';
        left.appendChild(el('span', 'act-k-done', `${r.project}: ${(r.prompt || 'Done').slice(0, 70)}`));
        if (r.reply) left.appendChild(el('div', 'act-muted', r.reply.slice(0, 160)));
        li.appendChild(left);
        if (r.can_reply) {
          const rb2 = el('button', 'btn btn-sm', 'Reply');
          rb2.onclick = () => openReply(r);
          li.appendChild(rb2);
        }
        li.appendChild(el('span', 'act-muted', ago(r.time)));
        rl.appendChild(li);
      }
      cl.appendChild(rl);
    }
    // Only while there is something to show; how to connect it is under Quick access > Connections.
    if ((cc.live || []).length || (cc.recap || []).length) wrap.appendChild(cl);

    // approvals
    if (approvals.length) {
      const a = el('div', 'act-card');
      a.appendChild(el('h4', '', `Waiting for you (${approvals.length}) · Ctrl+Alt+Y approve, Ctrl+Alt+N deny the first`));
      for (const r of approvals) {
        const row = el('div', 'act-appr');
        row.appendChild(el('code', '', r.tool));
        // A shared-memory card is read in full: who wants to write, what, and who could read it.
        if (r.tool === 'share_memory') row.appendChild(el('div', 'act-appr-text', (r.preview || '').slice(0, 1200)));
        else row.appendChild(el('span', 'act-muted', (r.preview || '').slice(0, 140)));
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

    // GitHub Actions (modules/github_ci.py); buttons only, the model can only read
    const ci = snap && snap.ci;
    if (ci) {
      const c = el('div', 'act-card');
      c.appendChild(el('h4', '', 'GitHub Actions'));
      if (ci.error) c.appendChild(el('div', 'act-k-error', ci.error));
      const ul = el('ul', 'act-list');
      for (const r of (ci.runs || []).slice(0, 8)) {
        const li = el('li');
        const left = el('div'); left.style.flex = '1';
        const state = r.status !== 'completed' ? '⏳' : r.conclusion === 'success' ? '✅' : r.conclusion === 'failure' ? '❌' : '•';
        const a = el('a', '', `${state} ${r.name} · ${r.branch}`);
        if (/^https:\/\/github\.com\//.test(r.url)) { a.href = r.url; a.target = '_blank'; a.rel = 'noopener'; }
        left.appendChild(a);
        left.appendChild(el('div', 'act-muted', `${r.repo}${r.title ? ` · ${r.title.slice(0, 60)}` : ''}`));
        li.appendChild(left);
        if (r.status === 'completed' && r.conclusion === 'failure') {
          const b = el('button', 'btn btn-sm', 'Re-run');
          b.onclick = async () => { try { flash((await post('/api/ci', { action: 'rerun', repo: r.repo, run_id: r.id })).message); } catch (e) { flash(e.message); } };
          li.appendChild(b);
        } else if (r.status === 'completed' && r.conclusion === 'success') {
          const b = el('button', 'btn btn-sm', 'Deploy');
          b.onclick = async () => {
            if (!window.confirm(`Run the deploy workflow of ${r.repo} on ${r.branch}?`)) return;
            try { flash((await post('/api/ci', { action: 'deploy', repo: r.repo, branch: r.branch })).message); } catch (e) { flash(e.message); }
          };
          li.appendChild(b);
        }
        ul.appendChild(li);
      }
      if (!ul.childNodes.length) ul.appendChild(el('li', 'act-muted', 'No workflow runs yet.'));
      c.appendChild(ul);
      for (const p of ci.cloud || []) {
        const a = el('a', 'act-muted', `☁ Claude PR: ${p.title || p.number} (${p.repo})`);
        if (/^https:\/\/github\.com\//.test(p.url || '')) { a.href = p.url; a.target = '_blank'; a.rel = 'noopener'; }
        c.appendChild(el('div')).appendChild(a);
      }
      wrap.appendChild(c);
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
      left.appendChild(el('span', `act-k-${n.kind}`, `${n.sticky ? '📌 ' : ''}${n.title}`));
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
    const osn = snap && snap.os_notifications;
    if (osn && osn.length) {
      notes.appendChild(el('div', 'act-muted', 'From Windows'));
      const ol = el('ul', 'act-list');
      for (const n of osn) {
        const li = el('li');
        const left = el('div'); left.style.flex = '1';
        left.appendChild(el('span', '', `${n.app}: ${n.title || ''}`));
        if (n.body) left.appendChild(el('div', 'act-muted', String(n.body).slice(0, 140)));
        li.append(left, el('span', 'act-muted', ago(n.time)));
        ol.appendChild(li);
      }
      notes.appendChild(ol);
    }
    grid.appendChild(notes);

    const ses = el('div', 'act-card');
    ses.style.flex = '1 1 260px';
    ses.appendChild(el('h4', '', 'Recent agent runs'));
    const sl = el('ul', 'act-list');
    for (const s of ((snap && snap.sessions) || []).slice(0, 5)) {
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
  }

  function screenshotCard() {
    const sh = el('div', 'act-card');
    sh.dataset.qa = 'screenshots';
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
    return sh;
  }

  if (!sock) { draw(); return () => {}; }
  const onSnap = (s) => { if (s && s.type === 'activity_update') { snap = s; draw(); drawTools(); } };
  const onReq = (p) => {
    if (p && p.id && !approvals.some((a) => a.id === p.id)) {
      approvals.push({ id: String(p.id), tool: String(p.tool || ''), preview: String(p.preview || ''), can_always: !!p.can_always });
      draw();
    }
  };
  const drop = (p) => { approvals = approvals.filter((a) => a.id !== (p && p.id)); draw(); };
  const onConnect = () => { sock.emit('activity_join'); draw(); };
  _joined += 1;
  const handlers = [['activity_update', onSnap], ['approval_request', onReq], ['approval_resolved', drop],
                    ['approval_expired', drop], ['connect', onConnect], ['disconnect', draw]];
  for (const [ev, fn] of handlers) sock.on(ev, fn);
  if (sock.connected) sock.emit('activity_join');
  draw();
  const onKey = (e) => {
    if (!e.ctrlKey || !e.altKey || !approvals.length) return;
    const k = e.key.toLowerCase();
    if (k !== 'y' && k !== 'n') return;
    e.preventDefault();
    const r = approvals[0];
    sock.emit('activity_approval', { id: r.id, decision: k === 'y' ? 'approve' : 'decline' });
    approvals = approvals.filter((x) => x.id !== r.id);
    draw();
  };
  document.addEventListener('keydown', onKey);
  const tick = setInterval(() => { draw(); if (!quick) drawSports(); }, 30000);   // "x min ago", badges, live times
  const tickTimers = setInterval(() => { if (snap && (snap.timers || []).length) drawTimers(); }, 1000);
  return () => {
    clearInterval(tick);
    clearInterval(tickTimers);
    window.removeEventListener('pointerup', hRelease);
    window.removeEventListener('pointercancel', hRelease);
    document.removeEventListener('keydown', onKey);
    _joined = Math.max(0, _joined - 1);
    if (!_joined) { try { sock.emit('activity_leave'); } catch (_) {} }
    for (const [ev, fn] of handlers) sock.off(ev, fn);
  };
}

/* ── Quick dock ───────────────────────────────────────────────────── */

let _qc = null;

const DOCK_ICONS = {
  lumi: 'M12 2l2.6 6.4L21 11l-6.4 2.6L12 20l-2.6-6.4L3 11l6.4-2.6z',
  claude: 'M4 5h16v11H9l-5 4zM12 7.5v6M9 10.5h6',
  screenshots: 'M4 7h3l2-3h6l2 3h3v12H4zM12 10a3.5 3.5 0 1 0 0 7a3.5 3.5 0 1 0 0-7',
  files: 'M3 6h6l2 2h10v11H3z',
  clipboard: 'M8 4h8v3H8zM6 5H5v16h14V5h-1M8 11h8M8 15h6',
  connections: 'M9 3v5M15 3v5M6 8h12v3a6 6 0 0 1-12 0zM12 17v4',
  chat: 'M21 15a2 2 0 0 1-2 2H7l-4 4V5a2 2 0 0 1 2-2h14a2 2 0 0 1 2 2z',
  dashboard: 'M3 3h7v9H3zM14 3h7v5h-7zM14 12h7v9h-7zM3 16h7v5H3z',
  browser: 'M12 3a9 9 0 1 0 0 18a9 9 0 1 0 0-18M3 12h18M12 3a14 14 0 0 1 0 18a14 14 0 0 1 0-18',
  workspace: 'M3 4h18v17H3zM16 2v4M8 2v4M3 10h18',
  jobs: 'M3 7h18v13H3zM9 7V5a2 2 0 0 1 2-2h2a2 2 0 0 1 2 2v2M3 13h18',
  voice: 'M9 2h6v12H9zM5 10a7 7 0 0 0 14 0M12 17v5',
  settings: 'M12 9a3 3 0 1 0 0 6a3 3 0 1 0 0-6M12 2v3M12 19v3M2 12h3M19 12h3M4.9 4.9l2.1 2.1M17 17l2.1 2.1M4.9 19.1L7 17M17 7l2.1-2.1',
  more: 'M9 6l6 6-6 6',   // a chevron: > closed, turned down when open
};
function dockIcon(name) {
  const ns = 'http://www.w3.org/2000/svg';
  const svg = document.createElementNS(ns, 'svg');
  svg.setAttribute('viewBox', '0 0 24 24');
  svg.setAttribute('aria-hidden', 'true');
  const p = document.createElementNS(ns, 'path');
  p.setAttribute('d', DOCK_ICONS[name]);
  svg.appendChild(p);
  return svg;
}

export function initQuickClaude({ api, state, quick }) {
  if (_qc || !state.isLocal) return;           // host only: it runs Claude Code on this PC
  injectStyle();
  // Quick dock, Opera GX style: one angular button that opens a column of tools.
  const dock = el('nav', 'gx-dock');
  dock.setAttribute('aria-label', 'Quick dock');
  const rail = el('div', 'gx-rail');
  rail.id = 'gx-rail';
  const toggle = el('button', 'gx-main');
  toggle.type = 'button';
  toggle.title = 'Quick tools: click to open, drag to move the dock (Ctrl+Shift+O opens the drawer)';
  toggle.setAttribute('aria-label', 'Quick dock');
  toggle.setAttribute('aria-expanded', 'false');
  toggle.setAttribute('aria-controls', 'gx-rail');
  toggle.appendChild(dockIcon('lumi'));
  // The dock shows your starred places (web/places.js): pages from the sidebar and these
  // quick tools. Starred ones sit on the rail, the rest in More; hold one and drag it
  // between the rail, More and the sidebar, or use its ★ / 📌 buttons.
  const svgOf = (name) => `<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="${DOCK_ICONS[name]}"/></svg>`;
  places.register([
    ...['screenshots', 'files', 'clipboard', 'connections'].filter(() => quick).map((k) => ({
      id: k, label: k.charAt(0).toUpperCase() + k.slice(1), icon: svgOf(k), kind: 'tool', group: 'Quick tools',
      open: () => quick.open(k),
    })),
  ]);
  const btns = {};
  const moreBox = el('div', 'gx-more pin-zone');
  moreBox.dataset.zone = 'dock-more';
  moreBox.id = 'gx-more';
  moreBox.hidden = true;
  const moreBtn = el('button', 'gx-item gx-more-btn');
  moreBtn.type = 'button';
  moreBtn.setAttribute('aria-label', 'More');
  moreBtn.setAttribute('aria-controls', 'gx-more');
  moreBtn.setAttribute('aria-expanded', 'false');
  moreBtn.appendChild(dockIcon('more'));
  moreBtn.appendChild(el('span', 'gx-label', 'More'));
  const setMore = (on) => {
    moreBox.hidden = !on;
    moreBtn.setAttribute('aria-expanded', String(on));
    moreBtn.classList.toggle('on', on);
  };
  moreBtn.onclick = (e) => { e.stopPropagation(); setMore(moreBox.hidden); };
  rail.classList.add('pin-zone');
  rail.dataset.zone = 'dock-pinned';

  function placeButton(p, cls) {
    const b = el('button', cls);
    b.type = 'button';
    b.dataset.k = p.id;
    b.setAttribute('aria-label', p.label);
    b.insertAdjacentHTML('afterbegin', p.icon);
    b.appendChild(el('span', 'gx-label', p.label));
    if (p.keys && cls === 'gx-item') b.title = p.keys;
    b.onclick = () => { setDock(false); p.open(); };
    btns[p.id] = b;
    return b;
  }
  function wrap(p, cls, btnCls) {
    const w = el('div', cls);
    w.dataset.pin = p.id;
    w.dataset.label = p.label;
    w.append(placeButton(p, btnCls));     // no star buttons on the dock: drag in and out
    return w;
  }

  function drawDock() {
    const pins = places.dockPins();
    rail.innerHTML = '';
    moreBox.innerHTML = '';
    for (const k of Object.keys(btns)) delete btns[k];
    // the first tool sits next to the main button: the rail grows up from it, or down
    // when the dock has been moved to the top half of the screen (DOM order = top to bottom)
    const down = dock.classList.contains('open-down');
    rail.dataset.reverse = down ? '' : '1';
    if (!down) rail.appendChild(moreBtn);
    for (const id of (down ? pins : pins.slice().reverse())) rail.appendChild(wrap(places.get(id), 'gx-row', 'gx-item'));
    if (down) rail.appendChild(moreBtn);
    moreBox.appendChild(el('div', 'gx-more-head', 'More'));
    const grid = el('div', 'gx-more-grid');
    for (const p of places.all()) if (!pins.includes(p.id)) grid.appendChild(wrap(p, 'gx-cell', 'gx-more-item'));
    if (!grid.children.length) grid.appendChild(el('div', 'gx-more-empty', 'Drag a tool here to tuck it away'));
    moreBox.appendChild(grid);
    const foot = el('div', 'gx-more-foot');
    const reset = el('button', 'gx-more-reset', 'Reset');
    reset.type = 'button';
    reset.title = 'Default tools, and the dock back in the bottom-right corner';
    reset.onclick = (e) => { e.stopPropagation(); resetDockPlace(); places.reset('dock'); };
    foot.appendChild(reset);
    moreBox.appendChild(foot);
  }
  places.onChange(drawDock);
  drawDock();
  dock.appendChild(moreBox);
  let wasOpen = false;
  // any drag (from here or the sidebar) opens the dock and its More, so both can take it
  window.addEventListener('lumi-place-drag', (e) => {
    if (e.detail.on) {
      wasOpen = dock.classList.contains('open');
      dock.classList.add('open');
      setMore(true);
    } else if (!wasOpen && !String(places.lastDrop() || '').startsWith('dock-')) {
      dock.classList.remove('open');
      setMore(false);
    }
  });
  enableHoldDrag(dock, {
    zones: () => [...document.querySelectorAll('[data-zone]')],
    onStart: () => places.dragging(true),
    onEnd: () => places.dragging(false),
    onDrop: (id, zone, index, zoneEl) => places.drop(id, zone, index, zoneEl),
  });
  dock.append(rail, toggle);
  const setDock = (on) => {
    dock.classList.toggle('open', on);
    toggle.setAttribute('aria-expanded', String(on));
    if (!on) setMore(false);
  };
  toggle.onclick = () => setDock(!dock.classList.contains('open'));

  // Move the dock: drag its main button anywhere. It settles on the nearest side at that
  // height, and opens up (lower half) or down (upper half), toward the middle, so it stays
  // on screen. Saved on this device; Reset in its More puts it back bottom-right.
  const POS_KEY = 'lumi-dock-pos';
  let dockPos = null;                       // { side: 'left'|'right', y: 0..1 (button centre) }
  try { dockPos = JSON.parse(localStorage.getItem(POS_KEY) || 'null'); } catch (_) {}
  function placeDock() {
    const y = dockPos && typeof dockPos.y === 'number' ? dockPos.y : null;
    const down = y !== null && y < 0.5;
    const flipped = dock.classList.contains('open-down') !== down;
    dock.classList.toggle('side-left', dockPos?.side === 'left');
    dock.classList.toggle('open-down', down);
    dock.style.left = dock.style.right = dock.style.top = dock.style.bottom = '';
    if (dockPos?.side === 'left') {          // just past the sidebar, not over it
      const side = document.querySelector('aside.sidebar');
      const r = side && side.offsetParent !== null ? side.getBoundingClientRect() : null;
      const past = r && r.width && r.height > window.innerHeight / 2 ? r.right : 0;
      dock.style.left = `${Math.round(past + 20)}px`;
    }
    if (y !== null) {
      const vh = window.innerHeight, half = 26, edge = 18;
      const cy = Math.min(Math.max(y * vh, edge + half), vh - edge - half);
      if (down) dock.style.top = `${Math.round(cy - half)}px`;
      else dock.style.bottom = `${Math.round(vh - cy - half)}px`;
    }
    if (flipped) drawDock();
  }
  function resetDockPlace() {
    dockPos = null;
    try { localStorage.removeItem(POS_KEY); } catch (_) {}
    placeDock();
  }
  let mv = null;                            // { x, y, id, dx, dy, moving }
  toggle.addEventListener('pointerdown', (e) => {
    if (e.pointerType === 'mouse' && e.button !== 0) return;
    const t = toggle.getBoundingClientRect();
    mv = { x: e.clientX, y: e.clientY, id: e.pointerId, dx: e.clientX - t.left, dy: e.clientY - t.top, moving: false };
  });
  window.addEventListener('pointermove', (e) => {
    if (!mv || e.pointerId !== mv.id) return;
    if (!mv.moving) {
      if (Math.hypot(e.clientX - mv.x, e.clientY - mv.y) < 6) return;
      mv.moving = true;
      setDock(false);
      dock.classList.add('gx-moving');
      try { toggle.setPointerCapture(e.pointerId); } catch (_) {}
    }
    e.preventDefault();
    const x = Math.min(Math.max(e.clientX - mv.dx, 4), window.innerWidth - 56);
    const y = Math.min(Math.max(e.clientY - mv.dy, 4), window.innerHeight - 56);
    Object.assign(dock.style, { left: `${x}px`, top: `${y}px`, right: 'auto', bottom: 'auto' });
  });
  const endMove = (e, keep) => {
    if (!mv || e.pointerId !== mv.id) return;
    const m = mv;
    mv = null;
    if (!m.moving) return;                  // just a click: onclick opens the dock
    dock.classList.remove('gx-moving');
    if (keep) {
      const t = toggle.getBoundingClientRect();
      dockPos = { side: t.left + t.width / 2 < window.innerWidth / 2 ? 'left' : 'right',
        y: +((t.top + t.height / 2) / window.innerHeight).toFixed(4) };
      try { localStorage.setItem(POS_KEY, JSON.stringify(dockPos)); } catch (_) {}
    }
    placeDock();
    // the click that ends a move must not open the dock
    const eat = (ev) => { ev.preventDefault(); ev.stopPropagation(); };
    window.addEventListener('click', eat, { capture: true, once: true });
    setTimeout(() => window.removeEventListener('click', eat, { capture: true }), 50);
  };
  window.addEventListener('pointerup', (e) => endMove(e, true));
  window.addEventListener('pointercancel', (e) => endMove(e, false));
  window.addEventListener('resize', placeDock);
  // the sidebar collapsing or expanding moves the edge a left-side dock sits against
  const sideEl = document.querySelector('aside.sidebar');
  if (sideEl && window.ResizeObserver) new ResizeObserver(() => { if (!mv) placeDock(); }).observe(sideEl);
  placeDock();
  document.addEventListener('click', (e) => { if (!dock.contains(e.target)) setDock(false); });
  dock.addEventListener('keydown', (e) => { if (e.key === 'Escape') { setDock(false); toggle.focus(); } });
  document.body.append(dock);   // a floating button in the bottom-right corner

  // Ctrl+Shift+K used to open the Quick Claude panel; Claude now lives in the sidebar's
  // AI assistants section, so the shortcut opens that page.
  document.addEventListener('keydown', (e) => {
    if (e.ctrlKey && e.shiftKey && (e.key === 'K' || e.key === 'k')) { e.preventDefault(); location.hash = '#/claude'; }
  });
  _qc = { open: () => { location.hash = '#/claude'; } };
}
