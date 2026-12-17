import {parse, step, won, isDeadCorner, DIRS} from './rules.js';

const $ = id => document.getElementById(id);
const board = $('board');
const WORD = {u: 'up', d: 'down', l: 'left', r: 'right'};

let L, player, boxes, history, levelData, levelNo = 0;
let log, startT, lastT, busy = false, crateEls = [], playerEl;

// ---------- play log (what the engine reads) ----------
function newLog() {
  return {moves: 0, undos: 0, restarts: 0, undos_after_slide: 0, dead_corners: 0,
          longest_pause: 0, recent: []};
}
function note(text) {
  const now = performance.now();
  log.longest_pause = Math.max(log.longest_pause, (now - lastT) / 1000);
  if ((now - lastT) / 1000 > 8) log.recent.push(`wait ${Math.round((now - lastT) / 1000)}s`);
  lastT = now;
  log.recent.push(text);
  if (log.recent.length > 12) log.recent.shift();
}

// ---------- drawing ----------
function cellPos(i) { return [i % L.w, Math.floor(i / L.w)]; }
function place(el, i) {
  const [x, y] = cellPos(i);
  el.style.transform = `translate(calc(${x} * var(--cell)), calc(${y} * var(--cell)))`;
}
function draw() {
  board.innerHTML = '';
  board.style.width = `calc(${L.w} * var(--cell))`;
  board.style.height = `calc(${L.h} * var(--cell))`;
  const kind = {'#': 'wall', '.': 'floor', '~': 'ice', 'o': 'target'};
  L.tiles.forEach((t, i) => {
    const d = document.createElement('div');
    d.className = `tile ${kind[t]}`;
    const [x, y] = cellPos(i);
    d.style.left = `calc(${x} * var(--cell))`; d.style.top = `calc(${y} * var(--cell))`;
    board.appendChild(d);
  });
  crateEls = boxes.map(b => { const e = document.createElement('div'); e.className = 'piece crate'; place(e, b); board.appendChild(e); e.dataset.at = b; return e; });
  playerEl = document.createElement('div'); playerEl.className = 'piece player'; place(playerEl, player); board.appendChild(playerEl);
  refresh();
}
function refresh() {
  for (const e of crateEls) e.classList.toggle('ok', L.tiles[+e.dataset.at] === 'o');
  $('moves').textContent = `${log.moves} moves`;
}
function syncPieces(slideFrom, slideTo, slid) {
  // move crate elements to match `boxes` (only one crate changes per push)
  if (slideFrom !== undefined) {
    const e = crateEls.find(c => +c.dataset.at === slideFrom);
    if (e) { e.classList.toggle('slide', slid > 0); e.dataset.at = slideTo; place(e, slideTo); }
  } else {
    crateEls.forEach((e, k) => { e.classList.remove('slide'); e.dataset.at = boxes[k]; place(e, boxes[k]); });
  }
  place(playerEl, player);
  refresh();
}

// ---------- moves ----------
function move(d) {
  if (busy || !$('intro').classList.contains('hidden')) return;
  const s = step(L, player, boxes, d);
  if (!s) { board.classList.remove('shake'); void board.offsetWidth; board.classList.add('shake'); return; }
  history.push({player, boxes, slid: s.slid, pushed: s.pushed});
  player = s.player; boxes = s.boxes; log.moves++;
  if (s.pushed) {
    let t = `push ${WORD[d]}`;
    if (s.slid) t += ` (crate slid ${s.slid} on ice)`;
    if (isDeadCorner(L, s.to)) { log.dead_corners++; t += ' into a dead corner'; }
    note(t);
    syncPieces(s.from, s.to, s.slid);
  } else { note(`move ${WORD[d]}`); syncPieces(); }
  if (won(L, boxes)) setTimeout(finish, 380, true);
}
function undo() {
  if (busy || !history.length) return;
  const h = history.pop();
  player = h.player; boxes = h.boxes; log.undos++;
  if (h.slid) log.undos_after_slide++;
  note('undo'); syncPieces();
}
function restart() {
  if (busy) return;
  const first = history[0];
  if (!first) return;
  player = first.player; boxes = first.boxes; history = []; log.restarts++;
  note('restart'); syncPieces();
}

