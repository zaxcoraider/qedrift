/* Four more games on the same engine: Lights Out, Mini Sudoku 4×4, Ice Slide
   Maze, Word Ladders. One generic screen: play the puzzle, send the play log
   to /api/next {game, log}, get the next proven puzzle for the plan. */
const $ = id => document.getElementById(id);
const pct = x => Math.round(x * 100);
const NAMES = {lights: 'Lights Out', sudoku: 'Mini Sudoku 4×4', maze: 'Ice Slide Maze', ladder: 'Word Ladders'};
const HELP = {
  lights: 'Tap a light to flip it and its neighbours. Turn every light off. Every board was checked: the fewest taps is shown above.',
  sudoku: 'Type 1–4 in the empty cells. Every row, column and 2×2 box must contain 1, 2, 3, 4. Press Check when full.',
  maze: 'Arrows or WASD to slide. You keep sliding until a wall stops you. Stop on the glowing exit.',
  ladder: 'Type a 4-letter word that differs from the last word by one letter. Reach the end word.',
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
  ({lights: loadLights, sudoku: loadSudoku, maze: loadMaze, ladder: loadLadder})[game](p);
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
