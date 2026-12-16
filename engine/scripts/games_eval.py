"""Scoreboard for the four new games: single model draws on fixed requests,
judged by each game's checker. Reports valid %, on target %, mean reward.

Usage: uv run python scripts/games_eval.py [N_PER_COMBO] [model] [out.jsonl]
"""
import json
import random
import sys
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from qedrift.fireworks import GLM_FLASH, chat
from qedrift.games_engine import GAMES

N = int(sys.argv[1]) if len(sys.argv) > 1 else 6
MODEL = sys.argv[2] if len(sys.argv) > 2 and sys.argv[2] else GLM_FLASH
OUT = Path(sys.argv[3]) if len(sys.argv) > 3 else Path(f"runs/games-{MODEL.split('/')[-1]}.jsonl")
EXTRA = {"reasoning_effort": "low"} if MODEL == GLM_FLASH else {}

combos = [(g, d, f) for g, mod in GAMES.items() for d in mod.LEVELS for f in mod.SKILLS_FOR[d]]
rng = random.Random(23)
REQS = [c for c in combos for _ in range(N)]
rng.shuffle(REQS)


def one(req):
    g, diff, focus = req
    mod = GAMES[g]
    try:
        txt, usage, secs = chat(MODEL, [{"role": "system", "content": mod.SYSTEM},
                                        {"role": "user", "content": mod.request_text(diff, focus)}],
                                max_tokens=1500 if MODEL == GLM_FLASH else 80, temperature=1.0, **EXTRA)
    except Exception as e:
        return {"req": req, "reward": 0.0, "stage": "api_error", "error": str(e)[:120]}
    r, info = mod.score(txt, diff, focus)
    return {"req": req, "reward": r, "secs": round(secs, 2), "tokens": usage.get("completion_tokens"), **info}


t = time.time()
with ThreadPoolExecutor(10) as ex:
    res = list(ex.map(one, REQS))
OUT.parent.mkdir(exist_ok=True)
with OUT.open("w") as f:
    for r in res:
        f.write(json.dumps(r, ensure_ascii=False, default=str) + "\n")
print(f"{MODEL.split('/')[-1]}: {len(res)} requests in {time.time() - t:.0f}s")
for g in GAMES:
    rs = [r for r in res if r["req"][0] == g]
    n = len(rs)
    print(f"  {g:7} valid {sum(r['reward'] >= 0.4 for r in rs) / n:5.0%}   on target {sum(r['reward'] >= 0.999 for r in rs) / n:5.0%}   reward {sum(r['reward'] for r in rs) / n:.3f}")
