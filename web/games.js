/* Four more games on the same engine: Lights Out, Mini Sudoku 4×4, Ice Slide
   Maze, Word Ladders. One generic screen: play the puzzle, send the play log
   to /api/next {game, log}, get the next proven puzzle for the plan. */
import {mountVialfall, unmountVialfall} from './vialfall.js';
const $ = id => document.getElementById(id);
const pct = x => Math.round(x * 100);
const NAMES = {lights: 'Lights Out', sudoku: 'Mini Sudoku 4×4', maze: 'Ice Slide Maze', ladder: 'Word Ladders', mitosis: 'Mitosis Grid', vialfall: 'Vialfall'};
const HELP = {
  lights: 'Tap a light to flip it and its neighbours. Turn every light off. Every board was checked: the fewest taps is shown above.',
  sudoku: 'Type 1–4 in the empty cells. Every row, column and 2×2 box must contain 1, 2, 3, 4. Press Check when full.',
  maze: 'Arrows or WASD to slide. You keep sliding until a wall stops you. Stop on the glowing exit.',
  ladder: 'Type a 4-letter word that differs from the last word by one letter. Reach the end word.',
  mitosis: 'Flip up to the shown number of cells, then press Run. The board runs Conway’s Game of Life for the shown number of steps. Match the target exactly.',
  vialfall: 'Tap a tube to pick it up, then tap another tube to pour. You can only pour onto the same colour or into an empty tube. Make every tube one colour to win.',
};
let game = null, data = null, puzzleNo = 0, busy = false, startT = 0, log = null, state = null, words = null;
let custom = null, startedKey = null;   // a game created on the Create page (name, colour, config)

// ---------- shared ----------
function resetLog() {
  log = {moves: 0, undos: 0, restarts: 0, hints: 0, wrong: 0, solved: false, gave_up: false, mistakes: [], seconds: 0};
  startT = performance.now();
}
function feedback(text, kind = '') { $('g2-feedback').textContent = text; $('g2-feedback').className = `m-feedback ${kind}`; }

function showPanel(d) {
  const r = d.plan?.reading || {};
  if ('solved' in r) {
    const bar = (name, v, hot) => `<div class="bar ${hot && v > .6 ? 'hot' : ''}"><div class="lbl"><span>${name}</span><span>${pct(v)}%</span></div><div class="track"><div class="fill" style="width:${pct(v)}%"></div></div></div>`;
    $('g2-reading').classList.remove('muted');
    $('g2-reading').innerHTML = ('frustrated' in r ? bar('Frustrated', r.frustrated, true) + bar('About to quit', r.about_to_quit, true) : '') +
      `<div style="margin-top:8px"><span class="chip">${r.solved ? 'solved' : 'not solved'}</span><span class="chip">${r.seconds}s</span><span class="chip">trouble: ${r.trouble}</span>${r.too_easy ? '<span class="chip">too easy</span>' : ''}</div>` +
      `<div class="muted small-note">${'frustrated' in r ? 'Read by Rune + facts' : 'Read from the facts'}</div>`;
  }
  $('g2-why').classList.remove('muted');
  $('g2-why').innerHTML = `<b>${d.plan.difficulty}</b> · ${d.plan.focus}<div class="muted">${d.plan.reason}</div>`;
  const t = d.tally || {};
  $('g2-proof').innerHTML = `<span class="chip good">✓ proven by the checker</span>` +
    `<div class="muted small-note">${d.candidates} drafts by ${d.model}: ${t.valid || 0} valid. ${d.from_model} from the model, ${1 - d.from_model} from the checker's generator. ${d.seconds}s on the server.</div>`;
  const label = {valid: '✓', invalid: '✗', api_error: '✗ error'};
  $('g2-drafts').innerHTML = (d.drafts || []).map(dr => {
    const on = dr.status === 'valid' && dr.reward >= 0.999;
    return `<div class="gd ${on ? 'ok' : dr.status === 'valid' ? 'off' : 'bad'}">${label[dr.status] || dr.status} ${dr.status === 'valid' ? `${dr.difficulty}${on ? ' · on target' : ''}` : (dr.error || '')}</div>`;
  }).join('');
}

