/* Settings -> Hotkeys (host only). A small keyboard shows which keys Lumi uses; each shortcut's keys are
 * a button: click it, press the new keys, and they are checked on the server (modules/hotkey_config.py,
 * /api/settings/hotkeys), saved and live at once. Clashes and refusals show under the row they belong
 * to. Everything from the server is written with textContent. */

const KEY_NAMES = {
  Space: '<space>', Backslash: '\\', F1: '<f1>', F2: '<f2>', F3: '<f3>', F4: '<f4>', F5: '<f5>', F6: '<f6>',
  F7: '<f7>', F8: '<f8>', F9: '<f9>', F10: '<f10>', F11: '<f11>', F12: '<f12>',
};
const MOD_CODES = ['ControlLeft', 'ControlRight', 'AltLeft', 'AltRight', 'ShiftLeft', 'ShiftRight',
  'MetaLeft', 'MetaRight'];

// Where each shortcut is listed. Anything the server adds later lands in the last group.
const GROUPS = [
  ['Talking to her', ['mic_toggle', 'push_to_talk', 'mute_and_stop']],
  ['Chat and screen', ['swap_persona', 'screen_lasso', 'pc_control']],
  ['Fixed shortcuts', []],
];
// The listener that answers for each shortcut in the server's `applied` reply.
const LISTENER = { screen_lasso: 'circle_to_ask', pc_control: 'pc_control', mic_toggle: 'mic_toggle' };

// Turn a keydown into the pynput-style string the server expects, or null while only modifiers are down.
export function comboFromEvent(ev) {
  if (MOD_CODES.includes(ev.code)) return null;
  let key = KEY_NAMES[ev.code];
  if (!key && /^Key[A-Z]$/.test(ev.code)) key = ev.code.slice(3).toLowerCase();
  if (!key && /^Digit[0-9]$/.test(ev.code)) key = ev.code.slice(5);
  if (!key) return null;
  return [...modsFromEvent(ev), key].join('+');
}

function modsFromEvent(ev) {
  const mods = [];
  if (ev.ctrlKey) mods.push('<ctrl>');
  if (ev.altKey) mods.push('<alt>');
  if (ev.shiftKey) mods.push('<shift>');
  return mods;
}

const tokens = (combo) => (combo ? combo.split('+').map((p) => p.replace(/[<>]/g, '')) : []);

function keyName(t) {
  const names = { alt_l: 'Left Alt', alt_r: 'Right Alt', esc: 'Esc' };
  return names[t] || (t.length === 1 ? t.toUpperCase() : t.charAt(0).toUpperCase() + t.slice(1));
}

const pretty = (combo) => tokens(combo).map(keyName).join(' + ');

function el(tag, cls, text) {
  const e = document.createElement(tag);
  if (cls) e.className = cls;
  if (text != null) e.textContent = text;
  return e;
}

function caps(combo) {
  const box = el('span', 'hk-caps');
  for (const t of tokens(combo)) box.append(el('kbd', 'hk-cap', keyName(t)));
  return box;
}

/* ── The keyboard: [token, label, width in quarter keys]. Fifteen keys (60 quarters) a row. ── */
const letters = (s) => [...s].map((c) => [c, c.toUpperCase(), 4]);
const BOARD = [
  [['esc', 'Esc', 6], ...Array.from({ length: 12 }, (_, i) => [`f${i + 1}`, `F${i + 1}`, 4]), ['', '', 6]],
  [['', '`', 4], ...letters('1234567890'), ['', '-', 4], ['', '=', 4], ['', '', 8]],
  [['', 'Tab', 6], ...letters('qwertyuiop'), ['', '[', 4], ['', ']', 4], ['\\', '\\', 6]],
  [['', 'Caps', 7], ...letters('asdfghjkl'), ['', ';', 4], ['', "'", 4], ['', 'Enter', 9]],
  [['shift', 'Shift', 9], ...letters('zxcvbnm'), ['', ',', 4], ['', '.', 4], ['', '/', 4], ['', 'Shift', 11]],
  [['ctrl', 'Ctrl', 6], ['', '', 5], ['alt', 'Alt', 5], ['space', 'Space', 25], ['alt_r', 'Alt', 5],
    ['', '', 5], ['', '', 4], ['', 'Ctrl', 5]],
];

function buildBoard() {
  const wrap = el('div', 'hk-board');
  wrap.setAttribute('aria-hidden', 'true');       // the rows below say the same in words
  const byToken = new Map();
  for (const line of BOARD) {
    const row = el('div', 'hk-board__row');
    for (const [token, label, w] of line) {
      const k = el('span', 'hk-key', label);
      k.style.gridColumn = `span ${w}`;
      if (token) byToken.set(token, k);
      row.append(k);
    }
    wrap.append(row);
  }
  const find = (t) => byToken.get(t === 'alt_l' ? 'alt' : t);
  const mark = (cls, list) => {
    for (const k of byToken.values()) k.classList.remove(cls);
    for (const t of list) find(t)?.classList.add(cls);
  };
  return { el: wrap, used: (list) => mark('is-used', list), light: (list) => mark('is-lit', list) };
}

