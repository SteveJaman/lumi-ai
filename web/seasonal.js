/* Seasonal looks: which one is on, for a given day. Nothing here touches the page, storage, the clock or the
 * network, so every rule can be tested with a date (tests/seasonal.test.mjs). web/seasonal_manager.js does the rest.
 *
 * A day is a whole number, the local calendar date counted from 1970-01-01, so adding days never meets a clock change. */

export const REGIONS = [
  { id: 'US', label: 'United States', about: 'Thanksgiving' },
  { id: 'VN', label: 'Vietnam', about: 'Tết' },
  { id: 'CN', label: 'China', about: 'Lunar New Year' },
];
const REGION_IDS = REGIONS.map((r) => r.id);
export const PREFS_VERSION = 1;

// ── days ─────────────────────────────────────────────────────────
export const dayOf = (y, m, d) => Math.floor(Date.UTC(y, m - 1, d) / 864e5);
export const dayFromDate = (date) => dayOf(date.getFullYear(), date.getMonth() + 1, date.getDate());
export function partsOf(day) {
  const d = new Date(day * 864e5);
  return { y: d.getUTCFullYear(), m: d.getUTCMonth() + 1, d: d.getUTCDate(), wd: d.getUTCDay() };
}
export const isLeap = (y) => (y % 4 === 0 && y % 100 !== 0) || y % 400 === 0;
/** A Date at local noon on that day, for showing it. */
export function localDate(day) { const p = partsOf(day); return new Date(p.y, p.m - 1, p.d, 12); }

const LENGTH = [31, 29, 31, 30, 31, 30, 31, 31, 30, 31, 30, 31];
export function validMonthDay(s) {
  const x = typeof s === 'string' && /^(\d\d)-(\d\d)$/.exec(s);
  return !!x && +x[1] >= 1 && +x[1] <= 12 && +x[2] >= 1 && +x[2] <= LENGTH[+x[1] - 1];
}
/** "02-29" is the last day of February: the 28th in a year without a leap day. */
function monthDay(y, s) {
  const [m, d] = s.split('-').map(Number);
  return dayOf(y, m, m === 2 && d === 29 && !isLeap(y) ? 28 : d);
}

// ── the bundled files, checked before use ────────────────────────
const ID = /^[a-z][a-z0-9-]{0,39}$/;
const HEX = /^#(?:[0-9a-f]{3,4}|[0-9a-f]{6}|[0-9a-f]{8})$/i;
const ANCHORS = ['regional-table', 'fourth-thursday-november', 'private-month-day'];
const plain = (o) => !!o && typeof o === 'object' && !Array.isArray(o);
const pair = (w) => Array.isArray(w) && w.length === 2 && w.every(validMonthDay);
const text = (s, n = 80) => typeof s === 'string' && s.length > 0 && s.length <= n;

