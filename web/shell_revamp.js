/* What the default pages add around their content: an art banner behind each main page's header,
 * and the cards on Activities and Studio. The sidebar's chats are in web/chats.js. */

const el = (tag, cls, text) => {
  const n = document.createElement(tag);
  if (cls) n.className = cls;
  if (text != null) n.textContent = text;
  return n;
};

import { appOn } from './optional_apps.js';
import * as seasonal from './seasonal_manager.js';

const ART = '/web/art/';

// The banner behind each main destination's header: a scene that fits what the page is for.
// Full-bleed on the destinations' own pages (the concept boards); sub-pages stay plain.
// Home shows who is in the chat.
const HOME = { duo: 'hero-duo.webp', lumi: 'hero-lumi.webp', shadow: 'hero-lux.webp' };
const SCENE = { duo: '--home-scene', lumi: '--home-scene-lumi', shadow: '--home-scene-lux' };
const BANNERS = {
  dashboard: 'home-night.webp',
  workspace: 'banner-workspace.webp',
  games:     'banner-activities.webp',
  stage:     'banner-studio.webp',
  settings:  'banner-settings.webp',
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
  head.dataset.art = duo ? 'season-duo' : solo ? 'season-solo' : HOME[mode] ? mode : 'own';
  if (duo) { dress(head, duo, `url("${duo}")`); check(duo); }
  else if (solo) dress(head, solo, 'var(--season-sky)');
  // a theme's own scene of who is here (--home-scene, --home-scene-lumi, --home-scene-lux in its style.css), else the usual one
  else if (HOME[mode]) dress(head, `home-${mode}`, `var(${SCENE[mode]}, url("${ART}${HOME[mode]}"))`);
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

// Activities: what isn't a table game, each opening its real controls. The state line is read from the
// same endpoints those pages use; nothing is assumed connected. The art is the page's banner: a single
// activity has an icon, its state and one button.
const PLAY = [
  { id: 'karaoke', label: 'Karaoke', icon: 'voice', blurb: 'Songs in her own voice, the lyrics lit as she sings.', go: 'Pick a song' },
];

// Studio: who she is and how she sounds; each card opens its own page. Only the sisters have a portrait.
const STUDIO = [
  { view: 'persona', who: 'lumi', label: 'Lumi', art: 'card-lumi.webp', blurb: 'Your older sister AI companion: her profile, personality and lore.', go: 'Edit profile' },
  { view: 'lux', who: 'lux', label: 'Lux', art: 'card-lux.webp', blurb: 'The little sister who keeps things interesting: who she is, her past and her voice.', go: 'Edit profile' },
  { view: 'voice', who: 'voice', label: 'Voices', icon: 'voice', blurb: 'Preview and pick the voices they speak with.', go: 'Open voices' },
];

/* One activity as a row: icon, name, what it is, its state, one button. */
function rowOf(t, onGo, icons) {
  const c = el('li', 'shell-row'), ic = el('span', 'shell-row-icon'), text = el('div', 'shell-row-text');
  c.dataset.launch = t.id || t.view;
  ic.innerHTML = icons[t.icon] || '';
  const state = el('p', 'shell-launch-state');
  state.setAttribute('aria-live', 'polite');
  state.hidden = true;
  const go = el('button', 'btn shell-row-go', t.go);
  go.type = 'button';
  go.setAttribute('aria-label', `${t.go}: ${t.label}`);
  go.addEventListener('click', onGo);
  text.append(el('h3', '', t.label), el('p', '', t.blurb));
  c.append(ic, text, state, go);
  return { card: c, state };
}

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
  if (states.karaoke) try {
    const k = ((await api('/api/stage')) || {}).karaoke || {};
    const n = (k.songs || []).length;
    if (k.playing) setState(states.karaoke, 'Singing now', 'ok');
    else setState(states.karaoke, n ? `${n} song${n === 1 ? '' : 's'} ready` : 'No songs yet', n ? '' : 'busy');
  } catch (_) { setState(states.karaoke, 'Status unavailable', 'bad'); }
}

/** Page-specific additions from the design reference. Safe to call again. */
export function decoratePage(main, view, { navigate, canSee, api, icons = {} }) {
  if (view !== 'games' && view !== 'stage') return;
  const scroll = main.querySelector('.page > .page-scroll');
  if (!scroll || scroll.querySelector(':scope > :is(.shell-launch, .shell-more)')) return;
  if (view === 'stage') {
    const row = el('section', 'shell-launch is-studio');
    row.setAttribute('aria-label', 'Characters and voices');
    for (const t of STUDIO) {
      const open = () => navigate(t.view);
      if (canSee(t.view)) row.appendChild(t.art ? card(t, open).card : rowOf(t, open, icons).card);
    }
    if (row.childElementCount) scroll.prepend(row);
    return;
  }
  const states = {}, list = el('ul', 'shell-rows'), sec = el('section', 'shell-more');
  for (const t of PLAY) {
    if (!appOn(t.id) || !canSee('stage')) continue;
    const { card: c, state } = rowOf(t, () => {
      try { localStorage.setItem('lumi-stage-part', 'karaoke'); } catch (_) { /* Stage opens on its last tab */ }
      navigate('stage');
    }, icons);
    states[t.id] = state;
    list.appendChild(c);
  }
  if (!list.childElementCount) return;
  const name = el('h2', 'shell-more-h', 'Beyond the table');
  name.id = 'shell-more-h';
  sec.setAttribute('aria-labelledby', name.id);
  sec.append(name, list);
  const room = scroll.querySelector(':scope > #game-room');      // the games come first, these after them
  if (room) room.after(sec); else scroll.prepend(sec);
  fillPlayState(states, api);
}
