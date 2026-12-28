/* The seasonal look on the page: keeps your settings, works out what shows today (web/seasonal.js) and tells the
 * pages when it changes. Everything is local: the calendar, the art and your settings; nothing is asked of any server
 * but Lumi's own files, and a birth date never leaves this browser.
 *
 * It never touches the base theme (data-lumi-theme) or light/dark (data-theme). It sets <html data-season="christmas">
 * and --season-* colours; web/seasonal.css does the rest. One timer, for the next local midnight, off while the tab is hidden. */

import { updateCelebration, cancelCelebration } from './new_year.js';
import * as S from './seasonal.js';

const BASE = '/web/art/seasonal/';
const KEY = 'lumi-seasonal:v1:';                       // + who is signed in; this browser only
const OLD_KEY = 'lumi-home-holiday-art';               // the holiday art switch before this; read once, never changed
const CHARACTER_ROLES = ['homeDuo', 'lumi', 'lux', 'lumiChibi', 'luxChibi'];
const root = typeof document === 'undefined' ? { dataset: {} } : document.documentElement;       // Home's own tests load this without a page

const M = {
  user: '', prefs: S.freshPrefs(), data: null, preview: null, day: 0, timer: 0,
  share: null, bundles: new Map(), broken: new Set(), listeners: new Set(), sign: '', now: null, loading: null, pending: null, wired: false, enter: 0,
};
const NONE = { id: 'default', source: 'auto', event: null };

// ── your settings ────────────────────────────────────────────────
const key = () => KEY + (M.user || 'local');
const get = (k) => { try { return localStorage.getItem(k); } catch (_) { return null; } };
function put(p) { try { localStorage.setItem(key(), JSON.stringify(p)); return true; } catch (_) { return false; } }
function load() {
  let raw = null;
  try { raw = JSON.parse(get(key()) || 'null'); } catch (_) { /* damaged: the defaults */ }
  const p = S.readPrefs(raw);
  if (!p.migrated) {                                   // once per person here: "Usual art" before means no Christmas until you say so
    if (get(OLD_KEY) === '0' && !p.excludedIds.includes('christmas')) p.excludedIds.push('christmas');
    p.migrated = true;
    put(p);
  }
  return p;
}
export const prefs = () => JSON.parse(JSON.stringify(M.prefs));
/** Save settings; anything not given stays. Returns false when this browser won't keep them (they still apply now). */
export function save(patch) {
  M.prefs = S.readPrefs({ ...M.prefs, ...patch, version: S.PREFS_VERSION, migrated: true });
  const kept = put(M.prefs);
  refresh();
  if (M.share) M.share(S.sharedPrefs(M.prefs));
  return kept;
}
/** Tell `fn` the shareable part of your choice whenever you change it; the Island can follow it. */
export function shareWith(fn) { M.share = fn; }
export function shareNow() { if (M.share) M.share(S.sharedPrefs(M.prefs)); }
/** Back to the usual appearance: only the seasonal settings are forgotten, and the seasonal look is off. */
export function restoreUsual() {
  M.preview = null;
  return save({ ...S.freshPrefs(), enabled: false });
}

// ── the bundled files ────────────────────────────────────────────
async function json(path) {
  const r = await fetch(BASE + path, { credentials: 'same-origin' });
  if (!r.ok) throw new Error(`${path}: HTTP ${r.status}`);
  return r.json();
}
async function loadData() {
  try {
    const [cal, reg, lunar] = await Promise.all([json('calendar.json'), json('registry.json'), json('lunar-new-year.json').catch(() => null)]);
    const themes = S.readCalendar(cal);
    M.data = { themes, available: S.readRegistry(reg, themes), lunar: S.readLunar(lunar) };
  } catch (e) {
    console.warn('[season]', e.message);               // the usual look; tried again when you come back to the tab
    M.data = null; M.loading = null;
  }
  refresh();
}
/** The calendar has been read, and the art list of the look that shows. */
export function ready() { return Promise.resolve(M.loading).then(() => M.pending); }
export const data = () => M.data;
async function loadBundle(id) {
  M.bundles.set(id, null);                             // asked for; only a look that shows is ever fetched
  try { M.bundles.set(id, S.readManifest(await json(`${id}/theme.json`), id, BASE)); }
  catch (e) { console.warn('[season]', e.message); M.bundles.set(id, false); }
  refresh();
}