function validWindow(w) {
  if (w === null || pair(w)) return true;
  if (!plain(w) || !ANCHORS.includes(w.anchor)) return false;
  if (![w.before ?? 0, w.after ?? 0].every((n) => Number.isInteger(n) && n >= 0 && n <= 60)) return false;
  if (w.anchor === 'private-month-day') return true;
  return Array.isArray(w.regions) && w.regions.length > 0 && w.regions.every((r) => REGION_IDS.includes(r));
}
export function readCalendar(raw) {
  if (!plain(raw) || raw.version !== 1 || !Array.isArray(raw.themes)) throw new Error('seasonal calendar: unknown version');
  const seen = new Set(), themes = [];
  for (const t of raw.themes) {
    if (!plain(t) || !ID.test(t.id || '') || seen.has(t.id)) throw new Error(`seasonal calendar: bad or repeated id ${t && t.id}`);
    if (!text(t.title) || !Number.isInteger(t.priority) || !validWindow(t.window)
        || !Array.isArray(t.swatches) || t.swatches.length !== 2 || !t.swatches.every((c) => HEX.test(c))
        || !text(t.motif, 200) || !text(t.symbol, 4) || !text(t.stage, 20)) throw new Error(`seasonal calendar: bad entry ${t.id}`);
    seen.add(t.id);
    themes.push({ id: t.id, title: t.title, priority: t.priority, window: t.window, swatches: [...t.swatches],
                  motif: t.motif, symbol: t.symbol, stage: t.stage });
  }
  if (!seen.has('default')) throw new Error('seasonal calendar: no default');
  const over = raw.anniversaryOverride;
  if (over != null) {
    if (!validMonthDay(over)) throw new Error('seasonal calendar: bad anniversaryOverride');
    const a = themes.find((t) => t.id === 'anniversary');
    if (a) a.window = [over, over];
  }
  return themes;
}
export function readRegistry(raw, themes) {
  if (!plain(raw) || raw.version !== 1 || !Array.isArray(raw.bundles)) throw new Error('seasonal registry: unknown version');
  return [...new Set(raw.bundles)].filter((id) => id !== 'default' && themes.some((t) => t.id === id));
}
export function readLunar(raw) {
  const out = {};
  if (!plain(raw) || raw.version !== 1 || !plain(raw.regions)) return out;            // no table: those years are skipped
  for (const r of REGION_IDS) for (const [y, md] of Object.entries(plain(raw.regions[r]) ? raw.regions[r] : {})) {
    if (/^\d{4}$/.test(y) && validMonthDay(md)) (out[r] = out[r] || {})[y] = md;
  }
  return out;
}

const TOKENS = ['accent', 'secondary', 'background', 'panel', 'border', 'shadow'];
export const ROLES = ['homeDuo', 'skyDark', 'skyLight', 'lumi', 'lux', 'lumiChibi', 'luxChibi', 'mark', 'frost'];
const SHARED = {
  'shared/face-lumi.webp': '/web/art/face-lumi.webp',
  'shared/face-lux.webp': '/web/art/face-lux.webp',
  'shared/card-lumi.webp': '/web/art/card-lumi.webp',
  'shared/card-lux.webp': '/web/art/card-lux.webp',
  'shared/holiday-duo.webp': '/web/art/holiday-duo.webp',
};
const FILE = /^(?:[a-z0-9][a-z0-9-]*\/)*[a-z0-9][a-z0-9-]*\.(?:webp|svg|png)$/;
const SHADOW = /^0 \d{1,2}px \d{1,2}px #[0-9a-f]{3,8}$/i;
/** A bundle's theme.json as { id, tokens, motion, assets: role -> address }. A bad colour refuses the bundle; a bad or
 *  missing picture only drops that picture, and its canonical art stays. */
export function readManifest(raw, id, base = '/web/art/seasonal/') {
  if (!plain(raw) || raw.version !== 1 || raw.id !== id || !ID.test(id)) throw new Error(`seasonal bundle ${id}: wrong id or version`);
  const tokens = {};
  for (const mode of ['light', 'dark']) {
    if (!plain(raw[mode])) throw new Error(`seasonal bundle ${id}: no ${mode} colours`);
    tokens[mode] = {};
    for (const k of TOKENS) {
      const v = raw[mode][k];
      if (typeof v !== 'string' || !(k === 'shadow' ? SHADOW : HEX).test(v)) throw new Error(`seasonal bundle ${id}: bad ${mode} ${k}`);
      tokens[mode][k] = v;
    }
  }
  const m = plain(raw.motion) ? raw.motion : {};
  const motion = { durationMs: Number.isInteger(m.durationMs) && m.durationMs >= 0 && m.durationMs <= 1000 ? m.durationMs : 0,
                   iterations: m.iterations === 1 ? 1 : 0 };
  const assets = {};
  for (const role of ROLES) {
    const p = plain(raw.assets) ? raw.assets[role] : null;
    if (typeof p !== 'string') continue;
    if (Object.hasOwn(SHARED, p)) assets[role] = SHARED[p];
    else if (FILE.test(p) && !p.startsWith('shared/')) assets[role] = `${base}${id}/${p}`;
  }
  // A look may also bring its own version of a scene the app shows (by its usual file name), a banner for a whole page (by its
  // key, PAGE_SCENE below), and pictures for the Island and the desktop pet.
  const named = (o, key) => Object.fromEntries(Object.entries(plain(o) ? o : {}).slice(0, 60)
    .filter(([k, p]) => key.test(k) && typeof p === 'string' && FILE.test(p) && !p.startsWith('shared/')).map(([k, p]) => [k, `${base}${id}/${p}`]));
  return { id, tokens, motion, assets, scenes: named(raw.scenes, /^[a-z0-9-]{1,40}(?:\.webp)?$/), island: named(raw.island, /^[a-z-]{1,30}$/), pet: named(raw.pet, /^[a-z-]{1,30}$/) };
}

