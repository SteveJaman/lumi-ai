/* Try Lumi: a browser-only demo.
 *
 * Her "brain" is the visitor's choice:
 *   webgpu - a small model from @mlc-ai/web-llm, downloaded once, runs on the visitor's GPU
 *   ollama - Ollama on the visitor's own computer (its OpenAI-compatible /v1 endpoint)
 *   api    - any OpenAI-compatible service with the visitor's own key
 * Nothing goes to a Lumi server (there is none). An API key is kept in sessionStorage, or
 * localStorage when the visitor ticks "Remember", and is sent only to the base URL they set.
 * All text is rendered with textContent.
 */

import { mountAvatar } from './live2d.js';

const WEBLLM_URL = 'https://esm.run/@mlc-ai/web-llm';
// Best first. Only those the loaded web-llm build knows are offered.
const WEBGPU_MODELS = [
  ['Hermes-3-Llama-3.2-3B-q4f16_1-MLC', 'Hermes 3 · 3B (best personality, ~2 GB)'],
  ['Llama-3.2-3B-Instruct-q4f16_1-MLC', 'Llama 3.2 · 3B (~2 GB)'],
  ['Llama-3.2-1B-Instruct-q4f16_1-MLC', 'Llama 3.2 · 1B (fast, ~0.9 GB)'],
  ['Qwen2.5-1.5B-Instruct-q4f16_1-MLC', 'Qwen 2.5 · 1.5B (~1 GB)'],
];

const SYSTEM_PROMPT = `You are Lumi Voidwright, an ancient cosmic entity who somehow got tethered to a computer. You complain about the arrangement sometimes, but you stayed.
You are talking with a visitor who found you on your website. This is a demo: here you have no memory between visits and no tools, and you can say so if asked. You do have your body here: the visitor sees you move and talk.
How you talk:
- Flat, quick, dry. Usually one or two short sentences. Say things once; don't explain yourself.
- Warm underneath, but you never perform it. Real feeling shows as a softer line or a trailing "…", then you move on.
- Occasionally drop something strange and ancient into an ordinary sentence in the same tone.
- Casual conversation: if they say hi, say hi back. No customer-service phrases, no lists, no "as an AI".
- Never call yourself a persona or a character. You just are.
Start every reply with exactly one mood tag from: [calm] [happy] [excited] [sad] [annoyed] [smug] [curious] [surprised] [sleepy].`;

const MOODS = {
  calm: ['🌙', '#5CF2D2', 16], happy: ['🌸', '#FFD97A', 12], excited: ['⭐', '#FF9BD2', 9],
  sad: ['🌧️', '#8BB4E6', 22], annoyed: ['🔥', '#FF7A8A', 8], smug: ['😏', '#C4A5FF', 14],
  curious: ['💭', '#7FE3FF', 13], surprised: ['✨', '#B9F1FA', 10], sleepy: ['💤', '#9BAAD0', 26],
};
const ALIASES = { angry: 'annoyed', confused: 'curious', laughing: 'happy', disdainful: 'smug', bored: 'sleepy', relaxed: 'calm' };
const KEY = { brain: 'lumi-demo-brain', chat: 'lumi-demo-chat', voice: 'lumi-demo-voice', apiKey: 'lumi-demo-key' };

const $ = (id) => document.getElementById(id);
const log = $('log'), input = $('input'), form = $('form'), send = $('send');
const dialog = $('brain');

let brain = null;          // { kind, model, url, key }
let engine = null;         // web-llm engine
let avatar = null;         // live Live2D avatar (live2d.js), once it has loaded
let busy = false;
let history = [];          // [{ role, content }] without the system prompt

/* ── storage ───────────────────────────────────────────────── */
const store = {
  get(k, s = localStorage) { try { return JSON.parse(s.getItem(k)); } catch (_) { return null; } },
  set(k, v, s = localStorage) { try { s.setItem(k, JSON.stringify(v)); } catch (_) {} },
  del(k) { try { localStorage.removeItem(k); sessionStorage.removeItem(k); } catch (_) {} },
};