async function next(logPayload) {
  busy = true;
  $('ov-title').textContent = 'Reading your play';
  $('ov-body').textContent = 'The engine is choosing your next puzzle…';
  $('overlay').classList.remove('hidden');
  try {
    const body = {game, log: logPayload};
    if (custom?.config && Object.keys(custom.config).length) body.config = custom.config;
    const r = await fetch('/api/next', {method: 'POST', headers: {'Content-Type': 'application/json'}, body: JSON.stringify(body)});
    const j = await r.json();
    if (!r.ok || !j.puzzles || !j.puzzles.length) throw new Error(j.error || j.detail || `HTTP ${r.status}`);
    $('overlay').classList.add('hidden');
    load(j);
  } catch (e) {
    $('ov-body').textContent = `Could not get a puzzle: ${e.message}. Retrying…`;
    setTimeout(() => next(logPayload), 2500);
    return;
  }
  busy = false;
}
function finish(solved) {
  if (busy) return;
  log.solved = solved; log.gave_up = !solved;
  log.seconds = Math.round((performance.now() - startT) / 1000);
  next({difficulty: data.plan.difficulty, skill: data.plan.focus, ...log});
}

function load(d) {
  data = d; puzzleNo++;
  resetLog();
  const p = d.puzzles[0];
  $('g2-title').textContent = (custom && custom.name) || NAMES[game];
  $('g2-round').textContent = `Puzzle ${puzzleNo}`;
  $('g2-diff').textContent = d.plan.difficulty;
  $('g2-skill').textContent = d.plan.focus;
  $('g2-help').textContent = HELP[game];
  feedback('');
  showPanel(d);
  ({lights: loadLights, sudoku: loadSudoku, maze: loadMaze, ladder: loadLadder, mitosis: loadMitosis, vialfall: loadVialfall})[game](p);
  if (game !== 'ladder') {
    const skip = document.createElement('button'); skip.className = 'btn tiny ghost g2-skip'; skip.textContent = 'Give up · next puzzle';
    skip.onclick = () => { if (!busy) finish(false); };
    $('g2-area').appendChild(skip);
  }
}

// ---------- Lights Out ----------
function loadLights(p) {
  const rows = p.features.difficulty ? (p.answer_text.match(/```[a-z]*\n?([\s\S]*?)```/)?.[1] || p.answer_text).trim().split('\n').map(r => r.trim()) : [];
  const n = rows.length;
  const g = rows.map(r => r.split('').map(Number));
  $('g2-par').textContent = `fewest taps: ${p.features.min_taps}`;
  const area = $('g2-area'); area.innerHTML = '';
  const grid = document.createElement('div'); grid.className = 'lo-grid'; grid.style.setProperty('--n', n);
  const cells = [];
  const draw = () => cells.forEach((c, i) => c.classList.toggle('on', !!g[Math.floor(i / n)][i % n]));
  for (let i = 0; i < n * n; i++) {
    const b = document.createElement('button'); b.className = 'lo-cell'; b.setAttribute('aria-label', `light ${Math.floor(i / n) + 1},${i % n + 1}`);
    b.onclick = () => {
      if (busy) return;
      const r = Math.floor(i / n), c = i % n;
      for (const [dr, dc] of [[0, 0], [1, 0], [-1, 0], [0, 1], [0, -1]]) {
        const rr = r + dr, cc = c + dc;
        if (rr >= 0 && rr < n && cc >= 0 && cc < n) g[rr][cc] ^= 1;
      }
      log.moves++; draw();
      if (g.every(row => row.every(v => !v))) { feedback('All off!', 'ok'); finish(true); }
    };
    cells.push(b); grid.appendChild(b);
  }
  draw(); area.appendChild(grid);
}

