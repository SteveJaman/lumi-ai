/* Settings → Appearance → Seasonal looks. You change a draft; Apply saves it (this browser, this sign-in), Cancel drops it,
 * Preview only shows it. The rules are web/seasonal.js, the page side web/seasonal_manager.js. */

import * as S from './seasonal.js';
import * as seasonal from './seasonal_manager.js';

const el = (tag, cls, text) => {
  const n = document.createElement(tag);
  if (cls) n.className = cls;
  if (text != null) n.textContent = text;
  return n;
};
const FACES = { 'new-year': '/web/art/seasonal/new-year/figures/lumi-chibi.webp', christmas: '/web/art/seasonal/christmas/characters/lumi-chibi.webp' };       // a tile's picture, loaded when it scrolls in
const LAST = [31, 29, 31, 30, 31, 30, 31, 31, 30, 31, 30, 31];
const monthName = (m) => new Date(2024, m - 1, 1).toLocaleDateString([], { month: 'long' });
const two = (n) => String(n).padStart(2, '0');
const date = (day) => S.localDate(day).toLocaleDateString([], { weekday: 'short', month: 'long', day: 'numeric', year: 'numeric' });
let serial = 0;

function check(text, on, changed, help) {
  const l = el('label', 'season-check'), i = el('input'), t = el('span', 'season-check__text');
  i.type = 'checkbox'; i.checked = on;
  i.addEventListener('change', () => changed(i.checked));
  t.append(el('span', '', text));
  if (help) t.append(el('span', 'settings-field-help', help));
  l.append(i, t);
  return l;
}
/** Month and day pickers; `none` adds a "Not set" choice. changed(value) with "MM-DD" or ''. */
function monthDay(label, value, changed, none) {
  const box = el('span', 'season-md'), m = el('select', 'settings-input'), d = el('select', 'settings-input');
  m.setAttribute('aria-label', `${label}: month`); d.setAttribute('aria-label', `${label}: day`);
  if (none) m.append(new Option('Not set', ''));
  for (let i = 1; i <= 12; i++) m.append(new Option(monthName(i), two(i)));
  const days = (keep) => {
    d.replaceChildren(...Array.from({ length: LAST[(+m.value || 1) - 1] }, (_, i) => new Option(String(i + 1), two(i + 1))));
    d.value = two(Math.min(+keep || 1, d.options.length));
    d.disabled = !m.value;
  };
  m.value = value ? value.slice(0, 2) : (none ? '' : '01');
  days(value ? value.slice(3) : 1);
  const tell = () => changed(m.value ? `${m.value}-${d.value}` : '');
  m.addEventListener('change', () => { days(d.value); tell(); });
  d.addEventListener('change', tell);
  box.append(m, d);
  return box;
}

