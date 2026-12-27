/* The version list beside the patch notes: marks what you're reading and opens that version's sections.
   Older versions are folded to their summary: a link to one of their sections unfolds it.
   On a narrow screen it's a closed bar under the header. Without this script it's a plain list of links. */
const toc = document.getElementById('toc'), now = document.getElementById('toc-now');
const narrow = matchMedia('(max-width: 960px)');
const links = new Map([...toc.querySelectorAll('a')].map((a) => [a.hash.slice(1), a]));
const marks = [...links.keys()].map((id) => document.getElementById(id)).filter(Boolean);

const fit = () => { toc.open = !narrow.matches; };
narrow.addEventListener('change', fit);
fit();
toc.querySelector('nav').addEventListener('click', (e) => { if (narrow.matches && e.target.closest('a')) toc.open = false; });
document.addEventListener('keydown', (e) => { if (e.key === 'Escape' && narrow.matches && toc.open) { toc.open = false; toc.querySelector('summary').focus(); } });

const folded = (el) => el.closest('.rest:not([open])');
function reveal() {
  const el = document.getElementById(decodeURIComponent(location.hash.slice(1))), box = el && folded(el);
  if (box) { box.open = true; el.scrollIntoView(); }
}
addEventListener('hashchange', reveal);
reveal();

let current;
function follow() {
  const line = (parseFloat(getComputedStyle(document.documentElement).scrollPaddingTop) || 68) + 24;
  const atEnd = innerHeight + scrollY >= document.documentElement.scrollHeight - 2;
  let here = marks[0];
  for (const el of marks) { if (folded(el)) continue; if (el.getBoundingClientRect().top <= line) here = el; else break; }
  if (atEnd) here = marks.find((el) => el.id === location.hash.slice(1) && !folded(el) && el.getBoundingClientRect().top > 0) || here;
  if (here === current) return;
  current = here;
  const link = links.get(here.id), version = link.closest('li:has(> .ver)'), older = link.closest('.older');
  for (const a of toc.querySelectorAll('[aria-current]')) a.removeAttribute('aria-current');
  for (const li of toc.querySelectorAll('.here')) li.classList.remove('here');
  if (older) older.open = true;
  link.setAttribute('aria-current', 'location');
  version.classList.add('here');
  const name = version.querySelector('.ver').firstChild.textContent;
  now.textContent = link.classList.contains('ver') ? name : `${name}, ${link.textContent}`;
  if (!narrow.matches) {                                   // keep it in sight in its own column, without moving the page
    const box = toc.getBoundingClientRect(), at = link.getBoundingClientRect();
    if (at.top < box.top + 40 || at.bottom > box.bottom - 40) toc.scrollTop += at.top - box.top - box.height / 3;
  }
}
let queued = false;
const later = () => { if (!queued) { queued = true; requestAnimationFrame(() => { queued = false; follow(); }); } };
addEventListener('scroll', later, { passive: true });
addEventListener('resize', later, { passive: true });
follow();
