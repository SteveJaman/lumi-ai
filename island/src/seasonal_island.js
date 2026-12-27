/* The Island's seasonal look (docs/seasonal-experiences.md): the same local calendar as the web app (seasonal/, copied from web/
 * by scripts/sync_themes.py), over whatever theme the Island has. Only the looks in LOOKS exist here; Christmas stays as it was.
 *
 * Used by the Island page and by the pet's own window. The choice is kept in this Island (Settings, Seasonal look) and both
 * windows hear about it through localStorage. Pictures only: words, buttons, approvals and stickers in the chat stay the same. */
import { dayFromDate, readCalendar, readLunar, readManifest, readRegistry, resolve, freshPrefs } from './seasonal/seasonal.js';

const LOOKS = ['new-year'];
const KEY = 'lumi-island-season', BASE = 'seasonal/', SCENES = ['office-room.webp'];
const root = document.documentElement;
const broken = new Set();
let data = null, look = '', bundle = null, timer = 0, run = 0;
const ask = new URLSearchParams(location.search).get('season');          // the browser preview: index.html?season=new-year

const saved = () => { try { const v = localStorage.getItem(KEY) || 'auto'; return v === 'off' || LOOKS.includes(v) ? v : 'auto'; } catch (_) { return 'auto'; } };
const read = async (path) => { const r = await fetch(BASE + path); if (!r.ok) throw new Error(`${path}: ${r.status}`); return r.json(); };

function wanted() {
  const pick = ask === 'off' || LOOKS.includes(ask) ? ask : saved();
  const prefs = freshPrefs();
  prefs.enabled = pick !== 'off';
  if (LOOKS.includes(pick)) { prefs.mode = 'manual'; prefs.manualId = pick; }
  const { id } = resolve(dayFromDate(new Date()), prefs, data);
  return id === 'default' ? '' : id;
}

async function refresh() {
  clearTimeout(timer);
  const now = new Date();                                                  // look again just after local midnight
  timer = setTimeout(refresh, new Date(now.getFullYear(), now.getMonth(), now.getDate() + 1, 0, 0, 1) - now);
  if (!data) return;
  const id = wanted(), mine = ++run;
  if (id === look) return;
  let next = null;
  if (id) {
    try { next = readManifest(await read(`${id}/theme.json`), id, BASE); } catch (e) { console.warn('[season]', e.message); }
    if (mine !== run) return;
  }
  look = next ? id : ''; bundle = next; broken.clear();
  if (look) root.dataset.season = look; else delete root.dataset.season;
  window.dispatchEvent(new CustomEvent('island-season', { detail: { id: look } }));
  faces(); header();
}

/** A sister's picture for a moment ('' the usual one, thinking, listening, ...), or '' when the usual picture should show. */
const MOODS = { lumi: ['chibi', 'thinking', 'listening', 'curious', 'working', 'love', 'resting', 'laughing', 'smug', 'annoyed'], lux: ['chibi', 'thinking', 'listening', 'curious', 'working', 'laughing', 'gaming', 'smug', 'annoyed'] };
function figure(who, mood = '') {
  if (!look || !MOODS[who] || (mood && !MOODS[who].includes(mood))) return '';
  const src = `${BASE}${look}/figures/${who}${mood ? `-${mood}` : ''}.webp`;
  return broken.has(src) ? '' : src;
}
const scene = (file) => (bundle && SCENES.includes(file) && bundle.scenes[file]) || '';

/** Give an <img> the sister's seasonal face, or `usual`; it keeps up with later changes and falls back if the file won't load. */
function face(img, who, usual) {
  img.dataset.seasonWho = who; img.dataset.seasonUsual = usual;
  dress(img);
}
function dress(img) {
  const src = figure(img.dataset.seasonWho), want = src || img.dataset.seasonUsual;
  if (img.getAttribute('src') !== want) {
    img.onerror = src ? () => { broken.add(src); dress(img); } : null;
    img.src = want;
  }
  img.classList.toggle('is-season', !!src);
}
const faces = () => document.querySelectorAll('img[data-season-who]').forEach(dress);

// Her face in the header, over the usual clip: whoever is in the chat, and what she's doing.
const island = document.getElementById('island'), avatar = document.getElementById('avatar');
const DOING = { thinking: 'thinking', tool_use: 'thinking', listening: 'listening', gaming: 'gaming' };
let shown = null;
function header() {
  if (!avatar) return;
  const who = root.classList.contains('shadow') ? 'lux' : 'lumi';
  const src = figure(who, DOING[island.dataset.status] || '') || figure(who);
  if (src && !shown) {
    shown = document.createElement('img');
    shown.className = 'season-face'; shown.alt = ''; shown.draggable = false;
    shown.onerror = () => { broken.add(shown.getAttribute('src')); header(); };
    avatar.querySelector('.ring').before(shown);
  }
  if (!shown) return;
  shown.hidden = !src;
  avatar.classList.toggle('has-season', !!src);
  if (src && shown.getAttribute('src') !== src) shown.src = src;
}
if (island) {
  const watch = new MutationObserver(header);
  watch.observe(island, { attributes: true, attributeFilter: ['data-status'] });
  watch.observe(root, { attributes: true, attributeFilter: ['class'] });
}

const pick = document.getElementById('season-pick');
if (pick) {
  pick.value = saved();
  pick.addEventListener('change', () => { try { localStorage.setItem(KEY, pick.value); } catch (_) { /* this visit only */ } refresh(); });
}
window.addEventListener('storage', (e) => { if (e.key === KEY || e.key === null) { if (pick) pick.value = saved(); refresh(); } });
document.addEventListener('visibilitychange', () => { if (!document.hidden) refresh(); });   // the PC slept past midnight
window.addEventListener('focus', refresh);

window.IslandSeason = { figure, scene, face, get look() { return look; } };
Promise.all([read('calendar.json'), read('registry.json'), read('lunar-new-year.json').catch(() => null)]).then(([c, r, l]) => {
  const themes = readCalendar(c);
  data = { themes, available: readRegistry(r, themes).filter((id) => LOOKS.includes(id)), lunar: readLunar(l) };
  return refresh();
}).catch((e) => console.warn('[season] the usual look stays:', e.message));
