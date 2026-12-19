/* The menu button on phones, and a solid bar once the page has scrolled. Shared by the home and models pages. */
const nav = document.getElementById('nav'), menuBtn = document.getElementById('menu-btn');
const setMenu = (open) => { nav.classList.toggle('open', open); menuBtn.setAttribute('aria-expanded', String(open)); };
menuBtn.addEventListener('click', () => setMenu(!nav.classList.contains('open')));
document.getElementById('nav-links').addEventListener('click', (e) => { if (e.target.closest('a')) setMenu(false); });
document.addEventListener('keydown', (e) => { if (e.key === 'Escape' && nav.classList.contains('open')) { setMenu(false); menuBtn.focus(); } });
const solid = () => nav.classList.toggle('solid', scrollY > 24);
addEventListener('scroll', solid, { passive: true });
solid();
