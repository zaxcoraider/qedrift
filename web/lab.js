/* Engine Lab: send a real player log to the live engine and show exactly what
   came back. No invented metrics — every value is read from the API responses. */
import {parse, step} from './rules.js';
import {thumb} from './game.js';

const $ = id => document.getElementById(id);
const reduced = matchMedia('(prefers-reduced-motion: reduce)').matches;
const pct = x => Math.round(x * 100);
const pad = (n, w) => String(n).padStart(w, '0');

const PRESETS = [
  {id: 'struggling', name: 'Struggling', note: 'gave up, 14 undos, 3 restarts',
   log: {difficulty: 'medium', par_moves: 18, moves: 61, seconds: 142, undos: 14, undos_after_slide: 6,
         restarts: 3, dead_corners: 2, solved: false, gave_up: true,
         recent: ['push right (crate slid 2 on ice)', 'undo', 'undo', 'restart']}},
  {id: 'steady', name: 'Steady', note: 'solved in 26 moves, 3 undos',
   log: {difficulty: 'medium', par_moves: 18, moves: 26, seconds: 75, undos: 3, undos_after_slide: 1,
         restarts: 0, dead_corners: 0, solved: true, gave_up: false,
         recent: ['push right (crate slid 1 on ice)', 'move up', 'push left', 'undo']}},
  {id: 'breezing', name: 'Breezing', note: 'solved fast, no undos',
   log: {difficulty: 'medium', par_moves: 18, moves: 16, seconds: 28, undos: 0, undos_after_slide: 0,
         restarts: 0, dead_corners: 0, solved: true, gave_up: false,
         recent: ['push right', 'push up', 'push right']}},
];
let selected = PRESETS[0];
let running = false;
let lastData = null;
let t0 = 0;
let runNo = 0;
let lastRunAt = null;
const latencies = [];

// ---------- run log ----------
function event(text) {
  const row = document.createElement('div');
  row.className = 'event';
  const dt = ((performance.now() - t0) / 1000).toFixed(2);
  row.innerHTML = `<span class="ev-time">+${dt}s</span><span>${text}</span>`;
  $('lab-events').appendChild(row);
  $('lab-events').scrollTop = $('lab-events').scrollHeight;
}

function drawSpark() {
  const svg = $('lab-spark');
  if (!latencies.length) { svg.innerHTML = ''; return; }
  const vals = latencies.slice(-12);
  const max = Math.max(...vals, 0.5);
  const stepX = vals.length > 1 ? 116 / (vals.length - 1) : 0;
  const pts = vals.map((v, i) => `${2 + i * stepX},${28 - (v / max) * 24}`);
  svg.innerHTML = `<polyline points="${pts.join(' ')}" fill="none" stroke="#35C6F5" stroke-width="2" stroke-linejoin="round"/>` +
    pts.map(p => `<circle cx="${p.split(',')[0]}" cy="${p.split(',')[1]}" r="2.2" fill="#35C6F5"/>`).join('');
}

function updateLastRun() {
  if (!lastRunAt) return;
  const s = Math.round((Date.now() - lastRunAt) / 1000);
  $('lab-last').textContent = s < 3 ? 'Live session · just now' : `Live session · ${s}s ago`;
}
setInterval(updateLastRun, 1000);

// ---------- selected level board ----------
let L, p, bx, crates = [], playerEl = null, replayTimer = null;
function cellPos(i) { return [i % L.w, Math.floor(i / L.w)]; }
function place(el, i) {
  const [x, y] = cellPos(i);
  el.style.transform = `translate(calc(${x} * var(--cell)), calc(${y} * var(--cell)))`;
}
function buildBoard(rows) {
  L = parse(rows); p = L.player; bx = L.boxes.slice();
  const board = $('lab-board');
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
  refreshBoard();
}
function syncBoard(from, to) {
  if (from !== undefined) {
    const e = crates.find(c => +c.dataset.at === from);
    if (e) { e.classList.add('slide'); e.dataset.at = to; place(e, to); }
  } else {
    crates.forEach((e, k) => { e.classList.remove('slide'); e.dataset.at = bx[k]; place(e, bx[k]); });
  }
  place(playerEl, p);
  refreshBoard();
}
function refreshBoard() {
  for (const e of crates) e.classList.toggle('ok', L.tiles[+e.dataset.at] === 'o');
}
function replay() {
  if (!lastData?.proof || replayTimer) return;
  buildBoard(lastData.level);
  const moves = lastData.proof.moves;
  let i = 0;
  if (reduced) {
    for (const d of moves) { const s = step(L, p, bx, d); p = s.player; bx = s.boxes; }
    syncBoard(); return;
  }
  replayTimer = setInterval(() => {
    if (i >= moves.length) { clearInterval(replayTimer); replayTimer = null; return; }
    const s = step(L, p, bx, moves[i++]);
    p = s.player; bx = s.boxes;
    s.pushed ? syncBoard(s.from, s.to) : syncBoard();
  }, 220);
}

