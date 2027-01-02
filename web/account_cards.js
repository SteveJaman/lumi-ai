/* Connections → Accounts: Claude, ChatGPT, YouTube, Twitch, Discord and X, and one strip
   that names what isn't connected with a Reconnect button. No password is ever typed here:
   every sign-in happens on the service's own page or in its own tool. */

const el = (tag, cls, text) => {
  const n = document.createElement(tag);
  if (cls) n.className = cls;
  if (text != null) n.textContent = text;
  return n;
};
const btn = (label, cls, onClick) => {
  const b = el('button', cls, label);
  b.type = 'button';
  b.addEventListener('click', onClick);
  return b;
};

/* A card that loads by itself: load() gives { state, label, lines, actions }. */
function card(name, emoji, desc, load) {
  const c = el('div', 'integration-card ws-card');
  c.dataset.account = name;
  const head = el('div', 'integration-header'), tw = el('div', 'integration-title-wrap');
  const badge = el('span', 'integration-status state-off', 'checking…');
  tw.append(el('div', 'integration-name', name), badge);
  head.append(el('div', 'integration-emoji', emoji), tw);
  const body = el('div', 'sp-card-body');
  const status = el('div', 'ws-form-msg');
  status.setAttribute('role', 'status');
  c.append(head, el('div', 'integration-desc', desc), body, status);
  const say = (text, bad) => { status.textContent = text; status.classList.toggle('bad', !!bad); };
  const draw = async () => {
    let s;
    try { s = await load(); }
    catch (e) { s = { state: 'warn', label: 'couldn’t check', lines: [e.message], actions: [btn('Try again', 'btn btn-sm', draw)] }; }
    badge.className = `integration-status state-${s.state}`;
    badge.textContent = s.label;
    const actions = el('div', 'integration-actions');
    actions.append(...(s.actions || []));
    body.replaceChildren(...(s.lines || []).filter(Boolean).map((t) => (typeof t === 'string' ? el('div', 'integration-message', t) : t)), actions);
  };
  const api = { el: c, draw, say };
  draw();
  return api;
}

/* After a sign-in elsewhere: look again every few seconds while the card is on screen. */
function watch(c, done, ms = 3000, tries = 60) {
  const tick = async () => {
    if (!c.el.isConnected) return;
    let ok = false;
    try { ok = await done(); } catch { /* try again */ }
    if (ok) { c.say(''); c.draw(); } else if (--tries > 0) setTimeout(tick, ms);
  };
  setTimeout(tick, ms);
}

