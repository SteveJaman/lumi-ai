/* Mail: the same accounts, list and unread counts as the web app's Workspace inbox
   (modules/island_bridge.py: get_mail, get_mail_message, mark_mail_read, mail_changed).
   Everything is written with textContent: mail is written by strangers. */
window.IslandMail = function ({ $, req }) {
  let filter = 'all', accounts = [], seq = 0, openSeq = 0;

  const el = (tag, cls, text) => {
    const n = document.createElement(tag);
    if (cls) n.className = cls;
    if (text != null) n.textContent = text;
    return n;
  };
  const name = (pid) => {
    const a = accounts.find((x) => x.id === pid);
    return pid === 'ksu' ? 'KSU' : a ? a.label.split('@')[0] : 'Gmail';
  };
  const say = (text) => { $('mail-note').textContent = text || ''; };

  function tabs() {
    const all = { id: 'all', unread: accounts.reduce((n, a) => n + a.unread, 0) };
    $('mail-tabs').replaceChildren(...[all, ...(accounts.length > 1 ? accounts : [])].map((a) => {
      const label = a.id === 'all' ? 'All' : name(a.id);
      const b = el('button', '', a.unread ? `${label} ${a.unread}` : label);
      b.type = 'button';
      if (a.id !== 'all') b.title = a.label;
      b.setAttribute('aria-selected', String(a.id === filter));
      b.addEventListener('click', () => { filter = a.id; back(); tabs(); load(); });
      return b;
    }));
  }

  function row(m) {
    const item = el('li');
    const b = el('button', m.unread ? 'mail-row unread' : 'mail-row');
    b.type = 'button';
    const who = accounts.length > 1 ? `${m.from_name} · ${name(m.provider)}` : m.from_name;
    b.append(el('span', 'from', who), el('span', 'subj', m.subject));
    b.addEventListener('click', () => open(m));
    item.append(b);
    return item;
  }

  async function load(refresh = false) {
    const mine = ++seq;
    let res;
    try { res = await req('get_mail', { filter, refresh }, 30000); }
    catch (_) { if (mine === seq) say('Mail is unavailable right now.'); return; }
    if (mine !== seq) return;
    if (res.error) {
      if (res.code === 'bad_request' && filter !== 'all') { filter = 'all'; return load(); }   // account removed
      accounts = []; tabs(); $('mail-list').replaceChildren(); back();
      return say(res.error);
    }
    accounts = res.accounts || [];
    tabs();
    say(Object.entries(res.errors || {}).map(([p, m]) => `${name(p)}: ${m}`).join('  '));
    const list = res.messages.map(row);
    $('mail-list').replaceChildren(...(list.length ? list : [el('li', 'empty', 'Inbox is empty.')]));
  }

  function back() {
    openSeq++;
    $('mail-open').hidden = true;
    $('mail-list').hidden = false;
  }

  async function open(m) {
    const mine = ++openSeq;
    $('mail-list').hidden = true;
    $('mail-open').hidden = false;
    $('mail-subject').textContent = m.subject;
    $('mail-body').replaceChildren(el('p', 'note', 'Opening…'));
    const which = { provider: m.provider, mid: m.id };
    let res;
    try { res = await req('get_mail_message', which, 30000); }
    catch (_) { res = { error: 'Couldn’t open that message.' }; }
    if (mine !== openSeq) return;
    if (res.error) return $('mail-body').replaceChildren(el('p', 'note', res.error));
    $('mail-body').replaceChildren(...(res.message.messages || []).map((part) => {
      const a = el('article', 'mail-msg');
      a.append(el('div', 'mail-from', part.from), el('div', 'mail-text', part.body || '(empty)'));
      return a;
    }));
    if (m.unread) req('mark_mail_read', which, 30000).then(() => load()).catch(() => {});
  }

  $('mail-back').addEventListener('click', back);
  $('mail-refresh').addEventListener('click', () => load(true));
  return { load };
};
