// Усе на сторінці читається й без цього файла: він додає повзунок, велику кнопку ролика й «Етап 5 з 9» у меню.
document.documentElement.classList.add('js');
const $ = id => document.getElementById(id);

const rng = $('rng'), stage = $('stage');
const slide = () => {
  stage.style.setProperty('--x', rng.value + '%');
  rng.setAttribute('aria-valuetext', rng.value > 95 ? 'Було: порожній квадрат і Ѓ' : rng.value < 5 ? 'Стало: Ї та Ґ' : `Видно ${rng.value}% старого шрифту`);
};
rng.oninput = slide; slide();

const film = $('film'), play = $('play');
film.controls = false; play.hidden = false;
const start = () => { play.hidden = true; film.controls = true; };
play.onclick = () => { start(); film.play(); film.focus(); };
film.onplay = start;

const proc = $('nav-process'), label = proc.firstElementChild, links = [...document.querySelectorAll('.top nav a[href^="#"]')], rail = [...document.querySelectorAll('.rail a')];
const places = [...document.querySelectorAll('#games,#process,.ch,#human,#principles')];
const where = () => {
  const y = innerHeight * .4;
  const at = places.findLast(p => p.getBoundingClientRect().top < y && p.getBoundingClientRect().bottom > 0);
  const n = at && at.classList.contains('ch') ? at.id.slice(1) : 0;
  const text = n ? `Етап ${n} з 9` : 'Етапи', href = at ? '#' + (n ? 'process' : at.id) : '';
  if (label.textContent !== text) label.textContent = text;
  const mark = (list, h) => list.forEach(a => a.getAttribute('href') === h ? a.setAttribute('aria-current', 'true') : a.removeAttribute('aria-current'));
  mark(links, href); mark(rail, at ? '#' + at.id : '');
};
let wait = 0;
addEventListener('scroll', () => { wait ||= requestAnimationFrame(() => { wait = 0; where(); }); }, { passive: true });
where();

// Коліщатко миші рухає сторінку плавно. Тачпад, масштаб (Ctrl) і вимкнені в системі анімації лишаються як є.
const calm = matchMedia('(prefers-reduced-motion:reduce)');
let goal = 0, pos = 0, last = 0, run = 0;
const glide = now => {
  const dt = Math.min(now - last, 50); last = now;
  if (Math.abs(scrollY - pos) > 3) { run = 0; return; } // сторінку вже веде хтось інший: клавіші, смуга, посилання
  pos += (goal - pos) * (1 - Math.exp(-dt / 85));
  if (Math.abs(goal - pos) < .6) { pos = goal; run = 0; } else run = requestAnimationFrame(glide);
  scrollTo({ top: pos, behavior: 'instant' });
};
addEventListener('wheel', e => {
  const step = Math.abs(e.wheelDeltaY || 0);
  if (calm.matches || e.ctrlKey || e.shiftKey || e.deltaX || step < 120 || step % 120) return;
  e.preventDefault();
  if (!run) { pos = goal = scrollY; last = performance.now(); }
  goal = Math.max(0, Math.min(document.documentElement.scrollHeight - innerHeight, goal + (e.deltaMode ? e.deltaY * 40 : e.deltaY)));
  run ||= requestAnimationFrame(glide);
}, { passive: false });

// Меню на телефоні: той самий зміст, що праворуч на великому екрані.
const menu = $('menu'), box = $('rail');
menu.hidden = false;
const toggle = on => { box.classList.toggle('open', on); menu.setAttribute('aria-expanded', on); };
menu.onclick = () => toggle(!box.classList.contains('open'));
addEventListener('click', e => { if (!menu.contains(e.target) && (e.target.closest('.rail a') || !box.contains(e.target))) toggle(false); });
addEventListener('keydown', e => { if (e.key === 'Escape' && box.classList.contains('open')) { toggle(false); menu.focus(); } });
