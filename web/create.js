/* Create a game: pick an engine template, set its options, name it, pick a
   colour. The first puzzle is asked from the checker-backed generator (n=0),
   so it comes back proven and on target in well under a second. The play link
   carries the whole game in the URL — no account, no database. */
const $ = id => document.getElementById(id);
const COLOURS = ['#35C6F5', '#3ED598', '#F2B24B', '#E4905B', '#A78BFA', '#F472B6'];
const BLURB = {
  lights: 'Tap a light and its neighbours flip. Turn them all off.',
  maze: 'Slide on ice until a wall stops you. Land on the exit.',
  math: 'Rounds of five mental-math questions, checked exactly.',
  sudoku: 'Fill the 4×4 grid so every row, column and box has 1–4.',
  ladder: 'Change one letter at a time to reach the end word.',
  mitosis: 'Flip cells, then run Conway’s Game of Life. Match the target.',
  vialfall: 'Pour liquid between tubes until every tube holds one colour.',
};
let info = null, picked = 'lights', config = {}, colour = COLOURS[0], last = null;

function label(g) { return (info?.[g]?.name || g).replace(' (beta)', ''); }

function renderTemplates() {
  $('c-templates').innerHTML = Object.keys(BLURB).map(g =>
    `<button type="button" class="c-tpl ${g === picked ? 'on' : ''}" data-g="${g}">
       <b>${label(g)}</b><span>${BLURB[g]}</span>
     </button>`).join('');
  $('c-templates').querySelectorAll('.c-tpl').forEach(b => b.onclick = () => {
    picked = b.dataset.g; config = {}; renderTemplates(); renderOptions();
  });
}

function renderOptions() {
  const spec = info?.[picked]?.config || {};
  const keys = Object.keys(spec);
  if (!keys.length) {
    $('c-options').innerHTML = '<div class="c-note">No options for this template — the engine chooses the difficulty and skill for each player.</div>';
    return;
  }
  $('c-options').innerHTML = keys.map(k => {
    const o = spec[k];
    return `<div class="c-opt"><div class="c-opt-l">${o.label}</div><div class="c-seg" data-k="${k}">` +
      o.options.map(v => `<button type="button" class="c-seg-b ${config[k] === v ? 'on' : ''}" data-v="${v}">${v}</button>`).join('') +
      '</div></div>';
  }).join('');
  $('c-options').querySelectorAll('.c-seg').forEach(seg => seg.querySelectorAll('button').forEach(b => b.onclick = () => {
    const k = seg.dataset.k, raw = b.dataset.v;
    const opt = spec[k].options.find(v => String(v) === raw);
    config[k] = opt; renderOptions();
  }));
}

function renderColours() {
  $('c-colors').innerHTML = COLOURS.map(c =>
    `<button type="button" class="c-col ${c === colour ? 'on' : ''}" style="--c:${c}" data-c="${c}" aria-label="colour ${c}" aria-pressed="${c === colour}"></button>`).join('');
  $('c-colors').querySelectorAll('.c-col').forEach(b => b.onclick = () => { colour = b.dataset.c; renderColours(); });
}

function summary(game, d) {
  const p = (d.puzzles || [])[0];
  if (game === 'math') {
    const q = d.questions || [];
    return {proof: `${q.length} questions, every answer checked`, text: q.slice(0, 3).map(x => `${x.text} = ${x.answer}`).join('   ·   ')};
  }
  const f = p.features || {};
  if (game === 'lights') return {proof: `fewest taps: ${f.min_taps}`, text: p.answer_text.replace(/```[a-z]*\n?|```/g, '').trim()};
  if (game === 'maze') return {proof: `fewest slides: ${f.slides}`, text: p.answer_text.replace(/```[a-z]*\n?|```/g, '').trim()};
  if (game === 'sudoku') return {proof: `${f.clues} clues, exactly one solution`, text: p.answer_text.replace(/```[a-z]*\n?|```/g, '').trim()};
  if (game === 'ladder') return {proof: `fewest steps: ${f.steps}`, text: `${f.start} → ${f.goal}`};
  return {proof: 'proven', text: ''};
}

function apiSnippet(game, name, cfg) {
  const url = `${location.origin}/api/${game === 'math' ? 'math' : 'next'}`;
  const body = game === 'math'
    ? JSON.stringify({config: cfg, log: {difficulty: 'easy', skill: 'adding and subtracting', solved: true, seconds: 6, correct: 5, total: 5}})
    : JSON.stringify({game, config: cfg, log: {}});
  return `curl -X POST ${url} -H 'Content-Type: application/json' -d '${body}'`;
}

async function create() {
  const btn = $('c-go');
  if (btn.disabled) return;
  btn.disabled = true; btn.textContent = 'Proving the first puzzle…';
  const name = $('c-name').value.trim() || `My ${label(picked)}`;
  try {
    const url = picked === 'math' ? '/api/math' : '/api/next';
    const body = picked === 'math' ? {config} : {game: picked, config, n: 0};
    const r = await fetch(url, {method: 'POST', headers: {'Content-Type': 'application/json'}, body: JSON.stringify(body)});
    const d = await r.json();
    if (!r.ok) throw new Error(d.detail || d.error || `HTTP ${r.status}`);
    const s = summary(picked, d);
    last = {game: picked, name, config, colour};
    const q = new URLSearchParams({game: picked, name, color: colour, cfg: JSON.stringify(config)});
    const play = `#/play?${q.toString()}`;
    const code = apiSnippet(picked, name, config);
    $('c-out').innerHTML = `
      <div class="c-card" style="--c:${colour}">
        <div class="c-card-top"><span class="chip good">✓ proven by the checker</span><span class="c-chip-name">${escapeHtml(name)}</span></div>
        <div class="c-sub">${label(picked)} · ${s.proof}</div>
        <pre class="c-preview">${escapeHtml(s.text)}</pre>
        <a class="btn primary c-play" href="${play}">▶ Play ${escapeHtml(name)}</a>
        <div class="c-share"><input class="m-input c-link" readonly value="${escapeHtml(location.origin + '/' + play)}" aria-label="Share link"><button type="button" class="btn tiny" id="c-copy-link">Copy link</button></div>
        <div class="c-label" style="margin-top:18px">Use it from your own app</div>
        <pre class="c-code">${escapeHtml(code)}</pre>
        <button type="button" class="btn tiny" id="c-copy-code">Copy API call</button>
      </div>`;
    $('c-copy-link').onclick = () => { navigator.clipboard?.writeText(location.origin + '/' + play); $('c-copy-link').textContent = 'Copied ✓'; };
    $('c-copy-code').onclick = () => { navigator.clipboard?.writeText(code); $('c-copy-code').textContent = 'Copied ✓'; };
  } catch (e) {
    $('c-out').innerHTML = `<div class="c-empty bad">Could not create the game: ${escapeHtml(e.message)}</div>`;
  }
  btn.disabled = false; btn.textContent = 'Create my variant →';
}
function escapeHtml(s) { return String(s).replace(/[&<>"']/g, c => ({'&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;'}[c])); }

let wired = false;
export async function startCreate() {
  if (!wired) {
    wired = true;
    $('c-go').onclick = create;
    $('c-name').addEventListener('keydown', e => { if (e.key === 'Enter') create(); });
  }
  renderTemplates(); renderColours();
  if (!info) {
    renderOptions();
    try { info = Object.fromEntries((await (await fetch('/api/games')).json()).games.map(g => [g.id, g])); } catch { info = {}; }
    renderTemplates(); renderOptions();
  } else renderOptions();
}
