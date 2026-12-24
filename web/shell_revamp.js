/* What the default pages add around their content: an art banner behind each main page's header,
 * and the cards on Activities and Studio. The sidebar's chats are in web/chats.js. */

const el = (tag, cls, text) => {
  const n = document.createElement(tag);
  if (cls) n.className = cls;
  if (text != null) n.textContent = text;
  return n;
};

import { appOn } from './optional_apps.js';

const ART = '/web/art/';

// The banner behind each main destination's header: a scene that fits what the page is for.
// Full-bleed on the destinations' own pages (the concept boards); sub-pages stay plain.
// Home shows who is in the chat.
const HOME = { duo: 'hero-duo.webp', lumi: 'banner-home.webp', shadow: 'banner-lux.webp' };
const BANNERS = {
  dashboard: 'home-night.webp',
  workspace: 'banner-workspace.webp',
  games:     'banner-studio.webp',
  stage:     'banner-home.webp',
  settings:  'banner-agents.webp',
};

/** Home's art follows the chat's Lumi / Duo / Lux switch. */
export function setHomeArt(head, mode) {
  const holiday = holidayOn();
  BANNERS.dashboard = holiday ? HOLIDAY : HOME[mode] || 'home-night.webp';
  if (head) { head.dataset.art = holiday ? 'holiday' : HOME[mode] ? mode : 'lumi'; dress(head, BANNERS.dashboard); }
}

/* The holiday art: offered from December through January 6, on until you pick your usual art. */
const HOLIDAY = 'holiday-duo.webp', ART_KEY = 'lumi-home-holiday-art';
const inSeason = (d = new Date()) => d.getMonth() === 11 || (d.getMonth() === 0 && d.getDate() <= 6);
function holidayOn() {
  try { return inSeason() && localStorage.getItem(ART_KEY) !== '0'; } catch (_) { return inSeason(); }
}
/** Home's button that swaps the holiday art and the usual art; hidden out of season. */
export function holidayButton(b, changed) {
  b.hidden = !inSeason();
  const label = () => { b.textContent = holidayOn() ? 'Usual art' : 'Holiday art'; };
  label();
  b.addEventListener('click', () => {
    try { localStorage.setItem(ART_KEY, holidayOn() ? '0' : '1'); } catch (_) { return; }
    label();
    changed();
  });
}

/** Give the page header an art banner. Safe to call again: it only adds once per header. */
export function decorateHeader(main, view) {
  const art = BANNERS[view];
  const head = main.querySelector('.page > .page-header, .page-header');
  if (art && head) dress(head, art);
}
function dress(head, art) {
  if (head.dataset.banner === art) return;
  head.dataset.banner = art;
  head.classList.add('has-banner');
  head.style.setProperty('--banner', `url("${ART}${art}")`);
}

// Activities: the two places you play with her, each opening the real controls. The state
// line is read from the same endpoints those pages use; nothing is assumed connected.
const PLAY = [
  { id: 'minecraft', label: 'Minecraft', art: 'block-world-duo.webp', blurb: 'Explore and build together. Her game agent plays in your own world.', go: 'Launch' },
  { id: 'karaoke', label: 'Karaoke', art: 'karaoke-duo.webp', blurb: 'Songs in her own voice, the lyrics lit as she sings.', go: 'Pick a song' },
];

// More activities: real pages only, shown when you can open them.
const MORE = [
  { view: 'pipeline', label: 'Office', art: 'tile-office.webp', blurb: 'See her agents at work.' },
  { view: 'memory', label: 'Memories', art: 'tile-memory.webp', blurb: 'What they remember about you.' },
  { view: 'stream', label: 'Stream', art: 'launch-karaoke.webp', blurb: 'Read your stream chat with them.' },
  { view: 'voice', label: 'Voices', art: 'tile-karaoke.webp', blurb: 'Preview the voices they speak with.' },
];

// Studio: who she is and how she sounds; each card opens its own page.
const STUDIO = [
  { view: 'persona', who: 'lumi', label: 'Lumi', art: 'card-lumi.webp', blurb: 'Your older sister AI companion: her profile, personality and lore.', go: 'Edit profile' },
  { view: 'lux', who: 'lux', label: 'Lux', art: 'card-lux.webp', blurb: 'The little sister who keeps things interesting: who she is, her past and her voice.', go: 'Edit profile' },
  { view: 'voice', who: 'voice', label: 'Voice library', art: 'hero-duo.webp', blurb: 'Preview and pick the voices they speak with.', go: 'Open voice library' },
];

