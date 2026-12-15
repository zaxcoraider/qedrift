// node web/test_rules.mjs — browser rules must match Python exactly.
import fs from 'node:fs';
import {parse, step, won, render} from './rules.js';
const F = JSON.parse(fs.readFileSync(new URL('../shared/rules_fixtures.json', import.meta.url)));
let fail = 0;
function play(rows, moves, strict) {
  const L = parse(rows); let p = L.player, bx = L.boxes;
  for (const d of moves) { const s = step(L, p, bx, d); if (!s) { if (strict) throw new Error('blocked'); continue; } p = s.player; bx = s.boxes; }
  return {L, p, bx};
}
for (const f of F.proofs) { const {L, bx} = play(f.rows, f.moves, true); if (!won(L, bx)) { fail++; console.log('proof did not win', f.rows); } }
for (const f of F.walks) { const {L, p, bx} = play(f.rows, f.moves, false);
  if (render(L, p, bx).join('\n') !== f.end.join('\n')) { fail++; console.log('mismatch', f.rows); } }
console.log(`proofs ${F.proofs.length}, random walks ${F.walks.length}, mismatches ${fail}`);
process.exit(fail ? 1 : 0);
