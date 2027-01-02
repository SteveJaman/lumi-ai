/* Settings -> search. A list of every setting (its name on the page and the everyday words for it), a small matcher, and the
 * results that take the section's place while you type. Picking one opens its section or page, brings the setting into view and
 * marks it. Only names are searched, never what you have set, and nothing is sent or kept. A new setting needs a line in INDEX;
 * tests/test_settings_search.py checks that each name is still on its page. */

/* [name, place, words, options]. place: a Settings section, or 'page' or 'page/tab' elsewhere, or '' for a button that is always
 * on screen. options: find = the text to look for when it isn't the name; at = where to look for it; help = the line below it. */
const own = { at: '.own-switch' }, game = { at: '.gr-switch', press: '.gr-tab' }, app = { at: '.opt-app' };
export const INDEX = [
  ['Profile photo', 'profile', 'picture avatar image'],
  ['Display name', 'profile', 'username nickname'],
  ['What should Lumi call you?', 'profile', 'my name nickname preferred'],
  ['Birthday', 'profile', 'age date born'],
  ['Where you live', 'profile', 'location city home address'],
  ['Work or school', 'profile', 'job student'],
  ['School or workplace', 'profile', 'job company college'],
  ['Interests', 'profile', 'hobbies'],
  ['How Lumi talks to you', 'profile', 'tone style personality'],
  ['Reply length', 'profile', 'short long answers shorter longer'],
  ['Bio', 'profile', 'about me'],
  ['What you’re working toward', 'profile', 'goals'],
  ['Things you like', 'profile', 'likes favourites favorites'],
  ['Things you don’t like', 'profile', 'dislikes'],
  ['Anything else Lumi should know', 'profile', 'notes instructions custom'],
  ['Let Lumi use my profile', 'profile', 'privacy share'],

  ['Change password', 'security', 'login sign in passcode'],
  ['Active sessions', 'security', 'devices signed in logged browsers'],
  ['Sign out other sessions', 'security', 'log out logout revoke devices'],

  ['Theme', 'appearance', 'colours colors look style skin design background clean midnight christmas idol arena neon cyberpunk sakura cafe pixel fog'],
  ['Light or dark', '', 'mode night day bright black white', { at: '#theme-toggle', help: 'The button at the bottom of the menu' }],
  ['Falling snow', 'appearance', 'snowflakes animation christmas winter'],
  ['Seasonal looks', 'appearance', 'holiday christmas halloween winter new year calendar'],
  ['Lumi and Lux in seasonal art', 'appearance', 'holiday pictures characters'],
  ['Pick a look', 'appearance', 'seasonal holiday'],
  ['Show the wake-up screen', 'appearance', 'intro startup loading boot animation chase skip'],
  ['Time format', 'appearance', 'clock 12-hour 24-hour'],
  ['Temperature', 'appearance', 'units celsius fahrenheit weather degrees'],
  ['Weather city', 'appearance', 'location forecast'],
  ['Timezone', 'appearance', 'time zone region clock'],

  ['Cloud Escalation', 'ai', 'claude online hybrid local private privacy'],
  ['Gaming Mode', 'ai', 'game vram performance fps slow memory'],
  ['Ollama endpoint', 'ai', 'server address url host'],
  ['Notice which app you’re in', 'ai', 'context watcher window title privacy'],
  ['Floating Lumi', 'ai', 'desktop pet companion'],
  ['Running now', 'ai', 'main fast model python platform workspace'],

  ['Lumi Island', 'devices', 'overlay desktop widget notch'],
  ['Remote island', 'devices', 'laptop tablet phone tailscale pairing code another device'],

  ['Mic on or off', 'hotkeys', 'microphone key shortcut mute'],
  ['Push to talk', 'hotkeys', 'microphone hold key shortcut'],
  ['Stop and mute', 'hotkeys', 'quiet interrupt key shortcut'],
  ['Swap Lux on or off', 'hotkeys', 'switch key shortcut'],
  ['Circle to ask', 'hotkeys', 'screen lasso key shortcut'],
  ['PC control', 'hotkeys', 'mouse keyboard key shortcut'],
  ['Voice call', 'hotkeys', 'key shortcut'],
  ['Emergency halt', 'hotkeys', 'escape esc stop key shortcut'],
  ['Open the Island', 'hotkeys', 'show hide key shortcut'],
  ['Get her attention', 'hotkeys', 'key shortcut speak'],

  ['Run clear commands instantly', 'instant', 'firefox video pause voice commands fast'],
  ['What you can say', 'instant', 'commands phrases'],
  ['Write it in the chat', 'instant', 'command message confirm'],
  ['Say “Done.” out loud', 'instant', 'confirm speak'],
  ['Listen for follow-ups', 'instant', 'timing seconds'],
  ['Wait before running it', 'instant', 'timing pause delay silence'],

  ['Debug', 'advanced', 'log errors health diagnostics problems events'],
  ['Reset data', 'advanced', 'delete clear erase history memory logs session'],
  ['Version', 'about', 'update release number', { find: 'About' }],

  ['Who’s in the chat', 'personas/cast', 'characters lumi lux duo personas add new'],
  ['Lumi’s profile', 'personas/lumi', 'personality traits lore', { find: 'Lumi' }],
  ['Lux’s profile', 'personas/lux', 'personality backstory', { find: 'Lux' }],
  ['Talk to each other', 'personas/own', 'duo sisters conversation stop talking', own],
  ['Start talking to you', 'personas/own', 'reach out unprompted by herself quiet', own],
  ['Remember their own opinions', 'personas/own', 'memory', own],
  ['Look things up while you’re away', 'personas/own', 'curiosity search web', own],
  ['Look at the window in front', 'personas/own', 'screen privacy glance', own],
  ['Voices', 'personas/voice', 'fish audio speech sound speaker tts'],

  ['Models on this PC', 'models', 'ollama install download pull llm', { find: 'Models' }],
  ['Model routing', 'models', 'which model answers router roles', { find: 'Models', at: '#models-routing-section' }],
  ['Volume of voices, songs and apps', 'chat', 'sound mixer louder quieter audio', { at: '#mixer-open' }],
  ['Memory', 'memory', 'forget remember delete facts diary'],

  ['Accounts', 'integrations', 'google calendar gmail mail add account accounts spotify claude chatgpt codex youtube twitch discord x twitter notifications sign in connect reconnect'],
  ['Apps & services', 'integrations', 'discord vtube studio obs voice browser ollama'],
  ['Optional apps', 'integrations', 'turn off hide pages'],
  ['Steam', 'integrations', 'games hide turn off', app],
  ['YouTube and Twitch', 'integrations', 'videos streams hide turn off', app],
  ['Minecraft', 'integrations', 'game agent hide turn off', app],
  ['Karaoke', 'integrations', 'songs singing hide turn off', app],
  ['Stream chat', 'integrations', 'viewers hide turn off', app],
  ['Holodex', 'integrations', 'vtubers hide turn off', app],
  ['Music making', 'integrations', 'fl studio songs hide turn off', app],
  ['Master Duel helper', 'integrations', 'yugioh yu-gi-oh cards duel replay practice hide turn off', app],
  ['MCP servers', 'integrations', 'tools add server'],

  ['They may play by themselves', 'games', 'game room activities', game],
  ['They may ask you to play', 'games', 'game room invite activities', game],
  ['Speak at the table', 'games', 'game room voice activities', game],
  ['Table talk', 'games', 'game room comments activities', game],
  ['How Lumi and Lux play', 'games', 'game room difficulty hard easy brain activities', game],
].map(([name, place, words, o = {}]) => ({ name, place, words, find: o.find || name, at: o.at || '', press: o.press || '', help: o.help || '' }));