// ---------- level flow ----------
function load(data) {
  levelData = data; levelNo++;
  L = parse(data.level); player = L.player; boxes = L.boxes.slice(); history = [];
  log = newLog(); startT = lastT = performance.now();
  $('lvl').textContent = `Level ${levelNo}`;
  $('diff').textContent = data.plan?.difficulty || 'easy';
  $('par').textContent = `proof route ${data.proof.moves.length} moves`;
  showPanel(data);
  draw();
}

function pct(x) { return Math.round(x * 100); }
function showPanel(d) {
  const r = d.plan?.reading || {};
  if ('frustrated' in r) {
    const bar = (name, v, hot) => `<div class="bar ${hot && v > .6 ? 'hot' : ''}"><div class="lbl"><span>${name}</span><span>${pct(v)}%</span></div><div class="track"><div class="fill" style="width:${pct(v)}%"></div></div></div>`;
    $('reading').classList.remove('muted');
    $('reading').innerHTML = bar('Frustrated', r.frustrated, true) + bar('About to quit', r.about_to_quit, true) +
      `<div style="margin-top:8px"><span class="chip">trouble: ${r.trouble}</span>${r.too_easy ? '<span class="chip">too easy</span>' : ''}</div>` +
      `<div class="muted" style="font-size:12px;margin-top:6px">Read by Rune from your play log</div>`;
  } else if (r.facts_only) {
    $('reading').classList.remove('muted');
    $('reading').innerHTML = `<span class="chip">facts only</span>${r.too_easy ? '<span class="chip">too easy</span>' : ''}` +
      `<div class="muted" style="font-size:12px;margin-top:6px">Rune is unavailable right now — planned from your play facts (solved, undos, time)</div>`;
  }
  $('why').classList.remove('muted');
  $('why').innerHTML = `<b>${d.plan?.difficulty}</b> · ${d.plan?.focus}<div class="muted">${d.plan?.reason || ''}</div>`;
  const t = d.tally || {};
  const src = d.source === 'trained-model'
    ? `Designed by our trained model. <span class="chip good">${t.solvable || 0}/${d.candidates} drafts passed the solver</span>`
    : `Made by the solver-backed generator${d.candidates ? ` (model drafts: ${t.solvable || 0}/${d.candidates} passed)` : ''}.`;
  $('proofbox').classList.remove('muted');
  showDrafts(d);
  $('proofbox').innerHTML = `<span class="chip good">✓ solvable</span> in ${d.proof.pushes} pushes, ${d.proof.moves.length} moves.<div class="muted" style="margin-top:6px">${src}</div>`;
}

const COLORS = {'#': '#4f97cf', '.': '#0d2034', '~': '#9fe6fa', 'o': '#f2b24b', 'P': '#eaf4fb', '+': '#eaf4fb', 'p': '#eaf4fb',
                'B': '#e48a4c', '*': '#7fddaa', 'b': '#e48a4c', ' ': '#0d2034'};
const LABEL = {solvable: '✓ solvable', unsolvable: '✗ unsolvable', invalid: '✗ broken', no_level: '✗ no level',
               too_hard_to_check: '? too big', api_error: '✗ error'};
export function thumb(rows) {
  const c = document.createElement('canvas');
  if (!rows) { c.width = c.height = 8; return c; }
  const h = rows.length, w = Math.max(...rows.map(r => r.length)), k = 8;
  c.width = w * k; c.height = h * k;
  const g = c.getContext('2d');
  g.fillStyle = '#081626'; g.fillRect(0, 0, c.width, c.height);
  rows.forEach((r, y) => [...r].forEach((ch, x) => {
    g.fillStyle = COLORS[ch] || '#0d2034'; g.fillRect(x * k + .5, y * k + .5, k - 1, k - 1);
    if (ch === '#') { g.fillStyle = '#cdeeff66'; g.fillRect(x * k + .5, y * k + .5, k - 1, 1); }
  }));
  return c;
}
function showDrafts(d) {
  const box = $('drafts'); box.innerHTML = '';
  $('drafts-h').classList.toggle('hidden', !d.drafts);
  if (!d.drafts) return;
  const chosen = d.source === 'trained-model' ? d.level.join('\n') : null;
  for (const dr of d.drafts) {
    const el = document.createElement('div');
    const isChosen = chosen && dr.rows && dr.rows.join('\n') === chosen;
    el.className = `draft ${dr.status === 'solvable' ? 'pass' : 'fail'} ${isChosen ? 'chosen' : ''}`;
    el.title = dr.error || (dr.status === 'solvable' ? `${dr.pushes} pushes` : dr.status);
    el.appendChild(thumb(dr.rows));
    el.appendChild(document.createTextNode(isChosen ? '★ chosen' : (LABEL[dr.status] || dr.status)));
    box.appendChild(el);
  }
}

