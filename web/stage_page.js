/* The Stage page (nav "Stage", host only), in tabs: Karaoke, Stream chat, and what the
 * editor and games send (modules/stage.py, /api/stage). Lux is in the chat (app.js).
 * Everything from the server is written with textContent.
 */

import { appOn } from './optional_apps.js';

const CSS = `
.stg-tabs { display:flex; gap:4px; margin-bottom:14px; border-bottom:1px solid var(--border); }
.stg-tab { border:0; background:transparent; color:var(--text-dim); font:inherit; font-size:13px; font-weight:600; padding:8px 14px; cursor:pointer; border-bottom:2px solid transparent; margin-bottom:-1px; }
.stg-tab[aria-selected="true"] { color:var(--text); border-bottom-color:var(--accent); }
.stg-card[hidden] { display:none; }
.stg.one { grid-template-columns:minmax(0, 720px); }
.stg { display:grid; grid-template-columns:repeat(2, minmax(0,1fr)); gap:14px; align-items:start; }
.stg-card { border:1px solid var(--border); border-radius:12px; padding:14px 16px; background:var(--bg-elev); display:flex; flex-direction:column; gap:10px; min-width:0; }
.stg-top { display:flex; align-items:center; gap:12px; }
.stg-top h3 { margin:0; font-size:15px; flex:1; }
.stg-sub { color:var(--text-dim); font-size:12px; line-height:1.45; margin:0; }
.stg-row { display:grid; grid-template-columns:110px minmax(0,1fr); gap:8px; align-items:center; font-size:13px; }
.stg-row label { color:var(--text-dim); }
.stg input[type=text], .stg select { font:inherit; font-size:13px; color:var(--text); background:var(--bg); border:1px solid var(--border); border-radius:8px; padding:6px 8px; min-width:0; width:100%; }
.stg-acts { display:flex; gap:8px; flex-wrap:wrap; }
.stg-msg { font-size:12px; color:var(--text-dim); min-height:16px; }
.stg-msg.err { color:#e5534b; }
.stg-list { list-style:none; margin:0; padding:0; display:flex; flex-direction:column; gap:6px; }
.stg-list li { border:1px solid var(--border); border-radius:10px; padding:7px 10px; font-size:13px; display:flex; gap:8px; align-items:center; min-width:0; }
.stg-list .who { color:var(--accent); font-weight:600; flex:none; max-width:35%; overflow:hidden; text-overflow:ellipsis; white-space:nowrap; }
.stg-list .txt { flex:1; min-width:0; overflow:hidden; text-overflow:ellipsis; white-space:nowrap; }
.stg-list .tag { font-size:11px; color:var(--text-dim); flex:none; }
.stg-empty { color:var(--text-dim); font-size:12px; }
.stg-kara { border-radius:10px; padding:12px 14px; background:linear-gradient(135deg, rgba(255,113,196,.10), rgba(127,227,255,.06)); border:1px solid rgba(255,113,196,.35); }
.stg-kara-title { font-size:12px; color:var(--text-dim); display:flex; gap:8px; align-items:center; }
.stg-kara-bar { flex:1; height:3px; border-radius:3px; background:var(--border); overflow:hidden; }
.stg-kara-bar b { display:block; height:100%; background:#ff71c4; transform-origin:left; transform:scaleX(0); }
.stg-kara-now { font-size:20px; font-weight:700; margin:8px 0 2px; color:var(--text-dim); min-height:26px; }
.stg-kara-now span.sung { color:var(--text); text-shadow:0 0 14px rgba(255,113,196,.45); }
.stg-kara-next { font-size:13px; color:var(--text-dim); min-height:18px; }
.stg-mono { font-family:var(--mono, monospace); font-size:11px; color:var(--text-dim); overflow:hidden; text-overflow:ellipsis; white-space:nowrap; }
@media (max-width: 1100px) { .stg { grid-template-columns:1fr; } }
@media (prefers-reduced-motion: reduce) { .stg-kara-now span { transition:none; } }
`;

function injectStyle() {
  if (document.getElementById('stg-style')) return;
  const s = document.createElement('style');
  s.id = 'stg-style';
  s.textContent = CSS;
  document.head.appendChild(s);
}

function el(tag, cls, text) {
  const n = document.createElement(tag);
  if (cls) n.className = cls;
  if (text !== undefined && text !== null) n.textContent = String(text);
  return n;
}

