// Home's hub pieces: a clock that follows this PC, the weather for your saved city, and the month calendar inside Today.
import * as display from './display.js';

const pad = (n) => String(n).padStart(2, '0');
const key = (d) => `${d.getFullYear()}-${pad(d.getMonth() + 1)}-${pad(d.getDate())}`;

export function mountToday({ api, sock, on, navigate, canSee, card, link, button, el, painter, signal }) {
  const time = el('time', 'hn-time'), hm = el('span'), ap = el('span', 'hn-ap'), date = el('span', 'hn-date'), sky = el('div', 'hn-sky');
  const now = el('section', 'home-tile is-now'), head = el('div', 'hn-head'), hello = el('p', 'hn-hello'), face = el('img', 'hn-face'), left = el('div', 'hn-clock'), foot = el('p', 'hn-foot');
  face.src = '/web/art/face-lumi.webp'; face.alt = '';
  head.append(face, hello);
  time.append(hm, ap);
  left.append(time, date);
  // The banner's buttons sit in this card, so art, time and the ways in read as one piece.
  const bar = el('div', 'hn-bar'), ways = document.querySelector('.dashboard-page .dashboard-actions');
  bar.append(foot, ...(ways ? [ways] : []));
  now.append(head, left, sky, bar);
  now.setAttribute('aria-label', 'Time and weather');

  function tick() {
    const d = new Date(), h = d.getHours();
    const parts = new Intl.DateTimeFormat([], display.timeOpts()).formatToParts(d);
    const t = parts.filter((p) => p.type !== 'dayPeriod').map((p) => p.value).join('').trim();
    const half = (parts.find((p) => p.type === 'dayPeriod') || {}).value || '';
    const day = d.toLocaleDateString([], { weekday: 'long', month: 'long', day: 'numeric' });
    const hi = h < 5 ? 'Up late' : h < 12 ? 'Good morning' : h < 17 ? 'Good afternoon' : 'Good evening';
    for (const [node, text] of [[hm, t], [ap, half], [date, day], [hello, hi]]) if (node.textContent !== text) node.textContent = text;
  }

  const paintSky = painter(sky, signal);
  function drawSky(w, why) {
    const deg = (v) => `${Math.round(v)}°`;
    const bits = [];
    if (w) {
      if (w.high != null && w.low != null) bits.push(`H ${deg(w.high)} L ${deg(w.low)}`);
      if (w.precip != null) bits.push(`Rain ${w.precip}%`);
      if (w.feels != null) bits.push(`Feels ${deg(w.feels)}`);
      bits.push((w.place || '').split(', ').slice(0, 2).join(', '));
    }
    foot.textContent = bits.filter(Boolean).join('  ·  ') + (w && w.stale ? '  (old reading)' : '');
    paintSky([w, why], () => {
      if (!w) return [el('p', 'home-calm', why || 'Weather isn’t available.'), link('Set your city', () => navigate('settings'))];
      const words = el('span', 'home-text'), icon = el('span', 'hn-icon', w.icon || '');
      icon.setAttribute('aria-hidden', 'true');
      words.append(el('span', 'hn-temp', `${Math.round(w.temp)}${w.unit}`), el('span', 'hn-words', w.text));
      return [icon, words];
    });
  }
  async function loadSky() {
    try {
      const r = await api('/api/weather');
      drawSky(r.weather, r.error);
    } catch (e) { drawSky(null, e.message); }
  }

  // ── The month ──
  const cal = el('div', 'hn-cal'), nav = el('div', 'hn-nav'), name = el('strong', 'hn-month'), grid = el('div', 'hn-grid'), list = el('div', 'home-list'), note = el('p', 'home-sub');
  let month = new Date(), picked = key(new Date()), events = [], asked = 0;
  month.setDate(1);
  const step = (n) => () => { month.setMonth(month.getMonth() + n); picked = key(month); events = []; draw(); load(); };
  const back = button('‹', 'btn btn-sm', step(-1)), next = button('›', 'btn btn-sm', step(1));
  back.setAttribute('aria-label', 'Previous month');
  next.setAttribute('aria-label', 'Next month');
  nav.append(back, name, next);
  cal.append(nav, grid, list, note);

  const first = () => new Date(month.getFullYear(), month.getMonth(), 1 - new Date(month.getFullYear(), month.getMonth(), 1).getDay());
  // An all-day event's end date is the day after its last one; dates alone are local days, never UTC.
  const on_ = (e, day) => {
    if (e.all_day) return e.start.slice(0, 10) <= day && (day < String(e.end || '').slice(0, 10) || day === e.start.slice(0, 10));
    return key(new Date(e.start)) === day;
  };

  function draw() {
    name.textContent = month.toLocaleDateString([], { month: 'long', year: 'numeric' });
    const cells = [], d = first(), today = key(new Date());
    for (let i = 0; i < 7; i++) cells.push(el('span', 'hn-dow', new Date(2026, 10, 1 + i).toLocaleDateString([], { weekday: 'narrow' })));
    for (let i = 0; i < 42; i++) {
      const day = key(d), count = events.filter((e) => on_(e, day)).length;
      const b = button(String(d.getDate()), 'hn-day', () => { picked = day; draw(); });
      b.classList.toggle('is-out', d.getMonth() !== month.getMonth());
      b.classList.toggle('is-today', day === today);
      b.classList.toggle('has-events', count > 0);
      b.setAttribute('aria-pressed', String(day === picked));
      b.setAttribute('aria-label', `${d.toLocaleDateString([], { weekday: 'long', month: 'long', day: 'numeric' })}${count ? `, ${count} event${count > 1 ? 's' : ''}` : ''}`);
      cells.push(b);
      d.setDate(d.getDate() + 1);
    }
    const held = grid.contains(document.activeElement);
    grid.replaceChildren(...cells);
    if (held) grid.querySelector('[aria-pressed="true"]')?.focus();
    // Today's own events are in the agenda under the month, so only another picked day is listed here.
    list.replaceChildren(...events.filter((e) => picked !== today && on_(e, picked)).map((e) => {
      const row = el('div', 'home-row'), text = el('span', 'home-text');
      text.append(el('span', 'home-say', e.title));
      if (e.location) text.append(el('span', 'home-sub', e.location));
      row.append(el('time', 'home-when', e.all_day ? 'All day' : new Date(e.start).toLocaleTimeString([], display.timeOpts())), text);
      return row;
    }));
  }

  async function load() {
    const mine = ++asked, from = first(), to = first();
    to.setDate(to.getDate() + 42);
    try {
      const r = await api(`/api/workspace/calendar/range?start=${key(from)}&end=${key(to)}`);
      if (mine !== asked) return;
      events = r.events || [];
      note.replaceChildren();
    } catch (e) {
      if (mine !== asked) return;
      events = [];
      if (/isn.t connected/i.test(e.message || '')) note.replaceChildren(link('Connect Google Calendar', () => navigate('integrations')));
      else note.textContent = `Google Calendar: ${e.message}`;
    }
    draw();
  }

  tick();
  return {
    now,
    month: cal,
    tick,
    start() {
      display.load().then(() => { tick(); loadSky(); });
      draw();
      if (canSee('workspace')) load();
      on(sock, 'checklist_changed', () => load());
    },
    refresh() { loadSky(); if (canSee('workspace')) load(); },
  };
}
