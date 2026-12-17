/* Quick Math: rounds of five checked questions. After each round the play log
   (accuracy, speed, mistakes) goes to /api/math and the engine builds the next
   round for this player. */
const $ = id => document.getElementById(id);
const pct = x => Math.round(x * 100);

let round = null, roundNo = 0, idx = 0, results = [], qStart = 0, busy = false, listeners = false;
let custom = null, startedKey = null;   // a Quick Math game created on the Create page

function setFeedback(text, kind = '') {
  $('m-feedback').textContent = text;
  $('m-feedback').className = `m-feedback ${kind}`;
}

function drawDots() {
  $('m-dots').innerHTML = round.questions.map((_, i) => {
    const r = results[i];
    const cls = r ? (r.correct ? 'ok' : r.skipped ? 'skip' : 'bad') : i === idx ? 'now' : '';
    return `<li class="${cls}"></li>`;
  }).join('');
}

function showQuestion() {
  const q = round.questions[idx];
  $('m-q').textContent = `${q.text} = ?`;
  $('m-input').value = '';
  $('m-input').focus({preventScroll: true});
  qStart = performance.now();
  drawDots();
}

function showPanel(d) {
  const r = d.plan?.reading || {};
  if ('accuracy' in r) {
    const bar = (name, v, hot) => `<div class="bar ${hot && v > .6 ? 'hot' : ''}"><div class="lbl"><span>${name}</span><span>${pct(v)}%</span></div><div class="track"><div class="fill" style="width:${pct(v)}%"></div></div></div>`;
    $('m-reading').classList.remove('muted');
    $('m-reading').innerHTML =
      bar('Accuracy', r.accuracy, false) +
      ('frustrated' in r ? bar('Frustrated', r.frustrated, true) + bar('About to quit', r.about_to_quit, true) : '') +
      `<div style="margin-top:8px"><span class="chip">avg ${r.avg_seconds}s per question</span><span class="chip">trouble: ${r.trouble}</span>${r.too_easy ? '<span class="chip">too easy</span>' : ''}</div>` +
      `<div class="muted small-note">${'frustrated' in r ? 'Read by Rune + facts from your round' : 'Read from the facts of your round'}</div>`;
  }
  $('m-why').classList.remove('muted');
  $('m-why').innerHTML = `<b>${d.plan.difficulty}</b> · ${d.plan.focus}<div class="muted">${d.plan.reason}</div>`;
  const t = d.tally || {};
  $('m-source').textContent = d.candidates
    ? `${d.candidates} drafts by ${d.model}: ${t.valid || 0} valid. This round: ${d.from_model} from the model, ${5 - d.from_model} from the checker's generator, ${d.on_target}/5 on target.`
    : `This round came from the checker's generator (${d.on_target}/5 on target).`;
  const label = {valid: '✓', invalid: '✗ broken', no_question: '✗ no question', api_error: '✗ error'};
  $('m-drafts').innerHTML = (d.drafts || []).map(dr => {
    const on = dr.status === 'valid' && dr.reward >= 0.999;
    const cls = dr.chosen ? 'chosen' : dr.status === 'valid' ? (on ? 'pass' : 'off') : 'fail';
    const tail = dr.status === 'valid' ? `= ${dr.answer} · ${dr.difficulty}${on ? ' · on target' : ''}${dr.chosen ? ' · ★ used' : ''}` : (dr.error || '');
    return `<li class="${cls}"><span class="m-dt">${label[dr.status] || dr.status} ${dr.text || '—'}</span><span class="m-dm">${tail}</span></li>`;
  }).join('');
}

function load(d) {
  round = d; roundNo++; idx = 0; results = [];
  $('m-round').textContent = `Round ${roundNo}`;
  $('m-diff').textContent = d.plan.difficulty;
  $('m-skill').textContent = d.plan.focus;
  showPanel(d);
  setFeedback('');
  showQuestion();
}

async function fetchRound(body) {
  if (custom?.config && Object.keys(custom.config).length) body = {...body, config: custom.config};
  const r = await fetch('/api/math', {method: 'POST', headers: {'Content-Type': 'application/json'}, body: JSON.stringify(body)});
  const j = await r.json();
  if (!r.ok || !j.questions) throw new Error(j.error || j.detail || `HTTP ${r.status}`);
  return j;
}

function answer(skipped) {
  if (busy || !round) return;
  const q = round.questions[idx];
  const raw = $('m-input').value.trim();
  if (!skipped && !/^-?\d+$/.test(raw)) { setFeedback('Type a whole number, for example 42 or -7.', 'warn'); return; }
  const secs = (performance.now() - qStart) / 1000;
  const given = skipped ? null : parseInt(raw, 10);
  const correct = !skipped && given === q.answer;
  results.push({text: q.text, given, answer: q.answer, correct, skipped, secs});
  setFeedback(correct ? 'Correct' : skipped ? `Skipped. Answer: ${q.answer}` : `Not quite. ${q.text} = ${q.answer}`, correct ? 'ok' : 'bad');
  idx++;
  if (idx < round.questions.length) { setTimeout(showQuestion, correct ? 350 : 1100); drawDots(); }
  else { drawDots(); setTimeout(finish, correct ? 500 : 1300); }
}

async function finish() {
  busy = true;
  const times = results.map(r => r.secs);
  const log = {
    difficulty: round.plan.difficulty, skill: round.plan.focus, questions: results.length,
    correct: results.filter(r => r.correct).length,
    wrong: results.filter(r => !r.correct && !r.skipped).length,
    skipped: results.filter(r => r.skipped).length,
    avg_seconds: +(times.reduce((a, b) => a + b, 0) / times.length).toFixed(1),
    slowest_seconds: +Math.max(...times).toFixed(1),
    mistakes: results.filter(r => !r.correct && !r.skipped).map(r => `${r.text}: answered ${r.given}, correct ${r.answer}`),
  };
  $('ov-title').textContent = `${log.correct} of ${log.questions} correct`;
  $('ov-body').textContent = 'Reading how that went and building your next round…';
  $('overlay').classList.remove('hidden');
  try {
    const next = await fetchRound({log});
    $('overlay').classList.add('hidden');
    load(next);
  } catch (e) {
    $('ov-body').textContent = `Could not get a round: ${e.message}. Retrying…`;
    setTimeout(() => { busy = false; finish(); }, 2000);
    return;
  }
  busy = false;
}

export function startMath(opts = null) {
  if (!listeners) {
    listeners = true;
    $('m-form').addEventListener('submit', e => { e.preventDefault(); answer(false); });
    $('m-skip').onclick = () => answer(true);
  }
  const key = JSON.stringify(opts || null);
  $('math').style.setProperty('--accent', (opts && opts.color) || '#35C6F5');
  $('m-title').textContent = (opts && opts.name) || 'Quick Math';
  if (startedKey === key) { $('m-input').focus({preventScroll: true}); return; }
  startedKey = key; custom = opts; round = null; roundNo = 0; busy = false;
  fetchRound({}).then(load).catch(e => { $('m-q').textContent = `Could not load: ${e.message}`; });
}