/** Each page's banner, by the page's address. A part of a page can have its own: 'memory/diary', 'chat/duo'. */
const PAGE_SCENE = {
  'dashboard/duo': 'home-duo', 'dashboard/lumi': 'home-lumi', 'dashboard/shadow': 'home-lux',
  chat: 'chat-empty', 'chat/duo': 'chat-duo', projects: 'projects', workspace: 'workspace', tasks: 'tasks', pipeline: 'office',
  browser: 'browser', pc: 'pc-control', memory: 'memory', 'memory/diary': 'diary', code: 'code', games: 'activities', stage: 'studio',
  personas: 'characters', persona: 'characters', lux: 'characters', voice: 'characters', models: 'models', integrations: 'connections',
  hotkeys: 'hotkeys', instant: 'instant-control', settings: 'settings', stream: 'stream', steam: 'steam',
  watch: 'watch', youtube: 'watch', twitch: 'watch', holodex: 'watch',
};
export const PAGE_SCENES = Object.freeze([...new Set(Object.values(PAGE_SCENE))]);
export function pageScene(view, part = '') {
  for (const k of [`${view}/${part}`, view]) if (Object.hasOwn(PAGE_SCENE, k)) return PAGE_SCENE[k];
  return '';
}

// ── what you chose ───────────────────────────────────────────────
export const DEFAULT_PREFS = Object.freeze({
  version: PREFS_VERSION, enabled: true, mode: 'auto', manualId: 'default', regionIds: [], ranges: {},
  characterArt: true, motion: true, celebration: false, celebrationGreeting: false, birthdayMD: '', excludedIds: [], suppressed: '', migrated: false,
});
export const freshPrefs = () => ({ ...DEFAULT_PREFS, regionIds: [], ranges: {}, excludedIds: [] });
/** Saved settings, made safe: anything unknown or damaged falls back to its default. */
export function readPrefs(raw) {
  const p = freshPrefs();
  if (!plain(raw) || raw.version !== PREFS_VERSION) return p;
  for (const k of ['enabled', 'characterArt', 'motion', 'celebration', 'celebrationGreeting', 'migrated']) if (typeof raw[k] === 'boolean') p[k] = raw[k];
  if (raw.mode === 'manual') p.mode = 'manual';
  if (ID.test(raw.manualId || '')) p.manualId = raw.manualId;
  if (Array.isArray(raw.regionIds)) p.regionIds = REGION_IDS.filter((r) => raw.regionIds.includes(r));
  if (Array.isArray(raw.excludedIds)) p.excludedIds = [...new Set(raw.excludedIds)].filter((x) => typeof x === 'string' && ID.test(x)).slice(0, 40);
  if (plain(raw.ranges)) for (const [id, w] of Object.entries(raw.ranges).slice(0, 40)) if (ID.test(id) && pair(w)) p.ranges[id] = [...w];
  if (validMonthDay(raw.birthdayMD)) p.birthdayMD = raw.birthdayMD;
  if (typeof raw.suppressed === 'string' && /^[a-z][a-z0-9-]{0,39}:\d{4}$/.test(raw.suppressed)) p.suppressed = raw.suppressed;
  return p;
}

/** The part of your choice an Island may follow: which look and when. Never a birthday, a region or the celebration. */
export function sharedPrefs(p) {
  const ranges = Object.fromEntries(Object.entries(p.ranges).filter(([id]) => id !== 'birthday'));
  return { version: PREFS_VERSION, enabled: p.enabled, mode: p.mode, manualId: p.manualId, characterArt: p.characterArt,
           excludedIds: [...p.excludedIds], suppressed: p.suppressed, ranges };
}