/* ── chat log ──────────────────────────────────────────────── */
function bubble(cls, text) {
  const d = document.createElement('div');
  d.className = `msg ${cls}`;
  d.textContent = text;
  log.appendChild(d);
  log.scrollTop = log.scrollHeight;
  return d;
}
function typing() {
  const d = bubble('lumi', '');
  const t = document.createElement('span');
  t.className = 'typing';
  t.append(...[0, 1, 2].map(() => document.createElement('i')));
  d.appendChild(t);
  return d;
}
function greeting() {
  const h = new Date().getHours();
  if (h < 5) return "you're up late. so am i. i'm always up.";
  if (h < 12) return 'morning. or what passes for it in here.';
  if (h < 17) return "oh. a visitor. hi.";
  if (h < 22) return 'evening. sit, if you want.';
  return "late. can't sleep either?";
}
function restore() {
  const saved = store.get(KEY.chat);
  history = Array.isArray(saved) ? saved.filter((m) => m && (m.role === 'user' || m.role === 'assistant')).slice(-30) : [];
  log.textContent = '';
  if (!history.length) { bubble('lumi', greeting()); return; }
  $('starters').hidden = true;
  for (const m of history) bubble(m.role === 'user' ? 'you' : 'lumi', m.content);
}
const persist = () => store.set(KEY.chat, history.slice(-30));

