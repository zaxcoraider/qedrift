"""Quick Math on the Qedrift loop: read the player -> draft questions in
parallel -> the checker proves each one and measures it -> pick a round of the
best-fitting questions. Same shape as engine.make_level, different checker."""
from __future__ import annotations

import os
import random
import time
from concurrent.futures import ThreadPoolExecutor
from dataclasses import asdict, dataclass, field

from .fireworks import FireworksError, GLM_FLASH, chat, rune
from .mathq import LEVELS, SKILLS, SKILLS_FOR, SYSTEM, check, extract, fix_skill, pretty, request_text, sample_for, score
from .reader import Plan

# Combined SFT model: 85% on target vs 38% for the base model. Override with QD_MATH_DESIGNER.
COMBINED = "accounts/zax/models/glm-starter-sl-qedrift-combined-v2"
MATH_DESIGNER = os.environ.get("QD_MATH_DESIGNER", COMBINED)
SECONDS_OK = {"easy": 6, "medium": 10, "hard": 16}    # "comfortable" answer time per question

QUESTIONS = {
    "frustrated": {"type": "noul", "instructions": "Is the player frustrated right now?"},
    "about_to_quit": {"type": "noul", "instructions": "Is the player likely to quit the game soon?"},
}


@dataclass
class MathLog:
    difficulty: str                    # difficulty of the round just played
    skill: str
    questions: int = 5
    correct: int = 0
    wrong: int = 0
    skipped: int = 0
    avg_seconds: float = 0
    slowest_seconds: float = 0
    mistakes: list[str] = field(default_factory=list)   # e.g. "(14 − 6) × 7: answered 50, correct 56"

    def to_text(self) -> str:
        return (f"Mental math game, one round of {self.questions} {self.difficulty} questions practising {self.skill}.\n"
                f"correct: {self.correct}, wrong: {self.wrong}, skipped: {self.skipped}. "
                f"average time per question: {self.avg_seconds:.1f} s, slowest: {self.slowest_seconds:.1f} s.\n"
                f"mistakes: {'; '.join(self.mistakes[-5:]) or 'none'}")


def _mistake_skill(log: MathLog) -> str | None:
    """Which skill the mistakes point at (from the checker's labels, not guesses)."""
    counts = {}
    for m in log.mistakes:
        c = check(m.split(":")[0])
        for s in c.skills if c.valid else ():
            counts[s] = counts.get(s, 0) + 1
    return max(counts, key=counts.get) if counts else None


def plan_math(log: MathLog | None, ask=rune) -> Plan:
    if log is None:
        return Plan("easy", "adding and subtracting", "first round: warm-up", {})
    reading = {}
    try:
        ans, _, _ = ask(log.to_text(), QUESTIONS)
        reading = {"frustrated": round(ans["frustrated"]["noul"], 3), "about_to_quit": round(ans["about_to_quit"]["noul"], 3)}
    except Exception:
        pass                                      # facts alone still give a plan
    n = max(1, log.questions)
    acc = log.correct / n
    i = LEVELS.index(log.difficulty)
    weak = _mistake_skill(log)
    too_easy = acc == 1 and log.avg_seconds <= SECONDS_OK[log.difficulty]
    reading.update(accuracy=round(acc, 2), avg_seconds=round(log.avg_seconds, 1),
                   trouble=weak or "none", too_easy=too_easy)
    if acc < 0.6 or log.skipped >= 2 or reading.get("frustrated", 0) > 0.8 or reading.get("about_to_quit", 0) > 0.7:
        i, why = max(0, i - 1), "struggling: step down"
        skill = weak or log.skill
    elif too_easy:
        i, why = min(2, i + 1), "too easy: step up"
        options = [s for s in SKILLS_FOR[LEVELS[i]] if s != log.skill] or list(SKILLS_FOR[LEVELS[i]])
        skill = options[(log.correct + log.questions) % len(options)]
    else:
        why = "about right: hold"
        skill = weak or log.skill
    skill = fix_skill(LEVELS[i], skill)
    if weak:
        why += f", practise {weak}"
    return Plan(LEVELS[i], skill, why, reading)


def normalize_config(config: dict | None) -> dict:
    if not config:
        return {}
    if not isinstance(config, dict):
        raise ValueError("config must be a JSON object")
    out = {}
    for k, v in config.items():
        if k != "max_number":
            raise ValueError(f"math has no option {k!r}; known: max_number")
        if v in (None, "", 0):
            continue
        if v not in (20, 100, 1000):
            raise ValueError("max_number must be one of [20, 100, 1000]")
        out[k] = v
    return out


