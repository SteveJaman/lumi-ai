/** The Gmail card on Home: the newest mail from every connected account, drawn with textContent only
 *  (strangers write mail). Opening one goes to the Workspace inbox, which reads and answers it. */
import { openInbox } from './workspace.js';

export function mountMail({ api, sock, on, navigate, canSee, card, link, button, el, painter, signal, ago }) {
  const gmail = card('Gmail', 'is-mail'), mailTabs = el('div', 'hs-tabs'), mails = el('div', 'home-list'), mailSaid = el('p', 'home-sub');
  const paintTabs = painter(mailTabs, signal), paintMail = painter(mails, signal);
  let mail = null, mailFilter = 'all', mailAsked = 0, mailOff = '';
  mailTabs.setAttribute('role', 'group');
  mailTabs.setAttribute('aria-label', 'Filter by account');
  mailSaid.setAttribute('role', 'status');
  const inbox = (message) => { openInbox(mailFilter, message); navigate('workspace'); };
  gmail.head.append(link('Open inbox', () => inbox()));
  gmail.body.append(mailTabs, mails, mailSaid);
  async function loadMail() {
    if (!canSee('workspace')) return;
    if (!mail) drawMail();
    const mine = ++mailAsked;
    try {
      const r = await api(`/api/workspace/mail?filter=${mailFilter}&limit=5`);
      if (mine !== mailAsked) return;
      mail = r; mailOff = '';
    } catch (e) {
      if (mine !== mailAsked) return;
      if (e.status === 400 && mailFilter !== 'all') { mailFilter = 'all'; return loadMail(); }   // that account was removed
      if (e.status === 409) { mail = null; mailOff = e.message; }
      else if (!mail) mailOff = e.message;                                        // otherwise keep what it showed
    }
    drawMail();
  }
  function drawMail() {
    const accounts = (mail && mail.accounts) || [], short = (a) => (a.id === 'ksu' ? 'KSU' : a.label.split('@')[0]);
    const tabs = accounts.length > 1 ? [{ id: 'all', label: 'All', unread: accounts.reduce((n, a) => n + a.unread, 0) }, ...accounts] : [];
    paintTabs([tabs, mailFilter], () => tabs.map((a) => {
      const name = a.id === 'all' ? 'All' : short(a), b = button(a.unread ? `${name} (${a.unread})` : name, 'filter-chip' + (a.id === mailFilter ? ' active' : ''), () => { mailFilter = a.id; drawMail(); loadMail(); }, `a${a.id}`);
      b.setAttribute('aria-pressed', String(a.id === mailFilter));
      return b;
    }));
    const list = (mail && mail.messages) || [];
    paintMail([list, accounts.length, !!mail, mailOff], () => (list.length ? list.map((m) => {
      const row = button('', 'home-row home-mail' + (m.unread ? ' unread' : ''), () => inbox(m), `m${m.provider}:${m.id}`), text = el('span', 'home-text');
      const account = accounts.length > 1 && accounts.find((a) => a.id === m.provider);
      text.append(el('strong', '', account ? `${m.from_name} \u00b7 ${short(account)}` : m.from_name), el('span', 'home-sub', m.subject));
      row.append(text, el('time', 'home-time', ago(m.ts)));
      if (m.unread) row.setAttribute('aria-label', `Unread: ${m.from_name}, ${m.subject}`);
      return row;
    }) : [el('p', 'home-calm', mailOff || (mail ? 'Your inbox is empty.' : 'Loading your mail\u2026')), mailOff && link('Connections', () => navigate('integrations'))]));
    mailSaid.textContent = Object.values((mail && mail.errors) || {}).join(' ');
  }
  on(sock, 'mail_changed', () => loadMail());
  return { box: gmail.box, load: loadMail };
}