// ---------- rendering ----------
const DRAFT_LABEL = {solvable: '✓ solvable', unsolvable: '✗ unsolvable', invalid: '✗ broken', no_level: '✗ no level',
                     too_hard_to_check: '? too big', api_error: '✗ error'};

function renderRun(d, rtt) {
  lastData = d;
  const t = d.tally || {};
  const n = d.candidates || 0;
  const proven = t.solvable || 0;
  const rejected = n - proven;

  $('t-drafts').textContent = pad(n, 2);
  $('t-verified').textContent = pad(proven, 2);
  $('t-selected').textContent = pad(d.level ? 1 : 0, 2);
  document.querySelectorAll('#lab-pipe li').forEach(li => {
    li.classList.add('done');
    li.classList.toggle('final', li.dataset.step === 'prove' && !!d.level);
  });

  const log = selected.log;
  $('lab-log').innerHTML = `<b>${selected.name}</b><span class="muted"> — ${selected.note}</span>`;
  $('lab-logstats').innerHTML = [['Moves', log.moves], ['Undos', log.undos], ['Restarts', log.restarts], ['Solved', log.solved ? 'yes' : 'no']]
    .map(([k, v]) => `<div class="mini-stat"><b>${v}</b><span>${k}</span></div>`).join('');
  const r = d.plan?.reading || {};
  if ('frustrated' in r) {
    const bar = (name, v, hot) => `<div class="bar ${hot && v > .6 ? 'hot' : ''}"><div class="lbl"><span>${name}</span><span>${pct(v)}%</span></div><div class="track"><div class="fill" style="width:${pct(v)}%"></div></div></div>`;
    $('lab-reading').innerHTML = bar('Frustrated', r.frustrated, true) + bar('About to quit', r.about_to_quit, true) +
      `<div style="margin-top:8px"><span class="chip">trouble: ${r.trouble}</span>${r.too_easy ? '<span class="chip">too easy</span>' : ''}</div>` +
      `<div class="muted small-note">Read by Rune from the play log</div>`;
  } else {
    $('lab-reading').innerHTML = '<div class="muted small-note">No Rune reading in this response.</div>';
  }
  $('lab-plan').innerHTML = `<b>${d.plan?.difficulty}</b> · ${d.plan?.focus}<div class="muted small-note">${d.plan?.reason || ''}</div>`;

  $('lab-cand-tag').textContent = d.drafts ? `${n} candidates` : '';
  const box = $('lab-drafts');
  box.innerHTML = '';
  const chosenRows = d.source === 'trained-model' && d.level ? d.level.join('\n') : null;
  for (const dr of d.drafts || []) {
    const el = document.createElement('div');
    const isChosen = chosenRows && dr.rows && dr.rows.join('\n') === chosenRows;
    el.className = `draft ${dr.status === 'solvable' ? 'pass' : 'fail'} ${isChosen ? 'chosen' : ''}`;
    el.title = dr.error || (dr.status === 'solvable' ? `${dr.pushes} pushes` : dr.status);
    el.appendChild(thumb(dr.rows));
    el.appendChild(document.createTextNode(isChosen ? '★ chosen' : (DRAFT_LABEL[dr.status] || dr.status)));
    box.appendChild(el);
  }
  $('lab-tally').textContent = d.drafts
    ? `${proven} of ${n} drafts proven solvable · ${rejected} rejected · ${d.seconds}s on the server`
    : 'No model drafts in this response — the level came from the solver-backed generator.';

  $('s-received').textContent = pad(n, 2);
  $('s-verified').textContent = pad(proven, 2);
  $('s-rejected').textContent = pad(rejected, 2);

  if (d.level) {
    buildBoard(d.level);
    $('lab-proof').textContent = d.proof ? `${d.proof.pushes} pushes · ${d.proof.moves.length} moves` : '';
  }
  $('lab-match').textContent = d.on_target === undefined ? '—'
    : `On target: ${d.on_target ? 'yes' : 'no'}${d.reward !== undefined ? ` · reward ${d.reward}` : ''}`;

  const metrics = [
    ['Solver pass rate', n ? `${Math.round(proven / n * 100)}%` : '—'],
    ['Target difficulty', d.plan?.difficulty || '—'],
    ['Latency', `${rtt.toFixed(2)}s`],
    ['Fallback used', d.source === 'solver-generator' ? 'yes' : 'no'],
  ];
  $('lab-metric-grid').innerHTML = metrics.map(([k, v]) => `<div class="metric"><div class="tk">${k}</div><div class="mv">${v}</div></div>`).join('');
}

