/* Vialfall — a liquid-pouring puzzle with neon liquid effects.
   Engine contract: mountVialfall(root, puzzle, hooks) renders one puzzle
   (answer_text: "tubes" + one line per tube, bottom -> top, 4 numbers, 0 = empty)
   and calls hooks.move() after each pour and hooks.solved() once when solved. */

const PAL = {
  1: ['#8FEDFF', '#35C6F5', '#0C5C84'],
  2: ['#FFB7E2', '#F472B6', '#8A2A60'],
  3: ['#C6FFE2', '#3ED598', '#146B47'],
  4: ['#FFE6AE', '#F2B24B', '#8A5A10'],
  5: ['#DCCFFF', '#A78BFA', '#4C399B'],
};
const CAP = 4;
const STYLE_ID = 'vf-style';
const CSS = `
.vf-wrap { display:flex; flex-direction:column; align-items:center; gap:10px; width:100%; }
.vf-top { display:flex; align-items:center; justify-content:space-between; width:100%; max-width:520px; gap:10px; font-size:13px; color:var(--muted,#8BA2B2); }
.vf-top b { color:var(--ink,#EAF4FB); font-weight:600; }
.vf-mute { background:#132433; color:var(--ink,#EAF4FB); border:1px solid #24384a; border-radius:9px; padding:5px 10px; font:500 12px/1.2 var(--body,system-ui); cursor:pointer; }
.vf-mute:hover { background:#1b3044; }
.vf-canvas { display:block; max-width:100%; border-radius:18px; cursor:pointer; touch-action:manipulation; }
.vf-status { min-height:18px; font-size:12px; color:var(--muted,#8BA2B2); }
`;

function injectStyle() {
  if (document.getElementById(STYLE_ID)) return;
  const s = document.createElement('style');
  s.id = STYLE_ID; s.textContent = CSS;
  document.head.appendChild(s);
}

function parsePuzzle(text) {
  const m = (text || '').match(/```[a-z]*\n?([\s\S]*?)```/);
  let lines = (m ? m[1] : (text || '')).trim().split('\n').map(s => s.trim()).filter(Boolean);
  if (lines.length && lines[0].toLowerCase().replace(/\s+/g, '') === 'tubes') lines = lines.slice(1);
  const tubes = lines.map(ln => ln.split(/\s+/).map(Number).filter(v => v > 0));
  return tubes;
}

const ease = t => t < .5 ? 2 * t * t : 1 - Math.pow(-2 * t + 2, 2) / 2;
const clamp = (v, a, b) => Math.max(a, Math.min(b, v));

let uid = 0;
const live = new WeakMap();

export function unmountVialfall(root) {
  const inst = live.get(root);
  if (inst) { inst.destroy(); live.delete(root); }
}

