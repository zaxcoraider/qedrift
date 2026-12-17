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
const session = {runs: 0, drafts: 0, proven: 0, onTarget: 0, fallback: 0};
const BANDS = {easy: [2, 3], medium: [4, 7], hard: [8, 14]};

// ---------- run log ----------
function event(actor, text, ok = true) {
  const row = document.createElement('div');
  row.className = 'event';
  const now = new Date();
  const clock = now.toTimeString().slice(0, 8);
  row.innerHTML = `<span class="ev-dot ${ok ? '' : 'bad'}"></span><span class="ev-time">${clock}</span><span class="ev-actor">${actor}</span><span class="ev-text">${text}</span>`;
  row.dataset.search = `${actor} ${text}`.toLowerCase();
  $('lab-events').prepend(row);
  applyFilter();
}
function applyFilter() {
  const q = ($('lab-search').value || '').trim().toLowerCase();
  document.querySelectorAll('#lab-events .event').forEach(r => r.classList.toggle('hidden', !!q && !r.dataset.search.includes(q)));
}
$('lab-search').addEventListener('input', applyFilter);

function drawSpark() {
  const svg = $('lab-spark');
  if (!latencies.length) { svg.innerHTML = ''; return; }
  const vals = latencies.slice(-12);
  const max = Math.max(...vals, 0.5);
  const stepX = vals.length > 1 ? 136 / (vals.length - 1) : 0;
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
  $('lab-log').textContent = `Player log: ${selected.name}`;
  $('lab-log-sub').textContent = selected.note;
  $('lab-analysis').textContent = '● Analysis complete';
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
  $('lab-match').textContent = '—';

  session.runs++;
  session.drafts += n; session.proven += proven;
  session.onTarget += d.on_target ? 1 : 0;
  session.fallback += d.source === 'solver-generator' ? 1 : 0;
  const avgLat = latencies.reduce((a, b) => a + b, 0) / latencies.length;
  const runs = session.runs;
  const metrics = [
    ['Solver pass rate', n ? `${Math.round(proven / n * 100)}%` : '—', `${Math.round(session.proven / Math.max(1, session.drafts) * 100)}% over ${runs} run${runs > 1 ? 's' : ''}`],
    ['Target difficulty', d.plan?.difficulty || '—', `on target ${session.onTarget}/${runs}`],
    ['Latency', `${rtt.toFixed(2)}s`, `avg ${avgLat.toFixed(2)}s`],
    ['Fallback used', d.source === 'solver-generator' ? 'yes' : 'no', `${session.fallback}/${runs} runs`],
  ];
  $('lab-metric-grid').innerHTML = metrics.map(([k, v, sub]) => `<div class="metric"><div class="tk">${k}</div><div class="mv">${v}</div><div class="msub">${sub}</div></div>`).join('');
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
    items.push([`Ice slides in the proof: ${f.ice_slides}`, d.plan?.focus !== 'ice slides' || f.ice_slides > 0]);
    items.push([`Board size: ${f.size} · crates: ${f.boxes}`, true]);
  }
  if (d.on_target !== undefined) items.push(['Matches the plan (difficulty + skill)', d.on_target === true]);
  if (check.features && d.plan) {
    const f = check.features, [lo, hi] = BANDS[d.plan.difficulty] || [0, 99];
    const diffOk = f.pushes >= lo && f.pushes <= hi;
    const focus = d.plan.focus;
    const focusOk = focus === 'ice slides' ? f.ice_slides > 0 : focus === 'pushing crates in the right order' ? f.boxes >= 2 : true;
    $('lab-match').innerHTML = `Difficulty match: <b class="${diffOk ? 'yes' : 'no'}">${diffOk ? 'yes' : 'no'}</b> (${f.pushes} pushes, ${d.plan.difficulty} = ${lo}–${hi}) <span class="sep">|</span> Focus match: <b class="${focusOk ? 'yes' : 'no'}">${focusOk ? 'yes' : 'no'}</b>`;
  }
  $('lab-checks').innerHTML = items.map(([text, ok]) => `<li class="${ok ? 'ok' : 'bad'}"><span>${ok ? '✓' : '✗'} ${text}</span><span>${ok ? 'Passed' : 'Failed'}</span></li>`).join('');
  $('lab-solver-tag').textContent = check.status === 'solved' ? 'Verified' : 'Not proven';
  $('lab-solvable').classList.toggle('hidden', check.status !== 'solved');
}