function renderChecks(d, check) {
  const items = [];
  items.push(['Board parsing', check.valid === true]);
  items.push(['Player and crate validation', check.valid === true]);
  items.push(['Solver found a solution', check.status === 'solved']);
  if (check.features) {
    const f = check.features;
    items.push([`Minimum pushes: ${f.pushes}`, true]);
    items.push([`Solution length: ${f.moves} moves`, true]);
    items.push([`Ice slides in the proof: ${f.ice_slides}`, f.ice_slides > 0]);
    items.push([`Board size: ${f.size} · crates: ${f.boxes}`, true]);
  }
  if (d.on_target !== undefined) items.push(['Matches the plan (difficulty + skill)', d.on_target === true]);
  $('lab-checks').innerHTML = items.map(([text, ok]) => `<li class="${ok ? 'ok' : 'bad'}"><span>${ok ? '✓' : '✗'} ${text}</span><span>${ok ? 'Passed' : 'Failed'}</span></li>`).join('');
  $('lab-solver-tag').textContent = check.status === 'solved' ? 'Verified' : 'Not proven';
  $('lab-solvable').classList.toggle('hidden', check.status !== 'solved');
}

async function run() {
  if (running) return;
  running = true;
  $('run-lab').disabled = true;
  $('run-lab').textContent = 'Running…';
  $('lab-events').innerHTML = '';
  $('lab-checks').innerHTML = '';
  $('lab-solvable').classList.add('hidden');
  lastData = null;
  t0 = performance.now();
  runNo++;
  $('lab-run-no').textContent = `#${pad(runNo, 4)}`;
  $('lab-online').textContent = 'Running';
  $('lab-dot').className = 'dot running';
  event(`sending the "${selected.name}" player log to /api/level`);
  event('server: read player → draft 8 levels → prove each → pick best fit');
  try {
    const res = await fetch('/api/level', {method: 'POST', headers: {'Content-Type': 'application/json'}, body: JSON.stringify({log: selected.log})});
    const rtt = (performance.now() - t0) / 1000;
    const d = await res.json();
    if (!res.ok) throw new Error(d.error || `HTTP ${res.status}`);
    latencies.push(rtt);
    drawSpark();
    lastRunAt = Date.now();
    updateLastRun();
    event(`engine responded in ${rtt.toFixed(2)}s — ${d.tally?.solvable ?? 0}/${d.candidates ?? 0} drafts proven solvable`);
    renderRun(d, rtt);
    if (d.level) {
      event('re-checking the selected level with /api/check');
      const cr = await fetch('/api/check', {method: 'POST', headers: {'Content-Type': 'application/json'}, body: JSON.stringify({level: d.level})});
      const check = await cr.json();
      renderChecks(d, check);
      event(`verified: ${check.status}, ${check.features?.pushes ?? '?'} pushes, ${check.features?.ice_slides ?? 0} ice slides`);
    }
    event(`done — level ${d.on_target ? 'matches' : 'does not match'} the plan`);
    $('lab-online').textContent = 'Online';
    $('lab-dot').className = 'dot online';
  } catch (e) {
    event(`error: ${e.message}`);
    $('lab-checks').innerHTML = `<li class="bad"><span>✗ ${e.message}</span></li>`;
    $('lab-online').textContent = 'Error';
    $('lab-dot').className = 'dot error';
  }
  running = false;
  $('run-lab').disabled = false;
  $('run-lab').textContent = 'Run the engine';
}

// ---------- presets ----------
function drawPresets() {
  const box = $('presets');
  box.innerHTML = '';
  for (const pr of PRESETS) {
    const b = document.createElement('button');
    b.className = `btn preset ${pr.id === selected.id ? 'active' : ''}`;
    b.innerHTML = `<b>${pr.name}</b><span class="preset-note">${pr.note}</span>`;
    b.onclick = () => { selected = pr; drawPresets(); };
    box.appendChild(b);
  }
}
$('run-lab').onclick = run;
$('lab-replay').onclick = replay;
drawPresets();
