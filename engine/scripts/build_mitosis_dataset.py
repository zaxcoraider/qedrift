"""Training rows for the Mitosis Grid designer model (game #7).
Every row is generator-proven on target (checker = exact Life simulation).

Usage: uv run python scripts/build_mitosis_dataset.py OUT.jsonl [per_combo] [seed]
  per_combo 80 -> 8 combos -> ~640 rows
"""
import json
import random
import sys
import time
from collections import Counter
from pathlib import Path

from qedrift import mitosis

OUT = Path(sys.argv[1]) if len(sys.argv) > 1 else Path("../data/generated/mitosis-v1.jsonl")
PER = int(sys.argv[2]) if len(sys.argv) > 2 else 80
rng = random.Random(int(sys.argv[3]) if len(sys.argv) > 3 else 0)

rows, seen = [], set()
t = time.time()
counts = Counter()
for diff in mitosis.LEVELS:
    for focus in mitosis.SKILLS_FOR[diff]:
        got, misses, tries = 0, 0, 0
        while got < PER and misses < 20000 and tries < 400000:
            tries += 1
            c = mitosis.sample_for(rng, diff, focus, tries=40)
            if c is None:
                misses += 1
                continue
            key = json.dumps(c.features(), sort_keys=True, default=str)
            if key in seen:
                misses += 1
                continue
            seen.add(key)
            got += 1
            misses = 0
            counts[(diff, focus)] += 1
            rows.append({"messages": [
                {"role": "system", "content": mitosis.SYSTEM},
                {"role": "user", "content": mitosis.request_text(diff, focus)},
                {"role": "assistant", "content": mitosis.answer_text(c)},
            ], "meta": {"game": "mitosis", "difficulty": diff, "focus": focus, **c.features()}})
        print(f"{diff}/{focus}: {got} rows")
rng.shuffle(rows)
OUT.parent.mkdir(parents=True, exist_ok=True)
with OUT.open("w") as f:
    for r in rows:
        f.write(json.dumps(r, ensure_ascii=False) + "\n")
print(f"wrote {len(rows)} rows to {OUT} in {time.time() - t:.0f}s")
