/* What the default pages add around their content: an art banner behind each main page's header,
 * and the cards on Activities and Studio. The sidebar's chats are in web/chats.js. */

const el = (tag, cls, text) => {
  const n = document.createElement(tag);
  if (cls) n.className = cls;
  if (text != null) n.textContent = text;
  return n;
};

import { showMinecraft } from './gameroom/page.js';
import { appOn } from './optional_apps.js';
import * as seasonal from './seasonal_manager.js';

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

/** Home's art follows the chat's Lumi / Duo / Lux switch, and the season while one shows (web/seasonal_manager.js):
 *  a banner of who's in the chat when the season has one, else the scene of them both, or one sister before a matching sky.
 *  Your own characters keep the usual art. */
export function setHomeArt(head, mode) {
  BANNERS.dashboard = HOME[mode] || 'home-night.webp';
  if (!head) return;
  const page = seasonal.pageScene('dashboard', mode);
  if (page) {
    figure(head, '');
    head.dataset.art = 'season-page'; head.dataset.scene = '';
    dress(head, page, `url("${page}")`);
    return check(page);
  }
  delete head.dataset.scene;
  const duo = mode === 'duo' ? seasonal.art('homeDuo') : '';
  const solo = mode === 'lumi' ? seasonal.art('lumi') : mode === 'shadow' ? seasonal.art('lux') : '';
  figure(head, solo);
  head.dataset.art = duo ? 'season-duo' : solo ? 'season-solo' : HOME[mode] ? mode : 'lumi';
  if (duo) { dress(head, duo, `url("${duo}")`); check(duo); }
  else if (solo) dress(head, solo, 'var(--season-sky)');
  else dress(head, BANNERS.dashboard);
}
/* Her picture on the season's sky: decoration beside her name, so it says nothing to a screen reader and takes no clicks. */
function figure(head, src) {
  let img = head.querySelector(':scope > .season-figure');
  if (!src) { if (img) img.remove(); return; }
  if (!img) {
    img = el('img', 'season-figure');
    img.alt = ''; img.width = 448; img.height = 443; img.decoding = 'async';
    img.setAttribute('aria-hidden', 'true');
    img.onerror = () => seasonal.broken(img.getAttribute('src'));
    head.prepend(img);
  }
  if (img.getAttribute('src') !== src) img.src = src;
}
/* A CSS background can't say it failed, so the same picture is asked for once as an image. */
const checked = new Set();
function check(src) {
  if (checked.has(src)) return;
  checked.add(src);
  const img = new Image();
  img.onerror = () => seasonal.broken(src);
  img.src = src;
}

/** Home's button that swaps the seasonal art and the usual art for this occurrence; hidden when nothing is on.
 *  `changed` runs whenever the look changes. Returns the way to stop. */
export function holidayButton(b, changed) {
  const label = () => {
    const s = seasonal.shortcut();
    b.hidden = s.hidden;
    b.textContent = s.on ? 'Usual art' : 'Holiday art';
  };
  label();
  b.addEventListener('click', () => { seasonal.toggleUsual(); });
  return seasonal.on(() => { label(); changed(); });
}

/** Give the page header an art banner. Safe to call again: it only adds once per header. */
export function decorateHeader(main, view) {
  const art = BANNERS[view];
  const head = main.querySelector('.page > .page-header, .page-header');
  shown = { main, view };
  if (!head) return;
  const own = view === 'dashboard' ? '' : seasonal.pageScene(view, partOf(main, view));      // a season's banner for this very page
  if (own) {
    check(own);
    head.dataset.scene = '';
    return dress(head, own, `url("${own}")`);
  }
  if (view === 'dashboard' && (head.dataset.art || '').startsWith('season-')) return;       // a season dresses Home itself (setHomeArt)
  delete head.dataset.scene;
  if (!art) undress(head);
  else dress(head, art);
}
const partOf = (main, view) => (view === 'memory' && main.querySelector('#memory-filter')?.value) || '';
// The season may change while a page is open: its header follows. Home follows by itself (setHomeArt).
let shown = null;
seasonal.on(() => { if (shown && shown.main.isConnected) decorateHeader(shown.main, shown.view); });
function dress(head, art, value) {
  if (!value) {                                   // one of the app's own scenes, or this season's version of it
    const own = seasonal.scene(art);
    if (own) check(own);
    value = `url("${own || ART + art}")`;
    art = own || art;
  }
  if (head.dataset.banner === art) return;
  head.dataset.banner = art;
  head.classList.add('has-banner');
  head.style.setProperty('--banner', value);
}

/* A plain page that borrowed a season's banner gets its plain header back. */
function undress(head) {
  if (!head.dataset.banner) return;
  delete head.dataset.banner;
  head.classList.remove('has-banner');
  head.style.removeProperty('--banner');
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
  img.alt = '';
  img.loading = 'lazy';
  seasonal.sceneImage(img, t.art);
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
        showMinecraft();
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
        img.alt = ''; img.loading = 'lazy'; seasonal.sceneImage(img, t.art);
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
    const room = scroll.querySelector(':scope > #game-room');      // the games come first, these after them
    if (room) room.after(row); else scroll.prepend(row);
    if (extra) row.after(extra);
  }
}
