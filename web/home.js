/* Landing page: hash routing (#/ = home, #/ice = game) and a real level that
   plays its own solver proof once. The demo level and its proof come from the
   Python solver (4 pushes, 9 moves). */
import {parse, step} from './rules.js';
import {startIce} from './game.js';
import {startMath} from './math.js';
import {startGame} from './games.js';

const $ = id => document.getElementById(id);
const reduced = matchMedia('(prefers-reduced-motion: reduce)').matches;

// ---------- routing ----------
export function route() {
  const ice = location.hash === '#/ice';
  const math = location.hash === '#/math';
  const lab = location.hash === '#/lab';
  const NEW = ['lights', 'sudoku', 'maze', 'ladder'];
  const g2 = NEW.includes(location.hash.slice(2)) ? location.hash.slice(2) : null;
  $('home').classList.toggle('hidden', ice || math || !!g2);
  $('game').classList.toggle('hidden', !ice);
  $('math').classList.toggle('hidden', !math);
  $('game2').classList.toggle('hidden', !g2);
  $('nav-home').classList.toggle('active', !ice && !math && !lab);
  $('nav-lab').classList.toggle('active', lab);
  $('nav-play').classList.toggle('active', ice || math || !!g2);
  if (ice) { window.scrollTo(0, 0); startIce(); }
  else if (math) { window.scrollTo(0, 0); startMath(); }
  else if (g2) { window.scrollTo(0, 0); startGame(g2); }
  else if (lab) requestAnimationFrame(() => $('dash').scrollIntoView({behavior: reduced ? 'auto' : 'smooth'}));
}
addEventListener('hashchange', route);
document.querySelectorAll('[data-game]').forEach(el => el.onclick = () => { location.hash = `#/${el.dataset.game}`; });
route();

// ---------- self-playing proof board ----------
const DEMO = {
  rows: ['#######', '#.....#', '#P....#', '#..B..#', '#.....#', '#~~~..#', '#....o#', '#######'],
  moves: 'rrdddldrr',
};
const board = $('mini');
let L, p, bx, crates = [], playerEl = null, timer = null, idx = 0;

function cellPos(i) { return [i % L.w, Math.floor(i / L.w)]; }
function place(el, i) {
  const [x, y] = cellPos(i);
  el.style.transform = `translate(calc(${x} * var(--cell)), calc(${y} * var(--cell)))`;
}
function build() {
  L = parse(DEMO.rows); p = L.player; bx = L.boxes.slice(); idx = 0;
  board.innerHTML = '';
  board.style.width = `calc(${L.w} * var(--cell))`;
  board.style.height = `calc(${L.h} * var(--cell))`;
  const kind = {'#': 'wall', '.': 'floor', '~': 'ice', 'o': 'target'};
  L.tiles.forEach((t, i) => {
    const d = document.createElement('div');
    d.className = `tile ${kind[t]}`;
    d.style.left = `calc(${cellPos(i)[0]} * var(--cell))`;
    d.style.top = `calc(${cellPos(i)[1]} * var(--cell))`;
    board.appendChild(d);
  });
  crates = bx.map(b => {
    const e = document.createElement('div');
    e.className = 'piece crate'; place(e, b); e.dataset.at = b; board.appendChild(e); return e;
  });
  playerEl = document.createElement('div');
  playerEl.className = 'piece player'; place(playerEl, p); board.appendChild(playerEl);
}
function sync(from, to) {
  if (from !== undefined) {
    const e = crates.find(c => +c.dataset.at === from);
    if (e) { e.classList.add('slide'); e.dataset.at = to; place(e, to); }
  } else {
    crates.forEach((e, k) => { e.classList.remove('slide'); e.dataset.at = bx[k]; place(e, bx[k]); });
  }
  for (const e of crates) e.classList.toggle('ok', L.tiles[+e.dataset.at] === 'o');
  place(playerEl, p);
}
function run() {
  if (timer) clearInterval(timer);
  build();
  if (reduced) {
    for (const d of DEMO.moves) { const s = step(L, p, bx, d); p = s.player; bx = s.boxes; }
    sync(); return;
  }
  timer = setInterval(() => {
    if (idx >= DEMO.moves.length) { clearInterval(timer); timer = null; return; }
    const s = step(L, p, bx, DEMO.moves[idx++]);
    p = s.player; bx = s.boxes;
    s.pushed ? sync(s.from, s.to) : sync();
  }, 300);
}
$('mini-replay').onclick = run;
run();
