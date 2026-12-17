"""What the PRODUCT returns for the four newer games: run next_puzzle (drafts ->
checker -> pick best fit -> generator fill) for every game x difficulty x skill
and score the chosen puzzle. Reports on-target %, how often the model made it
(vs the checker's generator), and time.

Usage: uv run python scripts/games_engine_eval.py [N_PER_COMBO] [out.jsonl]
"""
import json
import sys
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from qedrift.games_engine import GAMES, next_puzzle
from qedrift.reader import Plan

N = int(sys.argv[1]) if len(sys.argv) > 1 else 2
OUT = Path(sys.argv[2]) if len(sys.argv) > 2 else Path("runs/games-engine-eval.jsonl")

REQS = [(g, d, f) for g, mod in GAMES.items() for d in mod.LEVELS for f in mod.SKILLS_FOR[d] for _ in range(N)]


def one(req):
    g, d, f = req
    mod = GAMES[g]
    t = time.perf_counter()
    out = next_puzzle(g, n=10, k=1, plan=Plan(d, f, "eval", {}))
    secs = time.perf_counter() - t
    if not out["puzzles"]:
        return {"req": req, "reward": 0.0, "source": "none", "secs": round(secs, 1),
                "tally": out["tally"], "model": out["model"]}
    p = out["puzzles"][0]
    r, _ = mod.score(p["answer_text"], d, f)
    return {"req": req, "reward": r, "source": p["source"], "secs": round(secs, 1),
            "tally": out["tally"], "model": out["model"]}


t = time.time()
with ThreadPoolExecutor(2) as ex:
    results = list(ex.map(one, REQS))
Path(OUT).parent.mkdir(exist_ok=True)
with open(OUT, "w") as f:
    for r in results:
        f.write(json.dumps(r) + "\n")
print(f"games engine loop, {len(results)} requests in {time.time() - t:.0f}s")
for g in GAMES:
    rs = [r for r in results if r["req"][0] == g]
    n = len(rs)
    tgt = sum(r["reward"] >= 0.999 for r in rs)
    fm = sum(r["source"] == "model" for r in rs)
    print(f"  {g:<7} on target {tgt / n:5.0%}   from model {fm / n:5.0%}   "
          f"empty {sum(r['source'] == 'none' for r in rs)}   avg {sum(r['secs'] for r in rs) / n:.1f}s")
for r in results:
    if r["source"] == "none":
        print("  EMPTY:", r["req"], r["tally"])