export function mountVialfall(root, puzzle, hooks = {}) {
  injectStyle();
  unmountVialfall(root);
  root.innerHTML = '';
  const reduced = matchMedia('(prefers-reduced-motion: reduce)').matches;
  const start = parsePuzzle(puzzle.answer_text);
  const n = start.length;

  const wrap = document.createElement('div'); wrap.className = 'vf-wrap';
  const top = document.createElement('div'); top.className = 'vf-top';
  const info = document.createElement('span');
  const movesEl = document.createElement('b');
  info.append('Moves: ', movesEl);
  const muteB = document.createElement('button'); muteB.className = 'vf-mute'; muteB.type = 'button'; muteB.textContent = '🔊 Sound on';
  top.append(info, muteB);
  const canvas = document.createElement('canvas'); canvas.className = 'vf-canvas'; canvas.setAttribute('aria-label', 'Vialfall board');
  const status = document.createElement('div'); status.className = 'vf-status'; status.setAttribute('aria-live', 'polite');
  wrap.append(top, canvas, status);
  root.appendChild(wrap);

  let W = 0, H = 0, dpr = 1, ctx = null;
  let tubeW = 52, tubeH = 170, gap = 10, padX = 16, topY = 70;
  let selected = -1, hover = -1, busy = false, solved = false, moves = 0;
  let tubes = start.map(t => t.slice());
  let pour = null;            // active pour animation
  let shake = 0;              // win shake
  let badFlash = null;        // invalid move flash {i, t0}
  let winT0 = 0;
  const bubbles = start.map(() => []);
  const dust = Array.from({length: 46}, () => ({x: Math.random(), y: Math.random(), r: Math.random() * 1.6 + .4, ph: Math.random() * 6.28, sp: Math.random() * .6 + .2}));
  let sparks = [];            // win confetti
  let splash = [];            // pour splash droplets

  // ---- sound ----
  let ac = null, muted = false;
  const audio = () => {
    if (muted) return null;
    try { if (!ac) ac = new (window.AudioContext || window.webkitAudioContext)(); if (ac.state === 'suspended') ac.resume(); return ac; } catch { return null; }
  };
  function blip(color, k) {
    const a = audio(); if (!a) return;
    const o = a.createOscillator(), g = a.createGain();
    o.type = 'sine'; o.frequency.value = 220 + color * 110 + k * 45;
    g.gain.setValueAtTime(0.0001, a.currentTime);
    g.gain.exponentialRampToValueAtTime(0.09, a.currentTime + 0.02);
    g.gain.exponentialRampToValueAtTime(0.0001, a.currentTime + 0.28);
    o.connect(g).connect(a.destination); o.start(); o.stop(a.currentTime + 0.3);
  }
  function ting() {
    const a = audio(); if (!a) return;
    [523.25, 659.25, 783.99, 1046.5].forEach((f, i) => {
      const o = a.createOscillator(), g = a.createGain();
      o.type = 'triangle'; o.frequency.value = f;
      const t = a.currentTime + i * 0.08;
      g.gain.setValueAtTime(0.0001, t);
      g.gain.exponentialRampToValueAtTime(0.11, t + 0.02);
      g.gain.exponentialRampToValueAtTime(0.0001, t + 0.6);
      o.connect(g).connect(a.destination); o.start(t); o.stop(t + 0.65);
    });
  }
  muteB.onclick = () => { muted = !muted; muteB.textContent = muted ? '🔇 Sound off' : '🔊 Sound on'; if (!muted) audio(); };

  // ---- layout ----
  function layout() {
    const cw = root.clientWidth || 420;
    W = clamp(Math.round(cw), 300, 560);
    const g = 10;
    tubeW = clamp(Math.floor((W - 2 * padX - (n - 1) * g) / n), 34, 66);
    gap = Math.floor ? Math.floor((W - 2 * padX - n * tubeW) / Math.max(1, n - 1)) : g;
    if (gap > 14) gap = 14; if (gap < 6) gap = 6;
    const rowW = n * tubeW + (n - 1) * gap;
    padX = Math.round((W - rowW) / 2);
    tubeH = Math.round(tubeW * 3.25);
    topY = 74;
    H = topY + tubeH + 58;
    dpr = Math.min(window.devicePixelRatio || 1, 2);
    canvas.width = W * dpr; canvas.height = H * dpr;
    canvas.style.width = W + 'px'; canvas.style.height = H + 'px';
    ctx = canvas.getContext('2d');
    ctx.setTransform(dpr, 0, 0, dpr, 0, 0);
  }
  const tubeX = i => padX + i * (tubeW + gap);
  const lift = i => (i === selected ? -12 : 0);
  const mouth = i => ({x: tubeX(i) + tubeW / 2, y: topY + lift(i) - 4});

  // ---- drawing ----
  function tubePath(x, y, w, h) {
    const r = w / 2;
    ctx.beginPath();
    ctx.moveTo(x, y);
    ctx.lineTo(x, y + h - r);
    ctx.arc(x + r, y + h - r, r, Math.PI, 0, true);
    ctx.lineTo(x + w, y);
    ctx.closePath();
  }

  function drawAurora(t) {
    const bg = ctx.createLinearGradient(0, 0, 0, H);
    bg.addColorStop(0, '#0B1118'); bg.addColorStop(1, '#0A1622');
    ctx.fillStyle = bg; ctx.fillRect(0, 0, W, H);
    const blobs = [[0.2, 0.3, 0.9, '#1b4f6b', 0.09, 0.11], [0.8, 0.25, 1.0, '#5b2f6e', 0.07, 0.13], [0.5, 0.85, 1.1, '#134a5a', 0.08, 0.09]];
    for (const [fx, fy, s, col, a, sp] of blobs) {
      const cx = W * (fx + 0.12 * Math.sin(t * sp + fx * 9)), cy = H * (fy + 0.08 * Math.cos(t * sp * 0.8 + fy * 7));
      const r = Math.max(W, H) * 0.55 * s;
      const g = ctx.createRadialGradient(cx, cy, 0, cx, cy, r);
      g.addColorStop(0, hexA(col, a)); g.addColorStop(1, hexA(col, 0));
      ctx.fillStyle = g; ctx.fillRect(0, 0, W, H);
    }
    for (const d of dust) {
      const tw = 0.35 + 0.35 * Math.sin(t * d.sp * 2 + d.ph);
      ctx.globalAlpha = tw * 0.55;
      ctx.fillStyle = '#bfeaff';
      ctx.beginPath(); ctx.arc(d.x * W, d.y * H, d.r, 0, 6.283); ctx.fill();
    }
    ctx.globalAlpha = 1;
  }
  function hexA(hex, a) {
    const r = parseInt(hex.slice(1, 3), 16), g = parseInt(hex.slice(3, 5), 16), b = parseInt(hex.slice(5, 7), 16);
    return `rgba(${r},${g},${b},${a})`;
  }

  function drawLayer(x, y, w, lh, color, topWave, t, alpha = 1) {
    const pal = PAL[color] || PAL[1];
    const g = ctx.createLinearGradient(0, y, 0, y + lh);
    g.addColorStop(0, pal[0]); g.addColorStop(0.35, pal[1]); g.addColorStop(1, pal[2]);
    ctx.globalAlpha = alpha;
    ctx.fillStyle = g;
    ctx.beginPath();
    if (topWave) {
      ctx.moveTo(x, y + lh);
      ctx.lineTo(x, y + 3);
      const steps = 12;
      for (let s = 0; s <= steps; s++) {
        const px = x + (w * s) / steps;
        const wy = y + 3 + Math.sin(t * 2.6 + s * 0.75 + x * 0.05) * 2.2 + Math.sin(t * 4.1 + s * 1.3) * 1.0;
        ctx.lineTo(px, wy);
      }
      ctx.lineTo(x + w, y + lh);
      ctx.closePath();
    } else {
      ctx.rect(x, y, w, lh);
    }
    ctx.fill();
    ctx.globalAlpha = 1;
  }

  function drawTube(i, t) {
    const x = tubeX(i), y = topY + lift(i), w = tubeW, h = tubeH;
    const lh = (h - 8) / CAP;
    const innerX = x + 4, innerW = w - 8, innerTop = y + 4, innerH = h - 8;
    let base = tubes[i];          // layers to draw
    let shrinkRun = 0;            // top run shrinking (source of a pour)
    let growRun = 0;              // extra units growing on top (destination of a pour)
    let e = 1;
    if (pour) {
      e = ease(clamp((t - pour.t0) / pour.dur, 0, 1));
      if (pour.from === i) { base = pour.preFrom; shrinkRun = pour.k; }
      if (pour.to === i) { base = pour.preTo; growRun = pour.k; }
    }
    // pedestal glow
    ctx.save();
    const pg = ctx.createRadialGradient(x + w / 2, y + h + 10, 2, x + w / 2, y + h + 10, w * 1.05);
    pg.addColorStop(0, 'rgba(53,198,245,0.22)'); pg.addColorStop(1, 'rgba(53,198,245,0)');
    ctx.fillStyle = pg; ctx.beginPath(); ctx.ellipse(x + w / 2, y + h + 10, w * 1.05, 12, 0, 0, 6.283); ctx.fill();
    ctx.restore();

    // glass body (dark inside)
    ctx.save();
    tubePath(x, y, w, h);
    const glass = ctx.createLinearGradient(x, 0, x + w, 0);
    glass.addColorStop(0, 'rgba(20,38,54,0.9)'); glass.addColorStop(0.5, 'rgba(12,24,36,0.9)'); glass.addColorStop(1, 'rgba(18,34,48,0.9)');
    ctx.fillStyle = glass; ctx.fill();
    ctx.restore();

    // liquid (clipped to inner tube)
    ctx.save();
    tubePath(innerX, innerTop, innerW, innerH);
    ctx.clip();
    for (let li = 0; li < base.length; li++) {
      const isTop = li === base.length - 1;
      let frac = 1;
      if (shrinkRun && li >= base.length - shrinkRun) frac = 1 - e;   // source top run drains
      if (frac <= 0.001) continue;
      const yBottom = innerTop + innerH - li * lh;
      const hh = lh * frac;
      drawLayer(innerX, yBottom - hh, innerW, hh, base[li], isTop && !shrinkRun, t);
    }
    if (growRun) {                                                   // destination gains pour.k units
      for (let r = 0; r < growRun; r++) {
        const y0 = innerTop + innerH - (base.length + r + 1) * lh;
        const hh = lh * e;
        if (hh <= 0.001) continue;
        drawLayer(innerX, y0 + (lh - hh), innerW, hh, pour.color, r === growRun - 1, t);
      }
    }
    // bubbles
    for (const b of bubbles[i]) {
      const by = innerTop + innerH - b.pos * innerH;
      ctx.globalAlpha = 0.35 * b.a;
      ctx.strokeStyle = '#ffffff'; ctx.lineWidth = 1;
      ctx.beginPath(); ctx.arc(innerX + b.x * innerW, by, b.r, 0, 6.283); ctx.stroke();
      ctx.globalAlpha = 1;
    }
    // inner highlight streak
    ctx.fillStyle = 'rgba(255,255,255,0.10)';
    ctx.fillRect(innerX + innerW * 0.14, innerTop + 6, Math.max(2, innerW * 0.08), innerH - 22);
    ctx.restore();

    // glass rim + outline
    ctx.save();
    tubePath(x, y, w, h);
    ctx.lineWidth = 2.2;
    ctx.strokeStyle = i === selected ? 'rgba(140,215,234,0.95)' : 'rgba(160,205,230,0.5)';
    if (i === selected) { ctx.shadowColor = '#8CD7EA'; ctx.shadowBlur = 18; }
    ctx.stroke();
    ctx.restore();
    // rim ellipse
    ctx.save();
    ctx.beginPath(); ctx.ellipse(x + w / 2, y, w / 2, 4.5, 0, 0, 6.283);
    ctx.strokeStyle = i === selected ? '#bfefff' : 'rgba(170,215,240,0.55)'; ctx.lineWidth = 2; ctx.stroke();
    ctx.restore();

    // hover ring for valid destination
    if (hover === i && selected >= 0 && i !== selected) {
      ctx.save();
      tubePath(x - 3, y - 3, w + 6, h + 6);
      ctx.strokeStyle = 'rgba(134,226,176,0.85)'; ctx.lineWidth = 2; ctx.setLineDash([6, 5]); ctx.stroke();
      ctx.restore();
    }
    if (badFlash && badFlash.i === i) {
      const a = 1 - clamp((t - badFlash.t0) / 350, 0, 1);
      ctx.save(); tubePath(x - 3, y - 3, w + 6, h + 6); ctx.strokeStyle = `rgba(244,90,110,${a})`; ctx.lineWidth = 3; ctx.stroke(); ctx.restore();
    }
  }

  function drawStream(t) {
    if (!pour) return;
    const p = clamp((t - pour.t0) / pour.dur, 0, 1);
    const e = ease(p);
    const a = mouth(pour.from), b = mouth(pour.to);
    const cxp = (a.x + b.x) / 2, cyp = Math.min(a.y, b.y) - Math.max(40, Math.abs(b.x - a.x) * 0.35);
    const pal = PAL[pour.color] || PAL[1];
    const head = 1;
    ctx.save();
    ctx.lineCap = 'round';
    ctx.strokeStyle = pal[1]; ctx.shadowColor = pal[1]; ctx.shadowBlur = 16;
    ctx.lineWidth = clamp(tubeW * 0.16, 5, 10);
    ctx.globalAlpha = 0.92;
    ctx.beginPath();
    ctx.moveTo(a.x, a.y);
    // wobble along the arc
    const steps = 18;
    for (let s = 1; s <= steps; s++) {
      const u = (s / steps) * Math.min(1, e * 1.15);
      const ix = (1 - u) * (1 - u) * a.x + 2 * (1 - u) * u * cxp + u * u * b.x;
      const iy = (1 - u) * (1 - u) * a.y + 2 * (1 - u) * u * cyp + u * u * b.y;
      ctx.lineTo(ix + Math.sin(t * 14 + s) * 1.2, iy);
    }
    ctx.stroke();
    // bright core
    ctx.strokeStyle = '#ffffff'; ctx.shadowBlur = 8; ctx.lineWidth = 2; ctx.globalAlpha = 0.55; ctx.stroke();
    ctx.restore();
    // splash droplets near the destination mouth while pouring
    if (p > 0.15 && p < 0.95 && Math.random() < 0.55) {
      splash.push({x: b.x + (Math.random() - .5) * tubeW * .3, y: b.y, vx: (Math.random() - .5) * 60, vy: -30 - Math.random() * 50, life: 0, max: 0.5 + Math.random() * .3, c: pour.color});
    }
  }

  function drawFx(dt) {
    // splash droplets
    for (const s of splash) { s.life += dt; s.x += s.vx * dt; s.y += s.vy * dt; s.vy += 220 * dt; }
    splash = splash.filter(s => s.life < s.max);
    for (const s of splash) {
      const a = 1 - s.life / s.max;
      ctx.globalAlpha = a * 0.9; ctx.fillStyle = (PAL[s.c] || PAL[1])[0];
      ctx.beginPath(); ctx.arc(s.x, s.y, 2.2, 0, 6.283); ctx.fill();
    }
    ctx.globalAlpha = 1;
    // win confetti
    for (const s of sparks) { s.life += dt; s.x += s.vx * dt; s.y += s.vy * dt; s.vy += 180 * dt; s.rot += s.vr * dt; }
    sparks = sparks.filter(s => s.life < s.max);
    for (const s of sparks) {
      const a = 1 - s.life / s.max;
      ctx.save(); ctx.globalAlpha = a; ctx.translate(s.x, s.y); ctx.rotate(s.rot);
      ctx.fillStyle = (PAL[s.c] || PAL[1])[1];
      ctx.fillRect(-s.s / 2, -s.s / 4, s.s, s.s / 2);
      ctx.restore();
    }
    // win text
    if (winT0) {
      const tt = (performance.now() - winT0) / 1000;
      const a = clamp(tt / 0.25, 0, 1);
      const sc = 0.7 + 0.3 * ease(clamp(tt / 0.35, 0, 1)) + 0.03 * Math.sin(tt * 5);
      ctx.save();
      ctx.translate(W / 2, H * 0.42); ctx.scale(sc, sc); ctx.globalAlpha = a;
      ctx.font = `800 ${Math.round(W * 0.105)}px "Bricolage Grotesque", system-ui, sans-serif`;
      ctx.textAlign = 'center'; ctx.textBaseline = 'middle';
      const g = ctx.createLinearGradient(-W * 0.25, 0, W * 0.25, 0);
      g.addColorStop(0, '#8FEDFF'); g.addColorStop(0.5, '#ffffff'); g.addColorStop(1, '#FFB7E2');
      ctx.shadowColor = '#35C6F5'; ctx.shadowBlur = 26;
      ctx.fillStyle = g; ctx.fillText('SOLVED', 0, 0);
      ctx.restore();
    }
  }

  // ---- simulation ----
  function topRun(arr) {
    const top = arr[arr.length - 1]; let run = 1;
    while (run < arr.length && arr[arr.length - 1 - run] === top) run++;
    return {top, run};
  }
  function isSolved() { return tubes.every(t => t.length === 0 || t.every(v => v === t[0])); }
  function canPour(i, j) {
    if (i === j || !tubes[i].length || tubes[j].length >= CAP) return false;
    if (!tubes[j].length) return true;
    return tubes[j][tubes[j].length - 1] === tubes[i][tubes[i].length - 1];
  }
  function doPour(i, j) {
    const {top, run} = topRun(tubes[i]);
    const k = Math.min(run, CAP - tubes[j].length);
    const t0 = performance.now();
    const preFrom = tubes[i].slice(), preTo = tubes[j].slice();
    pour = {from: i, to: j, k, color: top, t0, dur: reduced ? 1 : 420, preFrom, preTo};
    // commit the logical state now; the renderer draws the pour from preFrom/preTo
    tubes[i] = tubes[i].slice(0, tubes[i].length - k);
    tubes[j] = tubes[j].concat(Array(k).fill(top));
    moves++; movesEl.textContent = moves;
    blip(top, k);
    selected = -1; hover = -1;
    status.textContent = `Move ${moves} · tube ${i + 1} → tube ${j + 1} (${k} unit${k > 1 ? 's' : ''})`;
    if (hooks.move) try { hooks.move(); } catch {}
  }

  function win() {
    if (solved) return;
    solved = true; selected = -1; busy = true;
    status.textContent = 'Solved!';
    ting();
    winT0 = performance.now();
    if (!reduced) {
      shake = 6;
      const cx = W / 2, cy = H * 0.42;
      for (let i = 0; i < 90; i++) {
        const a = Math.random() * 6.283, sp = 90 + Math.random() * 260;
        sparks.push({x: cx, y: cy, vx: Math.cos(a) * sp, vy: Math.sin(a) * sp - 60, life: 0, max: 0.9 + Math.random() * 0.7,
                     rot: Math.random() * 6.28, vr: (Math.random() - .5) * 10, s: 5 + Math.random() * 6, c: 1 + Math.floor(Math.random() * 5)});
      }
    }
    setTimeout(() => { if (hooks.solved) try { hooks.solved(); } catch {} }, 420);
  }

  // ---- input ----
  function hit(px, py) {
    for (let i = 0; i < n; i++) {
      const x = tubeX(i), y = topY + lift(i);
      if (px >= x - gap / 2 && px <= x + tubeW + gap / 2 && py >= y - 14 && py <= y + tubeH + 14) return i;
    }
    return -1;
  }
  canvas.addEventListener('pointermove', e => {
    if (busy || solved) return;
    const r = canvas.getBoundingClientRect();
    const i = hit((e.clientX - r.left) * (W / r.width), (e.clientY - r.top) * (H / r.height));
    hover = (selected >= 0 && i >= 0 && i !== selected) ? i : -1;
    canvas.style.cursor = i >= 0 ? 'pointer' : 'default';
  });
  canvas.addEventListener('pointerleave', () => { hover = -1; });
  canvas.addEventListener('pointerdown', e => {
    if (busy || solved) return;
    audio();
    const r = canvas.getBoundingClientRect();
    const i = hit((e.clientX - r.left) * (W / r.width), (e.clientY - r.top) * (H / r.height));
    if (i < 0) { selected = -1; return; }
    if (selected < 0) {
      if (!tubes[i].length) return;
      selected = i; hover = -1; return;
    }
    if (i === selected) { selected = -1; hover = -1; return; }
    if (canPour(selected, i)) { doPour(selected, i); return; }
    // invalid destination
    if (tubes[i].length >= CAP || (tubes[i].length && tubes[i][tubes[i].length - 1] !== tubes[selected][tubes[selected].length - 1])) {
      badFlash = {i, t0: performance.now()};
      status.textContent = 'Can only pour onto the same colour or an empty tube.';
      return;
    }
    selected = i; hover = -1;
  });

  // ---- loop ----
  let raf = 0, last = 0, destroyed = false;
  function frame(now) {
    if (destroyed) return;
    const dt = Math.min(0.05, (now - (last || now)) / 1000); last = now;
    const t = now / 1000;
    // bubbles
    for (let i = 0; i < n; i++) {
      const b = bubbles[i];
      if (b.length < Math.min(6, tubes[i].length * 2) && Math.random() < 0.03) {
        b.push({x: 0.2 + Math.random() * 0.6, pos: 0.05, r: 1.2 + Math.random() * 1.6, a: 0.4 + Math.random() * 0.6, sp: 0.12 + Math.random() * 0.12});
      }
      for (const bb of b) bb.pos += bb.sp * dt * (i === selected ? 2.4 : 1);
      bubbles[i] = b.filter(bb => bb.pos < 1);
    }
    // finish pour animation
    if (pour && now - pour.t0 >= pour.dur) { pour = null; if (isSolved()) win(); }
    if (badFlash && now - badFlash.t0 > 350) badFlash = null;
    if (shake > 0) shake = Math.max(0, shake - dt * 30);

    ctx.setTransform(dpr, 0, 0, dpr, 0, 0);
    ctx.clearRect(0, 0, W, H);
    if (shake > 0) ctx.translate((Math.random() - .5) * shake, (Math.random() - .5) * shake);
    drawAurora(reduced ? 0 : t);
    for (let i = 0; i < n; i++) drawTube(i, reduced ? 0 : t);
    drawStream(t);
    if (!reduced) drawFx(dt);
    raf = requestAnimationFrame(frame);
  }

  function onResize() { layout(); }
  window.addEventListener('resize', onResize);
  layout();
  movesEl.textContent = '0';
  raf = requestAnimationFrame(frame);

  const inst = {
    destroy() {
      destroyed = true; cancelAnimationFrame(raf);
      window.removeEventListener('resize', onResize);
    },
  };
  live.set(root, inst);
  return inst;
}
