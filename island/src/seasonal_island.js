/* The Island's seasonal look (docs/seasonal-experiences.md): the same local calendar as the web app (seasonal/, copied from web/
 * by scripts/sync_themes.py), over whatever theme the Island has. Only the looks in LOOKS exist here; Christmas stays as it was.
 *
 * Used by the Island page and by the pet's own window. The choice is kept in this Island (Settings, Seasonal look): the same as
 * the web app (island.js hands over what Lumi says), or its own. Both windows hear about it through localStorage. Pictures only:
 * words, buttons, approvals and stickers in the chat stay the same. */
import { dayFromDate, readCalendar, readLunar, readManifest, readPrefs, readRegistry, resolve, freshPrefs } from './seasonal/seasonal.js';

const LOOKS = ['new-year'];
const KEY = 'lumi-island-season', WEB_KEY = 'lumi-island-season-web', BASE = 'seasonal/', SCENES = ['office-room.webp'];
const root = document.documentElement;
const broken = new Set();
let data = null, look = '', art = true, bundle = null, timer = 0, run = 0;
const ask = new URLSearchParams(location.search).get('season');          // the browser preview: index.html?season=new-year

const get = (k) => { try { return localStorage.getItem(k); } catch (_) { return null; } };
const put = (k, v) => { try { localStorage.setItem(k, v); } catch (_) { /* this visit only */ } };
const saved = () => { const v = get(KEY); return v === 'auto' || v === 'off' || LOOKS.includes(v) ? v : 'web'; };
const read = async (path) => { const r = await fetch(BASE + path); if (!r.ok) throw new Error(`${path}: ${r.status}`); return r.json(); };

function choice() {
  const pick = ask === 'off' || LOOKS.includes(ask) ? ask : saved();
  if (pick === 'web') { try { return readPrefs(JSON.parse(get(WEB_KEY) || 'null')); } catch (_) { /* damaged: the calendar */ } }
  const prefs = freshPrefs();
  prefs.enabled = pick !== 'off';
  if (LOOKS.includes(pick)) { prefs.mode = 'manual'; prefs.manualId = pick; }
  return prefs;
}

async function refresh() {
  clearTimeout(timer);
  const now = new Date();                                                  // look again just after local midnight
  timer = setTimeout(refresh, new Date(now.getFullYear(), now.getMonth(), now.getDate() + 1, 0, 0, 1) - now);
  if (!data) return;
  const prefs = choice(), { id: on } = resolve(dayFromDate(now), prefs, data), id = on === 'default' ? '' : on, mine = ++run;
  if (id === look && prefs.characterArt === art) return;
  let next = null;
  if (id) {
    try { next = readManifest(await read(`${id}/theme.json`), id, BASE); } catch (e) { console.warn('[season]', e.message); }
    if (mine !== run) return;
  }
  look = next ? id : ''; bundle = next; art = prefs.characterArt; broken.clear();
  if (look) root.dataset.season = look; else delete root.dataset.season;
  tell();
}
function tell() {
  root.classList.toggle('season-art', !!look && art);
  pictures(); faces(); header();
  window.dispatchEvent(new CustomEvent('island-season', { detail: { id: look } }));
}
function fail(src) { if (src && !broken.has(src)) { broken.add(src); tell(); } }

/** This look's picture for the Island ('lumi-thinking', 'header') or the pet, or '' when the usual one should show. */
function picture(kind, name) {
  const all = look && art && bundle ? bundle[kind] : null;
  const src = all && Object.hasOwn(all, name) ? all[name] : '';
  return broken.has(src) ? '' : src;
}
const figure = (who, mood = 'idle') => picture('island', `${who}-${mood}`);
const pet = (who, mood) => picture('pet', `${who}-${mood}`);
const scene = (file) => (art && bundle && SCENES.includes(file) && !broken.has(bundle.scenes[file]) && bundle.scenes[file]) || '';

// The pictures seasonal_island.css draws as backgrounds. A background can't say it failed, so each is loaded once as an image too.
const SPOTS = { '--art-header': 'header', '--art-office': 'office' };
const FIGURES = { '--fig-hello': 'waving', '--fig-happy': 'happy', '--fig-look': 'curious', '--fig-think': 'thinking', '--fig-listen': 'listening' };
const tried = new Set();
function pictures() {
  if (!island) return;
  const who = root.classList.contains('shadow') ? 'lux' : 'lumi';
  const all = { ...SPOTS, ...Object.fromEntries(Object.entries(FIGURES).map(([k, m]) => [k, `${who}-${m}`])) };
  for (const [prop, name] of Object.entries(all)) {
    const src = picture('island', name);
    if (!src) { root.style.removeProperty(prop); continue; }
    root.style.setProperty(prop, `url("${new URL(src, document.baseURI).href}")`);
    if (tried.has(src)) continue;
    tried.add(src);
    const img = new Image();
    img.onerror = () => fail(src);
    img.src = src;
  }
  root.classList.toggle('season-header', !!picture('island', 'header'));
  root.classList.toggle('season-office', !!picture('island', 'office'));
}

