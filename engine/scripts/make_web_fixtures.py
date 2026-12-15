"""Write fixtures so the browser rules can be checked against Python:
the shared levels with their proven solutions, plus random levels with
random move sequences and the exact end state Python reaches."""
import json
import random
from pathlib import Path

from qedrift import parse, render, solve
from qedrift.generate import sample
from qedrift.rules import step

root = Path(__file__).parents[2]
shared = json.loads((root / "shared/levels.json").read_text())["levels"]
rng = random.Random(3)
proofs = [{"rows": l["rows"], "moves": solve(parse(l["rows"])).moves} for l in shared]
walks = []
while len(walks) < 300:
    s = sample(rng)
    if not s:
        continue
    lv = parse(s[0])
    p, bx, moves = lv.player, lv.boxes, ""
    for _ in range(60):
        d = rng.choice("udlr")
        st = step(lv, p, bx, d)
        moves += d
        if st:
            p, bx = st.player, st.boxes
    walks.append({"rows": s[0], "moves": moves, "end": render(lv, p, bx).split("\n")})
(root / "shared/rules_fixtures.json").write_text(json.dumps({"proofs": proofs, "walks": walks}))
print("proofs", len(proofs), "walks", len(walks))
