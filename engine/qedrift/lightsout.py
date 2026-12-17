"""Lights Out: game #3 on the Qedrift engine.

Board n×n (n = 4 or 5) of 0 (off) and 1 (on). Tapping a cell flips it and its
orthogonal neighbours. Goal: all lights off.

Checker: exact solution over GF(2) by Gaussian elimination; the minimum number
of taps is found by trying every solution in the null space (dimension ≤ 4).
Difficulty = minimum taps: easy 1-2, medium 3-4, hard 5+.
Skills (from the minimum-tap solution): taps a corner / taps an edge / taps the centre.
"""
from __future__ import annotations

import random
import re
from dataclasses import dataclass, field

LEVELS = ["easy", "medium", "hard"]
FOCI = ("corners", "edges", "centre")
SKILLS_FOR = {"easy": FOCI, "medium": FOCI, "hard": FOCI}

SYSTEM = """You write Lights Out puzzles.
A board is a grid of 0 (light off) and 1 (light on), 4x4 or 5x5.
Tapping a cell flips that cell and its up, down, left and right neighbours.
The goal is to turn every light off.
Reply with only the grid inside a ``` block, nothing else."""


# Options a game maker can set when creating a variant of this game.
CONFIG = {"size": {"label": "Board size", "options": [4, 5, 6], "default": 0}}


def request_text(difficulty: str, focus: str, config: dict | None = None) -> str:
    size = (config or {}).get("size") or 0
    sz = f" on a {size}x{size} board" if size else ""
    return f"Write a {difficulty} Lights Out puzzle{sz}. Skill to practise: {focus}."


class LightsError(ValueError):
    pass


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
    n: int = 0
    error: str = ""
    taps: tuple = ()            # (row, col) of a minimum-tap solution
    min_taps: int = 0
    difficulty: str = ""
    skills: tuple = ()
    trivial: bool = False

    def features(self) -> dict:
        return {"n": self.n, "min_taps": self.min_taps, "taps": [list(t) for t in self.taps],
                "difficulty": self.difficulty, "skills": list(self.skills)}


def _solve(mask: int, n: int) -> list[int] | None:
    """All tap-sets (as bitmasks) that clear `mask`; None if impossible."""
    N = n * n
    def effect(i: int) -> int:
        r, c = divmod(i, n)
        e = 1 << i
        for dr, dc in ((1, 0), (-1, 0), (0, 1), (0, -1)):
            rr, cc = r + dr, c + dc
            if 0 <= rr < n and 0 <= cc < n:
                e |= 1 << (rr * n + cc)
        return e
    # rows of the augmented matrix [effect | rhs]
    rows = []
    for i in range(N):
        row = 0
        for j in range(N):
            if effect(j) >> i & 1:
                row |= 1 << j
        if mask >> i & 1:
            row |= 1 << N
        rows.append(row)
    pivots = []
    r = 0
    for c in range(N):
        p = next((k for k in range(r, N) if rows[k] >> c & 1), None)
        if p is None:
            continue
        rows[r], rows[p] = rows[p], rows[r]
        for k in range(N):
            if k != r and rows[k] >> c & 1:
                rows[k] ^= rows[r]
        pivots.append((r, c))
        r += 1
    for k in range(r, N):
        if rows[k] == (1 << N):          # 0 = 1
            return None
    piv_cols = {c for _, c in pivots}
    free = [c for c in range(N) if c not in piv_cols]
    base = 0
    for rk, c in pivots:
        if rows[rk] >> N & 1:
            base |= 1 << c
    basis = []
    for f in free:
        vec = 1 << f
        for rk, c in pivots:
            if rows[rk] >> f & 1:
                vec |= 1 << c
        basis.append(vec)
    sols = []
    for combo in range(1 << len(basis)):
        v = base
        for b in range(len(basis)):
            if combo >> b & 1:
                v ^= basis[b]
        sols.append(v)
    return sols


