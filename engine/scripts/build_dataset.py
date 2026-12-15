"""Build a chat-format training set of solver-proven levels.

Usage: uv run python scripts/build_dataset.py N_PER_DIFFICULTY OUT.jsonl [seed]
Each row: system rules + request (difficulty, skill, boxes, size) -> level.
Every level in the file has been solved by the solver; labels come from the solution.
"""
import json
import random
import sys
from pathlib import Path

from qedrift.generate import sample
from qedrift.prompting import SYSTEM, request_text

n_per = int(sys.argv[1])
out = Path(sys.argv[2])
rng = random.Random(int(sys.argv[3]) if len(sys.argv) > 3 else 0)

buckets = {"easy": [], "medium": [], "hard": []}
seen = set()
while any(len(b) < n_per for b in buckets.values()):
    s = sample(rng)
    if not s:
        continue
    rows, lab = s
    key = "\n".join(rows)
    if key in seen or len(buckets[lab["difficulty"]]) >= n_per:
        continue
    seen.add(key)
    buckets[lab["difficulty"]].append((rows, lab))

rows_out = []
for diff, items in buckets.items():
    for rows, lab in items:
        rows_out.append({"messages": [
            {"role": "system", "content": SYSTEM},
            {"role": "user", "content": request_text(diff, lab["focus"], lab["boxes"], lab["size"])},
            {"role": "assistant", "content": "```\n" + "\n".join(rows) + "\n```"},
        ], "meta": lab})
rng.shuffle(rows_out)
out.parent.mkdir(parents=True, exist_ok=True)
with out.open("w") as f:
    for r in rows_out:
        f.write(json.dumps(r) + "\n")
print(f"wrote {len(rows_out)} rows to {out}")