async function fetchLevel(body) {
  const r = await fetch('/api/level', {method: 'POST', headers: {'Content-Type': 'application/json'}, body: JSON.stringify(body)});
  const j = await r.json();
  if (!r.ok || !j.level) throw new Error(j.detail || 'no level');
  return j;
}

async function finish(solved) {
  if (busy) return;
  busy = true;
  const secs = (performance.now() - startT) / 1000;
  const payload = {...log, difficulty: levelData.plan?.difficulty || 'easy', par_moves: levelData.proof.moves.length,
                   seconds: Math.round(secs), solved, gave_up: !solved};
  $('ov-title').textContent = solved ? `Solved in ${log.moves} moves` : 'Skipped';
  $('ov-body').textContent = 'Reading how that went and designing your next level…';
  $('overlay').classList.remove('hidden');
  try {
    const next = await fetchLevel({log: payload});
    $('overlay').classList.add('hidden');
    load(next);
  } catch (e) {
    $('ov-body').textContent = `Could not get a level: ${e.message}. Retrying…`;
    setTimeout(() => { busy = false; finish(solved); }, 2000);
    return;
  }
  busy = false;
}

async function showProof() {
  if (busy) return;
  busy = true;
  player = L.player; boxes = L.boxes.slice(); history = []; syncPieces();
  for (const d of levelData.proof.moves) {
    await new Promise(r => setTimeout(r, 170));
    const s = step(L, player, boxes, d);
    player = s.player; boxes = s.boxes;
    s.pushed ? syncPieces(s.from, s.to, s.slid) : syncPieces();
  }
  await new Promise(r => setTimeout(r, 700));
  player = L.player; boxes = L.boxes.slice(); syncPieces();
  log.recent.push('watched the solution');
  busy = false;
}

// ---------- input ----------
const KEYS = {ArrowUp: 'u', ArrowDown: 'd', ArrowLeft: 'l', ArrowRight: 'r', w: 'u', s: 'd', a: 'l', d: 'r'};
addEventListener('keydown', e => {
  if ($('game').classList.contains('hidden')) return;   // not on the game screen
  if (KEYS[e.key]) { e.preventDefault(); move(KEYS[e.key]); }
  else if (e.key === 'z' || e.key === 'Z') undo();
  else if (e.key === 'r' || e.key === 'R') restart();
});
let touch;
board.addEventListener('touchstart', e => { touch = e.touches[0]; }, {passive: true});
board.addEventListener('touchend', e => {
  const t = e.changedTouches[0], dx = t.clientX - touch.clientX, dy = t.clientY - touch.clientY;
  if (Math.max(Math.abs(dx), Math.abs(dy)) > 24) move(Math.abs(dx) > Math.abs(dy) ? (dx > 0 ? 'r' : 'l') : (dy > 0 ? 'd' : 'u'));
});

let started = false;
export function startIce() {
  if (started) return;
  started = true;
  document.querySelectorAll('.pad button').forEach(b => b.onclick = () => move(b.dataset.d));
  $('undo').onclick = undo; $('restart').onclick = restart;
  $('skip').onclick = () => finish(false);
  $('proof').onclick = showProof;
  if (!localStorage.getItem('qd-intro')) $('intro').classList.remove('hidden');
  $('start').onclick = () => { localStorage.setItem('qd-intro', '1'); $('intro').classList.add('hidden'); };
  fetchLevel({}).then(load).catch(e => { board.textContent = `Could not load: ${e.message}`; });
}
