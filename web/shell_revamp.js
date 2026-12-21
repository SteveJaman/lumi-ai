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
const BANNERS = {
  dashboard: 'banner-home.webp',
  workspace: 'banner-workspace.webp',
  tasks:     'banner-agents.webp',
  pipeline:  'banner-agents.webp',
  memory:    'banner-home.webp',
  stage:     'banner-studio.webp',
  games:     'banner-studio.webp',
  voice:     'banner-studio.webp',
  personas:  'banner-studio.webp',
  settings:  'banner-lux.webp',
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

// Studio's launch row: the places you play with her, each opening the real thing.
const LAUNCH = [
  { label: 'Minecraft', art: 'launch-minecraft.webp', blurb: 'Build and explore with her agent in your world.', go: 'Open games', view: 'games' },
  { label: 'Karaoke', art: 'launch-karaoke.webp', blurb: 'Songs in her own voice, lyrics lit as she sings.', go: 'Pick a song', part: 'karaoke' },
  { label: 'Agent office', art: 'launch-office.webp', blurb: 'Watch her agents at their desks and answer them.', go: 'Enter office', view: 'pipeline' },
];

/** Page-specific additions from the boards. Safe to call again. */
export function decoratePage(main, view, { navigate, canSee }) {
  if (view !== 'stage') return;
  const scroll = main.querySelector('.page > .page-scroll');
  if (!scroll || scroll.querySelector(':scope > .shell-launch')) return;
  const row = el('section', 'shell-launch');
  row.setAttribute('aria-label', 'Play with her');
  for (const t of LAUNCH) {
    if (t.view && !canSee(t.view)) continue;
    const card = el('article', 'shell-launch-card');
    const img = el('img');
    img.src = ART + t.art;
    img.alt = '';
    img.loading = 'lazy';
    const body = el('div', 'shell-launch-body');
    const go = el('button', 'shell-launch-go', t.go);
    go.type = 'button';
    go.addEventListener('click', () => {
      if (t.view) return navigate(t.view);
      const tab = main.querySelector(`.stg-tab[data-part="${t.part}"]`);
      if (tab) { tab.click(); tab.scrollIntoView({ behavior: 'smooth', block: 'start' }); }
    });
    body.append(el('h3', '', t.label), el('p', '', t.blurb), go);
    card.append(img, body);
    row.appendChild(card);
  }
  scroll.prepend(row);
}
