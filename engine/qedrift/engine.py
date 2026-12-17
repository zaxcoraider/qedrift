"""The engine: play log in, proven level out.

1. Read the player (Rune + plain facts) -> plan (difficulty, skill).
2. Ask the level model for N candidates in parallel.
3. The solver checks each; keep solvable ones; pick the one closest to the
   wanted difficulty. Return the level with its proof (full solution).
"""
from __future__ import annotations

import json
import os
import random
import time
from concurrent.futures import ThreadPoolExecutor
from dataclasses import asdict, dataclass
from pathlib import Path

from .fireworks import FireworksError, chat
from .generate import label
from .level import LevelError, parse, render
from .prompting import SYSTEM, extract_level, request_text
from .reader import Plan, PlayLog, plan_next
from .reward import score
from .solver import solve

# Best measured model so far (see README results): one combined SFT run on all
# games + math. Override with QD_DESIGNER.
COMBINED = "accounts/zax/models/glm-starter-sl-qedrift-combined-v2"
DESIGNER = os.environ.get("QD_DESIGNER", COMBINED)
TARGET_PUSHES = {"easy": (2, 3), "medium": (4, 7), "hard": (8, 14)}
BOXES = {"easy": 1, "medium": 2, "hard": 2}
SIZE = {"easy": 7, "medium": 8, "hard": 9}
POOL_PATH = Path(__file__).resolve().parents[2] / "shared" / "pool.json"
_pool = None
_last_shape: dict[str, str] = {}      # player key -> last level served (avoid repeats)


def pool_levels(difficulty: str, focus: str) -> list[dict]:
    """Pre-generated, solver-proven, on-target levels for this (difficulty, skill)."""
    global _pool
    if _pool is None:
        try:
            _pool = json.loads(POOL_PATH.read_text())
        except (OSError, ValueError):
            _pool = []
    return [p for p in _pool if p["difficulty"] == difficulty and p["focus"] == focus]


def fallback_level(plan: Plan, player: str = "default") -> dict | None:
    """Instant proven level for the plan: from the pool first, else the live generator."""
    picks = pool_levels(plan.difficulty, plan.focus)
    if picks:
        last = _last_shape.get(player)
        choices = [p for p in picks if "\n".join(p["rows"]) != last] or picks
        p = random.choice(choices)
        rows, feats = p["rows"], p["features"]
    else:
        from .generate import sample_for
        s = sample_for(random.Random(), plan.difficulty, plan.focus)
        if not s:
            return None
        rows, feats = s
    lv = parse(rows)
    res = solve(lv, limit=60_000)
    r, _ = score("```\n" + "\n".join(rows) + "\n```", plan.difficulty, plan.focus)
    _last_shape[player] = "\n".join(rows)
    return {"level": rows, "proof": {"moves": res.moves, "pushes": res.pushes}, "features": feats,
            "reward": r, "on_target": r >= 0.999, "source": "solver-generator"}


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
                         max_tokens=600, **{"temperature": 1.0, **extra})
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
               batch: int = 4, player: str = "default") -> dict:
    """Progressive generation: draft `batch` levels in parallel, prove each, and
    stop as soon as a proven draft hits the plan exactly (reward 1.0). If none
    does, ask for another batch up to n drafts in total (first batch is a bit
    cooler for coherence, later batches warmer for variety). Pick the best fit;
    if nothing is solvable, serve a proven level from the pool (same plan)."""
    t = time.perf_counter()
    cands: list[Candidate] = []
    rewards: dict[int, float] = {}
    batches = 0
    n = n if n <= 0 else max(batch, n)          # n == 0: no model calls, pool level only
    for start in range(0, n, batch):
        temp = 0.7 if start == 0 else 1.0
        kw = {**(extra or {}), "temperature": temp}
        with ThreadPoolExecutor(batch) as ex:
            got = list(ex.map(lambda _: _one(model, plan, kw), range(batch)))
        batches += 1
        cands += got
        rewards.update({id(c): _reward(c, plan) for c in got if c.status == "solvable"})
        if any(r >= 0.999 for r in rewards.values()):
            break
    good = [c for c in cands if c.status == "solvable"]
    tally = {s: sum(c.status == s for c in cands) for s in {c.status for c in cands}}
    drafts = [{"rows": c.rows, "status": c.status, "pushes": c.pushes, "error": c.error,
               "reward": rewards.get(id(c))} for c in cands]
    out = {"plan": asdict(plan), "candidates": len(cands), "batches": batches, "tally": tally,
           "drafts": drafts, "seconds": round(time.perf_counter() - t, 2)}
    if not good:
        fb = fallback_level(plan, player)
        return {**out, "level": None} if not fb else {**out, "fallback": fb, "level": fb["level"],
                                                      "proof": fb["proof"], "features": fb["features"],
                                                      "reward": fb["reward"], "on_target": fb["on_target"],
                                                      "source": "solver-generator"}
    best = min(good, key=lambda c: (-rewards[id(c)], _distance(c, plan.difficulty), -c.pushes))
    best_reward = rewards[id(best)]
    lv = parse(best.rows)
    feats = label(lv, solve(lv, limit=60_000))
    _last_shape[player] = "\n".join(best.rows)
    return {**out, "level": best.rows, "proof": {"moves": best.moves, "pushes": best.pushes},
            "features": feats, "reward": best_reward, "on_target": best_reward >= 0.999,
            "source": "trained-model"}


def next_level(log: PlayLog, n: int = 8, **kw) -> dict:
    """Full loop: read the player, then make a proven level for them."""
    plan = plan_next(log)
    return make_level(plan, n=n, **kw)
