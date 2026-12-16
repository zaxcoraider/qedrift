/* Hero scene: a 3D isometric ice board built from CSS cubes. It plays the
   solver's real proof for a real pool level; when the last crate lands, the
   engine panel replays a real recorded engine pass (read -> 8 drafts -> prove
   -> pick) and the next level rises out of the ice. */
import {parse, step} from './rules.js';

const $ = id => document.getElementById(id);
const iso = $('iso');
const reduced = matchMedia('(prefers-reduced-motion: reduce)').matches;
const sleep = ms => new Promise(r => setTimeout(r, ms));
let LEVELS = [], idx = 0, alive = true, running = false;

// ---------- building blocks ----------
function cube(cls, h) {
  const c = document.createElement('div');
  c.className = `cube ${cls}`;
  c.style.setProperty('--h', h);
  for (const f of ['t', 'n', 's', 'e', 'w']) {
    const face = document.createElement('i');
    face.className = `f ${f}`;
    c.appendChild(face);
  }
  return c;
}
const at = (el, x, y, z = 0) => { el.style.transform = `translate3d(calc(${x} * var(--c)), calc(${y} * var(--c)), ${z}px)`; };

let L, player, boxes, crateEls = [], playerEl;
function build(level) {
  iso.innerHTML = '';
  L = parse(level.rows);
  player = L.player; boxes = L.boxes.slice();
  iso.style.setProperty('--w', L.w);
  iso.style.setProperty('--hgt', L.h);
  L.tiles.forEach((t, i) => {
    const x = i % L.w, y = Math.floor(i / L.w);
    const delay = `${(x + y) * 35}ms`;
    if (t === '#') {
      const w = cube('wall', 'calc(var(--c) * .82)');
      w.style.setProperty('--d', delay);
      at(w, x, y); iso.appendChild(w);
    } else {
      const f = document.createElement('div');
      f.className = `tile3 ${t === '~' ? 'ice' : t === 'o' ? 'ring' : 'floor'}`;
      f.style.setProperty('--d', delay);
      at(f, x, y); iso.appendChild(f);
    }
  });
  crateEls = boxes.map(b => {
    const c = cube('crate', 'calc(var(--c) * .7)');
    c.dataset.at = b; c.style.setProperty('--d', '420ms');
    at(c, b % L.w, Math.floor(b / L.w)); iso.appendChild(c); return c;
  });
  playerEl = document.createElement('div');
  playerEl.className = 'hero-pawn';
  playerEl.style.setProperty('--d', '480ms');
  playerEl.innerHTML = '<div class="pawn"><span class="head"></span><span class="body"></span></div><span class="shadow"></span>';
  at(playerEl, player % L.w, Math.floor(player / L.w));
  iso.appendChild(playerEl);
  refresh();
}
function refresh() {
  for (const c of crateEls) c.classList.toggle('ok', L.tiles[+c.dataset.at] === 'o');
}
function sync(from, to, slid) {
  if (from !== undefined) {
    const c = crateEls.find(e => +e.dataset.at === from);
    if (c) {
      c.classList.toggle('sliding', slid > 0);
      c.dataset.at = to;
      at(c, to % L.w, Math.floor(to / L.w));
    }
  }
  at(playerEl, player % L.w, Math.floor(player / L.w));
  refresh();
}

// ---------- engine panel ----------
function hudReset() {
  $('hud').classList.remove('done');
  $('hud-title').textContent = 'Player is solving…';
  $('hud-dot').className = 'hud-dot';
  for (const id of ['hud-read', 'hud-prove', 'hud-pick']) $(id).textContent = '—';
  $('hud-drafts').innerHTML = '';
  document.querySelectorAll('#hud-steps li').forEach(li => li.classList.remove('on'));
}
const stepOn = k => document.querySelector(`#hud-steps li[data-k="${k}"]`).classList.add('on');

