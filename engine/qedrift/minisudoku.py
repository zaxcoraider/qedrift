"""Mini Sudoku 4×4: game #4 on the Qedrift engine.

A 4×4 grid with digits 1-4: every row, column and 2×2 box holds each digit once.
'.' marks an empty cell.

Checker: counts solutions by backtracking — a puzzle is valid only if it has
EXACTLY ONE solution, which is returned as the proof. Difficulty = number of
clues (easy 9+, medium 7-8, hard 6 or fewer). Skills: solvable with singles
where the gaps are ("empty corners", "empty edges", "empty centre").
"""
from __future__ import annotations

import random
import re
from dataclasses import dataclass, field

LEVELS = ["easy", "medium", "hard"]
FOCI = ("empty corners", "empty edges", "empty centre")
SKILLS_FOR = {"easy": FOCI, "medium": FOCI, "hard": FOCI}

SYSTEM = """You write 4x4 mini Sudoku puzzles.
Digits are 1, 2, 3, 4. Every row, every column and every 2x2 box must contain each digit exactly once.
Use . for empty cells. The puzzle must have exactly one solution.
Reply with only the 4 rows inside a ``` block, nothing else."""


def request_text(difficulty: str, focus: str) -> str:
    return f"Write a {difficulty} 4x4 Sudoku puzzle. Skill to practise: {focus}."


_BLOCK = re.compile(r"```[a-z]*\n?(.*?)```", re.S)


def extract(text: str) -> list[str] | None:
    m = _BLOCK.findall(text or "")
    body = (m[-1] if m else (text or "")).strip()
    rows = [ln.strip().replace(" ", "") for ln in body.splitlines() if ln.strip()]
    return rows or None


@dataclass
class Check:
    valid: bool
    rows: list[str] = field(default_factory=list)
    error: str = ""
    solution: list[str] = field(default_factory=list)
    clues: int = 0
    difficulty: str = ""
    skills: tuple = ()
    trivial: bool = False

    def features(self) -> dict:
        return {"clues": self.clues, "solution": self.solution, "difficulty": self.difficulty,
                "skills": list(self.skills)}


