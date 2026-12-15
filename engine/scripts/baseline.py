"""Risk test 2: how many levels from a model are valid and solvable?

Usage: uv run python scripts/baseline.py [N] [model] [effort|default]
Writes results to runs/baseline-<model>.jsonl (runs/ is gitignored).
"""
import json
import random
import sys
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from qedrift import LevelError, difficulty, parse, solve
from qedrift.fireworks import GLM_FLASH, FireworksError, chat
from qedrift.prompting import SYSTEM, extract_level, request_text

N = int(sys.argv[1]) if len(sys.argv) > 1 else 50
MODEL = sys.argv[2] if len(sys.argv) > 2 else GLM_FLASH
EFFORT = sys.argv[3] if len(sys.argv) > 3 else "low"   # "default" = do not send reasoning_effort
EXTRA = {} if EFFORT == "default" else {"reasoning_effort": EFFORT}
random.seed(7)
REQS = [(random.choice(["easy", "medium", "hard"]),
         random.choice(["ice slides", "keeping crates out of corners", "pushing crates in the right order"]),
         random.choice([1, 2, 3]), random.choice([6, 7, 8, 9])) for _ in range(N)]


def one(req):
    diff, focus, boxes, size = req
    try:
        txt, usage, secs = chat(MODEL, [{"role": "system", "content": SYSTEM},
                                        {"role": "user", "content": request_text(diff, focus, boxes, size)}],
                                max_tokens=4000, temperature=1.0, **EXTRA)
    except FireworksError as e:
        return {"req": req, "stage": "api_error", "error": str(e)[:200]}
    rows = extract_level(txt)
    out = {"req": req, "rows": rows, "secs": round(secs, 1), "tokens": usage.get("completion_tokens")}
    if not rows:
        return {**out, "stage": "no_level"}
    try:
        lv = parse(rows)
    except LevelError as e:
        return {**out, "stage": "invalid", "error": str(e)}
    res = solve(lv, limit=100_000)
    out["stage"] = {"solved": "solvable", "unsolvable": "unsolvable", "limit": "too_hard_to_check"}[res.status]
    if res.solved:
        out["difficulty"] = difficulty(lv, res)
    return out


t = time.time()
with ThreadPoolExecutor(10) as ex:
    results = list(ex.map(one, REQS))
Path("runs").mkdir(exist_ok=True)
name = MODEL.split("/")[-1]
with open(f"runs/baseline-{name}.jsonl", "w") as f:
    for r in results:
        f.write(json.dumps(r) + "\n")

from collections import Counter
c = Counter(r["stage"] for r in results)
print(f"model {name}, {N} levels in {time.time() - t:.0f}s")
for k in ["solvable", "unsolvable", "invalid", "no_level", "too_hard_to_check", "api_error"]:
    print(f"  {k:18} {c.get(k, 0):3}  ({100 * c.get(k, 0) / N:.0f}%)")
errs = Counter(r.get("error", "") .split(":")[0] for r in results if r["stage"] == "invalid")
print("  invalid reasons:", dict(errs.most_common(5)))
sol = [r for r in results if r["stage"] == "solvable"]
if sol:
    pushes = sorted(r["difficulty"]["pushes"] for r in sol)
    print("  pushes in solvable levels:", pushes)
    trivial = sum(1 for p in pushes if p <= 2)
    print(f"  trivial (<=2 pushes): {trivial}")
toks = [r["tokens"] for r in results if r.get("tokens")]
if toks:
    print(f"  avg output tokens {sum(toks) / len(toks):.0f}, est cost ${sum(toks) * 0.5e-6 + N * 200 * 0.15e-6:.3f}")