// ---------- Mini Sudoku 4×4 ----------
function loadSudoku(p) {
  const rows = (p.answer_text.match(/```[a-z]*\n?([\s\S]*?)```/)?.[1] || p.answer_text).trim().split('\n').map(r => r.trim());
  const sol = p.features.solution;
  $('g2-par').textContent = `${p.features.clues} clues`;
  const area = $('g2-area'); area.innerHTML = '';
  const grid = document.createElement('div'); grid.className = 'sd-grid';
  const inputs = [];
  rows.forEach((row, r) => [...row].forEach((ch, c) => {
    const inp = document.createElement('input');
    inp.className = `sd-cell ${(r < 2) !== (c < 2) ? 'alt' : ''}`;
    inp.inputMode = 'numeric'; inp.maxLength = 1; inp.setAttribute('aria-label', `row ${r + 1} column ${c + 1}`);
    if (ch !== '.') { inp.value = ch; inp.disabled = true; inp.classList.add('given'); }
    else {
      inp.addEventListener('input', () => {
        inp.value = inp.value.replace(/[^1-4]/g, '').slice(0, 1);
        if (inp.value.length === 1) { log.moves++; const k = inputs.indexOf(inp); const next = inputs.slice(k + 1).find(x => !x.disabled); if (next) next.focus(); }
      });
    }
    inputs.push(inp); grid.appendChild(inp);
  }));
  const btn = document.createElement('button'); btn.className = 'btn primary'; btn.textContent = 'Check';
  btn.onclick = () => {
    if (busy) return;
    const vals = inputs.map(x => x.value);
    if (vals.some(v => !v)) { feedback('Fill every cell first.', 'warn'); return; }
    const ok = vals.every((v, i) => v === sol[Math.floor(i / 4)][i % 4]);
    if (ok) { feedback('Correct!', 'ok'); finish(true); return; }
    log.wrong++; log.mistakes.push(rows.map((row, r) => inputs.slice(r * 4, r * 4 + 4).map(x => x.value || '.').join('')).join('\n'));
    inputs.forEach(x => { if (!x.disabled && x.value !== sol[Math.floor(inputs.indexOf(x) / 4)][inputs.indexOf(x) % 4]) x.classList.add('bad'); });
    feedback('Not quite. Wrong cells are marked red.', 'bad');
  };
  area.appendChild(grid); area.appendChild(btn);
}

// ---------- Ice Slide Maze ----------
function loadMaze(p) {
  const rows = (p.answer_text.match(/```[a-z]*\n?([\s\S]*?)```/)?.[1] || p.answer_text).trim().split('\n').map(r => r.trim());
  const h = rows.length, w = rows[0].length;
  let px, py, ox, oy;
  rows.forEach((r, y) => [...r].forEach((ch, x) => { if (ch === 'P') { px = x; py = y; } if (ch === 'o') { ox = x; oy = y; } }));
  $('g2-par').textContent = `fewest slides: ${p.features.slides}`;
  const area = $('g2-area'); area.innerHTML = '';
  const grid = document.createElement('div'); grid.className = 'mz-grid'; grid.style.setProperty('--w', w);
  const tiles = [];
  rows.forEach((r, y) => [...r].forEach((ch, x) => {
    const d = document.createElement('div'); d.className = `mz-tile ${ch === '#' ? 'wall' : ch === 'o' ? 'exit' : 'ice'}`;
    tiles.push(d); grid.appendChild(d);
  }));
  const pawn = document.createElement('div'); pawn.className = 'mz-pawn'; grid.appendChild(pawn);
  const draw = () => { pawn.style.transform = `translate(calc(${px} * var(--mc)), calc(${py} * var(--mc)))`; };
  const slide = d => {
    const [dx, dy] = {u: [0, -1], d: [0, 1], l: [-1, 0], r: [1, 0]}[d];
    let x = px + dx, y = py + dy;
    if (rows[y]?.[x] === '#' || rows[y]?.[x] === undefined) return false;
    while (rows[y + dy]?.[x + dx] && rows[y + dy][x + dx] !== '#') { x += dx; y += dy; }
    px = x; py = y; return true;
  };
  state = {key: d => { if (busy || game !== 'maze') return; if (slide(d)) { log.moves++; draw(); if (px === ox && py === oy) { feedback('You reached the exit!', 'ok'); finish(true); } } }};
  draw(); area.appendChild(grid);
  area.tabIndex = 0; area.focus({preventScroll: true});
}