// ── working it out ───────────────────────────────────────────────
function refresh() {
  M.day = S.dayFromDate(new Date());
  M.now = M.data ? S.resolve(M.day, M.prefs, M.data, M.preview) : NONE;
  let shown = M.now.id;
  if (shown !== 'default') {
    if (!M.bundles.has(shown)) M.pending = loadBundle(shown);
    if (M.bundles.get(shown) === null) { cancelCelebration(); schedule(); return; }     // on its way: one change, when it's here
    if (!M.bundles.get(shown)) shown = 'default';                  // refused
  }
  const b = shown === 'default' ? null : M.bundles.get(shown);
  const today = M.data && S.eventOn(M.day, M.prefs, M.data, { ignoreExcluded: true });
  const sign = JSON.stringify([!!M.data, today && today.key, shown, M.now.source === 'preview', M.now.event && M.now.event.key, M.now.source === 'usual', M.prefs.excludedIds,
                               M.prefs.enabled, M.prefs.characterArt, M.prefs.motion, root.dataset.theme, [...M.broken]]);
  schedule();
  updateCelebration(M.user, M.prefs, shown === 'new-year' && !M.preview && M.now.event?.id === shown,
    () => document.querySelector('.dashboard-page') && !document.body.classList.contains('lumi-booting'));
  if (sign === M.sign) return;
  M.sign = sign;
  const was = root.dataset.season || 'default';
  tokens(b);
  if (b) root.dataset.season = shown; else delete root.dataset.season;
  if (shown !== was) opening(b);
  brand(); faces(); previewBar();
  for (const fn of [...M.listeners]) { try { fn(current()); } catch (e) { console.error('[season]', e); } }
}
function schedule() {
  clearTimeout(M.timer); M.timer = 0;
  if (document.hidden || !M.data) return;
  const n = new Date(), next = new Date(n.getFullYear(), n.getMonth(), n.getDate() + 1);
  M.timer = setTimeout(refresh, Math.max(1000, next - n + 250));
}
function wake() {
  if (document.hidden) { cancelCelebration(); clearTimeout(M.timer); M.timer = 0; return; }
  if (!M.data && !M.loading && M.wired) M.loading = loadData();
  refresh();
}

/** Start (or follow a new sign-in). */
export function start(user) {
  M.user = String(user || '');
  M.preview = null;
  M.prefs = load();
  if (!M.wired) {
    M.wired = true;
    document.addEventListener('visibilitychange', wake);
    document.addEventListener('play', cancelCelebration, true);
    window.addEventListener('hashchange', cancelCelebration);
    window.matchMedia('(prefers-reduced-motion: reduce)').addEventListener('change', wake);
    window.addEventListener('focus', wake);
    window.addEventListener('pageshow', wake);
    window.addEventListener('storage', (e) => { if (e.key === key() || e.key === null) { M.prefs = load(); refresh(); } });
    new MutationObserver(refresh).observe(root, { attributes: true, attributeFilter: ['data-theme', 'data-lumi-theme'] });
  }
  if (!M.loading) M.loading = loadData(); else refresh();
  return M.loading;
}

/** Hear about changes; returns the way to stop. */
export function on(fn) { M.listeners.add(fn); return () => M.listeners.delete(fn); }

