/* Settings -> Instant control (host only): how spoken and typed browser commands behave. The server
 * (modules/instant_control.py, /api/settings/instant-control) checks every value; this page only shows
 * them. Everything from the server is written with textContent. */

const TOGGLES = [
  ['instant_actions', 'Run clear commands instantly',
    'Commands like "pause", "go back ten seconds" or "scroll down" go straight to Firefox with no model call.'],
  ['silent_success', 'Stay quiet when a command works',
    'No chat line and no voice on success. A failure is still written and spoken.'],
  ['acknowledge', 'Say "Done." after a command',
    'A short spoken confirmation. Off by default so she never talks over your video.'],
];
const NUMBERS = [
  ['control_window_s', 'Control session (seconds)',
    'After a command works, short follow-ups ("pause", "play") keep working with no wake word for this long.', 1],
  ['command_silence_s', 'Command pause (seconds)',
    'How long she waits after you finish a clear command before running it. Normal speech still waits longer.', 0.05],
];

function el(tag, cls, text) {
  const e = document.createElement(tag);
  if (cls) e.className = cls;
  if (text != null) e.textContent = text;
  return e;
}

export async function renderInstantControlSettings(panel, { api }) {
  const msg = el('div', 'hk-msg');
  msg.setAttribute('role', 'status');
  const show = (t, bad) => { msg.textContent = t; msg.classList.toggle('err', !!bad); };
  const list = el('div', 'hk-list');
  let data = await api('/api/settings/instant-control');

  const send = async (path, body) => {
    try {
      const r = await api(path, { method: 'POST', body, csrf: true });
      data = { ...data, settings: r.settings };
      draw();
      show('Saved.');
    } catch (e) {
      show((e.data && e.data.error) || e.message || 'Not saved.', true);
      draw();
    }
  };

  function draw() {
    list.replaceChildren();
    for (const [key, label, desc] of TOGGLES) {
      const row = el('div', 'hk-row');
      const info = el('div', 'hk-info');
      info.append(el('div', 'hk-label', label), el('div', 'hk-desc', desc));
      const lab = el('label', 'hk-toggle');
      const cb = document.createElement('input');
      cb.type = 'checkbox';
      cb.checked = !!data.settings[key];
      cb.setAttribute('aria-label', label);
      cb.addEventListener('change', () => send('/api/settings/instant-control', { settings: { [key]: cb.checked } }));
      lab.append(cb, document.createTextNode(' On'));
      row.append(info, lab);
      list.appendChild(row);
    }
    for (const [key, label, desc, step] of NUMBERS) {
      const [lo, hi] = data.ranges[key];
      const row = el('div', 'hk-row');
      const info = el('div', 'hk-info');
      info.append(el('div', 'hk-label', label), el('div', 'hk-desc', `${desc} (${lo} to ${hi})`));
      const input = document.createElement('input');
      input.type = 'number';
      input.min = lo; input.max = hi; input.step = step;
      input.value = data.settings[key];
      input.setAttribute('aria-label', label);
      input.addEventListener('change', () => send('/api/settings/instant-control', { settings: { [key]: Number(input.value) } }));
      row.append(info, input);
      list.appendChild(row);
    }
  }
  draw();

  const reset = el('button', 'hk-btn', 'Reset to defaults');
  reset.type = 'button';
  reset.addEventListener('click', () => send('/api/settings/instant-control/reset', {}));
  const bar = el('div', 'hk-acts-bar');
  bar.appendChild(reset);
  panel.replaceChildren(list, bar, msg);
}
