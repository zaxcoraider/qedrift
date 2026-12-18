/* Landing page: hash routing (#/ = home, #/ice = game) and a real level that
   plays its own solver proof once. The demo level and its proof come from the
   Python solver (4 pushes, 9 moves). */
import {parse, step} from './rules.js';
import {startIce} from './game.js';
import {startMath} from './math.js';
import {startGame} from './games.js';
import {startCreate} from './create.js';

const $ = id => document.getElementById(id);
const reduced = matchMedia('(prefers-reduced-motion: reduce)').matches;

// ---------- routing ----------
export function route() {
  const hash = location.hash;
  const ice = hash === '#/ice';
  const math = hash === '#/math';
  const lab = hash === '#/lab';
  const create = hash === '#/create';
  const NEW = ['lights', 'sudoku', 'maze', 'ladder', 'mitosis', 'vialfall'];
  let g2 = null, playOpts = null, customMath = null;
  if (hash.startsWith('#/play?')) {
    const q = new URLSearchParams(hash.slice(7));
    const g = q.get('game');
    let cfg = {};
    try { cfg = JSON.parse(q.get('cfg') || '{}'); } catch {}
    const opts = {name: q.get('name') || '', color: q.get('color') || '', config: cfg};
    if (g === 'math') customMath = opts;
    else if (NEW.includes(g)) { g2 = g; playOpts = opts; }
  } else if (NEW.includes(hash.slice(2))) g2 = hash.slice(2);
  const showMath = math || !!customMath;
  $('home').classList.toggle('hidden', ice || showMath || !!g2 || create);
  $('game').classList.toggle('hidden', !ice);
  $('math').classList.toggle('hidden', !showMath);
  $('game2').classList.toggle('hidden', !g2);
  $('create').classList.toggle('hidden', !create);
  $('nav-home').classList.toggle('active', !ice && !showMath && !lab && !g2 && !create);
  $('nav-lab').classList.toggle('active', lab);
  $('nav-play').classList.toggle('active', ice || showMath || !!g2);
  $('nav-create').classList.toggle('active', create);
  if (ice) { window.scrollTo(0, 0); startIce(); }
  else if (showMath) { window.scrollTo(0, 0); startMath(customMath); }
  else if (g2) { window.scrollTo(0, 0); startGame(g2, playOpts); }
  else if (create) { window.scrollTo(0, 0); startCreate(); }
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
