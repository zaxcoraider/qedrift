"""What the PRODUCT returns: run the engine loop (8 drafts -> solver -> pick best
fit for the plan) on the same 50 requests the scoreboard uses, and score the
chosen level. This is the number a player actually gets, vs a single model draw.

Usage: uv run python scripts/engine_eval.py [N] [model] [out.jsonl]
"""
import json
import random
import sys
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from qedrift.engine import make_level
from qedrift.reader import Plan
from qedrift.reward import score

N = int(sys.argv[1]) if len(sys.argv) > 1 else 50
MODEL = sys.argv[2] if len(sys.argv) > 2 else None
OUT = Path(sys.argv[3]) if len(sys.argv) > 3 else Path("runs/engine-eval.jsonl")

random.seed(7)
REQS = [(random.choice(["easy", "medium", "hard"]),
         random.choice(["ice slides", "keeping crates out of corners", "pushing crates in the right order"]),
         random.choice([1, 2, 3]), random.choice([6, 7, 8, 9])) for _ in range(N)]


def one(req):
    diff, focus, boxes, size = req
    plan = Plan(diff, focus, "eval", {})
    kw = {"model": MODEL} if MODEL else {}
    t = time.perf_counter()
    out = make_level(plan, n=8, **kw)
    secs = time.perf_counter() - t
    rows = out.get("level")
    r, info = score("```\n" + "\n".join(rows) + "\n```", diff, focus) if rows else (0.0, {"stage": "no_level"})
    return {"req": req, "rows": rows, "reward": r, "info": info, "secs": round(secs, 1),
            "tally": out.get("tally", {}), "source": "model" if rows else "fallback"}


t = time.time()
with ThreadPoolExecutor(8) as ex:
    results = list(ex.map(one, REQS))
Path(OUT).parent.mkdir(exist_ok=True)
with open(OUT, "w") as f:
    for r in results:
        f.write(json.dumps(r) + "\n")
n = len(results)
sol = sum(r["reward"] >= 0.4 for r in results)
tgt = sum(r["reward"] >= 0.999 for r in results)
mean = sum(r["reward"] for r in results) / n
from_model = sum(r["source"] == "model" for r in results)
print(f"engine loop ({MODEL or 'default model'}), {n} requests in {time.time() - t:.0f}s")
print(f"  returned by model {from_model}/{n} ({from_model / n:.0%}), fallback {n - from_model}")
print(f"  solvable {sol / n:.0%}   on target {tgt / n:.0%}   reward {mean:.3f}")
print(f"  avg time per level (parallel 8) {sum(r['secs'] for r in results) / n:.1f}s")
