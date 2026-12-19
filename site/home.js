/* The home page's behaviour: the hero's live sisters, the feature player, moods, tabs and copy buttons.
 * Everything on the page reads and works without it. */

import { mountStage } from './stage.js';

const $ = (id) => document.getElementById(id);
const calm = matchMedia('(prefers-reduced-motion: reduce)');
const wait = (ms) => new Promise((r) => setTimeout(r, ms));

/* The hero: a short bit of banter once, then they answer when you click them. */
const hero = $('top');
const bubbles = { lumi: $('say-lumi'), lux: $('say-lux') };
const POKES = {
  lumi: [['careful. i remember things.', 'confident'], ['did you eat today?', 'caring'], ['mm. yes? i was being mysterious.', 'gentle_laugh']],
  lux: [['hey! hands off.', 'pout'], ['that\'s one point for me.', 'smug'], ['do it again. i dare you.', 'competitive']],
};
const BANTER = [['lumi', 'oh, you\'re here. took you long enough.', 'confident'], ['lux', 'i saw them first. write it in the ledger.', 'competitive'], ['lumi', 'you did not.', 'gentle_laugh']];
const turn = { lumi: 0, lux: 0 };
let stage = null, speech = 0, heroSeen = true;

async function speak(who, line, face) {
  const id = ++speech, ms = 1300 + line.length * 45;
  Object.values(bubbles).forEach((b) => b.classList.remove('on'));
  if (stage) { stage.say(who, ms * 0.6); stage.face(who, face, ms + 400); }
  bubbles[who].textContent = line;
  bubbles[who].classList.add('on');
  await wait(ms);
  if (id === speech) bubbles[who].classList.remove('on');
  return id === speech;                       // false when a click took over
}
document.querySelectorAll('[data-poke]').forEach((b) => b.addEventListener('click', () => {
  const who = b.dataset.poke, [line, face] = POKES[who][turn[who]++ % POKES[who].length];
  speak(who, line, face);
}));
new IntersectionObserver(([e]) => { heroSeen = e.isIntersecting; }).observe(hero);

addEventListener('load', async () => {
  await wait(300);
  stage = await mountStage($('cast'));
  if (!stage) return;
  await wait(1600);
  const before = speech;
  if (before) return;
  for (const [who, line, face] of BANTER) {
    if (!heroSeen || !(await speak(who, line, face))) return;
    await wait(350);
  }
});

/* The feature player. The bar under the open feature is a CSS animation; when it ends, the next one opens. */
const player = $('player');
const feats = [...player.querySelectorAll('[role="tab"]')];
const open = (b, focus) => {
  feats.forEach((o) => {
    const on = o === b, scene = $(o.getAttribute('aria-controls'));
    o.setAttribute('aria-selected', String(on)); o.tabIndex = on ? 0 : -1;
    scene.classList.toggle('on', on); scene.toggleAttribute('inert', !on);
  });
  if (focus) b.focus();
};
const choose = (b, focus) => { player.classList.add('chosen'); open(b, focus); };
feats.forEach((b, i) => {
  b.addEventListener('click', () => choose(b));
  b.addEventListener('keydown', (e) => {
    const n = { ArrowDown: i + 1, ArrowRight: i + 1, ArrowUp: i - 1, ArrowLeft: i - 1, Home: 0, End: feats.length - 1 }[e.key];
    if (n === undefined) return;
    e.preventDefault(); choose(feats[(n + feats.length) % feats.length], true);
  });
  b.querySelector('.bar').addEventListener('animationend', (e) => { e.stopPropagation(); open(feats[(i + 1) % feats.length]); });
});
new IntersectionObserver(([e]) => player.classList.toggle('playing', e.isIntersecting), { threshold: 0.35 }).observe(player);

/* Moods: each face changes her line and pops up beside her. */
document.querySelectorAll('.moods').forEach((group) => {
  const quote = $(group.dataset.quote), pop = group.closest('.sister').querySelector('.mood-pop');
  group.addEventListener('click', (e) => {
    const b = e.target.closest('button'); if (!b) return;
    const face = b.querySelector('img');
    group.querySelectorAll('button').forEach((o) => o.setAttribute('aria-pressed', String(o === b)));
    quote.querySelector('.mood-name').textContent = face.alt;
    quote.querySelector('.mood-line').textContent = `“${b.dataset.line}”`;
    pop.src = face.src; pop.hidden = false;
    if (!calm.matches) pop.animate([{ transform: 'scale(.4) rotate(-14deg)', opacity: 0 }, { transform: 'scale(1.12) rotate(4deg)', opacity: 1, offset: 0.55 }, { transform: 'none', opacity: 1 }], { duration: 420, easing: 'ease-out' });
  });
});

/* The sticker strip needs a second copy of itself to loop. */
const strip = $('strip');
if (!calm.matches) {
  const copy = strip.firstElementChild.cloneNode(true);
  copy.setAttribute('aria-hidden', 'true');
  strip.append(copy);
  strip.classList.add('moving');
}

/* The menu marks the section you're in. */
const marks = new Map([...document.querySelectorAll('.nav-links a[href^="#"]:not(.btn)')].map((a) => [a.hash.slice(1), a]));
const spots = { lumi: 'lumi', lux: 'lumi', duo: 'lumi', features: 'features', app: 'features', top: '', install: '' };
const watch = new IntersectionObserver((list) => list.forEach((e) => {
  if (!e.isIntersecting) return;
  marks.forEach((a, id) => a.classList.toggle('here', id === spots[e.target.id]));
}), { rootMargin: '-45% 0px -50% 0px' });
Object.keys(spots).forEach((id) => $(id) && watch.observe($(id)));

/* Install tabs: click, arrow keys, Home and End. Starts on the visitor's system. */
const tabs = [...$('os-tabs').querySelectorAll('[role="tab"]')];
const pick = (b, focus) => {
  tabs.forEach((o) => {
    const on = o === b;
    o.setAttribute('aria-selected', String(on)); o.tabIndex = on ? 0 : -1;
    $(o.getAttribute('aria-controls')).hidden = !on;
  });
  if (focus) b.focus();
};
tabs.forEach((b, i) => {
  b.addEventListener('click', () => pick(b));
  b.addEventListener('keydown', (e) => {
    const n = { ArrowRight: i + 1, ArrowLeft: i - 1, Home: 0, End: tabs.length - 1 }[e.key];
    if (n === undefined) return;
    e.preventDefault(); pick(tabs[(n + tabs.length) % tabs.length], true);
  });
});
const ua = navigator.userAgent;
pick($('o-' + (/iPhone|iPad|iPod|Android/.test(ua) ? 'ios' : /Mac|Linux|X11|CrOS/.test(ua) ? 'mac' : 'win')));

document.querySelectorAll('[data-copy]').forEach((b) => b.addEventListener('click', async () => {
  try { await navigator.clipboard.writeText($(b.dataset.copy).textContent); b.textContent = 'Copied'; }
  catch (_) { b.textContent = 'Select and copy it'; }
  setTimeout(() => { b.textContent = 'Copy'; }, 2400);
}));

/* The newest release: its version, and the installer button when it has one. */
fetch('https://api.github.com/repos/SteveJaman/lumi-ai/releases/latest')
  .then((r) => (r.ok ? r.json() : null)).then((rel) => {
    if (!rel || !rel.tag_name) return;
    $('ver').textContent = rel.tag_name;
    if ((rel.assets || []).some((a) => a.name === 'LumiSetup.exe')) {
      $('setup-exe').hidden = false; $('cmd-intro').textContent = 'Or open PowerShell and paste this:';
    }
  }).catch(() => {});
