// The chat's "Pick a topic" menu: Lumi and Lux on their own (modules/duo.py, POST /api/stage/duo).
// The "Talk to each other" switch: off ends their talk now and they only answer you, until it's on again.
// Start them on a topic for a while, stop them, and choose how often they speak up by themselves.

const LEVELS = [
  ['off', 'Only when you talk to them'],
  ['low', 'Now and then'],
  ['normal', 'Normal'],
  ['high', 'Often'],
];
const MINUTES = [5, 10, 20, 30, 60, 120];

export function mountDuoMenu({ button, toggle, input, api, note }) {
  const bar = button.parentElement;
  let state = null;
  let endsAt = 0;
  let timer = 0;

  const menu = document.createElement('form');
  menu.className = 'duo-menu';
  menu.id = 'duo-menu';
  menu.hidden = true;
  menu.setAttribute('aria-label', 'Lumi and Lux on their own');
  menu.innerHTML = `
    <label>Topic<input type="text" name="topic" maxlength="200" placeholder="Leave empty and they pick"></label>
    <label>For<select name="minutes">${MINUTES.map((m) => `<option value="${m}">${m < 60 ? `${m} minutes` : `${m / 60} hour${m > 60 ? 's' : ''}`}</option>`).join('')}</select></label>
    <label>They speak up<select name="initiative">${LEVELS.map(([v, t]) => `<option value="${v}">${t}</option>`).join('')}</select></label>
    <button type="submit" class="duo-start">Start talking</button>`;
  bar.append(menu);
  button.setAttribute('aria-haspopup', 'dialog');
  button.setAttribute('aria-controls', 'duo-menu');

  const say = (text) => { if (note) note.textContent = text || ''; };
  const live = () => !!(state && state.session && endsAt > Date.now());
  const close = () => { menu.hidden = true; button.setAttribute('aria-expanded', 'false'); };
  const open = () => {
    menu.topic.value = input.value.trim().startsWith('!') ? '' : input.value.trim();
    menu.hidden = false;
    button.setAttribute('aria-expanded', 'true');
    menu.topic.focus();
  };

  function drawToggle() {
    const on = !state || state.talk !== false;
    toggle.setAttribute('aria-checked', String(on));
    toggle.title = on ? 'On: they talk to each other. Click to stop them.' : 'Off: they only answer you. Click to let them talk.';
    button.classList.toggle('is-off', !on);        // nothing to start while it's off
    if (!on) close();
  }

  function label() {
    if (!button.isConnected) { clearInterval(timer); timer = 0; return; }
    const left = Math.max(0, Math.round((endsAt - Date.now()) / 1000));
    button.textContent = live() ? `Stop them (${Math.floor(left / 60)}:${String(left % 60).padStart(2, '0')})` : 'Pick a topic';
    if (!live() && timer) { clearInterval(timer); timer = 0; }
  }

  function update(duo) {
    if (!duo) return;
    state = duo;
    drawToggle();
    endsAt = duo.session ? Date.now() + duo.left_s * 1000 : 0;
    if (document.activeElement !== menu.initiative) menu.initiative.value = duo.initiative;
    if (menu.hidden) {
      const m = String(duo.minutes);
      if (![...menu.minutes.options].some((o) => o.value === m)) menu.minutes.add(new Option(`${m} minutes`, m));
      menu.minutes.value = m;
    }
    if (live() && !timer) timer = setInterval(label, 1000);
    label();
  }

  async function send(body) {
    try {
      const res = await api('/api/stage/duo', { method: 'POST', body, csrf: true });
      update(res.stage && res.stage.duo);
      say('');
      return true;
    } catch (e) {
      say((e && e.message) || 'That didn’t work. Try again.');
      return false;
    }
  }

  toggle.addEventListener('click', async () => {
    const on = toggle.getAttribute('aria-checked') !== 'true';
    toggle.setAttribute('aria-checked', String(on));      // at once; put back if it didn't work
    toggle.disabled = true;
    if (!await send({ talk: on })) drawToggle();
    toggle.disabled = false;
  });
  button.addEventListener('click', () => {
    if (live()) send({ stop: true });
    else if (menu.hidden) open(); else close();
  });
  menu.initiative.addEventListener('change', () => send({ initiative: menu.initiative.value }));
  menu.addEventListener('submit', async (e) => {
    e.preventDefault();
    const topic = menu.topic.value.trim();
    if (await send({ start: true, topic, minutes: Number(menu.minutes.value) })) {
      if (topic && input.value.trim() === topic) input.value = '';
      close();
    }
  });
  menu.addEventListener('keydown', (e) => { if (e.key === 'Escape') { close(); button.focus(); } });
  document.addEventListener('pointerdown', function away(e) {
    if (!bar.isConnected) { document.removeEventListener('pointerdown', away); return; }
    if (!menu.hidden && !bar.contains(e.target)) close();
  });
  // Changed somewhere else (`!duo off`, another tab): the status tick says so.
  const follow = (talk) => {
    if (!state || typeof talk !== 'boolean' || talk === state.talk || toggle.disabled) return;
    state.talk = talk;
    if (!talk) { endsAt = 0; label(); }
    drawToggle();
  };
  return { update, close, follow };
}
