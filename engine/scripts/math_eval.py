"""Quick Math scoreboard: single model draws on fixed requests, every answer
checked. Reports valid %, on target % (right difficulty + skill + not trivial),
mean reward, and unique questions (variety).

Usage: uv run python scripts/math_eval.py [N] [model] [out.jsonl]
"""
import json
import random
import sys
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from qedrift.fireworks import GLM_FLASH, chat
from qedrift.mathq import SKILLS_FOR, SYSTEM, extract, request_text, score

N = int(sys.argv[1]) if len(sys.argv) > 1 else 60
MODEL = sys.argv[2] if len(sys.argv) > 2 and sys.argv[2] else GLM_FLASH
OUT = Path(sys.argv[3]) if len(sys.argv) > 3 else Path(f"runs/math-{MODEL.split('/')[-1]}.jsonl")
EXTRA = {"reasoning_effort": "low"} if MODEL == GLM_FLASH else {}

combos = [(d, s) for d, ss in SKILLS_FOR.items() for s in ss]
rng = random.Random(11)
REQS = [combos[i % len(combos)] for i in range(N)]
rng.shuffle(REQS)


def one(req):
    diff, skill = req
    try:
        txt, usage, secs = chat(MODEL, [{"role": "system", "content": SYSTEM},
                                        {"role": "user", "content": request_text(diff, skill)}],
                                max_tokens=1500 if MODEL == GLM_FLASH else 60, temperature=1.0, **EXTRA)
    except Exception as e:
        return {"req": req, "reward": 0.0, "stage": "api_error", "error": str(e)[:120]}
    r, info = score(txt, diff, skill)
    return {"req": req, "reward": r, "expr": extract(txt), "secs": round(secs, 2),
            "tokens": usage.get("completion_tokens"), **info}


t = time.time()
with ThreadPoolExecutor(10) as ex:
    res = list(ex.map(one, REQS))
OUT.parent.mkdir(exist_ok=True)
with OUT.open("w") as f:
    for r in res:
        f.write(json.dumps(r, ensure_ascii=False) + "\n")
n = len(res)
valid = sum(r["reward"] >= 0.4 for r in res)
on = sum(r["reward"] >= 0.999 for r in res)
uniq = len({(r.get("expr") or "").replace(" ", "") for r in res if r["reward"] >= 0.4})
secs = [r["secs"] for r in res if "secs" in r]
toks = [r["tokens"] for r in res if r.get("tokens")]
print(f"{MODEL.split('/')[-1]}: {n} requests in {time.time() - t:.0f}s")
print(f"  valid {valid / n:.0%}   on target {on / n:.0%}   reward {sum(r['reward'] for r in res) / n:.3f}   unique {uniq}/{valid}")
if secs:
    print(f"  median time {sorted(secs)[len(secs) // 2]:.1f}s   avg output tokens {sum(toks) / max(1, len(toks)):.0f}")