export async function renderHotkeysSettings(panel, { api, group }) {
  let rows = [];
  const notes = {};              // action -> {text, bad, undo}
  let recording = null;          // {action, held}
  let busy = false;

  const board = buildBoard();
  const caption = el('p', 'hk-caption');
  const stage = el('div', 'hk-stage');
  stage.append(board.el, caption);
  const lists = el('div', 'hk-lists');
  const live = el('div', 'hk-live');
  live.setAttribute('role', 'status');

  const find = (action) => rows.find((h) => h.action === action);
  const owner = (combo, not) => rows.find((h) => h.action !== not && h.binding === combo);
  const say = (action, text, bad, undo) => {
    for (const k of Object.keys(notes)) delete notes[k];
    notes[action] = { text, bad: !!bad, undo };
    const h = find(action);
    live.textContent = (h ? h.label + ': ' : '') + text;
  };

  function idle() {
    board.light([]);
    caption.textContent = 'The marked keys are Lumi’s. Click a shortcut’s keys to change them.';
  }
  function preview(h) {
    if (recording) return;
    board.light(tokens(h.binding));
    caption.textContent = `${h.label}: ${pretty(h.binding)}`;
  }

  function rowFor(h) {
    const row = el('div', 'hk-row');
    row.dataset.action = h.action;
    const off = h.toggle && !h.enabled;
    const rec = recording && recording.action === h.action;
    row.classList.toggle('is-recording', !!rec);
    row.classList.toggle('is-off', !!off);

    const info = el('div', 'hk-info');
    info.append(el('div', 'settings-label', h.label), el('div', 'settings-field-help', h.desc));

    const acts = el('div', 'hk-acts');
    if (h.toggle) {
      const sw = el('label', 'switch');
      const cb = el('input');
      cb.type = 'checkbox';
      cb.checked = !!h.enabled;
      cb.setAttribute('aria-label', `Use ${h.label}`);
      cb.addEventListener('change', () => save(h.action, {}, { [h.action]: cb.checked }));
      sw.append(cb, el('span', 'switch-slider'));
      acts.append(sw);
    }
    if (h.readonly) {
      acts.append(caps(h.binding));
    } else {
      if (h.binding !== h.default && !rec) {
        const rst = el('button', 'hk-link', 'Reset');
        rst.type = 'button';
        rst.setAttribute('aria-label', `Reset ${h.label} to ${pretty(h.default)}`);
        rst.addEventListener('click', () => resetOne(h));
        acts.append(rst);
      }
      const btn = el('button', 'hk-keys');
      btn.type = 'button';
      if (rec) {
        btn.setAttribute('aria-label', `Press the new keys for ${h.label}. Escape cancels.`);
        btn.append(recording.held.length ? caps(recording.held.join('+')) : el('span', 'hk-wait', 'Press keys'));
        btn.addEventListener('click', () => stop());
      } else {
        btn.setAttribute('aria-label', `Change ${h.label}, now ${pretty(h.binding)}`);
        btn.title = 'Click to change';
        btn.append(caps(h.binding));
        btn.addEventListener('click', () => start(h.action));
      }
      acts.append(btn);
    }
    row.append(info, acts);

    const note = notes[h.action];
    if (note) {
      const n = el('p', 'hk-note' + (note.bad ? ' is-bad' : ''), note.text);
      if (note.undo) {
        const u = el('button', 'hk-link', 'Undo');
        u.type = 'button';
        u.addEventListener('click', note.undo);
        n.append(' ', u);
      }
      row.append(n);
    }
    row.addEventListener('mouseenter', () => preview(h));
    row.addEventListener('mouseleave', () => { if (!recording) idle(); });
    row.addEventListener('focusin', () => preview(h));
    return row;
  }

  function draw(focus) {
    const placed = new Set(GROUPS.flatMap(([, a]) => a));
    const out = GROUPS.map(([title, actions], i) => {
      const mine = i < GROUPS.length - 1
        ? actions.map(find).filter(Boolean)
        : rows.filter((h) => !placed.has(h.action));
      return mine.length ? group(title, null, mine.map(rowFor)) : null;
    }).filter(Boolean);
    if (rows.some((h) => !h.readonly && h.binding !== h.default)) {
      const bar = el('div', 'hk-foot');
      const all = el('button', 'btn', 'Reset all shortcuts');
      all.type = 'button';
      all.addEventListener('click', resetAll);
      bar.append(all);
      out.push(bar);
    }
    lists.replaceChildren(...out);
    board.used(rows.filter((h) => !h.toggle || h.enabled).flatMap((h) => tokens(h.binding)));
    if (focus) lists.querySelector(`[data-action="${focus}"] .hk-keys`)?.focus({ preventScroll: true });
  }

  /* ── Changing one ── */
  function onKey(ev) {
    if (!recording) return;
    if (!panel.isConnected || !lists.isConnected) return stop();      // the page was left mid-recording
    ev.preventDefault();
    ev.stopPropagation();
    if (ev.type === 'keyup' || MOD_CODES.includes(ev.code)) {
      const held = modsFromEvent(ev);
      if (held.join() !== recording.held.join()) { recording.held = held; board.light(tokens(held.join('+'))); draw(recording.action); }
      return;
    }
    if (ev.repeat) return;
    const { action } = recording;
    if (ev.code === 'Escape') return stop();
    const combo = comboFromEvent(ev);
    const h = find(action);
    let bad = '';
    if (!combo) bad = 'That key can’t be used. Try a letter, a number, Space or F1 to F12.';
    else if (!/<(ctrl|alt)>/.test(combo) && !(h.bare_ok && combo === '\\')) {
      bad = 'Add Ctrl or Alt, so ordinary typing doesn’t set it off.';
    } else {
      const other = owner(combo, action);
      if (other) bad = `${pretty(combo)} is already ${other.label}. Press different keys.`;
    }
    if (bad) {                                      // keep listening: the next try can be right
      say(action, bad, true);
      return draw(action);
    }
    stop(true);
    if (combo === h.binding) return draw(action);
    void save(action, { [action]: combo }, {}, h.binding);
  }
  function onAway(ev) {
    if (recording && !ev.target.closest?.('.hk-row.is-recording')) stop();
  }
  function start(action) {
    if (busy) return;
    recording = { action, held: [] };
    for (const k of Object.keys(notes)) delete notes[k];
    board.light([]);
    caption.textContent = `Press the new keys for ${find(action).label}. Esc cancels.`;
    live.textContent = caption.textContent;
    for (const t of ['keydown', 'keyup']) document.addEventListener(t, onKey, true);
    document.addEventListener('pointerdown', onAway, true);
    draw(action);
  }
  function stop(quiet) {
    const was = recording;
    recording = null;
    for (const t of ['keydown', 'keyup']) document.removeEventListener(t, onKey, true);
    document.removeEventListener('pointerdown', onAway, true);
    if (was && !quiet && lists.isConnected) {
      if (notes[was.action]?.bad) delete notes[was.action];
      idle();
      draw(was.action);
    }
  }

  function result(action, applied, done) {
    const state = String((applied || {})[LISTENER[action] || 'ctrl_alt'] || '');
    if (/not applied/.test(state)) return [`Saved, but it isn’t working yet: ${state.replace(/^not applied\s*/, '')}`, true];
    if (/start/.test(state)) return [`${done} It works from Lumi’s next start.`, false];
    return [done, false];
  }

  async function save(action, bindings, enabled, before) {
    if (busy) return;
    busy = true;
    try {
      const data = await api('/api/settings/hotkeys', { method: 'POST', body: { bindings, enabled }, csrf: true });
      rows = data.hotkeys;
      const h = find(action);
      const done = action in enabled ? (h.enabled ? 'On.' : 'Off.') : `Now ${pretty(h.binding)}.`;
      const [text, bad] = result(action, data.applied, done);
      say(action, text, bad, before ? () => save(action, { [action]: before }, {}) : null);
    } catch (e) {
      const probs = ((e.data && e.data.problems) || []).map((p) => p.message).join(' ');
      say(action, probs || e.message || 'Not saved.', true);
    } finally {
      busy = false;
    }
    idle();
    draw(action);
  }

  async function reset(action) {
    if (busy) return;
    busy = true;
    try {
      const data = await api('/api/settings/hotkeys/reset', { method: 'POST', body: action ? { action } : {}, csrf: true });
      rows = data.hotkeys;
      if (action) say(action, ...result(action, data.applied, `Back to ${pretty(find(action).binding)}.`));
      else {
        for (const k of Object.keys(notes)) delete notes[k];
        live.textContent = 'Every shortcut is back to its default.';
      }
    } catch (e) {
      say(action || rows[0].action, e.message || 'Not reset.', true);
    } finally {
      busy = false;
    }
    idle();
    draw(action);
  }
  function resetOne(h) {
    const other = owner(h.default, h.action);
    if (other) {
      say(h.action, `${pretty(h.default)} is ${other.label} now. Change that one first.`, true);
      return draw(h.action);
    }
    void reset(h.action);
  }
  function resetAll() {
    if (window.confirm('Reset every shortcut to its default?')) void reset(null);
  }

  try {
    rows = (await api('/api/settings/hotkeys')).hotkeys;
  } catch (e) {
    panel.replaceChildren(el('div', 'integration-empty', e.message || 'Could not load the shortcuts.'));
    return;
  }
  idle();
  draw();
  panel.replaceChildren(stage, lists, live);
}
