/* The app shell around every page (default theme): a "Message Lumi" button and your chat
 * channels in the sidebar, a Lumi / Both / Lux switch at its foot, and an art banner behind
 * each main page's header. Everything acts through what the app already has: channels through
 * /api/channels, the switch through the chat's persona API, pages through navigate().
 * Other themes hide all of it (web/style.css). */

const el = (tag, cls, text) => {
  const n = document.createElement(tag);
  if (cls) n.className = cls;
  if (text != null) n.textContent = text;
  return n;
};

const ART = '/web/art/';

// The banner behind each main destination's header: a scene that fits what the page is for.
// Full-bleed on the destinations' own pages (the concept boards); sub-pages stay plain.
const BANNERS = {
  dashboard: 'home-night.webp',
  workspace: 'banner-workspace.webp',
  games:     'banner-studio.webp',
  stage:     'banner-home.webp',
  settings:  'banner-agents.webp',
};

const MODES = [
  { id: 'lumi',   label: 'Lumi', face: 'face-lumi.webp' },
  { id: 'duo',    label: 'Both' },
  { id: 'shadow', label: 'Lux',  face: 'face-lux.webp' },
];

/** Sidebar extras. Returns { refresh({ view, channels, mode }) }. */
export function mountSidebar({ navigate, focusChat, openChannel, setMode }) {
  const nav = document.getElementById('nav');
  const sidebar = nav && nav.closest('.sidebar');
  if (!sidebar) return { refresh() {} };

  const talk = el('button', 'shell-talk');
  talk.type = 'button';
  talk.innerHTML = '<svg viewBox="0 0 24 24" aria-hidden="true"><path d="M12 5v14M5 12h14" fill="none" stroke="currentColor" stroke-width="2.2" stroke-linecap="round"/></svg>';
  talk.append(el('span', '', 'Message Lumi'));
  talk.title = 'Open the chat and start typing';
  talk.addEventListener('click', () => focusChat());
  nav.before(talk);

  const recent = el('section', 'shell-recent');
  recent.setAttribute('aria-label', 'Chat channels');
  recent.append(el('h3', 'shell-h', 'Channels'));
  const list = el('div', 'shell-channels');
  recent.appendChild(list);
  nav.after(recent);

  const who = el('div', 'shell-who');
  who.setAttribute('role', 'group');
  who.setAttribute('aria-label', 'Who is in the chat');
  const btns = {};
  for (const m of MODES) {
    const b = el('button', 'shell-who-btn');
    b.type = 'button';
    b.dataset.mode = m.id;
    if (m.face) { const i = el('img'); i.src = ART + m.face; i.alt = ''; b.appendChild(i); }
    b.append(el('span', '', m.label));
    b.addEventListener('click', () => setMode(m.id));
    btns[m.id] = b;
    who.appendChild(b);
  }
  const foot = sidebar.querySelector('.sidebar-footer');
  if (foot) foot.prepend(who); else sidebar.appendChild(who);

  let lastKey = '';
  return {
    refresh({ view, channels, mode }) {
      for (const [id, b] of Object.entries(btns)) b.setAttribute('aria-pressed', String(id === mode));
      who.dataset.mode = mode || '';
      const chans = (channels && channels.channels) || [];
      const key = JSON.stringify([view === 'chat', chans.map((c) => [c.name, !!c.active])]);
      if (key === lastKey) return;
      lastKey = key;
      recent.hidden = !chans.length;
      list.replaceChildren(...chans.map((c) => {
        const b = el('button', 'shell-channel');
        b.type = 'button';
        const on = !!c.active && view === 'chat';
        b.classList.toggle('is-active', on);
        if (on) b.setAttribute('aria-current', 'true');
        b.append(el('span', 'shell-hash', '#'), el('span', '', c.name));
        b.addEventListener('click', () => openChannel(c.name));
        return b;
      }));
    },
  };
}

/** Give the page header an art banner. Safe to call again: it only adds once per header. */
export function decorateHeader(main, view) {
  const art = BANNERS[view];
  const head = main.querySelector('.page > .page-header, .page-header');
  if (!art || !head || head.dataset.banner === art) return;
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
  { view: 'pipeline', label: 'Pixel Office', art: 'tile-office.webp', blurb: 'See her agents at work.' },
  { view: 'memory', label: 'Memories', art: 'tile-memory.webp', blurb: 'What they remember about you.' },
  { view: 'stream', label: 'Stream', art: 'launch-karaoke.webp', blurb: 'Read your stream chat with them.' },
  { view: 'voice', label: 'Voices', art: 'tile-karaoke.webp', blurb: 'Preview the voices they speak with.' },
];

// Studio: who she is and how she sounds; each card opens its own page.
const STUDIO = [
  { view: 'persona', who: 'lumi', label: 'Lumi', art: 'card-lumi.webp', blurb: 'Your older sister AI companion: her profile, personality and lore.', go: 'Edit profile' },
  { view: 'personas', who: 'lux', label: 'Lux', art: 'card-lux.webp', blurb: 'The little sister who keeps things interesting, and any companions you add.', go: 'Open personas' },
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
  try {
    const s = await api('/api/game/status?game=minecraft');
    const agent = (s && s.agent) || {};
    if (agent.crashed) setState(states.minecraft, 'Game agent crashed', 'bad');
    else if (agent.running) setState(states.minecraft, 'Playing now', 'ok');
    else if (s && s.enabled) setState(states.minecraft, 'Starting', 'busy');
    else setState(states.minecraft, 'Off', '');
  } catch (_) { setState(states.minecraft, 'Status unavailable', 'bad'); }
  try {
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
      if (t.id === 'karaoke' && !canSee('stage')) continue;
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
