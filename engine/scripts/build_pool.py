"""Pre-generate a pool of solver-proven, ON-TARGET levels for every
(difficulty, skill) pair. The engine uses it as an instant, good fallback and
as the first level — so the player always gets a proven level that fits.

Usage: uv run python scripts/build_pool.py [PER_COMBO] [OUT.json]
"""
import json
import random
import sys
import time
from pathlib import Path

from qedrift.generate import FOCI, sample_for
from qedrift.level import parse
from qedrift.reward import score

PER = int(sys.argv[1]) if len(sys.argv) > 1 else 6
OUT = Path(sys.argv[2]) if len(sys.argv) > 2 else Path(__file__).resolve().parents[2] / "shared" / "pool.json"

rng = random.Random(20261216)
pool = []
t = time.time()
for diff in ("easy", "medium", "hard"):
    for focus in FOCI:
        got, seen, tries = 0, set(), 0
        while got < PER and tries < 400:
            tries += 1
            s = sample_for(rng, diff, focus, tries=40)
            if not s:
                continue
            rows, lab = s
            key = "\n".join(rows)
            if key in seen:
                continue
            r, info = score("```\n" + key + "\n```", diff, focus)
            if r < 0.999:
                continue
            seen.add(key)
            got += 1
            pool.append({"difficulty": diff, "focus": focus, "rows": rows, "reward": r, "features": lab})
        print(f"{diff:6} {focus:34} {got}/{PER}  ({tries} tries, {time.time() - t:.0f}s)")

OUT.parent.mkdir(parents=True, exist_ok=True)
OUT.write_text(json.dumps(pool, indent=0))
print(f"wrote {len(pool)} proven on-target levels to {OUT}")
