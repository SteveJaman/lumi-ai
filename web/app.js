/* ============================================================
   Lumi web client — SPA router, chat, dashboard, memory,
   persona editor, models + providers, integrations, stream, settings,
   voice in browser, chat file uploads.
   Chat arrives over socket.io (chat_message / chat_edit / chat_reset); /api/history
   is read on entry, after a reset and every 1.5 s only while the socket is down.
   Login / register live on their own page (/login).
   ============================================================ */

import * as workspace from './workspace.js';
import * as display from './display.js';
import * as islandRemote from './island_remote.js';
import * as lumiUi from './lumi-ui.js';
import * as vtsFallback from './vts-fallback.js';
import * as notices from './notices.js';
import * as profile from './profile.js';
import * as spotify from './spotify.js';
import * as activity from './activity.js';
import * as chatCards from './chat_cards.js';
import * as wake from './wake.js';
import * as quickAccess from './quick_access.js';
import { initShell } from './ds_shell.js';
import { chooseCodingTab, renderCodingPage } from './coding_page.js';
import { openConversationAt } from './sync_page.js';
import { mountVoices } from './voices_page.js';
import { mountOwn } from './own_page.js';
import { mountCast, personaAvatar, renderLuxProfile } from './personas_page.js';
import { chooseCharactersTab, renderCharactersPage } from './characters_page.js';
import { renderStagePage } from './stage_page.js';
import { renderHotkeysSettings } from './hotkeys_page.js';
import { renderInstantControlSettings } from './instant_control_page.js';
import { renderBrowserPage } from './browser_page.js';
import { renderTasksPage, openTaskAt } from './tasks_page.js';
import { renderPcPage } from './pc_page.js';
import { openSteamAt, renderSteamPage } from './steam_page.js';
import { mountGameRoom } from './gameroom/page.js';
import { player, setupPlayer } from './media_player.js';
import { setupTogether } from './watch_together.js';
import { renderWatchBrowse } from './watch_browse.js';
import * as places from './places.js';
import * as seasonal from './seasonal_manager.js';
import { buildSeasonalCard } from './seasonal_settings.js';
import { buildSettingsSearch, reveal } from './settings_search.js';
import { appOn, renderOptionalApps, setApps } from './optional_apps.js';
import { duelCard, renderMasterDuelPage } from './master_duel_page.js';
import * as chatRail from './chat_rail.js';
import { looksLikeMarkdown, renderMarkdown } from './md.js';
import * as homeSummary from './home_summary.js';
import * as shell from './shell_revamp.js';
import { createChats } from './chats.js';
import { createSidebar } from './sidebar.js';
import { mountDuoMenu } from './duo_menu.js';

const $  = (sel, root = document) => root.querySelector(sel);
const $$ = (sel, root = document) => [...root.querySelectorAll(sel)];

const state = {
  user:    null,
  csrf:    null,
  host:    null,
  history: [],
  events:  [],
  status:  {},
  view:    'chat',
  // Set from /auth/me. Remote (tunnel) sessions get a reduced UI; the
  // server enforces the same tier independently.
  isLocal:  true,
  features: { stream: false },
  _agentToggling: false,
};

/* --------------------------------------------------------------
   Theme — light (default) / dark toggle, persisted in localStorage
   -------------------------------------------------------------- */
function savedTheme() {
  let saved = null;
  try { saved = localStorage.getItem('lumi-theme'); } catch {}
  return saved === 'light' || saved === 'dark' ? saved : null;
}

function initTheme() {
  // theme-init.js already set data-theme before first paint; this just
  // syncs the toggle button and follows OS changes until the user picks.
  applyTheme(document.documentElement.getAttribute('data-theme') || 'light');

  const mq = window.matchMedia && window.matchMedia('(prefers-color-scheme: dark)');
  mq?.addEventListener?.('change', (e) => {
    if (!savedTheme() && !window.LumiThemes?.manifest()?.defaultMode) applyTheme(e.matches ? 'dark' : 'light');
  });
  // another theme can bring another mode: keep the button right
  window.addEventListener('lumi-theme', () => applyTheme(document.documentElement.getAttribute('data-theme')));
}

function applyTheme(theme, { persist = false } = {}) {
  document.documentElement.setAttribute('data-theme', theme);
  if (persist) {
    if (window.LumiThemes?.saveMode) window.LumiThemes.saveMode(theme);
    else try { localStorage.setItem('lumi-theme', theme); } catch {}
  }
  // Mood accents are tuned per theme; re-derive for the new one.
  if (_currentMood) setAccentForMood(_currentMood);

  const btn = document.getElementById('theme-toggle');
  if (btn) {
    // Icon shows the mode you'll switch TO (GitHub/Vercel convention)
    btn.textContent = theme === 'dark' ? '☀' : '☾';
    btn.title = theme === 'dark'
      ? 'Switch to light mode'
      : 'Switch to dark mode';
  }
}

function toggleTheme() {
  const current =
    document.documentElement.getAttribute('data-theme') || 'light';
  applyTheme(current === 'light' ? 'dark' : 'light', { persist: true });
}

// Wire the toggle once the DOM has the button
document.addEventListener('click', (e) => {
  if (e.target && e.target.id === 'theme-toggle') {
    toggleTheme();
  }
});

// Game events stay in Lumi's history for the model but aren't shown in the
// chat; the server already filters them, this is the backstop.
function visibleHistory(history) {
  return (history || []).filter(m => m.source !== 'sdk_event' && !m.hidden);
}

async function api(path, { method = 'GET', body, csrf = false, signal } = {}) {
  const headers = { 'Content-Type': 'application/json' };
  if (csrf && state.csrf) headers['X-CSRF-Token'] = state.csrf;
  const res = await fetch(path, {
    method,
    headers,
    credentials: 'same-origin',
    body: body ? JSON.stringify(body) : undefined,
    signal,
  });
  let data = null;
  try { data = await res.json(); } catch { /* non-JSON */ }
  if (!res.ok) {
    const msg = (data && data.error) || `HTTP ${res.status}`;
    const err = new Error(msg);
    err.status = res.status;
    err.data = data;
    if (res.status >= 500 && !path.startsWith('/api/debug/')) {
      setTimeout(() => reportClientError({ message: `${method} ${path} failed: ${msg}`, source: 'api' }), 0);
    }
    throw err;
  }
  return data;
}

/* --------------------------------------------------------------
   Browser errors -> Dashboard -> Diagnostics (modules/diagnostics.py).
   Host only (the route isn't open to remote sessions); each distinct
   message is sent at most once every 30 s.
   -------------------------------------------------------------- */
const _reported = new Map();
let _reporting = false;
function reportClientError(info) {
  try {
    if (!state.user || !state.isLocal || _reporting) return;
    const msg = String(info.message || 'Unknown error').slice(0, 500);
    const now = Date.now();
    if (now - (_reported.get(msg) || 0) < 30000) return;
    _reported.set(msg, now);
    _reporting = true;
    api('/api/debug/client_error', { method: 'POST', csrf: true, body: { ...info, message: msg, view: state.view } })
      .catch(() => {}).finally(() => { _reporting = false; });
  } catch (_) { _reporting = false; }
}
window.addEventListener('error', (e) => reportClientError({
  message: e.message, source: e.filename, line: `${e.lineno}:${e.colno}`, stack: e.error && e.error.stack,
}));
window.addEventListener('unhandledrejection', (e) => {
  const r = e.reason || {};
  reportClientError({ message: `Unhandled promise: ${r.message || r}`, stack: r.stack });
});

display.init({ api });
islandRemote.init({ api });
workspace.init({
  $, state, api, navigate, socket: () => lumiUi.socket(),
});

/* --------------------------------------------------------------
   Fingerprinting — cheap stable hash of any JSON-able value.
   Used to skip DOM work when polled state is identical.
   -------------------------------------------------------------- */
function fingerprint(value) {
  const str = (function stable(v) {
    if (v === null) return 'null';
    if (v === undefined) return 'undefined';
    if (typeof v !== 'object') return JSON.stringify(v);
    if (Array.isArray(v)) return '[' + v.map(stable).join(',') + ']';
    return '{' + Object.keys(v).sort()
      .map(k => JSON.stringify(k) + ':' + stable(v[k])).join(',') + '}';
  })(value);

  let h = 0x811c9dc5;
  for (let i = 0; i < str.length; i++) {
    h ^= str.charCodeAt(i);
    h = (h * 0x01000193) >>> 0;
  }
  return h.toString(36) + ':' + str.length;
}

const ICONS = {
  stage:     '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><path d="M12 3l1.8 3.7 4 .6-2.9 2.8.7 4L12 12.2 8.4 14.1l.7-4-2.9-2.8 4-.6z"/><path d="M12 15v6M8 21h8"/></svg>',
  pipeline:  '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><rect x="3" y="4" width="18" height="12" rx="2"/><path d="M8 20h8M12 16v4"/><circle cx="9" cy="10" r="1"/><circle cx="15" cy="10" r="1"/></svg>',
  chat:      '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><path d="M21 15a2 2 0 0 1-2 2H7l-4 4V5a2 2 0 0 1 2-2h14a2 2 0 0 1 2 2z"/></svg>',
  chart:     '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><path d="M3 3v18h18"/><path d="M7 15l4-4 3 3 5-6"/></svg>',
  codex:  '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><rect x="3" y="4" width="18" height="16" rx="3"/><path d="M7.5 10l2.5 2-2.5 2M12.5 14.5h4"/></svg>',
  code: '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><path d="M8.5 7L3.5 12l5 5M15.5 7l5 5-5 5M13.4 5l-2.8 14"/></svg>',
  dashboard: '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><rect x="3" y="3" width="7" height="9"/><rect x="14" y="3" width="7" height="5"/><rect x="14" y="12" width="7" height="9"/><rect x="3" y="16" width="7" height="5"/></svg>',
  tasks:     '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><rect x="4" y="4" width="16" height="16" rx="3"/><path d="M8 9l2 2 4-4"/><path d="M8 15h8"/></svg>',
  cursor:    '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><path d="M5 3l14 7.5-6 1.8L10 18z"/><path d="M13 13l5 6"/></svg>',
  watch:     '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><rect x="3" y="6.5" width="18" height="13" rx="2.5"/><path d="M8 3l4 3.5L16 3M10.5 10.5l4 2.5-4 2.5z"/></svg>',
  youtube:   '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><rect x="3" y="5.5" width="18" height="13" rx="3.5"/><path d="M10.2 9.3v5.4l4.6-2.7z"/></svg>',
  twitch:    '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><path d="M5 4h15v10l-4 4h-4l-3 3v-3H5z"/><path d="M11 8.5v4M15.5 8.5v4"/></svg>',
  holodex:   '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><path d="M8.5 7.5l7.5 4.5-7.5 4.5z"/><path d="M12 2.8l8 4.6v9.2l-8 4.6-8-4.6V7.4z"/></svg>',
  steam:     '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><circle cx="15.5" cy="8.5" r="4.5"/><circle cx="15.5" cy="8.5" r="1.6"/><circle cx="7.5" cy="17" r="3"/><path d="M10.2 15.6l3-3"/></svg>',
  globe:     '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><circle cx="12" cy="12" r="9"/><path d="M3 12h18"/><path d="M12 3a14 14 0 0 1 0 18a14 14 0 0 1 0-18"/></svg>',
  voice:     '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><rect x="9" y="2" width="6" height="12" rx="3"/><path d="M5 10a7 7 0 0 0 14 0"/><path d="M12 17v5"/></svg>',
  personas:  '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><circle cx="9" cy="8" r="3.5"/><circle cx="17" cy="9" r="2.5"/><path d="M2.5 20c0-3.5 3-5.5 6.5-5.5s6.5 2 6.5 5.5"/><path d="M15.5 14.6c3 .1 6 1.7 6 4.9"/></svg>',
  persona:   '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><circle cx="12" cy="8" r="4"/><path d="M4 21c0-4 4-6 8-6s8 2 8 6"/></svg>',
  memory:    '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><path d="M12 2a4 4 0 0 0-4 4v1H7a3 3 0 0 0 0 6v1a3 3 0 0 0 3 3h1v1a3 3 0 0 0 6 0v-1h1a3 3 0 0 0 3-3v-1a3 3 0 0 0 0-6V6a4 4 0 0 0-4-4h-1V1a3 3 0 0 0-6 0z" /></svg>',
  models:    '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><rect x="3" y="3" width="18" height="18" rx="2"/><path d="M9 9h6v6H9z"/><path d="M9 1v4M15 1v4M9 19v4M15 19v4M1 9h4M1 15h4M19 9h4M19 15h4"/></svg>',
  plugs:     '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><path d="M9 2v6M15 2v6M6 8h12v3a6 6 0 0 1-12 0z"/><path d="M12 17v5"/></svg>',
  stream:    '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><circle cx="12" cy="12" r="2"/><path d="M16.24 7.76a6 6 0 0 1 0 8.49M7.76 16.24a6 6 0 0 1 0-8.49M19.07 4.93a10 10 0 0 1 0 14.14M4.93 19.07a10 10 0 0 1 0-14.14"/></svg>',
  gamepad:   '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><path d="M6 11h4M8 9v4"/><line x1="15" y1="12" x2="15.01" y2="12"/><line x1="18" y1="10" x2="18.01" y2="10"/><path d="M17.32 5H6.68a4 4 0 0 0-3.98 3.59l-.9 8.2A2.62 2.62 0 0 0 4.4 19.7c.94 0 1.8-.5 2.27-1.32L7.6 16.6a2 2 0 0 1 1.73-1h5.34a2 2 0 0 1 1.73 1l.93 1.78a2.62 2.62 0 0 0 2.27 1.32 2.62 2.62 0 0 0 2.6-2.91l-.9-8.2A4 4 0 0 0 17.32 5z"/></svg>',
  workspace: '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><rect x="3" y="4" width="18" height="18" rx="2"/><path d="M16 2v4M8 2v4M3 10h18"/></svg>',
  settings:  '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><circle cx="12" cy="12" r="3"/><path d="M19.4 15a1.65 1.65 0 0 0 .33 1.82l.06.06a2 2 0 0 1-2.83 2.83l-.06-.06a1.65 1.65 0 0 0-1.82-.33 1.65 1.65 0 0 0-1 1.51V21a2 2 0 0 1-4 0v-.09A1.65 1.65 0 0 0 9 19.4a1.65 1.65 0 0 0-1.82.33l-.06.06a2 2 0 0 1-2.83-2.83l.06-.06a1.65 1.65 0 0 0 .33-1.82 1.65 1.65 0 0 0-1.51-1H3a2 2 0 0 1 0-4h.09A1.65 1.65 0 0 0 4.6 9a1.65 1.65 0 0 0-.33-1.82l-.06-.06a2 2 0 0 1 2.83-2.83l.06.06a1.65 1.65 0 0 0 1.82.33H9a1.65 1.65 0 0 0 1-1.51V3a2 2 0 0 1 4 0v.09a1.65 1.65 0 0 0 1 1.51 1.65 1.65 0 0 0 1.82-.33l.06-.06a2 2 0 0 1 2.83 2.83l-.06.06a1.65 1.65 0 0 0-.33 1.82V9a1.65 1.65 0 0 0 1.51 1H21a2 2 0 0 1 0 4h-.09a1.65 1.65 0 0 0-1.51 1z"/></svg>',
};

/* --------------------------------------------------------------
   Auth bootstrap
   -------------------------------------------------------------- */
async function checkAuth() {
  try {
    const me = await api('/auth/me');
    state.user = me.user;
    state.csrf = me.csrf;
    state.host = me.host;
    state.isLocal = me.is_local !== false;
    state.features = me.features || { stream: false };
    setApps(state.features.apps);

    profile.init({ api, state });        // photo + name in the sidebar chip; the chip opens the profile
    showShell();
    lumiUi.initUi({ api, state });       // theme, Cloud Escalation badge, sync, drag and drop
    notices.init({ socket: lumiUi.socket() });   // Lumi's notices: inner thoughts, curiosity notes, scene changes
    spotify.init({ api, state });        // sidebar mini player while Spotify is connected (host only)
    initShell();   // design-system shell: sidebar collapse, top bar
    activity.initTools({ state, quick: quickAccess });   // Screenshots, Files, Clipboard, Connections in Apps (host only)
    if (state.isLocal) quickAccess.init({ api, socket: lumiUi.socket, csrf: () => state.csrf });

    // Refresh theme button icon now that the sidebar exists
    const t = document.documentElement.getAttribute('data-theme') || 'light';
    applyTheme(t);

    initBootLoader();                    // polls /api/status itself until finishBootLoader()
  } catch (e) {
    location.replace('/login');
  }
}

async function doLogout() {
  player.stop();
  try { await api('/auth/logout', { method: 'POST' }); } catch {}
  location.href = '/login';
}
document.addEventListener('click', (e) => {
  if (e.target.id === 'btn-logout') doLogout();
});

/* --------------------------------------------------------------
   Shell
   -------------------------------------------------------------- */
// hostOnly: hidden for remote (tunnel) sessions, whose API calls for
// these pages are refused server-side. feature: hidden unless the
// server reports that feature enabled.
// Every page. The sidebar shows the ones you pinned (places.SIDE_DEFAULT until you change it:
// press and hold a page, drag it in or out of "More"); the rest sit under More, by group.
// An item without `group` joins the one above.
const NAV = [
  { id: 'chat',         label: 'Chat',         icon: 'chat' },
  { id: 'projects',     label: 'Projects',     icon: 'workspace', hostOnly: true },
  { id: 'dashboard',    label: 'Home',         icon: 'dashboard' },
  { id: 'workspace',    label: 'Workspace',    icon: 'workspace', hostOnly: true, group: 'Workspace' },
  { id: 'tasks',        label: 'Tasks',        icon: 'tasks',     hostOnly: true },
  { id: 'pipeline',     label: 'Office', icon: 'pipeline',  hostOnly: true },
  { id: 'browser',      label: 'Live browser', icon: 'globe',     hostOnly: true },
  { id: 'pc',           label: 'PC control',   icon: 'cursor',    hostOnly: true },
  { id: 'memory',       label: 'Memory',       icon: 'memory',    hostOnly: true },
  { id: 'code',         label: 'Code',         icon: 'code',      hostOnly: true, desc: 'Claude, Codex and Lumi’s own agents, with your changes and a terminal beside them.' },
  { id: 'games',        label: 'Activities',   icon: 'gamepad',   group: 'Activities' },
  { id: 'masterduel',   label: 'Master Duel',  icon: 'gamepad',   hostOnly: true, desc: 'Community combos and counters for Yu-Gi-Oh! Master Duel.' },
  { id: 'steam',        label: 'Steam',        icon: 'steam',     hostOnly: true, app: 'steam' },
  { id: 'watch',        label: 'Watch',        icon: 'watch',     hostOnly: true },
  { id: 'youtube',      label: 'YouTube',      icon: 'youtube',   hostOnly: true, app: 'videos' },
  { id: 'twitch',       label: 'Twitch',       icon: 'twitch',    hostOnly: true, app: 'videos' },
  { id: 'holodex',      label: 'Holodex',      icon: 'holodex',   hostOnly: true, app: 'holodex' },
  { id: 'stage',        label: 'Studio',       icon: 'stage',     hostOnly: true, group: 'Studio' },
  { id: 'personas',     label: 'Characters',   icon: 'personas',  hostOnly: true, desc: 'Lumi, Lux and your own characters: who’s in the chat, their profiles and their voices.' },
  { id: 'stream',       label: 'Stream',       icon: 'stream',    hostOnly: true, feature: 'stream' },
  { id: 'settings',     label: 'Settings',     icon: 'settings',  hostOnly: true, group: 'Settings' },
  { id: 'models',       label: 'Models',       icon: 'models',    hostOnly: true },
  { id: 'integrations', label: 'Connections',  icon: 'plugs',     hostOnly: true },
  { id: 'hotkeys',      label: 'Hotkeys',      icon: 'settings',  hostOnly: true, desc: 'Change the keys Lumi listens for. Changes apply live.' },
  { id: 'instant',      label: 'Instant control', icon: 'settings', hostOnly: true, desc: 'How spoken commands like "pause" or "scroll down" behave.' },
];
// The default sidebar (places.SIDE_DEFAULT) is what most chat apps and dashboards keep in view
// (ChatGPT, Claude, DeepSeek: the chat itself; GitHub, Linear: a home dashboard; then the few
// tools used every day). Set-up pages, games and money live under More.

/* Six primary destinations (places.SIDE_DEFAULT), each owning a set of secondary views, as in
 * workshop/design/lumi-redesign: Home, Chat, Workspace, Activities, Studio, Settings. A secondary view
 * keeps its own id, route, access gate and render function; the section strip at the top of a
 * primary page lists its views. Activities is the Games route and Studio the Stage route, so old
 * links keep working. Hotkeys and Instant control are Settings tabs with their own routes: they
 * stay out of the strip (STRIP_HIDDEN) and light Settings. Personas is owned by Studio. */
const PRIMARY_OWNS = {
  dashboard: ['dashboard', 'steam', 'watch', 'youtube', 'twitch', 'holodex'],
  chat:      ['chat', 'projects'],
  workspace: ['workspace', 'tasks', 'pipeline', 'browser', 'pc', 'memory', 'code'],
  games:     ['games', 'masterduel'],
  stage:     ['stage', 'personas', 'stream'],
  settings:  ['settings', 'models', 'integrations', 'hotkeys', 'instant'],
};
const PRIMARY_LABELS = { dashboard: 'Home', chat: 'Chat', workspace: 'Workspace', games: 'Activities', stage: 'Studio', settings: 'Settings' };
// The strip names a destination's own page by what it holds, not by the destination again.
const STRIP_LABELS = { workspace: 'Overview', stage: 'Overview', settings: 'General' };
const STRIP_HIDDEN = ['games', 'masterduel', 'hotkeys', 'instant', 'projects', 'steam', 'watch', 'youtube', 'twitch', 'holodex'];   // projects open from the sidebar's own list
// A secondary page the open sidebar already reaches: one of its destinations is visible here.
let _lastPrimary = 'chat';

// The primary destination that owns `view`. A view with two owners keeps the one you came
// from when it owns it; otherwise the first owner listed (Studio, not Chat, for Personas).
function primaryOf(view) {
  if ((PRIMARY_OWNS[_lastPrimary] || []).includes(view)) return _lastPrimary;
  return Object.keys(PRIMARY_OWNS).find(p => PRIMARY_OWNS[p].includes(view)) || view;
}

// Section strip: the secondary views of the open primary destination, current one highlighted.
// Pages fill #main-content with main.innerHTML = `...`, which would wipe a strip mounted before
// them; an observer puts it back as the first child whenever a page re-renders.
let _strip = null, _stripObserver = null;
function keepStripFirst(main) {
  if (_stripObserver) return;
  const place = () => {
    shell.decorateHeader(main, state.view);
    // Under a full-bleed art header the strip sits below the art, as tabs; otherwise first.
    const hero = main.querySelector('.page > .page-header.has-banner');
    if (_strip && hero) { if (hero.nextElementSibling !== _strip) hero.after(_strip); }
    else if (_strip && main.firstElementChild !== _strip) main.prepend(_strip);
    shell.decoratePage(main, state.view, { navigate, api, canSee, icons: ICONS });
  };
  _stripObserver = new MutationObserver(place);
  seasonal.on(place);                            // a season may give a plain header its art, or take it away
  main.addEventListener('page-header', place);   // Projects swaps its header without a new page (web/chats.js)
  _stripObserver.observe(main, { childList: true });
}
/* The pages you came through, for Back. Kept here rather than in the browser's history, which
 * can lead out of the app. After a reload there is nothing to go back to, so Back opens Home. */
const _trail = [];
function remember(from, to) {
  if (from === to) return;
  if (_trail.at(-1) === to) _trail.pop();            // going back, by this button or the browser's
  else if (from) _trail.push(from);
}
/* Back, first at the top of every page but Home (the chat has it in its own header). */
function backButton() {
  const b = document.createElement('button');
  b.type = 'button';
  b.className = 'back-home';
  b.title = 'Go back';
  b.setAttribute('aria-label', 'Go back');
  b.innerHTML = '<svg viewBox="0 0 24 24" aria-hidden="true"><path d="M15 5l-7 7 7 7"/></svg>';
  b.append(Object.assign(document.createElement('span'), { textContent: 'Back' }));
  b.addEventListener('click', () => navigate(_trail.at(-1) || 'dashboard'));
  return b;
}
function mountSectionStrip(main) {
  _strip = null;
  const prim = primaryOf(state.view);
  if (!PRIMARY_OWNS[prim]) return;
  _lastPrimary = prim;
  if (state.view === 'chat') return;      // the chat fills the page and has its own Lumi / Duo / Lux bar
  const vis = visibleNav();          // in the destination's own order: its main page first
  const shown = PRIMARY_OWNS[prim].map(id => vis.find(n => n.id === id)).filter(n => n && !STRIP_HIDDEN.includes(n.id));
  if (state.view === 'dashboard') return;
  const strip = document.createElement('nav');
  strip.className = 'section-strip';
  strip.setAttribute('aria-label', `${PRIMARY_LABELS[prim] || prim} sections`);
  strip.append(backButton());
  for (const n of shown.length > 1 ? shown : []) {
    const b = document.createElement('button');
    b.type = 'button';
    b.className = 'section-strip-item' + (n.id === state.view ? ' active' : '');
    b.dataset.section = n.id;
    b.textContent = STRIP_LABELS[n.id] || (n.id !== prim && PRIMARY_LABELS[n.id]) || n.label;
    if (n.id === state.view) b.setAttribute('aria-current', 'page');
    b.addEventListener('click', () => navigate(n.id));
    strip.appendChild(b);
  }
  _strip = strip;
  main.prepend(strip);
  keepStripFirst(main);
}

/* Pages that became a tab of another one. Old links, pins and buttons still open the right tab. */
const MOVED = { claude: ['code', chooseCodingTab], codex: ['code', chooseCodingTab],
  persona: ['personas', () => chooseCharactersTab('lumi')], lux: ['personas', chooseCharactersTab],
  voice: ['personas', chooseCharactersTab] };
function movedPage(id) {
  if (!Object.hasOwn(MOVED, id)) return id;
  MOVED[id][1](id);
  return MOVED[id][0];
}
const canSee = (id) => visibleNav().some((n) => n.id === (Object.hasOwn(MOVED, id) ? MOVED[id][0] : id));

function visibleNav() {
  return NAV.filter(n =>
    (state.isLocal || !n.hostOnly) &&
    (!n.feature || state.features?.[n.feature]) && appOn(n.app));
}

function showShell() {
  $('#host-name').textContent = state.host?.name || 'Lumi';
  $('#user-name').textContent = state.user.display_name || state.user.username;
  $('#user-avatar').textContent =
    (state.user.display_name || state.user.username)
      .slice(0, 1).toUpperCase();

  // Open whichever page the URL names (e.g. a reload on #/memory).
  state.view = viewFromHash();

  places.setUser(state.user?.username);
  // An Island set to "Same as the web app" follows this choice (modules/season_sync.py); a phone's isn't taken.
  seasonal.shareWith((season) => { api('/api/ui/season', { method: 'PUT', csrf: true, body: { season } }).catch(() => {}); });
  seasonal.start(state.user?.username);
  api('/api/ui/state').then((s) => { if (s && s.season === null) seasonal.shareNow(); }).catch(() => {});      // chosen before Islands could follow
  registerPages();
  renderNav();
  mountShell();
  if (canSee('watch')) { setupPlayer({ api, navigate, socket: lumiUi.socket }); setupTogether({ api, socket: lumiUi.socket }); }

  navigate(state.view, true);
  startStatusPolling();
}

// Pages as places (web/places.js): the sidebar and its Apps panel share them.
function registerPages() {
  let group = 'General';
  const list = [];
  for (const n of NAV) {
    if (n.group) group = n.group;
    if (!visibleNav().includes(n)) continue;
    list.push({ id: n.id, label: PRIMARY_LABELS[n.id] || n.label, icon: ICONS[n.icon], kind: 'page', group,
                open: () => { location.hash = `#/${n.id}`; } });
  }
  places.register(list);
}

let _sidebar = null;
function renderNav() {
  _sidebar = _sidebar || createSidebar({
    nav: $('#nav'), view: () => state.view, viaSettings: () => state.viaSettings === state.view, canSee,
    search: () => chats.search(),
  });
  _sidebar.render();
}

// Phones (the top bar under 761 px): the nav is a drawer behind the ☰ button. Picking a
// page, tapping outside it or Escape closes it.
const NAV_DRAWER = window.matchMedia('(max-width: 760px)');
function setNavDrawer(open) {
  document.body.classList.toggle('nav-open', !!open);
  const t = document.getElementById('nav-toggle');
  if (t) {
    t.setAttribute('aria-expanded', String(!!open));
    t.setAttribute('aria-label', open ? 'Close the menu' : 'Open the menu');
  }
}
(function wireNavDrawer() {
  const t = document.getElementById('nav-toggle');
  if (!t) return;
  t.addEventListener('click', (e) => {
    e.stopPropagation();
    setNavDrawer(!document.body.classList.contains('nav-open'));
  });
  document.addEventListener('keydown', (e) => {
    if (e.key === 'Escape' && document.body.classList.contains('nav-open')) { setNavDrawer(false); t.focus(); }
  });
  document.addEventListener('click', (e) => {
    if (!document.body.classList.contains('nav-open')) return;
    const nav = document.getElementById('nav');
    if (nav && !nav.contains(e.target)) setNavDrawer(false);
  });
  NAV_DRAWER.addEventListener('change', (e) => { if (!e.matches) setNavDrawer(false); });
})();

function viewFromHash(deep = true) {
  let [id, ...rest] = (location.hash || '').replace(/^#\/?/, '').split('/');
  if (deep && id === 'steam' && rest.length) openSteamAt(rest.join('/'));           // #/steam/game/620, #/steam/specials
  if (deep && (id === 'claude' || id === 'codex') && rest[0]) openConversationAt(`${id}:${rest[0]}`);   // #/codex/<conversation>
  id = movedPage(id);
  return visibleNav().some(n => n.id === id) ? id : 'dashboard';      // no page in the address: Home
}

function navigate(view, replace = false) {
  view = movedPage(view);
  if (!visibleNav().some(n => n.id === view)) view = 'dashboard';
  remember(state.view, view);
  state.view = view;
  state.viaSettings = '';
  setNavDrawer(false);
  if (view !== 'chat') { stopChatPolling(); stopChatCards(); }
  if (view !== 'stream') stopStreamPolling();
  if (view !== 'games') stopGamePolling();
  if (view !== 'workspace') workspace.stop();
  if (view !== 'chat') resetMoodAccent();

  if (view !== 'models') {
    stopModelsTimers();
    _modelsState.routingDirty = false;
  }
  if (!replace) location.hash = `#/${view}`;
  if (_sidebar) _sidebar.mark();
  render();
}

window.addEventListener('hashchange', (e) => {
  const old = Object.hasOwn(MOVED, location.hash.replace(/^#\/?/, '').split('/')[0]);   // its page may be open already, on another tab
  const deep = /^#\/(steam|claude|codex)\/./.test(new URL(e.newURL).hash);            // the Steam page writes its own place there itself
  const view = viewFromHash(deep);
  if (old || view !== state.view || deep) navigate(view, true);
  if (old) history.replaceState(null, '', `#/${view}`);
});

/* --------------------------------------------------------------
   Boot sequence — the wake-up screen (.lumi-boot, index.html)
   --------------------------------------------------------------
   The server exposes /api/status.boot as a dict of subsystems:
     { memory, mic, tts, vts, self_model, discord }
   Each entry has { state, detail } where state is one of:
     "loading" | "ready" | "skipped" | "error"
   If the server doesn't send a boot block at all, we treat the
   app as already booted and skip the loader.

   The screen is in the page from the first paint and
   body.lumi-booting hides the SPA under it. Rules:
     - every BOOT_LABELS subsystem shows its real state; an error
       shows its detail and "continuing without <name>"
     - Skip appears after 3 s; after 20 s "Taking longer than
       usual…" (Skip stays), so it never blocks the SPA
     - /api/status failing BOOT_OFFLINE_AFTER times in a row shows
       "Can't reach Lumi", the error and Retry; polling stops
       until Retry (no endless spinner)
     - once every subsystem has settled it leaves by itself: the
       sisters drop off the bottom, climb back up fighting and break
       the glass (chase/ending.js); the SPA, painted behind it, shows
       through. Skip plays that too; a click or key during it goes
       straight in.
       What failed to start is said in a notice in the app
     - no art, no canvas or reduced motion: a plain backdrop or one
       still picture, and the same handoff without the ending
   -------------------------------------------------------------- */
document.documentElement.setAttribute('data-boot-js', '');   // theme-init.js watchdog: app.js is alive

const BOOT_POLL_MS = 700;
const BOOT_SKIP_AFTER_MS = 3000;
const BOOT_SLOW_AFTER_MS = 20000;
const BOOT_OFFLINE_AFTER = 3;          // consecutive /api/status failures
const BOOT_THEME_WAIT_MS = 1500;
const BOOT_CHASE_WAIT_MS = 500;
const BOOT_EXIT_MS = 320;              // .lumi-boot--exit's fade in style.css

// Settings, Appearance, Wake-up screen (on unless you turn it off; this browser only). theme-init.js reads it before the first paint.
const INTRO_KEY = 'lumi-intro';
const introOn = () => !document.documentElement.hasAttribute('data-no-intro');

// The picture on the wake-up screen. Imported on the side: if it can't load, the app still starts.
const chase = introOn() ? import('./chase/chase.js').catch(() => null) : Promise.resolve(null);

const _bootState = {
  ready: false,
  pollTimer: null,
  timers: [],
  inFlight: false,
  skipShown: false,
  startedAt: 0,
  failures: 0,
  offline: false,
  complete: false,
  failed: [],
};

const BOOT_LABELS = {
  memory:     'memory',
  mic:        'microphone',
  tts:        'voice',
  vts:        'avatar',
  //  discord:    'discord',
};

const BOOT_STATE_LABEL = {
  ready:   'ready',
  loading: '…',
  skipped: 'skipped',
  error:   'failed',
};

const MOOD_ACCENTS = {
  happy:     { color: '#f0883e', glow: '240, 136, 62'  },
  delighted: { color: '#f0883e', glow: '240, 136, 62'  },
  excited:   { color: '#f778ba', glow: '247, 120, 186' },
  laughing:  { color: '#f778ba', glow: '247, 120, 186' },
  amused:    { color: '#f0a030', glow: '240, 160, 48'  },
  sad:       { color: '#7db8ef', glow: '125, 184, 239' },
  unhappy:   { color: '#7db8ef', glow: '125, 184, 239' },
  angry:     { color: '#f87373', glow: '248, 115, 115' },
  frustrated:{ color: '#f87373', glow: '248, 115, 115' },
  confused:  { color: '#a78ce0', glow: '167, 140, 224' },
  uncertain: { color: '#a78ce0', glow: '167, 140, 224' },
  surprised: { color: '#7ad4dc', glow: '122, 212, 220' },
  calm:      { color: '#7ee0d4', glow: '126, 224, 212' },
  satisfied: { color: '#7ee0d4', glow: '126, 224, 212' },
  proud:     { color: '#7ee0d4', glow: '126, 224, 212' },
  grateful:  { color: '#7ee0d4', glow: '126, 224, 212' },
};

const MOOD_EMOJI = {
  happy:     '😊',
  delighted: '✨',
  excited:   '⭐',
  laughing:  '😄',
  amused:    '🙂',
  sad:       '🌧️',
  unhappy:   '☁️',
  angry:     '🔥',
  frustrated:'😤',
  confused:  '💭',
  uncertain: '🤔',
  surprised: '😲',
  calm:      '🌙',
  satisfied: '😌',
  proud:     '💪',
  grateful:  '💗',
};


let _moodResetTimer = null;
let _currentMood = null;

const bootEl = (part) => document.querySelector(part ? `.lumi-boot__${part}` : '.lumi-boot');
const bootStill = () => !!window.matchMedia?.('(prefers-reduced-motion: reduce)').matches;
const bootWait = (ms) => new Promise(r => setTimeout(r, ms));

function initBootLoader() {
  const root = bootEl();
  const stepsEl = bootEl('steps');
  if (!root || !stepsEl) {                     // no wake-up screen on this page: just show the app
    _bootState.ready = true;
    document.body.classList.remove('lumi-booting');
    return;
  }
  _bootState.startedAt = Date.now();

  stepsEl.replaceChildren(...Object.entries(BOOT_LABELS).map(([key, label]) => {
    const li = document.createElement('li');
    li.className = 'lumi-boot__step';
    li.dataset.subsystem = key;
    li.dataset.state = 'loading';
    li.innerHTML = '<span class="lumi-boot__dot" aria-hidden="true"></span>' +
      '<span class="lumi-boot__label"></span><span class="lumi-boot__state">…</span>' +
      '<span class="lumi-boot__detail" hidden></span>';
    li.querySelector('.lumi-boot__label').textContent = label;
    return li;
  }));

  bootEl('skip').addEventListener('click', () => finishBootLoader({ crash: true }));
  bootEl('retry').addEventListener('click', () => retryBoot());

  _bootState.timers.push(setTimeout(showBootSkip, BOOT_SKIP_AFTER_MS));
  _bootState.timers.push(setTimeout(() => {
    if (_bootState.ready || _bootState.complete || _bootState.offline) return;
    setBootNote('Taking longer than usual… You can skip ahead; anything not ready yet keeps starting in the background.');
    showBootSkip();
  }, BOOT_SLOW_AFTER_MS));

  root.focus({ preventScroll: true });       // focus lives in the loader until the handoff
  startBootPolling();
}

function startBootPolling() {
  clearInterval(_bootState.pollTimer);
  _bootState.pollTimer = setInterval(pollBootStatus, BOOT_POLL_MS);
  pollBootStatus();
}

function showBootSkip() {
  if (_bootState.ready || _bootState.complete) return;
  _bootState.skipShown = true;
  bootEl('skip').hidden = false;
}

function setBootNote(text, kind = '') {
  const note = bootEl('note');
  if (!note) return;
  note.textContent = text || '';
  note.dataset.kind = kind;
  note.hidden = !text;
}

function setBootTitle(text) {
  const t = bootEl('title');
  if (t) t.textContent = text;
}

function updateBloomFromBoot(boot) {
  if (!boot) {
    // No boot block from the server: already up.
    finishBootLoader({ crash: true });
    return;
  }

  const stepsEl = bootEl('steps');
  for (const [key, label] of Object.entries(BOOT_LABELS)) {
    const li = stepsEl?.querySelector(`[data-subsystem="${key}"]`);
    if (!li) continue;
    const s = boot[key] || { state: 'loading', detail: '' };
    if (li.dataset.state === s.state && li.dataset.detail === (s.detail || '')) continue;
    li.dataset.state = s.state;
    li.dataset.detail = s.detail || '';
    li.querySelector('.lumi-boot__state').textContent = BOOT_STATE_LABEL[s.state] || s.state;
    li.title = s.detail || '';
    const detail = li.querySelector('.lumi-boot__detail');
    if (s.state === 'error') {
      // Say what failed and that Lumi carries on, instead of a bare red dot.
      detail.textContent = `continuing without ${label}${s.detail ? `: ${s.detail}` : ''}`;
      detail.hidden = false;
      li.tabIndex = 0;
    } else {
      detail.hidden = true;
      li.removeAttribute('tabindex');
    }
  }

  const keys = Object.keys(BOOT_LABELS);
  const done = keys.filter(k => {
    const s = boot[k] || {};
    return s.state === 'ready' || s.state === 'skipped' || s.state === 'error';
  }).length;

  // Everything settled: straight into the app.
  if (done === keys.length && !_bootState.complete && !_bootState.ready) {
    _bootState.complete = true;
    clearInterval(_bootState.pollTimer);
    _bootState.pollTimer = null;
    _bootState.failed = keys.filter(k => boot[k]?.state === 'error');
    setBootTitle(_bootState.failed.length ? 'Ready, with a few things missing' : 'Ready');
    setBootNote('');
    finishBootLoader({ crash: true });
  }
}

async function pollBootStatus() {
  if (_bootState.ready || _bootState.offline || _bootState.inFlight) return;
  _bootState.inFlight = true;
  let res;
  try {
    res = await api('/api/status');
  } catch (e) {
    // A blip while the server is busy starting up is normal; several in a row is not.
    _bootState.failures += 1;
    if (_bootState.failures >= BOOT_OFFLINE_AFTER && !_bootState.ready) bootOffline(e);
    return;
  } finally {
    _bootState.inFlight = false;
  }
  _bootState.failures = 0;
  if (_bootState.ready) return;
  state.status = res;

  // Sidebar status pills update from the same payload
  updateStatusPills(res.boot || null);
  updateBloomFromBoot(res.boot || null);
}

function bootOffline(err) {
  _bootState.offline = true;
  clearInterval(_bootState.pollTimer);
  _bootState.pollTimer = null;
  bootEl().dataset.phase = 'offline';
  chase.then((c) => c?.pause());             // nothing is happening, so nobody runs
  setBootTitle("Can't reach Lumi");
  console.warn('Lumi did not answer:', err?.message || err);
  setBootNote("She isn't answering. Check that Lumi is running on the PC, then try again.", 'error');
  bootEl('retry').hidden = false;
  showBootSkip();
  bootEl('retry').focus({ preventScroll: true });
}

function retryBoot() {
  _bootState.offline = false;
  _bootState.failures = 0;
  bootEl().dataset.phase = '';
  chase.then((c) => c?.resume());
  bootEl('retry').hidden = true;
  setBootTitle('Waking up…');
  setBootNote('');
  bootEl().focus({ preventScroll: true });
  startBootPolling();
}

// The theme engine sets data-theme-ready once its stylesheet has loaded
// (or failed): wait for it, briefly, so the SPA doesn't appear unthemed.
function themeSettled(maxMs) {
  if (!window.LumiThemes || document.documentElement.dataset.themeReady) return Promise.resolve();
  return new Promise((resolve) => {
    const t = setTimeout(resolve, maxMs);
    window.addEventListener('lumi-theme-ready', () => { clearTimeout(t); resolve(); }, { once: true });
  });
}

// Two frames (the SPA has painted); a timer stands in when the tab is hidden.
function nextPaint() {
  return Promise.race([
    new Promise(r => requestAnimationFrame(() => requestAnimationFrame(r))),
    bootWait(120),
  ]);
}

function focusSpa() {
  // The first one you can see: some are in the page but hidden (a folded sidebar's links).
  const target = [...document.querySelectorAll(
    '#main-content textarea, #main-content input, #main-content button, .nav-item.active')]
    .find((el) => !el.disabled && el.getClientRects().length) || document.getElementById('main-content');
  target?.focus?.({ preventScroll: true });
}

function finishBootLoader({ crash = false } = {}) {
  if (_bootState.ready) return;
  _bootState.ready = true;

  clearInterval(_bootState.pollTimer);
  _bootState.pollTimer = null;
  _bootState.timers.forEach(clearTimeout);
  _bootState.timers = [];

  // Populate pills right away so they aren't blank once the
  // loader finishes.
  updateStatusPills(state.status?.boot || null);
  handOffFromBoot(crash && introOn());
}

async function handOffFromBoot(crash) {
  const root = bootEl();
  const still = bootStill();
  let broke = false;                                      // the glass is gone: nothing left to fade
  const themed = themeSettled(BOOT_THEME_WAIT_MS);
  const reveal = () => themed.then(() => document.body.classList.remove('lumi-booting'));   // the SPA, already rendered, under the loader
  if (root) {
    root.focus({ preventScroll: true });                  // not on a button that is about to go
    root.dataset.phase = 'leaving';
    root.querySelectorAll('button').forEach(b => { b.disabled = true; });
    if (crash) {                                          // resolves at once when there's nothing to play
      const scene = await Promise.race([chase, bootWait(BOOT_CHASE_WAIT_MS)]);
      const hurry = (e) => { if (!e.repeat) scene?.hurry(); };
      const listen = setTimeout(() => ['pointerdown', 'keydown'].forEach((t) => window.addEventListener(t, hurry)), 60);   // not the press that skipped
      broke = await scene?.crash(reveal).catch(() => false);
      clearTimeout(listen);
      ['pointerdown', 'keydown'].forEach((t) => window.removeEventListener(t, hurry));
    }
  }
  await reveal();
  await nextPaint();
  if (root) {
    root.classList.add('lumi-boot--exit');
    if (!still && !broke && introOn()) await bootWait(BOOT_EXIT_MS);
    root.remove();
  }
  if (introOn() || document.activeElement === document.body) focusSpa();      // without the screen you may already be typing
  const failed = _bootState.failed.map(k => BOOT_LABELS[k] + (state.status?.boot?.[k]?.detail ? ` (${state.status.boot[k].detail})` : ''));
  if (failed.length) lumiUi.toast(`Started without: ${failed.join(', ')}`, { kind: 'error', ms: 9000 });
}

const OLLAMA_CHECK_MS = 60000;
function updateStatusPills(boot) {
  const map = { vts: 'dot-vts', mic: 'dot-mic' };

  for (const [key, id] of Object.entries(map)) {
    const el = document.getElementById(id);
    if (!el) continue;
    const st = (boot && boot[key] && boot[key].state) || null;
    el.className = 'dot' + (
      st === 'ready'   ? ' ok'  :
      st === 'error'   ? ' err' :
      st === 'loading' ? ' warn' :
      st === 'skipped' ? ''     :
      ''
    );
  }

  // Ollama: derived from whether the models endpoint responds.
  const ollamaEl = document.getElementById('dot-ollama');
  if (ollamaEl) {
    if (!document.hidden && Date.now() - Number(ollamaEl.dataset.checked || 0) > OLLAMA_CHECK_MS) {
      ollamaEl.dataset.checked = String(Date.now());
      api('/api/models').then(() => {
        ollamaEl.className = 'dot ok';
      }).catch(() => {
        ollamaEl.className = 'dot err';
      });
    }
  }
}

/* --------------------------------------------------------------
   Mood-reactive accent — applied on the chat page only
   -------------------------------------------------------------- */
function applyMoodAccent(tags) {
  if (state.view !== 'chat') return;
  if (!tags || !tags.length) return;

  const tag = tags[tags.length - 1].toLowerCase();
  const mood = MOOD_ACCENTS[tag];

  if (!mood) return;
  if (_currentMood === tag) return;

  _currentMood = tag;
  setAccentForMood(tag);

  const chip = document.getElementById('mood-chip');
  const emoji = document.getElementById('mood-emoji');
  const label = document.getElementById('mood-label');
  if (chip && emoji && label) {
    emoji.textContent = MOOD_EMOJI[tag] || '🌙';
    label.textContent = tag;
    chip.title = `Lumi seems ${tag}`;
    // Restart the pop so a mood *change* is as visible as the first one.
    chip.classList.remove('active', 'leaving');
    void chip.offsetWidth;
    chip.classList.add('active');
  }

  clearTimeout(_moodResetTimer);
  _moodResetTimer = setTimeout(resetMoodAccent, 8000);
}

// Mood colours are bright pastels picked for the dark theme. On the
// light theme they're mixed toward the text colour so the accent still
// reads as text/borders on white.
function setAccentForMood(tag) {
  const mood = MOOD_ACCENTS[tag];
  if (!mood) return;
  const root = document.documentElement;
  // Design-system themes keep their own accent (buttons are drawn on it); the mood
  // colour goes to --mood-accent for the mood chip only.
  if (root.hasAttribute('data-ds')) {
    root.style.removeProperty('--accent');
    root.style.removeProperty('--accent-bg');
    root.style.setProperty('--mood-accent', mood.color);
    return;
  }
  const light = root.getAttribute('data-theme') !== 'dark';
  root.style.setProperty('--accent', light
    ? `color-mix(in srgb, ${mood.color} 55%, #1E2A2E)`
    : mood.color);
  root.style.setProperty('--accent-bg',
    `rgba(${mood.glow}, ${light ? 0.20 : 0.12})`);
}

function resetMoodAccent() {
  _currentMood = null;
  // Drop the inline overrides so the active theme's own accent applies.
  document.documentElement.style.removeProperty('--accent');
  document.documentElement.style.removeProperty('--accent-bg');
  document.documentElement.style.removeProperty('--mood-accent');
  clearTimeout(_moodResetTimer);
  const chip = document.getElementById('mood-chip');
  if (!chip || !chip.classList.contains('active')) return;
  // Fade out, then hide — unless a new mood re-activated it meanwhile.
  chip.classList.add('leaving');
  const onEnd = (e) => {
    if (e.target !== chip) return;   // ignore the emoji's own animation
    chip.removeEventListener('animationend', onEnd);
    if (chip.classList.contains('leaving')) {
      chip.classList.remove('active', 'leaving');
    }
  };
  chip.addEventListener('animationend', onEnd);
}

/* --------------------------------------------------------------
   Status polling
   -------------------------------------------------------------- */
const _statusFp = { value: null };

/* Lumi stopped or restarting: say so instead of leaving the last lights and "Lumi is here" up. */
const GONE_AFTER = 2;                 // one missed answer is only a blip
let _missed = 0;
function setGone(gone) {
  let note = document.getElementById('lumi-gone');
  if (!note) {
    if (!gone) return;
    note = document.createElement('div');
    note.id = 'lumi-gone';
    note.className = 'lumi-gone';
    note.setAttribute('role', 'status');
    document.body.appendChild(note);
  }
  if (note.hidden === !gone && note.textContent) return;
  note.hidden = !gone;
  note.textContent = gone ? 'Lumi isn’t answering. Trying again…' : '';
  const ollama = document.getElementById('dot-ollama');
  if (ollama) delete ollama.dataset.checked;                       // look again when she's back
  if (!gone) return;
  for (const id of ['dot-vts', 'dot-mic', 'dot-ollama']) {
    const dot = document.getElementById(id);
    if (dot) dot.className = 'dot';
  }
  const sub = document.getElementById('dash-greeting')?.nextElementSibling;
  if (sub) sub.textContent = 'Lumi isn’t answering right now.';
}

async function startStatusPolling() {
  const tick = async () => {
    try {
      const s = await api('/api/status');
      state.status = s;
      _missed = 0;
      setGone(false);

      // Sidebar pills react to boot state on every poll
      if (s.boot) updateStatusPills(s.boot);
      if (_chatRail) _chatRail.update(s);
      if (_duoMenu) _duoMenu.follow(s.duo_talk);
      if (_home) { _home.update(s); greetWho(s); }

      const uiSlice = {
        thinking_level: s.thinking_level || null,
        ai_thinking: !!s.ai_thinking,
        ai_speaking: !!s.ai_speaking,
        host_name:   s.host?.name || null,
      };
      const fp = fingerprint(uiSlice);
      if (fp !== _statusFp.value) {
        _statusFp.value = fp;
        updateThinkingChip();
      }
      applyRuntime(s.runtime);               // the same trail the Island shows (modules/runtime_state.py)
      // Cheap, and its answer depends on history as well as status,
      // so run it every tick rather than only when status changes.
      updateTypingIndicator();
    } catch (e) {
      if (!e?.status && (_missed += 1) >= GONE_AFTER) setGone(true);     // no answer at all (a refusal has a status)
    }
    setTimeout(tick, 2000);
  };
  tick();
}

// What she is doing right now (modules/runtime_state.py): the real trail of stages, shared with the Island.
// A message older than the last one shown is dropped; a finished trail leaves LINGER_S after the backend's
// own finished_at (server clock); nothing here is timed or animated to look busy.
const RUNTIME_LINGER_S = 6;
const RUNTIME_WHO = { lumi: 'Lumi', shadow: 'Lux' };
let _runtimeSeq = -1, _runtimeTimer = null;

function applyRuntime(rt) {
  const box = $('#activity');
  clearTimeout(_runtimeTimer);
  if (!rt || typeof rt.seq !== 'number') { _runtimeSeq = -1; if (box) box.hidden = true; return; }
  if (rt.seq < _runtimeSeq) return;                                     // stale
  _runtimeSeq = rt.seq;
  if (!box) return;
  const show = !!(rt.active && rt.stages && rt.stages.length);
  box.hidden = !show;
  if (!show) return;
  const who = RUNTIME_WHO[rt.character] || rt.character || '';
  box.innerHTML = (who ? `<span class="act-who">${escapeHtml(who)}</span>` : '') +
    rt.stages.map((st, i) => {
      const last = i === rt.stages.length - 1;
      const end = ['complete', 'error', 'cancelled'].includes(st.id);
      const extra = st.id === 'inference' && rt.model ? ` · ${rt.model}` : (st.detail && !end ? ` · ${st.detail}` : '');
      return `<span class="act-step${last && !end ? ' now' : ''}${end ? ' end-' + st.id : ''}"` +
             `${last ? ' aria-current="step"' : ''}>${escapeHtml(st.label + extra)}</span>`;
    }).join('<span class="act-arrow" aria-hidden="true">→</span>');
  if (rt.outcome && rt.finished_at && !rt.speaking && !rt.approval) {
    const left = (rt.finished_at + RUNTIME_LINGER_S - rt.now) * 1000;
    _runtimeTimer = setTimeout(() => applyRuntime(null), Math.max(0, left));
  }
}

function runtimeSummary(rt) {
  if (!rt || !rt.active || !rt.stages || !rt.stages.length) return 'idle';
  return rt.stages[rt.stages.length - 1].label.toLowerCase();
}

// How hard Lumi thinks (modules/thinking_level.py): one click moves to the next level.
const THINKING_LEVELS = ['low', 'medium', 'high'];
const THINKING_INFO = {
  low:    { icon: '⚡', help: 'Low: fastest replies; photos get a quick read.' },
  medium: { icon: '🧠', help: 'Medium: the usual balance of speed and care.' },
  high:   { icon: '🔬', help: 'High: puzzles, math and photos get the Professor model with thinking on (slower).' },
};

function updateThinkingChip() {
  const chip = $('#think-chip');
  if (!chip) return;
  const lv = THINKING_LEVELS.includes(state.status.thinking_level) ? state.status.thinking_level : 'medium';
  const info = THINKING_INFO[lv];
  chip.textContent = `${info.icon} Thinking: ${lv[0].toUpperCase()}${lv.slice(1)}`;
  chip.dataset.level = lv;
  chip.title = `${info.help} Click for ${THINKING_LEVELS[(THINKING_LEVELS.indexOf(lv) + 1) % 3]}.`;
}

async function cycleThinkingLevel() {
  const chip = $('#think-chip');
  if (!chip || chip.disabled) return;
  const cur = chip.dataset.level || 'medium';
  const next = THINKING_LEVELS[(THINKING_LEVELS.indexOf(cur) + 1) % 3];
  chip.disabled = true;
  try {
    const res = await api('/api/thinking', { method: 'POST', body: { level: next }, csrf: true });
    state.status.thinking_level = res.level;
    _statusFp.value = null;
    updateThinkingChip();
  } catch (e) {
    console.warn('thinking level failed', e);
    chip.textContent = 'couldn’t change it';
    setTimeout(updateThinkingChip, 1500);
  } finally {
    chip.disabled = false;
  }
}

// ── Your chats (modules/chats.py, web/chats.js) ──────────────────
// The sidebar list, the bar over the open chat, the agent team's panel and the Projects page.
const chats = createChats({
  api, openModal, navigate,
  view: () => state.view,
  onOpened: () => {                       // another chat is open: its messages, who's in it
    resetOlder();
    _chatFp = null;
    if (state.view !== 'chat') return;
    refreshHistory();
    loadDuo();
  },
  focusInput: () => setTimeout(() => { const i = $('#chat-input'); if (i) i.focus(); }, 120),
});
function mountShell() {
  chats.mountSidebar();
  chats.listen(lumiUi.socket());
}

let _thinkingBubbleEl = null;
// Fingerprint of the newest history entry at the moment the current
// thinking spell began (undefined = not thinking). A reply has landed
// once the newest entry is an assistant message that differs from it.
// Anchoring on content rather than history length keeps working when
// the 100-message window is full and the length stops growing.
let _thinkingAnchor = undefined;

function updateTypingIndicator() {
  const isThinking = !!state.status.ai_thinking;
  // Who is writing: the server names her (thinking_speaker: "shadow" = Lux, "lumi"); an old
  // server without it falls back to the chat switch.
  const thinkLux = (state.status.thinking_speaker || '') === 'shadow'
    || (!state.status.thinking_speaker && chatMode === 'shadow');
  const lastMsg = state.history[state.history.length - 1] || null;
  const lastFp = lastMsg ? fingerprint(lastMsg) : null;

  if (!isThinking) _thinkingAnchor = undefined;
  else if (_thinkingAnchor === undefined) _thinkingAnchor = lastFp;

  const replied = isThinking && lastMsg && lastMsg.role === 'assistant'
    && lastFp !== _thinkingAnchor;

  const scroll = $('#chat-scroll');
  const want = !!scroll && isThinking && !replied;

  if (_thinkingBubbleEl && want && _thinkingBubbleEl.dataset.who !== (thinkLux ? 'shadow' : 'lumi')) {
    _thinkingBubbleEl.remove();           // the other sister took over: redraw with her face and name
    _thinkingBubbleEl = null;
  }
  if (_thinkingBubbleEl && (!want || _thinkingBubbleEl.parentNode !== scroll)) {
    _thinkingBubbleEl.remove();
    _thinkingBubbleEl = null;
  }
  if (!want) return;

  const wasAtBottom =
    (scroll.scrollHeight - scroll.scrollTop - scroll.clientHeight) < 80;

  if (_thinkingBubbleEl) {
    // Keep it below any message that arrived while thinking.
    if (scroll.lastElementChild !== _thinkingBubbleEl) {
      scroll.appendChild(_thinkingBubbleEl);
      if (wasAtBottom) scroll.scrollTop = scroll.scrollHeight;
    }
    return;
  }

  const div = document.createElement('div');
  div.className = 'msg assistant thinking-msg' + (thinkLux ? ' from-shadow' : '');
  div.dataset.who = thinkLux ? 'shadow' : 'lumi';

  const avatar = document.createElement('div');
  avatar.className = 'msg-avatar';
  const img = document.createElement('img');
  img.src = thinkLux ? '/web/Lux.png' : '/web/Lumi-avatar.png';
  img.alt = '';
  img.onerror = () => { img.remove(); avatar.textContent = '◆'; };
  avatar.appendChild(img);
  div.appendChild(avatar);

  const body = document.createElement('div');
  body.className = 'msg-body';
  const name = document.createElement('div');
  name.className = 'msg-name';
  name.textContent = thinkLux ? 'Lux' : 'Lumi';
  body.appendChild(name);
  const bubble = document.createElement('div');
  bubble.className = 'msg-bubble thinking-bubble';
  bubble.innerHTML = `
    <i class="msg-tail" aria-hidden="true"></i>
    <span class="dot-pulse">
      <span></span><span></span><span></span>
    </span>
  `;
  body.appendChild(bubble);
  div.appendChild(body);
  scroll.appendChild(div);

  _thinkingBubbleEl = div;
  if (wasAtBottom) scroll.scrollTop = scroll.scrollHeight;
}


/* --------------------------------------------------------------
   View dispatcher
   -------------------------------------------------------------- */
let _stopActivity = null;      // the dashboard's activity feed listeners
let _pageTeardown = null;     // set by pages that hold sockets/timers (Pipeline)

// In the chat, the quick dock sits at the right end of the chip row (which keeps room for it),
// whatever the row's height or place (chips wrap, the wake pill comes and goes).
let _chatFootObserved = null;
const _chatFootRO = typeof ResizeObserver === 'function' ? new ResizeObserver(() => placeChatFoot()) : null;
function placeChatFoot() {
  const st = state.view === 'chat' ? document.querySelector('.chat-status') : null;
  if (_chatFootRO && st !== _chatFootObserved) {
    _chatFootRO.disconnect();
    // the row's own size, and everything that moves it: the message box below it, the view
    if (st) [st, document.querySelector('.chat-input'), $('#chat-run'), $('#main-content')].forEach((n) => n && _chatFootRO.observe(n));
    _chatFootObserved = st;
  }
  const run = $('#chat-run');                             // the round buttons float just above the message box,
  const input = document.querySelector('.chat-input');
  const box = run && run.offsetHeight ? run : input;      // or the team's panel over it
  const r = box && box.getBoundingClientRect();
  // the message box says if it's at the foot of the page: a long message pushes the panel over it far up
  const h = r && window.innerHeight - (input || box).getBoundingClientRect().bottom < 260 ? Math.round(window.innerHeight - r.top + 10) : 0;
  if (h > 0) document.body.style.setProperty('--chat-foot', `${h}px`);
  else document.body.style.removeProperty('--chat-foot');
}
window.addEventListener('resize', () => placeChatFoot());

function render() {
  requestAnimationFrame(() => requestAnimationFrame(placeChatFoot));
  const main = $('#main-content');
  if (_pageTeardown) { try { _pageTeardown(); } catch (_) {} _pageTeardown = null; }
  main.innerHTML = '';
  document.body.classList.toggle('view-claude', state.view === 'code');   // the page replaces the floating panel
  document.body.classList.toggle('view-chat', state.view === 'chat');       // the quick dock moves above Send
  mountSectionStrip(main);
  keepStripFirst(main);           // also gives each page header its banner
  switch (state.view) {
    case 'chat':         return renderChatView(main);
    case 'dashboard':    return renderDashboard(main);
    case 'code':         return renderCodingPage(main, { api, openChat: async (id) => { await chats.open(id); navigate('chat'); }, setTeardown: fn => { _pageTeardown = fn; } });
    case 'workspace':    return workspace.renderWorkspace(main);
    case 'pipeline':     return renderPipeline(main);
    case 'games':        return renderGames(main);
    case 'masterduel':   return renderMasterDuelPage(main, { api, setTeardown: fn => { _pageTeardown = fn; }, changed: on => setApps({ ...(state.features?.apps || {}), master_duel: on }) });
    case 'memory':       return renderMemory(main);
    case 'personas':     return renderCharactersPage(main, characterTabs());
    case 'projects':     return chats.renderProjects(main);
    case 'stage':        return renderStagePage(main, { api, csrf: () => state.csrf || '', setTeardown: fn => { _pageTeardown = fn; } });
    case 'browser':      return renderBrowserPage(main, { api, setTeardown: fn => { _pageTeardown = fn; } });
    case 'tasks':        return renderTasksPage(main, { api, setTeardown: fn => { _pageTeardown = fn; } });
    case 'pc':           return renderPcPage(main, { api, setTeardown: fn => { _pageTeardown = fn; } });
    case 'watch':
    case 'youtube':
    case 'twitch':
    case 'holodex':      return renderWatchBrowse(main, { site: state.view, api, navigate, socket: lumiUi.socket, setTeardown: fn => { _pageTeardown = fn; } });
    case 'steam':        return renderSteamPage(main, { api, setTeardown: fn => { _pageTeardown = fn; } });
    case 'models':       return renderModels(main);
    case 'integrations': return renderIntegrations(main);
    case 'stream':       return renderStream(main);
    case 'settings':     return renderSettings(main);
    case 'hotkeys':
    case 'instant':      _settingsState.activeTab = state.view; return renderSettings(main);
    default: {
      const box = document.createElement('div');
      box.className = 'page';
      const msg = document.createElement('div');
      msg.className = 'integration-empty';
      msg.textContent = 'Lumi has no page here. Pick one from Apps, or go Home from the logo.';
      box.appendChild(msg);
      main.appendChild(box);
    }
  }
}

/* --------------------------------------------------------------
   Modals — shared shell for every dialog.
   Dialogs stack instead of wiping each other, Escape closes the
   topmost one, and onClose always runs exactly once, however the
   dialog was dismissed.
   -------------------------------------------------------------- */
const _modalStack = [];

function openModal({ title = '', wide = false, onClose = null } = {}) {
  const overlay = document.createElement('div');
  overlay.className = 'modal-overlay';

  const card = document.createElement('div');
  card.className = 'modal-card' + (wide ? ' modal-wide' : '');
  card.setAttribute('role', 'dialog');
  card.setAttribute('aria-modal', 'true');
  card.tabIndex = -1;

  const header = document.createElement('div');
  header.className = 'modal-header';
  const titleEl = document.createElement('div');
  titleEl.className = 'modal-title';
  titleEl.textContent = title;
  const closeBtn = document.createElement('button');
  closeBtn.className = 'modal-close';
  closeBtn.textContent = '×';
  closeBtn.setAttribute('aria-label', 'Close');
  header.appendChild(titleEl);
  header.appendChild(closeBtn);
  card.appendChild(header);
  overlay.appendChild(card);

  const prevFocus = document.activeElement;
  let closed = false;
  const modal = {
    overlay,
    card,
    close() {
      if (closed) return;
      closed = true;
      overlay.remove();
      const i = _modalStack.indexOf(modal);
      if (i !== -1) _modalStack.splice(i, 1);
      if (prevFocus && prevFocus.isConnected) prevFocus.focus?.();
      if (onClose) onClose();
    },
  };

  closeBtn.addEventListener('click', () => modal.close());

  // Only a click that both starts and ends on the backdrop dismisses —
  // dragging a text selection out of a field shouldn't close the dialog.
  let downOnBackdrop = false;
  overlay.addEventListener('mousedown', (e) => {
    downOnBackdrop = e.target === overlay;
  });
  overlay.addEventListener('click', (e) => {
    if (e.target === overlay && downOnBackdrop) modal.close();
  });

  _modalStack.push(modal);
  document.body.appendChild(overlay);
  card.focus();
  return modal;
}

document.addEventListener('keydown', (e) => {
  if (e.key !== 'Escape' || !_modalStack.length) return;
  e.preventDefault();
  _modalStack[_modalStack.length - 1].close();
});

/* ==============================================================
   CHAT
   ============================================================== */
let _chatPollTimer = null;
let _chatFp = null;
let _chatRenderedCount = 0;

// "Load older messages" (modules/chat_archive.py): pages from the archive, drawn above the
// live window (state.history, the last 100). Messages that slide out of the window move here
// once you've loaded older ones, so nothing goes missing between the two.
let _older = [];
let _olderDone = false;
let _olderBusy = false;
let _olderChannel = null;

function resetOlder() {
  _older = [];
  _olderDone = false;
  _olderChannel = chats.activeId();
}

function oldestArchiveId() {
  const first = _older.length ? _older[0] : state.history[0];
  return first && first.archive_id ? first.archive_id : null;
}

// Keep what slid off the front of the window (only once older pages are showing).
function keepSlidOff(prev, next) {
  if (!_older.length || !prev.length) return;
  const firstNext = next.length && next[0].archive_id ? next[0].archive_id : Infinity;
  const have = new Set(_older.map(m => m.archive_id));
  for (const m of prev) {
    if (m.archive_id && m.archive_id < firstNext && !have.has(m.archive_id)) _older.push(m);
  }
}

async function loadOlderMessages() {
  const before = oldestArchiveId();
  if (_olderBusy || _olderDone || !before) return;
  _olderBusy = true;
  const btn = $('#chat-load-older');
  if (btn) { btn.disabled = true; btn.textContent = 'Loading…'; }
  try {
    const res = await api(`/api/history/older?before_id=${before}&limit=50`);
    const page = visibleHistory(res.history);
    if (!_older.length) _olderChannel = chats.activeId();
    _older = page.concat(_older);
    _olderDone = !res.has_more;
    const scroll = $('#chat-scroll');
    const fromBottom = scroll ? scroll.scrollHeight - scroll.scrollTop : 0;
    renderChat({ keepFromBottom: fromBottom });
  } catch {
    if (btn) { btn.disabled = false; btn.textContent = 'Couldn’t load. Try again'; }
  } finally {
    _olderBusy = false;
  }
}

function buildLoadOlder() {
  const btn = document.createElement('button');
  btn.type = 'button';
  btn.id = 'chat-load-older';
  btn.className = 'chat-load-older';
  btn.textContent = 'Load older messages';
  btn.addEventListener('click', loadOlderMessages);
  return btn;
}

const _chatAttachments = [];

const _MAX_UPLOAD_BYTES = 25 * 1024 * 1024;

// Stateful chat cards (v1.2, web/chat_cards.js): approvals, agent tasks, timers, screen looks.
let _chatCards = null;

function startChatCards() {
  if (_chatCards || !state.isLocal) return;
  _chatCards = chatCards.mount({ socket: lumiUi.socket, scroll: () => $('#chat-scroll'), api });
}

// Wake word pill (v1.3, web/wake.js): "Say 'Hey Lumi'" / "Listening..." in the chat status row.
let _wake = null;
function startWake() {
  if (_wake) _wake.destroy();
  _wake = wake.mount({ api, socket: lumiUi.socket, host: document.querySelector('.chat-status') });
}

function stopChatCards() {
  if (_chatCards) { _chatCards.destroy(); _chatCards = null; }
}

function startChatPolling() {
  stopChatPolling();
  startChatCards();
  startWake();
  _chatFp = null;
  _chatRenderedCount = 0;
  listenForChat();
  refreshHistory();
  // Only while the socket is down: then the chat comes from the server's pushes.
  _chatPollTimer = setInterval(() => { if (!chatPushLive()) refreshHistory(); }, 1500);
}

/* Chat over the socket (modules/socketIO.py _on_history): chat_message, chat_edit (a reply
   streaming in) and chat_reset. Each message carries its archive_id, which is how a push is
   matched to what's drawn; anything that doesn't fit falls back to one /api/history read. */
let _chatSock = null;

function chatPushLive() {
  return !!(_chatSock && _chatSock.connected);
}

function listenForChat() {
  if (_chatSock) return;
  const sock = lumiUi.socket();
  if (!sock) return;
  _chatSock = sock;
  sock.on('chat_message', (d) => onChatPush(d && d.message, false));
  sock.on('chat_edit', (d) => onChatPush(d && d.message, true));
  sock.on('chat_reset', () => { if (state.view === 'chat') { _chatFp = null; refreshHistory(); } });
  sock.on('runtime_state', applyRuntime);
  sock.on('disconnect', () => applyRuntime(null));                  // a backend that is gone shows no trail
  sock.on('connect', () => { if (state.view === 'chat') refreshHistory(); });   // missed pushes while away
}

function onChatPush(msg, isEdit) {
  if (state.view !== 'chat' || !msg) return;
  if (!visibleHistory([msg]).length) return;
  const id = msg.archive_id;
  if (!id || _chatRenderedCount !== state.history.length) { refreshHistory(); return; }
  const at = state.history.findIndex(m => m.archive_id === id);
  if (at >= 0) {
    if (!isEdit) return;                              // already drawn
    state.history[at] = msg;
    _chatFp = fingerprint(state.history);
    if (at === state.history.length - 1) patchLastMessage(msg); else renderChat();
    return;
  }
  // Your own message, drawn the moment you sent it: the pushed copy takes its place.
  if (msg.role === 'user') {
    const mine = state.history.findIndex(m => !m.archive_id && m.role === 'user' && m.content === msg.content);
    if (mine >= 0) { state.history[mine] = msg; _chatFp = fingerprint(state.history); return; }
  }
  const prevLen = state.history.length;
  state.history.push(msg);
  _chatFp = fingerprint(state.history);
  appendNewMessages(state.history, prevLen);
  if (state.history.length > 150) { _chatFp = null; refreshHistory(); }   // back to the last 100
}

// Her avatar in the chat while VTube Studio is down (web/vts-fallback.js).
let _stopVtsFallback = null;
function startVtsFallback() {
  if (_stopVtsFallback) _stopVtsFallback();
  const wrap = document.querySelector('.chat-scroll-wrap');
  _stopVtsFallback = wrap ? vtsFallback.start(wrap, { socket: lumiUi.socket() }) : null;
}

function stopChatPolling() {
  if (_wake) { _wake.destroy(); _wake = null; }
  if (_stopVtsFallback) { _stopVtsFallback(); _stopVtsFallback = null; }
  if (_chatPollTimer) {
    clearInterval(_chatPollTimer);
    _chatPollTimer = null;
  }
}

async function refreshHistory() {
  if (state.view !== 'chat') return;
  try {
    const res = await api('/api/history?limit=100');
    const next = visibleHistory(res.history);

    const nextFp = fingerprint(next);
    if (nextFp === _chatFp) return;

    const prev = state.history;
    const prevLen = prev.length;

    const inSync = _chatRenderedCount === prevLen;
    const canAppend =
      inSync &&
      prevLen <= next.length &&
      fingerprint(next.slice(0, prevLen)) === fingerprint(prev);
    // A streaming reply edits the newest entry in place — same length,
    // everything before it unchanged. Patch that one bubble instead of
    // redrawing (and re-animating) the whole conversation.
    const canPatchLast =
      !canAppend && inSync &&
      prevLen > 0 && next.length === prevLen &&
      fingerprint(next.slice(0, -1)) === fingerprint(prev.slice(0, -1));

    keepSlidOff(prev, next);
    state.history = next;
    _chatFp = nextFp;

    if (canAppend) {
      appendNewMessages(next, prevLen);
    } else if (canPatchLast) {
      patchLastMessage(next[next.length - 1]);
    } else {
      renderChat();
    }
  } catch {
    // Next tick retries.
  }
}

function isChatAtBottom(scroll) {
  return (scroll.scrollHeight - scroll.scrollTop - scroll.clientHeight) < 80;
}

function scrollChatToBottom(scroll, smooth = false) {
  scroll.scrollTo({ top: scroll.scrollHeight, behavior: smooth ? 'smooth' : 'auto' });
}

// "↓ Latest" button: visible whenever the reader has scrolled away from
// the bottom; says "New messages" if something arrived meanwhile.
let _chatUnseen = 0;

function updateJumpButton() {
  const scroll = $('#chat-scroll');
  const btn = $('#chat-jump');
  if (!scroll || !btn) return;
  const atBottom = isChatAtBottom(scroll);
  if (atBottom) _chatUnseen = 0;
  btn.classList.toggle('is-away', atBottom);
  btn.tabIndex = atBottom ? -1 : 0;
  btn.classList.toggle('has-new', _chatUnseen > 0);
  btn.textContent = _chatUnseen > 0 ? '↓ New messages' : '↓ Latest';
}

function appendNewMessages(fullHistory, fromIndex) {
  const scroll = $('#chat-scroll');
  if (!scroll) return;

  const wasAtBottom = isChatAtBottom(scroll);

  for (let i = fromIndex; i < fullHistory.length; i++) {
    renderChatMessage(fullHistory[i], scroll);
  }
  _chatRenderedCount = fullHistory.length;
  scroll.closest('.chat-wrap')?.classList.toggle('is-empty', !fullHistory.length);
  if (_chatCards) _chatCards.decorate();

  // Instant, not smooth: a smooth follow would briefly read as
  // "scrolled away" and flash the jump button on every message.
  if (wasAtBottom) scrollChatToBottom(scroll);
  else _chatUnseen += fullHistory.length - fromIndex;
  syncMoodFromLatest();
  updateTypingIndicator();
  updateJumpButton();
}

function patchLastMessage(msg) {
  const scroll = $('#chat-scroll');
  if (!scroll) return;
  const rendered = scroll.querySelectorAll('.msg:not(.thinking-msg)');
  const old = rendered[rendered.length - 1];
  if (!old) { renderChat(); return; }

  const wasAtBottom = isChatAtBottom(scroll);
  old.replaceWith(buildChatMessage(msg, { animate: false }));
  if (_chatCards) _chatCards.decorate();
  if (wasAtBottom) scrollChatToBottom(scroll);
  syncMoodFromLatest();
  updateTypingIndicator();
  updateJumpButton();
}

// Who is in the chat (modules/duo.py): Lumi, both of them, or Lux alone. The bar
// only shows where /api/stage does (the host, on this PC).
const DUO_PLACEHOLDERS = {
  lumi: 'Message Lumi',
  duo: 'Message Lumi and Lux',
  shadow: 'Message Lux',
};

let chatMode = 'lumi';            // who's in the chat (lumi / duo / shadow / a persona id): the typing face follows it
const PERSONAS = new Map();       // your own personas (modules/personas.py), by id: name, colour
async function loadPersonas() {
  try {
    const res = await api('/api/personas');
    PERSONAS.clear();
    (res.personas || []).filter((p) => !p.builtin).forEach((p) => PERSONAS.set(p.id, p));
    return res;
  } catch (_) { return null; }
}
function drawPersonaButtons(active) {
  const seg = $('#duo-bar .duo-seg');
  if (!seg) return;
  seg.querySelectorAll('[data-persona]').forEach((b) => b.remove());
  for (const p of PERSONAS.values()) {
    const b = document.createElement('button');
    b.type = 'button';
    b.dataset.persona = p.id;
    b.textContent = p.name;
    b.style.setProperty('--persona', p.color || '#9d8cff');
    b.setAttribute('aria-pressed', String(active === p.id));
    b.addEventListener('click', () => setPersona(p.id));
    seg.append(b);
  }
}
async function setPersona(id) {
  try {
    const res = await api('/api/personas/active', { method: 'POST', body: { id }, csrf: true });
    await loadDuo(res);
  } catch (e) {
    const note = $('#duo-note');
    if (note) note.textContent = (e && e.message) || 'Couldn’t switch';
  }
}
function drawDuoBar(shadow, personaMode) {
  const bar = $('#duo-bar');
  if (!bar || !shadow) return;
  const custom = personaMode && PERSONAS.has(personaMode) ? PERSONAS.get(personaMode) : null;
  if (custom) shadow = { ...shadow, mode: 'lumi' };
  chatMode = custom ? custom.id : shadow.mode;
  // Lux's slot in the VTube Studio fallback (web/vts-fallback.js) follows who's in the chat.
  window.dispatchEvent(new CustomEvent('lumi:chatmode', { detail: { mode: custom ? 'lumi' : shadow.mode } }));
  drawPersonaButtons(chatMode);
  bar.hidden = false;
  bar.dataset.mode = shadow.mode;
  bar.querySelectorAll('[data-mode]').forEach((b) => b.setAttribute('aria-pressed', String(!custom && b.dataset.mode === shadow.mode)));
  $('#duo-note').textContent = '';
  $('#duo-talk').hidden = $('#duo-switch').hidden = shadow.mode !== 'duo';
  if (shadow.mode !== 'duo' && _duoMenu) _duoMenu.close();
  fitComposer();
}

// The message box follows the open chat: a group has its members in the bar on top, so the switch
// steps aside, and with Agent team on the box says who will do the work.
function fitComposer() {
  const bar = $('#duo-bar'), input = $('#chat-input');
  if (!bar || !input) return;
  const c = chats.active() || {};
  const group = c.kind === 'group';
  bar.querySelector('.duo-seg').hidden = group;
  bar.classList.toggle('is-group', group);
  const custom = PERSONAS.get(chatMode);
  input.placeholder = chats.teamOn() ? 'Give the agent team a job'
    : group ? `Message ${c.members.map((m) => m.name).join(', ')}`
    : custom ? `Message ${custom.name}` : (DUO_PLACEHOLDERS[chatMode] || DUO_PLACEHOLDERS.lumi);
}
window.addEventListener('lumi:chat', fitComposer);

async function loadDuo(known) {
  const res = known || await loadPersonas();
  if (known) { PERSONAS.clear(); (known.personas || []).filter((p) => !p.builtin).forEach((p) => PERSONAS.set(p.id, p)); }
  try {
    const st = await api('/api/stage');
    drawDuoBar(st.shadow, res && res.active);
    if (_duoMenu) _duoMenu.update(st.duo);
  } catch (_) { const bar = $('#duo-bar'); if (bar) bar.hidden = true; }
}

async function setDuo(body) {
  try {
    if (body.mode) { await setPersona(body.mode); return; }   // also turns your persona off
    drawDuoBar((await api('/api/stage/shadow', { method: 'POST', body, csrf: true })).stage.shadow, chatMode);
  } catch (e) {
    const note = $('#duo-note');
    if (note) note.textContent = (e && e.message) || 'Couldn’t switch';
  }
}

let _duoMenu = null;              // "Pick a topic" (web/duo_menu.js)
async function setupDuoBar() {
  const bar = $('#duo-bar');
  if (!bar) return;
  bar.querySelectorAll('[data-mode]').forEach((b) => b.addEventListener('click', () => setDuo({ mode: b.dataset.mode })));
  _duoMenu = mountDuoMenu({ button: $('#duo-talk'), toggle: $('#duo-switch'), input: $('#chat-input'), api, note: $('#duo-note') });
  await loadDuo();
  // Your personas' names and colours arrive after the first draw: redraw their lines.
  if (state.history.some((m) => m.speaker && m.speaker !== 'shadow')) renderChat();
}

/* The hero banner and right rail around the chat (web/chat_rail.js); the default theme shows
   them, other themes hide them. They follow the chat's Lumi / Duo / Lux switch. */
let _chatRail = null;
let _stopSeason = null;           // Home's seasonal art button listens while Home is open
let _home = null;                 // Home's cards while Home is open (web/home_summary.js)
const _castNames = {};           // your personas by id, from Home's character picker
// Home's greeting line names who is in the chat (Lumi / Duo / Lux), kept current by the status tick.
function greetWho(st) {
  const sub = document.getElementById('dash-greeting')?.nextElementSibling;
  if (!sub || !st) return;
  const mode = st.chat_mode;
  const name = _castNames[mode] || (mode === 'shadow' ? 'Lux' : 'Lumi');
  sub.textContent = mode === 'duo' ? 'Lumi and Lux are here.' : `${name} is here.`;
  const face = document.querySelector('.dashboard-page .hn-face');
  const art = `/web/art/chibi-${mode === 'duo' ? 'duo' : mode === 'shadow' ? 'lux' : 'lumi'}.webp`;
  if (face && face.getAttribute('src') !== art) face.src = art;
}
function mountChatExtras(main) {
  const page = main.querySelector('.page');
  const wrap = main.querySelector('.chat-wrap');
  if (!page || !wrap) return;
  page.classList.add('chat-page');
  const title = document.createElement('h1');      // the page's name for a screen reader; the header shows the chat's own
  title.className = 'sr-only';
  title.textContent = 'Chat';
  page.prepend(title);
  const hero = chatRail.mountHero(wrap, { hostName: state.host?.name || '' });
  const rail = chatRail.mountRail(page, {
    icons: ICONS, navigate,
    canSee,
    socket: () => lumiUi.socket(),
  });
  rail.update(state.status || {});
  _chatRail = rail;
  const stop = chatRail.followMode((m) => { hero.setMode(m); rail.setMode(m); });
  const prev = _pageTeardown;
  _pageTeardown = () => { stop(); hero.teardown(); rail.teardown(); if (_chatRail === rail) _chatRail = null; if (prev) prev(); };
}

async function renderChatView(main) {
  main.innerHTML = `
    <div class="page">
      <div class="chat-wrap">

        <!-- Blurred video loop + stars, behind everything -->
        <div class="chat-bg" aria-hidden="true">
          <div class="chat-bg-stars"></div>
          <div class="chat-bg-stars-2"></div>
          <div class="chat-bg-rising">
            <span></span><span></span><span></span><span></span><span></span>
            <span></span><span></span><span></span><span></span><span></span>
            <span></span><span></span><span></span><span></span><span></span>
            <span></span><span></span><span></span><span></span><span></span>
          </div>
          <div class="chat-bg-mood"></div>
        </div>

        <header class="cx-head" id="chat-head"><div class="cx-head-tools"></div></header>
        <div class="chat-scroll-wrap">
          <div class="chat-scroll" id="chat-scroll" aria-live="polite"></div>
          <button class="chat-jump is-away" id="chat-jump" type="button"
                  title="Scroll to the newest message">↓ Latest</button>
        </div>

        <section class="cx-run" id="chat-run" aria-label="Agent team" hidden></section>
        <div class="chat-status">
        <div class="duo-bar" id="duo-bar" hidden>
          <div class="duo-seg" role="group" aria-label="Who is in the chat">
            <button type="button" data-mode="lumi">Lumi</button>
            <button type="button" data-mode="duo">Duo</button>
            <button type="button" data-mode="shadow">Lux</button>
          </div>
          <span class="duo-note" id="duo-note" role="status"></span>
          <button type="button" class="duo-switch" id="duo-switch" role="switch" aria-checked="true" hidden><i aria-hidden="true"></i>Talk to each other</button>
          <button type="button" class="duo-talk" id="duo-talk">Pick a topic</button>
        </div>
          <div class="activity" id="activity" role="status" aria-live="polite" hidden></div>
          <button class="mode-chip" id="tts-toggle"
                  title="Toggle voice playback in this tab">🔇 Voice: OFF</button>
          <button class="mode-chip" id="mic-toggle"
                  title="Hold to record a voice message">🎤 Hold to talk</button>
          <button class="mode-chip think-chip" id="think-chip" type="button"
                  title="How hard Lumi thinks">🧠 Thinking: Medium</button>
          <span class="grow"></span>
          <span class="mood-chip" id="mood-chip" title="Lumi's current mood">
            <span class="mood-emoji" id="mood-emoji">🌙</span>
            <span id="mood-label">calm</span>
          </span>
        </div>
        <div class="chat-attachments" id="chat-attachments"></div>
        <div class="chat-input">
          <button class="chat-attach-btn" id="chat-attach"
                  title="Attach a file (PDF, DOCX, text, image)">📎</button>
          <input type="file" id="chat-file-input" hidden multiple
                 accept=".pdf,.docx,.doc,.txt,.md,.json,.yaml,.yml,.csv,.log,.png,.jpg,.jpeg,.gif,.webp,.bmp">
          <button class="chat-attach-btn chat-sticker-btn" id="chat-sticker" type="button"
                  title="Add a sticker" aria-haspopup="true" aria-expanded="false">
            <img src="/web/stickers/happy.webp" alt="Stickers"></button>
          <div class="sticker-picker" id="sticker-picker" role="menu" hidden></div>
          <textarea id="chat-input" rows="1"
            placeholder="Message Lumi" title="Enter sends, Shift+Enter starts a new line"></textarea>
          <button class="btn btn-primary" id="chat-send">Send</button>
        </div>
      </div>
    </div>
  `;


  setupDuoBar();
  mountChatExtras(main);
  updateThinkingChip();
  updateTypingIndicator();

  try {
    const res = await api('/api/history?limit=100');
    state.history = visibleHistory(res.history);
  } catch {}
  renderChat();
  $('#chat-head').prepend(backButton());
  chats.mountHead($('#chat-head'), $('#chat-run'));

  startChatPolling();
  startVtsFallback();

  const input = $('#chat-input');
  input.focus();
  setupStickerPicker();
  input.addEventListener('keydown', (e) => {
    if (e.key === 'Enter' && !e.shiftKey) {
      e.preventDefault();
      sendChat();
    }
  });
  let typingSentAt = 0;
  input.addEventListener('input', () => {
    input.style.height = 'auto';
    input.style.height = Math.min(input.scrollHeight, 180) + 'px';
    // Typing gets her model ready, and in Duo holds Lumi and Lux's next line (at most one ping every 2 s).
    if (input.value.trim() && Date.now() - typingSentAt > 2000) {
      typingSentAt = Date.now();
      api('/api/chat/typing', { method: 'POST', body: {}, csrf: true }).catch(() => {});
    }
  });

  $('#chat-attach').addEventListener('click', () => {
    $('#chat-file-input').click();
  });
  $('#chat-file-input').addEventListener('change', (e) => {
    handleFiles(Array.from(e.target.files || []));
    e.target.value = '';
  });

  const chatWrap = document.querySelector('.chat-wrap');
  if (chatWrap) {
    chatWrap.addEventListener('dragover', (e) => {
      e.preventDefault();
      chatWrap.classList.add('drag-over');
    });
    chatWrap.addEventListener('dragleave', () => {
      chatWrap.classList.remove('drag-over');
    });
    chatWrap.addEventListener('drop', (e) => {
      e.preventDefault();
      chatWrap.classList.remove('drag-over');
      handleFiles(Array.from(e.dataTransfer.files || []));
    });
  }

  input.addEventListener('paste', (e) => {
    const items = e.clipboardData?.items || [];
    const files = [];
    for (const it of items) {
      if (it.kind === 'file') {
        const f = it.getAsFile();
        if (f) files.push(f);
      }
    }
    if (files.length) {
      e.preventDefault();
      handleFiles(files);
    }
  });

  $('#chat-send').addEventListener('click', sendChat);
  $('#think-chip').addEventListener('click', cycleThinkingLevel);

  const chatScroll = $('#chat-scroll');
  chatScroll.addEventListener('scroll', updateJumpButton, { passive: true });
  $('#chat-jump').addEventListener('click', () => {
    scrollChatToBottom(chatScroll, true);
  });

  renderAttachmentChips();
  initVoiceControls();
}

function renderChat({ keepFromBottom = null } = {}) {
  const scroll = $('#chat-scroll');
  if (!scroll) return;

  const wasAtBottom = isChatAtBottom(scroll);
  const prevTop = scroll.scrollTop;

  // Another chat (opened on the Island or by !chat): its older pages aren't these.
  if (_older.length && _olderChannel !== chats.activeId()) resetOlder();
  const firstLive = state.history.length && state.history[0].archive_id ? state.history[0].archive_id : Infinity;
  const older = _older.filter(m => m.archive_id < firstLive);

  // Build off-DOM and swap in one go. Rows drawn by a full redraw
  // don't play the pop-in animation — only genuinely new ones do.
  const frag = document.createDocumentFragment();
  if (!_olderDone && (older.length ? older[0].archive_id : state.history[0]?.archive_id)) {
    frag.appendChild(buildLoadOlder());
  }
  older.forEach(m => frag.appendChild(buildChatMessage(m, { animate: false })));
  state.history.forEach(m => frag.appendChild(buildChatMessage(m, { animate: false })));
  scroll.replaceChildren(frag);
  _thinkingBubbleEl = null;
  if (_chatCards) _chatCards.decorate();
  scroll.closest('.chat-wrap')?.classList.toggle('is-empty', !state.history.length);   // the welcome banner

  _chatRenderedCount = state.history.length;
  _chatFp = fingerprint(state.history);

  // Stay pinned to the bottom if we were there; otherwise keep the
  // reader where they were instead of snapping to the top. After loading
  // older messages, keep the same message in view.
  if (keepFromBottom !== null) scroll.scrollTop = scroll.scrollHeight - keepFromBottom;
  else if (wasAtBottom) scrollChatToBottom(scroll);
  else scroll.scrollTop = prevTop;
  syncMoodFromLatest();
  updateTypingIndicator();
  updateJumpButton();
}

function renderChatMessage(msg, container = null) {
  const scroll = container || $('#chat-scroll');
  if (!scroll) return;
  scroll.appendChild(buildChatMessage(msg));
}

// Emotion tags like "[happy]" that the TTS layer understands.
function extractTags(raw) {
  return [...String(raw || '').matchAll(/\[([a-zA-Z][a-zA-Z\s\-]{0,30})\]/g)]
    .map(m => m[1].toLowerCase())
    .filter(t => isCanonicalTag(t));
}

// Drive the mood accent from the newest message, once per message —
// a later redraw of the same message won't revive a mood that has
// already faded.
let _moodSourceFp = null;

function syncMoodFromLatest() {
  const last = state.history[state.history.length - 1];
  if (!last || last.role !== 'assistant') return;
  const fp = fingerprint(last);
  if (fp === _moodSourceFp) return;
  _moodSourceFp = fp;
  const tags = extractTags(last.content);
  if (tags.length) applyMoodAccent(tags);
}

// One chat row, laid out like a messenger: Lumi on the left with her picture and name (her
// mood after it), you on the right; a sticker stands on its own under the words, not in a
// bubble. Runs from the same sender group up in CSS (.msg + .msg): one picture, one tail.
function buildChatMessage(msg, { animate = true } = {}) {
  const role = msg.role || 'assistant';
  const div = document.createElement('div');
  const fromShadow = role === 'assistant' && msg.speaker === 'shadow';
  const persona = role === 'assistant' && msg.speaker && !fromShadow ? PERSONAS.get(msg.speaker) || { name: 'Persona', color: '#9d8cff' } : null;
  div.className = `msg ${role}` + (animate ? '' : ' msg-static') + (fromShadow ? ' from-shadow' : '') + (persona ? ' from-persona' : '');
  if (msg.archive_id) div.dataset.archiveId = String(msg.archive_id);      // chat cards draw after it
  if (persona) div.style.setProperty('--persona', persona.color || '#9d8cff');

  const raw = String(msg.content || '');
  const tags = extractTags(raw);

  if (role === 'assistant') {
    const avatar = document.createElement('div');
    avatar.className = 'msg-avatar';
    if (persona) {
      avatar.appendChild(personaAvatar({ ...persona, avatar: '' }, 'msg-persona-av'));
    } else {
      const img = document.createElement('img');
      img.src = fromShadow ? '/web/Lux.png' : '/web/Lumi-avatar.png';
      img.alt = '';
      img.onerror = () => {
        img.remove();
        avatar.textContent = '◆';
      };
      avatar.appendChild(img);
    }
    div.appendChild(avatar);
  }

  const body = document.createElement('div');
  body.className = 'msg-body';
  if (role === 'assistant') {
    const name = document.createElement('div');
    name.className = 'msg-name';
    name.textContent = persona ? persona.name : fromShadow ? 'Lux' : 'Lumi';
    if (tags.length) {
      const mood = document.createElement('span');
      mood.className = 'msg-mood';
      mood.textContent = tags[0];
      name.appendChild(mood);
    }
    body.appendChild(name);
  }

  const bubble = document.createElement('div');
  bubble.className = 'msg-bubble';
  const tail = document.createElement('i');
  tail.className = 'msg-tail';
  tail.setAttribute('aria-hidden', 'true');
  bubble.appendChild(tail);
  let filled = false;

  const atts = msg.attachments;
  if (Array.isArray(atts) && atts.length) {
    const attRow = document.createElement('div');
    attRow.className = 'msg-attachments';
    for (const a of atts) {
      const badge = document.createElement('span');
      badge.className = 'msg-attachment-badge';
      const icon = a.kind === 'image' ? '🖼️'
                 : a.kind === 'pdf'   ? '📄'
                 : a.kind === 'doc'   ? '📝'
                 : '📎';
      badge.textContent = `${icon} ${a.name || 'file'}`;
      attRow.appendChild(badge);
    }
    bubble.appendChild(attRow);
    filled = true;
  }

  const cleaned = raw.replace(
    /\[([a-zA-Z][a-zA-Z\s\-]{0,30})\]/g,
    (m, inner) => isCanonicalTag(inner.toLowerCase()) ? '' : m,
  ).replace(/[ \t]{2,}/g, ' ').trim();

  // Your sticker comes after your words (the line that names it is for Lumi, not
  // shown); one from Lumi follows hers.
  const sticker = role === 'user' ? (STICKER_NAMES.has(currentSticker(msg.sticker)) ? currentSticker(msg.sticker) : null)
                                  : lumiStickerFor(msg, tags);
  const shown = role === 'user' && sticker ? stripStickerLine(cleaned, sticker) : cleaned;
  if (shown) {
    const text = document.createElement('span');
    text.className = 'msg-text';
    if (role !== 'user' && looksLikeMarkdown(shown)) { text.classList.add('msg-md'); renderMarkdown(text, shown); }
    else text.textContent = shown;
    bubble.appendChild(text);
    filled = true;
  }

  // What the host said was passed to Lumi in Minecraft as an order
  // (modules/game_orders.py).
  if (msg.game_order) {
    const row = document.createElement('div');
    row.className = 'msg-attachments msg-game-order';
    const badge = document.createElement('span');
    badge.className = 'msg-attachment-badge';
    badge.textContent = `⛏️ Sent to Minecraft: ${msg.game_order}`;
    row.appendChild(badge);
    bubble.appendChild(row);
    filled = true;
  }

  if (msg.team_task && filled) body.appendChild(chats.thinkingFor(msg.team_task));   // folded, on this PC only
  if (filled) body.appendChild(bubble);
  if (sticker) {
    const img = document.createElement('img');
    img.className = 'msg-sticker';
    img.src = `/web/stickers/${sticker}.webp`;
    img.alt = `${STICKERS[sticker]} sticker`;
    img.title = STICKERS[sticker];
    img.loading = 'lazy';
    body.appendChild(img);
    if (!filled) div.classList.add('msg-sticker-only');
  }

  div.appendChild(body);
  return div;
}

// The project's public links (Settings, About). Discord is Lumi's Lounge.
const PROJECT_LINKS = [
  ['Website', 'https://stevejaman.github.io/lumi-ai/'],
  ['Try the demo', 'https://stevejaman.github.io/lumi-ai/try/'],
  ['GitHub', 'https://github.com/SteveJaman/lumi-ai'],
  ['Docs', 'https://github.com/SteveJaman/lumi-ai/tree/main/docs'],
  ['Discord', 'https://discord.gg/by3EZ8uAdx'],
  ['Report a bug', 'https://github.com/SteveJaman/lumi-ai/issues/new/choose'],
];

/* --------------------------------------------------------------
   Chat stickers (modules/stickers.py keeps the same list)
   -------------------------------------------------------------- */
const STICKERS = {
  happy: 'happy', laughing: 'laughing', smug: 'smug', curious: 'curious',
  thinking: 'thinking', annoyed: 'annoyed', sleepy: 'sleepy', flustered: 'flustered',
  wave: 'waving', lost: 'confused', brb: 'be-right-back', 'yes-or-no': 'yes-or-no',
  neutral: 'neutral', love: 'loving', sad: 'sad', angry: 'angry', surprised: 'surprised',
  confused: 'confused', greeting: 'greeting', working: 'working', resting: 'resting',
  'lux-happy': 'happy', 'lux-laughing': 'laughing', 'lux-smug': 'smug', 'lux-curious': 'curious',
  'lux-thinking': 'thinking', 'lux-annoyed': 'annoyed', 'lux-sleepy': 'sleepy', 'lux-flustered': 'flustered',
  'lux-angry': 'angry', 'lux-surprised': 'surprised', 'lux-gaming': 'gaming', 'lux-brb': 'be-right-back',
  'lux-neutral': 'neutral', 'lux-love': 'loving', 'lux-sad': 'sad', 'lux-confused': 'confused',
  'lux-greeting': 'greeting', 'lux-yes-or-no': 'yes-or-no', 'lux-working': 'working', 'lux-resting': 'resting',
};
const STICKER_NAMES = new Set(Object.keys(STICKERS));
// Pictures that existed only in Lux's old design are gone: a message that used one shows the closest
// current one (modules/stickers.py RETIRED).
const RETIRED_STICKERS = {
  'lux-cold': 'lux-neutral', 'lux-scarf': 'lux-neutral', 'lux-frustrated': 'lux-annoyed',
  'lux-lost': 'lux-confused', 'lux-shocked': 'lux-surprised',
};
const currentSticker = (name) => RETIRED_STICKERS[name] || name;
// The picker: one group for each of them, every picture once.
const PICKER_MOODS = ['happy', 'laughing', 'love', 'smug', 'neutral', 'curious', 'thinking', 'confused', 'surprised',
  'flustered', 'sad', 'angry', 'sleepy', 'greeting', 'yes-or-no', 'working', 'resting'];
const PICKER = [
  ['Lumi', [...PICKER_MOODS, 'lost']],
  ['Lux', [...PICKER_MOODS, 'gaming'].map((n) => `lux-${n}`)],
];
// The same mood in whoever's set is speaking: "happy" <-> "lux-happy".
function stickerOf(name, lux) {
  const plain = name.replace(/^lux-/, '');
  if (lux) { const hers = currentSticker(`lux-${plain}`); return STICKER_NAMES.has(hers) ? hers : name; }
  return STICKER_NAMES.has(plain) ? plain : name;
}

// The sticker waiting in the composer until Send (one per message, like Discord).
let _chatSticker = null;

// Same text the server stores (modules/stickers.py message_with_sticker).
function stickerWho(name) { return name.startsWith('lux-') ? 'Lux' : 'Lumi'; }
function stickerLine(name) { return `*sends a ${STICKERS[name]} ${stickerWho(name)} sticker*`; }
function messageWithSticker(text, name) {
  return text ? `${text}\n${stickerLine(name)}` : stickerLine(name);
}
function stripStickerLine(text, name) {
  const line = stickerLine(name);
  if (text.endsWith(line)) return text.slice(0, -line.length).trim();
  return text.replace(/\s*\*sends an? [a-z -]+ (?:Lumi|Lux) sticker\*\s*$/i, '');   // a retired sticker's line
}
// Mirror of _is_chat_command in modules/socketIO.py: commands go without a sticker.
function isChatCommand(text) {
  const t = text.trim().toLowerCase();
  return t.startsWith('!') || t.startsWith('set mood ') || t.startsWith('switch mood ')
    || ['wipe memory', 'clear memory', 'reset memory'].includes(t);
}

// Lumi's emotion tags -> the sticker that matches her mood.
const MOOD_STICKERS = {
  happy: 'happy', delighted: 'happy', excited: 'happy', grateful: 'happy',
  hopeful: 'happy', optimistic: 'happy',
  laughing: 'laughing', chuckling: 'laughing',
  confident: 'smug', proud: 'smug', sarcastic: 'smug', satisfied: 'smug',
  curious: 'curious', uncertain: 'curious',
  surprised: 'surprised', gasping: 'surprised',
  confused: 'confused',
  doubtful: 'thinking', determined: 'thinking',
  angry: 'angry', shouting: 'angry', screaming: 'angry',
  frustrated: 'annoyed', upset: 'annoyed', disdainful: 'annoyed',
  contemptuous: 'annoyed', disgusted: 'annoyed',
  sad: 'sad', depressed: 'sad', lonely: 'sad', disappointed: 'sad', regretful: 'sad', sobbing: 'sad', unhappy: 'sad',
  moved: 'love', sympathetic: 'love', compassionate: 'love', empathetic: 'love',
  calm: 'neutral', indifferent: 'neutral',
  bored: 'sleepy', yawning: 'sleepy', snoring: 'sleepy', relaxed: 'sleepy',
  embarrassed: 'flustered', nervous: 'flustered', ashamed: 'flustered',
};

function _stickerHash(str) {
  let h = 2166136261;
  for (let i = 0; i < str.length; i++) { h ^= str.charCodeAt(i); h = Math.imul(h, 16777619); }
  return h >>> 0;
}

// Which sticker (if any) Lumi adds to a finished reply. She always answers a
// sticker with one; otherwise about one tagged reply in three gets one. The
// choice comes from the reply's own text, so a redraw never changes it.
function lumiStickerFor(msg, tags) {
  const lux = msg.speaker === 'shadow';
  if ((msg.role || 'assistant') !== 'assistant' || msg.streaming || (msg.source && !lux)) return null;
  let pick = null;
  for (const t of tags) if (MOOD_STICKERS[t]) pick = MOOD_STICKERS[t];
  const i = state.history.indexOf(msg);
  const prev = i > 0 ? state.history[i - 1] : null;
  const theirs = prev && prev.role === 'user' ? currentSticker(prev.sticker) : null;
  if (STICKER_NAMES.has(theirs)) return stickerOf(pick || theirs, lux);
  if (!pick) return null;
  return _stickerHash(String(msg.content || '')) % 3 === 0 ? stickerOf(pick, lux) : null;
}

function setupStickerPicker() {
  const btn = $('#chat-sticker');
  const box = $('#sticker-picker');
  if (!btn || !box) return;
  box.innerHTML = '';
  const addOption = (name, who) => {
    const label = STICKERS[name];
    const b = document.createElement('button');
    b.type = 'button';
    b.className = 'sticker-option';
    b.setAttribute('role', 'menuitem');
    b.title = `${who}: ${label}`;
    b.innerHTML = `<img src="/web/stickers/${name}.webp" alt="${label}" loading="lazy">`;
    b.addEventListener('click', () => { close(); stageSticker(name); });
    box.appendChild(b);
  };
  const addHeading = (text) => box.appendChild(Object.assign(document.createElement('div'),
    { className: 'sticker-set', textContent: text }));
  for (const [who, names] of PICKER) {
    addHeading(who);
    names.forEach((n) => addOption(n, who));
  }
  const close = () => { box.hidden = true; btn.setAttribute('aria-expanded', 'false'); };
  btn.addEventListener('click', (e) => {
    e.stopPropagation();
    box.hidden = !box.hidden;
    btn.setAttribute('aria-expanded', String(!box.hidden));
    if (!box.hidden) box.querySelector('button')?.focus();
  });
  box.addEventListener('keydown', (e) => { if (e.key === 'Escape') { close(); btn.focus(); } });
  document.addEventListener('click', (e) => {
    if (!box.hidden && !box.contains(e.target) && e.target !== btn) close();
  });
}

// Picking a sticker puts it in the composer; it goes out with your words on Send.
// Picking another one swaps it.
function stageSticker(name) {
  if (!STICKER_NAMES.has(name)) return;
  _chatSticker = name;
  renderAttachmentChips();
  $('#chat-input')?.focus();
}

const CANONICAL_TAGS = new Set([
  'happy','sad','angry','excited','calm','nervous','confident','surprised',
  'satisfied','delighted','scared','worried','upset','frustrated','depressed',
  'empathetic','embarrassed','disgusted','moved','proud','relaxed','grateful',
  'curious','sarcastic','disdainful','unhappy','anxious','hysterical',
  'indifferent','uncertain','doubtful','confused','disappointed','regretful',
  'guilty','ashamed','jealous','envious','hopeful','optimistic','pessimistic',
  'nostalgic','lonely','bored','contemptuous','sympathetic','compassionate',
  'determined','resigned','whispering','soft tone','emphasis','shouting',
  'screaming','laughing','chuckling','sobbing','sighing','groaning','panting',
  'gasping','yawning','snoring',
]);
function isCanonicalTag(t) { return CANONICAL_TAGS.has(t); }

/* --------------------------------------------------------------
   Attachments (file upload)
   -------------------------------------------------------------- */

async function handleFiles(files) {
  for (const f of files) {
    if (f.size > _MAX_UPLOAD_BYTES) {
      alert(`"${f.name}" is larger than ` +
            `${Math.round(_MAX_UPLOAD_BYTES / (1024*1024))} MB.`);
      continue;
    }

    const chip = {
      name: f.name,
      kind: 'uploading',
      ready: false,
      error: null,
      replaced: false,
    };
    _chatAttachments.push(chip);
    renderAttachmentChips();

    let replaced = false;

    try {
      let res = await uploadOne(f, /* replace */ false);
      let data = await res.json().catch(() => ({}));

      // Duplicate → prompt the user, then either replace or cancel.
      if (res.status === 409 && data.error === 'duplicate') {
        const choice = await confirmDuplicate(data);
        if (choice !== 'replace') {
          const idx = _chatAttachments.indexOf(chip);
          if (idx !== -1) _chatAttachments.splice(idx, 1);
          renderAttachmentChips();
          continue;
        }
        res = await uploadOne(f, /* replace */ true);
        data = await res.json().catch(() => ({}));
        replaced = true;
      }

      if (!res.ok) throw new Error(data.error || `HTTP ${res.status}`);

      chip.kind         = data.kind || 'text';
      chip.stored_name  = data.stored_name;
      chip.stored_path  = data.stored_path;
      chip.source       = data.source;
      chip.subfolder    = data.subfolder;
      chip.text         = data.text || '';
      chip.size         = data.size || 0;
      chip.ready        = true;
      chip.error        = null;
      chip.replaced     = replaced;
      if (data.extract_error) chip.extract_error = data.extract_error;
      if (data.text_truncated) chip.truncated = true;
    } catch (e) {
      chip.error = e.message;
    }
    renderAttachmentChips();
  }
}

async function uploadOne(file, replace) {
  const fd = new FormData();
  fd.append('file', file, file.name);
  const url = replace
    ? '/api/chat/upload?replace=1'
    : '/api/chat/upload';
  return fetch(url, {
    method: 'POST',
    credentials: 'same-origin',
    headers: { 'X-CSRF-Token': state.csrf || '' },
    body: fd,
  });
}

// Duplicate prompts run one at a time, so dropping a second batch of
// files while a prompt is open queues behind it instead of replacing it.
let _dupPromptQueue = Promise.resolve();

function confirmDuplicate(info) {
  const result = _dupPromptQueue.then(() => showDuplicatePrompt(info));
  _dupPromptQueue = result.catch(() => {});
  return result;
}

function showDuplicatePrompt(info) {
  return new Promise((resolve) => {
    let choice = 'cancel';
    const modal = openModal({
      title: 'File already exists',
      onClose: () => resolve(choice),
    });

    const existing = info.existing || {};
    const incomingName = info.incoming?.name || 'This file';
    const existingSize = formatBytesLocal(existing.size || 0);
    const existingWhen = existing.modified_at
      ? new Date(existing.modified_at * 1000).toLocaleString()
      : 'unknown';

    const body = document.createElement('div');
    body.innerHTML = `
        <div style="font-size:13px;line-height:1.6;color:var(--text)">
          <strong>${escapeHtml(incomingName)}</strong> has
          <strong>identical contents</strong> to a file already in
          your library:
          <div style="margin:12px 0;padding:12px 14px;
                      background:var(--bg-inset);
                      border:1px solid var(--border);
                      border-radius:var(--r-md);
                      font-family:var(--font-mono);font-size:12px">
            <div style="color:var(--text)">${escapeHtml(existing.original_name || 'unknown')}</div>
            <div style="color:var(--text-mute);margin-top:4px">
              ${escapeHtml(existing.subfolder || '')}/ &middot; ${existingSize}
            </div>
            <div style="color:var(--text-mute);margin-top:2px">
              uploaded ${escapeHtml(existingWhen)}
            </div>
          </div>
          Replace the existing copy with this one, or cancel and keep
          the original?
        </div>
        <div class="modal-actions">
          <button class="btn" data-action="cancel">Cancel</button>
          <button class="btn btn-primary" data-action="replace">Replace</button>
        </div>
    `;
    modal.card.appendChild(body);

    const cancelBtn = body.querySelector('[data-action="cancel"]');
    cancelBtn.addEventListener('click', () => modal.close());
    body.querySelector('[data-action="replace"]').addEventListener('click', () => {
      choice = 'replace';
      modal.close();
    });
    cancelBtn.focus();
  });
}

function formatBytesLocal(n) {
  if (!n || n < 0) return '—';
  const units = ['B', 'KB', 'MB', 'GB'];
  let i = 0, v = n;
  while (v >= 1024 && i < units.length - 1) { v /= 1024; i++; }
  return `${v.toFixed(v < 10 ? 2 : 1)} ${units[i]}`;
}

function renderAttachmentChips() {
  const el = $('#chat-attachments');
  if (!el) return;
  el.innerHTML = '';

  if (_chatSticker) {
    const chip = document.createElement('div');
    chip.className = 'chat-attachment-chip chat-sticker-chip';
    const img = document.createElement('img');
    img.src = `/web/stickers/${_chatSticker}.webp`;
    img.alt = `${STICKERS[_chatSticker]} sticker`;
    const label = document.createElement('span');
    label.className = 'chat-attachment-label';
    label.textContent = `${STICKERS[_chatSticker]} sticker`;
    const remove = document.createElement('button');
    remove.className = 'chat-attachment-remove';
    remove.textContent = '×';
    remove.title = 'Remove sticker';
    remove.setAttribute('aria-label', 'Remove sticker');
    remove.addEventListener('click', () => {
      _chatSticker = null;
      renderAttachmentChips();
      $('#chat-input')?.focus();
    });
    chip.append(img, label, remove);
    el.appendChild(chip);
  }

  for (let i = 0; i < _chatAttachments.length; i++) {
    const a = _chatAttachments[i];
    const chip = document.createElement('div');
    chip.className = 'chat-attachment-chip';

    if (a.error) chip.classList.add('error');
    else if (!a.ready) chip.classList.add('uploading');

    const icon = a.kind === 'image' ? '🖼️'
               : a.kind === 'pdf'   ? '📄'
               : a.kind === 'doc'   ? '📝'
               : a.kind === 'uploading' ? '⏳'
               : '📎';

    const label = document.createElement('span');
    label.className = 'chat-attachment-label';
    if (a.error) {
      label.textContent = `${a.name} — ${a.error}`;
    } else if (!a.ready) {
      label.textContent = `${a.name} — uploading…`;
    } else {
      const kb = Math.round((a.size || 0) / 1024);
      const parts = [a.name];
      if (a.subfolder) parts.push(`→ ${a.subfolder}/`);
      parts.push(`(${kb} KB)`);
      if (a.replaced) parts.push('· replaced');
      if (a.truncated) parts.push('· truncated');
      label.textContent = parts.join(' ');
    }

    const remove = document.createElement('button');
    remove.className = 'chat-attachment-remove';
    remove.textContent = '×';
    remove.title = 'Remove';
    remove.addEventListener('click', () => {
      _chatAttachments.splice(i, 1);
      renderAttachmentChips();
    });

    chip.appendChild(document.createTextNode(icon + ' '));
    chip.appendChild(label);
    chip.appendChild(remove);
    el.appendChild(chip);
  }
}

async function sendChat() {
  const input = $('#chat-input');
  if (!input) return;
  const text = input.value.trim();

  const ready = _chatAttachments.filter(a => a.ready && !a.error);
  if (chats.teamOn() && text && !isChatCommand(text)) {        // the open chat has its agent team on
    if (_chatAttachments.length || _chatSticker) {
      return appendLocalMessage({ role: 'system', content: 'The agent team only takes text. Remove the attachment, or turn Agent team off to send it to Lumi.' });
    }
    input.value = '';
    input.style.height = 'auto';
    try { await chats.run(text); } catch (err) {
      input.value = text;
      appendLocalMessage({ role: 'system', content: err.message });
    }
    return;
  }
  // A command goes alone; a staged sticker waits for the next message.
  const sticker = _chatSticker && !isChatCommand(text) ? _chatSticker : null;
  if (!text && !ready.length && !sticker) return;

  if (_chatAttachments.some(a => !a.ready)) {
    if (!confirm('Some files are still uploading. Send anyway?')) return;
  }

  const payloadAttachments = ready.map(a => ({
    name:        a.name,
    stored_path: a.stored_path,
    kind:        a.kind,
    text:        a.text,
  }));

  input.value = '';
  input.style.height = 'auto';
  _chatAttachments.length = 0;
  if (sticker) _chatSticker = null;
  renderAttachmentChips();

  // Same shape /api/history returns, so the next poll sees a matching
  // prefix and appends rather than redrawing everything.
  const localMsg = { role: 'user', content: sticker ? messageWithSticker(text, sticker) : text };
  if (sticker) localMsg.sticker = sticker;
  if (payloadAttachments.length) {
    localMsg.attachments =
      payloadAttachments.map(a => ({ name: a.name, kind: a.kind }));
  }
  appendLocalMessage(localMsg);

  try {
    await api('/api/chat/send', {
      method: 'POST',
      body: { text, attachments: payloadAttachments, ...(sticker ? { sticker } : {}), ...(seasonal.greeting() ? { season: seasonal.greeting() } : {}) },
      csrf: true,
    });
    if (!chatPushLive()) refreshHistory();     // otherwise the server pushes it (chat_message)
  } catch (err) {
    appendLocalMessage({
      role: 'system',
      content: `Failed to send: ${err.message}`,
    });
  }
}

// Show a message immediately, before the server echoes it back. Your
// own message always scrolls into view.
function appendLocalMessage(msg) {
  state.history.push(msg);
  const scroll = $('#chat-scroll');
  if (!scroll || _chatRenderedCount !== state.history.length - 1) {
    renderChat();
  } else {
    appendNewMessages(state.history, state.history.length - 1);
  }
  if (scroll) scrollChatToBottom(scroll);
  _chatUnseen = 0;
  updateJumpButton();
}

/* ==============================================================
   VOICE IN BROWSER (Phase 10.19)
   ============================================================== */

let _voiceSocket = null;
let _voiceEnabled = false;
let _mediaRecorder = null;
let _mediaChunks = [];
let _micHeld = false;       // true while the talk button is pressed (or tapped on, see _micTap)
let _micStarting = false;   // true while getUserMedia is pending
// Phones: a quick tap starts recording and the next tap sends it (holding still works).
const TOUCH = window.matchMedia('(pointer: coarse)').matches;
const TAP_MS = 400;
let _micTap = false;        // recording in tap mode: the next tap stops it
let _micDownAt = 0;
function micLabel() { return TOUCH ? '🎤 Tap to speak' : '🎤 Hold to talk'; }

// Phone browsers only play sound a tap started. One AudioContext, resumed on your first
// tap (or the Voice and mic buttons), plays every clip after that.
let _audioCtx = null;
let _soundBlocked = false;
function unlockAudio() {
  try {
    const AC = window.AudioContext || window.webkitAudioContext;
    if (!AC) return;
    if (!_audioCtx) _audioCtx = new AC();
    if (_audioCtx.state === 'suspended') _audioCtx.resume().catch(() => {});
    const src = _audioCtx.createBufferSource();          // a silent sample: iOS's unlock
    src.buffer = _audioCtx.createBuffer(1, 1, 22050);
    src.connect(_audioCtx.destination);
    src.start(0);
    if (_soundBlocked) { _soundBlocked = false; updateVoiceButton(); }
  } catch (_) { /* no Web Audio: the <audio> fallback is used */ }
}
['pointerdown', 'keydown'].forEach((ev) => window.addEventListener(ev, unlockAudio, { once: true, capture: true }));

// Preferred recording formats, best first. Chrome/Firefox take webm or
// ogg; Safari only records mp4. Whisper (via ffmpeg) decodes all three.
const RECORDER_MIME_CANDIDATES = [
  'audio/webm;codecs=opus',
  'audio/webm',
  'audio/ogg;codecs=opus',
  'audio/mp4',
];

function pickRecorderMime() {
  if (typeof MediaRecorder.isTypeSupported !== 'function') return '';
  return RECORDER_MIME_CANDIDATES.find(t => MediaRecorder.isTypeSupported(t)) || '';
}

function extForMime(mime) {
  const base = (mime || '').split(';')[0].trim();
  return {
    'audio/webm': 'webm',
    'audio/ogg':  'ogg',
    'audio/mp4':  'mp4',
    'audio/x-m4a': 'm4a',
    'audio/wav':  'wav',
  }[base] || 'webm';
}

function initVoiceControls() {
  const ttsBtn = $('#tts-toggle');
  const micBtn = $('#mic-toggle');

  if (ttsBtn) {
    try { _voiceEnabled = localStorage.getItem('lumi_voice') === 'on'; } catch {}
    updateVoiceButton();
    ttsBtn.addEventListener('click', () => {
      unlockAudio();
      if (_soundBlocked && _voiceEnabled) return;   // that tap was to let sound play
      _voiceEnabled = !_voiceEnabled;
      try { localStorage.setItem('lumi_voice', _voiceEnabled ? 'on' : 'off'); } catch {}
      updateVoiceButton();
      ensureVoiceSocket();
    });
  }

  if (micBtn) {
    const supported = typeof MediaRecorder !== 'undefined'
      && navigator.mediaDevices
      && typeof navigator.mediaDevices.getUserMedia === 'function';
    if (!supported) {
      micBtn.disabled = true;
      micBtn.title = 'Voice recording is not supported in this browser.';
    } else {
      // Pointer events cover mouse, touch and pen. Capturing the
      // pointer means a finger sliding off the button still delivers
      // the matching pointerup.
      micBtn.textContent = micLabel();
      micBtn.title = TOUCH ? 'Tap to record a voice message, tap again to send'
                           : 'Hold to record a voice message';
      micBtn.addEventListener('pointerdown', (e) => {
        if (e.button !== 0) return;
        unlockAudio();
        if (_micTap) { stopMicRecording(); return; }   // second tap: send it
        micBtn.setPointerCapture?.(e.pointerId);
        _micDownAt = Date.now();
        startMicRecording();
      });
      micBtn.addEventListener('pointerup', () => {
        if (_micTap) return;
        if (TOUCH && Date.now() - _micDownAt < TAP_MS) {
          _micTap = true;                               // a tap, not a hold: keep recording
          if (_mediaRecorder && _mediaRecorder.state === 'recording') micBtn.textContent = '⏹ Tap to send';
          return;
        }
        stopMicRecording();
      });
      micBtn.addEventListener('pointercancel', () => { if (!_micTap) stopMicRecording(); });
      micBtn.addEventListener('contextmenu', (e) => e.preventDefault());
    }
  }

  ensureVoiceSocket();
}

function updateVoiceButton() {
  const btn = $('#tts-toggle');
  if (!btn) return;
  btn.textContent = _voiceEnabled ? (_soundBlocked ? '🔈 Voice: tap to hear' : '🔊 Voice: ON') : '🔇 Voice: OFF';
  btn.classList.toggle('agent', _voiceEnabled);
}

// Call mode (web/call.js) turns this tab's voice on and off: a phone in a call hears her here.
window.lumiVoice = {
  isOn: () => _voiceEnabled,
  // the mixer's "In this tab" slider (web/audio_mixer.js), kept in this browser
  volume: () => _tabVolume,
  setVolume(v) { _tabVolume = Math.max(0, Math.min(1, v)); try { localStorage.setItem('lumi_tab_volume', String(_tabVolume)); } catch {} applyTabVolume(); },
  muted: () => _tabMuted,
  setMuted(on) { _tabMuted = !!on; applyTabVolume(); },
  set(on) {
    unlockAudio();
    _voiceEnabled = !!on;
    try { localStorage.setItem('lumi_voice', _voiceEnabled ? 'on' : 'off'); } catch {}
    updateVoiceButton();
    ensureVoiceSocket();
  },
};

function ensureVoiceSocket() {
  if (typeof io === 'undefined') return;

  // One socket per page load. socket.io reconnects on its own and the
  // 'connect' handler re-sends the opt-in, so never open a second one —
  // each extra socket would play every clip again.
  if (_voiceSocket) {
    if (_voiceSocket.connected) {
      _voiceSocket.emit('web_voice_optin', { enabled: _voiceEnabled });
    }
    return;
  }

  try {
    _voiceSocket = lumiUi.socket();             // the page's shared socket
    if (!_voiceSocket) return;
    if (_voiceSocket.connected) _voiceSocket.emit('web_voice_optin', { enabled: _voiceEnabled });

    _voiceSocket.on('connect', () => {
      _voiceSocket.emit('web_voice_optin', { enabled: _voiceEnabled });
    });

    _voiceSocket.on('tts_audio', (payload) => {
      if (!_voiceEnabled) return;
      if (!payload || !payload.data) return;
      playTtsAudio(payload.data);
    });

    // Barge-in (TTS.interrupt): stop her voice in this tab now.
    _voiceSocket.on('tts_stop', stopTtsAudio);

    // Backchannel ("mm-hm" while you talk, modules/backchannel.py):
    // {phrase, at}. Played on the host's speakers only; here it's a cue
    // other UI can listen for, and a brief pulse on the mood chip.
    _voiceSocket.on('backchannel_spoken', (payload) => {
      window.dispatchEvent(new CustomEvent('lumi:backchannel', { detail: payload || {} }));
      const chip = document.getElementById('mood-chip');
      if (chip) {
        chip.classList.remove('is-backchannel');
        void chip.offsetWidth;
        chip.classList.add('is-backchannel');
      }
    });
  } catch (e) {
    console.warn('voice socket failed', e);
  }
}

const _ttsPlaying = new Set();
let _tabVolume = 1, _tabMuted = false, _tabGain = null;
try { const v = parseFloat(localStorage.getItem('lumi_tab_volume')); if (v >= 0 && v <= 1) _tabVolume = v; } catch { /* private window */ }
function applyTabVolume() {
  const v = _tabMuted ? 0 : _tabVolume;
  if (_tabGain) _tabGain.gain.value = v;
  for (const a of _ttsPlaying) if ('volume' in a) a.volume = v;
}

function stopTtsAudio() {
  for (const a of _ttsPlaying) {
    try { a.stop ? a.stop() : a.pause(); } catch { /* already gone */ }
  }
  _ttsPlaying.clear();
}

function playTtsAudio(b64) {
  try {
    const bytes = atob(b64);
    const arr = new Uint8Array(bytes.length);
    for (let i = 0; i < bytes.length; i++) arr[i] = bytes.charCodeAt(i);
    if (_audioCtx && _audioCtx.state === 'running') {
      // Unlocked by a tap: plays on phones too, and barge-in (stopTtsAudio) stops it.
      _audioCtx.decodeAudioData(arr.buffer.slice(0)).then((buf) => {
        const src = _audioCtx.createBufferSource();
        src.buffer = buf;
        if (!_tabGain) { _tabGain = _audioCtx.createGain(); _tabGain.connect(_audioCtx.destination); applyTabVolume(); }
        src.connect(_tabGain);
        _ttsPlaying.add(src);
        src.onended = () => _ttsPlaying.delete(src);
        src.start(0);
      }).catch(() => playTtsElement(arr));
      return;
    }
    playTtsElement(arr);
  } catch (e) {
    console.warn('audio playback failed', e);
  }
}

function playTtsElement(arr) {
  try {
    const blob = new Blob([arr], { type: 'audio/wav' });
    const url = URL.createObjectURL(blob);
    const audio = new Audio(url);
    audio.volume = _tabMuted ? 0 : _tabVolume;
    _ttsPlaying.add(audio);
    const done = () => { _ttsPlaying.delete(audio); URL.revokeObjectURL(url); };
    audio.addEventListener('ended', done);
    audio.addEventListener('pause', done);
    audio.play().catch((e) => {
      done();
      if (e && e.name === 'NotAllowedError') { _soundBlocked = true; updateVoiceButton(); }   // needs a tap
    });
  } catch (e) {
    console.warn('audio playback failed', e);
  }
}

async function startMicRecording() {
  const btn = $('#mic-toggle');
  if (!btn || btn.disabled) return;
  _micHeld = true;
  // Barge-in: talking over her stops her, here and on the host.
  stopTtsAudio();
  api('/api/tts/interrupt', { method: 'POST', csrf: true, body: {} }).catch(() => {});
  if (_micStarting) return;
  if (_mediaRecorder && _mediaRecorder.state === 'recording') return;

  _micStarting = true;
  let stream;
  try {
    stream = await navigator.mediaDevices.getUserMedia({ audio: true });
  } catch (e) {
    _micHeld = false;
    _micTap = false;
    alert('Microphone permission denied. Allow the microphone for this site in your browser settings.');
    return;
  } finally {
    _micStarting = false;
  }

  // Released while the permission prompt / device open was pending —
  // don't start a recording nobody is holding the button for.
  if (!_micHeld) {
    stream.getTracks().forEach(t => t.stop());
    return;
  }

  const requestedMime = pickRecorderMime();
  let recorder;
  try {
    recorder = requestedMime
      ? new MediaRecorder(stream, { mimeType: requestedMime })
      : new MediaRecorder(stream);
  } catch (e) {
    stream.getTracks().forEach(t => t.stop());
    _micHeld = false;
    alert('Could not start recording: ' + e.message);
    return;
  }

  _mediaChunks = [];
  _mediaRecorder = recorder;
  recorder.addEventListener('dataavailable', (e) => {
    if (e.data.size > 0) _mediaChunks.push(e.data);
  });
  recorder.addEventListener('stop', async () => {
    stream.getTracks().forEach(t => t.stop());
    // recorder.mimeType is what the browser actually produced, which
    // can differ from what we asked for.
    const mime = recorder.mimeType || requestedMime || 'audio/webm';
    const blob = new Blob(_mediaChunks, { type: mime });
    _mediaChunks = [];
    if (blob.size < 1000) { btn.textContent = micLabel(); return; }   // too short to send

    btn.textContent = '🎤 Transcribing…';
    btn.disabled = true;
    try {
      const fd = new FormData();
      fd.append('audio', blob, `clip.${extForMime(mime)}`);
      const res = await fetch('/api/voice_message', {
        method: 'POST',
        credentials: 'same-origin',
        headers: { 'X-CSRF-Token': state.csrf || '' },
        body: fd,
      });
      const data = await res.json().catch(() => ({}));
      if (!res.ok) throw new Error(data.error || `HTTP ${res.status}`);
      if (data.text) {
        appendLocalMessage({ role: 'user', content: data.text });
      }
    } catch (e) {
      alert('Voice message failed: ' + e.message);
    } finally {
      btn.textContent = micLabel();
      btn.disabled = false;
    }
  });

  recorder.start();
  btn.textContent = _micTap ? '⏹ Tap to send' : (TOUCH ? '🎤 Recording…' : '🎤 Recording… (release)');
  btn.classList.add('agent');
}

function stopMicRecording() {
  _micHeld = false;
  _micTap = false;
  const btn = $('#mic-toggle');
  if (_mediaRecorder && _mediaRecorder.state === 'recording') {
    _mediaRecorder.stop();
  }
  if (btn) btn.classList.remove('agent');
}

/* ==============================================================
   DASHBOARD -> DIAGNOSTICS
   Health checks + every error Lumi caught (backend, console, browser),
   each with a suggested fix. Data: GET /api/debug/diagnostics.
   ============================================================== */
const DIAG_ICON = { ok: '✓', warn: '!', error: '✕', info: 'i' };

function mountDiagnostics() {
  const host = $('#dash-diag');
  if (!host) return;
  if (!state.isLocal) {
    host.innerHTML = '<div class="diag-head"><span class="diag-title">Diagnostics</span></div>'
      + '<p class="diag-empty">Diagnostics are only available on the PC running Lumi.</p>';
    return;
  }
  let data = null, showOk = false, timer = null;
  const open = new Set();
  async function load(refresh) {
    try {
      data = await api(`/api/debug/diagnostics${refresh ? '?refresh=1' : ''}`);
    } catch (e) {
      data = { error: e.message };
    }
    draw();
  }
  function ago(ts) {
    const s = Math.max(0, Math.round(Date.now() / 1000 - ts));
    return s < 60 ? `${s}s ago` : s < 3600 ? `${Math.round(s / 60)}m ago` : `${Math.round(s / 3600)}h ago`;
  }
  function checkRow(c) {
    return `<li class="diag-row s-${c.status}">
      <span class="diag-ico">${DIAG_ICON[c.status] || '·'}</span>
      <div class="diag-body"><div><b>${escapeHtml(c.name)}</b> <span class="diag-detail">${escapeHtml(c.detail || '')}</span></div>
      ${c.fix ? `<div class="diag-fix"><span>Fix:</span> ${escapeHtml(c.fix)}</div>` : ''}</div></li>`;
  }
  function errorRow(e) {
    const key = `${e.source}|${e.first}`;
    const fix = e.fix ? `<div class="diag-fix"><span>${escapeHtml(e.fix.title)}.</span> ${escapeHtml(e.fix.fix)}</div>`
      : '<div class="diag-fix diag-nofix">No known fix yet. Expand for details, or copy the report.</div>';
    return `<li class="diag-row s-${e.level === 'warn' ? 'warn' : 'error'}">
      <span class="diag-ico">${e.level === 'warn' ? '!' : '✕'}</span>
      <div class="diag-body">
        <div class="diag-msg">${escapeHtml(e.message)}</div>
        <div class="diag-meta">${escapeHtml(e.source)} · ${ago(e.last)}${e.count > 1 ? ` · ×${e.count}` : ''}</div>
        ${fix}
        ${e.detail ? `<button class="diag-more" data-act="detail" data-key="${escapeHtml(key)}">${open.has(key) ? 'Hide' : 'Show'} details</button>
          ${open.has(key) ? `<pre class="diag-pre">${escapeHtml(e.detail)}</pre>` : ''}` : ''}
      </div></li>`;
  }
  function draw() {
    if (!host.isConnected) return;
    if (!data || data.error) {
      host.innerHTML = `<div class="diag-head"><span class="diag-title">Diagnostics</span></div>
        <p class="diag-empty">${escapeHtml(data ? `Couldn't load diagnostics: ${data.error}` : 'Loading…')}</p>`;
      return;
    }
    const s = data.summary;
    const failing = data.checks.filter((c) => c.status !== 'ok');
    const passing = data.checks.filter((c) => c.status === 'ok');
    const headline = s.status === 'ok' ? 'Everything looks healthy'
      : s.status === 'error' ? 'Something needs fixing' : 'A few things to look at';
    host.innerHTML = `
      <div class="diag-head">
        <span class="diag-title">Diagnostics</span>
        <span class="diag-pill s-${s.status}">${escapeHtml(headline)}</span>
        <span class="grow"></span>
        <button class="btn btn-sm" data-act="recheck">Re-check</button>
        <button class="btn btn-sm" data-act="copy">Copy report</button>
        <button class="btn btn-sm btn-ghost" data-act="clear">Clear errors</button>
      </div>
      <div class="diag-cols">
        <div class="diag-col">
          <div class="diag-sub">Health checks</div>
          <ul class="diag-list">
            ${failing.map(checkRow).join('') || '<li class="diag-row s-ok"><span class="diag-ico">✓</span><span>All checks pass.</span></li>'}
            ${showOk ? passing.map(checkRow).join('') : ''}
          </ul>
          ${passing.length ? `<button class="diag-more" data-act="toggle-ok">${showOk ? 'Hide' : 'Show'} ${passing.length} passing</button>` : ''}
        </div>
        <div class="diag-col">
          <div class="diag-sub">Errors caught <span class="diag-count">${s.errors_last_hour} in the last hour</span></div>
          <ul class="diag-list">
            ${data.errors.slice(0, 40).map(errorRow).join('') || '<li class="diag-empty">No errors caught.</li>'}
          </ul>
        </div>
      </div>`;
  }
  host.addEventListener('click', async (ev) => {
    const b = ev.target.closest('[data-act]');
    if (!b) return;
    const act = b.dataset.act;
    if (act === 'recheck') { b.disabled = true; await load(true); }
    else if (act === 'toggle-ok') { showOk = !showOk; draw(); }
    else if (act === 'detail') { const k = b.dataset.key; if (open.has(k)) open.delete(k); else open.add(k); draw(); }
    else if (act === 'clear') {
      try { await api('/api/debug/clear', { method: 'POST', csrf: true, body: {} }); } catch (_) { /* shown on reload */ }
      await load(false);
    } else if (act === 'copy') {
      const text = JSON.stringify({ ...data, errors: data.errors.slice(0, 50) }, null, 2);
      try { await navigator.clipboard.writeText(text); b.textContent = 'Copied'; } catch (_) { b.textContent = 'Copy failed'; }
      setTimeout(() => { b.textContent = 'Copy report'; }, 1500);
    }
  });
  load(false);
  timer = setInterval(() => {
    if (!document.body.contains(host)) { clearInterval(timer); return; }   // its tab was closed
    if (!document.hidden) load(false);
  }, 10000);
  const prev = _pageTeardown;
  _pageTeardown = () => { clearInterval(timer); if (prev) prev(); };
}

/* ==============================================================
   DASHBOARD
   ============================================================== */
async function renderDashboard(main) {
  main.innerHTML = `
    <div class="page dashboard-page">
      <div class="page-header">
        <div>
          <h1 class="page-title" id="dash-greeting">Home</h1>
          <div class="page-sub">Lumi is here.</div>
        </div>
        <div class="dashboard-actions">
          <button class="btn dashboard-chat" type="button" id="dash-chat">Open chat</button>
          <button class="btn" type="button" id="dash-task">New task</button>
          <button class="btn" type="button" id="dash-office">Office</button>
        <div class="dash-tools"><button class="btn btn-sm" type="button" id="dash-refresh">Refresh</button></div>
        </div>
      </div>
      <div class="page-scroll" id="dash-scroll">
        <div class="cast" id="dash-cast" role="list" aria-label="Who is in the chat"></div>
        <div id="dash-activity"></div>
      </div>
    </div>
  `;
  $('#dash-chat').addEventListener('click', () => navigate('chat'));
  $('#dash-task').addEventListener('click', () => { openTaskAt('new'); navigate('tasks'); });
  $('#dash-office').addEventListener('click', () => navigate('pipeline'));
  $('#dash-task').hidden = !canSee('tasks');
  $('#dash-office').hidden = !canSee('pipeline');
  {
    // Your name in the hero; the time-of-day greeting is on the clock card below (home_today.js).
    $('#dash-greeting').textContent = state.user?.display_name || state.user?.username || 'Home';
    greetWho(state.status);
  }
  $('#dash-refresh').addEventListener('click', () => renderDashboard(main));
  if (_stopSeason) _stopSeason();          // the Refresh button re-renders without a teardown
  const stopSeason = seasonal.on(() => shell.setHomeArt(main.querySelector('.dashboard-page > .page-header'), state.status?.chat_mode));
  _stopSeason = stopSeason;
  drawCast();
  // Home's cards (web/home_summary.js); #dash-cast and #dash-activity move into them
  if (_home) _home.teardown();
  const home = homeSummary.mount($('#dash-scroll'), {
    api, socket: lumiUi.socket, navigate, isLocal: state.isLocal,
    canSee, chats, openModal,
    setArt: (mode) => shell.setHomeArt(main.querySelector('.dashboard-page > .page-header'), mode),
  });
  _home = home;
  if (state.status) home.update(state.status);
  {
    const prev = _pageTeardown;
    _pageTeardown = () => { stopSeason(); if (_stopSeason === stopSeason) _stopSeason = null; home.teardown(); if (_home === home) _home = null; if (prev) prev(); };
  }

  if (!state.isLocal) {
    $('#dash-activity').innerHTML = '<p class="home-sub">Agent progress, notifications and your feeds are on the PC running Lumi.</p>';
    return;
  }
  if (state.isLocal) {                       // Agent Activity Feed, shelf, calendar (host only)
    if (_stopActivity) _stopActivity();      // the Refresh button re-renders without a teardown
    _stopActivity = activity.mountActivity($('#dash-activity'), { api, socket: lumiUi.socket, csrf: () => state.csrf, onState: home.feed });
    const prevTeardown = _pageTeardown;
    _pageTeardown = () => { if (_stopActivity) { _stopActivity(); _stopActivity = null; } if (prevTeardown) prevTeardown(); };
  }
}

/* The cast on the dashboard: Lumi, Lux and your personas (modules/personas.py). A tap hands
   the chat to her and opens it; "+ New" opens the Characters page. Host only (the route is). */
async function drawCast() {
  const box = $('#dash-cast');
  if (!box) return;
  let res;
  try { res = await api('/api/personas'); } catch (_) { box.remove(); return; }
  box.replaceChildren();
  const card = (p, sub, live, onClick) => {
    const b = document.createElement('button');
    b.type = 'button';
    b.className = 'cast-card' + (live ? ' live' : '');
    b.style.setProperty('--c', p.color || '');
    b.setAttribute('role', 'listitem');
    const text = document.createElement('div');
    text.style.minWidth = '0';
    const n = document.createElement('div'); n.className = 'cast-name'; n.textContent = p.name;
    const t = document.createElement('div'); t.className = 'cast-sub'; t.textContent = sub;
    text.append(n, t);
    b.append(seasonal.face(personaAvatar(p), p.builtin ? p.id : ''), text);
    b.addEventListener('click', onClick);
    return b;
  };
  const talk = async (id) => {
    try { await api('/api/personas/active', { method: 'POST', body: { id }, csrf: true }); } catch (_) { /* opens the chat anyway */ }
    navigate('chat');
  };
  for (const p of res.personas || []) {
    _castNames[p.id] = p.name;
    const live = res.active === p.id || (res.active === 'duo' && p.builtin);
    box.append(card(p, live ? (res.active === 'duo' ? 'In the chat (Duo)' : 'In the chat') : (p.tagline || 'Tap to talk'), live, () => talk(p.id)));
  }
  const both = (res.personas || []).filter((p) => p.builtin);
  if (both.length === 2) {
    box.append(card({ name: 'Duo', color: '#c48bff', avatar: '' }, res.active === 'duo' ? 'In the chat' : 'Lumi and Lux together', res.active === 'duo', () => talk('duo')));
  }
  greetWho(state.status);
  const add = document.createElement('button');
  add.type = 'button';
  add.className = 'cast-card cast-add';
  add.textContent = '+ New persona';
  add.addEventListener('click', () => navigate('personas'));
  box.append(add);
}

/* Settings > Advanced > Debug: diagnostics, a few live numbers and the event log (they used to
   crowd the dashboard). Host only; the container is rebuilt each time the tab opens. */
async function mountDebug(container) {
  container.innerHTML = `
    <section class="diag" id="dash-diag"></section>
    <div class="stat-grid" id="dash-stats"></div>
    <div class="event-stream">
      <div class="event-stream-header" id="dash-filters"></div>
      <div class="event-list" id="dash-events"></div>
    </div>`;
  mountDiagnostics();
  // Events come through the web server so this works from any device.
  // Remote sessions can't read them (they can include window titles
  // and file names from the host), so say so instead of showing an
  // empty list.
  let events = [];
  let eventsError = null;
  if (state.isLocal) {
    try {
      const res = await api('/api/log_events');
      events = res.events || [];
    } catch (e) {
      eventsError = `Couldn't load events: ${e.message}`;
    }
  } else {
    eventsError = 'Log events are local-only. Open the dashboard on the ' +
                  'host machine to see them.';
  }
  state.events = events;

  renderDashboardStats();
  renderEventFilters();
  if (eventsError) {
    const el = $('#dash-events');
    el.innerHTML = '';
    const note = document.createElement('div');
    note.className = 'empty';
    note.style.padding = '24px';
    note.textContent = eventsError;
    el.appendChild(note);
  } else {
    renderEvents(events);
  }
}

/* ==============================================================
   GAMES — Lumi's background game agents
   ============================================================== */
function renderGames(main) {
  const minecraft = state.isLocal && appOn('minecraft');     // the game agent answers on this PC only
  main.innerHTML = `
    <div class="page">
      <div class="page-header">
        <div>
          <h1 class="page-title">Activities</h1>
          <div class="page-sub">Sit down with Lumi and Lux, or watch them play.</div>
        </div>
      </div>
      <div class="page-scroll gr-host">
        <div id="game-room"></div>
        <div class="card game-list" id="game-list" hidden></div>
        ${minecraft ? gameCardHtml() : ''}
      </div>
    </div>
  `;
  mountGameRoom($('#game-room'), { api, host: state.isLocal, minecraft, duel: state.isLocal ? duelCard({ api }) : null, setTeardown: fn => { _pageTeardown = fn; } });
  if (minecraft) startGamePolling();
}

/* --------------------------------------------------------------
   Minecraft AI card — Lumi's background game agent
   (modules/game_manager.py). Host-only: the routes it calls are
   refused for remote sessions, so remote dashboards don't show it.
   -------------------------------------------------------------- */
function gameCardHtml() {
  return `
  <div class="card game-card" id="game-card">
    <div class="card-header">
      <div>
        <div class="card-title">Minecraft AI</div>
        <div class="game-sub" id="game-sub">Loading…</div>
      </div>
      <div class="game-model-row">
        <label class="game-sub" for="game-model">Agent model</label>
        <select class="select" id="game-model" title="Which model picks Minecraft goals">
          <option value="local">Local</option>
        </select>
        <button class="btn btn-sm" type="button" id="game-model-resume" hidden>Resume</button>
        <label class="switch" title="Let Lumi's other half play Minecraft">
          <input type="checkbox" id="game-toggle" aria-label="Minecraft AI">
          <span class="switch-slider"></span>
        </label>
      </div>
    </div>
    <div class="game-hint error" id="game-model-msg" hidden></div>
    <div class="game-label">Current thought</div>
    <div class="game-thought" id="game-thought">—</div>
    <div class="game-meta" id="game-last-action"></div>
    <div class="game-meta" id="game-meta"></div>
    <div class="game-meta" id="game-order"></div>
    <label class="game-label game-directive-label" for="game-directive-text">AI directive / nudge</label>
    <form class="game-directive" id="game-directive" autocomplete="off">
      <input class="input" id="game-directive-text" maxlength="200"
             placeholder="get me 5 diamonds · follow me · build a house · come back">
      <button class="btn btn-primary" type="submit" id="game-directive-send">Send command</button>
    </form>
    <div class="game-hint" id="game-directive-msg">
      In game, start a chat message with “Lumi,” to give her an order. You can
      also just tell Lumi in chat or out loud (“follow me”); agent mode isn’t needed.
    </div>
    <div class="game-error" id="game-error" hidden></div>
    <div class="game-label game-server-label">Server connection</div>
    <form class="game-server" id="game-server" autocomplete="off">
      <input class="input" id="game-server-host" placeholder="localhost" aria-label="Host">
      <input class="input game-server-port" id="game-server-port" inputmode="numeric"
             placeholder="port" aria-label="Port">
      <button class="btn" type="submit" id="game-server-send">Reconnect</button>
    </form>
    <div class="game-lan" id="game-lan"></div>
    <div class="game-hint" id="game-server-msg">
      The port changes each time you open a world to LAN. Open worlds on this network show up here.
    </div>
    <div class="game-live">
      <div class="game-viewer-wrap">
        <div class="game-viewer" id="game-viewer">
          <div class="empty">Live view appears here once the bot is in a world.</div>
        </div>
        <div class="game-mood" id="game-mood" hidden aria-label="Lumi's mood"></div>
      </div>
      <section class="mc-hud" id="mc-hud" aria-label="Lumi's inventory">
        <div class="mc-conn" id="mc-conn"><span class="dot"></span><span id="mc-conn-text">Offline</span></div>
        <div class="mc-grid" id="mc-main"></div>
        <div class="mc-bars">
          <div class="mc-bar" id="mc-armor" hidden></div>
          <div class="mc-bar-row">
            <div class="mc-bar" id="mc-health"></div>
            <div class="mc-bar mc-bar-right" id="mc-food"></div>
          </div>
        </div>
        <div class="mc-grid mc-hotbar" id="mc-hotbar"></div>
        <div class="game-hint" id="mc-hud-msg">Click an item to drop it.</div>
        <div class="mc-skin">
          <img id="mc-skin-img" alt="Lumi's skin" hidden>
          <label class="btn btn-sm">Change skin…
            <input type="file" id="mc-skin-file" accept="image/png" hidden>
          </label>
          <span class="game-hint" id="mc-skin-msg">64x64 PNG</span>
        </div>
        <div class="mc-tip" id="mc-tip" hidden></div>
        <div class="mc-menu" id="mc-menu" hidden></div>
      </section>
    </div>
  </div>
`;
}

let _gameTimer = null;
let _gameViewerUrl = null;
let _gameBusy = false;

function startGamePolling() {
  stopGamePolling();
  const toggle = $('#game-toggle');
  if (!toggle) return;
  toggle.addEventListener('change', () => onGameToggle(toggle.checked));
  const modelSel = $('#game-model');
  modelSel.addEventListener('change', () => setGameAgentModel(modelSel.value));
  modelSel.addEventListener('focus', loadGameAgentModels);
  $('#game-model-resume').addEventListener('click', () => setGameAgentModel(modelSel.value, true));
  loadGameAgentModels();
  $('#game-directive').addEventListener('submit', (e) => {
    e.preventDefault();
    sendGameDirective();
  });
  bindMcHud();
  $('#game-server').addEventListener('submit', (e) => {
    e.preventDefault();
    switchGameServer($('#game-server-host').value.trim() || 'localhost', $('#game-server-port').value.trim());
  });
  $('#game-lan').addEventListener('click', (e) => {
    const b = e.target.closest('[data-port]');
    if (b) switchGameServer(b.dataset.host, b.dataset.port);
  });
  refreshGameCard();
  _gameTimer = setInterval(refreshGameCard, 2000);
}

function stopGamePolling() {
  if (_gameTimer) { clearInterval(_gameTimer); _gameTimer = null; }
  _gameViewerUrl = null;
}

async function refreshGameCard() {
  if (!$('#game-card')) { stopGamePolling(); return; }
  if (_gameBusy) return;
  try {
    renderGameCard(await api('/api/game/status?game=minecraft'));
  } catch (e) {
    $('#game-sub').textContent = `Unavailable: ${e.message}`;
  }
  refreshGameList();
}

/* --------------------------------------------------------------
   Other games (modules/game_manager.py's GAME_REGISTRY): one switch
   each. Minecraft has the full card below, so the list only shows
   when there's another game registered.
   -------------------------------------------------------------- */
let _gameListPrint = null;

async function refreshGameList() {
  const box = $('#game-list');
  if (!box) return;
  let games;
  try { games = (await api('/api/games')).games || []; } catch { return; }
  const others = games.filter(g => !g.detailed);
  const print = fingerprint(others);
  if (print === _gameListPrint) return;
  _gameListPrint = print;
  box.hidden = others.length === 0;
  box.innerHTML = '<div class="card-header">Other games</div>';
  for (const g of others) {
    const row = document.createElement('div');
    row.className = 'game-list-row';
    const name = document.createElement('span');
    name.textContent = g.label;
    const state = document.createElement('span');
    state.className = 'game-sub';
    state.textContent = g.running ? 'Running' : g.enabled ? 'Starting…' : 'Off';
    const sw = document.createElement('label');
    sw.className = 'switch';
    const input = document.createElement('input');
    input.type = 'checkbox';
    input.checked = !!g.enabled;
    input.setAttribute('aria-label', g.label);
    input.addEventListener('change', async () => {
      input.disabled = true;
      try {
        await api('/api/game/toggle', { method: 'POST', csrf: true, body: { game: g.game, enabled: input.checked } });
      } catch (e) {
        input.checked = !input.checked;
        state.textContent = `Couldn't switch: ${e.message}`;
      } finally {
        input.disabled = false;
        _gameListPrint = null;
      }
    });
    const knob = document.createElement('span');
    knob.className = 'switch-slider';
    sw.append(input, knob);
    row.append(name, state, sw);
    box.appendChild(row);
  }
}

/* --------------------------------------------------------------
   Lumi's mood over the live view (modules/emotional_state.py), and a
   red flash on the card when her Minecraft body takes damage.
   -------------------------------------------------------------- */
const MOOD_BARS = [
  ['valence', 'Mood', v => (v + 1) / 2],
  ['arousal', 'Energy', v => v],
  ['frustration', 'Frustration', v => v],
  ['curiosity', 'Curiosity', v => v],
  ['boredom', 'Boredom', v => v],
];
let _lastGameHealth = null;

function renderGameMood(mood) {
  const box = $('#game-mood');
  if (!box) return;
  box.hidden = !mood;
  if (!mood) return;
  const rows = MOOD_BARS.map(([key, label, scale]) => {
    const pct = Math.round(Math.max(0, Math.min(1, scale(mood[key] ?? 0))) * 100);
    return `<div class="game-mood-row"><span>${label}</span>` +
           `<span class="game-mood-bar"><span class="game-mood-fill game-mood-${key}" style="width:${pct}%"></span></span></div>`;
  }).join('');
  const frame = mood.frame ? `<div class="game-mood-frame">${escapeHtml(String(mood.frame))}</div>` : '';
  box.innerHTML = frame + rows;
}

function flashIfHurt(health) {
  if (health == null) { _lastGameHealth = null; return; }
  if (_lastGameHealth != null && health < _lastGameHealth - 0.01) {
    const card = $('#game-card');
    if (card) {
      card.classList.remove('game-hurt');
      void card.offsetWidth;            // restart the animation
      card.classList.add('game-hurt');
    }
  }
  _lastGameHealth = health;
}

async function sendGameDirective() {
  const input = $('#game-directive-text');
  const button = $('#game-directive-send');
  const note = $('#game-directive-msg');
  const text = input.value.trim();
  if (!text) { input.focus(); return; }
  button.disabled = true;
  try {
    const r = await api('/api/games/minecraft/directive', {
      method: 'POST', csrf: true, body: { text },
    });
    input.value = '';
    note.classList.remove('error');
    note.textContent = r.message || 'Sent.';
    refreshGameCard();
  } catch (e) {
    note.classList.add('error');
    note.textContent = e.message;
  } finally {
    button.disabled = false;
    input.focus();
  }
}

/* Agent model selector: Local always, cloud providers only once their key
   is set (GET /api/game/agent_model). A 409 (no key) leaves it unchanged. */
let _gameModelChoice = 'local';
let _gameModelBusy = false;

async function loadGameAgentModels() {
  const sel = $('#game-model');
  if (!sel || _gameModelBusy) return;
  let data;
  try { data = await api('/api/game/agent_model?game=minecraft'); } catch { return; }
  const opts = data.options || [{ choice: 'local', label: 'Local' }];
  const print = opts.map(o => o.choice).join(',');
  if (sel.dataset.print !== print) {
    sel.dataset.print = print;
    sel.innerHTML = '';
    for (const o of opts) {
      const opt = document.createElement('option');
      opt.value = o.choice;
      opt.textContent = o.label;
      opt.title = o.model || '';
      sel.appendChild(opt);
    }
  }
  _gameModelChoice = data.agent_model || 'local';
  if (!opts.some(o => o.choice === _gameModelChoice)) {
    // Chosen before its key was removed: show it so the pause makes sense.
    const opt = document.createElement('option');
    opt.value = _gameModelChoice;
    opt.textContent = `${_gameModelChoice} (no key)`;
    sel.appendChild(opt);
  }
  if (document.activeElement !== sel) sel.value = _gameModelChoice;
}

async function setGameAgentModel(choice, resume = false) {
  const sel = $('#game-model');
  const msg = $('#game-model-msg');
  const resumeBtn = $('#game-model-resume');
  _gameModelBusy = true;
  sel.disabled = true;
  resumeBtn.disabled = true;
  try {
    const r = await api('/api/game/agent_model', {
      method: 'POST', csrf: true, body: { game: 'minecraft', agent_model: choice },
    });
    _gameModelChoice = r.agent_model;
    msg.hidden = true;
    if (resume) resumeBtn.hidden = true;
    refreshGameCard();
  } catch (e) {
    sel.value = _gameModelChoice;            // didn't switch
    msg.hidden = false;
    msg.textContent = e.message;
  } finally {
    sel.disabled = false;
    resumeBtn.disabled = false;
    _gameModelBusy = false;
  }
}

function gameModelText(m) {
  if (!m) return '';
  return m.model ? `${m.label} (${m.model})` : m.label;
}

async function onGameToggle(enabled) {
  const toggle = $('#game-toggle');
  _gameBusy = true;
  toggle.disabled = true;
  $('#game-sub').textContent = enabled ? 'Starting…' : 'Stopping…';
  try {
    const s = await api('/api/game/toggle', {
      method: 'POST', csrf: true, body: { game: 'minecraft', enabled },
    });
    renderGameCard(s);
  } catch (e) {
    toggle.checked = !enabled;
    const err = $('#game-error');
    err.hidden = false;
    err.textContent = `Couldn't ${enabled ? 'start' : 'stop'} Minecraft AI: ${e.message}`;
  } finally {
    toggle.disabled = false;
    _gameBusy = false;
  }
}

function renderGameCard(s) {
  const agent = s.agent || {};
  const bot = s.bot || {};
  $('#game-toggle').checked = !!s.enabled;

  const paused = agent.running && s.loop_state === 'paused_cloud_error';
  const model = gameModelText(s.agent_model);
  let sub;
  if (agent.crashed) sub = 'Game agent crashed';
  else if (paused) {
    const p = s.cloud_pause || {};
    sub = /key not set/.test(p.error || '')
      ? `Minecraft agent paused: ${p.error}`
      : `Paused · ${p.provider || 'cloud model'} error: ${p.error || 'unknown'}`;
  }
  else if (agent.running) sub = (!s.loop_state || s.loop_state === 'running'
    ? 'Running' : `Running · ${s.loop_state}`) + (model ? ` · ${model}` : '');
  else if (s.enabled) sub = 'Starting…';
  else sub = model ? `Off · ${model}` : 'Off';
  const botState = bot.running ? 'bot.js started by Lumi'
    : s.bot_external ? 'bot.js already running'
    : bot.crashed ? 'bot.js crashed'
    : s.enabled ? 'bot.js not reachable' : '';
  $('#game-sub').textContent = botState && !paused ? `${sub} · ${botState}` : sub;
  if (!_gameModelBusy) $('#game-model-resume').hidden = !paused;

  $('#game-thought').textContent = s.thought || (agent.running ? 'Thinking…' : '—');
  const la = s.last_action;
  $('#game-last-action').textContent = la
    ? `last action: ${la.name} — ${la.admitted ? 'admitted' : `refused (${la.reason})`}` : '';

  const meta = [];
  if (s.goal) meta.push(`goal: ${s.goal}`);
  if (s.health != null) meta.push(`health ${s.health}/20`);
  if (s.food != null) meta.push(`hunger ${s.food}/20`);
  if (s.position) meta.push(`at ${Math.round(s.position.x)}, ${Math.round(s.position.y)}, ${Math.round(s.position.z)}`);
  $('#game-meta').textContent = meta.join(' · ');
  renderGameMood(s.mood);
  flashIfHurt(s.hud && s.hud.health != null ? s.hud.health : s.health);
  renderHud(s.hud);
  renderGameServer(s.server);
  $('#game-order').textContent = !agent.running ? ''
    : s.mode === 'follow' ? 'Order: following you'
    : s.mode === 'stay' ? 'Order: staying put'
    : s.order ? `Order: ${s.order}`
    : 'No order: playing on her own';

  const crashed = [agent, bot].filter(c => c.crashed);
  const err = $('#game-error');
  err.hidden = crashed.length === 0;
  err.textContent = crashed.map(c =>
    `Exited with code ${c.exit_code}. See ${c.log}\n` + (c.last_output || []).join('\n')
  ).join('\n\n');

  // Only rebuild the iframe when the URL changes, so the 3D scene
  // isn't reloaded on every poll.
  const url = s.viewer_port ? `http://localhost:${s.viewer_port}/` : null;
  if (url !== _gameViewerUrl) {
    _gameViewerUrl = url;
    const viewer = $('#game-viewer');
    viewer.innerHTML = '';
    if (url) {
      const frame = document.createElement('iframe');
      frame.src = url;
      frame.title = "Lumi's first-person view in Minecraft";
      viewer.appendChild(frame);
    } else {
      const note = document.createElement('div');
      note.className = 'empty';
      note.textContent = 'Live view appears here once the bot is in a world.';
      viewer.appendChild(note);
    }
  }
}

/* --------------------------------------------------------------
   Minecraft HUD — health, hunger, armor, hotbar and inventory,
   from GET /api/game/status (bot.js's /status). Re-rendered only
   when the data changes.
   -------------------------------------------------------------- */
const MC_PIXELS = {
  // 9x9 pixel art. Letters index the palette; '.' is transparent.
  heart:  ['.XX...XX.', 'XRRX.XRRX', 'XRWRXRRRX', 'XRRRRRRRX', 'XRRRRRRRX',
           '.XRRRRRX.', '..XRRRX..', '...XRX...', '....X....'],
  food:   ['......XX.', '.....XWWX', '....XWWX.', '..XXBXX..', '.XBBBBX..',
           'XBBBBBX..', 'XBBBBX...', 'XBBBX....', '.XXX.....'],
  armor:  ['XX.....XX', 'XGX...XGX', 'XGGXXXGGX', '.XGGGGGX.', '.XGGGGGX.',
           '.XGGGGGX.', '.XGGGGGX.', '.XGGGGGX.', '..XXXXX..'],
};
const MC_PALETTES = {
  heart: { full: { X: '#3b0000', R: '#e0262a', W: '#ffd5d5' }, empty: { X: '#3b0000', R: '#2b1214', W: '#2b1214' } },
  food:  { full: { X: '#3b2410', B: '#b8672b', W: '#f1ece1' }, empty: { X: '#3b2410', B: '#2a2016', W: '#2a2016' } },
  armor: { full: { X: '#4a4a4a', G: '#dcdcdc' },               empty: { X: '#4a4a4a', G: '#222' } },
};

function mcIconUrl(rows, palette) {
  let rects = '';
  rows.forEach((row, y) => [...row].forEach((c, x) => {
    if (palette[c]) rects += `<rect x="${x}" y="${y}" width="1" height="1" fill="${palette[c]}"/>`;
  }));
  const svg = `<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 9 9" shape-rendering="crispEdges">${rects}</svg>`;
  return `url("data:image/svg+xml,${encodeURIComponent(svg)}")`;
}

let _mcSpritesReady = false;
function ensureMcSprites() {
  if (_mcSpritesReady) return;
  _mcSpritesReady = true;
  const root = document.documentElement.style;
  for (const kind of Object.keys(MC_PIXELS)) {
    root.setProperty(`--mc-${kind}-full`, mcIconUrl(MC_PIXELS[kind], MC_PALETTES[kind].full));
    root.setProperty(`--mc-${kind}-empty`, mcIconUrl(MC_PIXELS[kind], MC_PALETTES[kind].empty));
  }
}

// Ten icons, two points each, like the game's bars.
function mcBar(el, kind, value) {
  const v = Math.max(0, Math.min(20, Number(value) || 0));
  let html = '';
  for (let i = 0; i < 10; i++) {
    const fill = v >= 2 * i + 2 ? 100 : v >= 2 * i + 1 ? 50 : 0;
    html += `<span class="mc-icon mc-${kind}"><i style="width:${fill}%"></i></span>`;
  }
  el.innerHTML = html;
  el.setAttribute('aria-label', `${kind} ${Math.round(v * 10) / 10} of 20`);
}

let _hudPrint = null;
let _hudVersion = '1.19';
let _hudSlots = [];
const _mcNoTexture = new Set();

function mcSlotHtml(item, index, held) {
  const cls = `mc-slot${held ? ' held' : ''}${item ? '' : ' is-empty'}`;
  if (!item) return `<button type="button" class="${cls}" data-slot="${index}" tabindex="-1" aria-label="Empty slot"></button>`;
  const art = _mcNoTexture.has(item.name)
    ? `<span class="mc-label">${escapeHtml(item.display_name || item.name)}</span>`
    : `<img alt="" draggable="false" data-name="${escapeHtml(item.name)}"
            src="/api/games/minecraft/item/${encodeURIComponent(item.name)}.png?v=${encodeURIComponent(_hudVersion)}">`;
  const count = item.count > 1 ? `<span class="mc-count">${item.count}</span>` : '';
  let dur = '';
  if (item.max_durability && item.durability < item.max_durability) {
    const pct = Math.max(0, item.durability / item.max_durability);
    dur = `<span class="mc-dur"><i style="width:${pct * 100}%;background:hsl(${Math.round(pct * 120)},80%,45%)"></i></span>`;
  }
  return `<button type="button" class="${cls}" data-slot="${index}"
                  aria-label="${escapeHtml(item.display_name || item.name)} ×${item.count}">${art}${count}${dur}</button>`;
}

function renderHud(hud) {
  hud = hud || { online: false };
  const print = fingerprint(hud);
  if (print === _hudPrint) return;
  _hudPrint = print;
  ensureMcSprites();

  const box = $('#mc-hud');
  if (!box) return;
  const online = !!hud.online;
  box.classList.toggle('offline', !online);
  const conn = $('#mc-conn');
  conn.classList.toggle('ok', online);
  const mode = hud.auth === 'microsoft' ? 'Microsoft account' : 'offline mode';
  $('#mc-conn-text').textContent = online
    ? `Connected as ${hud.username || 'LumiBot'} (${mode}) · ${hud.server || ''}${hud.version ? ' · ' + hud.version : ''}`
    : `Offline${hud.reason ? ': ' + hud.reason : ''}`;

  if (hud.version) _hudVersion = hud.version;
  mcBar($('#mc-health'), 'heart', online ? hud.health : 0);
  mcBar($('#mc-food'), 'food', online ? hud.food : 0);
  const armor = $('#mc-armor');
  armor.hidden = !(online && hud.armor > 0);   // the game hides an empty armor bar
  if (!armor.hidden) mcBar(armor, 'armor', hud.armor);

  _hudSlots = online && Array.isArray(hud.slots) ? hud.slots : [];
  const held = online ? hud.held_slot : -1;
  let main = '', bar = '';
  for (let i = 9; i < 36; i++) main += mcSlotHtml(_hudSlots[i], i, false);
  for (let i = 0; i < 9; i++) bar += mcSlotHtml(_hudSlots[i], i, i === held);
  $('#mc-main').innerHTML = main;
  $('#mc-hotbar').innerHTML = bar;
  // Items without a bundled texture show their name instead.
  $$('#mc-hud .mc-slot img').forEach(img => img.addEventListener('error', () => {
    _mcNoTexture.add(img.dataset.name);
    const label = document.createElement('span');
    label.className = 'mc-label';
    const item = _hudSlots.find(s => s && s.name === img.dataset.name);
    label.textContent = item ? (item.display_name || item.name) : img.dataset.name;
    img.replaceWith(label);
  }, { once: true }));
  if (!online) closeMcMenu();
}

function mcSlotItem(el) {
  const btn = el && el.closest('.mc-slot');
  return btn ? { btn, item: _hudSlots[Number(btn.dataset.slot)] } : {};
}

function placeNear(el, anchor) {
  const box = $('#mc-hud').getBoundingClientRect();
  const r = anchor.getBoundingClientRect();
  el.style.left = `${Math.max(0, Math.min(r.left - box.left, box.width - el.offsetWidth))}px`;
  // Below the slot, or above it when that would run past the panel.
  const below = r.bottom - box.top + 4;
  el.style.top = below + el.offsetHeight > box.height
    ? `${Math.max(0, r.top - box.top - el.offsetHeight - 4)}px` : `${below}px`;
}

function showMcTip(e) {
  const { btn, item } = mcSlotItem(e.target);
  const tip = $('#mc-tip');
  if (!btn || !item || !tip) return;
  let sub = item.count > 1 ? `×${item.count}` : '';
  if (item.max_durability) sub += `${sub ? ' · ' : ''}Durability ${item.durability} / ${item.max_durability}`;
  tip.innerHTML = `<div>${escapeHtml(item.display_name || item.name)}</div>` +
                  `<div class="sub">${escapeHtml(item.name)}${sub ? ' · ' + escapeHtml(sub) : ''}</div>`;
  tip.hidden = false;
  placeNear(tip, btn);
}

function hideMcTip() { const t = $('#mc-tip'); if (t) t.hidden = true; }

function closeMcMenu() { const m = $('#mc-menu'); if (m) m.hidden = true; }

function openMcMenu(e) {
  const { btn, item } = mcSlotItem(e.target);
  if (!btn || !item) return;
  hideMcTip();
  const menu = $('#mc-menu');
  menu.innerHTML = `
    <div class="mc-menu-title">${escapeHtml(item.display_name || item.name)} ×${item.count}</div>
    <button type="button" class="btn btn-sm" data-drop="1">Drop 1</button>
    ${item.count > 1 ? `<button type="button" class="btn btn-sm" data-drop="${item.count}">Drop stack (${item.count})</button>` : ''}
    <button type="button" class="btn btn-sm" data-drop="0">Cancel</button>`;
  menu.hidden = false;
  placeNear(menu, btn);
  menu.onclick = async (ev) => {
    const b = ev.target.closest('[data-drop]');
    if (!b) return;
    const count = Number(b.dataset.drop);
    closeMcMenu();
    if (!count) return;
    const note = $('#mc-hud-msg');
    try {
      const r = await api('/api/games/minecraft/action', {
        method: 'POST', csrf: true, body: { action: 'drop_item', args: { name: item.name, count } },
      });
      note.classList.toggle('error', !r.success);
      note.textContent = r.message || (r.success ? 'Dropped.' : 'Failed.');
      refreshGameCard();
    } catch (err) {
      note.classList.add('error');
      note.textContent = err.message;
    }
  };
  menu.querySelector('button')?.focus();
}

async function uploadMcSkin(file) {
  const note = $('#mc-skin-msg');
  if (!file) return;
  const fd = new FormData();
  fd.append('file', file, file.name);
  note.classList.remove('error');
  note.textContent = 'Uploading…';
  try {
    const res = await fetch('/api/games/minecraft/skin', {
      method: 'POST', credentials: 'same-origin',
      headers: { 'X-CSRF-Token': state.csrf || '' }, body: fd,
    });
    const data = await res.json().catch(() => ({}));
    if (!res.ok) throw new Error(data.error || `HTTP ${res.status}`);
    note.textContent = data.message || 'Skin updated.';
    loadMcSkin();
  } catch (e) {
    note.classList.add('error');
    note.textContent = e.message;
  }
}

function loadMcSkin() {
  const img = $('#mc-skin-img');
  if (!img) return;
  img.hidden = false;
  img.onerror = () => { img.hidden = true; };
  img.src = `/api/games/minecraft/skin?t=${Date.now()}`;
}

// ── Server connection ─────────────────────────────────────────────
let _serverPrint = null;

function renderGameServer(server) {
  server = server || {};
  const host = $('#game-server-host'), port = $('#game-server-port');
  // Fill the fields from the current server, but never while someone types.
  if (document.activeElement !== host && document.activeElement !== port) {
    if (server.host && !host.value) host.value = server.host;
    if (server.port && !port.value) port.value = server.port;
  }
  const print = fingerprint(server.lan_worlds || []);
  if (print === _serverPrint) return;
  _serverPrint = print;
  const lan = $('#game-lan');
  lan.innerHTML = (server.lan_worlds || []).map(w => `
    <button type="button" class="btn btn-sm lan-world${w.current ? ' current' : ''}"
            data-host="${escapeHtml(w.host)}" data-port="${escapeHtml(w.port)}"
            title="${w.current ? 'Connected' : 'Connect to this world'}">
      ${w.current ? '● ' : ''}${escapeHtml(w.name || 'LAN world')} · ${escapeHtml(w.host)}:${escapeHtml(w.port)}
    </button>`).join('');
}

async function switchGameServer(host, port) {
  const note = $('#game-server-msg');
  const button = $('#game-server-send');
  button.disabled = true;
  note.classList.remove('error');
  note.textContent = `Checking ${host}:${port}…`;
  try {
    const r = await api('/api/games/minecraft/server', {
      method: 'POST', csrf: true, body: { host, port: Number(port) },
    });
    $('#game-server-host').value = host;
    $('#game-server-port').value = port;
    note.textContent = r.message || 'Reconnecting.';
    refreshGameCard();
  } catch (e) {
    note.classList.add('error');
    note.textContent = e.message;
  } finally {
    button.disabled = false;
  }
}

let _mcHandlersBound = false;
function bindMcHud() {
  const hud = $('#mc-hud');
  hud.addEventListener('mouseover', showMcTip);
  hud.addEventListener('focusin', showMcTip);
  hud.addEventListener('mouseout', (e) => { if (!e.relatedTarget?.closest?.('.mc-slot')) hideMcTip(); });
  hud.addEventListener('focusout', hideMcTip);
  hud.addEventListener('click', (e) => { if (e.target.closest('.mc-slot')) openMcMenu(e); });
  $('#mc-skin-file').addEventListener('change', (e) => {
    uploadMcSkin(e.target.files[0]);
    e.target.value = '';
  });
  if (!_mcHandlersBound) {
    _mcHandlersBound = true;
    document.addEventListener('click', (e) => {
      if (!e.target.closest('#mc-menu') && !e.target.closest('.mc-slot')) closeMcMenu();
    });
    document.addEventListener('keydown', (e) => { if (e.key === 'Escape') closeMcMenu(); });
  }
  _hudPrint = null;
  renderHud({ online: false, reason: 'loading' });
  loadMcSkin();
}

function renderDashboardStats() {
  const s = state.status || {};
  const stats = [
    { label: 'Host',        value: s.host?.name || '—' },
    { label: 'History',     value: s.history_len ?? '—' },
    { label: 'AI thinking', value: s.ai_thinking ? 'yes' : 'no' },
    { label: 'AI speaking', value: s.ai_speaking ? 'yes' : 'no' },
    { label: 'Activity',    value: runtimeSummary(s.runtime) },
    { label: 'Events',      value: state.events.length },
  ];
  $('#dash-stats').innerHTML = stats.map(st => `
    <div class="stat">
      <div class="stat-label">${escapeHtml(st.label)}</div>
      <div class="stat-value">${escapeHtml(st.value)}</div>
    </div>
  `).join('');
}

function renderEventFilters() {
  const cats = ['all','ambient','heartbeat','memory','emotional',
                'mic','vts','discord','minecraft','system'];
  const el = $('#dash-filters');
  el.innerHTML = cats.map((c, i) =>
    `<button class="filter-chip ${i === 0 ? 'active' : ''}"
             data-cat="${c}">${c}</button>`
  ).join('');
  el.addEventListener('click', (e) => {
    const chip = e.target.closest('.filter-chip');
    if (!chip) return;
    $$('.filter-chip', el).forEach(c => c.classList.remove('active'));
    chip.classList.add('active');
    const cat = chip.dataset.cat;
    const filtered = cat === 'all'
      ? state.events
      : state.events.filter(ev => ev.category === cat);
    renderEvents(filtered);
  });
}

function renderEvents(events) {
  const el = $('#dash-events');
  if (!events.length) {
    el.innerHTML = `<div class="empty" style="padding:24px">
      No events yet.</div>`;
    return;
  }
  el.innerHTML = events.slice(-300).map(ev => `
    <div class="event-row">
      <span class="ts">${escapeHtml(ev.time || '')}</span>
      <span class="cat ${escapeHtml(ev.category || '')}">${escapeHtml(ev.category || '')}</span>
      <span class="ev-msg">${escapeHtml(ev.message ?? '')}</span>
    </div>
  `).join('');
  el.scrollTop = el.scrollHeight;
}

/* ==============================================================
   MEMORY BROWSER (Phase 10.11)
   ============================================================== */
const _memoryState = {
  items: [],
  total: 0,
  query: '',
  sort: 'recent',
  filter: '',            // '' = all of Lumi's memories, 'diary' = both sisters' diary entries (v1.3)
  expanded: null,
  searchMode: false,
};

async function renderMemory(main) {
  main.innerHTML = `
    <div class="page">
      <div class="page-header">
        <div>
          <h1 class="page-title">Memory</h1>
          <div class="page-sub" id="memory-count">Loading…</div>
        </div>
        <div class="row">
          <button class="btn btn-sm" id="memory-own">Their own opinions</button>
          <button class="btn btn-sm" id="memory-refresh">Refresh</button>
          <button class="btn btn-sm" id="memory-export">Export JSON</button>
          <button class="btn btn-sm btn-primary" id="memory-add">+ Add memory</button>
        </div>
      </div>
      <div class="page-scroll">
        <div class="memory-toolbar">
          <input class="input" id="memory-search" type="search" aria-label="Search memories"
                 placeholder="Search memories">
          <select class="select" id="memory-filter" aria-label="Which memories to show">
            <option value="">All memories</option>
            <option value="diary">Diary (both sisters)</option>
          </select>
          <select class="select" id="memory-sort" aria-label="Sort memories">
            <option value="recent">Newest first</option>
            <option value="oldest">Oldest first</option>
            <option value="importance">By importance</option>
          </select>
        </div>
        <div class="memory-table" id="memory-table">
          <div class="memory-empty">Loading…</div>
        </div>
      </div>
    </div>
  `;

  let searchTimer = null;
  $('#memory-search').addEventListener('input', () => {
    clearTimeout(searchTimer);
    searchTimer = setTimeout(() => loadMemories(), 300);
  });
  $('#memory-sort').addEventListener('change', () => loadMemories());
  $('#memory-filter').value = _memoryState.filter;
  $('#memory-filter').addEventListener('change', () => {
    _memoryState.filter = $('#memory-filter').value;
    $('#memory-search').disabled = !!_memoryState.filter;
    shell.decorateHeader($('#main-content'), 'memory');        // the diary may have its own seasonal banner
    loadMemories();
  });
  $('#memory-search').disabled = !!_memoryState.filter;
  $('#memory-own').addEventListener('click', () => { chooseCharactersTab('own'); navigate('personas'); });
  $('#memory-refresh').addEventListener('click', () => loadMemories());
  $('#memory-export').addEventListener('click', exportMemories);
  $('#memory-add').addEventListener('click', () => openMemoryModal('create'));

  await loadMemories();
}

async function loadMemories() {
  const tableEl = $('#memory-table');
  if (!tableEl) return;

  const filter = _memoryState.filter;
  const q = filter ? '' : ($('#memory-search')?.value || '').trim();
  const sort = ($('#memory-sort')?.value || 'recent');
  _memoryState.query = q;
  _memoryState.sort = sort;
  _memoryState.searchMode = !!q;

  let url;
  if (filter) {
    url = `/api/memories?type=${encodeURIComponent(filter)}&persona=all&limit=200&sort=${encodeURIComponent(sort)}`;
  } else if (q) {
    url = `/api/memories?q=${encodeURIComponent(q)}&limit=100`;
  } else {
    url = `/api/memories?limit=200&sort=${encodeURIComponent(sort)}`;
  }

  try {
    const res = await api(url);
    _memoryState.items = res.memories || [];
    _memoryState.total = res.total || 0;
    if (!q) sortItems();
    renderMemoryTable();
    updateMemoryCount();
  } catch (e) {
    tableEl.innerHTML = `<div class="memory-empty error" role="alert">
      Failed to load: ${escapeHtml(e.message)}</div>`;
  }
}

function sortItems() {
  const mode = _memoryState.sort;
  const arr = _memoryState.items;
  if (mode === 'oldest') {
    arr.sort((a, b) => (a.timestamp || '').localeCompare(b.timestamp || ''));
  } else if (mode === 'importance') {
    arr.sort((a, b) => (Number(b.importance ?? 0)) - (Number(a.importance ?? 0)));
  } else {
    arr.sort((a, b) => (b.timestamp || '').localeCompare(a.timestamp || ''));
  }
}

function updateMemoryCount() {
  const el = $('#memory-count');
  if (!el) return;
  const shown = _memoryState.items.length;
  const total = _memoryState.total;
  if (_memoryState.searchMode) {
    el.textContent = `${shown} semantic match${shown === 1 ? '' : 'es'} for "${_memoryState.query}"`;
  } else {
    el.textContent = _memoryState.filter === 'diary'
      ? `${shown} diary entr${shown === 1 ? 'y' : 'ies'}`
      : `Showing ${shown} of ${total} memories`;
  }
}

function renderMemoryTable() {
  const tableEl = $('#memory-table');
  if (!tableEl) return;

  if (!_memoryState.items.length) {
    tableEl.innerHTML = `<div class="memory-empty">
      ${_memoryState.searchMode
        ? `No memories matched "${escapeHtml(_memoryState.query)}".`
        : _memoryState.filter === 'diary'
          ? 'No diary entries yet. The sleep cycle writes one each night (or run !consolidate).'
          : 'No memories stored yet. Lumi will start remembering as you talk.'}
    </div>`;
    return;
  }

  tableEl.innerHTML = '';
  for (const mem of _memoryState.items) {
    tableEl.appendChild(buildMemoryRow(mem));
  }
}

function buildMemoryRow(mem) {
  const row = document.createElement('div');
  row.className = 'memory-row';
  if (_memoryState.expanded === mem.id && mem.id) {
    row.classList.add('expanded');
  }
  if (mem.id) row.dataset.id = mem.id;
  const isDiary = mem.type === 'diary';
  const foreign = !!mem.persona && mem.persona !== 'lumi';   // Lux's rows: read only here
  if (isDiary) row.classList.add('diary');
  if (foreign) row.classList.add(mem.persona);

  const star = document.createElement('div');
  const imp = Number(mem.importance ?? 0.5);
  if (isDiary) { star.className = 'memory-star'; star.textContent = '🌙'; star.setAttribute('aria-hidden', 'true'); }
  else if (imp >= 0.85) { star.className = 'memory-star star'; star.textContent = '★'; }
  else if (imp >= 0.6) { star.className = 'memory-star dot'; star.textContent = '·'; }
  else { star.className = 'memory-star'; star.textContent = ''; }
  row.appendChild(star);

  const fact = document.createElement('div');
  fact.className = 'memory-fact';
  fact.textContent = mem.fact || '(empty)';
  if (mem.replaced) { row.classList.add('replaced'); fact.append(' (replaced)'); }
  row.appendChild(fact);

  const time = document.createElement('div');
  time.className = 'memory-time';
  time.textContent = formatMemoryAge(mem.timestamp);
  row.appendChild(time);

  const val = document.createElement('div');
  if (isDiary && mem.persona_name) {
    val.className = 'memory-persona';
    val.textContent = mem.persona_name;
  } else if (mem.valence) {
    val.className = 'memory-valence has';
    val.textContent = mem.valence;
  } else {
    val.className = 'memory-valence';
    val.textContent = '—';
  }
  row.appendChild(val);

  const actions = document.createElement('div');
  actions.className = 'memory-actions';
  if (mem.id && foreign) {
    const hint = document.createElement('span');
    hint.className = 'muted';
    hint.style.fontSize = '11px';
    hint.textContent = 'read only';
    actions.appendChild(hint);
  } else if (mem.id) {
    const editBtn = document.createElement('button');
    editBtn.textContent = 'Edit';
    editBtn.addEventListener('click', (e) => {
      e.stopPropagation();
      openMemoryModal('edit', mem);
    });
    const delBtn = document.createElement('button');
    delBtn.className = 'danger';
    delBtn.textContent = 'Delete';
    delBtn.addEventListener('click', (e) => {
      e.stopPropagation();
      deleteMemory(mem.id);
    });
    actions.appendChild(editBtn);
    actions.appendChild(delBtn);
  } else {
    const hint = document.createElement('span');
    hint.className = 'muted';
    hint.style.fontSize = '11px';
    hint.textContent = 'search hit';
    actions.appendChild(hint);
  }
  row.appendChild(actions);

  if (mem.id) {
    const toggle = () => {
      if (_memoryState.expanded === mem.id) {
        _memoryState.expanded = null;
      } else {
        _memoryState.expanded = mem.id;
      }
      renderMemoryTable();
      const el = document.querySelector(`.memory-row[data-id="${CSS.escape(mem.id)}"]`);
      if (el) {
        el.scrollIntoView({ block: 'nearest', behavior: 'smooth' });
        el.focus({ preventScroll: true });
      }
    };
    // Focusable so the details can be opened from the keyboard; the
    // Edit/Delete buttons inside keep their own keys.
    row.tabIndex = 0;
    row.setAttribute('aria-expanded', String(_memoryState.expanded === mem.id));
    row.addEventListener('click', toggle);
    row.addEventListener('keydown', (e) => {
      if (e.target !== row) return;
      if (e.key === 'Enter' || e.key === ' ') {
        e.preventDefault();
        toggle();
      }
    });
  }

  if (_memoryState.expanded === mem.id && mem.id) {
    const detail = document.createElement('dl');
    detail.className = 'memory-detail';
    const pairs = [
      ['ID',         mem.id],
      ['Timestamp',  mem.timestamp || '(none)'],
      ['Importance', imp.toFixed(2)],
      ['Valence',    mem.valence || '(none)'],
      ['Session',    mem.session_id || '(none)'],
      ['Type',       mem.type || '(unknown)'],
      ...(mem.replaced ? [['Status',   'Replaced by a newer fact. She only uses it when you ask about before. Save it again to bring it back.']] : []),
      ['User',       mem.user_id || '(unknown)'],
    ];
    for (const [k, v] of pairs) {
      const dt = document.createElement('dt');
      dt.textContent = k;
      const dd = document.createElement('dd');
      dd.textContent = v;
      detail.appendChild(dt);
      detail.appendChild(dd);
    }
    detail.addEventListener('click', (e) => e.stopPropagation());
    row.appendChild(detail);
  }

  return row;
}

function formatMemoryAge(ts) {
  if (!ts) return '—';
  try {
    const d = new Date(ts);
    const diff = (Date.now() - d.getTime()) / 1000;
    if (diff < 60) return 'just now';
    if (diff < 3600) return `${Math.floor(diff/60)}m ago`;
    if (diff < 86400) return `${Math.floor(diff/3600)}h ago`;
    if (diff < 86400 * 7) return `${Math.floor(diff/86400)}d ago`;
    if (diff < 86400 * 30) return `${Math.floor(diff/86400/7)}w ago`;
    return d.toISOString().slice(0, 10);
  } catch {
    return ts.slice(0, 16);
  }
}

async function deleteMemory(id) {
  if (!confirm('Delete this memory permanently?')) return;
  try {
    await api(`/api/memories/${encodeURIComponent(id)}`, {
      method: 'DELETE', csrf: true,
    });
    if (_memoryState.expanded === id) _memoryState.expanded = null;
    await loadMemories();
  } catch (e) {
    alert('Delete failed: ' + e.message);
  }
}

function openMemoryModal(mode, existing = null) {
  const modal = openModal({
    title: mode === 'create' ? 'Add memory' : 'Edit memory',
  });
  const { card } = modal;

  const factField = document.createElement('div');
  factField.className = 'field';
  factField.innerHTML = '<label class="label">Fact</label>';
  const factInput = document.createElement('textarea');
  factInput.className = 'textarea';
  factInput.rows = 3;
  factInput.value = existing?.fact || '';
  factField.appendChild(factInput);
  card.appendChild(factField);

  const impField = document.createElement('div');
  impField.className = 'field';
  impField.innerHTML = '<label class="label">Importance (0.0 – 1.0)</label>';
  const impInput = document.createElement('input');
  impInput.type = 'number';
  impInput.min = '0';
  impInput.max = '1';
  impInput.step = '0.05';
  impInput.className = 'input';
  impInput.value = existing?.importance ?? 0.9;
  impField.appendChild(impInput);
  card.appendChild(impField);

  const valField = document.createElement('div');
  valField.className = 'field';
  valField.innerHTML = '<label class="label">Valence (single word, or blank)</label>';
  const valInput = document.createElement('input');
  valInput.type = 'text';
  valInput.className = 'input';
  valInput.placeholder = 'e.g. frustrated, excited, tired';
  valInput.value = existing?.valence || '';
  valField.appendChild(valInput);
  card.appendChild(valField);

  const actions = document.createElement('div');
  actions.className = 'modal-actions';
  const cancelBtn = document.createElement('button');
  cancelBtn.className = 'btn';
  cancelBtn.textContent = 'Cancel';
  cancelBtn.addEventListener('click', () => modal.close());
  const saveBtn = document.createElement('button');
  saveBtn.className = 'btn btn-primary';
  saveBtn.textContent = mode === 'create' ? 'Add' : 'Save';
  saveBtn.addEventListener('click', async () => {
    const fact = factInput.value.trim();
    if (!fact) { alert('Fact cannot be empty.'); return; }
    const importance = parseFloat(impInput.value);
    const valence = valInput.value.trim() || null;

    saveBtn.disabled = true;
    try {
      if (mode === 'create') {
        await api('/api/memories', {
          method: 'POST',
          body: { fact, importance, valence },
          csrf: true,
        });
      } else {
        await api(`/api/memories/${encodeURIComponent(existing.id)}`, {
          method: 'PATCH',
          body: { fact, importance, valence },
          csrf: true,
        });
      }
      modal.close();
      await loadMemories();
    } catch (e) {
      alert('Save failed: ' + e.message);
      saveBtn.disabled = false;
    }
  });
  actions.appendChild(cancelBtn);
  actions.appendChild(saveBtn);
  card.appendChild(actions);

  setTimeout(() => factInput.focus(), 50);
}

async function exportMemories() {
  try {
    const res = await api('/api/memories/export');
    const blob = new Blob(
      [JSON.stringify(res.memories || [], null, 2)],
      { type: 'application/json' },
    );
    const url = URL.createObjectURL(blob);
    const a = document.createElement('a');
    a.href = url;
    a.download = `lumi-memories-${new Date().toISOString().slice(0,10)}.json`;
    document.body.appendChild(a);
    a.click();
    a.remove();
    setTimeout(() => URL.revokeObjectURL(url), 1000);
  } catch (e) {
    alert('Export failed: ' + e.message);
  }
}

/* ==============================================================
   PERSONA EDITOR (Phase 10.10)
   ============================================================== */

const _personaState = {
  yaml: null,
  original: null,
  raw: '',
  rawOriginal: '',
  systemPrompt: '',
  dirty: false,
  activeSection: 'identity',
  backend: 'ruamel',
  preservesComments: true,
};

const PERSONA_SECTIONS = [
  {
    id: 'identity', label: 'Identity',
    fields: [
      { path: 'name', label: 'Name', type: 'text' },
      { path: 'greeting', label: 'Greeting', type: 'textarea', rows: 2 },
      { path: 'identity.birthday', label: 'Birthday', type: 'text' },
      { path: 'identity.birthday_note', label: 'Birthday Note', type: 'textarea', rows: 3 },
      { path: 'identity.presented_age', label: 'Presented Age', type: 'text' },
      { path: 'identity.presented_age_note', label: 'Presented Age Note', type: 'textarea', rows: 3 },
      { path: 'identity.species', label: 'Species', type: 'text' },
      { path: 'identity.pronouns', label: 'Pronouns', type: 'text' },
      { path: 'identity.self_description', label: 'Self Description', type: 'textarea', rows: 3 },
    ],
  },
  {
    id: 'appearance', label: 'Appearance',
    fields: [
      { path: 'appearance', label: 'Appearance', type: 'textarea', rows: 6 },
      { path: 'appearance_details.height', label: 'Height', type: 'text' },
      { path: 'appearance_details.signature_item', label: 'Signature Item', type: 'text' },
      { path: 'appearance_details.tells', label: 'Tells', type: 'list-str' },
    ],
  },
  {
    id: 'personality', label: 'Personality',
    fields: [
      { path: 'personality.description', label: 'Description', type: 'textarea', rows: 24 },
      { path: 'personality.core_trait_summary', label: 'Core Trait Summary', type: 'textarea', rows: 6 },
      { path: 'personality.values', label: 'Values', type: 'list-str' },
    ],
  },
  {
    id: 'traits', label: 'Trait Vector',
    fields: [
      { path: 'traits', label: '', type: 'traits' },
    ],
  },
  {
    id: 'frames', label: 'Cognitive Frames',
    fields: [
      { path: 'frames', label: '', type: 'obj-map',
        subfields: [
          { key: 'description', label: 'Description', type: 'text' },
          { key: 'tone', label: 'Tone Directive', type: 'textarea', rows: 3 },
        ] },
    ],
  },
  {
    id: 'modes', label: 'Personality Modes',
    fields: [
      { path: 'personality_modes', label: '', type: 'obj-map',
        subfields: [
          { key: 'description', label: 'Description', type: 'textarea', rows: 4 },
          { key: 'sample', label: 'Sample Line', type: 'textarea', rows: 2 },
        ] },
    ],
  },
  {
    id: 'backstory', label: 'Backstory & Lore',
    fields: [
      { path: 'backstory', label: 'Backstory', type: 'textarea', rows: 28 },
      { path: 'lore_notes', label: 'Lore Notes', type: 'list-obj',
        subfields: [
          { key: 'concept', label: 'Concept', type: 'text' },
          { key: 'detail', label: 'Detail', type: 'textarea', rows: 4 },
        ] },
    ],
  },
  {
    id: 'relationship', label: 'Relationship',
    fields: [
      { path: 'relationship_to_<host>', label: 'Relationship to Host', type: 'textarea', rows: 12 },
      { path: 'duo_dynamic', label: 'Duo Dynamic', type: 'textarea', rows: 6 },
      { path: 'love_language.primary', label: 'Love Language (Primary)', type: 'textarea', rows: 3 },
    ],
  },
  {
    id: 'voice', label: 'Voice & Speech',
    fields: [
      { path: 'voice_and_speech.cadence', label: 'Cadence', type: 'textarea', rows: 16 },
      { path: 'voice_and_speech.vocabulary', label: 'Vocabulary', type: 'textarea', rows: 10 },
      { path: 'voice_and_speech.praise_style', label: 'Praise Style', type: 'textarea', rows: 4 },
      { path: 'voice_and_speech.affection_style', label: 'Affection Style', type: 'textarea', rows: 5 },
      { path: 'voice_and_speech.output_format', label: 'Output Format', type: 'textarea', rows: 4 },
      { path: 'voice_and_speech.voice_performance.description',
        label: 'Voice Performance — Description', type: 'textarea', rows: 4 },
      { path: 'voice_and_speech.voice_performance.rules',
        label: 'Voice Performance — Rules', type: 'list-str' },
    ],
  },
  {
    id: 'preferences', label: 'Preferences',
    fields: [
      { path: 'favorites', label: 'Favorites', type: 'kv' },
      { path: 'likes', label: 'Likes', type: 'list-str' },
      { path: 'dislikes', label: 'Dislikes', type: 'list-str' },
      { path: 'quirks', label: 'Quirks', type: 'list-str' },
      { path: 'habits', label: 'Habits', type: 'list-str' },
      { path: 'daily_rhythm', label: 'Daily Rhythm', type: 'kv' },
    ],
  },
  {
    id: 'inner', label: 'Inner Life',
    fields: [
      { path: 'fears', label: 'Fears', type: 'list-str' },
      { path: 'insecurities', label: 'Insecurities', type: 'list-str' },
      { path: 'private_wishes', label: 'Private Wishes', type: 'list-str' },
      { path: 'things_she_is_bad_at', label: 'Things She Is Bad At', type: 'list-str' },
      { path: 'private_pride', label: 'Private Pride', type: 'list-str' },
    ],
  },
  {
    id: 'signature', label: 'Signature & Bits',
    fields: [
      { path: 'signature_phrases', label: 'Signature Phrases', type: 'kv' },
      { path: 'recurring_bits', label: 'Recurring Bits', type: 'list-str' },
    ],
  },
  {
    id: 'rules', label: 'Rules',
    fields: [
      { path: 'rules', label: 'Behavioral Rules', type: 'list-str' },
    ],
  },
  {
    id: 'examples', label: 'Example Dialogue',
    fields: [
      { path: 'example_dialogue',       label: 'Roommate / Tsundere',         type: 'textarea', rows: 16 },
      { path: 'example_dialogue_extra', label: 'Vulnerability & Continuity',  type: 'textarea', rows: 16 },
      { path: 'example_dialogue_duo',   label: 'Duo / Partner-in-Crime',      type: 'textarea', rows: 16 },
    ],
  },
];

const TRAIT_DESCRIPTIONS = {
  playfulness:  'How often she reaches for a joke.',
  intelligence: 'Raw reasoning horsepower.',
  chaos:        'How far off-script she goes.',
  empathy:      'How much she registers your state.',
  sarcasm:      'Dry delivery frequency.',
  warmth:       'How openly affectionate she is.',
  curiosity:    'How much she asks follow-ups.',
  patience:     'How long before frustration bites.',
};

function getPath(obj, path) {
  return path.split('.').reduce(
    (o, k) => (o == null ? undefined : o[k]),
    obj,
  );
}

function setPath(obj, path, value) {
  const parts = path.split('.');
  let cur = obj;
  for (let i = 0; i < parts.length - 1; i++) {
    const k = parts[i];
    if (cur[k] == null || typeof cur[k] !== 'object') cur[k] = {};
    cur = cur[k];
  }
  cur[parts[parts.length - 1]] = value;
}

function markPersonaDirty() {
  _personaState.dirty = true;
  const saveBtn   = $('#persona-save');
  const revertBtn = $('#persona-revert');
  if (saveBtn)   saveBtn.disabled = false;
  if (revertBtn) revertBtn.disabled = false;
}

/* The Characters page (characters_page.js): who's in the chat, each sister's profile, and voices. */
function characterTabs() {
  return [
    { id: 'cast', label: 'Who’s in the chat', about: 'Pick who answers you, and add characters of your own.',
      mount: (host, { open }) => mountCast(host, { api, navigate, editProfile: open }) },
    { id: 'lumi', label: 'Lumi', about: 'Her traits, personality, lore, voice and rules.', mount: mountLumiProfile },
    { id: 'lux', label: 'Lux', about: 'Who she is, how she talks, her past and her voice.', mount: mountLuxProfile },
    { id: 'own', label: 'Their own', about: 'What Lumi and Lux keep about themselves, and what they may do on their own.',
      mount: (host) => mountOwn(host, { api }) },
    { id: 'voice', label: 'Voices', about: 'Pick the Fish Audio voice each of them speaks with. You hear a change on her next line.',
      mount: (host) => mountVoices(host, { api }) },
  ];
}

async function mountLuxProfile(host) {
  const wrap = document.createElement('div');
  wrap.className = 'persona-wrap';
  host.append(wrap);
  let voices = [];
  try { voices = (await api('/api/voices')).voices || []; } catch (_) { /* Lumi's voice only */ }
  return renderLuxProfile(wrap, { api, voices });
}

async function mountLumiProfile(host) {
  host.innerHTML = `
    <div class="row persona-actions">
      <button class="btn btn-sm" id="persona-reload">Reload from disk</button>
      <button class="btn btn-sm" id="persona-preview">Preview Prompt</button>
      <button class="btn btn-sm" id="persona-revert" disabled>Revert</button>
      <button class="btn btn-sm btn-primary" id="persona-save" disabled>Save</button>
    </div>
    <div id="persona-banner"></div>
    <div class="persona-wrap">
      <aside class="persona-sidebar" id="persona-sidebar"></aside>
      <div class="persona-main">
        <div class="persona-fields" id="persona-fields"></div>
      </div>
    </div>
  `;

  $('#persona-save').addEventListener('click', savePersona);
  $('#persona-revert').addEventListener('click', revertPersona);
  $('#persona-preview').addEventListener('click', previewPrompt);
  $('#persona-reload').addEventListener('click', reloadPersonaFromDisk);

  if (!_personaState.yaml) {
    const ok = await loadPersonaFromServer();
    if (!ok || !host.isConnected) return;
  } else if (_personaState.dirty) {
    $('#persona-save').disabled = false;
    $('#persona-revert').disabled = false;
  }

  renderPersonaBanner();
  renderPersonaSidebar();
  renderPersonaPanel();
}

function renderPersonaBanner() {
  const el = $('#persona-banner');
  if (!el) return;
  el.innerHTML = '';
  if (_personaState.preservesComments) return;

  const banner = document.createElement('div');
  banner.className = 'persona-banner persona-banner-warn';
  banner.innerHTML =
    '<strong>Comment preservation is off.</strong> ' +
    'The <code>ruamel.yaml</code> package is not installed, so saving will ' +
    'rewrite <code>lumi.yaml</code> without its comments. ' +
    'Run <code>pip install ruamel.yaml</code> and restart the server to fix this. ' +
    'All structured edits still work.';
  el.appendChild(banner);
}

async function loadPersonaFromServer() {
  try {
    const res = await api('/api/persona');
    _personaState.yaml              = res.yaml;
    _personaState.original          = JSON.parse(JSON.stringify(res.yaml));
    _personaState.raw               = res.raw;
    _personaState.rawOriginal       = res.raw;
    _personaState.systemPrompt      = res.system_prompt;
    _personaState.backend           = res.backend || 'ruamel';
    _personaState.preservesComments = res.preserves_comments !== false;
    _personaState.dirty             = false;
    const saveBtn   = $('#persona-save');
    const revertBtn = $('#persona-revert');
    if (saveBtn)   saveBtn.disabled = true;
    if (revertBtn) revertBtn.disabled = true;
    return true;
  } catch (e) {
    const panel = $('#persona-fields');
    if (panel) {
      panel.innerHTML = `<div class="memory-empty">
        Failed to load persona: ${escapeHtml(e.message)}</div>`;
    }
    return false;
  }
}

async function reloadPersonaFromDisk() {
  if (_personaState.dirty && !confirm('Discard unsaved changes and reload from disk?')) {
    return;
  }
  _personaState.yaml = null;
  await loadPersonaFromServer();
  renderPersonaBanner();
  renderPersonaSidebar();
  renderPersonaPanel();
}

function renderPersonaSidebar() {
  const side = $('#persona-sidebar');
  side.innerHTML = '';

  for (const sec of PERSONA_SECTIONS) {
    const item = document.createElement('div');
    item.className = 'persona-nav-item' +
      (sec.id === _personaState.activeSection ? ' active' : '');
    item.textContent = sec.label;
    item.addEventListener('click', () => {
      _personaState.activeSection = sec.id;
      renderPersonaSidebar();
      renderPersonaPanel();
    });
    side.appendChild(item);
  }

  const rawItem = document.createElement('div');
  rawItem.className = 'persona-nav-item persona-nav-raw' +
    (_personaState.activeSection === '__raw__' ? ' active' : '');
  rawItem.textContent = 'Raw YAML';
  rawItem.addEventListener('click', () => {
    _personaState.activeSection = '__raw__';
    renderPersonaSidebar();
    renderPersonaPanel();
  });
  side.appendChild(rawItem);
}

function renderPersonaPanel() {
  const panel = $('#persona-fields');
  panel.innerHTML = '';

  if (_personaState.activeSection === '__raw__') {
    renderRawEditor(panel);
    return;
  }

  const sec = PERSONA_SECTIONS.find(s => s.id === _personaState.activeSection);
  if (!sec) return;

  const h = document.createElement('h2');
  h.className = 'persona-section-title';
  h.textContent = sec.label;
  panel.appendChild(h);

  for (const field of sec.fields) {
    panel.appendChild(renderPersonaField(field));
  }
}

function renderRawEditor(panel) {
  const wrap = document.createElement('div');
  wrap.className = 'persona-raw';

  const help = document.createElement('div');
  help.className = 'persona-raw-help';
  help.textContent = 'Direct YAML editor. The whole file is shown, comments included. Save validates and rewrites it.';
  wrap.appendChild(help);

  const ta = document.createElement('textarea');
  ta.className = 'persona-raw-textarea';
  ta.spellcheck = false;
  ta.value = _personaState.raw;

  ta.addEventListener('input', () => {
    _personaState.raw = ta.value;
    markPersonaDirty();
  });

  wrap.appendChild(ta);
  panel.appendChild(wrap);
}

function renderPersonaField(field) {
  const wrap = document.createElement('div');
  wrap.className = 'persona-field';

  if (field.type !== 'traits' && field.type !== 'obj-map' && field.label) {
    const lbl = document.createElement('label');
    lbl.className = 'persona-label';
    lbl.textContent = field.label;
    wrap.appendChild(lbl);
  }

  const value = getPath(_personaState.yaml, field.path);

  switch (field.type) {
    case 'text':
      wrap.appendChild(buildTextInput(field, value, false));
      break;
    case 'textarea':
      wrap.appendChild(buildTextInput(field, value, true));
      break;
    case 'list-str':
      wrap.appendChild(buildListStr(field, value));
      break;
    case 'list-obj':
      wrap.appendChild(buildListObj(field, value));
      break;
    case 'kv':
      wrap.appendChild(buildKV(field, value));
      break;
    case 'obj-map':
      wrap.appendChild(buildObjMap(field, value));
      break;
    case 'traits':
      wrap.appendChild(buildTraits(field, value));
      break;
    default:
      wrap.appendChild(buildTextInput(field, value, false));
  }

  return wrap;
}

function buildTextInput(field, value, isTextarea) {
  let el;
  if (isTextarea) {
    el = document.createElement('textarea');
    el.className = 'persona-textarea';
    el.rows = field.rows || 4;
    el.value = value == null ? '' : String(value);
  } else {
    el = document.createElement('input');
    el.type = 'text';
    el.className = 'persona-input';
    el.value = value == null ? '' : String(value);
  }
  el.addEventListener('input', () => {
    setPath(_personaState.yaml, field.path, el.value);
    markPersonaDirty();
  });
  return el;
}

function buildListStr(field, value) {
  const arr = Array.isArray(value) ? value.slice() : [];
  const container = document.createElement('div');
  container.className = 'persona-list';

  const rebuild = (next) => {
    setPath(_personaState.yaml, field.path, next);
    markPersonaDirty();
    container.innerHTML = '';
    renderRows(next);
  };

  const renderRows = (items) => {
    items.forEach((item, idx) => {
      const row = document.createElement('div');
      row.className = 'persona-list-row';

      const ta = document.createElement('textarea');
      ta.className = 'persona-textarea persona-list-textarea';
      ta.rows = 2;
      ta.value = item == null ? '' : String(item);
      ta.addEventListener('input', () => {
        const next = items.slice();
        next[idx] = ta.value;
        setPath(_personaState.yaml, field.path, next);
        markPersonaDirty();
      });

      const removeBtn = document.createElement('button');
      removeBtn.className = 'persona-remove';
      removeBtn.textContent = '×';
      removeBtn.title = 'Remove';
      removeBtn.addEventListener('click', () => {
        const next = items.slice();
        next.splice(idx, 1);
        rebuild(next);
      });

      row.appendChild(ta);
      row.appendChild(removeBtn);
      container.appendChild(row);
    });

    const addBtn = document.createElement('button');
    addBtn.className = 'persona-add';
    addBtn.textContent = '+ Add item';
    addBtn.addEventListener('click', () => {
      const next = items.slice();
      next.push('');
      rebuild(next);
    });
    container.appendChild(addBtn);
  };

  renderRows(arr);
  return container;
}

function buildListObj(field, value) {
  const arr = Array.isArray(value) ? value.slice() : [];
  const subfields = field.subfields || [];
  const container = document.createElement('div');
  container.className = 'persona-list-obj';

  const rebuild = (next) => {
    setPath(_personaState.yaml, field.path, next);
    markPersonaDirty();
    container.innerHTML = '';
    renderItems(next);
  };

  const renderItems = (items) => {
    items.forEach((item, idx) => {
      item = item && typeof item === 'object' ? item : {};
      const card = document.createElement('div');
      card.className = 'persona-list-obj-card';

      const header = document.createElement('div');
      header.className = 'persona-list-obj-header';
      const num = document.createElement('span');
      num.className = 'persona-list-obj-num';
      num.textContent = `#${idx + 1}`;
      const removeBtn = document.createElement('button');
      removeBtn.className = 'persona-remove';
      removeBtn.textContent = '×';
      removeBtn.title = 'Remove';
      removeBtn.addEventListener('click', () => {
        const next = items.slice();
        next.splice(idx, 1);
        rebuild(next);
      });
      header.appendChild(num);
      header.appendChild(removeBtn);
      card.appendChild(header);

      for (const sf of subfields) {
        const row = document.createElement('div');
        row.className = 'persona-list-obj-field';

        const lbl = document.createElement('label');
        lbl.className = 'persona-label-sm';
        lbl.textContent = sf.label;
        row.appendChild(lbl);

        let input;
        if (sf.type === 'textarea') {
          input = document.createElement('textarea');
          input.className = 'persona-textarea';
          input.rows = sf.rows || 3;
        } else {
          input = document.createElement('input');
          input.type = 'text';
          input.className = 'persona-input';
        }
        input.value = item[sf.key] == null ? '' : String(item[sf.key]);
        input.addEventListener('input', () => {
          const next = items.slice();
          const cloned = Object.assign({}, next[idx]);
          cloned[sf.key] = input.value;
          next[idx] = cloned;
          setPath(_personaState.yaml, field.path, next);
          markPersonaDirty();
        });

        row.appendChild(input);
        card.appendChild(row);
      }

      container.appendChild(card);
    });

    const addBtn = document.createElement('button');
    addBtn.className = 'persona-add';
    addBtn.textContent = '+ Add entry';
    addBtn.addEventListener('click', () => {
      const next = items.slice();
      const blank = {};
      for (const sf of subfields) blank[sf.key] = '';
      next.push(blank);
      rebuild(next);
    });
    container.appendChild(addBtn);
  };

  renderItems(arr);
  return container;
}

function buildKV(field, value) {
  const obj = value && typeof value === 'object' && !Array.isArray(value)
    ? Object.assign({}, value)
    : {};
  const container = document.createElement('div');
  container.className = 'persona-kv';

  const rebuild = (next) => {
    setPath(_personaState.yaml, field.path, next);
    markPersonaDirty();
    container.innerHTML = '';
    renderRows(next);
  };

  const renderRows = (entries) => {
    const keys = Object.keys(entries);

    for (const key of keys) {
      const row = document.createElement('div');
      row.className = 'persona-kv-row';

      const keyInput = document.createElement('input');
      keyInput.type = 'text';
      keyInput.className = 'persona-input persona-kv-key';
      keyInput.value = key;
      keyInput.addEventListener('change', () => {
        const newKey = keyInput.value.trim();
        if (!newKey || newKey === key) {
          keyInput.value = key;
          return;
        }
        const next = {};
        for (const k of Object.keys(entries)) {
          if (k === key) next[newKey] = entries[k];
          else next[k] = entries[k];
        }
        rebuild(next);
      });

      const valInput = document.createElement('textarea');
      valInput.className = 'persona-textarea persona-kv-val';
      valInput.rows = 2;
      valInput.value = entries[key] == null ? '' : String(entries[key]);
      valInput.addEventListener('input', () => {
        const next = Object.assign({}, entries);
        next[key] = valInput.value;
        setPath(_personaState.yaml, field.path, next);
        markPersonaDirty();
      });

      const removeBtn = document.createElement('button');
      removeBtn.className = 'persona-remove';
      removeBtn.textContent = '×';
      removeBtn.title = 'Remove';
      removeBtn.addEventListener('click', () => {
        const next = Object.assign({}, entries);
        delete next[key];
        rebuild(next);
      });

      row.appendChild(keyInput);
      row.appendChild(valInput);
      row.appendChild(removeBtn);
      container.appendChild(row);
    }

    const addBtn = document.createElement('button');
    addBtn.className = 'persona-add';
    addBtn.textContent = '+ Add pair';
    addBtn.addEventListener('click', () => {
      let n = 1;
      while (entries[`key_${n}`] !== undefined) n++;
      const next = Object.assign({}, entries);
      next[`key_${n}`] = '';
      rebuild(next);
    });
    container.appendChild(addBtn);
  };

  renderRows(obj);
  return container;
}

function buildObjMap(field, value) {
  const obj = value && typeof value === 'object' && !Array.isArray(value)
    ? Object.assign({}, value)
    : {};
  const subfields = field.subfields || [];
  const container = document.createElement('div');
  container.className = 'persona-obj-map';

  const rebuild = (next) => {
    setPath(_personaState.yaml, field.path, next);
    markPersonaDirty();
    container.innerHTML = '';
    renderEntries(next);
  };

  const renderEntries = (entries) => {
    for (const name of Object.keys(entries)) {
      const data = entries[name] && typeof entries[name] === 'object'
        ? entries[name]
        : {};

      const card = document.createElement('div');
      card.className = 'persona-obj-card';

      const header = document.createElement('div');
      header.className = 'persona-obj-header';

      const nameInput = document.createElement('input');
      nameInput.type = 'text';
      nameInput.className = 'persona-input persona-obj-name';
      nameInput.value = name;
      nameInput.addEventListener('change', () => {
        const newName = nameInput.value.trim();
        if (!newName || newName === name) {
          nameInput.value = name;
          return;
        }
        const next = {};
        for (const k of Object.keys(entries)) {
          if (k === name) next[newName] = entries[k];
          else next[k] = entries[k];
        }
        rebuild(next);
      });

      const removeBtn = document.createElement('button');
      removeBtn.className = 'persona-remove';
      removeBtn.textContent = '×';
      removeBtn.title = 'Remove';
      removeBtn.addEventListener('click', () => {
        const next = Object.assign({}, entries);
        delete next[name];
        rebuild(next);
      });

      header.appendChild(nameInput);
      header.appendChild(removeBtn);
      card.appendChild(header);

      for (const sf of subfields) {
        const row = document.createElement('div');
        row.className = 'persona-obj-field';

        const lbl = document.createElement('label');
        lbl.className = 'persona-label-sm';
        lbl.textContent = sf.label;
        row.appendChild(lbl);

        let input;
        if (sf.type === 'textarea') {
          input = document.createElement('textarea');
          input.className = 'persona-textarea';
          input.rows = sf.rows || 3;
        } else {
          input = document.createElement('input');
          input.type = 'text';
          input.className = 'persona-input';
        }
        input.value = data[sf.key] == null ? '' : String(data[sf.key]);
        input.addEventListener('input', () => {
          const next = Object.assign({}, entries);
          const cloned = Object.assign({}, next[name]);
          cloned[sf.key] = input.value;
          next[name] = cloned;
          setPath(_personaState.yaml, field.path, next);
          markPersonaDirty();
        });

        row.appendChild(input);
        card.appendChild(row);
      }

      container.appendChild(card);
    }

    const addBtn = document.createElement('button');
    addBtn.className = 'persona-add';
    addBtn.textContent = '+ Add entry';
    addBtn.addEventListener('click', () => {
      let n = 1;
      while (entries[`new_${n}`] !== undefined) n++;
      const next = Object.assign({}, entries);
      const blank = {};
      for (const sf of subfields) blank[sf.key] = '';
      next[`new_${n}`] = blank;
      rebuild(next);
    });
    container.appendChild(addBtn);
  };

  renderEntries(obj);
  return container;
}

function buildTraits(field, value) {
  const traits = value && typeof value === 'object' && !Array.isArray(value)
    ? Object.assign({}, value)
    : {};
  const container = document.createElement('div');
  container.className = 'persona-traits';

  const known = Object.keys(TRAIT_DESCRIPTIONS);
  const extras = Object.keys(traits).filter(k => !known.includes(k));
  const order = [...known, ...extras];

  const update = (key, val) => {
    const next = Object.assign({}, traits);
    next[key] = val;
    setPath(_personaState.yaml, field.path, next);
    markPersonaDirty();
  };

  for (const key of order) {
    if (traits[key] === undefined) continue;
    const raw = Number(traits[key]);
    const cur = Number.isFinite(raw) ? raw : 0;

    const row = document.createElement('div');
    row.className = 'persona-trait';

    const head = document.createElement('div');
    head.className = 'persona-trait-head';

    const name = document.createElement('span');
    name.className = 'persona-trait-name';
    name.textContent = key;

    const num = document.createElement('span');
    num.className = 'persona-trait-val';
    num.textContent = cur.toFixed(2);

    head.appendChild(name);
    head.appendChild(num);

    const desc = document.createElement('div');
    desc.className = 'persona-trait-desc';
    desc.textContent = TRAIT_DESCRIPTIONS[key] || '';

    const slider = document.createElement('input');
    slider.type = 'range';
    slider.min = '0';
    slider.max = '1';
    slider.step = '0.05';
    slider.value = String(cur);
    slider.className = 'persona-trait-slider';
    slider.addEventListener('input', () => {
      const v = parseFloat(slider.value);
      num.textContent = v.toFixed(2);
      update(key, v);
    });

    row.appendChild(head);
    if (desc.textContent) row.appendChild(desc);
    row.appendChild(slider);
    container.appendChild(row);
  }

  return container;
}

function _deepCopy(obj) {
  return JSON.parse(JSON.stringify(obj));
}

async function savePersona() {
  const saveBtn = $('#persona-save');
  saveBtn.disabled = true;
  saveBtn.textContent = 'Saving…';

  try {
    let res;
    if (_personaState.activeSection === '__raw__') {
      res = await api('/api/persona/raw', {
        method: 'POST',
        body: { raw: _personaState.raw },
        csrf: true,
      });
      _personaState.yaml = null;
      await loadPersonaFromServer();
      renderPersonaBanner();
      renderPersonaSidebar();
      renderPersonaPanel();
    } else {
      res = await api('/api/persona', {
        method: 'PUT',
        body: { yaml: _personaState.yaml },
        csrf: true,
      });
      _personaState.original    = _deepCopy(_personaState.yaml);
      _personaState.rawOriginal = _personaState.raw;
    }

    _personaState.systemPrompt = res.system_prompt;
    _personaState.dirty = false;
    saveBtn.disabled = true;
    $('#persona-revert').disabled = true;
    flashSaved();
  } catch (e) {
    alert('Save failed: ' + e.message);
    saveBtn.disabled = false;
  } finally {
    saveBtn.textContent = 'Save';
  }
}

function flashSaved() {
  const sub = $('#persona-sub');
  if (!sub) return;
  const original = sub.textContent;
  sub.textContent = 'Saved. Prompt cache refreshed.';
  sub.classList.add('persona-saved');
  setTimeout(() => {
    sub.textContent = original;
    sub.classList.remove('persona-saved');
  }, 2000);
}

function revertPersona() {
  if (!confirm('Discard all unsaved changes?')) return;
  _personaState.yaml = _deepCopy(_personaState.original);
  _personaState.raw  = _personaState.rawOriginal;
  _personaState.dirty = false;
  $('#persona-save').disabled = true;
  $('#persona-revert').disabled = true;
  renderPersonaPanel();
}

async function previewPrompt() {
  const draft = _personaState.yaml;
  try {
    const res = await api('/api/persona/preview', {
      method: 'POST',
      body: { yaml: draft },
      csrf: true,
    });
    openPromptModal(res.system_prompt || '');
  } catch (e) {
    alert('Preview failed: ' + e.message);
  }
}

function openPromptModal(text) {
  const modal = openModal({ title: 'System Prompt Preview', wide: true });
  const { card } = modal;

  const help = document.createElement('div');
  help.className = 'persona-raw-help';
  help.textContent = 'This is the exact system prompt that would be sent to the model with the current draft. Nothing has been saved.';
  card.appendChild(help);

  const pre = document.createElement('pre');
  pre.className = 'persona-prompt-preview';
  pre.textContent = text;
  card.appendChild(pre);

  const actions = document.createElement('div');
  actions.className = 'modal-actions';
  const copyBtn = document.createElement('button');
  copyBtn.className = 'btn';
  copyBtn.textContent = 'Copy to clipboard';
  copyBtn.addEventListener('click', async () => {
    try {
      await navigator.clipboard.writeText(text);
      copyBtn.textContent = 'Copied!';
      setTimeout(() => { copyBtn.textContent = 'Copy to clipboard'; }, 1500);
    } catch {
      alert('Clipboard unavailable.');
    }
  });
  const okBtn = document.createElement('button');
  okBtn.className = 'btn btn-primary';
  okBtn.textContent = 'Close';
  okBtn.addEventListener('click', () => modal.close());
  actions.appendChild(copyBtn);
  actions.appendChild(okBtn);
  card.appendChild(actions);
}

/* ==============================================================
   MODELS + PROVIDERS (Phase 10.12 / 10.12b)
   ============================================================== */

let _modelsTimer = null;
let _pullTimer   = null;

const _modelsState = {
  installed: [],
  loaded: [],
  routing: {},
  pull: null,
  filter: '',
  lastError: null,
  providers: [],
  providerCatalog: [],
  providerErrors: {},
  routingDirty: false,
};

function stopModelsTimers() {
  if (_modelsTimer) { clearInterval(_modelsTimer); _modelsTimer = null; }
  stopPullPolling();
}

function stopPullPolling() {
  if (_pullTimer) { clearInterval(_pullTimer); _pullTimer = null; }
}

function formatBytes(n) {
  if (!n || n < 0) return '—';
  const units = ['B', 'KB', 'MB', 'GB', 'TB'];
  let i = 0, v = n;
  while (v >= 1024 && i < units.length - 1) { v /= 1024; i++; }
  return `${v.toFixed(v < 10 ? 2 : 1)} ${units[i]}`;
}

function formatExpiresIn(ts) {
  if (!ts) return '';
  try {
    const t = new Date(ts).getTime();
    const diff = (t - Date.now()) / 1000;
    if (!Number.isFinite(diff)) return '';
    if (diff <= 0) return 'expired';
    if (diff < 60) return `expires in ${Math.round(diff)}s`;
    if (diff < 3600) return `expires in ${Math.round(diff / 60)}m`;
    return `expires in ${Math.round(diff / 3600)}h`;
  } catch { return ''; }
}

async function renderModels(main) {
  main.innerHTML = `
    <div class="page">
      <div class="page-header">
        <div>
          <h1 class="page-title">Models</h1>
          <div class="page-sub" id="models-sub">Manage Ollama models and cloud providers.</div>
        </div>
        <button class="btn btn-sm" id="models-refresh">Refresh</button>
      </div>
      <div class="page-scroll">
        <section class="models-section" id="models-loaded-section"></section>
        <section class="models-section" id="models-installed-section"></section>
        <section class="models-section" id="models-pull-section"></section>
        <section class="models-section" id="models-providers-section"></section>
        <section class="models-section" id="models-routing-section"></section>
      </div>
    </div>
  `;

  $('#models-refresh').addEventListener('click', loadModelsPage);

  stopModelsTimers();
  await loadModelsPage();
  _modelsTimer = setInterval(loadModelsPage, 30000);
}

async function loadModelsPage() {
  let data;
  try {
    data = await api('/api/models');
  } catch (e) {
    _modelsState.lastError = e.message;
    const sub = $('#models-sub');
    if (sub) sub.textContent = 'Failed to load: ' + e.message;
    return;
  }
  _modelsState.lastError = null;
  _modelsState.installed = data.installed || [];
  _modelsState.loaded    = data.loaded    || [];
  _modelsState.routing   = data.routing   || {};
  _modelsState.pull      = data.pull      || null;

  try {
    const prov = await api('/api/providers');
    _modelsState.providers       = prov.providers || [];
    _modelsState.providerCatalog = prov.catalog   || [];
    _modelsState.providerErrors  = prov.errors    || {};
    console.debug('[models] catalog size', _modelsState.providerCatalog.length,
                  'errors', _modelsState.providerErrors);
  } catch (e) {
    console.error('[models] /api/providers failed', e);
    _modelsState.providers       = [];
    _modelsState.providerCatalog = [];
    _modelsState.providerErrors  = {};
  }

  const errs = [];
  if (data.installed_error) errs.push('installed: ' + data.installed_error);
  if (data.loaded_error)    errs.push('loaded: '    + data.loaded_error);
  const sub = $('#models-sub');
  if (sub) {
    sub.textContent = errs.length
      ? 'Ollama errors — ' + errs.join(' · ')
      : `Endpoint: ${data.endpoint || '—'}`;
  }

  renderLoadedSection();
  renderInstalledSection();
  renderPullSection();
  renderProvidersSection();
  renderRoutingSection();

  if (_modelsState.pull && _modelsState.pull.active) {
    startPullPolling();
  } else {
    stopPullPolling();
  }
}

function renderLoadedSection() {
  const host = $('#models-loaded-section');
  if (!host) return;
  host.innerHTML = '';

  const title = document.createElement('h2');
  title.className = 'models-section-title';
  title.textContent = 'Loaded now';
  host.appendChild(title);

  if (!_modelsState.loaded.length) {
    const empty = document.createElement('div');
    empty.className = 'models-empty';
    empty.textContent = 'No models currently loaded into VRAM.';
    host.appendChild(empty);
    return;
  }

  for (const m of _modelsState.loaded) {
    const card = document.createElement('div');
    card.className = 'model-card model-card-loaded';

    const left = document.createElement('div');
    left.className = 'model-card-left';

    const name = document.createElement('div');
    name.className = 'model-name';
    name.textContent = m.name;
    left.appendChild(name);

    const meta = document.createElement('div');
    meta.className = 'model-meta';
    const bits = [];
    if (m.size_vram) bits.push(`${formatBytes(m.size_vram)} VRAM`);
    if (m.size)      bits.push(`${formatBytes(m.size)} disk`);
    if (m.expires_at) bits.push(formatExpiresIn(m.expires_at));
    meta.textContent = bits.join(' · ');
    left.appendChild(meta);

    card.appendChild(left);

    const actions = document.createElement('div');
    actions.className = 'model-actions';
    const unloadBtn = document.createElement('button');
    unloadBtn.className = 'btn btn-sm';
    unloadBtn.textContent = 'Unload';
    unloadBtn.addEventListener('click', () => onUnloadClick(m.name));
    actions.appendChild(unloadBtn);

    card.appendChild(actions);
    host.appendChild(card);
  }
}

function renderInstalledSection() {
  const host = $('#models-installed-section');
  if (!host) return;

  if (host.contains(document.activeElement)) return;

  host.innerHTML = '';

  const title = document.createElement('h2');
  title.className = 'models-section-title';
  title.textContent = 'Installed';
  host.appendChild(title);

  const toolbar = document.createElement('div');
  toolbar.className = 'models-toolbar';
  const filter = document.createElement('input');
  filter.className = 'input';
  filter.placeholder = 'Filter models…';
  filter.setAttribute('aria-label', 'Filter models');
  filter.value = _modelsState.filter || '';
  filter.addEventListener('input', () => {
    _modelsState.filter = filter.value;
    renderInstalledList();
  });
  toolbar.appendChild(filter);
  host.appendChild(toolbar);

  const list = document.createElement('div');
  list.id = 'models-installed-list';
  host.appendChild(list);

  renderInstalledList();
}

function renderInstalledList() {
  const list = $('#models-installed-list');
  if (!list) return;
  list.innerHTML = '';

  const q = (_modelsState.filter || '').toLowerCase().trim();
  const items = _modelsState.installed.filter(m =>
    !q || (m.name || '').toLowerCase().includes(q)
  );

  if (!items.length) {
    const empty = document.createElement('div');
    empty.className = 'models-empty';
    empty.textContent = _modelsState.installed.length
      ? 'No models match that filter.'
      : 'No models installed. Pull one below to get started.';
    list.appendChild(empty);
    return;
  }

  const loadedNames = new Set(_modelsState.loaded.map(m => m.name));

  for (const m of items) {
    const card = document.createElement('div');
    card.className = 'model-card';

    const left = document.createElement('div');
    left.className = 'model-card-left';

    const topRow = document.createElement('div');
    topRow.className = 'model-top-row';

    const name = document.createElement('span');
    name.className = 'model-name';
    name.textContent = m.name;
    topRow.appendChild(name);

    if (loadedNames.has(m.name)) {
      const badge = document.createElement('span');
      badge.className = 'model-badge model-badge-loaded';
      badge.textContent = 'loaded';
      topRow.appendChild(badge);
    }

    left.appendChild(topRow);

    const meta = document.createElement('div');
    meta.className = 'model-meta';
    const bits = [];
    if (m.size) bits.push(formatBytes(m.size));
    if (m.parameter_size) bits.push(m.parameter_size);
    if (m.quantization_level) bits.push(m.quantization_level);
    if (m.family) bits.push(m.family);
    meta.textContent = bits.join(' · ');
    left.appendChild(meta);

    card.appendChild(left);

    const actions = document.createElement('div');
    actions.className = 'model-actions';

    if (!loadedNames.has(m.name)) {
      const loadBtn = document.createElement('button');
      loadBtn.className = 'btn btn-sm';
      loadBtn.textContent = 'Load';
      loadBtn.addEventListener('click', () => onLoadClick(m.name));
      actions.appendChild(loadBtn);
    } else {
      const unloadBtn = document.createElement('button');
      unloadBtn.className = 'btn btn-sm';
      unloadBtn.textContent = 'Unload';
      unloadBtn.addEventListener('click', () => onUnloadClick(m.name));
      actions.appendChild(unloadBtn);
    }

    const delBtn = document.createElement('button');
    delBtn.className = 'btn btn-sm btn-danger';
    delBtn.textContent = 'Delete';
    delBtn.addEventListener('click', () => onDeleteClick(m.name));
    actions.appendChild(delBtn);

    card.appendChild(actions);
    list.appendChild(card);
  }
}

function renderPullSection() {
  const host = $('#models-pull-section');
  if (!host) return;
  host.innerHTML = '';

  const title = document.createElement('h2');
  title.className = 'models-section-title';
  title.textContent = 'Pull a model';
  host.appendChild(title);

  const row = document.createElement('div');
  row.className = 'pull-row';

  const input = document.createElement('input');
  input.className = 'input';
  input.id = 'pull-input';
  input.setAttribute('aria-label', 'Model to download');
  input.placeholder = 'e.g. qwen3:8b, llama3.2:3b, moondream';
  input.disabled = !!(_modelsState.pull && _modelsState.pull.active);
  input.addEventListener('keydown', (e) => {
    if (e.key === 'Enter') onPullClick();
  });
  row.appendChild(input);

  const btn = document.createElement('button');
  btn.className = 'btn btn-primary';
  btn.id = 'pull-btn';
  btn.textContent = (_modelsState.pull && _modelsState.pull.active)
    ? 'Pulling…'
    : 'Start pull';
  btn.disabled = !!(_modelsState.pull && _modelsState.pull.active);
  btn.addEventListener('click', onPullClick);
  row.appendChild(btn);

  host.appendChild(row);

  const progress = _modelsState.pull;
  if (!progress || (!progress.active && !progress.done)) return;

  const wrap = document.createElement('div');
  wrap.className = 'pull-progress';

  const statusLine = document.createElement('div');
  statusLine.className = 'pull-status';
  let statusText = progress.status || '';
  if (progress.error) {
    statusText = 'Error: ' + progress.error;
    statusLine.classList.add('error');
  } else if (progress.model) {
    statusText = `${progress.model} — ${statusText}`;
  }
  statusLine.textContent = statusText;
  wrap.appendChild(statusLine);

  const bar = document.createElement('div');
  bar.className = 'pull-bar';
  const fill = document.createElement('div');
  fill.className = 'pull-bar-fill';
  if (progress.total > 0) {
    const pct = Math.max(0, Math.min(100, progress.percent || 0));
    fill.style.width = pct + '%';
    if (progress.error) fill.classList.add('error');
    if (!progress.active && !progress.error) fill.classList.add('success');
  } else {
    fill.classList.add('indeterminate');
  }
  bar.appendChild(fill);
  wrap.appendChild(bar);

  if (progress.total > 0) {
    const meta = document.createElement('div');
    meta.className = 'pull-meta';
    const digest = (progress.digest || '').replace(/^sha256:/, '').slice(0, 12);
    meta.textContent =
      `${formatBytes(progress.completed)} / ${formatBytes(progress.total)}` +
      ` (${(progress.percent || 0).toFixed(1)}%)` +
      (digest ? ` · ${digest}` : '');
    wrap.appendChild(meta);
  }

  host.appendChild(wrap);
}

function renderProvidersSection() {
  const host = $('#models-providers-section');
  if (!host) return;
  host.innerHTML = '';

  const title = document.createElement('h2');
  title.className = 'models-section-title';
  title.textContent = 'Providers';
  host.appendChild(title);

  const help = document.createElement('div');
  help.className = 'providers-help';
  help.textContent =
    'Point Lumi at OpenAI, Claude, Gemini, Groq, or OpenRouter. ' +
    'API keys are stored locally in .env and never sent anywhere ' +
    'except the provider\u2019s own API.';
  host.appendChild(help);

  const grid = document.createElement('div');
  grid.className = 'provider-grid';

  for (const p of _modelsState.providers) {
    grid.appendChild(buildProviderCard(p));
  }
  host.appendChild(grid);
}

function buildProviderCard(p) {
  const card = document.createElement('div');
  card.className = 'provider-card' + (p.configured ? ' is-configured' : '');

  const header = document.createElement('div');
  header.className = 'provider-header';

  const name = document.createElement('div');
  name.className = 'provider-name';
  name.textContent = p.label;
  header.appendChild(name);

  const status = document.createElement('span');
  status.className = 'provider-status ' +
    (p.configured ? 'ok' : 'pending');
  status.textContent = p.configured
    ? (p.requires_key ? 'configured' : 'local')
    : 'not configured';
  header.appendChild(status);

  card.appendChild(header);

  const meta = document.createElement('div');
  meta.className = 'provider-meta';
  meta.textContent = p.requires_key
    ? (p.api_key_masked || 'no key set')
    : p.base_url;
  card.appendChild(meta);

  const actions = document.createElement('div');
  actions.className = 'provider-actions';

  if (p.requires_key) {
    const cfgBtn = document.createElement('button');
    cfgBtn.className = 'btn btn-sm';
    cfgBtn.textContent = p.configured ? 'Edit' : 'Configure';
    cfgBtn.addEventListener('click', () => openProviderModal(p));
    actions.appendChild(cfgBtn);

    if (p.configured) {
      const testBtn = document.createElement('button');
      testBtn.className = 'btn btn-sm';
      testBtn.textContent = 'Test';
      testBtn.addEventListener('click', () => testProvider(p));
      actions.appendChild(testBtn);
    }

    if (p.doc_url) {
      const link = document.createElement('a');
      link.className = 'provider-link';
      link.href = p.doc_url;
      link.target = '_blank';
      link.rel = 'noopener noreferrer';
      link.textContent = 'Get key ↗';
      actions.appendChild(link);
    }
  } else {
    const info = document.createElement('span');
    info.className = 'provider-note';
    info.textContent = 'No key required — runs locally.';
    actions.appendChild(info);
  }

  card.appendChild(actions);
  return card;
}

async function testProvider(p) {
  try {
    const res = await api(`/api/providers/${encodeURIComponent(p.id)}/test`, {
      method: 'POST', body: {}, csrf: true,
    });
    alert((res.ok ? '✓ ' : '✗ ') + res.message);
    if (res.ok) loadModelsPage();
  } catch (e) {
    alert('Test failed: ' + e.message);
  }
}

function openProviderModal(p) {
  const modal = openModal({ title: p.label });
  const { card } = modal;

  const keyField = document.createElement('div');
  keyField.className = 'field';
  const keyLabel = document.createElement('label');
  keyLabel.className = 'label';
  keyLabel.textContent = `API key (${p.key_env || 'n/a'})`;
  keyField.appendChild(keyLabel);
  const keyInput = document.createElement('input');
  keyInput.type = 'password';
  keyInput.className = 'input';
  keyInput.placeholder = p.api_key_masked
    ? `Current: ${p.api_key_masked} — leave blank to keep`
    : 'sk-…';
  keyField.appendChild(keyInput);
  card.appendChild(keyField);

  const keyHint = document.createElement('div');
  keyHint.className = 'provider-hint';
  keyHint.textContent =
    'Stored in .env with restricted permissions. ' +
    'Never returned to the browser after saving.';
  card.appendChild(keyHint);

  const urlField = document.createElement('div');
  urlField.className = 'field';
  urlField.style.marginTop = '16px';
  const urlLabel = document.createElement('label');
  urlLabel.className = 'label';
  urlLabel.textContent = `Base URL${p.base_url_env ? ` (${p.base_url_env})` : ''}`;
  urlField.appendChild(urlLabel);
  const urlInput = document.createElement('input');
  urlInput.type = 'text';
  urlInput.className = 'input';
  urlInput.placeholder = p.base_url;
  urlInput.value = '';
  urlField.appendChild(urlInput);
  card.appendChild(urlField);

  const urlHint = document.createElement('div');
  urlHint.className = 'provider-hint';
  urlHint.textContent =
    'Leave blank to use the default. Set this to point at a self-hosted ' +
    'or alternative OpenAI-compatible endpoint.';
  card.appendChild(urlHint);

  const actions = document.createElement('div');
  actions.className = 'modal-actions';

  const clearBtn = document.createElement('button');
  clearBtn.className = 'btn btn-sm btn-danger';
  clearBtn.textContent = 'Clear key';
  clearBtn.style.marginRight = 'auto';
  clearBtn.addEventListener('click', async () => {
    if (!confirm(`Remove the stored ${p.label} API key?`)) return;
    clearBtn.disabled = true;
    try {
      await api(`/api/providers/${encodeURIComponent(p.id)}`, {
        method: 'PUT',
        body: { api_key: '' },
        csrf: true,
      });
      modal.close();
      loadModelsPage();
    } catch (e) {
      alert('Clear failed: ' + e.message);
      clearBtn.disabled = false;
    }
  });
  if (p.api_key_masked) actions.appendChild(clearBtn);

  const cancelBtn = document.createElement('button');
  cancelBtn.className = 'btn';
  cancelBtn.textContent = 'Cancel';
  cancelBtn.addEventListener('click', () => modal.close());
  actions.appendChild(cancelBtn);

  const saveBtn = document.createElement('button');
  saveBtn.className = 'btn btn-primary';
  saveBtn.textContent = 'Save';
  saveBtn.addEventListener('click', async () => {
    const payload = {};
    const k = keyInput.value;
    if (k.trim()) payload.api_key = k.trim();

    const u = urlInput.value.trim();
    if (u) payload.base_url = u;

    if (!Object.keys(payload).length) {
      modal.close();
      return;
    }

    saveBtn.disabled = true;
    saveBtn.textContent = 'Saving…';
    try {
      await api(`/api/providers/${encodeURIComponent(p.id)}`, {
        method: 'PUT',
        body: payload,
        csrf: true,
      });
      modal.close();
      loadModelsPage();
    } catch (e) {
      alert('Save failed: ' + e.message);
      saveBtn.disabled = false;
      saveBtn.textContent = 'Save';
    }
  });
  actions.appendChild(saveBtn);

  card.appendChild(actions);

  setTimeout(() => keyInput.focus(), 50);
}

function renderRoutingSection() {
  const host = $('#models-routing-section');
  if (!host) return;

  if (_modelsState.routingDirty) return;

  if (host.contains(document.activeElement)) return;

  host.innerHTML = '';

  const title = document.createElement('h2');
  title.className = 'models-section-title';
  title.textContent = 'Routing';
  host.appendChild(title);

  const r = _modelsState.routing || {};
  const installedNames = _modelsState.installed.map(m => m.name);

  const grid = document.createElement('div');
  grid.className = 'routing-grid';

  grid.appendChild(routingLabel('Main model'));
  grid.appendChild(routingSelect('routing-MODEL_NAME',
                                 r.MODEL_NAME, installedNames));

  grid.appendChild(routingLabel('Fast model'));
  grid.appendChild(routingSelect('routing-FAST_MODEL_NAME',
                                 r.FAST_MODEL_NAME, installedNames));

  grid.appendChild(routingLabel('Fast path'));
  const cbWrap = document.createElement('label');
  cbWrap.className = 'routing-checkbox-row';
  const cb = document.createElement('input');
  cb.type = 'checkbox';
  cb.id = 'routing-FAST_MODEL_ENABLED';
  cb.checked = !!r.FAST_MODEL_ENABLED;
  const cbText = document.createElement('span');
  cbText.textContent = 'Route short casual turns to the fast path';
  cbWrap.appendChild(cb);
  cbWrap.appendChild(cbText);
  grid.appendChild(cbWrap);

  grid.appendChild(routingLabel('Fast context'));
  grid.appendChild(routingNumber('routing-FAST_MODEL_NUM_CTX',
                                 r.FAST_MODEL_NUM_CTX, 2048, 131072));

  grid.appendChild(routingLabel('Main context'));
  grid.appendChild(routingNumber('routing-MAIN_NUM_CTX',
                                 r.MAIN_NUM_CTX, 2048, 131072));

  grid.appendChild(routingLabel('Fast keep-alive'));
  grid.appendChild(routingText('routing-FAST_MODEL_KEEP_ALIVE',
                               r.FAST_MODEL_KEEP_ALIVE,
                               '5m, 30s, 2h, -1'));

  // Each setting is named by the label in front of it.
  let name = '';
  for (const cell of grid.children) {
    if (cell.classList.contains('routing-label')) name = cell.textContent;
    else if (cell.classList.contains('routing-input')) cell.setAttribute('aria-label', name);
  }
  host.appendChild(grid);

  const markDirty = () => {
    if (_modelsState.routingDirty) return;
    _modelsState.routingDirty = true;
    const hint = document.getElementById('routing-dirty-hint');
    if (hint) hint.style.display = '';
  };
  grid.querySelectorAll('input, select').forEach(el => {
    el.addEventListener('input', markDirty);
    el.addEventListener('change', markDirty);
  });

  const note = document.createElement('div');
  note.className = 'routing-note';
  note.textContent =
    'Changes are written to constants.py and applied to running modules ' +
    'immediately. A backup is saved to constants.py.bak before each write.';
  host.appendChild(note);

  const actions = document.createElement('div');
  actions.className = 'routing-actions';
  const saveBtn = document.createElement('button');
  saveBtn.className = 'btn btn-primary';
  saveBtn.id = 'routing-save';
  saveBtn.textContent = 'Save routing';
  saveBtn.addEventListener('click', onSaveRouting);
  actions.appendChild(saveBtn);

  const dirtyHint = document.createElement('span');
  dirtyHint.id = 'routing-dirty-hint';
  dirtyHint.className = 'muted';
  dirtyHint.style.marginLeft = '12px';
  dirtyHint.style.fontSize = '12px';
  dirtyHint.style.display = 'none';
  dirtyHint.textContent = 'Unsaved changes — polling paused';
  actions.appendChild(dirtyHint);

  host.appendChild(actions);
}

function routingLabel(text) {
  const el = document.createElement('div');
  el.className = 'routing-label';
  el.textContent = text;
  return el;
}

function routingSelect(id, current, names) {
  const sel = document.createElement('select');
  sel.className = 'routing-input';
  sel.id = id;

  const cloudIds = new Set((_modelsState.providers || [])
    .filter(p => p.id !== 'ollama').map(p => p.id));
  const isCloudSpec = (v) => !!v && v.includes(':')
    && cloudIds.has(v.split(':')[0].toLowerCase());

  const localGroup = document.createElement('optgroup');
  localGroup.label = 'Ollama (local)';

  const localNames = names.slice();
  if (current && !localNames.includes(current)
      && !isCloudSpec(current)) {
    localNames.unshift(current);
  }
  if (!localNames.length) {
    const opt = document.createElement('option');
    opt.value = '';
    opt.textContent = '(no local models)';
    localGroup.appendChild(opt);
  } else {
    for (const n of localNames) {
      const opt = document.createElement('option');
      opt.value = n;
      opt.textContent = (n === current && !names.includes(current))
        ? `${n}  (not installed)`
        : n;
      if (n === current) opt.selected = true;
      localGroup.appendChild(opt);
    }
  }
  sel.appendChild(localGroup);

  const byProvider = {};
  for (const cm of _modelsState.providerCatalog) {
    (byProvider[cm.provider_label] ||= []).push(cm);
  }
  for (const [label, items] of Object.entries(byProvider)) {
    const grp = document.createElement('optgroup');
    grp.label = label;
    for (const cm of items) {
      const opt = document.createElement('option');
      opt.value = cm.spec;
      opt.textContent = cm.name;
      if (cm.spec === current) opt.selected = true;
      grp.appendChild(opt);
    }
    sel.appendChild(grp);
  }

  for (const p of _modelsState.providers) {
    if (p.id === 'ollama' || !p.configured) continue;
    if (byProvider[p.label]) continue;
    const grp = document.createElement('optgroup');
    grp.label = p.label;
    const opt = document.createElement('option');
    opt.disabled = true;
    opt.textContent = '(failed to load: ' +
      ((_modelsState.providerErrors || {})[p.id] || 'no models') + ')';
    grp.appendChild(opt);
    sel.appendChild(grp);
  }

  if (isCloudSpec(current)
      && !_modelsState.providerCatalog.some(c => c.spec === current)) {
    const grp = document.createElement('optgroup');
    grp.label = 'Currently configured';
    const opt = document.createElement('option');
    opt.value = current;
    opt.textContent = current;
    opt.selected = true;
    grp.appendChild(opt);
    sel.appendChild(grp);
  }

  return sel;
}

function routingNumber(id, value, min, max) {
  const el = document.createElement('input');
  el.type = 'number';
  el.className = 'routing-input';
  el.id = id;
  el.min = String(min);
  el.max = String(max);
  el.step = '1024';
  el.value = String(value ?? '');
  return el;
}

function routingText(id, value, placeholder) {
  const el = document.createElement('input');
  el.type = 'text';
  el.className = 'routing-input';
  el.id = id;
  el.placeholder = placeholder || '';
  el.value = value ?? '';
  return el;
}

async function onLoadClick(name) {
  try {
    await api('/api/models/load', {
      method: 'POST', body: { model: name }, csrf: true,
    });
    await loadModelsPage();
  } catch (e) {
    alert('Load failed: ' + e.message);
  }
}

async function onUnloadClick(name) {
  try {
    await api('/api/models/unload', {
      method: 'POST', body: { model: name }, csrf: true,
    });
    await loadModelsPage();
  } catch (e) {
    alert('Unload failed: ' + e.message);
  }
}

async function onDeleteClick(name) {
  if (!confirm(`Delete model "${name}"? This cannot be undone.`)) return;
  try {
    await api('/api/models/delete', {
      method: 'POST', body: { model: name }, csrf: true,
    });
    await loadModelsPage();
  } catch (e) {
    alert('Delete failed: ' + e.message);
  }
}

async function onPullClick() {
  const input = $('#pull-input');
  if (!input) return;
  const name = input.value.trim();
  if (!name) {
    input.focus();
    return;
  }
  const btn = $('#pull-btn');
  if (btn) { btn.disabled = true; btn.textContent = 'Starting…'; }
  try {
    const res = await api('/api/models/pull', {
      method: 'POST', body: { model: name }, csrf: true,
    });
    _modelsState.pull = res.pull || null;
    renderPullSection();
    startPullPolling();
  } catch (e) {
    alert('Pull failed: ' + e.message);
    if (btn) { btn.disabled = false; btn.textContent = 'Start pull'; }
  }
}

async function onSaveRouting() {
  const btn = $('#routing-save');
  if (!btn) return;

  const payload = {};
  const get = id => {
    const el = document.getElementById(id);
    return el ? el.value : undefined;
  };
  const getBool = id => {
    const el = document.getElementById(id);
    return el ? !!el.checked : undefined;
  };

  payload.MODEL_NAME            = get('routing-MODEL_NAME');
  payload.FAST_MODEL_NAME       = get('routing-FAST_MODEL_NAME');
  payload.FAST_MODEL_ENABLED    = getBool('routing-FAST_MODEL_ENABLED');
  payload.FAST_MODEL_NUM_CTX    = parseInt(get('routing-FAST_MODEL_NUM_CTX'), 10);
  payload.MAIN_NUM_CTX          = parseInt(get('routing-MAIN_NUM_CTX'), 10);
  payload.FAST_MODEL_KEEP_ALIVE = (get('routing-FAST_MODEL_KEEP_ALIVE') || '').trim();

  btn.disabled = true;
  btn.textContent = 'Saving…';
  try {
    const res = await api('/api/models/routing', {
      method: 'PUT', body: { routing: payload }, csrf: true,
    });
    _modelsState.routing = res.routing || _modelsState.routing;
    _modelsState.routingDirty = false;
    const hint = document.getElementById('routing-dirty-hint');
    if (hint) hint.style.display = 'none';

    btn.textContent = 'Saved';
    setTimeout(() => {
      btn.disabled = false;
      btn.textContent = 'Save routing';
    }, 1500);
  } catch (e) {
    alert('Save failed: ' + e.message);
    btn.disabled = false;
    btn.textContent = 'Save routing';
  }
}

function startPullPolling() {
  stopPullPolling();
  _pullTimer = setInterval(pollPullStatus, 1000);
}

async function pollPullStatus() {
  try {
    const res = await api('/api/models/pull');
    _modelsState.pull = res.pull || null;
    renderPullSection();
    if (!_modelsState.pull || !_modelsState.pull.active) {
      stopPullPolling();
      if (_modelsState.pull && _modelsState.pull.done
          && !_modelsState.pull.error) {
        loadModelsPage();
      }
    }
  } catch (e) {
    stopPullPolling();
  }
}

/* ==============================================================
   INTEGRATIONS (Phase 10.13)
   ============================================================== */

const _integrationsState = {
  items: [],
  loading: false,
};

async function renderIntegrations(main) {
  main.innerHTML = `
    <div class="page">
      <div class="page-header">
        <div>
          <h1 class="page-title">Connections</h1>
          <div class="page-sub">Everything Lumi connects to: your accounts, the apps she works with, and tool servers.</div>
        </div>
        <button class="btn btn-sm" id="integrations-refresh">Refresh</button>
      </div>
      <div class="page-scroll">
        <section class="int-section" aria-labelledby="int-accounts">
          <div class="int-section-head">
            <div>
              <h2 class="int-section-title" id="int-accounts">Accounts</h2>
              <p class="int-section-sub">Your sign-ins, with a reconnect for anything that dropped. Nothing here asks for a password.</p>
            </div>
          </div>
          <div id="accounts-holder"><div class="integration-empty">Loading…</div></div>
        </section>
        <section class="int-section" aria-labelledby="int-apps">
          <div class="int-section-head">
            <div>
              <h2 class="int-section-title" id="int-apps">Apps &amp; services</h2>
              <p class="int-section-sub">Local models, her avatar, voice, Discord, the browser and OBS.</p>
            </div>
          </div>
          <div class="integration-grid" id="integrations-grid">
            <div class="integration-empty">Loading…</div>
          </div>
        </section>
        <section class="int-section" aria-labelledby="int-optional">
          <div class="int-section-head">
            <div>
              <h2 class="int-section-title" id="int-optional">Optional apps</h2>
              <p class="int-section-sub">Turn off what you don’t use. Its pages, cards and tools go away, and nothing is deleted.</p>
            </div>
          </div>
          <div class="opt-apps" id="optional-apps"></div>
        </section>
        <section class="int-section" aria-labelledby="int-mcp">
          <div class="int-section-head">
            <div>
              <h2 class="int-section-title" id="int-mcp">MCP servers</h2>
              <p class="int-section-sub">Extra tools from Model Context Protocol servers. Lumi asks before each one runs,
                except read-only tools on servers marked read-only.</p>
            </div>
            <button class="btn btn-sm" id="mcp-add">Add MCP server</button>
          </div>
          <div class="integration-grid" id="mcp-grid">
            <div class="integration-empty">Loading…</div>
          </div>
        </section>
      </div>
    </div>
  `;

  const loadAccounts = () => workspace.renderAccounts($('#accounts-holder'));
  $('#integrations-refresh').addEventListener('click', () => { loadAccounts(); loadIntegrations(); loadMcpServers(); });
  $('#mcp-add').addEventListener('click', () => openMcpServerModal());
  renderOptionalApps($('#optional-apps'), { api, changed: renderNav });
  startMcpPolling();
  await Promise.all([loadAccounts(), loadIntegrations(), loadMcpServers()]);
}

/* --------------------------------------------------------------
   MCP servers (modules/mcp_client.py, routes in modules/mcp_routes.py).
   Host only. The page polls while it is open, so a server that crashes
   shows "errored" within one poll; it is never restarted by itself.
   -------------------------------------------------------------- */
const MCP_POLL_MS = 5000;
const _mcpState = { servers: [], tools: [], open: new Set(), timer: null };

function startMcpPolling() {
  if (_mcpState.timer) clearInterval(_mcpState.timer);
  _mcpState.timer = setInterval(() => {
    if (!$('#mcp-grid')) { clearInterval(_mcpState.timer); _mcpState.timer = null; return; }
    if (!document.hidden) loadMcpServers({ quiet: true });
  }, MCP_POLL_MS);
}

async function loadMcpServers({ quiet = false } = {}) {
  const grid = $('#mcp-grid');
  if (!grid) return;
  try {
    const [s, t] = await Promise.all([api('/api/mcp/servers'), api('/api/mcp/tools')]);
    _mcpState.servers = s.servers || [];
    _mcpState.tools = t.tools || [];
    renderMcpCards();
  } catch (e) {
    if (!quiet) grid.innerHTML = `<div class="integration-empty">Failed to load MCP servers: ${escapeHtml(e.message)}</div>`;
  }
}

function renderMcpCards() {
  const grid = $('#mcp-grid');
  if (!grid) return;
  grid.innerHTML = '';
  if (!_mcpState.servers.length) {
    grid.innerHTML = '<div class="integration-empty">No MCP servers yet. Use "Add MCP server".</div>';
    return;
  }
  for (const srv of _mcpState.servers) grid.appendChild(buildMcpCard(srv));
}

// connected / errored / disabled, using the integration pill colours.
const _MCP_STATE_CLASS = { connected: 'ok', connecting: 'warn', errored: 'err', disabled: 'off' };

function buildMcpCard(srv) {
  const card = document.createElement('div');
  card.className = 'integration-card';

  const header = document.createElement('div');
  header.className = 'integration-header';
  const emoji = document.createElement('div');
  emoji.className = 'integration-emoji';
  emoji.textContent = '🧩';
  header.appendChild(emoji);
  const titleWrap = document.createElement('div');
  titleWrap.className = 'integration-title-wrap';
  const name = document.createElement('div');
  name.className = 'integration-name';
  name.textContent = srv.id;
  titleWrap.appendChild(name);
  const status = document.createElement('span');
  status.className = `integration-status state-${_MCP_STATE_CLASS[srv.state] || 'off'}`;
  status.textContent = srv.state;
  titleWrap.appendChild(status);
  header.appendChild(titleWrap);
  card.appendChild(header);

  const desc = document.createElement('div');
  desc.className = 'integration-desc';
  const where = srv.transport === 'http' ? (srv.url || '') : [srv.command, ...(srv.args || [])].join(' ');
  desc.textContent = `${srv.transport}${srv.read_only ? ' · read-only' : ''} · ${srv.tool_count} tool(s)` +
    (srv.protocol ? ` · MCP ${srv.protocol}` : '') + (where ? `\n${where}` : '');
  desc.style.whiteSpace = 'pre-line';
  desc.style.wordBreak = 'break-all';
  card.appendChild(desc);

  if (srv.last_error) {
    const err = document.createElement('div');
    err.className = 'integration-message';
    err.style.color = 'var(--error-text)';
    err.textContent = srv.last_error;
    card.appendChild(err);
  }

  const tools = _mcpState.tools.filter(t => t.server === srv.id);
  if (tools.length) {
    const det = document.createElement('details');
    det.open = _mcpState.open.has(srv.id);
    det.addEventListener('toggle', () => {
      if (det.open) _mcpState.open.add(srv.id); else _mcpState.open.delete(srv.id);
    });
    const sum = document.createElement('summary');
    sum.className = 'integration-message';
    sum.style.cursor = 'pointer';
    sum.textContent = `Available MCP tools (${tools.length})`;
    det.appendChild(sum);
    const list = document.createElement('ul');
    list.className = 'integration-message';
    list.style.margin = '6px 0 0';
    list.style.paddingLeft = '18px';
    for (const t of tools) {
      const li = document.createElement('li');
      li.textContent = t.name;
      li.title = t.description || '';
      list.appendChild(li);
    }
    det.appendChild(list);
    card.appendChild(det);
  }

  const actions = document.createElement('div');
  actions.className = 'integration-actions';
  const toggleBtn = document.createElement('button');
  toggleBtn.className = 'btn btn-sm';
  toggleBtn.textContent = srv.enabled ? 'Disable' : 'Enable';
  toggleBtn.addEventListener('click', () =>
    mcpAction(toggleBtn, `/api/mcp/servers/${encodeURIComponent(srv.id)}/toggle`,
              { method: 'POST', body: { enabled: !srv.enabled } }, srv.enabled ? 'Disabling…' : 'Connecting…'));
  actions.appendChild(toggleBtn);
  if (srv.enabled) {
    const reBtn = document.createElement('button');
    reBtn.className = 'btn btn-sm';
    reBtn.textContent = 'Reconnect';
    reBtn.addEventListener('click', () =>
      mcpAction(reBtn, `/api/mcp/servers/${encodeURIComponent(srv.id)}/reconnect`,
                { method: 'POST', body: {} }, 'Connecting…'));
    actions.appendChild(reBtn);
  }
  const editBtn = document.createElement('button');
  editBtn.className = 'btn btn-sm';
  editBtn.textContent = 'Edit';
  editBtn.addEventListener('click', () => openMcpServerModal(srv));
  actions.appendChild(editBtn);
  const delBtn = document.createElement('button');
  delBtn.className = 'btn btn-sm btn-danger';
  delBtn.textContent = 'Remove';
  delBtn.addEventListener('click', () => {
    if (!confirm(`Remove the MCP server "${srv.id}"? Its tools go away at once.`)) return;
    mcpAction(delBtn, `/api/mcp/servers/${encodeURIComponent(srv.id)}`, { method: 'DELETE' }, 'Removing…');
  });
  actions.appendChild(delBtn);
  card.appendChild(actions);
  return card;
}

async function mcpAction(btn, path, opts, busyText) {
  const prev = btn.textContent;
  btn.disabled = true;
  btn.textContent = busyText;
  try {
    await api(path, { ...opts, csrf: true });
  } catch (e) {
    alert('MCP: ' + e.message);
  } finally {
    btn.disabled = false;
    btn.textContent = prev;
    loadMcpServers();
  }
}

function openMcpServerModal(srv = null) {
  const modal = openModal({ title: srv ? `MCP server: ${srv.id}` : 'Add MCP server' });
  const { card } = modal;

  const hint = document.createElement('div');
  hint.className = 'provider-hint';
  hint.style.marginBottom = '16px';
  hint.textContent = 'Saved to config/mcp_servers.json. A stdio server is a program Lumi starts ' +
    '(for example npx); only add ones you trust.';
  card.appendChild(hint);

  const field = (label, el) => {
    const f = document.createElement('div');
    f.className = 'field';
    const l = document.createElement('label');
    l.className = 'label';
    l.textContent = label;
    f.appendChild(l);
    f.appendChild(el);
    card.appendChild(f);
    return f;
  };
  const input = (value, placeholder) => {
    const i = document.createElement('input');
    i.type = 'text';
    i.className = 'input';
    i.value = value || '';
    i.placeholder = placeholder || '';
    return i;
  };

  const idIn = input(srv?.id, 'filesystem');
  if (srv) idIn.disabled = true;
  field('ID', idIn);
  const transportIn = document.createElement('select');
  transportIn.className = 'input';
  for (const t of ['stdio', 'http']) {
    const o = document.createElement('option');
    o.value = t;
    o.textContent = t === 'stdio' ? 'stdio (a program Lumi starts)' : 'http (Streamable HTTP URL)';
    transportIn.appendChild(o);
  }
  transportIn.value = srv?.transport || 'stdio';
  field('Transport', transportIn);
  const cmdIn = input(srv?.command, 'npx');
  const cmdField = field('Command', cmdIn);
  const argsIn = input((srv?.args || []).join(', '), '-y, @modelcontextprotocol/server-filesystem, C:/notes');
  const argsField = field('Args (comma-separated)', argsIn);
  const urlIn = input(srv?.url, 'http://127.0.0.1:8931/mcp');
  const urlField = field('URL', urlIn);

  const roRow = document.createElement('div');
  roRow.className = 'integration-toggle-row';
  const roLabel = document.createElement('span');
  roLabel.textContent = 'Read-only server (list/get/read/search/query/fetch tools run without asking)';
  roRow.appendChild(roLabel);
  const sw = document.createElement('label');
  sw.className = 'switch';
  const roIn = document.createElement('input');
  roIn.type = 'checkbox';
  roIn.checked = !!srv?.read_only;
  const slider = document.createElement('span');
  slider.className = 'switch-slider';
  sw.appendChild(roIn);
  sw.appendChild(slider);
  roRow.appendChild(sw);
  card.appendChild(roRow);

  const syncTransport = () => {
    const http = transportIn.value === 'http';
    cmdField.style.display = http ? 'none' : '';
    argsField.style.display = http ? 'none' : '';
    urlField.style.display = http ? '' : 'none';
  };
  transportIn.addEventListener('change', syncTransport);
  syncTransport();

  const actions = document.createElement('div');
  actions.className = 'modal-actions';
  const cancelBtn = document.createElement('button');
  cancelBtn.className = 'btn';
  cancelBtn.textContent = 'Cancel';
  cancelBtn.addEventListener('click', () => modal.close());
  actions.appendChild(cancelBtn);
  const saveBtn = document.createElement('button');
  saveBtn.className = 'btn btn-primary';
  saveBtn.textContent = srv ? 'Save & reconnect' : 'Add & connect';
  saveBtn.addEventListener('click', async () => {
    const body = {
      id: idIn.value.trim(),
      transport: transportIn.value,
      enabled: srv ? !!srv.enabled : true,
      read_only: roIn.checked,
    };
    if (body.transport === 'http') body.url = urlIn.value.trim();
    else {
      body.command = cmdIn.value.trim();
      body.args = argsIn.value.split(',').map(a => a.trim()).filter(Boolean);
    }
    saveBtn.disabled = true;
    saveBtn.textContent = 'Connecting…';
    try {
      const res = await api('/api/mcp/servers', { method: 'POST', body, csrf: true });
      modal.close();
      loadMcpServers();
      const s = res.server || {};
      if (s.state === 'errored') alert(`Saved, but "${s.id}" couldn't connect: ${s.last_error || 'unknown error'}`);
    } catch (e) {
      alert('Save failed: ' + e.message);
      saveBtn.disabled = false;
      saveBtn.textContent = srv ? 'Save & reconnect' : 'Add & connect';
    }
  });
  actions.appendChild(saveBtn);
  card.appendChild(actions);
  (srv ? cmdIn : idIn).focus();
}

async function loadIntegrations() {
  const grid = $('#integrations-grid');
  if (!grid) return;
  try {
    const res = await api('/api/integrations');
    _integrationsState.items = res.integrations || [];
    renderIntegrationCards();
  } catch (e) {
    grid.innerHTML = `<div class="integration-empty">
      Failed to load: ${escapeHtml(e.message)}</div>`;
  }
}

function renderIntegrationCards() {
  const grid = $('#integrations-grid');
  if (!grid) return;
  grid.innerHTML = '';
  if (!_integrationsState.items.length) {
    grid.innerHTML = '<div class="integration-empty">No integrations available.</div>';
    return;
  }
  for (const it of _integrationsState.items) {
    grid.appendChild(buildIntegrationCard(it));
  }
}

const _INTEGRATION_STATE_LABEL = {
  ok:   'connected',
  warn: 'warning',
  err:  'error',
  off:  'not configured',
};

function buildIntegrationCard(it) {
  const card = document.createElement('div');
  card.className = 'integration-card';

  const header = document.createElement('div');
  header.className = 'integration-header';

  const emoji = document.createElement('div');
  emoji.className = 'integration-emoji';
  emoji.textContent = it.emoji || '◆';
  header.appendChild(emoji);

  const titleWrap = document.createElement('div');
  titleWrap.className = 'integration-title-wrap';

  const name = document.createElement('div');
  name.className = 'integration-name';
  name.textContent = it.label;
  titleWrap.appendChild(name);

  const status = document.createElement('span');
  status.className = `integration-status state-${it.state}`;
  status.textContent = _INTEGRATION_STATE_LABEL[it.state] || it.state;
  titleWrap.appendChild(status);

  header.appendChild(titleWrap);
  card.appendChild(header);

  const desc = document.createElement('div');
  desc.className = 'integration-desc';
  desc.textContent = it.description;
  card.appendChild(desc);

  if (it.message) {
    const msg = document.createElement('div');
    msg.className = 'integration-message';
    msg.textContent = it.message;
    card.appendChild(msg);
  }

  if (it.has_toggle) {
    const row = document.createElement('div');
    row.className = 'integration-toggle-row';

    const label = document.createElement('span');
    label.textContent = 'Module enabled';
    row.appendChild(label);

    const sw = document.createElement('label');
    sw.className = 'switch';
    const cb = document.createElement('input');
    cb.type = 'checkbox';
    cb.checked = !!it.toggle_on;
    cb.addEventListener('change', () =>
      onToggleIntegration(it.id, cb.checked));
    const slider = document.createElement('span');
    slider.className = 'switch-slider';
    sw.appendChild(cb);
    sw.appendChild(slider);
    row.appendChild(sw);

    card.appendChild(row);
  }

  const actions = document.createElement('div');
  actions.className = 'integration-actions';

  if (it.fields && it.fields.length) {
    const cfgBtn = document.createElement('button');
    cfgBtn.className = 'btn btn-sm';
    cfgBtn.textContent = it.fields.some(f => f.is_set) ? 'Edit' : 'Configure';
    cfgBtn.addEventListener('click', () => openIntegrationModal(it));
    actions.appendChild(cfgBtn);
  }

  const testBtn = document.createElement('button');
  testBtn.className = 'btn btn-sm';
  testBtn.textContent = 'Test';
  testBtn.addEventListener('click', () => onTestIntegration(it.id, testBtn));
  actions.appendChild(testBtn);

  if (it.docs) {
    const link = document.createElement('a');
    link.className = 'integration-link';
    link.href = it.docs;
    link.target = '_blank';
    link.rel = 'noopener noreferrer';
    link.textContent = 'Docs ↗';
    actions.appendChild(link);
  }

  card.appendChild(actions);
  return card;
}

async function onTestIntegration(id, btn) {
  const prev = btn.textContent;
  btn.disabled = true;
  btn.textContent = 'Testing…';
  try {
    const res = await api(`/api/integrations/${encodeURIComponent(id)}/test`, {
      method: 'POST', body: {}, csrf: true,
    });
    alert((res.ok ? '✓ ' : '✗ ') + res.message);
    if (res.ok) loadIntegrations();
  } catch (e) {
    alert('Test failed: ' + e.message);
  } finally {
    btn.disabled = false;
    btn.textContent = prev;
  }
}

async function onToggleIntegration(id, enabled) {
  try {
    await api(`/api/integrations/${encodeURIComponent(id)}/toggle`, {
      method: 'POST', body: { enabled }, csrf: true,
    });
    loadIntegrations();
  } catch (e) {
    alert('Toggle failed: ' + e.message);
    loadIntegrations();
  }
}

function openIntegrationModal(it) {
  const modal = openModal({ title: `${it.emoji || ''} ${it.label}`.trim() });
  const { card } = modal;

  const hint = document.createElement('div');
  hint.className = 'provider-hint';
  hint.style.marginBottom = '16px';
  hint.textContent =
    'Values are written to .env with restricted permissions. ' +
    'Leave a field blank to keep its current value. ' +
    'Some changes require a restart to take effect.';
  card.appendChild(hint);

  const inputs = {};
  for (const f of it.fields) {
    const field = document.createElement('div');
    field.className = 'field';

    const lbl = document.createElement('label');
    lbl.className = 'label';
    lbl.textContent = f.label;
    field.appendChild(lbl);

    const inp = document.createElement('input');
    inp.type = f.secret ? 'password' : 'text';
    inp.className = 'input';
    if (f.is_set) {
      inp.placeholder = f.secret
        ? `Current: ${f.masked} — leave blank to keep`
        : `Current: ${f.masked || 'set'} — leave blank to keep`;
    } else {
      inp.placeholder = f.placeholder || '';
    }
    field.appendChild(inp);
    inputs[f.key] = inp;
    card.appendChild(field);
  }

  const actions = document.createElement('div');
  actions.className = 'modal-actions';

  const anySet = it.fields.some(f => f.is_set);
  if (anySet) {
    const clearBtn = document.createElement('button');
    clearBtn.className = 'btn btn-sm btn-danger';
    clearBtn.textContent = 'Clear all';
    clearBtn.style.marginRight = 'auto';
    clearBtn.addEventListener('click', async () => {
      if (!confirm(`Remove all stored values for ${it.label}?`)) return;
      const values = {};
      for (const f of it.fields) values[f.key] = '';
      clearBtn.disabled = true;
      try {
        await api(`/api/integrations/${encodeURIComponent(it.id)}`, {
          method: 'PUT', body: { values }, csrf: true,
        });
        modal.close();
        loadIntegrations();
      } catch (e) {
        alert('Clear failed: ' + e.message);
        clearBtn.disabled = false;
      }
    });
    actions.appendChild(clearBtn);
  }

  const cancelBtn = document.createElement('button');
  cancelBtn.className = 'btn';
  cancelBtn.textContent = 'Cancel';
  cancelBtn.addEventListener('click', () => modal.close());
  actions.appendChild(cancelBtn);

  const saveBtn = document.createElement('button');
  saveBtn.className = 'btn btn-primary';
  saveBtn.textContent = 'Save';
  saveBtn.addEventListener('click', async () => {
    const values = {};
    for (const [key, inp] of Object.entries(inputs)) {
      const v = inp.value.trim();
      if (v) values[key] = v;
    }
    if (!Object.keys(values).length) {
      modal.close();
      return;
    }
    saveBtn.disabled = true;
    saveBtn.textContent = 'Saving…';
    try {
      await api(`/api/integrations/${encodeURIComponent(it.id)}`, {
        method: 'PUT', body: { values }, csrf: true,
      });
      modal.close();
      loadIntegrations();
    } catch (e) {
      alert('Save failed: ' + e.message);
      saveBtn.disabled = false;
      saveBtn.textContent = 'Save';
    }
  });
  actions.appendChild(saveBtn);

  card.appendChild(actions);

  const firstEmpty = it.fields.find(f => !f.is_set);
  if (firstEmpty && inputs[firstEmpty.key]) {
    setTimeout(() => inputs[firstEmpty.key].focus(), 50);
  }
}

/* ==============================================================
   STREAM — OBS control, avatar embed, remote access info
   ============================================================== */

const _streamState = {
  data:      null,
  fp:        null,
  pollTimer: null,
  busy:      false,
};

function stopStreamPolling() {
  if (_streamState.pollTimer) clearInterval(_streamState.pollTimer);
  _streamState.pollTimer = null;
  _streamState.fp = null;
}

/* --------------------------------------------------------------
   Pipeline: Lumi's agents at work in her pixel room (web/pipeline.js).
   -------------------------------------------------------------- */
function renderPipeline(main) {
  main.innerHTML = `
    <div class="page">
      <div class="page-header">
        <div>
          <h1 class="page-title">Office</h1>
          <div class="page-sub">Lumi's agents at work, with a room for every agent team. Approve requests right on the agent that's asking.</div>
        </div>
      </div>
      <div class="page-scroll">
        <div class="pl-web">
          <div class="pl-web-head"><span class="label">Agents</span><span class="pl-note" id="pl-note"></span></div>
          <div id="of-strip" class="of-strip" role="group" aria-label="Rooms" hidden></div>
          <div id="of-now" class="of-now" aria-live="polite" hidden></div>
          <div id="pl-stage" class="pipe-stage" aria-label="Lumi's agents at work"><canvas id="pipeline-canvas"></canvas></div>
          <ul id="pl-tasks" class="pipe-tasks" aria-live="polite"></ul>
        </div>
      </div>
    </div>
  `;
  mountPixelPipeline();
}

// Pixel office: agent_update + approvals over a socket that joins the
// "pipeline" room (host only). Answers go back as approval_response.
function mountPixelPipeline() {
  if (!window.LumiPipeline || typeof io === 'undefined') return;
  const STATUS = { idle: 'Idle', thinking: 'Thinking', executing: 'Executing', waiting_approval: 'Needs you', error: 'Error' };
  // The team and what each does come with every agent_update (label, role, order from
  // ROSTER in modules/agent_tracker.py), so a new agent shows up here without a change.
  const LEGACY = { lead: 'chat', main: 'chat', office: 'build', minecraft: 'operate', system: 'operate' };
  const team = () => Object.keys(agents).sort((a, b) => (agents[a].order ?? 99) - (agents[b].order ?? 99));
  let agents = {};
  let approvals = [];
  const sock = lumiUi.socket();                 // shared: visiting this page never reconnects
  if (!sock) return;
  // Each chat with an agent team has a room of its own (web/office_rooms.js, modules/office_rooms.py).
  const office = window.LumiOffice.mount({ strip: $('#of-strip'), now: $('#of-now'), list: $('#pl-tasks'), openChat: (id) => chats.openChat(id) });
  const thoughts = new Map();                   // "<run>:<step>" -> what that agent thought last (this PC only)
  const pl = window.LumiPipeline.mount($('#pl-stage'), {
    base: '/web/pixel-office/',
    art: '/web/office/',
    onAnswer: (id) => chats.openChat(id),
    thought: (room, who) => thoughts.get(`${room.run}:${who.step || room.phase === 'planning' && 'plan' || 'answer'}`),
    onDecision: (id, decision) => {
      approvals = approvals.filter((a) => a.id !== id);
      sock.emit('approval_response', { id, decision });
      draw();
    },
  });
  office.attach(pl);
  const roomArt = () => pl.setRoomArt(seasonal.scene('office-room.webp'));
  const stopSeason = seasonal.on(roomArt);
  roomArt();
  function draw() {
    const view = {};
    const owner = (r) => (agents[LEGACY[r.agent] || r.agent] ? (LEGACY[r.agent] || r.agent) : 'chat');
    for (const id of team()) {
      const a = agents[id];
      view[id] = approvals.some((r) => !r.office && owner(r) === id) ? { ...a, status: 'waiting_approval', visual_state: 'waving' } : a;
    }
    office.draw(view, approvals, team().map((id) => {
      const a = view[id], name = a.label || id;
      return { name, status: STATUS[a.status] || 'Idle', cls: STATUS[a.status] ? a.status : 'idle',
               task: a.task || a.model_name || '', title: a.role ? `${name}: ${a.role}` : name };
    }));
    const note = $('#pl-note');
    if (note) note.textContent = !sock.connected ? 'Not connected' : approvals.length ? `${approvals.length} waiting for you` : '';
  }
  // Who's in the chat (/api/status, every 2 s) decides which sister has the lead desk.
  const cast = () => pl.setPersona({ mode: state.status.chat_mode, speaker: state.status.thinking_speaker });
  const castTimer = setInterval(cast, 500);
  cast();
  const onConnect = () => { sock.emit('pipeline_join'); draw(); };
  const onAgents = (d) => { agents = (d && d.agents) || agents; draw(); };
  const onRequest = (p) => {
    if (p && p.id && !approvals.some((a) => a.id === p.id)) {
      approvals.push({ id: String(p.id), tool: String(p.tool || ''), preview: String(p.preview || ''), agent: p.agent || 'main', office: p.office });
      draw();
    }
  };
  const drop = (p) => { approvals = approvals.filter((a) => a.id !== (p && p.id)); draw(); };
  const handlers = [['connect', onConnect], ['disconnect', draw], ['agent_update', onAgents],
                    ['office_rooms', (d) => office.set(d && d.rooms)],
                    ['team_thought', (p) => { if (p && p.item && p.item.kind === 'think') thoughts.set(`${p.task}:${p.section}`, String(p.item.text || '').slice(-600)); }],
                    ['approval_request', onRequest], ['approval_resolved', drop], ['approval_expired', drop]];
  for (const [ev, fn] of handlers) sock.on(ev, fn);
  if (sock.connected) sock.emit('pipeline_join');       // rejoin (re-sends agents and open approvals)
  draw();
  _pageTeardown = () => {
    clearInterval(castTimer);
    stopSeason();
    try { sock.emit('pipeline_leave'); } catch (_) {}
    for (const [ev, fn] of handlers) sock.off(ev, fn);  // keep the socket, drop this page's listeners
    office.destroy();
    pl.destroy();
  };
}

async function renderStream(main) {
  main.innerHTML = `
    <div class="page">
      <div class="page-header">
        <div>
          <h1 class="page-title">Stream</h1>
          <div class="page-sub">Control OBS and watch the avatar from anywhere.</div>
        </div>
        <button class="btn btn-sm" id="stream-refresh">Refresh</button>
      </div>
      <div class="page-scroll">
        <div class="stream-layout" id="stream-body">
          <div class="integration-empty">Loading…</div>
        </div>
      </div>
    </div>
  `;
  $('#stream-refresh').addEventListener('click', () => loadStream(true));
  await loadStream(true);
  stopStreamPolling();
  _streamState.pollTimer = setInterval(() => {
    if (state.view === 'stream' && !document.hidden) loadStream(false);
  }, 3000);
}

async function loadStream(force) {
  if (_streamState.busy) return;
  try {
    const data = await api('/api/stream/status');
    applyStreamData(data, force);
  } catch (e) {
    const body = $('#stream-body');
    if (body) body.innerHTML = `<div class="integration-empty">
      Failed to load: ${escapeHtml(e.message)}</div>`;
  }
}

function applyStreamData(data, force = false) {
  const fp = fingerprint(data);
  if (!force && fp === _streamState.fp) return;
  _streamState.data = data;
  _streamState.fp = fp;
  renderStreamBody();
}

function renderStreamBody() {
  const body = $('#stream-body');
  if (!body) return;
  const d = _streamState.data;

  // Keep the player iframe across redraws so a 3 s poll doesn't
  // restart the video.
  const oldPlayer = $('#stream-player', body);
  const embed = d.embed_url ? withTwitchParent(d.embed_url) : '';
  body.innerHTML = '';

  if (embed) {
    if (oldPlayer && oldPlayer.dataset.src === embed) {
      body.appendChild(oldPlayer);
    } else {
      const wrap = document.createElement('div');
      wrap.className = 'stream-player';
      wrap.id = 'stream-player';
      wrap.dataset.src = embed;
      const frame = document.createElement('iframe');
      frame.src = embed;
      frame.title = 'Stream preview';
      frame.allow = 'autoplay; fullscreen; picture-in-picture';
      frame.allowFullscreen = true;
      frame.referrerPolicy = 'no-referrer';
      wrap.appendChild(frame);
      body.appendChild(wrap);
    }
  }

  const grid = document.createElement('div');
  grid.className = 'integration-grid';
  grid.appendChild(buildObsCard(d.obs || {}));
  grid.appendChild(buildSubtitleCard(d.subtitles || {}, d.obs || {}));
  grid.appendChild(buildRemoteCard(d));
  if (!embed) grid.appendChild(buildEmbedHintCard());
  body.appendChild(grid);
}

// Twitch's player refuses to load without parent=<embedding host>.
function withTwitchParent(url) {
  try {
    const u = new URL(url);
    if (u.hostname === 'player.twitch.tv' && !u.searchParams.has('parent')) {
      u.searchParams.set('parent', location.hostname);
    }
    return u.toString();
  } catch {
    return '';
  }
}

function streamCard(title, stateClass, stateLabel) {
  const card = document.createElement('div');
  card.className = 'integration-card';
  const header = document.createElement('div');
  header.className = 'integration-header';
  const wrap = document.createElement('div');
  wrap.className = 'integration-title-wrap';
  const name = document.createElement('div');
  name.className = 'integration-name';
  name.textContent = title;
  wrap.appendChild(name);
  if (stateLabel) {
    const pill = document.createElement('span');
    pill.className = `integration-status state-${stateClass}`;
    pill.textContent = stateLabel;
    wrap.appendChild(pill);
  }
  header.appendChild(wrap);
  card.appendChild(header);
  return card;
}

function streamText(card, text, cls = 'integration-desc') {
  const el = document.createElement('div');
  el.className = cls;
  el.textContent = text;
  card.appendChild(el);
  return el;
}

function buildObsCard(obs) {
  if (!obs.connected) {
    const card = streamCard('OBS Studio', 'warn', 'disconnected');
    streamText(card, obs.error || 'Not connected.', 'integration-message');
    streamText(card,
      'Enable Tools → WebSocket Server Settings in OBS, then set the ' +
      'password on the Integrations page.');
    const actions = document.createElement('div');
    actions.className = 'integration-actions';
    const link = document.createElement('a');
    link.className = 'btn btn-sm';
    link.href = '#/integrations';
    link.textContent = 'Open Integrations';
    actions.appendChild(link);
    card.appendChild(actions);
    return card;
  }

  const live = !!obs.streaming;
  const card = streamCard(
    'OBS Studio', live ? 'err' : 'off', live ? `live ${obs.timecode.split('.')[0]}` : 'offline',
  );
  streamText(card, `OBS ${obs.obs_version} · scene: ${obs.current_scene || '—'}`);

  if (obs.scenes && obs.scenes.length) {
    const label = streamText(card, 'Scenes', 'stream-label');
    label.id = 'stream-scenes-label';
    const scenes = document.createElement('div');
    scenes.className = 'stream-scenes';
    scenes.setAttribute('role', 'group');
    scenes.setAttribute('aria-labelledby', 'stream-scenes-label');
    for (const name of obs.scenes) {
      const btn = document.createElement('button');
      const on = name === obs.current_scene;
      btn.className = 'btn btn-sm stream-scene' + (on ? ' active' : '');
      btn.textContent = name;
      btn.setAttribute('aria-pressed', on ? 'true' : 'false');
      btn.addEventListener('click', () => {
        if (!on) streamAction('/api/stream/scene', { scene: name }, btn);
      });
      scenes.appendChild(btn);
    }
    card.appendChild(scenes);
  }

  const actions = document.createElement('div');
  actions.className = 'integration-actions';
  const go = document.createElement('button');
  if (live) {
    go.className = 'btn btn-danger';
    go.textContent = 'Stop stream';
    go.addEventListener('click', () => {
      if (confirm('Stop the stream? Viewers will be disconnected.')) {
        streamAction('/api/stream/stop', {}, go);
      }
    });
  } else {
    go.className = 'btn btn-primary';
    go.textContent = 'Go live';
    go.addEventListener('click', () => {
      if (confirm('Start streaming? OBS will go live with the current scene.')) {
        streamAction('/api/stream/start', {}, go);
      }
    });
  }
  actions.appendChild(go);
  card.appendChild(actions);
  return card;
}

function buildSubtitleCard(subs, obs) {
  const card = streamCard(
    'Subtitles', subs.enabled ? 'ok' : 'off', subs.enabled ? 'on' : 'off',
  );
  if (!subs.enabled) {
    streamText(card, 'Turned off. Set OBS_SUBTITLES_ENABLED = True in constants.py.');
    return card;
  }
  streamText(card,
    'Each spoken line is written here in timed chunks. In OBS, add a ' +
    'Text source and turn on "Read from file":');
  streamText(card, subs.file, 'integration-message');
  streamText(card, obs.subtitle_source
    ? `Also pushed live to the "${obs.subtitle_source}" source.`
    : 'Tip: set "Subtitle text source" on the Integrations page for ' +
      'instant updates instead of OBS\'s file polling.');
  return card;
}

function buildRemoteCard(d) {
  const origins = d.public_origins || [];
  const card = streamCard(
    'Remote access', origins.length ? 'ok' : 'off',
    origins.length ? 'configured' : 'local only',
  );
  if (origins.length) {
    streamText(card, 'Lumi accepts sign-ins from:');
    for (const o of origins) streamText(card, o, 'integration-message');
    if (d.remote) streamText(card, 'You are connected through the tunnel.');
  } else {
    streamText(card,
      'Only reachable from this computer. To reach Lumi from campus or ' +
      'your phone, run this on the host:');
    streamText(card, 'python scripts/setup_tunnel.py', 'integration-message');
  }
  return card;
}

function buildEmbedHintCard() {
  const card = streamCard('Stream preview', 'off', 'not set');
  streamText(card,
    'Set "Stream embed URL" on the OBS Studio integration to watch the ' +
    'avatar here, e.g. https://player.twitch.tv/?channel=yourname or ' +
    'https://www.youtube.com/embed/live_stream?channel=CHANNEL_ID.');
  return card;
}

async function streamAction(path, body, btn) {
  if (_streamState.busy) return;
  _streamState.busy = true;
  const prev = btn.textContent;
  btn.disabled = true;
  btn.textContent = '…';
  try {
    const res = await api(path, { method: 'POST', body, csrf: true });
    applyStreamData({ ..._streamState.data, obs: res.obs }, true);
  } catch (e) {
    alert(e.message);
    btn.disabled = false;
    btn.textContent = prev;
  } finally {
    _streamState.busy = false;
  }
}

/* ==============================================================
   SETTINGS (Phase 10.14)
   ============================================================== */

const _settingsState = {
  activeTab: 'profile',
  general:   null,
  about:     null,
  advanced:  null,
  sessions:  null,
};

const _SI = (d) => `<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true">${d}</svg>`;
const SETTINGS_TABS = [
  { id: 'profile', group: 'You', label: 'Account', icon: _SI('<circle cx="12" cy="8" r="4"/><path d="M4 21a8 8 0 0 1 16 0"/>'),
    desc: 'Your photo and the things you’d like Lumi to know about you.' },
  { id: 'security', label: 'Security', icon: _SI('<path d="M12 2l8 4v6c0 5-3.5 8.5-8 10-4.5-1.5-8-5-8-10V6z"/>'),
    desc: 'Signed-in sessions and your password.' },
  { id: 'appearance', group: 'Look and feel', label: 'Appearance', icon: _SI('<circle cx="12" cy="12" r="9"/><path d="M12 3a9 9 0 0 0 0 18z" fill="currentColor"/>'),
    desc: 'Theme, clock, units, weather city and timezone.' },
  { id: 'go-personas', group: 'Companion', link: 'personas', label: 'Characters', icon: _SI('<path d="M7 17L17 7M9 7h8v8"/>'),
    desc: 'Lumi, Lux and your own: who’s in the chat and their profiles (Studio).' },
  { id: 'go-voice', link: 'voice', label: 'Voice and audio', icon: _SI('<path d="M7 17L17 7M9 7h8v8"/>'),
    desc: 'The voices they speak with (Characters).' },
  { id: 'ai', label: 'AI & models', icon: _SI('<rect x="5" y="5" width="14" height="14" rx="3"/><path d="M9 1v4M15 1v4M9 19v4M15 19v4M1 9h4M1 15h4M19 9h4M19 15h4"/>'),
    desc: 'Where Lumi thinks: local models, Cloud Escalation and Gaming Mode.' },
  { id: 'go-models', link: 'models', label: 'Local models', icon: _SI('<path d="M7 17L17 7M9 7h8v8"/>'),
    desc: 'Models on this PC and how chat is routed.' },
  { id: 'go-memory', link: 'memory', label: 'Memory', icon: _SI('<path d="M7 17L17 7M9 7h8v8"/>'),
    desc: 'What they remember, and the diary (Workspace).' },
  { id: 'go-integrations', group: 'Connections', link: 'integrations', label: 'Connections', icon: _SI('<path d="M7 17L17 7M9 7h8v8"/>'),
    desc: 'Discord, Spotify, calendar, mail and other accounts.' },
  { id: 'devices', label: 'Desktop Island and devices', icon: _SI('<rect x="3" y="4" width="18" height="12" rx="2"/><path d="M8 20h8M12 16v4"/>'),
    desc: 'Lumi Island on this PC and on your other devices.' },
  { id: 'hotkeys', group: 'Controls', label: 'Hotkeys', icon: _SI('<rect x="2" y="6" width="20" height="12" rx="2"/><path d="M6 10h.01M10 10h.01M14 10h.01M18 10h.01M7 14h10"/>'),
    desc: 'Shortcuts that work anywhere on this PC, even while Lumi is in the background.' },
  { id: 'instant', label: 'Instant control', icon: _SI('<path d="M13 2L4 14h7l-1 8 9-12h-7z"/>'),
    desc: 'Control the video or page in Firefox by voice or in the chat, with no wait.' },
  { id: 'advanced', group: 'System', label: 'Advanced', icon: _SI('<path d="M4 6h10M18 6h2M4 12h4M12 12h8M4 18h12M20 18h0"/><circle cx="16" cy="6" r="2"/><circle cx="10" cy="12" r="2"/><circle cx="18" cy="18" r="2"/>'),
    desc: 'Debug tools, and resetting parts of Lumi’s data.' },
  { id: 'about', label: 'About', icon: _SI('<circle cx="12" cy="12" r="9"/><path d="M12 11v6M12 7h.01"/>'),
    desc: 'Version and system details.' },
];
const _SETTINGS_ALIASES = { general: 'appearance' };    // old links (Settings, then General, then Display)

let _clearSettingsSearch = () => {};

async function renderSettings(main) {
  if (_settingsState.activeTab === 'connections') {        // old link: accounts live on Integrations now
    _settingsState.activeTab = 'profile';
    return navigate('integrations');
  }
  _settingsState.activeTab = _SETTINGS_ALIASES[_settingsState.activeTab] || _settingsState.activeTab;
  if (!SETTINGS_TABS.some((t) => !t.link && t.id === _settingsState.activeTab)) _settingsState.activeTab = 'profile';
  main.innerHTML = `
    <div class="page">
      <div class="page-header">
        <div>
          <h1 class="page-title">Settings</h1>
          <div class="page-sub" id="settings-sub">Configure Lumi.</div>
        </div>
      </div>
      <div class="settings-wrap">
        <div class="settings-side" id="settings-side">
          <nav class="settings-sidebar" id="settings-sidebar" aria-label="Settings sections"></nav>
        </div>
        <div class="settings-main">
          <header class="settings-head">
            <h2 class="settings-head__title" id="settings-head-title"></h2>
            <p class="settings-head__desc" id="settings-head-desc"></p>
          </header>
          <div class="settings-fields" id="settings-fields">
            <div class="integration-empty">Loading…</div>
          </div>
        </div>
      </div>
    </div>
  `;

  const find = buildSettingsSearch({ where: _settingPlace, open: openSetting });
  _clearSettingsSearch = find.clear;
  $('#settings-side').prepend(find.box);
  $('.settings-main', main).prepend(find.list);
  renderSettingsSidebar();
  await loadSettingsTab();
}

/* Where a setting is, in words, for the search results ('' when this page can't be opened here). */
function _settingPlace(e) {
  if (!e.place) return 'Menu';
  if (e.name === 'Falling snow' && !window.LumiThemes?.manifest?.()?.background?.options?.snow) return '';    // only themes that snow have it
  const tab = SETTINGS_TABS.find((t) => !t.link && t.id === e.place);
  if (tab) return tab.label;
  const [page, part] = e.place.split('/');
  if (!canSee(page)) return '';
  const label = NAV.find((n) => n.id === page).label, inner = part && characterTabs().find((t) => t.id === part);
  return inner ? `${label}, ${inner.label}` : label;
}

/* A search result: open its section (or page), then bring the setting into view. */
async function openSetting(e) {
  const [page, part] = e.place.split('/');
  if (SETTINGS_TABS.some((t) => !t.link && t.id === page)) {
    if (_settingsState.activeTab !== page) {            // already open: keep what you typed there
      _settingsState.activeTab = page;
      renderSettingsSidebar();
      await loadSettingsTab();
    }
  } else if (page) {
    if (part) chooseCharactersTab(part);
    navigate(page);
    state.viaSettings = state.view;
    _sidebar.mark();
  }
  const view = state.view, tab = _settingsState.activeTab;
  if (!(await reveal(e, () => (state.view === view && _settingsState.activeTab === tab ? (view === page || !$('#settings-fields') ? $('#main-content') : $('.settings-main')) : null))) && !page) {
    lumiUi.toast('Open the menu to switch between light and dark.');
  }
}

function renderSettingsSidebar() {
  const side = $('#settings-sidebar');
  if (!side) return;
  side.innerHTML = '';
  for (const t of SETTINGS_TABS) {
    if (t.group) {
      const g = document.createElement('div');
      g.className = 'settings-nav-group';
      g.textContent = t.group;
      side.appendChild(g);
    }
    if (t.link && !canSee(t.link)) continue;
    const el = document.createElement('button');
    el.type = 'button';
    const on = !t.link && t.id === _settingsState.activeTab;
    el.className = 'settings-nav-item' + (on ? ' active' : '');
    if (on) el.setAttribute('aria-current', 'page');
    el.innerHTML = t.icon;
    const span = document.createElement('span');
    span.textContent = t.label;
    el.appendChild(span);
    if (t.link) {
      el.classList.add('settings-nav-link');
      el.title = t.desc;
      el.addEventListener('click', () => {
        navigate(t.link);
        state.viaSettings = state.view;      // Settings stays lit in the sidebar
        _sidebar.mark();
      });
      side.appendChild(el);
      continue;
    }
    el.addEventListener('click', () => {
      _clearSettingsSearch();
      _settingsState.activeTab = t.id;
      renderSettingsSidebar();
      loadSettingsTab();
    });
    side.appendChild(el);
  }
  const on = side.querySelector('.settings-nav-item.active');      // on a phone the sections are one row
  if (on) side.scrollLeft = on.offsetLeft - side.offsetLeft - 24;
}

async function loadSettingsTab() {
  const panel = $('#settings-fields');
  const sub   = $('#settings-sub');
  if (!panel) return;

  panel.innerHTML = '<div class="integration-empty">Loading…</div>';

  const tab = _settingsState.activeTab;
  const meta = SETTINGS_TABS.find(t => t.id === tab) || SETTINGS_TABS[0];
  if (sub) sub.textContent = 'Lumi and your account';
  const ht = $('#settings-head-title'), hd = $('#settings-head-desc');
  if (ht) ht.textContent = meta.label;
  if (hd) hd.textContent = meta.desc;
  const scroller = panel.closest('.settings-main');
  if (scroller) scroller.scrollTop = 0;

  try {
    if (tab === 'profile') {
      await profile.ready();
      panel.replaceChildren(settingsGroup('About you', null, [profile.buildEditor()]));
    } else if (tab === 'hotkeys') {
      await renderHotkeysSettings(panel, { api, group: settingsGroup });
    } else if (tab === 'instant') {
      await renderInstantControlSettings(panel, { api, group: settingsGroup });
    } else if (tab === 'appearance' || tab === 'ai') {
      const data = await api('/api/settings/general');
      _settingsState.general = data;
      (tab === 'appearance' ? renderAppearanceTab : renderAiTab)(panel, data);
    } else if (tab === 'devices') {
      panel.replaceChildren(
        settingsGroup('On this PC', null, [buildIslandField()]),
        settingsGroup('Other devices', 'Use Lumi Island on a laptop or tablet over Tailscale.', [islandRemote.buildRemoteCard()]));
    } else if (tab === 'security') {
      const sessions = await api('/api/settings/security/sessions');
      _settingsState.sessions = sessions.sessions || [];
      renderSecurityTab(panel);
    } else if (tab === 'advanced') {
      const data = await api('/api/settings/advanced');
      _settingsState.advanced = data.targets || [];
      renderAdvancedTab(panel);
    } else if (tab === 'about') {
      const data = await api('/api/settings/about');
      _settingsState.about = data;
      renderAboutTab(panel, data);
    }
  } catch (e) {
    panel.innerHTML = `<div class="integration-empty">
      Failed to load: ${escapeHtml(e.message)}</div>`;
  }
}

/* One titled block of settings rows on a solid card (the rows inside are
   ordinary .settings-field elements; the group draws the dividers). */
function settingsGroup(title, help, children) {
  const sec = document.createElement('section');
  sec.className = 'settings-group';
  if (title) {
    const h = document.createElement('h3');
    h.className = 'settings-group__title';
    h.textContent = title;
    sec.appendChild(h);
  }
  if (help) {
    const p = document.createElement('p');
    p.className = 'settings-group__help';
    p.textContent = help;
    sec.appendChild(p);
  }
  const card = document.createElement('div');
  card.className = 'settings-group__card';
  for (const c of children) if (c) card.appendChild(c);
  sec.appendChild(card);
  return sec;
}

function settingsSaveRow(note) {
  const actions = document.createElement('div');
  actions.className = 'settings-actions';
  if (note) {
    const n = document.createElement('span');
    n.className = 'settings-actions__note';
    n.textContent = note;
    actions.appendChild(n);
  }
  const saveBtn = document.createElement('button');
  saveBtn.className = 'btn btn-primary';
  saveBtn.textContent = 'Save changes';
  saveBtn.addEventListener('click', onSaveGeneral);
  actions.appendChild(saveBtn);
  return actions;
}

/* The wake-up screen's switch: kept in this browser, read at the next start. */
function buildIntroField() {
  const wrap = document.createElement('label'), input = document.createElement('input'), text = document.createElement('span'), help = document.createElement('span');
  wrap.className = 'season-check';
  text.className = 'season-check__text';
  help.className = 'settings-field-help';
  input.type = 'checkbox';
  input.checked = localStorage.getItem(INTRO_KEY) !== '0';
  input.addEventListener('change', () => {
    try { localStorage.setItem(INTRO_KEY, input.checked ? '1' : '0'); } catch { /* storage is off: it stays on */ }
    lumiUi.toast(input.checked ? 'The wake-up screen plays the next time you open Lumi.' : 'Lumi opens straight into the app from now on.');
  });
  help.textContent = 'Lux chases Lumi while everything loads. Off opens the app straight away; the sidebar shows what is still starting.';
  text.append('Show the wake-up screen', help);
  wrap.append(input, text);
  return wrap;
}

function renderAppearanceTab(panel, data) {
  panel.replaceChildren(
    settingsGroup('Theme', null, [lumiUi.buildAppearanceCard()]),
    settingsGroup('Seasonal looks', 'Holiday art and colours on top of your theme, on this browser only. Everything else stays where it is.', [buildSeasonalCard()]),
    settingsGroup('Wake-up screen', 'On this browser only.', [buildIntroField()]),
    settingsGroup('Clock, units and weather', null, [display.buildDisplayCard()]),
    settingsGroup('Region', null, [
      buildSettingsField({
        label: 'Timezone',
        help: 'IANA timezone name, e.g. America/New_York or Europe/London. Lumi uses it for the time and your birthday.',
        value: data.timezone,
        key: 'timezone',
      }),
      settingsSaveRow('Saved to constants.py (a .bak is kept). Applies from the next turn.'),
    ]),
  );
}

function renderAiTab(panel, data) {
  const info = document.createElement('div');
  info.className = 'settings-info-grid';
  const readonly = [
    ['Main model',     data.model_name],
    ['Fast model',     data.fast_model_name + (data.fast_model_enabled ? '' : ' (disabled)')],
    ['Workspace root', data.workspace_root],
    ['Python',         data.python_version],
    ['Platform',       data.platform],
  ];
  for (const [k, v] of readonly) {
    const dt = document.createElement('div');
    dt.className = 'settings-info-key';
    dt.textContent = k;
    const dd = document.createElement('div');
    dd.className = 'settings-info-val';
    dd.textContent = v || '—';
    info.append(dt, dd);
  }
  panel.replaceChildren(
    settingsGroup('Where Lumi thinks', null, [lumiUi.buildHybridCard(), buildGamingModeField()]),
    settingsGroup('Local models (Ollama)', 'Pick which models run on the Models page.', [
      buildSettingsField({
        label: 'Ollama endpoint',
        help: 'Base URL for the local Ollama server. Applies to all Ollama-routed models.',
        value: data.llm_endpoint,
        key: 'llm_endpoint',
      }),
      settingsSaveRow('Applies from the next turn; no restart needed.'),
    ]),
    settingsGroup('What Lumi notices', null, [buildContextWatcherField(data)]),
    settingsGroup('On your desktop', null, [buildDesktopPetField(data)]),
    settingsGroup('Running now', null, [info]),
  );
}

// Context watcher (CONTEXT_WATCHER, modules/context_watcher.py): saved at once,
// live without a restart. PUT /api/settings/general {values: {context_watcher}}.
function buildContextWatcherField(data) {
  const wrap = document.createElement('div');
  wrap.className = 'settings-field settings-toggle';

  const text = document.createElement('div');
  const lbl = document.createElement('div');
  lbl.className = 'settings-label';
  lbl.id = 'context-watcher-label';
  lbl.textContent = 'Notice which app you’re in';
  const h = document.createElement('div');
  h.className = 'settings-field-help';
  h.id = 'context-watcher-help';
  h.textContent = 'Every 5 seconds Lumi reads the title of the window you’re using ' +
    '(no screenshots) to set the mood, and her desktop pet moves to the top ' +
    'right while you code. The title isn’t saved or sent anywhere.';
  text.append(lbl, h);

  const sw = document.createElement('label');
  sw.className = 'switch';
  const input = document.createElement('input');
  input.type = 'checkbox';
  input.checked = !!data.context_watcher;
  input.setAttribute('aria-labelledby', 'context-watcher-label');
  input.setAttribute('aria-describedby', 'context-watcher-help');
  const knob = document.createElement('span');
  knob.className = 'switch-slider';
  sw.append(input, knob);
  wrap.append(text, sw);

  input.addEventListener('change', async () => {
    input.disabled = true;
    try {
      const res = await api('/api/settings/general', {
        method: 'PUT', csrf: true, body: { values: { context_watcher: input.checked } },
      });
      _settingsState.general = res.general;
      input.checked = !!res.general.context_watcher;
    } catch (e) {
      input.checked = !input.checked;
      alert(`Couldn't change this setting: ${e.message}`);
    } finally {
      input.disabled = false;
    }
  });
  return wrap;
}

// Floating Lumi (modules/desktop_pet.py): the same switch as on Island Home,
// saved on this PC and pushed to Island at once. PUT {values: {desktop_pet}}.
function buildDesktopPetField(data) {
  const wrap = document.createElement('div');
  wrap.className = 'settings-field settings-toggle';
  const text = document.createElement('div');
  const lbl = document.createElement('div');
  lbl.className = 'settings-label';
  lbl.id = 'desktop-pet-label';
  lbl.textContent = 'Floating Lumi';
  const h = document.createElement('div');
  h.className = 'settings-field-help';
  h.id = 'desktop-pet-help';
  h.textContent = 'Lumi floats on your desktop (with Lumi Island running) and shows when ' +
    'she’s thinking or using a tool. Drag her anywhere to pin her there; ' +
    'double-click her to let her roam again.';
  text.append(lbl, h);
  const sw = document.createElement('label');
  sw.className = 'switch';
  const input = document.createElement('input');
  input.type = 'checkbox';
  input.checked = data.desktop_pet !== false;
  input.setAttribute('aria-labelledby', 'desktop-pet-label');
  input.setAttribute('aria-describedby', 'desktop-pet-help');
  const knob = document.createElement('span');
  knob.className = 'switch-slider';
  sw.append(input, knob);
  wrap.append(text, sw);
  input.addEventListener('change', async () => {
    input.disabled = true;
    try {
      const res = await api('/api/settings/general', {
        method: 'PUT', csrf: true, body: { values: { desktop_pet: input.checked } },
      });
      _settingsState.general = res.general;
      input.checked = res.general.desktop_pet !== false;
    } catch (e) {
      input.checked = !input.checked;
      alert(`Couldn't change this setting: ${e.message}`);
    } finally {
      input.disabled = false;
    }
  });
  return wrap;
}

// Lumi Island (island/, a Tauri app): Lumi starts and stops it, so it
// needs no terminal. POST /api/island; 409 means it isn't built yet.
function buildIslandField() {
  const wrap = document.createElement('div');
  wrap.className = 'settings-field settings-toggle';

  const text = document.createElement('div');
  const lbl = document.createElement('div');
  lbl.className = 'settings-label';
  lbl.id = 'island-label';
  lbl.textContent = 'Lumi Island';
  const h = document.createElement('div');
  h.className = 'settings-field-help';
  const defaultHelp = 'A small island at the top of the screen: Lumi’s face and ' +
    'status, plus Home, Chat and Calendar mini-apps so you can talk to her and ' +
    'check your day without leaving a game. Hover to peek, click to open; ' +
    'tool approvals show up there too.';
  h.textContent = defaultHelp;
  text.append(lbl, h);

  const sw = document.createElement('label');
  sw.className = 'switch';
  const input = document.createElement('input');
  input.type = 'checkbox';
  input.disabled = true;
  input.setAttribute('aria-labelledby', 'island-label');
  const knob = document.createElement('span');
  knob.className = 'switch-slider';
  sw.append(input, knob);
  wrap.append(text, sw);

  const show = (d) => {
    input.checked = !!d.enabled;
    h.textContent = d.message ? `${defaultHelp} ${d.message}` : defaultHelp;
  };

  api('/api/island')
    .then(show)
    .catch(() => { h.textContent = `${defaultHelp} (Couldn’t read the current state.)`; })
    .finally(() => { input.disabled = false; });

  input.addEventListener('change', async () => {
    input.disabled = true;
    try {
      show(await api('/api/island', {
        method: 'POST', csrf: true, body: { enabled: input.checked },
      }));
    } catch (e) {
      input.checked = !input.checked;
      h.textContent = `${defaultHelp} ${e.message}`;
    } finally {
      input.disabled = false;
    }
  });
  return wrap;
}

// Gaming Mode applies the moment it's flipped (POST /api/gaming_mode),
// separate from the Save button below.
function buildGamingModeField() {
  const wrap = document.createElement('div');
  wrap.className = 'settings-field settings-toggle';

  const text = document.createElement('div');
  const lbl = document.createElement('div');
  lbl.className = 'settings-label';
  lbl.id = 'gaming-mode-label';
  lbl.textContent = 'Gaming Mode';
  const h = document.createElement('div');
  h.className = 'settings-field-help';
  h.textContent = 'Frees VRAM and CPU for a heavy game: models unload after ' +
    'every reply (replies start slower), and the Minecraft agent rests ' +
    'until you send it an order.';
  text.append(lbl, h);

  const sw = document.createElement('label');
  sw.className = 'switch';
  const input = document.createElement('input');
  input.type = 'checkbox';
  input.disabled = true;
  input.setAttribute('aria-labelledby', 'gaming-mode-label');
  const knob = document.createElement('span');
  knob.className = 'switch-slider';
  sw.append(input, knob);
  wrap.append(text, sw);

  api('/api/gaming_mode')
    .then(d => { input.checked = !!d.enabled; })
    .catch(() => { h.textContent += ' (Couldn’t read the current state.)'; })
    .finally(() => { input.disabled = false; });

  input.addEventListener('change', async () => {
    input.disabled = true;
    try {
      const d = await api('/api/gaming_mode', {
        method: 'POST', csrf: true, body: { enabled: input.checked },
      });
      input.checked = !!d.enabled;
    } catch (e) {
      input.checked = !input.checked;
      alert(`Couldn't switch Gaming Mode: ${e.message}`);
    } finally {
      input.disabled = false;
    }
  });
  return wrap;
}

function buildSettingsField({ label, help, value, key, type = 'text' }) {
  const wrap = document.createElement('div');
  wrap.className = 'settings-field';

  const lbl = document.createElement('label');
  lbl.className = 'settings-label';
  lbl.textContent = label;
  wrap.appendChild(lbl);

  const inp = document.createElement('input');
  inp.type = type;
  inp.className = 'settings-input';
  inp.dataset.key = key;
  inp.value = value == null ? '' : String(value);
  wrap.appendChild(inp);

  if (help) {
    const h = document.createElement('div');
    h.className = 'settings-field-help';
    h.textContent = help;
    wrap.appendChild(h);
  }
  return wrap;
}

async function onSaveGeneral() {
  const btn = document.querySelector('.settings-actions .btn-primary');
  const values = {};
  const tzEl = document.querySelector('.settings-input[data-key="timezone"]');
  const epEl = document.querySelector('.settings-input[data-key="llm_endpoint"]');
  if (tzEl) values.timezone = tzEl.value.trim();
  if (epEl) values.llm_endpoint = epEl.value.trim();

  const orig = btn ? btn.textContent : '';
  if (btn) { btn.disabled = true; btn.textContent = 'Saving…'; }
  try {
    const res = await api('/api/settings/general', {
      method: 'PUT', body: { values }, csrf: true,
    });
    _settingsState.general = res.general;
    flashSettingsSaved('Saved. Live values refreshed.');
    renderSettingsSidebar();
    loadSettingsTab();
  } catch (e) {
    alert('Save failed: ' + e.message);
    if (btn) { btn.disabled = false; btn.textContent = orig; }
  }
}

function renderSecurityTab(panel) {
  panel.innerHTML = '';

  const h = document.createElement('h2');
  h.className = 'settings-section-title';
  h.textContent = 'Security';
  panel.appendChild(h);

  const pwCard = document.createElement('div');
  pwCard.className = 'settings-card';

  const pwTitle = document.createElement('div');
  pwTitle.className = 'settings-card-title';
  pwTitle.textContent = 'Change password';
  pwCard.appendChild(pwTitle);

  const pwHelp = document.createElement('div');
  pwHelp.className = 'settings-help';
  pwHelp.textContent =
    'Your current password is required. Other sessions stay signed in.';
  pwCard.appendChild(pwHelp);

  const oldField = document.createElement('div');
  oldField.className = 'settings-field';
  oldField.innerHTML = '<label class="settings-label">Current password</label>';
  const oldInput = document.createElement('input');
  oldInput.type = 'password';
  oldInput.className = 'settings-input';
  oldInput.id = 'pw-old';
  oldInput.autocomplete = 'current-password';
  oldField.appendChild(oldInput);
  pwCard.appendChild(oldField);

  const newField = document.createElement('div');
  newField.className = 'settings-field';
  newField.innerHTML = '<label class="settings-label">New password (min 8 chars)</label>';
  const newInput = document.createElement('input');
  newInput.type = 'password';
  newInput.className = 'settings-input';
  newInput.id = 'pw-new';
  newInput.autocomplete = 'new-password';
  newField.appendChild(newInput);
  pwCard.appendChild(newField);

  const confirmField = document.createElement('div');
  confirmField.className = 'settings-field';
  confirmField.innerHTML = '<label class="settings-label">Confirm new password</label>';
  const confirmInput = document.createElement('input');
  confirmInput.type = 'password';
  confirmInput.className = 'settings-input';
  confirmInput.id = 'pw-confirm';
  confirmInput.autocomplete = 'new-password';
  confirmField.appendChild(confirmInput);
  pwCard.appendChild(confirmField);

  const pwActions = document.createElement('div');
  pwActions.className = 'settings-actions';
  const pwBtn = document.createElement('button');
  pwBtn.className = 'btn btn-primary';
  pwBtn.textContent = 'Update password';
  pwBtn.addEventListener('click', async () => {
    const oldPw = $('#pw-old').value;
    const newPw = $('#pw-new').value;
    const cnf   = $('#pw-confirm').value;
    if (!oldPw || !newPw) {
      alert('Please fill in all three fields.');
      return;
    }
    if (newPw !== cnf) {
      alert('New passwords do not match.');
      return;
    }
    if (newPw.length < 8) {
      alert('New password must be at least 8 characters.');
      return;
    }
    pwBtn.disabled = true;
    pwBtn.textContent = 'Updating…';
    try {
      const res = await api('/api/settings/security/password', {
        method: 'POST',
        body: { old_password: oldPw, new_password: newPw },
        csrf: true,
      });
      flashSettingsSaved(res.message || 'Password updated.');
      $('#pw-old').value = '';
      $('#pw-new').value = '';
      $('#pw-confirm').value = '';
    } catch (e) {
      alert('Password update failed: ' + e.message);
    } finally {
      pwBtn.disabled = false;
      pwBtn.textContent = 'Update password';
    }
  });
  pwActions.appendChild(pwBtn);
  pwCard.appendChild(pwActions);
  panel.appendChild(pwCard);

  const sessCard = document.createElement('div');
  sessCard.className = 'settings-card';

  const sessTitle = document.createElement('div');
  sessTitle.className = 'settings-card-title';
  sessTitle.textContent = 'Active sessions';
  sessCard.appendChild(sessTitle);

  const sessions = _settingsState.sessions || [];
  if (!sessions.length) {
    const empty = document.createElement('div');
    empty.className = 'settings-help';
    empty.textContent = 'No sessions found.';
    sessCard.appendChild(empty);
  } else {
    const table = document.createElement('div');
    table.className = 'settings-session-table';
    for (const s of sessions) {
      table.appendChild(buildSessionRow(s));
    }
    sessCard.appendChild(table);
  }

  const sessActions = document.createElement('div');
  sessActions.className = 'settings-actions';
  const revokeBtn = document.createElement('button');
  revokeBtn.className = 'btn btn-sm btn-danger';
  revokeBtn.textContent = 'Sign out other sessions';
  revokeBtn.addEventListener('click', async () => {
    if (!confirm('Sign out every session except this one?')) return;
    revokeBtn.disabled = true;
    revokeBtn.textContent = 'Revoking…';
    try {
      const res = await api('/api/settings/security/sessions/revoke-others', {
        method: 'POST', body: {}, csrf: true,
      });
      flashSettingsSaved(res.message || 'Other sessions signed out.');
      loadSettingsTab();
    } catch (e) {
      alert('Failed: ' + e.message);
    } finally {
      revokeBtn.disabled = false;
      revokeBtn.textContent = 'Sign out other sessions';
    }
  });
  sessActions.appendChild(revokeBtn);
  sessCard.appendChild(sessActions);

  panel.appendChild(sessCard);
}

function buildSessionRow(s) {
  const row = document.createElement('div');
  row.className = 'settings-session-row';

  const left = document.createElement('div');
  left.className = 'settings-session-left';

  const idLine = document.createElement('div');
  idLine.className = 'settings-session-id';
  idLine.textContent = s.prefix;
  if (s.is_current) {
    const badge = document.createElement('span');
    badge.className = 'settings-session-badge';
    badge.textContent = 'current';
    idLine.appendChild(badge);
  }
  left.appendChild(idLine);

  const meta = document.createElement('div');
  meta.className = 'settings-session-meta';
  const age = formatDuration(s.age_seconds);
  const exp = formatDuration(s.expires_in_seconds);
  meta.textContent = `Active for ${age} · expires in ${exp}`;
  left.appendChild(meta);

  row.appendChild(left);

  if (!s.is_current) {
    const btn = document.createElement('button');
    btn.className = 'btn btn-sm';
    btn.textContent = 'Revoke';
    btn.addEventListener('click', async () => {
      if (!confirm(`Sign out session ${s.prefix}?`)) return;
      btn.disabled = true;
      try {
        await api('/api/settings/security/sessions/revoke', {
          method: 'POST', body: { prefix: s.prefix }, csrf: true,
        });
        loadSettingsTab();
      } catch (e) {
        alert('Failed: ' + e.message);
        btn.disabled = false;
      }
    });
    row.appendChild(btn);
  }

  return row;
}

function formatDuration(sec) {
  if (sec == null || sec < 0) return '—';
  if (sec < 60) return `${Math.round(sec)}s`;
  if (sec < 3600) return `${Math.round(sec / 60)}m`;
  if (sec < 86400) return `${Math.round(sec / 3600)}h`;
  const days = Math.round(sec / 86400);
  return `${days}d`;
}

function renderAdvancedTab(panel) {
  panel.innerHTML = '';

  const h = document.createElement('h2');
  h.className = 'settings-section-title';
  h.textContent = 'Advanced';
  panel.appendChild(h);

  if (state.isLocal) {
    const dh = document.createElement('h3');
    dh.className = 'settings-subhead';
    dh.textContent = 'Debug';
    const dp = document.createElement('p');
    dp.className = 'settings-field-help';
    dp.textContent = 'Health checks, errors Lumi caught, and her live event log.';
    const debug = document.createElement('div');
    debug.className = 'settings-debug';
    panel.append(dh, dp, debug);
    mountDebug(debug);
    const zh = document.createElement('h3');
    zh.className = 'settings-subhead';
    zh.textContent = 'Reset data';
    panel.appendChild(zh);
  }

  const warn = document.createElement('div');
  warn.className = 'settings-danger-note';
  warn.innerHTML =
    '<strong>Danger zone.</strong> Actions below are irreversible. ' +
    'Each one wipes data on disk. Nothing here touches constants.py or ' +
    'your .env — only the runtime data files.';
  panel.appendChild(warn);

  for (const t of _settingsState.advanced || []) {
    panel.appendChild(buildResetRow(t));
  }
}

function buildResetRow(target) {
  const row = document.createElement('div');
  row.className = 'settings-reset-row' + (target.dangerous ? ' dangerous' : '');

  const left = document.createElement('div');
  left.className = 'settings-reset-left';

  const name = document.createElement('div');
  name.className = 'settings-reset-name';
  name.textContent = target.id;
  left.appendChild(name);

  const desc = document.createElement('div');
  desc.className = 'settings-reset-desc';
  desc.textContent = target.label;
  left.appendChild(desc);

  row.appendChild(left);

  const btn = document.createElement('button');
  btn.className = 'btn btn-sm ' + (target.dangerous ? 'btn-danger' : '');
  btn.textContent = 'Reset';
  btn.addEventListener('click', async () => {
    const confirmText = target.dangerous
      ? `Permanently wipe ${target.label}? This cannot be undone.`
      : `Reset ${target.label}?`;
    if (!confirm(confirmText)) return;
    btn.disabled = true;
    btn.textContent = 'Working…';
    try {
      const res = await api('/api/settings/advanced/reset', {
        method: 'POST',
        body: { target: target.id },
        csrf: true,
      });
      flashSettingsSaved(res.message || 'Done.');
    } catch (e) {
      alert('Reset failed: ' + e.message);
    } finally {
      btn.disabled = false;
      btn.textContent = 'Reset';
    }
  });
  row.appendChild(btn);

  return row;
}

function renderAboutTab(panel, data) {
  panel.innerHTML = '';

  const h = document.createElement('h2');
  h.className = 'settings-section-title';
  h.textContent = 'About';
  panel.appendChild(h);

  const brand = document.createElement('div');
  brand.className = 'settings-about-brand';
  brand.innerHTML = `
    <img class="settings-about-logo" src="/web/icons/icon-192.png" alt="">
    <div>
      <div class="settings-about-name">Lumi</div>
      <div class="settings-about-version">v${escapeHtml(String(data.version))}</div>
    </div>
  `;
  panel.appendChild(brand);

  const info = document.createElement('div');
  info.className = 'settings-info-grid';
  const rows = [
    ['Version',         data.version],
    ['Python',          data.python_version],
    ['Platform',        data.platform],
    ['Workspace root',  data.workspace_root],
    ['Ollama endpoint', data.llm_endpoint],
    ['Main model',      data.model_name],
    ['Fast model',      data.fast_model_name +
      (data.fast_model_enabled ? '' : ' (disabled)')],
    ['Uptime',          data.uptime_human],
    ['Log hub port',    String(data.log_hub_port)],
  ];
  for (const [k, v] of rows) {
    const dt = document.createElement('div');
    dt.className = 'settings-info-key';
    dt.textContent = k;
    const dd = document.createElement('div');
    dd.className = 'settings-info-val';
    dd.textContent = v || '—';
    info.appendChild(dt);
    info.appendChild(dd);
  }
  panel.appendChild(info);

  const modTitle = document.createElement('div');
  modTitle.className = 'settings-card-title';
  modTitle.style.marginTop = '24px';
  modTitle.textContent = 'Modules loaded';
  panel.appendChild(modTitle);

  const modGrid = document.createElement('div');
  modGrid.className = 'settings-module-grid';
  for (const m of data.modules || []) {
    const chip = document.createElement('span');
    chip.className = 'settings-module-chip' + (m.enabled ? '' : ' off');
    chip.textContent = m.name + (m.enabled ? '' : ' · off');
    modGrid.appendChild(chip);
  }
  panel.appendChild(modGrid);

  // Where the project lives: site, demo, source, docs, community, bug reports.
  const proj = document.createElement('div');
  proj.className = 'settings-credits';
  const projTitle = document.createElement('div');
  projTitle.className = 'settings-card-title';
  projTitle.style.marginTop = '24px';
  projTitle.textContent = 'Project Lumi';
  proj.appendChild(projTitle);
  const projLine = document.createElement('p');
  PROJECT_LINKS.forEach(([label, url], i) => {
    if (i) projLine.appendChild(document.createTextNode(' · '));
    const a = document.createElement('a');
    a.href = url; a.target = '_blank'; a.rel = 'noopener noreferrer';
    a.textContent = label;
    projLine.appendChild(a);
  });
  proj.appendChild(projLine);
  panel.appendChild(proj);

  // The developer, with links to their own pages.
  const dev = document.createElement('div');
  dev.className = 'settings-credits';
  const devTitle = document.createElement('div');
  devTitle.className = 'settings-card-title';
  devTitle.style.marginTop = '24px';
  devTitle.textContent = 'Developer';
  dev.appendChild(devTitle);
  const devLine = document.createElement('p');
  const devName = document.createElement('strong');
  devName.textContent = 'Anthony Nguyen';
  devLine.appendChild(devName);
  for (const [label, url] of [
    ['Website', 'https://stevejaman.github.io'],
    ['GitHub', 'https://github.com/SteveJaman'],
    ['LinkedIn', 'https://www.linkedin.com/in/anthony-nguyen-ce'],
  ]) {
    devLine.appendChild(document.createTextNode(' · '));
    const a = document.createElement('a');
    a.href = url; a.target = '_blank'; a.rel = 'noopener noreferrer';
    a.textContent = label;
    devLine.appendChild(a);
  }
  dev.appendChild(devLine);
  panel.appendChild(dev);

  const credits = document.createElement('div');
  credits.className = 'settings-credits';
  credits.innerHTML = `
    <div class="settings-card-title" style="margin-top:24px">Credits</div>
    <p>Architecture inspired by <strong>Neuro-sama</strong> (Vedal987).</p>
    <p>Built on Ollama, ChromaDB, faster-whisper, Fish Audio,
       Playwright, pyvts, aiohttp, python-socketio, and pyautogui.</p>
    <p class="settings-credits-foot">
      Local, experimental AI companion project. All responses are
      generated dynamically by the language model.
    </p>
  `;
  panel.appendChild(credits);
}

function flashSettingsSaved(message) {
  const sub = $('#settings-sub');
  if (!sub) return;
  const prev = sub.textContent;
  sub.textContent = message || 'Saved.';
  sub.classList.add('persona-saved');
  setTimeout(() => {
    sub.textContent = prev;
    sub.classList.remove('persona-saved');
  }, 2000);
}

/* ==============================================================
   UTIL + BOOT
   ============================================================== */
function escapeHtml(s) {
  return String(s).replace(/[&<>"']/g, c =>
    ({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));
}

initTheme();   // <-- new line — runs before auth so there's no flash

(async () => {
  await checkAuth();
})();

// Installable app (Home Screen, full screen): the service worker at /sw.js. Browsers only
// allow one over HTTPS (Tailscale Serve) or on this PC.
if ('serviceWorker' in navigator && (location.protocol === 'https:'
    || ['localhost', '127.0.0.1', '[::1]'].includes(location.hostname))) {
  window.addEventListener('load', () => {
    navigator.serviceWorker.register('/sw.js', { scope: '/' }).catch(() => {});
  });
}
