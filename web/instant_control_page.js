/* Settings -> Instant control (host only): which spoken and typed browser commands skip the model, and
 * how they behave. The server (modules/instant_control.py, /api/settings/instant-control) checks every
 * value; each change is saved at once. Everything from the server is written with textContent. */

// Every phrase here is one modules/firefox_control.py really reads (tests/test_instant_control.py).
export const PHRASES = [
  ['Video', ['pause', 'play', 'go back ten seconds', 'skip forward 30 seconds', 'go to 7:08',
    'go to the beginning', 'set speed to 1.5']],
  ['Sound and picture', ['mute', 'unmute', 'set volume to 40', 'captions on', 'full screen', 'exit full screen']],
  ['Page', ['scroll down', 'scroll up', 'refresh the page']],
];
const WINDOW_STOPS = [10, 20, 30, 60, 90, 120, 180, 300, 600, 900, 1800, 3600];

function el(tag, cls, text) {
  const e = document.createElement(tag);
  if (cls) e.className = cls;
  if (text != null) e.textContent = text;
  return e;
}

function duration(s) {
  const unit = (n, w) => `${n} ${w}${n === 1 ? '' : 's'}`;
  if (s < 60) return unit(s, 'second');
  if (s % 3600 === 0) return unit(s / 3600, 'hour');
  if (s % 60 === 0) return unit(s / 60, 'minute');
  return `${Math.floor(s / 60)} min ${s % 60} s`;
}

export async function renderInstantControlSettings(panel, { api, group }) {
  let data = await api('/api/settings/instant-control');
  const status = el('span', 'ic-status');
  status.setAttribute('role', 'status');
  const show = (t, bad) => { status.textContent = t; status.classList.toggle('is-bad', !!bad); };
  const syncs = [];                                 // each control re-reads data.settings here
  const sync = () => {
    for (const f of syncs) f(data.settings);
    body.classList.toggle('is-off', !data.settings.instant_actions);
    for (const i of body.querySelectorAll('input')) i.disabled = !data.settings.instant_actions;
    reset.hidden = Object.entries(data.defaults).every(([k, v]) => data.settings[k] === v);
  };

  async function send(path, bodyJson, sent) {
    try {
      const r = await api(path, { method: 'POST', body: bodyJson, csrf: true });
      data = { ...data, settings: r.settings };
      const stuck = Object.entries(sent || {}).some(([k, v]) => r.settings[k] !== v);
      if (stuck) show('Saved, but a value in Lumi’s .env file is used instead.', true);
      else show(sent ? 'Saved' : 'Back to the defaults');
    } catch (e) {
      show((e.data && e.data.error) || e.message || 'Not saved.', true);
    }
    sync();
  }
  const set = (patch) => send('/api/settings/instant-control', { settings: patch }, patch);

  let nextId = 0;
  function text(label, help) {
    const box = el('div');
    const id = `ic-${++nextId}`;
    const l = el('div', 'settings-label', label);
    l.id = id;
    const h = el('div', 'settings-field-help', help);
    h.id = `${id}-help`;
    box.append(l, h);
    return [box, (input) => { input.setAttribute('aria-labelledby', id); input.setAttribute('aria-describedby', h.id); }];
  }

  // `flip`: the switch shows the opposite of what is stored (silent_success is "don't write it").
  function toggle(key, label, help, flip) {
    const row = el('div', 'settings-field settings-toggle');
    const [box, name] = text(label, help);
    const sw = el('label', 'switch');
    const cb = el('input');
    cb.type = 'checkbox';
    name(cb);
    cb.addEventListener('change', () => set({ [key]: cb.checked !== !!flip }));
    syncs.push((s) => { cb.checked = !!s[key] !== !!flip; });
    sw.append(cb, el('span', 'switch-slider'));
    row.append(box, sw);
    return row;
  }

  function slider(key, label, help, { min, max, step, toValue, toPos, say, ends }) {
    const row = el('div', 'settings-field ic-slider');
    const head = el('div', 'ic-slider__head');
    const [box, name] = text(label, help);
    const out = el('output', 'ic-value');
    head.append(box, out);
    const input = el('input');
    input.type = 'range';
    input.min = min; input.max = max; input.step = step;
    name(input);
    const paint = (v) => {
      out.textContent = say(v);
      input.setAttribute('aria-valuetext', say(v));
      input.style.setProperty('--fill', `${((input.value - min) / (max - min)) * 100}%`);
    };
    input.addEventListener('input', () => paint(toValue(Number(input.value))));
    input.addEventListener('change', () => set({ [key]: toValue(Number(input.value)) }));
    syncs.push((s) => { input.value = toPos(s[key]); paint(s[key]); });
    const legend = el('div', 'ic-ends');
    legend.setAttribute('aria-hidden', 'true');
    legend.append(el('span', '', ends[0]), el('span', '', ends[1]));
    row.append(head, input, legend);
    return row;
  }

  // Even stops from ten seconds to an hour, plus whatever value is saved now.
  const [lo, hi] = data.ranges.control_window_s;
  const stops = [...new Set([...WINDOW_STOPS.filter((s) => s >= lo && s <= hi), data.settings.control_window_s])]
    .sort((a, b) => a - b);
  const nearest = (v) => stops.reduce((best, s, i) => (Math.abs(s - v) < Math.abs(stops[best] - v) ? i : best), 0);
  const [plo, phi] = data.ranges.command_silence_s;

  const say = el('div', 'ic-phrases');
  for (const [title, list] of PHRASES) {
    const line = el('div', 'ic-phrases__row');
    const ul = el('ul', 'ic-phrases__list');
    for (const p of list) ul.append(el('li', '', `“${p}”`));
    line.append(el('div', 'ic-phrases__title', title), ul);
    say.append(line);
  }
  say.append(el('p', 'settings-field-help ic-phrases__note',
    'Short ones like “pause” count while Firefox is in front, or just after another command. '
    + '“Pause the video” works any time. Buying, signing in and sending forms always ask you on screen.'));

  const body = el('div', 'ic-body');
  body.append(
    group('What you can say', null, [say]),
    group('When a command works', 'If one fails, she always tells you why.', [
      toggle('silent_success', 'Write it in the chat', 'Adds a line such as “Paused at 0:05 of 1:00.”', true),
      toggle('acknowledge', 'Say “Done.” out loud', 'Off by default, so she doesn’t talk over your video.'),
    ]),
    group('Timing', null, [
      slider('control_window_s', 'Listen for follow-ups',
        'After a command works, you can keep going (“pause”, “play”) without saying her name.',
        { min: 0, max: stops.length - 1, step: 1, toValue: (i) => stops[i], toPos: nearest, say: duration,
          ends: [duration(stops[0]), duration(stops[stops.length - 1])] }),
      slider('command_silence_s', 'Wait before running it',
        'How long a pause means you’ve finished the command. Ordinary talking still gets longer.',
        { min: plo, max: phi, step: 0.05, toValue: (v) => Math.round(v * 100) / 100, toPos: (v) => v,
          say: (v) => `${v} s`, ends: ['Faster', 'More time to finish'] }),
    ]));

  const reset = el('button', 'btn', 'Reset to defaults');
  reset.type = 'button';
  reset.addEventListener('click', () => send('/api/settings/instant-control/reset', {}));
  const foot = el('div', 'hk-foot');
  foot.append(status, reset);

  const main = group(null, null, [toggle('instant_actions', 'Run clear commands instantly',
    'Commands like “pause” or “scroll down” go straight to Firefox. Nothing waits for the AI model.')]);
  main.classList.add('ic-main');
  sync();
  panel.replaceChildren(main, body, foot);
}
