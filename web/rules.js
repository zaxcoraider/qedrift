// Qedrift rules for the browser. Exact port of engine/qedrift/rules.py:
// the Python file is the source of truth; web/test_rules.mjs checks they agree.
const TILE = {'#':'#','.':'.',' ':'.','~':'~','o':'o','P':'.','+':'o','p':'~','B':'.','*':'o','b':'~'};
export const DIRS = {u:[0,-1], d:[0,1], l:[-1,0], r:[1,0]};

export function parse(rows) {
  const h = rows.length, w = Math.max(...rows.map(r => r.length));
  const tiles = [], boxes = []; let player = -1;
  for (let y = 0; y < h; y++) for (let x = 0; x < w; x++) {
    const c = x < rows[y].length ? rows[y][x] : '#', i = y * w + x;
    if (!(c in TILE)) throw new Error(`unknown character ${c}`);
    tiles.push(TILE[c]);
    if ('P+p'.includes(c)) player = i;
    if ('B*b'.includes(c)) boxes.push(i);
  }
  return {w, h, tiles, player, boxes: boxes.sort((a, b) => a - b)};
}

const off = (L, d) => DIRS[d][1] * L.w + DIRS[d][0];

// Same as push_box in Python: one cell, then slide while on ice and next cell is free.
export function pushBox(L, box, o, boxes) {
  let b = box + o;
  if (L.tiles[b] === '#' || boxes.includes(b)) return null;
  while (L.tiles[b] === '~') {
    const nb = b + o;
    if (L.tiles[nb] === '#' || boxes.includes(nb)) break;
    b = nb;
  }
  return b;
}

// Returns {player, boxes, pushed, slid, from, to} or null if blocked.
export function step(L, player, boxes, d) {
  const o = off(L, d), n = player + o;
  if (L.tiles[n] === '#') return null;
  if (!boxes.includes(n)) return {player: n, boxes, pushed: false, slid: 0};
  const end = pushBox(L, n, o, boxes);
  if (end === null) return null;
  const nb = boxes.map(b => b === n ? end : b).sort((a, b) => a - b);
  return {player: n, boxes: nb, pushed: true, slid: Math.abs(end - (n + o)) / Math.abs(o), from: n, to: end};
}

export const won = (L, boxes) => boxes.every(b => L.tiles[b] === 'o');

export function isDeadCorner(L, b) {
  if (L.tiles[b] === 'o') return false;
  const t = L.tiles, w = L.w;
  return (t[b - w] === '#' || t[b + w] === '#') && (t[b - 1] === '#' || t[b + 1] === '#');
}

export function render(L, player, boxes) {
  const out = L.tiles.map((t, i) => i === player ? ({o:'+', '~':'p'}[t] || 'P')
                               : boxes.includes(i) ? ({o:'*', '~':'b'}[t] || 'B') : t);
  const rows = [];
  for (let y = 0; y < L.h; y++) rows.push(out.slice(y * L.w, (y + 1) * L.w).join(''));
  return rows;
}
