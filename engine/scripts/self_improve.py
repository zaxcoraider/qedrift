"""Self-improvement data: ask the base model for levels, keep only the ones the
solver proves are ON TARGET (reward == 1.0: solvable + right difficulty band +
uses the requested skill + not trivial).

Usage: uv run python scripts/self_improve.py [N] [model] [effort] [out.jsonl]
Writes chat-format rows (same shape as build_dataset.py) with meta.reward = 1.0.
"""
import json
import random
import sys
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from qedrift.fireworks import GLM_FLASH, FireworksError, chat
from qedrift.prompting import SYSTEM, extract_level, request_text
from qedrift.reward import score

N = int(sys.argv[1]) if len(sys.argv) > 1 else 400
MODEL = sys.argv[2] if len(sys.argv) > 2 else GLM_FLASH
EFFORT = sys.argv[3] if len(sys.argv) > 3 else "low"
OUT = Path(sys.argv[4]) if len(sys.argv) > 4 else Path("data/generated/self-improve-v1.jsonl")

rng = random.Random(20261216)
REQS = []
for _ in range(N):
    diff = rng.choice(["easy", "easy", "medium", "medium", "medium", "hard"])
    focus = rng.choice(["ice slides", "keeping crates out of corners", "pushing crates in the right order"])
    REQS.append((diff, focus, rng.choice([1, 2, 3]), rng.choice([6, 7, 8, 9])))


def one(req):
    diff, focus, boxes, size = req
    prompt = request_text(diff, focus, boxes, size)
    try:
        txt, usage, secs = chat(MODEL, [{"role": "system", "content": SYSTEM},
                                        {"role": "user", "content": prompt}],
                                max_tokens=4000, temperature=1.0, reasoning_effort=EFFORT)
    except FireworksError as e:
        return None, usage, str(e)[:120]
    r, info = score(txt, diff, focus)
    if r < 0.999:
        return None, usage, info.get("stage")
    # Keep the model's own answer text, cleaned to the fenced block.
    rows = extract_level(txt)
    answer = "```\n" + "\n".join(rows) + "\n```"
    return {"messages": [{"role": "system", "content": SYSTEM},
                         {"role": "user", "content": prompt},
                         {"role": "assistant", "content": answer}],
            "meta": {**info, "difficulty": diff, "focus": focus, "boxes": boxes, "size": size}}, usage, "kept"


t = time.time()
with ThreadPoolExecutor(8) as ex:
    results = list(ex.map(one, REQS))

kept = [r for r, _, _ in results if r]
tokens = sum((u or {}).get("completion_tokens", 0) for _, u, _ in results)
OUT.parent.mkdir(parents=True, exist_ok=True)
with OUT.open("w") as f:
    for r in kept:
        f.write(json.dumps(r) + "\n")
from collections import Counter
c = Counter(info for _, _, info in results)
print(f"{N} requests -> {len(kept)} on-target kept in {time.time() - t:.0f}s")
print("  outcomes:", dict(c.most_common(8)))
print(f"  output tokens {tokens}, est cost ${tokens * 0.5e-6 + N * 1260 * 0.15e-6:.3f}")
print(f"  wrote {OUT}")
