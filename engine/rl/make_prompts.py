"""RL prompts: requests only (no answers). The solver grades what the model writes."""
import itertools
import json
import random
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from qedrift.prompting import SYSTEM, request_text  # noqa: E402

out = Path(sys.argv[1])
n = int(sys.argv[2]) if len(sys.argv) > 2 else 600
rng = random.Random(21)
combos = list(itertools.product(["easy", "medium", "hard"],
                                ["ice slides", "keeping crates out of corners", "pushing crates in the right order"]))
rows = []
for i in range(n):
    diff, focus = combos[i % len(combos)]
    boxes = {"easy": rng.choice([1, 1, 2]), "medium": rng.choice([1, 2, 2]), "hard": rng.choice([2, 2, 3])}[diff]
    if focus == "pushing crates in the right order":
        boxes = max(boxes, 2)
    size = {"easy": rng.choice([6, 7]), "medium": rng.choice([7, 8]), "hard": rng.choice([8, 9, 10])}[diff]
    rows.append({"messages": [{"role": "system", "content": SYSTEM},
                              {"role": "user", "content": request_text(diff, focus, boxes, size)}],
                 "difficulty": diff, "focus": focus})
rng.shuffle(rows)
out.parent.mkdir(parents=True, exist_ok=True)
out.write_text("".join(json.dumps(r) + "\n" for r in rows))
print("wrote", len(rows), "prompts to", out)