// ---------- Word Ladders ----------
async function loadLadder(p) {
  if (!words) words = new Set(await (await fetch('words4.json')).json());
  const start = p.features.start, goal = p.features.goal;
  $('g2-par').textContent = `fewest steps: ${p.features.steps}`;
  const area = $('g2-area'); area.innerHTML = '';
  const chain = document.createElement('div'); chain.className = 'wl-chain';
  const addWord = (w, cls = '') => { const s = document.createElement('span'); s.className = `wl-word ${cls}`; s.textContent = w; chain.appendChild(s); };
  addWord(start, 'start'); addWord('→', 'arrow'); addWord(goal, 'goal');
  const form = document.createElement('form'); form.className = 'm-form';
  form.innerHTML = '<input id="wl-input" class="m-input" maxlength="4" autocomplete="off" placeholder="next word" aria-label="next word"><button class="btn primary" type="submit">Add</button>';
  const tools = document.createElement('div'); tools.className = 'wl-tools';
  tools.innerHTML = '<button type="button" id="wl-undo" class="btn tiny">↶ Undo</button><button type="button" id="wl-hint" class="btn tiny">Hint</button><button type="button" id="wl-skip" class="btn tiny ghost">Give up</button>';
  const trail = document.createElement('div'); trail.className = 'wl-trail';
  area.appendChild(chain); area.appendChild(form); area.appendChild(tools); area.appendChild(trail);
  let cur = start, steps = [];
  // Shortest ladder from a to b over the same word list the player types from.
  const shortest = (a, b) => {
    if (a === b) return [a];
    const prev = new Map([[a, null]]), q = [a];
    for (let i = 0; i < q.length; i++) {
      const w = q[i];
      for (let p = 0; p < 4; p++) for (const ch of 'abcdefghijklmnopqrstuvwxyz') {
        if (ch === w[p]) continue;
        const n = w.slice(0, p) + ch + w.slice(p + 1);
        if (!words.has(n) || prev.has(n)) continue;
        prev.set(n, w);
        if (n === b) { const path = [b]; for (let x = prev.get(b); x; x = prev.get(x)) path.push(x); return path.reverse(); }
        q.push(n);
      }
    }
    return null;
  };
  const drawTools = () => { $('wl-undo').disabled = !steps.length; };
  drawTools();
  $('wl-undo').onclick = () => {
    if (busy || !steps.length) return;
    const s = trail.lastElementChild; if (s) s.remove();
    steps.pop(); cur = steps.length ? steps[steps.length - 1] : start;
    log.undos++; drawTools(); feedback('');
    $('wl-input').focus({preventScroll: true});
  };
  $('wl-hint').onclick = () => {
    if (busy) return;
    const path = shortest(cur, goal);
    if (!path || path.length < 2) { feedback('You are already at the end word.', 'warn'); return; }
    log.hints = (log.hints || 0) + 1;
    feedback(`Hint: try “${path[1].toUpperCase()}” — ${path.length - 1} step${path.length === 3 ? '' : 's'} left from “${cur}”.`, 'warn');
  };
  $('wl-skip').onclick = () => { if (busy) return; const path = shortest(cur, goal); if (path) feedback(`The ladder was: ${path.join(' → ')}`, 'warn'); finish(false); };
  form.addEventListener('submit', e => {
    e.preventDefault();
    if (busy) return;
    const w = $('wl-input').value.trim().toLowerCase();
    if (!/^[a-z]{4}$/.test(w)) { feedback('Four letters, a–z.', 'warn'); return; }
    if (!words.has(w)) { feedback(`"${w}" is not in our 4-letter word list. Try another.`, 'bad'); log.wrong++; return; }
    if (w === cur) { feedback('Use a different word.', 'warn'); return; }
    if ([...w].filter((ch, i) => ch !== cur[i]).length !== 1) { feedback(`Change exactly one letter of "${cur}".`, 'warn'); log.wrong++; return; }
    cur = w; steps.push(w); log.moves++; $('wl-input').value = '';
    const s = document.createElement('span'); s.className = 'wl-word step'; s.textContent = w; trail.appendChild(s);
    drawTools(); feedback('');
    if (w === goal) { feedback(`Reached ${goal}!`, 'ok'); finish(true); }
  });
  $('wl-input').focus({preventScroll: true});
}