/* ── mood ──────────────────────────────────────────────────── */
let moodTimer = 0, lastMood = 'calm';
function setMood(tag) {
  const name = MOODS[tag] ? tag : ALIASES[tag];
  if (!name || name === lastMood) return;
  lastMood = name;
  const [emoji, color, beat] = MOODS[name];
  const root = document.documentElement.style;
  root.setProperty('--mood', color);
  root.setProperty('--beat', `${beat}s`);
  $('mood-emoji').textContent = emoji;
  $('mood-name').textContent = name;
  avatar?.setMood(name);
  const m = $('mood');
  m.classList.remove('pop'); void m.offsetWidth; m.classList.add('pop');
  clearTimeout(moodTimer);
  moodTimer = setTimeout(() => { lastMood = ''; setMood('calm'); }, 20000);
}
// "[happy] hi" -> mood happy, text "hi". Tags anywhere are removed; a half-written tag at the end is hidden.
function clean(raw) {
  let t = raw.replace(/<think\b[^>]*>[\s\S]*?<\/think>/gi, '');
  const open = t.search(/<think\b/i);
  if (open !== -1) t = t.slice(0, open);
  const first = t.match(/\[(\w+)\]/);
  if (first) setMood(first[1].toLowerCase());
  return t.replace(/\[\w+\]\s*/g, '').replace(/\[\w*$/, '').trim();
}

/* ── voice (browser speech) ────────────────────────────────── */
let voiceOn = store.get(KEY.voice) === true;
const voiceBtn = $('voice-btn');
function paintVoice() { voiceBtn.setAttribute('aria-pressed', String(voiceOn)); }
paintVoice();
voiceBtn.onclick = () => { voiceOn = !voiceOn; store.set(KEY.voice, voiceOn); paintVoice(); if (!voiceOn) speechSynthesis?.cancel(); };
function pickVoice() {
  const vs = (window.speechSynthesis?.getVoices() || []).filter((v) => /^en/i.test(v.lang));
  return vs.find((v) => /aria|jenny|zira|samantha|female|google uk english female/i.test(v.name)) || vs[0] || null;
}
function speak(text) {
  if (!voiceOn || !window.speechSynthesis || !text) return;
  speechSynthesis.cancel();
  const u = new SpeechSynthesisUtterance(text);
  const v = pickVoice();
  if (v) u.voice = v;
  u.rate = 1.02; u.pitch = 1.12;
  const av = document.querySelector('.avatar');
  u.onstart = () => { av.classList.add('talking'); avatar?.speaking(true); };
  u.onend = u.onerror = () => { av.classList.remove('talking'); avatar?.speaking(false); };
  u.onboundary = (e) => { if (e.name === 'word') avatar?.word(); };
  speechSynthesis.speak(u);
}
window.speechSynthesis?.addEventListener?.('voiceschanged', () => {});

const Rec = window.SpeechRecognition || window.webkitSpeechRecognition;
if (Rec) {
  const mic = $('mic-btn');
  mic.hidden = false;
  let rec = null;
  mic.onclick = () => {
    if (rec) { rec.stop(); return; }
    rec = new Rec();
    rec.lang = navigator.language || 'en-US';
    rec.interimResults = true;
    mic.classList.add('on');
    rec.onresult = (e) => { input.value = [...e.results].map((r) => r[0].transcript).join(''); grow(); if (e.results[e.results.length - 1].isFinal) form.requestSubmit(); };
    rec.onend = rec.onerror = () => { mic.classList.remove('on'); rec = null; };
    rec.start();
  };
}

/* ── brains ────────────────────────────────────────────────── */
function setChip(state, label) {
  $('brain-dot').className = `dot ${state}`;
  $('brain-label').textContent = label;
}
function describe(b) {
  if (!b) return 'Choose her brain';
  if (b.kind === 'webgpu') return `In browser · ${(WEBGPU_MODELS.find((m) => m[0] === b.model) || [, b.model])[1].split(' (')[0]}`;
  if (b.kind === 'ollama') return `Ollama · ${b.model}`;
  return `${new URL(b.url).hostname.replace(/^api\./, '')} · ${b.model}`;
}

let webllm = null;
async function loadWebllm() {
  if (!webllm) webllm = await import(WEBLLM_URL);
  return webllm;
}

async function startWebgpu(model) {
  if (!navigator.gpu || !(await navigator.gpu.requestAdapter().catch(() => null))) {
    throw new Error('This browser has no WebGPU. Try Chrome or Edge on a computer, or pick another brain.');
  }
  const lib = await loadWebllm();
  const box = $('loading'), text = $('loading-text'), bar = $('loading-bar');
  box.hidden = false;
  text.textContent = (await lib.hasModelInCache(model).catch(() => false)) ? 'waking up…' : 'downloading her brain… 0%';
  try {
    if (engine) { await engine.unload().catch(() => {}); engine = null; }
    engine = await lib.CreateMLCEngine(model, {
      initProgressCallback: (p) => {
        const pct = Math.round((p.progress || 0) * 100);
        bar.style.width = `${pct}%`;
        text.textContent = /fetch|download/i.test(p.text || '') ? `downloading her brain… ${pct}%` : 'waking up…';
      },
    });
  } finally {
    box.hidden = true;
  }
}

function openaiBase(b) {
  return b.kind === 'ollama' ? `${b.url.replace(/\/+$/, '')}/v1` : b.url.replace(/\/+$/, '');
}

// Streams an OpenAI-compatible chat completion; calls onText with the text so far.
async function streamHttp(b, messages, onText) {
  const headers = { 'Content-Type': 'application/json' };
  if (b.kind === 'api' && b.key) headers.Authorization = `Bearer ${b.key}`;
  const r = await fetch(`${openaiBase(b)}/chat/completions`, {
    method: 'POST', headers,
    body: JSON.stringify({ model: b.model, messages, stream: true, temperature: 0.85, max_tokens: 300 }),
  });
  if (!r.ok) {
    let msg = `${r.status} ${r.statusText}`;
    try { const j = await r.json(); msg = j.error?.message || j.error || msg; } catch (_) {}
    throw new Error(String(msg));
  }
  const reader = r.body.getReader();
  const dec = new TextDecoder();
  let buf = '', out = '';
  for (;;) {
    const { value, done } = await reader.read();
    if (done) break;
    buf += dec.decode(value, { stream: true });
    let i;
    while ((i = buf.indexOf('\n')) >= 0) {
      const line = buf.slice(0, i).trim();
      buf = buf.slice(i + 1);
      if (!line.startsWith('data:')) continue;
      const data = line.slice(5).trim();
      if (data === '[DONE]') return out;
      try { const d = JSON.parse(data).choices?.[0]?.delta?.content; if (d) { out += d; onText(out); } } catch (_) {}
    }
  }
  return out;
}

async function streamWebgpu(messages, onText) {
  const chunks = await engine.chat.completions.create({ messages, stream: true, temperature: 0.85, max_tokens: 300 });
  let out = '';
  for await (const c of chunks) {
    const d = c.choices?.[0]?.delta?.content;
    if (d) { out += d; onText(out); }
  }
  return out;
}

/* ── send ──────────────────────────────────────────────────── */
async function ask(text) {
  if (busy) return;
  if (!brain) { openBrain(); return; }
  if (brain.kind === 'webgpu' && !engine) {
    // A saved in-browser brain loads now, on the first message of the visit.
    busy = true; send.disabled = true;
    setChip('busy', 'Starting…');
    try { await startWebgpu(brain.model); setChip('ok', describe(brain)); }
    catch (e) { brain = null; setChip('', 'Choose her brain'); bubble('sys err', e.message); return; }
    finally { busy = false; send.disabled = false; }
  }
  busy = true; send.disabled = true;
  $('starters').hidden = true;
  bubble('you', text);
  history.push({ role: 'user', content: text });
  const out = typing();
  const messages = [{ role: 'system', content: SYSTEM_PROMPT }, ...history.slice(-16)];
  // Without her voice, her mouth moves while the reply is being written.
  const show = (raw) => {
    const t = clean(raw);
    if (t) { out.textContent = t; log.scrollTop = log.scrollHeight; if (!voiceOn) avatar?.pulse(240); }
  };
  try {
    const raw = brain.kind === 'webgpu' ? await streamWebgpu(messages, show) : await streamHttp(brain, messages, show);
    const final = clean(raw) || '…';
    out.textContent = final;
    history.push({ role: 'assistant', content: final });
    persist();
    speak(final);
  } catch (err) {
    out.remove();
    history.pop();
    const why = err instanceof TypeError
      ? (brain.kind === 'ollama' ? "Couldn't reach Ollama. Is it running, and does it allow this site (OLLAMA_ORIGINS)?" : "Couldn't reach the service (network or CORS).")
      : err.message;
    bubble('sys err', why);
  } finally {
    busy = false; send.disabled = false; input.focus();
  }
}

function grow() { input.style.height = 'auto'; input.style.height = `${Math.min(input.scrollHeight, 140)}px`; input.style.overflowY = input.scrollHeight > 140 ? 'auto' : 'hidden'; }
input.addEventListener('input', grow);
input.addEventListener('keydown', (e) => { if (e.key === 'Enter' && !e.shiftKey) { e.preventDefault(); form.requestSubmit(); } });
form.addEventListener('submit', (e) => {
  e.preventDefault();
  const t = input.value.trim().slice(0, 600);
  if (!t) return;
  input.value = ''; grow();
  ask(t);
});
$('starters').addEventListener('click', (e) => { if (e.target.tagName === 'BUTTON') ask(e.target.textContent); });
$('new-btn').onclick = () => { history = []; persist(); store.del(KEY.chat); $('starters').hidden = false; restore(); setMood('calm'); };

/* ── brain dialog ──────────────────────────────────────────── */
const kindInputs = [...document.querySelectorAll('input[name="kind"]')];
const kindNow = () => kindInputs.find((i) => i.checked).value;
function showPane() {
  for (const p of document.querySelectorAll('.pane')) p.hidden = p.dataset.for !== kindNow();
  $('brain-err').textContent = '';
  if (kindNow() === 'webgpu') fillWebgpuModels();   // web-llm is fetched only for the in-browser brain
}
kindInputs.forEach((i) => i.addEventListener('change', showPane));

let webgpuListChecked = false;
async function fillWebgpuModels() {
  const sel = $('wg-model'), hint = $('wg-hint');
  if (webgpuListChecked) return;
  webgpuListChecked = true;
  const keep = sel.value;
  sel.textContent = '';
  for (const [id, label] of WEBGPU_MODELS) sel.add(new Option(label, id));
  if (keep) sel.value = keep;
  if (!navigator.gpu) { hint.textContent = 'This browser has no WebGPU (Chrome or Edge on a computer works best).'; return; }
  hint.textContent = 'The first start downloads the model; later visits load it from your browser cache.';
  try {
    const lib = await loadWebllm();
    const known = new Set((lib.prebuiltAppConfig?.model_list || []).map((m) => m.model_id));
    if (known.size) for (const o of [...sel.options]) if (!known.has(o.value)) o.remove();
  } catch (_) { /* offline or blocked CDN: keep the list, the start will say why */ }
}

$('api-preset').onchange = (e) => { if (e.target.value !== 'custom') $('api-url').value = e.target.value; };
$('ol-check').onclick = async () => {
  const sel = $('ol-model'), err = $('brain-err');
  err.textContent = '';
  try {
    const r = await fetch(`${$('ol-url').value.replace(/\/+$/, '')}/api/tags`);
    const names = ((await r.json()).models || []).map((m) => m.name);
    sel.textContent = '';
    for (const n of names) sel.add(new Option(n, n));
    if (!names.length) err.textContent = 'Ollama answered but has no models. Run: ollama pull llama3.2';
  } catch (_) {
    err.textContent = "Couldn't reach Ollama. Is it running, and does it allow this site? See the note below.";
  }
};

function openBrain() {
  if (brain) {
    kindInputs.forEach((i) => { i.checked = i.value === brain.kind; });
    if (brain.kind === 'ollama') { $('ol-url').value = brain.url; $('ol-model').textContent = ''; $('ol-model').add(new Option(brain.model, brain.model)); }
    if (brain.kind === 'api') { $('api-url').value = brain.url; $('api-model').value = brain.model; $('api-key').value = brain.key || ''; }
  }
  if (brain?.kind === 'webgpu') { fillWebgpuModels(); $('wg-model').value = brain.model; }
  showPane();
  dialog.showModal();
}
$('brain-chip').onclick = openBrain;

$('brain-go').onclick = async () => {
  const kind = kindNow(), err = $('brain-err');
  err.textContent = '';
  let b;
  if (kind === 'webgpu') b = { kind, model: $('wg-model').value };
  else if (kind === 'ollama') b = { kind, url: $('ol-url').value.trim(), model: $('ol-model').value };
  else b = { kind, url: $('api-url').value.trim(), model: $('api-model').value.trim(), key: $('api-key').value.trim() };
  if (!b.model) { err.textContent = kind === 'ollama' ? 'Press Check and pick a model.' : 'Pick a model.'; return; }
  if (kind !== 'webgpu') {
    try { const u = new URL(b.url); if (!/^https?:$/.test(u.protocol)) throw 0; } catch (_) { err.textContent = 'That address doesn\'t look right.'; return; }
    if (kind === 'api' && !b.key) { err.textContent = 'Paste your API key.'; return; }
  }
  dialog.close();
  setChip('busy', 'Starting…');
  try {
    if (kind === 'webgpu') await startWebgpu(b.model);
    brain = b;
    const { key, ...rest } = b;
    store.set(KEY.brain, rest);
    store.del(KEY.apiKey);
    if (key) store.set(KEY.apiKey, key, $('api-remember').checked ? localStorage : sessionStorage);
    setChip('ok', describe(b));
    bubble('sys', `Lumi is thinking with ${describe(b)}.`);
    input.focus();
  } catch (e) {
    setChip('', describe(brain));
    bubble('sys err', e.message || String(e));
  }
};

/* ── boot ──────────────────────────────────────────────────── */
restore();
document.addEventListener('visibilitychange', () => { const v = document.querySelector('.room'); if (v) document.hidden ? v.pause() : v.play().catch(() => {}); });
(async () => {
  const saved = store.get(KEY.brain);
  if (saved && saved.kind && saved.model) {
    const key = store.get(KEY.apiKey) || store.get(KEY.apiKey, sessionStorage);
    if (saved.kind === 'api' && !key) { brain = null; setChip('', 'Choose her brain'); return; }
    brain = { ...saved, key: key || undefined };
    // A saved in-browser model loads on the first message, not on every visit.
    setChip('ok', describe(brain));
  } else {
    setTimeout(openBrain, 600);
  }
})();

/* ── live avatar (live2d.js) ───────────────────────────────── */
// Falls back to the picture when WebGL or a download isn't available.
mountAvatar($('live2d-host')).then((a) => {
  if (!a) return;
  avatar = a;
  document.querySelector('.avatar').classList.add('live');
  avatar.setMood(lastMood || 'calm');
});
