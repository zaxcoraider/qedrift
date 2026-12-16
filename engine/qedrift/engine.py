"""The engine: play log in, proven level out.

1. Read the player (Rune + plain facts) -> plan (difficulty, skill).
2. Ask the level model for N candidates in parallel.
3. The solver checks each; keep solvable ones; pick the one closest to the
   wanted difficulty. Return the level with its proof (full solution).
"""
from __future__ import annotations

import os
import time
from concurrent.futures import ThreadPoolExecutor
from dataclasses import asdict, dataclass

from .fireworks import FireworksError, chat
from .generate import label
from .level import LevelError, parse, render
from .prompting import SYSTEM, extract_level, request_text
from .reader import Plan, PlayLog, plan_next
from .reward import score
from .solver import solve

# Best measured model so far (see README results). Override with QD_DESIGNER.
DESIGNER = os.environ.get("QD_DESIGNER", "accounts/zax/models/glm-starter-sl-qedrift-sft-v1")
TARGET_PUSHES = {"easy": (2, 3), "medium": (4, 7), "hard": (8, 14)}
BOXES = {"easy": 1, "medium": 2, "hard": 2}
SIZE = {"easy": 7, "medium": 8, "hard": 9}


@dataclass
class Candidate:
    rows: list[str] | None
    status: str            # solvable / unsolvable / invalid / no_level / api_error / too_hard_to_check
    pushes: int = 0
    moves: str = ""
    error: str = ""


def _one(model: str, plan: Plan, extra: dict) -> Candidate:
    boxes = BOXES[plan.difficulty]
    if plan.focus == "pushing crates in the right order":
        boxes = max(boxes, 2)      # order needs at least two crates
    req = request_text(plan.difficulty, plan.focus, boxes, SIZE[plan.difficulty])
    try:
        txt, _, _ = chat(model, [{"role": "system", "content": SYSTEM}, {"role": "user", "content": req}],
                         max_tokens=600, temperature=1.0, **extra)
    except FireworksError as e:
        return Candidate(None, "api_error", error=str(e)[:200])
    rows = extract_level(txt)
    if not rows:
        return Candidate(None, "no_level")
    try:
        lv = parse(rows)
    except LevelError as e:
        return Candidate(rows, "invalid", error=str(e))
    res = solve(lv, limit=60_000)
    if res.status == "limit":
        return Candidate(rows, "too_hard_to_check")
    if not res.solved:
        return Candidate(rows, "unsolvable")
    return Candidate(render(lv).split("\n"), "solvable", res.pushes, res.moves)


def _distance(c: Candidate, difficulty: str) -> int:
    lo, hi = TARGET_PUSHES[difficulty]
    return 0 if lo <= c.pushes <= hi else min(abs(c.pushes - lo), abs(c.pushes - hi))


def _reward(c: Candidate, plan: Plan) -> float:
    """Same score the training uses: solvable + difficulty band + requested skill + not trivial."""
    return score("```\n" + "\n".join(c.rows) + "\n```", plan.difficulty, plan.focus)[0]


def make_level(plan: Plan, n: int = 8, model: str = DESIGNER, extra: dict | None = None,
               top_up: int = 4) -> dict:
    """Draft n levels in parallel, prove each, pick the best fit. If no proven
    draft hits the plan exactly, ask for one extra batch of `top_up` drafts
    (only then, so the usual cost stays n calls)."""
    t = time.perf_counter()
    draft = lambda _: _one(model, plan, extra or {})
    with ThreadPoolExecutor(n) as ex:
        cands = list(ex.map(draft, range(n)))
    rewards = {id(c): _reward(c, plan) for c in cands if c.status == "solvable"}
    topped_up = 0
    if top_up and not any(r >= 0.999 for r in rewards.values()):
        with ThreadPoolExecutor(top_up) as ex:
            more = list(ex.map(draft, range(top_up)))
        cands += more
        topped_up = top_up
        rewards.update({id(c): _reward(c, plan) for c in more if c.status == "solvable"})
    good = [c for c in cands if c.status == "solvable"]
    tally = {s: sum(c.status == s for c in cands) for s in {c.status for c in cands}}
    drafts = [{"rows": c.rows, "status": c.status, "pushes": c.pushes, "error": c.error,
               "reward": rewards.get(id(c))} for c in cands]
    out = {"plan": asdict(plan), "candidates": len(cands), "topped_up": topped_up, "tally": tally,
           "drafts": drafts, "seconds": round(time.perf_counter() - t, 2)}
    if not good:
        return {**out, "level": None}
    best = min(good, key=lambda c: (-rewards[id(c)], _distance(c, plan.difficulty), -c.pushes))
    best_reward = rewards[id(best)]
    lv = parse(best.rows)
    feats = label(lv, solve(lv, limit=60_000))
    return {**out, "level": best.rows, "proof": {"moves": best.moves, "pushes": best.pushes},
            "features": feats, "reward": best_reward, "on_target": best_reward >= 0.999}


def next_level(log: PlayLog, n: int = 8, **kw) -> dict:
    """Full loop: read the player, then make a proven level for them."""
    plan = plan_next(log)
    return make_level(plan, n=n, **kw)