const plain = (s) => s.toLowerCase().normalize('NFD').replace(/[\u0300-\u036f’'“”"]/g, '');
const split = (s) => plain(s).split(/[^\p{L}\p{N}]+/u).filter(Boolean);
const FILLER = new Set('a an the my your to of in is for how do does can i me set change turn switch make where setting settings them they her she it from'.split(' '));

/** One letter missing, added, swapped or wrong. */
function close(a, b) {
  if (Math.abs(a.length - b.length) > 1) return false;
  let i = 0, x = a.length, y = b.length;
  while (i < x && i < y && a[i] === b[i]) i++;
  while (x > i && y > i && a[x - 1] === b[y - 1]) { x--; y--; }
  return x - i <= 1 && y - i <= 1 || x - i === 2 && y - i === 2 && a[i] === b[i + 1] && a[i + 1] === b[i];
}
function hit(word, tokens, loose) {
  let best = 0;
  for (const t of tokens) best = Math.max(best, t === word || t === `${word}s` ? 1 : t.startsWith(word) ? 0.8 : loose && word.length > 3 && (close(word, t) || close(word, t.slice(0, word.length))) ? 0.4 : 0);
  return best;
}

/** The settings that fit what you typed, best first. Every word has to fit; where(entry) names its place, or '' to leave it out.
 * Only when nothing fits as typed are small typos allowed. */
export function search(text, where = (e) => e.place || 'menu', limit = 12) {
  const exact = look(text, where, limit, false);
  return exact.length ? exact : look(text, where, limit, true);
}
function look(text, where, limit, loose) {
  let words = split(text);
  const said = words.filter((w) => !FILLER.has(w));
  if (said.length) words = said;
  if (!words.length) return [];
  const found = [];
  INDEX.forEach((e, i) => {
    const place = where(e);
    if (!place) return;
    const name = split(e.name), more = split(e.words), at = split(place);
    let score = 0;
    for (const w of words) {
      const s = Math.max(4 * hit(w, name, loose), 2.5 * hit(w, more, loose), hit(w, at, loose));
      if (!s) return;
      score += s;
    }
    found.push({ ...e, where: place, score: score / words.length + (plain(e.name).startsWith(plain(text).trim()) ? 1 : 0), i });
  });
  return found.sort((a, b) => b.score - a.score || a.i - b.i).slice(0, limit);
}

const ROW = '.settings-field, .settings-card, .settings-reset-row, .hk-row, .disp-row, .pf-field, .pf-photo, .pf-share, .own-switch, .gr-switch, .opt-app, .season-check, .season-set, .theme-snow, .settings-group, .int-section, .models-section';
const seen = (n) => n.getClientRects().length > 0;

function locate(entry, host) {
  if (entry.at[0] === '#') { const n = document.querySelector(entry.at); return n && n.childNodes.length && seen(n) ? n : null; }
  const text = plain(entry.find);
  for (const h of entry.at ? host.querySelectorAll(entry.at) : [host]) {
    const names = [...h.querySelectorAll('h1, h2, h3, h4, b, strong, label, legend, div, span, button, summary')]
      .filter((n) => [...n.childNodes].some((c) => c.nodeType === 3 && c.data.trim()) && plain(n.textContent).trim().startsWith(text));
    for (const n of names) for (let d = n.closest('details:not([open])'); d; d = d.parentElement.closest('details:not([open])')) d.open = true;
    const n = names.find(seen);
    if (n) return entry.at ? h : n.closest(ROW) || n;
  }
  return null;
}

/** Waits (up to 5 s) for the setting to be drawn under root(), then shows and marks it. The page around it may still be loading and
 * push it away, so it is held in view for a moment, until you scroll or type. True when it was found. */
export async function reveal(entry, root) {
  let on = null, touched = false, left = 50;
  const stop = () => { touched = true; }, ways = ['wheel', 'touchstart', 'keydown', 'pointerdown'];
  ways.forEach((w) => addEventListener(w, stop, { passive: true, capture: true }));
  try {
    while (left-- > 0) {
      const host = root();
      if (!host || (on && touched)) break;
      if (entry.press && !host.querySelector(entry.at)) [...host.querySelectorAll(entry.press)].find((b) => b.textContent === 'Settings')?.click();
      const now = locate(entry, host);
      if (now) {
        if (now !== on) {
          on?.classList.remove('is-found');
          if (!on) left = Math.min(left, 15);
          if (!now.matches('button, input, select, a')) now.tabIndex = -1;
          now.focus({ preventScroll: true });
          now.classList.add('is-found');
          setTimeout(() => now.classList.remove('is-found'), 3000);
          on = now;
        }
        now.scrollIntoView({ block: now.offsetHeight > innerHeight * 0.6 ? 'start' : 'center', behavior: 'auto' });
      }
      await new Promise((r) => setTimeout(r, 100));
    }
  } finally { ways.forEach((w) => removeEventListener(w, stop, { capture: true })); }
  return !!on;
}

/** The box at the top of the Settings menu. where(entry) -> its place in words; open(entry) goes there. */
export function buildSettingsSearch({ where, open }) {
  const box = document.createElement('div'), input = document.createElement('input'), list = document.createElement('div'), told = document.createElement('div');
  box.className = 'settings-search';
  box.setAttribute('role', 'search');
  input.type = 'search';
  input.className = 'settings-search__input';
  input.placeholder = 'Search settings';
  input.autocomplete = 'off';
  input.spellcheck = false;
  Object.entries({ role: 'combobox', 'aria-label': 'Search settings', 'aria-expanded': 'false', 'aria-controls': 'settings-results', 'aria-autocomplete': 'list' }).forEach(([k, v]) => input.setAttribute(k, v));
  told.className = 'sr-only';
  told.setAttribute('role', 'status');
  box.append(input, told);
  list.className = 'settings-results';
  list.id = 'settings-results';
  list.setAttribute('role', 'listbox');
  list.setAttribute('aria-label', 'Settings found');
  list.hidden = true;
  let found = [], at = 0;

  function mark(i) {
    at = i;
    [...list.children].forEach((b, k) => b.setAttribute('aria-selected', String(k === i)));
    if (found.length) { input.setAttribute('aria-activedescendant', `settings-result-${i}`); list.children[i].scrollIntoView({ block: 'nearest' }); }
    else input.removeAttribute('aria-activedescendant');
  }
  function draw() {
    const on = !!input.value.trim(), main = list.parentElement;
    found = on ? search(input.value, where) : [];
    list.hidden = !on;
    main?.classList.toggle('is-searching', on);           // the section stays as it was behind the results, unsaved text too
    input.setAttribute('aria-expanded', String(on));
    list.replaceChildren(...found.map((e, i) => {
      const b = document.createElement('div'), n = document.createElement('span'), w = document.createElement('span');
      b.className = 'settings-result';
      b.id = `settings-result-${i}`;
      b.setAttribute('role', 'option');
      n.className = 'settings-result__name'; n.textContent = e.name;
      w.className = 'settings-result__where'; w.textContent = e.help || e.where;
      b.append(n, w);
      b.addEventListener('mousedown', (ev) => ev.preventDefault());
      b.addEventListener('click', () => pick(e));
      return b;
    }));
    if (on && !found.length) {
      const p = document.createElement('p');
      p.className = 'settings-results__none';
      p.textContent = 'No setting fits that. Try another word, such as “theme”, “mic” or “password”.';
      list.append(p);
    }
    told.textContent = !on ? '' : found.length === 1 ? '1 setting found' : `${found.length} settings found`;
    if (main) main.scrollTop = 0;
    mark(0);
  }
  function clear() { input.value = ''; draw(); }
  function pick(e) { clear(); open(e); }
  input.addEventListener('input', draw);
  input.addEventListener('keydown', (ev) => {
    if (ev.isComposing) return;
    if (ev.key === 'Escape' && input.value) { ev.preventDefault(); ev.stopPropagation(); clear(); }
    else if (ev.key === 'Enter' && found[at]) { ev.preventDefault(); pick(found[at]); }
    else if ((ev.key === 'ArrowDown' || ev.key === 'ArrowUp') && found.length) { ev.preventDefault(); mark((at + (ev.key === 'ArrowDown' ? 1 : -1) + found.length) % found.length); }
  });
  return { box, list, clear };
}
