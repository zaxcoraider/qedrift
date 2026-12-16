"""Rejection sampling (best-of-N self-improvement): ask the fine-tuned model for
several drafts per request, keep only the drafts the solver proves are ON TARGET
(reward == 1.0), and write them as chat-format SFT rows.

Usage: uv run python scripts/rejection_sample.py [PROMPTS.jsonl] [N_PROMPTS] [K] [OUT.jsonl]
"""
import json
import random
import sys
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from qedrift.fireworks import FireworksError, chat
from qedrift.prompting import SYSTEM, extract_level, request_text
from qedrift.reward import score

PROMPTS = Path(sys.argv[1]) if len(sys.argv) > 1 else Path("../data/generated/rl-prompts-v2.jsonl")
N = int(sys.argv[2]) if len(sys.argv) > 2 else 500
K = int(sys.argv[3]) if len(sys.argv) > 3 else 8
OUT = Path(sys.argv[4]) if len(sys.argv) > 4 else Path("../data/generated/rejection-v1.jsonl")
MODEL = "accounts/zax/models/glm-starter-sl-qedrift-sft-v1"

rows = [json.loads(l) for l in PROMPTS.open()]
rng = random.Random(20261216)
rng.shuffle(rows)
reqs = rows[:N]


def draft(req):
    diff, focus = req["difficulty"], req["focus"]
    prompt = req["messages"][1]["content"]
    try:
        txt, usage, _ = chat(MODEL, [{"role": "system", "content": SYSTEM},
                                     {"role": "user", "content": prompt}],
                             max_tokens=600, temperature=1.0)
    except Exception as e:  # FireworksError or a socket timeout
        return None, 0, str(e)[:80]
    r, info = score(txt, diff, focus)
    if r < 0.999:
        return None, usage.get("completion_tokens", 0), info.get("stage")
    lvl = extract_level(txt)
    return {"messages": [{"role": "system", "content": SYSTEM},
                         {"role": "user", "content": prompt},
                         {"role": "assistant", "content": "```\n" + "\n".join(lvl) + "\n```"}],
            "meta": {**info, "difficulty": diff, "focus": focus}}, usage.get("completion_tokens", 0), "kept"


t = time.time()
jobs = [req for req in reqs for _ in range(K)]
with ThreadPoolExecutor(16) as ex:
    results = list(ex.map(draft, jobs))

kept, seen = [], set()
from collections import Counter
c = Counter()
tokens = 0
for r, tok, info in results:
    c[info] += 1
    tokens += tok or 0
    if r:
        key = r["messages"][2]["content"]
        if key not in seen:
            seen.add(key)
            kept.append(r)

OUT.parent.mkdir(parents=True, exist_ok=True)
with OUT.open("w") as f:
    for r in kept:
        f.write(json.dumps(r) + "\n")
print(f"{len(jobs)} drafts from {len(reqs)} prompts -> {len(kept)} unique on-target kept in {time.time() - t:.0f}s")
print("  outcomes:", dict(c.most_common(6)))
print(f"  output tokens {tokens}, est cost ${tokens * 0.5e-6 + len(jobs) * 40 * 0.15e-6:.3f}")
print(f"  wrote {OUT}")