export function current() {
  const id = root.dataset.season || 'default';
  return { id, source: M.now ? M.now.source : 'auto', event: M.now && M.now.event, characterArt: M.prefs.characterArt, day: M.day };
}
/** The address of a picture in the look that shows, or '' for the usual one. */
export function art(role) {
  const b = M.bundles.get(root.dataset.season);
  if (!b || (CHARACTER_ROLES.includes(role) && !M.prefs.characterArt)) return '';
  const url = b.assets[role] || '';
  return M.broken.has(url) ? '' : url;
}
const extra = (kind, name) => {
  const b = M.bundles.get(root.dataset.season), all = b && M.prefs.characterArt && b[kind];
  const url = all && Object.hasOwn(all, name) ? all[name] : '';
  return M.broken.has(url) ? '' : url;
};
/** This look's version of a scene ('hero-duo.webp'), or '' for the usual one. */
export const scene = (file) => extra('scenes', file);
/** The banner for a whole page, or '' when this look has none (or it didn't load). */
export const pageScene = (view, part) => scene(S.pageScene(view, part));
/** A picture that didn't load: the usual one from now on, everywhere. */
export function broken(url) { if (url && !M.broken.has(url)) { M.broken.add(url); refresh(); } }

// ── colours, the opening fade, the mark, the faces ───────────────
function tokens(b) {
  let st = document.getElementById('season-tokens');
  if (!b) { if (st) st.remove(); return; }
  if (!st) { st = document.createElement('style'); st.id = 'season-tokens'; document.head.appendChild(st); }
  const url = (role) => (b.assets[role] && !M.broken.has(b.assets[role]) ? `url("${b.assets[role]}")` : 'none');
  const block = (mode, sky) => Object.entries(b.tokens[mode]).map(([k, v]) => `--season-${k}:${v};`).join('') + `--season-sky:${url(sky)};`;
  st.textContent = `html[data-surface="web"][data-season="${b.id}"]{${block('dark', 'skyDark')}--season-frost:${url('frost')};--season-ms:${b.motion.durationMs}ms;}
html[data-surface="web"][data-season="${b.id}"][data-theme="light"]{${block('light', 'skyLight')}}`;
}
function opening(b) {
  clearTimeout(M.enter); delete root.dataset.seasonOpening;
  if (!b || !b.motion.iterations || !b.motion.durationMs || !M.prefs.motion || document.hidden
      || window.matchMedia('(prefers-reduced-motion: reduce)').matches) return;
  root.dataset.seasonOpening = '';
  M.enter = setTimeout(() => { delete root.dataset.seasonOpening; }, b.motion.durationMs + 100);
}
/** Show `url` in an image, or its own picture when there's none; a picture that fails gives the usual one back. */
function swap(img, url) {
  if (!img.dataset.usual) {
    img.dataset.usual = img.getAttribute('src');
    const own = img.onerror;
    img.onerror = (e) => {
      const bad = img.getAttribute('src');
      if (bad === img.dataset.usual) { if (own) own.call(img, e); return; }
      img.src = img.dataset.usual;
      img.classList.remove('is-season');
      broken(bad);
    };
  }
  const want = url || img.dataset.usual;
  if (img.getAttribute('src') !== want) img.src = want;
  img.classList.toggle('is-season', !!url);
}
function brand() {
  const img = document.querySelector('.brand-logo-img');
  if (img) swap(img, img.parentElement.getBoundingClientRect().width > 32 ? art('mark') : '');
}
const FACE_ROLE = { lumi: 'lumi', shadow: 'lux', lux: 'lux' };
/** A built-in sister's small picture follows the season; anyone else's is left alone. Returns the element. */
export function face(img, who, usual) {
  if (!(img instanceof HTMLImageElement) || !Object.hasOwn(FACE_ROLE, who)) return img;
  img.decoding = 'async';
  if (usual) { if (img.dataset.usual) img.dataset.usual = usual; else img.setAttribute('src', usual); }
  img.dataset.seasonFace = who;
  swap(img, art(FACE_ROLE[who]));
  return img;
}
const sceneOf = (img) => scene(img.dataset.seasonPage) || scene(img.dataset.seasonScene);
/** An image of a scene from web/art/ that follows the season; with a page, that page's own banner comes first. Returns the element. */
export function sceneImage(img, file, view = '', part = '') {
  if (!img.getAttribute('src')) img.src = `/web/art/${file}`;
  img.dataset.seasonScene = file;
  img.dataset.seasonPage = view ? S.pageScene(view, part) : '';
  swap(img, sceneOf(img));
  return img;
}
function faces() {
  document.querySelectorAll('img[data-season-scene]').forEach((i) => swap(i, sceneOf(i)));
  document.querySelectorAll('img[data-season-face]').forEach((i) => swap(i, art(FACE_ROLE[i.dataset.seasonFace])));
}