async function engineReacts(level) {
  const run = level.next_run;
  $('hud-title').textContent = 'Engine reacting';
  $('hud-dot').className = 'hud-dot busy';
  stepOn('read');
  $('hud-read').textContent = `solved in ${level.moves.length} moves, 0 undos → ${run.reason}`;
  await sleep(900);
  stepOn('draft');
  for (const s of run.drafts) {
    const d = document.createElement('span');
    d.className = `dr ${s === 'solvable' ? 'ok' : 'bad'}`;
    $('hud-drafts').appendChild(d);
    await sleep(110);
  }
  await sleep(300);
  stepOn('prove');
  const ok = run.drafts.filter(s => s === 'solvable').length;
  $('hud-prove').textContent = `${ok}/${run.drafts.length} proven solvable`;
  document.querySelectorAll('#hud-drafts .dr').forEach(d => d.classList.add('judged'));
  await sleep(800);
  stepOn('pick');
  $('hud-pick').textContent = `${run.plan}${run.on_target ? ' · on target' : ''}`;
  $('hud-title').textContent = `Next level ready in ${run.seconds}s`;
  $('hud-dot').className = 'hud-dot ok';
  $('hud').classList.add('done');
  await sleep(1300);
}

// ---------- the loop ----------
async function playLevel(level) {
  build(level);
  iso.classList.remove('sink'); void iso.offsetWidth; iso.classList.add('rise');
  hudReset();
  await sleep(1300);
  for (const d of level.moves) {
    if (!alive) return;
    const s = step(L, player, boxes, d);
    if (!s) break;
    player = s.player; boxes = s.boxes;
    s.pushed ? sync(s.from, s.to, s.slid) : sync();
    await sleep(s.slid ? 520 : 300);
  }
  await sleep(500);
  await engineReacts(level);
  iso.classList.remove('rise'); iso.classList.add('sink');
  await sleep(900);
}

async function loop() {
  if (running) return;
  running = true;
  while (alive) {
    await playLevel(LEVELS[idx]);
    idx = (idx + 1) % LEVELS.length;
    while (!alive) await sleep(400);
  }
  running = false;
}

function staticScene() {
  const level = LEVELS[0];
  build(level);
  for (const d of level.moves) { const s = step(L, player, boxes, d); player = s.player; boxes = s.boxes; }
  crateEls.forEach((c, k) => { c.dataset.at = boxes[k]; at(c, boxes[k] % L.w, Math.floor(boxes[k] / L.w)); });
  sync();
  iso.classList.add('rise', 'static');
  const run = level.next_run;
  $('hud-title').textContent = 'Engine pass (replay)';
  $('hud-read').textContent = `solved in ${level.moves.length} moves → ${run.reason}`;
  $('hud-drafts').innerHTML = run.drafts.map(s => `<span class="dr judged ${s === 'solvable' ? 'ok' : 'bad'}"></span>`).join('');
  $('hud-prove').textContent = `${run.drafts.filter(s => s === 'solvable').length}/${run.drafts.length} proven solvable`;
  $('hud-pick').textContent = run.plan;
  document.querySelectorAll('#hud-steps li').forEach(li => li.classList.add('on'));
}

// ---------- snow ----------
function snow() {
  const cv = $('snow'), g = cv.getContext('2d');
  let flakes = [];
  const resize = () => {
    cv.width = cv.clientWidth * devicePixelRatio; cv.height = cv.clientHeight * devicePixelRatio;
    flakes = Array.from({length: 70}, () => ({x: Math.random() * cv.width, y: Math.random() * cv.height,
      r: (Math.random() * 1.6 + .4) * devicePixelRatio, v: Math.random() * .5 + .2, w: Math.random() * .6 - .3}));
  };
  resize(); addEventListener('resize', resize);
  const tick = () => {
    if (alive) {
      g.clearRect(0, 0, cv.width, cv.height);
      g.fillStyle = 'rgba(220,240,255,.55)';
      for (const f of flakes) {
        f.y += f.v * devicePixelRatio; f.x += f.w;
        if (f.y > cv.height) { f.y = -4; f.x = Math.random() * cv.width; }
        g.beginPath(); g.arc(f.x, f.y, f.r, 0, Math.PI * 2); g.fill();
      }
    }
    requestAnimationFrame(tick);
  };
  tick();
}

// ---------- start: only animate while visible ----------
fetch('hero-levels.json').then(r => r.json()).then(levels => {
  LEVELS = levels;
  if (reduced) { staticScene(); return; }
  snow();
  const scene = document.querySelector('.hero-scene');
  new IntersectionObserver(([e]) => { alive = e.isIntersecting && !document.hidden; if (alive) loop(); }, {threshold: .15}).observe(scene);
  document.addEventListener('visibilitychange', () => { alive = !document.hidden; if (alive) loop(); });
  loop();
}).catch(() => {});