// ---------- Mitosis Grid ----------
function loadMitosis(p) {
  const body = (p.answer_text.match(/```[a-z]*\n?([\s\S]*?)```/)?.[1] || p.answer_text).trim();
  const lines = body.split('\n').map(s => s.trim()).filter(Boolean);
  const K = parseInt(lines[0].split(/\s+/).pop(), 10);
  const E = parseInt(lines[1].split(/\s+/).pop(), 10);
  const ti = lines.findIndex(l => l.replace(/\s+/g, '').toLowerCase() === 'target');
  const start = lines.slice(3, ti).map(r => r.replace(/\s+/g, ''));
  const target = lines.slice(ti + 1).map(r => r.replace(/\s+/g, ''));
  const n = start.length;
  const startB = start.map(r => [...r].map(Number));
  const targetB = target.map(r => [...r].map(Number));
  let curB = startB.map(r => r.slice());
  const flipped = new Set();
  let animating = false;
  $('g2-par').textContent = `min edits: ${p.features.min_edits}`;

  const area = $('g2-area'); area.innerHTML = '';
  const wrap = document.createElement('div'); wrap.className = 'mi-wrap';
  const head = document.createElement('div'); head.className = 'mi-head';
  head.innerHTML = `<span>Flip up to <b>${E}</b> cell${E > 1 ? 's' : ''} · then <b>${K}</b> step${K > 1 ? 's' : ''} of Life</span><span class="mi-count"></span>`;
  const countEl = head.querySelector('.mi-count');
  const boards = document.createElement('div'); boards.className = 'mi-boards';
  const mainC = document.createElement('canvas'); mainC.className = 'mi-canvas'; mainC.setAttribute('aria-label', 'Mitosis Grid board');
  const tgtBox = document.createElement('div'); tgtBox.className = 'mi-target';
  const tLabel = document.createElement('div'); tLabel.className = 'mi-tlabel'; tLabel.textContent = 'Target';
  const tgtC = document.createElement('canvas'); tgtC.className = 'mi-tcanvas';
  tgtBox.append(tLabel, tgtC);
  boards.append(mainC, tgtBox);
  const actions = document.createElement('div'); actions.className = 'mi-actions';
  const runB = document.createElement('button'); runB.className = 'btn primary'; runB.textContent = '▶ Run';
  const resetB = document.createElement('button'); resetB.className = 'btn ghost'; resetB.textContent = '↺ Reset';
  actions.append(runB, resetB);
  wrap.append(head, boards, actions); area.appendChild(wrap);

  const CELL = 54, GAP = 8, PAD = 8, TC = 24, TG = 5, TP = 5;
  const size = n * CELL + (n - 1) * GAP + PAD * 2;
  const tsize = n * TC + (n - 1) * TG + TP * 2;
  const setup = (cv, s) => {
    const dpr = Math.min(window.devicePixelRatio || 1, 2);
    cv.width = s * dpr; cv.height = s * dpr; cv.style.width = s + 'px'; cv.style.height = s + 'px';
    const c = cv.getContext('2d'); c.setTransform(dpr, 0, 0, dpr, 0, 0); return c;
  };
  const ctx = setup(mainC, size), tctx = setup(tgtC, tsize);
  const life = b => b.map((row, r) => row.map((v, c) => {
    let k = 0;
    for (let dr = -1; dr <= 1; dr++) for (let dc = -1; dc <= 1; dc++) {
      if (!dr && !dc) continue;
      const rr2 = r + dr, cc = c + dc;
      if (rr2 >= 0 && rr2 < n && cc >= 0 && cc < n && b[rr2][cc]) k++;
    }
    return (v ? (k === 2 || k === 3) : k === 3) ? 1 : 0;
  }));
  const box = (c, x, y, w, h, r) => { c.beginPath(); c.roundRect(x, y, w, h, r); };
  const glowCell = (c, x, y, s, alive, alpha) => {
    box(c, x, y, s, s, Math.max(4, s * 0.2)); c.fillStyle = 'rgba(16,28,38,0.92)'; c.fill();
    c.lineWidth = 1; c.strokeStyle = 'rgba(48,74,94,0.75)'; c.stroke();
    if (alive > 0.001) {
      const inset = s * 0.09, g = c.createRadialGradient(x + s / 2, y + s / 2, 1, x + s / 2, y + s / 2, s / 2);
      g.addColorStop(0, '#C4F6FF'); g.addColorStop(0.5, '#35C6F5'); g.addColorStop(1, '#0F6E9B');
      c.save(); c.globalAlpha = Math.max(0, Math.min(1, alpha)); c.shadowColor = '#35C6F5'; c.shadowBlur = s * 0.34;
      box(c, x + inset, y + inset, s - 2 * inset, s - 2 * inset, Math.max(4, s * 0.16)); c.fillStyle = g; c.fill(); c.restore();
    }
  };
  const drawBoard = (from, to = null, t = 1) => {
    ctx.clearRect(0, 0, size, size);
    for (let i = 0; i < n * n; i++) {
      const r = Math.floor(i / n), c = i % n;
      const x = PAD + c * (CELL + GAP), y = PAD + r * (CELL + GAP);
      const a = from[r][c], b = to ? to[r][c] : a;
      const alive = a === b ? a : a ? 1 - t : t;
      glowCell(ctx, x, y, CELL, alive, 1);
      if (flipped.has(i)) { box(ctx, x + 1.5, y + 1.5, CELL - 3, CELL - 3, 11); ctx.lineWidth = 2; ctx.strokeStyle = '#F2B24B'; ctx.stroke(); }
    }
    if (to && t >= 1) { ctx.save(); ctx.strokeStyle = 'rgba(53,198,245,0.25)'; ctx.lineWidth = 1; ctx.strokeRect(PAD / 2, PAD / 2, size - PAD, size - PAD); ctx.restore(); }
  };
  const drawTarget = () => {
    tctx.clearRect(0, 0, tsize, tsize);
    for (let i = 0; i < n * n; i++) {
      const r = Math.floor(i / n), c = i % n;
      const x = TP + c * (TC + TG), y = TP + r * (TC + TG);
      box(tctx, x, y, TC, TC, 6); tctx.fillStyle = 'rgba(16,28,38,0.92)'; tctx.fill();
      tctx.lineWidth = 1; tctx.strokeStyle = 'rgba(48,74,94,0.75)'; tctx.stroke();
      if (targetB[r][c]) {
        const g = tctx.createRadialGradient(x + TC / 2, y + TC / 2, 1, x + TC / 2, y + TC / 2, TC / 2);
        g.addColorStop(0, '#FFE9C2'); g.addColorStop(0.55, '#F2B24B'); g.addColorStop(1, '#A86A12');
        tctx.save(); tctx.shadowColor = '#F2B24B'; tctx.shadowBlur = 10;
        box(tctx, x + 3, y + 3, TC - 6, TC - 6, 5); tctx.fillStyle = g; tctx.fill(); tctx.restore();
      }
    }
  };
  const drawCount = () => { countEl.textContent = `${flipped.size} / ${E} edit${E > 1 ? 's' : ''}`; countEl.classList.toggle('full', flipped.size >= E); };
  const reset = (countUndo = true) => {
    if (animating) return;
    if (countUndo && flipped.size) log.undos++;
    curB = startB.map(r => r.slice()); flipped.clear(); drawBoard(curB); drawCount();
    runB.disabled = false; feedback('');
  };
  mainC.addEventListener('click', e => {
    if (busy || animating) return;
    const rect = mainC.getBoundingClientRect();
    const x = (e.clientX - rect.left) * (size / rect.width), y = (e.clientY - rect.top) * (size / rect.height);
    const c = Math.floor((x - PAD) / (CELL + GAP)), r = Math.floor((y - PAD) / (CELL + GAP));
    if (r < 0 || r >= n || c < 0 || c >= n) return;
    const i = r * n + c;
    if (flipped.has(i)) { flipped.delete(i); curB[r][c] ^= 1; }
    else if (flipped.size < E) { flipped.add(i); curB[r][c] ^= 1; log.moves++; }
    else { feedback(`You can flip ${E} cell${E > 1 ? 's' : ''} — press Reset to start over.`, 'warn'); return; }
    drawBoard(curB); drawCount(); feedback('');
  });
  resetB.onclick = () => reset();
  runB.onclick = () => {
    if (busy || animating) return;
    animating = true; runB.disabled = true;
    const seq = [curB.map(r => r.slice())];
    for (let s = 0; s < K; s++) seq.push(life(seq[seq.length - 1]));
    const dur = 430; let idx = 0, t0 = performance.now();
    const frame = now => {
      const t = Math.min(1, (now - t0) / dur);
      drawBoard(seq[idx], seq[idx + 1], t);
      if (t < 1) { requestAnimationFrame(frame); return; }
      idx++;
      if (idx < seq.length - 1) { t0 = now; requestAnimationFrame(frame); return; }
      curB = seq[seq.length - 1].map(r => r.slice());
      animating = false;
      const win = curB.every((row, r) => row.every((v, c) => v === targetB[r][c]));
      if (win) {
        mainC.classList.add('mi-win');
        feedback('Solved — the board matches the target!', 'ok');
        setTimeout(() => finish(true), 700);
      } else {
        mainC.classList.add('mi-fail');
        log.wrong++; log.mistakes.push(curB.map(r => r.join('')).join('\n'));
        feedback('Not the target yet — it resets in a second.', 'bad');
        setTimeout(() => { mainC.classList.remove('mi-fail'); reset(false); }, 1100);
      }
    };
    requestAnimationFrame(frame);
  };
  drawBoard(curB); drawTarget(); drawCount();
  feedback('');
}

// ---------- Vialfall ----------
function loadVialfall(p) {
  $('g2-par').textContent = `min moves: ${p.features.min_moves}`;
  const area = $('g2-area');
  unmountVialfall(area);
  area.innerHTML = '';
  feedback('');
  mountVialfall(area, p, {
    move: () => { log.moves++; },
    solved: () => { feedback('Solved!', 'ok'); finish(true); },
  });
}

// ---------- input + start ----------
const DIR = {ArrowUp: 'u', ArrowDown: 'd', ArrowLeft: 'l', ArrowRight: 'r', w: 'u', s: 'd', a: 'l', d: 'r'};
addEventListener('keydown', e => {
  if (game !== 'maze' || $('game2').classList.contains('hidden')) return;
  if (DIR[e.key]) { e.preventDefault(); state?.key(DIR[e.key]); }
});
export function startGame(g, opts = null) {
  const key = g + JSON.stringify(opts || null);
  game = g; custom = opts;
  $('game2').style.setProperty('--accent', (opts && opts.color) || '#35C6F5');
  $('g2-title').textContent = (opts && opts.name) || NAMES[g];
  if (startedKey !== key) { startedKey = key; puzzleNo = 0; data = null; busy = false; next(null); }
  else if (data) load(data);
}
