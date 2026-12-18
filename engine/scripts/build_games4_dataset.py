"""Training rows for the games4-v1 model: Ice Slide Maze (default, small, large)
and Lights Out (default, 6x6 variant). Every row is generator-proven on target.

Why: in the clean product loop (Dec 18) Ice Slide Maze was the weakest game
(56% model-written, 19.9 s per puzzle) and variant prompts (6x6 Lights Out,
small/large maze) had never been in any training set.

Usage: uv run python scripts/build_games4_dataset.py OUT.jsonl [scale] [seed]
  scale 1.0 -> ~1,600 rows (default)
"""
import json
import random
import sys
import time
from collections import Counter
from pathlib import Path

from qedrift import lightsout, slidemaze

OUT = Path(sys.argv[1]) if len(sys.argv) > 1 else Path("../data/generated/games4-v1.jsonl")
SCALE = float(sys.argv[2]) if len(sys.argv) > 2 else 1.0
rng = random.Random(int(sys.argv[3]) if len(sys.argv) > 3 else 0)

# (block name, module, config or None, total rows for the block)
BLOCKS = [
    ("maze", slidemaze, None, 800),
    ("lights6", lightsout, {"size": 6}, 350),
    ("lights", lightsout, None, 250),
    ("maze_small", slidemaze, {"size": "small"}, 120),
    ("maze_large", slidemaze, {"size": "large"}, 120),
]

rows, seen = [], set()
t = time.time()
for name, mod, config, total in BLOCKS:
    cap = max(1, int(round(total * SCALE)))
    combos = [(d, f) for d in mod.LEVELS for f in mod.SKILLS_FOR[d]]
    per = max(1, cap // len(combos))
    counts = Counter()
    got_total = 0
    for diff, focus in combos:
        got, misses, tries = 0, 0, 0
        while got < per and misses < 3000 and tries < 80000:
            tries += 1
            c = mod.sample_for(rng, diff, focus, tries=40, config=config) if config else mod.sample_for(rng, diff, focus, tries=40)
            if c is None:
                misses += 1
                continue
            key = name + "|" + json.dumps(c.features(), sort_keys=True, default=str)
            if key in seen:
                misses += 1
                continue
            seen.add(key)
            got += 1
            misses = 0
            counts[(diff, focus)] += 1
            got_total += 1
            prompt = mod.request_text(diff, focus, config=config) if config else mod.request_text(diff, focus)
            answer = "```\n" + "\n".join(c.rows) + "\n```"
            rows.append({"messages": [
                {"role": "system", "content": mod.SYSTEM},
                {"role": "user", "content": prompt},
                {"role": "assistant", "content": answer},
            ], "meta": {"block": name, "game": "maze" if mod is slidemaze else "lights",
                        "difficulty": diff, "focus": focus, "config": config or {}, **c.features()}})
    print(f"{name}: {got_total} rows in {time.time() - t:.0f}s")
rng.shuffle(rows)
OUT.parent.mkdir(parents=True, exist_ok=True)
with OUT.open("w") as f:
    for r in rows:
        f.write(json.dumps(r, ensure_ascii=False) + "\n")
print(f"wrote {len(rows)} rows to {OUT}")