// ── dates of one event ───────────────────────────────────────────
function thanksgiving(y) { const first = partsOf(dayOf(y, 11, 1)).wd; return dayOf(y, 11, 1 + ((4 - first + 7) % 7) + 21); }

/** The times an event happens around year y, each { id, key, start, end }. A key names one occurrence ("christmas:2026"). */
export function occurrences(theme, y, prefs, lunar) {
  const w = theme.window, made = (start, end, name = '') => ({ id: theme.id, key: `${theme.id}:${y}`, start, end, name });
  if (!w) return [];
  if (Array.isArray(w)) {
    const [a, b] = (prefs.ranges || {})[theme.id] || w;
    return [made(monthDay(y, a), monthDay(b < a ? y + 1 : y, b))];
  }
  const before = w.before || 0, after = w.after || 0;
  if (w.anchor === 'private-month-day') {
    if (!prefs.birthdayMD) return [];
    const d = monthDay(y, prefs.birthdayMD);
    return [made(d - before, d + after)];
  }
  const mine = w.regions.filter((r) => prefs.regionIds.includes(r));
  if (w.anchor === 'fourth-thursday-november') return mine.length ? [made(thanksgiving(y) - before, thanksgiving(y) + after)] : [];
  return mine.filter((r) => (lunar[r] || {})[y]).map((r) => {                       // a year the table doesn't have is skipped
    const d = monthDay(y, lunar[r][y]);
    return made(d - before, d + after, r);
  });
}

function onDay(theme, day, prefs, lunar) {
  const y = partsOf(day).y;
  for (const yy of [y - 1, y, y + 1]) for (const o of occurrences(theme, yy, prefs, lunar)) if (day >= o.start && day <= o.end) return o;
  return null;
}

/** The event the calendar gives that day, before "usual art" for this occurrence is looked at. null: none. */
export function eventOn(day, prefs, { themes, available, lunar }, { ignoreExcluded = false } = {}) {
  let best = null;
  for (const t of themes) {
    if (t.id === 'default' || !available.includes(t.id) || (!ignoreExcluded && prefs.excludedIds.includes(t.id))) continue;
    const o = onDay(t, day, prefs, lunar);
    if (o && (!best || t.priority > best.priority || (t.priority === best.priority && t.id < best.id))) best = { ...o, priority: t.priority };
  }
  return best;
}

/** What shows: off, then a preview, then your own choice, then the calendar.
 *  { id, source, event } where event is today's occurrence, whatever is showing. */
export function resolve(day, prefs, data, preview = null) {
  const event = eventOn(day, prefs, data);
  const has = (id) => id === 'default' || data.available.includes(id);
  if (!prefs.enabled) return { id: 'default', source: 'off', event };
  if (preview && has(preview)) return { id: preview, source: 'preview', event };
  if (prefs.mode === 'manual') return { id: has(prefs.manualId) ? prefs.manualId : 'default', source: 'manual', event };
  if (!event || prefs.suppressed === event.key) return { id: 'default', source: event ? 'usual' : 'auto', event };
  return { id: event.id, source: 'auto', event };
}

/** The next time the calendar changes to another event: { id, key, day, end }. Days a higher event covers are skipped, so the
 *  date is the first one it really shows. null when nothing is coming within two years. */
export function nextEvent(day, prefs, data) {
  const now = eventOn(day, prefs, data);
  let before = now && now.key;
  for (let d = day + 1; d <= day + 800; d++) {
    const e = eventOn(d, prefs, data);
    if (e && e.key !== before && (!now || e.key !== now.key)) return { id: e.id, key: e.key, day: d, end: e.end };
    before = e && e.key;
  }
  return null;
}

/** The event a greeting may mention: today's real one, only while it is what's showing on its own date. */
export function greetable(day, prefs, data, preview = null) {
  if (preview) return '';
  const r = resolve(day, prefs, data);
  if (!r.event || r.id !== r.event.id || r.event.id === 'birthday') return '';       // a birthday never leaves this device
  return r.id;
}
