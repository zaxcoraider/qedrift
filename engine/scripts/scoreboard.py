"""Scoreboard on the same 50 requests: solvable, ON TARGET, mean reward.

On target = solvable + pushes inside the requested difficulty band + uses the
requested skill + not trivial (reward == 1.0). Includes the random generator
(one draw per request, no aiming) as the no-AI baseline.
Usage: uv run python scripts/scoreboard.py runs/baseline-*.jsonl
"""
import json
import random
import sys

from qedrift.generate import sample
from qedrift.reward import score

def block(rows):
    return "```\n" + "\n".join(rows) + "\n```" if rows else ""

def report(name, items):
    rs = [score(block(rows), d, f)[0] for rows, d, f in items]
    n = len(rs)
    print(f"{name:28} solvable {sum(r >= 0.4 for r in rs) / n:5.0%}   on target {sum(r >= 0.999 for r in rs) / n:5.0%}   reward {sum(rs) / n:.3f}")

reqs = None
for path in sys.argv[1:]:
    R = [json.loads(l) for l in open(path)]
    reqs = reqs or [r["req"] for r in R]
    report(path.split("baseline-")[-1].removesuffix(".jsonl"), [(r.get("rows"), r["req"][0], r["req"][1]) for r in R])

rng = random.Random(99)
gen = []
for d, f, *_ in reqs:
    s = None
    while not s:
        s = sample(rng)
    gen.append((s[0], d, f))
report("random generator (no AI)", gen)