/** The little figure for one place: whoever is in the chat, the sisters taking turns by the day in Duo. '' for your own characters. */
export function chibi(mode) {
  const who = mode === 'duo' ? (M.day % 2 ? 'shadow' : 'lumi') : mode;
  return who === 'lumi' ? art('lumiChibi') : who === 'shadow' ? art('luxChibi') : '';
}

// ── Home's button, previews, greetings ───────────────────────────
/** Home's shortcut: { hidden, on } while an event is on today (or one you turned off would be). */
export function shortcut() {
  if (!M.data || !M.prefs.enabled || M.preview) return { hidden: true, on: false };
  const today = S.eventOn(M.day, M.prefs, M.data, { ignoreExcluded: true });
  return { hidden: !today && !(M.prefs.mode === 'manual' && current().id !== 'default'), on: current().id !== 'default', key: today && today.key, id: today && today.id };
}
/** Usual art for this occurrence only, or the seasonal art back (which also lifts an opt-out). */
export function toggleUsual() {
  const s = shortcut();
  if (s.on) return save({ mode: 'auto', suppressed: s.key || '', ...(s.key ? {} : { manualId: 'default' }) });
  return save({ mode: 'auto', suppressed: '', excludedIds: M.prefs.excludedIds.filter((x) => x !== s.id) });
}
/** Look at a season without saving anything; null ends it. */
export function preview(id) { M.preview = id || null; refresh(); }
export const previewing = () => M.preview;
function previewBar() {
  let bar = document.getElementById('season-preview');
  const t = M.preview && M.prefs.enabled && M.data && M.data.themes.find((x) => x.id === M.preview);
  if (!t) { if (bar) bar.remove(); return; }
  if (!bar) {
    bar = document.createElement('div');
    bar.id = 'season-preview'; bar.className = 'season-preview'; bar.setAttribute('role', 'status');
    const b = document.createElement('button');
    b.type = 'button'; b.className = 'btn'; b.textContent = 'Exit preview';
    b.addEventListener('click', () => preview(null));
    bar.append(document.createElement('span'), b);
    document.body.appendChild(bar);
  }
  const title = t.id === 'new-year'
    ? (root.getAttribute('data-theme') === 'light' ? 'First Sunrise' : 'Midnight Celebration')
    : t.title;
  bar.firstChild.textContent = `Previewing ${title}. Nothing is saved.`;
}
/** Sent with your message: the event she may mention once ('' for none). The date is this device's; Lumi checks it too. */
export function greeting() {
  if (!M.data || !root.dataset.season) return '';
  if (root.dataset.season === 'new-year' && !M.prefs.celebrationGreeting) return '';
  return S.greetable(S.dayFromDate(new Date()), M.prefs, M.data, M.preview);
}

/** For the settings page: what shows, what's next, with settings that aren't saved yet. */
export function outlook(p) {
  if (!M.data) return null;
  const clean = S.readPrefs({ ...p, version: S.PREFS_VERSION });
  return { now: S.resolve(M.day, clean, M.data), next: clean.enabled ? S.nextEvent(M.day, clean, M.data) : null };
}
