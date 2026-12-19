"""Scoreboard for game variants (configs): single model draws on fixed requests,
judged by each game's checker with the variant config.

Usage: uv run python scripts/variants_eval.py [N_PER_COMBO] [model] [out.jsonl]
Combos: lights size 6, maze small, maze large (all difficulty x skill combos).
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
OUT = Path(sys.argv[3]) if len(sys.argv) > 3 else Path(f"runs/variants-{MODEL.split('/')[-1]}.jsonl")
EXTRA = {"reasoning_effort": "low"} if MODEL == GLM_FLASH else {}
MAXTOK = 1500

VARIANTS = [("lights", {"size": 6}), ("maze", {"size": "small"}), ("maze", {"size": "large"})]
combos = []
for g, cfg in VARIANTS:
    mod = GAMES[g]
    for d in mod.LEVELS:
        for f in mod.SKILLS_FOR[d]:
            combos.append((g, cfg, d, f))
rng = random.Random(23)
REQS = [c for c in combos for _ in range(N)]
rng.shuffle(REQS)


def one(req):
    g, cfg, diff, focus = req
    mod = GAMES[g]
    try:
        txt, usage, secs = chat(MODEL, [{"role": "system", "content": mod.SYSTEM},
                                        {"role": "user", "content": mod.request_text(diff, focus, config=cfg)}],
                                max_tokens=MAXTOK, temperature=1.0, **EXTRA)
    except Exception as e:
        return {"req": [g, cfg, diff, focus], "reward": 0.0, "stage": "api_error", "error": str(e)[:120]}
    r, info = mod.score(txt, diff, focus, config=cfg)
    return {"req": [g, cfg, diff, focus], "reward": r, "secs": round(secs, 2),
            "tokens": usage.get("completion_tokens"), **info}


t = time.time()
with ThreadPoolExecutor(10) as ex:
    res = list(ex.map(one, REQS))
OUT.parent.mkdir(exist_ok=True)
with OUT.open("w") as f:
    for r in res:
        f.write(json.dumps(r, ensure_ascii=False, default=str) + "\n")
print(f"{MODEL.split('/')[-1]}: {len(res)} requests in {time.time() - t:.0f}s")
for g, cfg in VARIANTS:
    rs = [r for r in res if r["req"][0] == g and r["req"][1] == cfg]
    n = len(rs)
    label = f"{g}-{cfg.get('size')}"
    print(f"  {label:14} valid {sum(r['reward'] >= 0.4 for r in rs) / n:5.0%}   on target {sum(r['reward'] >= 0.999 for r in rs) / n:5.0%}   reward {sum(r['reward'] for r in rs) / n:.3f}")