export function buildAccountCards(C) {
  const post = (url, body) => C.api(url, { method: 'POST', csrf: true, body });
  const open = (url) => window.open(url, '_blank', 'noopener');

  /* Claude and ChatGPT share one status call. */
  let cli = null;
  const cliStatus = () => (cli = cli || C.api('/api/accounts/cli').finally(() => setTimeout(() => { cli = null; }, 500)));
  const cliCard = (key, name, emoji, desc, tool) => {
    const signIn = (label, cls) => btn(label, cls, async () => {
      try {
        await post('/api/accounts/cli', { service: key });
        c.say(`A ${tool} sign-in window opened on this PC. Finish in your browser; this updates by itself.`);
        watch(c, async () => (await C.api('/api/accounts/cli'))[key].connected, 5000);
      } catch (e) { c.say(e.message, true); }
    });
    const c = card(name, emoji, desc, async () => {
      const s = (await cliStatus())[key];
      if (!s.installed) return { state: 'off', label: 'not installed', lines: [`${tool} isn’t installed on this PC.`] };
      if (s.connected) return { state: 'ok', label: 'connected', lines: [s.plan ? `Signed in, ${s.plan} plan.` : 'Signed in.'], actions: [signIn('Sign in again', 'btn btn-sm')] };
      return { state: 'warn', label: 'not signed in', lines: [s.api_key ? `${tool} is set to an API key. Lumi only uses your ChatGPT sign-in.` : ''], actions: [signIn('Reconnect', 'btn btn-sm btn-primary')] };
    });
    return c.el;
  };

  let home = null;
  const channels = () => (home = home || C.api('/api/home/channels').finally(() => setTimeout(() => { home = null; }, 500)));
  const siteCard = (site, name, emoji, desc) => {
    const who = async () => (await C.api('/api/home/channels')).accounts[site];
    const signIn = (label) => btn(label, 'btn btn-sm btn-primary', async () => {
      try {
        const r = await post('/api/home/channels', { do: 'sign_in', site });
        if (site === 'youtube') {
          if (!r.opened) {
            if (!/^https:\/\/accounts\.google\.com\//.test(r.url)) throw new Error('Google’s sign-in page didn’t open.');
            open(r.url);
          }
          c.say('Finish on Google’s page. This updates by itself.');
        } else {
          c.say('Enter the code on Twitch’s page. This updates by itself.');
          await c.draw();
        }
        watch(c, async () => (await who()).connected, 5000);
      } catch (e) { c.say(e.message, true); }
    });
    const signOut = () => btn('Sign out', 'btn btn-sm btn-danger', async () => {
      if (!confirm(`Sign out of ${name} in Lumi?`)) return;
      try { await post('/api/home/channels', { do: 'sign_out', site }); c.draw(); } catch (e) { c.say(e.message, true); }
    });
    const c = card(name, emoji, desc, async () => {
      const a = (await channels()).accounts[site];
      if (a.connected) {
        return { state: a.error ? 'warn' : 'ok', label: a.error ? 'needs reconnecting' : 'connected',
                 lines: [a.name ? `Signed in as ${a.name}.` : 'Signed in.', a.error],
                 actions: a.error ? [signIn('Reconnect'), signOut()] : [signOut()] };
      }
      if (a.code) {
        const link = el('a', 'integration-link', 'Open Twitch ↗');
        if (/^https:\/\/(www\.)?twitch\.tv\//.test(a.url)) { link.href = a.url; link.target = '_blank'; link.rel = 'noopener noreferrer'; }
        return { state: 'warn', label: 'waiting for you', lines: ['Enter this code on Twitch:', el('code', 'hs-code', a.code), link] };
      }
      if (!a.ready && site === 'youtube') return { state: 'off', label: 'needs setup', lines: ['Save your Google OAuth client on the Google card first.'] };
      if (!a.ready) {
        const id = el('input', 'settings-input');
        id.placeholder = 'Twitch app Client ID';
        id.setAttribute('aria-label', 'Twitch app Client ID');
        const link = el('a', 'integration-link', 'Create a “Public” app at dev.twitch.tv ↗');
        link.href = 'https://dev.twitch.tv/console/apps'; link.target = '_blank'; link.rel = 'noopener noreferrer';
        return { state: 'off', label: 'needs setup', lines: [link, id], actions: [btn('Save', 'btn btn-sm btn-primary', async () => {
          try { await post('/api/home/channels', { do: 'client', site, channel: id.value.trim() }); c.draw(); } catch (e) { c.say(e.message, true); }
        })] };
      }
      return { state: 'warn', label: 'not signed in', lines: [a.error], actions: [signIn('Reconnect')] };
    });
    return c.el;
  };

  const toastCard = (source, name, emoji, site) => {
    const set = (on, label, cls) => btn(label, cls, async () => {
      try { await post('/api/notifications/sources', { source, on }); c.draw(); } catch (e) { c.say(e.message, true); }
    });
    const c = card(name, emoji, `Shows ${name.split(' ')[0]}’s Windows notifications on Home. There is no sign-in: sign in to ${name.split(' ')[0]} in your own app or browser.`, async () => {
      const s = await C.api('/api/notifications/sources');
      if (s.unavailable) return { state: 'off', label: 'not available', lines: [s.unavailable] };
      const on = s.sources[source] === true;
      const link = el('a', 'integration-link', `Open ${site.replace('https://', '')} ↗`);
      link.href = site; link.target = '_blank'; link.rel = 'noopener noreferrer';
      return { state: on ? 'ok' : 'warn', label: on ? 'notifications on' : 'notifications off', lines: [link],
               actions: [on ? set(false, 'Turn off', 'btn btn-sm') : set(true, 'Turn on', 'btn btn-sm btn-primary')] };
    });
    return c.el;
  };

  const botCard = card('Discord bot', '🤖', 'Lumi in your server and voice calls. It uses the bot token in Lumi’s .env file.', async () => {
    const d = (await C.api('/api/status')).discord || { state: 'skipped' };
    if (d.state === 'skipped') return { state: 'off', label: 'not set up', lines: ['Add your bot token to .env, then restart Lumi.'] };
    const ok = d.state === 'ready' || d.state === 'ok' || d.state === 'online';
    return { state: ok ? 'ok' : 'warn', label: ok ? 'connected' : d.state, lines: [d.detail], actions: [btn('Check again', 'btn btn-sm', () => botCard.draw())] };
  });

  return [
    cliCard('claude', 'Claude', '✳️', 'Claude Code on your own plan: the Code page, Quick Claude and hand-offs.', 'Claude Code'),
    cliCard('chatgpt', 'ChatGPT (Codex)', '🌀', 'Codex on your ChatGPT plan: the Code page and Assistants.', 'Codex'),
    siteCard('youtube', 'YouTube', '▶️', 'Your subscriptions on Home and the YouTube page. Read only.'),
    siteCard('twitch', 'Twitch', '🟣', 'Who you follow, and go-live notices. Read only.'),
    botCard.el,
    toastCard('discord', 'Discord notifications', '💬', 'https://discord.com/app'),
    toastCard('x', 'X notifications', '𝕏', 'https://x.com'),
  ];
}

/* "Not connected: Claude, Twitch" with a button each. Follows the cards as they load and change. */
export function reconnectStrip(holder) {
  const strip = el('div', 'acct-strip');
  strip.setAttribute('role', 'status');
  let last = '';
  const draw = () => {
    const down = [...holder.children].filter((c) => c.querySelector('.integration-status.state-warn, .integration-status.state-off'));
    const names = down.map((c) => c.querySelector('.integration-name')?.textContent || '');
    const key = names.join('|');
    if (key === last && strip.firstChild) return;
    last = key;
    if (!down.length) { strip.replaceChildren(el('span', '', 'Everything is connected.')); return; }
    strip.replaceChildren(el('span', 'acct-strip-title', `Not connected (${down.length}):`), ...down.map((c, i) => btn(names[i], 'btn btn-sm', () => {
      c.scrollIntoView({ behavior: 'smooth', block: 'center' });
      c.querySelector('.integration-actions .btn-primary')?.click();
    })));
  };
  const seen = new MutationObserver(draw);
  seen.observe(holder, { childList: true, subtree: true, attributes: true, attributeFilter: ['class'] });
  return { el: strip, draw };
}
