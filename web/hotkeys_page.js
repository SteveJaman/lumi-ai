/* Settings -> Hotkeys (host only): shows each shortcut, lets you record a new one, validates it on the
 * server (modules/hotkey_config.py, /api/settings/hotkeys), and applies it live. Everything from the
 * server is written with textContent. */

const KEY_NAMES = {
  Space: '<space>', Backslash: '\\', F1: '<f1>', F2: '<f2>', F3: '<f3>', F4: '<f4>', F5: '<f5>', F6: '<f6>',
  F7: '<f7>', F8: '<f8>', F9: '<f9>', F10: '<f10>', F11: '<f11>', F12: '<f12>',
};

// Turn a keydown into the pynput-style string the server expects, or null while only modifiers are down.
export function comboFromEvent(ev) {
  if (['ControlLeft', 'ControlRight', 'AltLeft', 'AltRight', 'ShiftLeft', 'ShiftRight',
       'MetaLeft', 'MetaRight'].includes(ev.code)) return null;
  let key = KEY_NAMES[ev.code];
  if (!key && /^Key[A-Z]$/.test(ev.code)) key = ev.code.slice(3).toLowerCase();
  if (!key && /^Digit[0-9]$/.test(ev.code)) key = ev.code.slice(5);
  if (!key) return null;
  const mods = [];
  if (ev.ctrlKey) mods.push('<ctrl>');
  if (ev.altKey) mods.push('<alt>');
  if (ev.shiftKey) mods.push('<shift>');
  return [...mods, key].join('+');
}

function pretty(combo) {
  if (!combo) return '';
  if (combo === '\\') return '\\';
  return combo.split('+').map((p) => {
    const t = p.replace(/[<>]/g, '');
    if (t === 'alt_l') return 'Left Alt';
    if (t === 'alt_r') return 'Right Alt';
    if (t === 'space') return 'Space';
    if (t === 'esc') return 'Esc';
    return t.length === 1 ? t.toUpperCase() : t.charAt(0).toUpperCase() + t.slice(1);
  }).join(' + ');
}

function row(h, onRecord, onReset, onToggle) {
  const el = document.createElement('div');
  el.className = 'hk-row';
  el.dataset.action = h.action;

  const info = document.createElement('div');
  info.className = 'hk-info';
  const label = document.createElement('div');
  label.className = 'hk-label';
  label.textContent = h.label;
  const desc = document.createElement('div');
  desc.className = 'hk-desc';
  desc.textContent = h.desc;
  info.append(label, desc);

  const combo = document.createElement('div');
  combo.className = 'hk-combo';
  combo.textContent = pretty(h.binding);
  const badge = document.createElement('span');
  badge.className = 'hk-badge';
  badge.textContent = h.readonly ? 'read only' : h.locked ? 'locked' : h.live ? 'live' : 'restart';
  combo.appendChild(badge);

  const acts = document.createElement('div');
  acts.className = 'hk-acts';
  if (h.toggle) {
    const lab = document.createElement('label');
    lab.className = 'hk-toggle';
    const cb = document.createElement('input');
    cb.type = 'checkbox';
    cb.checked = !!h.enabled;
    cb.addEventListener('change', () => onToggle(h.action, cb.checked));
    lab.append(cb, document.createTextNode(' On'));
    acts.appendChild(lab);
  }
  if (!h.readonly && !h.locked) {
    const rec = document.createElement('button');
    rec.type = 'button';
    rec.className = 'hk-btn';
    rec.textContent = 'Record';
    rec.addEventListener('click', () => onRecord(h.action, rec));
    const rst = document.createElement('button');
    rst.type = 'button';
    rst.className = 'hk-btn';
    rst.textContent = 'Reset';
    rst.addEventListener('click', () => onReset(h.action));
    acts.append(rec, rst);
  }

  el.append(info, combo, acts);
  return el;
}

