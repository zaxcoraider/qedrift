"""Quick Math training rows: request (difficulty, skill) -> one checked expression.

Every question in the file was validated by the checker; labels come from it.
Usage: uv run python scripts/build_math_dataset.py N_PER_COMBO OUT.jsonl [seed]
"""
import json
import random
import sys
from pathlib import Path

from qedrift.mathq import SKILLS_FOR, SYSTEM, request_text, sample_for

n_per = int(sys.argv[1])
out = Path(sys.argv[2])
rng = random.Random(int(sys.argv[3]) if len(sys.argv) > 3 else 0)

rows, seen = [], set()
for diff, skills in SKILLS_FOR.items():
    for skill in skills:
        got, dupes = 0, 0
        while got < n_per and dupes < 3000:     # some combos (e.g. easy times tables) have few unique questions
            c = sample_for(rng, diff, skill)
            if c is None or c.expr in seen:
                dupes += 1
                continue
            seen.add(c.expr)
            got += 1
            dupes = 0
            expr = c.expr.replace("*", "×").replace("/", "÷")
            rows.append({"messages": [
                {"role": "system", "content": SYSTEM},
                {"role": "user", "content": request_text(diff, skill)},
                {"role": "assistant", "content": f"```\n{expr}\n```"},
            ], "meta": {"game": "math", "difficulty": diff, "skill": skill, "answer": c.answer, **c.features()}})
rng.shuffle(rows)
out.parent.mkdir(parents=True, exist_ok=True)
with out.open("w") as f:
    for r in rows:
        f.write(json.dumps(r, ensure_ascii=False) + "\n")
print(f"wrote {len(rows)} math rows to {out}")
from collections import Counter
print(dict(Counter((r["meta"]["difficulty"], r["meta"]["skill"]) for r in rows)))
