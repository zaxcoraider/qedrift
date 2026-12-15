"""RL reward: the solver is the teacher.

  0.0  no level / broken level (wrong counts, not enclosed, bad characters)
  0.1  valid level the solver proves UNSOLVABLE (or too big to check)
  0.4  solvable
 +0.3  pushes inside the requested difficulty band (partial credit nearby)
 +0.2  uses the requested skill (ice slides in the proof, or 2+ crates for order)
 +0.1  not trivial (2+ pushes)
Max 1.0. Every number comes from the solver, so the model can't game it by
looking right; it has to be right.
"""
from __future__ import annotations

from .generate import label
from .level import LevelError, parse
from .prompting import extract_level
from .solver import solve

BANDS = {"easy": (2, 3), "medium": (4, 7), "hard": (8, 14)}


def score(text: str, difficulty: str, focus: str, limit: int = 40_000) -> tuple[float, dict]:
    rows = extract_level(text)
    if not rows:
        return 0.0, {"stage": "no_level"}
    try:
        lv = parse(rows)
    except LevelError as e:
        return 0.0, {"stage": "invalid", "why": str(e)}
    res = solve(lv, limit=limit)
    if not res.solved:
        return 0.1, {"stage": res.status}
    feats = label(lv, res)
    r = 0.4
    lo, hi = BANDS[difficulty]
    p = res.pushes
    gap = 0 if lo <= p <= hi else min(abs(p - lo), abs(p - hi))
    r += 0.3 * max(0.0, 1 - gap / 3)
    if focus == "ice slides":
        r += 0.2 if res.slides >= 1 else 0.0
    elif focus == "pushing crates in the right order":
        r += 0.2 if len(lv.boxes) >= 2 else 0.0
    else:
        r += 0.2
    r += 0.1 if p >= 2 else 0.0
    return round(r, 4), {"stage": "solvable", "pushes": p, "slides": res.slides, **feats}