async function run() {
  if (running) return;
  running = true;
  $('run-lab').disabled = true;
  $('run-lab').textContent = 'Running…';
  if ($('lab-events').querySelector('.small-note')) $('lab-events').innerHTML = '';
  $('lab-checks').innerHTML = '';
  $('lab-solvable').classList.add('hidden');
  lastData = null;
  t0 = performance.now();
  runNo++;
  $('lab-run-no').textContent = `#${pad(runNo, 4)}`;
  $('lab-online').textContent = 'Running';
  $('lab-dot').className = 'dot running';
  event('Client', `run #${pad(runNo, 4)}: sent the "${selected.name}" player log to /api/level`);
  try {
    const res = await fetch('/api/level', {method: 'POST', headers: {'Content-Type': 'application/json'}, body: JSON.stringify({log: selected.log})});
    const rtt = (performance.now() - t0) / 1000;
    const d = await res.json();
    if (!res.ok) throw new Error(d.error || `HTTP ${res.status}`);
    latencies.push(rtt);
    drawSpark();
    lastRunAt = Date.now();
    updateLastRun();
    const r = d.plan?.reading || {};
    if ('frustrated' in r) event('Reader', `frustrated ${pct(r.frustrated)}%, quit ${pct(r.about_to_quit)}%, trouble: ${r.trouble}`);
    event('Planner', `next: ${d.plan?.difficulty} · ${d.plan?.focus}`);
    if (d.drafts) {
      event('Generator', `${d.candidates} drafts written in parallel`);
      const t = d.tally || {};
      const bad = Object.entries(t).filter(([k]) => k !== 'solvable').map(([k, v]) => `${v} ${k}`).join(', ');
      event('Solver', `${t.solvable || 0}/${d.candidates} proven solvable${bad ? `; rejected: ${bad}` : ''}`, (t.solvable || 0) > 0);
      event('Ranker', `selected the best-fit proven draft (reward ${d.reward ?? '—'})`);
    } else {
      event('Fallback', 'level from the solver-backed generator', false);
    }
    event('Client', `response in ${rtt.toFixed(2)}s`);
    renderRun(d, rtt);
    if (d.level) {

      const cr = await fetch('/api/check', {method: 'POST', headers: {'Content-Type': 'application/json'}, body: JSON.stringify({level: d.level})});
      const check = await cr.json();
      renderChecks(d, check);
      event('Verifier', `/api/check re-proved it: ${check.status}, ${check.features?.pushes ?? '?'} pushes, ${check.features?.ice_slides ?? 0} ice slides`, check.status === 'solved');
    }
    $('lab-online').textContent = 'Online';
    $('lab-dot').className = 'dot online';
  } catch (e) {
    event('Client', `error: ${e.message}`, false);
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
async function health() {
  const chip = $('engine-chip');
  try {
    const r = await fetch('/api/check', {method: 'POST', headers: {'Content-Type': 'application/json'}, body: JSON.stringify({level: ['#####', '#PBo#', '#####']})});
    const j = await r.json();
    const ok = r.ok && j.status === 'solved';
    chip.className = `engine-chip ${ok ? 'on' : 'off'}`;
    chip.innerHTML = `<span class="dot"></span>${ok ? 'Engine online' : 'Engine offline'}`;
    $('lab-online').textContent = ok ? 'Online' : 'Offline';
    $('lab-dot').className = `dot ${ok ? 'online' : 'error'}`;
  } catch {
    chip.className = 'engine-chip off';
    chip.innerHTML = '<span class="dot"></span>Engine offline';
    $('lab-online').textContent = 'Offline';
  }
}
health();
$('run-lab').onclick = run;
$('lab-replay').onclick = replay;
drawPresets();

// ---------- sidebar: highlight the item, scroll to its panel, flash it ----------
document.querySelectorAll('.lab-nav a[href^="#"]').forEach(a => {
  const id = a.getAttribute('href').slice(1);
  if (id.startsWith('/')) return;              // route links like #/ice keep default behaviour
  a.addEventListener('click', e => {
    e.preventDefault();
    const target = document.getElementById(id);
    if (!target) return;
    document.querySelectorAll('.lab-nav a').forEach(x => x.classList.toggle('active', x === a));
    // On wide screens the main column scrolls inside the shell, so the sidebar stays put.
    const scroller = document.querySelector('.lab-main');
    const inner = scroller && ['auto', 'scroll'].includes(getComputedStyle(scroller).overflowY);
    if (inner) {
      const top = id === 'dash' ? 0
        : target.getBoundingClientRect().top - scroller.getBoundingClientRect().top + scroller.scrollTop - 16;
      scroller.scrollTo({top: Math.max(0, top), behavior: reduced ? 'auto' : 'smooth'});
    } else {
      const y = target.getBoundingClientRect().top + scrollY - 24;
      window.scrollTo({top: y, behavior: reduced ? 'auto' : 'smooth'});
    }
    target.classList.remove('flash'); void target.offsetWidth; target.classList.add('flash');
    if (id === 'lab-generate') $('run-lab').focus({preventScroll: true});
  });
});
