"""Training rows for a dedicated Lights Out + Mini Sudoku + Ice Slide Maze model.
The combined model was worse than the base model on these three games, so this
builds a much larger, balanced set from the checker-backed generators (every
puzzle is proven on target). Word Ladders is left out: the combined model
already gets it.

Usage: uv run python scripts/build_games3_dataset.py OUT.jsonl [cap_per_combo] [seed]
"""
import json
import random
import sys
import time
from collections import Counter
from pathlib import Path

from qedrift import lightsout, minisudoku, slidemaze

OUT = Path(sys.argv[1]) if len(sys.argv) > 1 else Path("../data/generated/games3-v1.jsonl")
CAP = int(sys.argv[2]) if len(sys.argv) > 2 else 150
rng = random.Random(int(sys.argv[3]) if len(sys.argv) > 3 else 0)

GAMES = {"lights": lightsout, "sudoku": minisudoku, "maze": slidemaze}
CAPS = {"lights": CAP, "sudoku": max(40, CAP // 2), "maze": max(40, 2 * CAP // 3)}

rows, seen = [], set()
t = time.time()
for gname, mod in GAMES.items():
    counts = Counter()
    for diff in mod.LEVELS:
        for focus in mod.SKILLS_FOR[diff]:
            got, misses, tries = 0, 0, 0
            while got < CAPS[gname] and misses < 3000 and tries < 60000:
                tries += 1
                c = mod.sample_for(rng, diff, focus, tries=40)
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
                answer = "```\n" + "\n".join(c.rows) + "\n```"
                rows.append({"messages": [
                    {"role": "system", "content": mod.SYSTEM},
                    {"role": "user", "content": mod.request_text(diff, focus)},
                    {"role": "assistant", "content": answer},
                ], "meta": {"game": gname, "difficulty": diff, "focus": focus, **c.features()}})
    print(f"{gname}: {sum(counts.values())} rows in {time.time() - t:.0f}s")
rng.shuffle(rows)
OUT.parent.mkdir(parents=True, exist_ok=True)
with OUT.open("w") as f:
    for r in rows:
        f.write(json.dumps(r, ensure_ascii=False) + "\n")
print(f"wrote {len(rows)} rows to {OUT}")