def _draft(model: str, plan: Plan, extra: dict, config: dict | None = None) -> dict:
    try:
        txt, _, _ = chat(model, [{"role": "system", "content": SYSTEM},
                                 {"role": "user", "content": request_text(plan.difficulty, plan.focus, config=config)}],
                         max_tokens=1500 if model == GLM_FLASH else 60, temperature=1.0, **extra)
    except FireworksError as e:
        return {"expr": None, "status": "api_error", "error": str(e)[:160]}
    expr = extract(txt)
    if not expr:
        return {"expr": None, "status": "no_question"}
    c = check(expr)
    if not c.valid:
        return {"expr": expr, "status": "invalid", "error": c.error}
    r, _ = score(f"```\n{expr}\n```", plan.difficulty, plan.focus, config=config)
    if config and config.get("max_number") and c.max_number > config["max_number"]:
        return {"expr": c.expr, "status": "invalid", "error": f"a number is above {config['max_number']}"}
    return {"expr": c.expr, "status": "valid", "reward": r, "answer": c.answer,
            "difficulty": c.difficulty, "skills": list(c.skills)}


def make_round(plan: Plan, n: int = 10, k: int = 5, model: str | None = None, rng: random.Random | None = None,
               config: dict | None = None) -> dict:
    """n drafts in parallel -> checker -> best k distinct questions for the plan.
    Gaps (fewer than k valid drafts) are filled by the checker-backed generator."""
    config = normalize_config(config)
    model = model or MATH_DESIGNER
    extra = {"reasoning_effort": "low"} if model == GLM_FLASH else {}
    t = time.perf_counter()
    drafts = []
    if n > 0:
        with ThreadPoolExecutor(n) as ex:
            drafts = list(ex.map(lambda _: _draft(model, plan, extra, config), range(n)))
    seen, picked = set(), []
    # 1) model questions that hit the plan exactly
    for d in sorted((d for d in drafts if d["status"] == "valid" and d["reward"] >= 0.999), key=lambda d: -d["reward"]):
        key = d["expr"].replace(" ", "")
        if key not in seen and len(picked) < k:
            seen.add(key)
            d["chosen"] = True
            picked.append({**d, "source": "model"})
    # 2) fill gaps with checker-backed generator questions that hit the plan (labelled "generator")
    rng = rng or random.Random()
    tries = 0
    while len(picked) < k and tries < 50:
        tries += 1
        c = sample_for(rng, plan.difficulty, plan.focus, config=config)
        if c and c.expr.replace(" ", "") not in seen:
            seen.add(c.expr.replace(" ", ""))
            picked.append({"expr": c.expr, "answer": c.answer, "reward": 1.0, "difficulty": c.difficulty,
                           "skills": list(c.skills), "source": "generator"})
    # 3) last resort: best off-target model questions
    for d in sorted((d for d in drafts if d["status"] == "valid"), key=lambda d: -d["reward"]):
        key = d["expr"].replace(" ", "")
        if key not in seen and len(picked) < k:
            seen.add(key)
            d["chosen"] = True
            picked.append({**d, "source": "model"})
    questions = [{"text": pretty(q["expr"]), "answer": q["answer"], "source": q["source"],
                  "on_target": q["reward"] >= 0.999} for q in picked]
    tally = {s: sum(d["status"] == s for d in drafts) for s in {d["status"] for d in drafts}}
    on_target = sum(q["on_target"] for q in questions)
    return {"plan": asdict(plan), "questions": questions, "candidates": n, "tally": tally,
            "drafts": [{**d, "text": pretty(d["expr"]) if d.get("status") == "valid" else d.get("expr")} for d in drafts],
            "from_model": sum(q["source"] == "model" for q in questions), "on_target": on_target,
            "model": model.split("/")[-1], "config": config, "seconds": round(time.perf_counter() - t, 2)}


def next_round(raw_log: dict | None, **kw) -> dict:
    log = None
    if raw_log:
        keys = MathLog.__dataclass_fields__.keys()
        log = MathLog(**{k: v for k, v in raw_log.items() if k in keys})
        if log.difficulty not in LEVELS:
            log.difficulty = "easy"
        if log.skill not in SKILLS:
            log.skill = "adding and subtracting"
    return make_round(plan_math(log), **kw)