export function buildSeasonalCard() {
  const wrap = el('div', 'settings-field season-card'), uid = `season${++serial}`;
  const body = el('div', 'season-card__body'), status = el('div', 'season-status');
  status.setAttribute('role', 'status');
  wrap.append(body, status);
  let draft = seasonal.prefs(), themes = [], sum = null, buttons = {}, clean = JSON.stringify(draft);
  const say = (t, bad) => { status.textContent = t; status.classList.toggle('bad', !!bad); };
  const title = (id) => id === 'default' ? 'the usual look' : (themes.find((t) => t.id === id) || {}).title || id;

  function touched() {
    const out = seasonal.outlook(draft);
    sum.replaceChildren();
    if (out) {
      const now = out.now, line = (k, v) => { const p = el('p'); p.append(el('strong', '', `${k}: `), v); return p; };
      const until = now.event && now.id === now.event.id ? `, until ${date(now.event.end)}` : '';
      sum.append(line('Today', !draft.enabled ? 'the usual look (seasonal looks are off)'
        : now.source === 'manual' ? `${title(now.id)}, your choice, on every date`
        : now.source === 'usual' ? `the usual look, because you put ${title(now.event.id)} aside this time` : title(now.id) + until));
      if (draft.enabled && draft.mode === 'auto') sum.append(line('Next', out.next ? `${title(out.next.id)}, ${date(out.next.day)} to ${date(out.next.end)}` : 'nothing in the calendar'));
    }
    const dirty = JSON.stringify(draft) !== clean;
    buttons.apply.disabled = buttons.cancel.disabled = !dirty;
    buttons.preview.disabled = !draft.enabled;
  }
  const set = (patch, redraw) => { Object.assign(draft, patch); say(''); if (redraw) draw(redraw); else touched(); };

  function tile(t, name) {
    const b = el('label', 'season-tile'), input = el('input'), art = el('span', 'season-tile__art'), pick = draft.mode === 'manual' ? draft.manualId : '';
    input.type = 'radio'; input.name = name; input.value = t.id; input.checked = pick === t.id;
    input.addEventListener('change', () => set({ mode: 'manual', manualId: t.id }, `[value="${t.id}"][name="${name}"]`));
    art.style.setProperty('--a', t.swatches[0]); art.style.setProperty('--b', t.swatches[1]);
    art.setAttribute('aria-hidden', 'true');
    if (FACES[t.id]) {
      const i = el('img');
      i.alt = ''; i.width = 88; i.height = 89; i.loading = 'lazy'; i.decoding = 'async'; i.src = FACES[t.id];
      i.onerror = () => i.remove();
      art.append(i);
    }
    const w = Array.isArray(t.window) ? draft.ranges[t.id] || t.window : null;
    const span = w && w.map((x) => new Date(2024, +x.slice(0, 2) - 1, +x.slice(3)).toLocaleDateString([], { month: 'short', day: 'numeric' })).join(' to ');
    const words = el('span', 'season-tile__text');
    words.append(el('strong', '', t.id === 'default' ? 'Usual look' : t.id === 'new-year' ? 'Midnight Celebration / First Sunrise' : t.title), el('span', '', span || 'Every day'));
    const mark = el('span', 'season-tile__check', '✓');
    mark.setAttribute('aria-hidden', 'true');
    b.append(input, art, words, mark);
    return b;
  }

  function draw(focus) {
    const data = seasonal.data();
    body.replaceChildren();
    buttons = {};
    if (!data) { body.append(el('p', 'settings-field-help', 'The seasonal calendar could not be read, so the usual look stays. Reload the page to try again.')); return; }
    themes = data.themes;
    const ready = themes.filter((t) => data.available.includes(t.id));
    sum = el('div', 'season-sum');
    body.append(check('Seasonal looks', draft.enabled, (v) => set({ enabled: v }), 'Off keeps the usual look on every date.'), sum);

    const cols = el('div', 'season-cols'), left = el('fieldset', 'season-set'), right = el('fieldset', 'season-set');
    left.append(el('legend', 'settings-label', 'When it changes'));
    for (const [mode, text, help] of [['auto', 'Follow the calendar', 'Changes at midnight on this device.'], ['manual', 'Always the look I pick', 'Stays until you change it.']]) {
      const l = el('label', 'season-check'), i = el('input'), t = el('span', 'season-check__text');
      i.type = 'radio'; i.name = `${uid}-mode`; i.value = mode; i.checked = draft.mode === mode;
      i.addEventListener('change', () => set({ mode }, `[name="${uid}-mode"][value="${mode}"]`));
      t.append(el('span', '', text), el('span', 'settings-field-help', help));
      l.append(i, t); left.append(l);
    }
    right.append(el('legend', 'settings-label', 'What may change'),
      check('Lumi and Lux in seasonal art', draft.characterArt, (v) => set({ characterArt: v }), 'Off keeps their usual pictures; seasonal colours stay.'),
      check('A short fade when it starts', draft.motion, (v) => set({ motion: v }), 'Never plays when your device asks for less motion.'),
      check('New Year countdown and fireworks', draft.celebration, (v) => set({ celebration: v }),
        'On Home, during the last minute of December 31. Quiet mode, calls, games and reduced motion pause the celebration.'),
      check('Midnight greeting from Lumi and Lux', draft.celebrationGreeting, (v) => set({ celebrationGreeting: v }),
        'Adds a short message to the optional celebration.'));
    cols.append(left, right);
    body.append(cols);

    const gal = el('fieldset', 'season-set'), grid = el('div', 'season-gallery');
    gal.append(el('legend', 'settings-label', 'Pick a look'));
    grid.append(...[themes.find((t) => t.id === 'default'), ...ready].map((t) => tile(t, `${uid}-look`)));
    gal.append(grid);
    body.append(gal);

    const cal = el('fieldset', 'season-set');
    cal.append(el('legend', 'settings-label', 'Dates'));
    // Home once had a button that put a season aside for one year: it shows as off here, and ticking it brings it back.
    const out = seasonal.outlook(draft), aside = out && out.now.source === 'usual' && out.now.event ? out.now.event.id : '';
    for (const t of ready) {
      const row = el('div', 'season-range');
      row.append(check(`${t.title} in the calendar`, !draft.excludedIds.includes(t.id) && t.id !== aside,
        (v) => set({ excludedIds: v ? draft.excludedIds.filter((x) => x !== t.id) : [...draft.excludedIds, t.id], ...(v ? { suppressed: '' } : {}) })));
      if (Array.isArray(t.window)) {
        const w = draft.ranges[t.id] || t.window;
        const put = (i) => (v) => { const n = [...(draft.ranges[t.id] || t.window)]; n[i] = v; set({ ranges: { ...draft.ranges, [t.id]: n } }); reset.disabled = false; };
        const reset = el('button', 'btn btn-sm', 'Usual dates');
        reset.type = 'button'; reset.disabled = !draft.ranges[t.id];
        reset.setAttribute('aria-label', `Usual dates for ${t.title}`);
        reset.addEventListener('click', () => { const r = { ...draft.ranges }; delete r[t.id]; set({ ranges: r }, `[aria-label="${t.title} from: month"]`); });
        const from = el('span', 'season-range__part'), to = el('span', 'season-range__part');
        from.append(el('span', '', 'From'), monthDay(`${t.title} from`, w[0], put(0)));
        to.append(el('span', '', 'to'), monthDay(`${t.title} to`, w[1], put(1)));
        row.append(from, to, reset);
      }
      cal.append(row);
    }
    body.append(cal);

    const more = el('details', 'season-more'), regions = el('fieldset', 'season-set'), bday = el('fieldset', 'season-set');
    more.open = !!wrap.querySelector('.season-more[open]') || draft.regionIds.length > 0 || !!draft.birthdayMD;
    more.append(el('summary', '', 'Holidays by region, and your birthday'),
      el('p', 'settings-field-help', 'The art for these isn’t made yet, so for now they change nothing. Your choices are kept for when it is.'));
    regions.append(el('legend', 'settings-label', 'Regions'), ...S.REGIONS.map((r) => check(`${r.label} (${r.about})`, draft.regionIds.includes(r.id),
      (v) => set({ regionIds: v ? [...draft.regionIds, r.id] : draft.regionIds.filter((x) => x !== r.id) }))));
    bday.append(el('legend', 'settings-label', 'Birthday (optional)'), monthDay('Birthday', draft.birthdayMD, (v) => set({ birthdayMD: v }), true),
      el('p', 'settings-field-help', 'Month and day only, kept in this browser and never sent anywhere. A February 29 birthday shows on February 28 in other years.'));
    const pair = el('div', 'season-cols');
    pair.append(regions, bday);
    more.append(pair);
    body.append(more);

    const acts = el('div', 'season-acts');
    const button = (key, text, cls, fn) => { const b = el('button', cls, text); b.type = 'button'; b.addEventListener('click', fn); buttons[key] = b; acts.append(b); };
    button('apply', 'Apply', 'btn btn-primary', () => {
      seasonal.preview(null);
      const kept = seasonal.save(draft);
      draft = seasonal.prefs(); clean = JSON.stringify(draft);
      draw();
      wrap.querySelector('.season-check input').focus({ preventScroll: true });
      say(kept ? 'Applied.' : 'Applied for now. This browser isn’t keeping settings, so it will be forgotten when you close the page.', !kept);
    });
    button('preview', 'Preview', 'btn', () => {
      const out = seasonal.outlook(draft), shown = out && out.now.id !== 'default' ? out.now.id : '';      // else the next one, else the first
      const id = shown || (out && out.next && out.next.id) || (ready[0] || {}).id;
      seasonal.preview(id);
      if (!seasonal.previewing() || !seasonal.prefs().enabled) { seasonal.preview(null); say('Turn seasonal looks on and apply first, then preview.', true); return; }
      say(`Showing ${title(id)} until you leave the preview. Open Home or a chat to see it there.`);
    });
    button('cancel', 'Cancel', 'btn', () => { seasonal.preview(null); draft = seasonal.prefs(); clean = JSON.stringify(draft); draw('.season-check input'); say('Changes dropped.'); });
    button('restore', 'Restore usual appearance', 'btn', () => {
      seasonal.restoreUsual();
      draft = seasonal.prefs(); clean = JSON.stringify(draft);
      draw('.season-check input');
      say('The usual look is back. Your theme and light or dark stay as they are.');
    });
    body.append(acts);
    touched();
    if (focus) { const f = body.querySelector(focus); if (f) f.focus({ preventScroll: true }); }
  }

  body.append(el('p', 'settings-field-help', 'Loading…'));
  seasonal.ready().then(() => draw());
  // Home's button, another tab or midnight changed things while this is open: follow, unless you're in the middle of something.
  const stop = seasonal.on(() => {
    if (!wrap.isConnected) { stop(); return; }
    if (JSON.stringify(draft) === clean) {
      const now = seasonal.prefs();
      if (JSON.stringify(now) !== clean) { draft = now; clean = JSON.stringify(now); draw(); } else if (sum) touched();
    } else if (sum) touched();
  });
  return wrap;
}
