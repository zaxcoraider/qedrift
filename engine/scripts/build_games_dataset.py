"""Training rows for the four new games (Lights Out, Mini Sudoku, Ice Slide Maze,
Word Ladders): request (difficulty, skill) -> one checked puzzle.

Usage: uv run python scripts/build_games_dataset.py N_PER_COMBO OUT.jsonl [seed]
"""
import json
import random
import sys
import time
from collections import Counter
from pathlib import Path

from qedrift import lightsout, minisudoku, slidemaze, wordladder

N = int(sys.argv[1]) if len(sys.argv) > 1 else 60
OUT = Path(sys.argv[2]) if len(sys.argv) > 2 else Path("../data/generated/games-v1.jsonl")
rng = random.Random(int(sys.argv[3]) if len(sys.argv) > 3 else 0)

GAMES = {"lights": lightsout, "sudoku": minisudoku, "maze": slidemaze, "ladder": wordladder}
PER = {"lights": N, "sudoku": max(20, N // 2), "maze": N, "ladder": N}

rows, seen = [], set()
t = time.time()
for gname, mod in GAMES.items():
    counts = Counter()
    for diff in mod.LEVELS:
        for focus in mod.SKILLS_FOR[diff]:
            got, dupes, tries = 0, 0, 0
            while got < PER[gname] and dupes < 2500 and tries < 40000:
                tries += 1
                c = mod.sample_for(rng, diff, focus, tries=40)
                if c is None:
                    dupes += 1
                    continue
                key = json.dumps(c.features(), sort_keys=True, default=str)
                if key in seen:
                    dupes += 1
                    continue
                seen.add(key)
                got += 1
                dupes = 0
                counts[(diff, focus)] += 1
                if gname == "ladder":
                    answer = f"```\n{c.start} -> {c.goal}\n```"
                elif gname == "sudoku":
                    answer = "```\n" + "\n".join(c.rows) + "\n```"
                else:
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