/** Give an <img> the sister's seasonal face, or `usual`; it keeps up with later changes and falls back if the file won't load. */
function face(img, who, usual) {
  img.dataset.seasonWho = who; img.dataset.seasonUsual = usual;
  dress(img);
}
function dress(img) {
  const who = img.dataset.seasonWho, bust = figure(who, 'chibi'), src = bust || figure(who), want = src || img.dataset.seasonUsual;
  if (img.getAttribute('src') !== want) {
    img.onerror = src ? () => fail(src) : null;
    img.src = want;
  }
  img.classList.toggle('is-season', !!src);
  img.classList.toggle('is-tall', !!src && !bust);                         // a standing picture: only her head fits a small circle
}
const faces = () => document.querySelectorAll('img[data-season-who]').forEach(dress);

// Her face in the header, over the usual clip: whoever is in the chat, and what she's doing or how she feels.
const island = document.getElementById('island'), avatar = document.getElementById('avatar');
const DOING = { thinking: 'thinking', tool_use: 'curious', speaking: 'speaking', listening: 'listening', gaming: 'gaming' };
let shown = null, mood = null, voice = '';
function feeling() {
  if (!mood) return 'idle';
  if (mood.frustration > 0.6) return 'annoyed';
  if (mood.valence > 0.6 && mood.arousal > 0.6) return 'laughing';
  if (mood.valence > 0.5) return 'happy';
  if (mood.curiosity > 0.7) return 'curious';
  if (mood.frame === 'threat') return 'annoyed';
  return mood.frame === 'play' && mood.arousal > 0.4 ? 'smug' : 'idle';
}
function header() {
  if (!avatar) return;
  const who = root.classList.contains('shadow') ? 'lux' : 'lumi';
  const doing = island.dataset.status, name = DOING[voice || doing] || (doing === 'idle' ? feeling() : 'idle');
  const src = figure(who, name) || figure(who);
  if (src && !shown) {
    shown = document.createElement('img');
    shown.className = 'season-face is-tall'; shown.alt = ''; shown.draggable = false;
    shown.onerror = () => fail(shown.getAttribute('src'));
    avatar.querySelector('.ring').before(shown);
  }
  if (!shown) return;
  shown.hidden = !src;
  avatar.classList.toggle('has-season', !!src);
  if (src && shown.getAttribute('src') !== src) shown.src = src;
  shown.dataset.pose = src.includes('-curious') ? `${who}-curious` : '';
}
if (island) {
  new MutationObserver(header).observe(island, { attributes: true, attributeFilter: ['data-status'] });
  let who = root.classList.contains('shadow');
  new MutationObserver(() => { const now = root.classList.contains('shadow'); if (now !== who) { who = now; pictures(); header(); } })
    .observe(root, { attributes: true, attributeFilter: ['class'] });
  window.addEventListener('lumi-mood', (e) => { mood = e.detail; header(); });
}

const pick = document.getElementById('season-pick');
if (pick) {
  pick.value = saved();
  pick.addEventListener('change', () => { put(KEY, pick.value); refresh(); });
}
window.addEventListener('storage', (e) => { if (e.key === KEY || e.key === WEB_KEY || e.key === null) { if (pick) pick.value = saved(); refresh(); } });
document.addEventListener('visibilitychange', () => { if (!document.hidden) refresh(); });   // the PC slept past midnight
window.addEventListener('focus', refresh);

window.IslandSeason = {
  figure, pet, scene, face, fail,
  /** What the web app chose (modules/season_sync.py); null when it never said, and then the calendar decides. */
  web(choice) { const v = choice ? JSON.stringify(choice) : ''; if (v !== (get(WEB_KEY) || '')) put(WEB_KEY, v); refresh(); },
  /** You're talking: she listens (voice_state in island.js). */
  voice(state) { const v = state === 'user_speaking' || state === 'listening' ? 'listening' : ''; if (v !== voice) { voice = v; header(); } },
  get look() { return look; },
};
mood = window.lumiMood || null;
if (window.lumiSeasonChoice !== undefined) window.IslandSeason.web(window.lumiSeasonChoice);
Promise.all([read('calendar.json'), read('registry.json'), read('lunar-new-year.json').catch(() => null)]).then(([c, r, l]) => {
  const themes = readCalendar(c);
  data = { themes, available: readRegistry(r, themes).filter((id) => LOOKS.includes(id)), lunar: readLunar(l) };
  return refresh();
}).catch((e) => console.warn('[season] the usual look stays:', e.message));