def _skills(taps: tuple, n: int) -> tuple:
    out = []
    if any(r in (0, n - 1) and c in (0, n - 1) for r, c in taps):
        out.append("corners")
    if any((r in (0, n - 1)) != (c in (0, n - 1)) for r, c in taps):
        out.append("edges")
    mid = n // 2
    centres = {(mid - 1, mid - 1), (mid - 1, mid), (mid, mid - 1), (mid, mid)} if n % 2 == 0 else {(mid, mid)}
    if any((r, c) in centres for r, c in taps):
        out.append("centre")
    return tuple(out)


def check(rows_or_text) -> Check:
    rows = rows_or_text if isinstance(rows_or_text, list) else extract(rows_or_text)
    if not rows:
        return Check(False, error="no board")
    rows = [str(r) for r in rows]
    n = len(rows)
    if n not in (3, 4, 5, 6) or any(len(r) != n for r in rows):
        return Check(False, error="board must be 3x3 to 6x6")
    if any(ch not in "01" for r in rows for ch in r):
        return Check(False, error="use only 0 and 1")
    mask = 0
    for r, row in enumerate(rows):
        for c, ch in enumerate(row):
            if ch == "1":
                mask |= 1 << (r * n + c)
    if mask == 0:
        return Check(False, error="all lights already off")
    sols = _solve(mask, n)
    if not sols:
        return Check(False, error="no solution exists")
    best = min(sols, key=lambda v: (bin(v).count("1"), v))
    k = bin(best).count("1")
    taps = tuple((i // n, i % n) for i in range(n * n) if best >> i & 1)
    diff = "easy" if k <= 2 else "medium" if k <= 4 else "hard"
    return Check(True, rows, n, "", taps, k, diff, _skills(taps, n), trivial=(k <= 1))


def score(text: str, difficulty: str, focus: str, config: dict | None = None) -> tuple[float, dict]:
    c = check(text)
    if not c.valid:
        return 0.0, {"stage": "invalid", "why": c.error}
    size = (config or {}).get("size")
    if size and c.n != size:
        return 0.0, {"stage": "invalid", "why": f"board must be {size}x{size}"}
    r = 0.4
    gap = abs(LEVELS.index(c.difficulty) - LEVELS.index(difficulty))
    r += 0.3 if gap == 0 else 0.15 if gap == 1 else 0.0
    r += 0.2 if focus in c.skills else 0.0
    r += 0.1 if not c.trivial else 0.0
    return round(r, 4), {"stage": "valid", **c.features()}


def apply_taps(rows: list[str], taps) -> list[str]:
    n = len(rows)
    g = [[int(ch) for ch in r] for r in rows]
    for r, c in taps:
        for dr, dc in ((0, 0), (1, 0), (-1, 0), (0, 1), (0, -1)):
            rr, cc = r + dr, c + dc
            if 0 <= rr < n and 0 <= cc < n:
                g[rr][cc] ^= 1
    return ["".join(map(str, r)) for r in g]


def _board_from_taps(n: int, taps, rng: random.Random) -> list[str]:
    zero = ["0" * n for _ in range(n)]
    rows = apply_taps(zero, taps)
    if rng.random() < .5:                    # flip the board: same taps clear it
        rows = ["".join("1" if ch == "0" else "0" for ch in r) for r in rows]
    return rows


def sample_for(rng: random.Random, difficulty: str, focus: str, tries: int = 4000,
               config: dict | None = None) -> Check | None:
    size = (config or {}).get("size")
    for _ in range(tries):
        n = size or rng.choice([4, 4, 5, 5])
        ks = [1, 2, 2, 3, 3, 4, 4, 5, 5, 6, 7] if n <= 5 else [1, 2, 2, 3, 3, 4, 4, 5, 5, 6, 6, 7, 8, 9]
        k = rng.choice(ks)
        cells = rng.sample(range(n * n), k)
        rows = _board_from_taps(n, [(i // n, i % n) for i in cells], rng)
        c = check(rows)
        if c.valid and c.difficulty == difficulty and focus in c.skills and not c.trivial:
            return c
    return None

def answer_text(c: Check) -> str:
    """How the puzzle is written in a training example / model reply."""
    return "```\n" + "\n".join(c.rows) + "\n```"