def _peers():
    out = {}
    for i in range(16):
        r, c = divmod(i, 4)
        br, bc = (r // 2) * 2, (c // 2) * 2
        p = {r * 4 + k for k in range(4)} | {k * 4 + c for k in range(4)} | {rr * 4 + cc for rr in (br, br + 1) for cc in (bc, bc + 1)}
        p.discard(i)
        out[i] = p
    return out


PEERS = _peers()
UNITS = ([{r * 4 + c for c in range(4)} for r in range(4)] +
         [{r * 4 + c for r in range(4)} for c in range(4)] +
         [{(br + dr) * 4 + (bc + dc) for dr in (0, 1) for dc in (0, 1)} for br in (0, 2) for bc in (0, 2)])


def _propagate(g, hidden: bool):
    """Fill cells using naked singles (and hidden singles if allowed). None if stuck or contradiction."""
    g = list(g)
    while True:
        changed = False
        for i in range(16):
            if not g[i]:
                used = {g[p] for p in PEERS[i]}
                opts = [d for d in range(1, 5) if d not in used]
                if not opts:
                    return None
                if len(opts) == 1:
                    g[i] = opts[0]; changed = True
        if changed or not hidden:
            if all(g) or not changed:
                return g
            continue
        for unit in UNITS:
            for d in range(1, 5):
                if any(g[i] == d for i in unit):
                    continue
                spots = [i for i in unit if not g[i] and d not in {g[p] for p in PEERS[i]}]
                if not spots:
                    return None
                if len(spots) == 1:
                    g[spots[0]] = d; changed = True
        if not changed:
            return g


def _valid_grid(g) -> bool:
    for i in range(16):
        if g[i]:
            for p in PEERS[i]:
                if g[p] == g[i]:
                    return False
    return True


def _count(g: list[int], limit: int = 2, use_singles: bool = False) -> tuple[int, list[int] | None]:
    """Count solutions up to `limit`. If use_singles, only propagate naked singles."""
    g = list(g)
    if use_singles:
        while True:
            changed = False
            for i in range(16):
                if not g[i]:
                    used = {g[p] for p in PEERS[i]}
                    opts = [d for d in range(1,5) if d not in used]
                    if not opts:
                        return 0, None
                    if len(opts) == 1:
                        g[i] = opts[0]; changed = True
            if not changed:
                break
        if all(g):
            return 1, g
        # stuck: needs a guess
        return 0 if use_singles else _count(g, limit)   # for "singles" test, unsolved => needs guessing
    # plain backtracking with MRV
    best = -1
    best_opts = None
    for i in range(16):
        if not g[i]:
            used = {g[p] for p in PEERS[i]}
            opts = [d for d in range(1, 5) if d not in used]
            if not opts:
                return 0, None
            if best_opts is None or len(opts) < len(best_opts):
                best, best_opts = i, opts
                if len(opts) == 1:
                    break
    if best == -1:
        return 1, g
    total, first = 0, None
    for d in best_opts:
        g[best] = d
        n, sol = _count(g, limit - total)
        total += n
        if sol and first is None:
            first = sol
        if total >= limit:
            break
    g[best] = 0
    return total, first


def _parse(rows) -> list[int] | None:
    if len(rows) != 4 or any(len(r) != 4 for r in rows):
        return None
    out = []
    for r in rows:
        for ch in r:
            if ch == "." or ch == "0":
                out.append(0)
            elif ch in "1234":
                out.append(int(ch))
            else:
                return None
    return out


def check(rows_or_text) -> Check:
    rows = rows_or_text if isinstance(rows_or_text, list) else extract(rows_or_text)
    if not rows:
        return Check(False, error="no grid")
    rows = [str(r) for r in rows]
    g = _parse(rows)
    if g is None:
        return Check(False, error="need 4 rows of 4 cells using 1-4 and .")
    if not _valid_grid(g):
        return Check(False, error="two equal digits see each other")
    clues = sum(1 for x in g if x)
    if clues < 4:
        return Check(False, error="too few clues")
    n, sol = _count(g, 2)
    if n == 0:
        return Check(False, error="no solution")
    if n > 1:
        return Check(False, error="more than one solution")
    # skills: where the empty cells are (what the player gets to practise)
    empty = {i for i in range(16) if not g[i]}
    corners = {0, 3, 12, 15}
    centre = {5, 6, 9, 10}
    edges = {i for i in range(16) if i not in corners and i not in centre}
    skills = tuple(name for name, cells in (("empty corners", corners), ("empty edges", edges), ("empty centre", centre))
                   if empty & cells)
    diff = "easy" if clues >= 9 else "medium" if clues >= 7 else "hard"
    sol_rows = ["".join(str(sol[r * 4 + c]) for c in range(4)) for r in range(4)]
    return Check(True, rows, "", sol_rows, clues, diff, skills, trivial=(clues >= 13))


def score(text: str, difficulty: str, focus: str) -> tuple[float, dict]:
    c = check(text)
    if not c.valid:
        return 0.0, {"stage": "invalid", "why": c.error}
    r = 0.4
    gap = abs(LEVELS.index(c.difficulty) - LEVELS.index(difficulty))
    r += 0.3 if gap == 0 else 0.15 if gap == 1 else 0.0
    r += 0.2 if focus in c.skills else 0.0
    r += 0.1 if not c.trivial else 0.0
    return round(r, 4), {"stage": "valid", **c.features()}


def _full_grid(rng: random.Random) -> list[int]:
    base = [[1, 2, 3, 4], [3, 4, 1, 2], [2, 1, 4, 3], [4, 3, 2, 1]]
    digits = [1, 2, 3, 4]
    rng.shuffle(digits)
    g = [[digits[v - 1] for v in row] for row in base]
    if rng.random() < .5:                        # swap the two bands
        g = g[2:] + g[:2]
    if rng.random() < .5:                        # swap the two stacks
        g = [row[2:] + row[:2] for row in g]
    if rng.random() < .5:                        # swap rows inside each band
        g = [g[1], g[0], g[3], g[2]]
    if rng.random() < .5:                        # swap columns inside each stack
        g = [[row[1], row[0], row[3], row[2]] for row in g]
    return [v for row in g for v in row]


def make_puzzle(rng: random.Random, target_clues: int = 0) -> Check:
    """Remove clues at random while the solution stays unique; stop at target_clues (0 = remove as many as possible)."""
    g = _full_grid(rng)
    cells = list(range(16))
    rng.shuffle(cells)
    clues = 16
    for i in cells:
        if target_clues and clues <= target_clues:
            break
        keep = g[i]
        g[i] = 0
        n, _ = _count(g, 2)
        if n != 1:
            g[i] = keep
        else:
            clues -= 1
    rows = ["".join(str(v) if v else "." for v in g[r * 4:r * 4 + 4]) for r in range(4)]
    return check(rows)


TARGET_CLUES = {"easy": (9, 10, 11), "medium": (7, 8), "hard": (5, 6)}


def sample_for(rng: random.Random, difficulty: str, focus: str, tries: int = 3000) -> Check | None:
    targets = TARGET_CLUES.get(difficulty, (0,))
    for _ in range(tries):
        c = make_puzzle(rng, rng.choice(targets))
        if c.valid and c.difficulty == difficulty and focus in c.skills and not c.trivial:
            return c
    return None

def answer_text(c: Check) -> str:
    return "```\n" + "\n".join(c.rows) + "\n```"