export async function renderHotkeysSettings(panel, { api, csrf }) {
  const msg = document.createElement('div');
  msg.className = 'hk-msg';
  msg.setAttribute('role', 'status');
  let rows = [];
  let pending = {};   // action -> combo chosen but not saved yet
  let enabledNow = {};

  const show = (text, bad) => { msg.textContent = text; msg.classList.toggle('err', !!bad); };

  const list = document.createElement('div');
  list.className = 'hk-list';

  const draw = () => {
    list.replaceChildren();
    for (const h of rows) {
      const shown = { ...h, binding: pending[h.action] ?? h.binding,
                      enabled: enabledNow[h.action] ?? h.enabled };
      list.appendChild(row(shown, startRecord, resetOne, toggle));
    }
  };

  const load = async () => {
    const data = await api('/api/settings/hotkeys');
    rows = data.hotkeys;
    pending = {};
    enabledNow = {};
    draw();
  };

  let recording = null;
  const onKey = (ev) => {
    if (!recording) return;
    ev.preventDefault();
    ev.stopPropagation();
    if (ev.code === 'Escape') {
      stopRecord('Cancelled.');
      return;
    }
    const combo = comboFromEvent(ev);
    if (!combo) return;
    pending[recording.action] = combo;
    const action = recording.action;
    stopRecord(null);
    show(`Recorded ${pretty(combo)}. Save & Apply to use it.`);
    draw();
    void action;
  };
  function stopRecord(text) {
    if (recording) recording.btn.textContent = 'Record';
    recording = null;
    document.removeEventListener('keydown', onKey, true);
    if (text) show(text);
  }
  function startRecord(action, btn) {
    stopRecord(null);
    recording = { action, btn };
    btn.textContent = 'Press keys… (Esc cancels)';
    show('Press the new shortcut. Esc cancels.');
    document.addEventListener('keydown', onKey, true);
  }
  function resetOne(action) {
    delete pending[action];
    void postReset(action);
  }
  function toggle(action, on) {
    enabledNow[action] = on;
    show('Save & Apply to turn it ' + (on ? 'on' : 'off') + '.');
  }

  async function postReset(action) {
    try {
      const data = await api('/api/settings/hotkeys/reset', {
        method: 'POST', body: action ? { action } : {}, csrf: true,
      });
      rows = data.hotkeys;
      pending = {};
      enabledNow = {};
      draw();
      show('Reset to the default. ' + describeApplied(data.applied));
    } catch (e) {
      show(e.message || 'Reset failed.', true);
    }
  }

  async function save() {
    const bindings = { ...pending };
    try {
      const data = await api('/api/settings/hotkeys', {
        method: 'POST', body: { bindings, enabled: enabledNow }, csrf: true,
      });
      rows = data.hotkeys;
      pending = {};
      enabledNow = {};
      draw();
      const warn = (data.problems || []).map((p) => p.message).join(' ');
      show(('Saved. ' + describeApplied(data.applied) + (warn ? ' ' + warn : '')).trim());
    } catch (e) {
      const probs = ((e.data && e.data.problems) || []).map((p) => p.message).join(' ');
      show(probs || e.message || 'Not saved.', true);
    }
  }

  const actions = document.createElement('div');
  actions.className = 'hk-acts-bar';
  const saveBtn = document.createElement('button');
  saveBtn.type = 'button';
  saveBtn.className = 'hk-btn primary';
  saveBtn.textContent = 'Save & Apply';
  saveBtn.addEventListener('click', save);
  const resetAll = document.createElement('button');
  resetAll.type = 'button';
  resetAll.className = 'hk-btn';
  resetAll.textContent = 'Reset All to Defaults';
  resetAll.addEventListener('click', () => {
    if (!window.confirm('Reset every hotkey to its default?')) return;
    postReset(null);
  });
  actions.append(saveBtn, resetAll);

  const note = document.createElement('p');
  note.className = 'hk-note';
  note.textContent = 'The Left + Right Alt call key, the emergency halt (Esc twice) and the Island shortcut '
    + 'are fixed here. The Island shortcut is set in the Island app.';

  panel.replaceChildren(note, list, actions, msg);
  try {
    await load();
  } catch (e) {
    show(e.message || 'Could not load hotkeys.', true);
  }
  return () => stopRecord(null);
}

function describeApplied(applied) {
  if (!applied) return '';
  return Object.entries(applied).map(([k, v]) => `${k.replace('_', ' ')}: ${v}`).join('; ') + '.';
}