function card(t, onGo) {
  const c = el('article', 'shell-launch-card');
  c.dataset.launch = t.id || t.view;
  if (t.who) c.dataset.who = t.who;
  const img = el('img');
  img.src = ART + t.art;
  img.alt = '';
  img.loading = 'lazy';
  const body = el('div', 'shell-launch-body');
  const state = el('p', 'shell-launch-state');
  state.setAttribute('aria-live', 'polite');
  state.hidden = true;
  const go = el('button', 'shell-launch-go', t.go);
  go.type = 'button';
  go.addEventListener('click', onGo);
  body.append(el('h3', '', t.label), el('p', '', t.blurb), state, go);
  c.append(img, body);
  return { card: c, state };
}

function setState(node, text, tone) {
  node.textContent = text;
  node.dataset.tone = tone || '';
  node.hidden = !text;
}

async function fillPlayState(states, api) {
  if (!api) return;
  if (states.minecraft) try {
    const s = await api('/api/game/status?game=minecraft');
    const agent = (s && s.agent) || {};
    if (agent.crashed) setState(states.minecraft, 'Game agent crashed', 'bad');
    else if (agent.running) setState(states.minecraft, 'Playing now', 'ok');
    else if (s && s.enabled) setState(states.minecraft, 'Starting', 'busy');
    else setState(states.minecraft, 'Off', '');
  } catch (_) { setState(states.minecraft, 'Status unavailable', 'bad'); }
  if (states.karaoke) try {
    const k = ((await api('/api/stage')) || {}).karaoke || {};
    const n = (k.songs || []).length;
    if (k.playing) setState(states.karaoke, 'Singing now', 'ok');
    else setState(states.karaoke, n ? `${n} song${n === 1 ? '' : 's'} ready` : 'No songs yet', n ? '' : 'busy');
  } catch (_) { setState(states.karaoke, 'Status unavailable', 'bad'); }
}

/** Page-specific additions from the design reference. Safe to call again. */
export function decoratePage(main, view, { navigate, canSee, api }) {
  if (view !== 'games' && view !== 'stage') return;
  const scroll = main.querySelector('.page > .page-scroll');
  if (!scroll || scroll.querySelector(':scope > .shell-launch')) return;
  const row = el('section', 'shell-launch');
  let extra = null;
  if (view === 'games') {
    row.setAttribute('aria-label', 'Activities');
    const states = {};
    for (const t of PLAY) {
      if (!appOn(t.id) || (t.id === 'karaoke' && !canSee('stage'))) continue;
      const { card: c, state } = card(t, () => {
        if (t.id === 'karaoke') {
          try { localStorage.setItem('lumi-stage-part', 'karaoke'); } catch (_) { /* Stage opens on its last tab */ }
          return navigate('stage');
        }
        const target = main.querySelector('#game-card');
        if (target) {
          const still = window.matchMedia('(prefers-reduced-motion: reduce)').matches;
          target.scrollIntoView({ behavior: still ? 'auto' : 'smooth', block: 'start' });
          const sw = target.querySelector('#game-toggle');
          if (sw) sw.focus({ preventScroll: true });
        }
      });
      states[t.id] = state;
      row.appendChild(c);
    }
    fillPlayState(states, api);
    const more = MORE.filter((t) => canSee(t.view));
    if (more.length) {
      const sec = el('section', 'shell-more');
      sec.setAttribute('aria-label', 'More activities');
      sec.append(el('h2', 'shell-more-h', 'More activities'));
      const grid = el('div', 'shell-more-grid');
      for (const t of more) {
        const b = el('button', 'shell-more-card');
        b.type = 'button';
        const img = el('img');
        img.src = ART + t.art; img.alt = ''; img.loading = 'lazy';
        const txt = el('span', 'shell-more-text');
        txt.append(el('b', '', t.label), el('span', '', t.blurb));
        b.append(img, txt, el('span', 'shell-more-go', '→'));
        b.addEventListener('click', () => navigate(t.view));
        grid.appendChild(b);
      }
      sec.appendChild(grid);
      extra = sec;
    }
  } else {
    row.setAttribute('aria-label', 'Characters and voices');
    row.classList.add('is-studio');
    for (const t of STUDIO) {
      if (!canSee(t.view)) continue;
      row.appendChild(card(t, () => navigate(t.view)).card);
    }
  }
  if (row.childElementCount) {
    scroll.prepend(row);
    if (extra) row.after(extra);
  }
}