function sw(checked, label) {
  const wrap = el('label', 'switch');
  wrap.title = label;
  const input = el('input');
  input.type = 'checkbox';
  input.checked = !!checked;
  input.setAttribute('aria-label', label);
  wrap.append(input, el('span', 'switch-slider'));
  return { wrap, input };
}

function listOf(items, render, empty) {
  if (!items || !items.length) return el('div', 'stg-empty', empty);
  const ul = el('ul', 'stg-list');
  items.forEach((it) => ul.append(render(it)));
  return ul;
}

export async function renderStagePage(main, { api, setTeardown, csrf }) {
  injectStyle();
  main.innerHTML = '';
  const page = el('div', 'page');
  const header = el('div', 'page-header');
  const titles = el('div');
  titles.append(el('div', 'page-title', 'Studio'),
    el('div', 'page-sub', 'Characters, voices, the stage and stream chat. Karaoke songs live here too.'));
  header.append(titles);
  const body = el('div', 'page-scroll');
  const grid = el('div', 'stg');
  body.append(grid);
  page.append(header, body);
  main.append(page);

  const cards = { karaoke: el('section', 'stg-card'), teach: el('section', 'stg-card'),
                  stream: el('section', 'stg-card'), links: el('section', 'stg-card') };
  // One part at a time: singing, stream chat, or what your editor and games send her.
  const PARTS = [appOn('karaoke') && ['karaoke', 'Karaoke', ['karaoke', 'teach']], appOn('streaming') && ['stream', 'Stream chat', ['stream']],
                 ['links', 'Editor and games', ['links']]].filter(Boolean);
  Object.values(cards).forEach((c) => { c.hidden = true; });
  const tabs = el('div', 'stg-tabs');
  tabs.setAttribute('role', 'tablist');
  let part = 'karaoke';
  try { part = localStorage.getItem('lumi-stage-part') || part; } catch (_) { /* first tab */ }
  if (!PARTS.some((p) => p[0] === part)) part = PARTS[0][0];
  function showPart(id) {
    part = id;
    try { localStorage.setItem('lumi-stage-part', id); } catch (_) { /* not remembered */ }
    tabs.querySelectorAll('button').forEach((b) => b.setAttribute('aria-selected', String(b.dataset.part === id)));
    PARTS.forEach(([key, , names]) => names.forEach((n) => { cards[n].hidden = key !== id; }));
    grid.classList.toggle('one', PARTS.find((p) => p[0] === id)[2].length === 1);
  }
  PARTS.forEach(([id, label]) => {
    const b = el('button', 'stg-tab', label);
    b.type = 'button';
    b.dataset.part = id;
    b.setAttribute('role', 'tab');
    b.addEventListener('click', () => showPart(id));
    tabs.append(b);
  });
  grid.append(cards.karaoke, cards.teach, cards.stream, cards.links);
  body.insertBefore(tabs, grid);
  showPart(part);

  let st = null;
  let busy = false;
  const kara = { raf: 0, line: -2, key: '' };

  async function post(path, payload, msgEl) {
    if (busy) return;
    busy = true;
    msgEl.className = 'stg-msg';
    msgEl.textContent = 'Working…';
    try {
      const r = await api(path, { method: 'POST', body: payload, csrf: true });
      st = r.stage;
      draw();
      const m = cards[path.split('/').pop()].querySelector('.stg-msg');   // the redrawn card's line
      if (m) m.textContent = r.message || 'Done.';
    } catch (e) {
      msgEl.className = 'stg-msg err';
      msgEl.textContent = e.message;
    } finally {
      busy = false;
    }
  }

  // A file button that uploads to the Stage (a voice sample, or a song to sing in it).
  function uploadButton(label, path, msgEl) {
    const input = el('input');
    input.type = 'file';
    input.accept = '.mp3,.wav,.flac,.ogg,.m4a,audio/*';
    input.hidden = true;
    const b = el('button', 'btn btn-sm', label);
    b.addEventListener('click', () => input.click());
    input.addEventListener('change', async () => {
      const file = input.files && input.files[0];
      if (!file || busy) return;
      busy = true;
      msgEl.className = 'stg-msg';
      msgEl.textContent = `Uploading ${file.name}…`;
      try {
        const fd = new FormData();
        fd.append('file', file, file.name);
        const res = await fetch(path, { method: 'POST', credentials: 'same-origin', headers: { 'X-CSRF-Token': csrf() }, body: fd });
        const r = await res.json().catch(() => ({}));
        if (!res.ok) throw new Error(r.error || `Upload failed (${res.status}).`);
        st = r.stage;
        draw();
        const m = cards.teach.querySelector('.stg-msg');
        if (m) m.textContent = r.message;
      } catch (e) {
        msgEl.className = 'stg-msg err';
        msgEl.textContent = e.message;
      } finally {
        busy = false;
        input.value = '';
      }
    });
    const wrap = el('span');
    wrap.append(b, input);
    return wrap;
  }

  // ---------------- Streamer Mode ----------------
  function drawStream() {
    const s = st.stream;
    const c = cards.stream;
    const keep = c.querySelector('[data-k=twitch]');
    const typed = keep ? { twitch: keep.value, youtube: c.querySelector('[data-k=youtube]').value } : null;
    c.replaceChildren();
    const top = el('div', 'stg-top');
    const t = sw(s.active, 'Streamer Mode');
    top.append(el('h3', '', 'Stream chat'), t.wrap);
    const sub = el('p', 'stg-sub',
      'Read only. She answers one chat message every 5 seconds at most; chat can talk to her, never run commands or tools. YouTube needs YOUTUBE_API_KEY in .env.');
    const mk = (key, label, ph, val) => {
      const row = el('div', 'stg-row');
      const inp = el('input');
      inp.type = 'text'; inp.placeholder = ph; inp.dataset.k = key; inp.value = val || '';
      inp.setAttribute('aria-label', label); inp.spellcheck = false;
      row.append(el('label', '', label), inp);
      return [row, inp];
    };
    const [r1, tw] = mk('twitch', 'Twitch channel', 'channel name', typed ? typed.twitch : s.twitch);
    const [r2, yt] = mk('youtube', 'YouTube live', 'video link or id', typed ? typed.youtube : s.youtube);
    const msg = el('div', 'stg-msg');
    t.input.addEventListener('change', () => post('/api/stage/stream',
      { on: t.input.checked, twitch: tw.value, youtube: yt.value }, msg));
    const acts = el('div', 'stg-acts');
    if (s.active) {
      const upd = el('button', 'btn btn-sm', 'Update channels');
      upd.addEventListener('click', () => post('/api/stage/stream', { on: true, twitch: tw.value, youtube: yt.value }, msg));
      acts.append(upd);
    }
    c.append(top, sub, r1, r2, acts, msg, el('div', 'stg-sub', 'Her recent replies'),
      listOf([...(s.recent || [])].reverse(), (m) => {
        const li = el('li');
        li.append(el('span', 'who', m.who), el('span', 'txt', m.text), el('span', 'tag', m.platform));
        return li;
      }, s.active ? 'Waiting for chat…' : 'Off.'));
  }

  // ---------------- Karaoke ----------------
  function karaLine(node, line) {
    node.replaceChildren();
    if (!line) return;
    if (!line.words || !line.words.length) { node.textContent = line.text; return; }
    line.words.forEach((w) => { const s = el('span', '', w.w + ' '); s.dataset.t = w.t; node.append(s); });
  }
  function karaTick() {
    const p = st && st.karaoke.playing;
    const nowEl = cards.karaoke.querySelector('.stg-kara-now');
    if (!p || !nowEl) return;
    const t = (Date.now() - p.at) / 1000;
    const lines = p.lines || [];
    let i = -1;
    while (i + 1 < lines.length && lines[i + 1].t <= t) i++;
    if (i !== kara.line) {
      kara.line = i;
      karaLine(nowEl, lines[i]);
      karaLine(cards.karaoke.querySelector('.stg-kara-next'), lines[i + 1]);
      if (!lines.length) nowEl.textContent = 'No lyric file for this one.';
    }
    nowEl.querySelectorAll('span').forEach((s) => s.classList.toggle('sung', +s.dataset.t <= t));
    const bar = cards.karaoke.querySelector('.stg-kara-bar b');
    if (bar && p.duration) bar.style.transform = `scaleX(${Math.min(1, Math.max(0, t / p.duration))})`;
    kara.raf = requestAnimationFrame(karaTick);
  }
  function drawKaraoke() {
    const k = st.karaoke;
    const c = cards.karaoke;
    cancelAnimationFrame(kara.raf);
    kara.line = -2;
    c.replaceChildren();
    const top = el('div', 'stg-top');
    top.append(el('h3', '', 'Karaoke'));
    const msg = el('div', 'stg-msg');
    if (k.playing) {
      const stop = el('button', 'btn btn-sm', 'Stop');
      stop.addEventListener('click', () => post('/api/stage/karaoke', { stop: true }, msg));
      top.append(stop);
    }
    c.append(top);
    if (k.playing) {
      const box = el('div', 'stg-kara');
      const head = el('div', 'stg-kara-title');
      const bar = el('i', 'stg-kara-bar'); bar.append(el('b'));
      head.append(el('span', '', `♪ ${k.playing.title}`), bar);
      box.append(head, el('div', 'stg-kara-now'), el('div', 'stg-kara-next'));
      c.append(box);
    }
    c.append(el('p', 'stg-sub', 'Songs are audio files with an .lrc (or .json) of the same name beside them. Talking over her stops the song too.'),
      el('div', 'stg-mono', k.folder));
    c.append(listOf(k.songs, (s) => {
      const li = el('li');
      li.append(el('span', 'txt', s.title), el('span', 'tag', s.lyrics ? 'lyrics' : 'no lyrics'));
      const b = el('button', 'btn btn-sm', 'Sing');
      b.disabled = !!k.playing;
      b.setAttribute('aria-label', `Sing ${s.title}`);
      b.addEventListener('click', () => post('/api/stage/karaoke', { song: s.title }, msg));
      li.append(b);
      return li;
    }, 'No songs yet. Teach her one, or put an audio file and its .lrc in the folder above.'));
    c.append(msg);
    if (k.playing) karaTick();
    drawTeach(k);
  }

  // ---------------- Teach her a song ----------------
  function drawTeach(k) {
    const c = cards.teach;
    c.replaceChildren();
    const top = el('div', 'stg-top');
    top.append(el('h3', '', 'Teach her a song'));
    c.append(top);
    const msg = el('div', 'stg-msg');
    const sing = k.singing || { jobs: [] };
    c.append(el('p', 'stg-sub', !sing.installed
      ? 'To have her sing songs in your own voice, the singing tools need installing (docs/karaoke.md).'
      : sing.voice
        ? 'Add a song and she learns it in your voice sample. It takes a few minutes.'
        : 'First add a voice sample: 10 to 30 seconds of one voice, no music. Use your own, or one you have permission for.'));
    if (sing.installed) {
      const acts = el('div', 'stg-acts');
      acts.append(uploadButton(sing.voice ? 'Replace voice sample' : 'Add voice sample', '/api/stage/voice', msg));
      if (sing.voice) acts.append(uploadButton('Add a song', '/api/stage/song', msg));
      c.append(acts);
    }
    if (sing.jobs.length) {
      c.append(listOf(sing.jobs, (j) => {
        const li = el('li');
        li.append(el('span', 'who', j.title), el('span', 'txt', j.message), el('span', 'tag', j.stage));
        li.title = j.message;
        return li;
      }, ''));
    }
    c.append(msg);
  }

  // ---------------- Connections ----------------
  function drawLinks() {
    const c = cards.links;
    c.replaceChildren();
    const top = el('div', 'stg-top');
    top.append(el('h3', '', 'Editor and games'));
    c.append(top,
      el('p', 'stg-sub', 'VS Code: "Ask Lumi to fix" on an error (extension/vscode-lumi, see docs/vscode-bridge.md). Fixes open as a diff; nothing changes until you click Apply.'),
      listOf(st.ide, (j) => {
        const li = el('li');
        li.append(el('span', 'who', `${j.file}:${j.line}`), el('span', 'txt', j.explanation || '…'), el('span', 'tag', j.status));
        return li;
      }, 'No fixes asked for yet.'),
      el('p', 'stg-sub', 'Games: anything that sends game/event through the SDK gets one comment per game every 20 seconds.'),
      listOf([...(st.games || [])].reverse(), (g) => {
        const li = el('li');
        li.append(el('span', 'who', g.who), el('span', 'txt', g.text));
        return li;
      }, 'No game moments yet.'));
  }

  function draw() {
    const k = st.karaoke;
    const playingKey = JSON.stringify([k.playing && [k.playing.title, k.playing.at], k.songs, k.singing]);
    drawStream();
    if (playingKey !== kara.key || !cards.karaoke.childElementCount) { kara.key = playingKey; drawKaraoke(); }
    drawLinks();
  }

  async function load() {
    try {
      st = await api('/api/stage');
      draw();
    } catch (e) {
      grid.replaceChildren(el('div', 'stg-msg err', `Couldn't load the Stage: ${e.message}`));
    }
  }

  await load();
  const timer = setInterval(() => {
    if (!document.hidden && !busy && !document.activeElement?.closest?.('.stg input, .stg select')) load();
  }, 3000);
  setTeardown(() => { clearInterval(timer); cancelAnimationFrame(kara.raf); });
}
