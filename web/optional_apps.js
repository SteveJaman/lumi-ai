// The optional apps (modules/optional_apps.py): what's switched on, and the switches on Connections.

let on = {};

/** The server's answer in /auth/me (features.apps). An app it doesn't name is on. */
export function setApps(map) { on = map || {}; }
export const appOn = (id) => !id || on[id] !== false;

const el = (tag, cls, text) => {
  const n = document.createElement(tag);
  if (cls) n.className = cls;
  if (text != null) n.textContent = text;
  return n;
};

export async function renderOptionalApps(host, { api, changed }) {
  let list;
  try { list = (await api('/api/apps')).apps; }
  catch (e) { host.replaceChildren(el('div', 'integration-empty', e.message)); return; }
  host.replaceChildren(...list.map((a) => {
    const row = el('label', 'opt-app');
    const text = el('span', 'opt-app__text');
    const note = el('span', 'opt-app__about', a.about + (a.set_up ? '' : ' Not set up yet.'));
    text.append(el('span', 'opt-app__name', a.label), note);
    const sw = el('span', 'switch');
    const box = el('input');
    box.type = 'checkbox';
    box.checked = a.on;
    box.addEventListener('change', async () => {
      box.disabled = true;
      try {
        const r = await api('/api/apps', { method: 'POST', csrf: true, body: { id: a.id, on: box.checked } });
        setApps(Object.fromEntries(r.apps.map((x) => [x.id, x.on])));
        changed();
      } catch (e) { box.checked = !box.checked; note.textContent = e.message; }
      box.disabled = false;
    });
    sw.append(box, el('span', 'switch-slider'));
    row.append(text, sw);
    return row;
  }));
}
