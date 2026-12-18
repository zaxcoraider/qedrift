"""Mitosis Grid: game #7 on the Qedrift engine.

A cellular-automaton puzzle. You get a start grid and a target grid (n×n of
0 dead / 1 alive). You may flip at most E cells in the start grid; then the
board runs K steps of Conway's Game of Life (B3/S23, walls — no wrap). If the
final board equals the target grid exactly, you win.

Checker: exact — enumerate every flip-set of size ≤ E (E ≤ 2: at most 1 + 25 +
300 boards on 5×5), simulate K steps on each (bitmask Life), and take the
smallest set that reaches the target. No solution = invalid.
Difficulty = K (steps) and the minimum number of flips: easy K=1 & 1 flip;
medium K=2 or 2 flips on K=1; hard K≥3.
Skills: growth (target has more live cells), decay (fewer), corners / edges /
centre (where the flips are).
"""
from __future__ import annotations

import random
import re
from dataclasses import dataclass, field
from itertools import combinations

LEVELS = ["easy", "medium", "hard"]
SKILLS_FOR = {
    "easy": ("growth", "decay"),
    "medium": ("growth", "decay", "corners"),
    "hard": ("corners", "edges", "centre"),
}
ALL_SKILLS = ("growth", "decay", "corners", "edges", "centre")

SYSTEM = """You write Mitosis Grid puzzles.
A puzzle has: steps K (1 to 4), edits E (1 or 2), a start grid and a target grid.
A grid is n x n of 0 (dead) and 1 (alive), n = 5 (or 4 or 6 when asked).
After the player flips at most E cells in the start grid, the board runs K steps of Conway's Game of Life (no wrap):
a live cell with 2 or 3 live neighbours survives; a dead cell with exactly 3 live neighbours becomes alive; everything else dies or stays dead.
The board after K steps must match the target grid exactly.
Reply with only the puzzle inside a ``` block in this exact format, nothing else:
steps K
edits E
start
<grid rows>
target
<grid rows>"""

CONFIG = {"size": {"label": "Board size", "options": [4, 5, 6], "default": 0}}


def request_text(difficulty: str, focus: str, config: dict | None = None) -> str:
    size = (config or {}).get("size") or 0
    sz = f" on a {size}x{size} board" if size else ""
    return f"Write a {difficulty} Mitosis Grid puzzle{sz}. Skill to practise: {focus}."


class MitosisError(ValueError):
    pass


_BLOCK = re.compile(r"```[a-z]*\n?(.*?)```", re.S)


def _neighbour_masks(n: int) -> list[int]:
    out = []
    for i in range(n * n):
        r, c = divmod(i, n)
        m = 0
        for dr in (-1, 0, 1):
            for dc in (-1, 0, 1):
                if dr == 0 and dc == 0:
                    continue
                rr, cc = r + dr, c + dc
                if 0 <= rr < n and 0 <= cc < n:
                    m |= 1 << (rr * n + cc)
        out.append(m)
    return out


_NM: dict[int, list[int]] = {}


def _step(mask: int, n: int) -> int:
    nm = _NM.get(n)
    if nm is None:
        nm = _NM[n] = _neighbour_masks(n)
    out = 0
    for i in range(n * n):
        c = (mask & nm[i]).bit_count()
        if c == 3 or (c == 2 and (mask >> i) & 1):
            out |= 1 << i
    return out


def _sim(mask: int, n: int, steps: int) -> int:
    for _ in range(steps):
        mask = _step(mask, n)
    return mask


def _rows_to_mask(rows: list[str]) -> int:
    n = len(rows)
    m = 0
    for r, row in enumerate(rows):
        for c, ch in enumerate(row):
            if ch == "1":
                m |= 1 << (r * n + c)
    return m


def _mask_to_rows(mask: int, n: int) -> list[str]:
    return ["".join("1" if (mask >> (r * n + c)) & 1 else "0" for c in range(n)) for r in range(n)]


@dataclass
class Check:
    valid: bool
    error: str = ""
    n: int = 0
    steps: int = 0
    edits: int = 0
    min_edits: int = 0
    solution: tuple = ()          # ((r, c), ...) a minimum-flip solution
    start_rows: list[str] = field(default_factory=list)
    target_rows: list[str] = field(default_factory=list)
    difficulty: str = ""
    skills: tuple = ()
    trivial: bool = False

    def features(self) -> dict:
        return {"n": self.n, "steps": self.steps, "edits": self.edits, "min_edits": self.min_edits,
                "solution": [list(t) for t in self.solution], "difficulty": self.difficulty,
                "skills": list(self.skills),
                "alive_start": sum(r.count("1") for r in self.start_rows),
                "alive_target": sum(r.count("1") for r in self.target_rows)}

    def text(self) -> str:
        return "\n".join(["steps %d" % self.steps, "edits %d" % self.edits, "start", *self.start_rows,
                          "target", *self.target_rows])


def extract(text: str) -> list[str] | None:
    """Pull the puzzle lines out of a model reply (or a raw string)."""
    m = _BLOCK.findall(text or "")
    body = (m[-1] if m else (text or "")).strip()
    lines = [ln.strip() for ln in body.splitlines() if ln.strip()]
    return lines or None


def _parse(lines) -> tuple[int, int, list[str], list[str], str]:
    if isinstance(lines, str):
        lines = extract(lines)
    if not lines:
        return 0, 0, [], [], "no puzzle"
    try:
        i = 0
        if not lines[i].lower().replace(" ", "").startswith("steps"):
            return 0, 0, [], [], "first line must be 'steps K'"
        steps = int(lines[i].split()[-1]); i += 1
        if i >= len(lines) or not lines[i].lower().replace(" ", "").startswith("edits"):
            return 0, 0, [], [], "second line must be 'edits E'"
        edits = int(lines[i].split()[-1]); i += 1
        if i >= len(lines) or lines[i].lower().replace(" ", "") != "start":
            return 0, 0, [], [], "third line must be 'start'"
        i += 1
        start = []
        while i < len(lines) and lines[i].lower().replace(" ", "") != "target":
            start.append(lines[i].replace(" ", "")); i += 1
        if i >= len(lines) or lines[i].lower().replace(" ", "") != "target":
            return 0, 0, [], [], "missing 'target' line"
        i += 1
        target = [ln.replace(" ", "") for ln in lines[i:]]
    except Exception:
        return 0, 0, [], [], "could not read steps / edits"
    return steps, edits, start, target, ""


def check(lines_or_text) -> Check:
    steps, edits, start, target, err = _parse(lines_or_text)
    if err:
        return Check(False, error=err)
    n = len(start)
    if n not in (4, 5, 6) or len(target) != n or any(len(r) != n for r in start) or any(len(r) != n for r in target):
        return Check(False, error="start and target must be square grids, 4x4 to 6x6, same size")
    if any(ch not in "01" for r in start + target for ch in r):
        return Check(False, error="use only 0 and 1")
    if steps < 1 or steps > 4:
        return Check(False, error="steps must be 1 to 4")
    if edits < 1 or edits > 2:
        return Check(False, error="edits must be 1 or 2")
    S = _rows_to_mask(start)
    T = _rows_to_mask(target)
    if S == T:
        return Check(False, error="start and target are the same")
    N = n * n
    # enumerate every flip-set of size 0..edits; smallest first
    for size in range(0, edits + 1):
        for combo in combinations(range(N), size):
            m = S
            for c in combo:
                m ^= 1 << c
            if _sim(m, n, steps) == T:
                sol = tuple((c // n, c % n) for c in combo)
                diff = ("easy" if steps == 1 and size == 1 else
                        "medium" if (steps == 2 and size <= 2) or (steps == 1 and size == 2) else
                        "hard" if steps >= 3 else "easy")
                if steps == 1 and size == 0:
                    diff = "easy"
                skills = _skills(sol, n, S, T, start, target)
                trivial = size == 0 or steps == 0
                return Check(True, "", n, steps, edits, size, sol, start, target, diff, skills, trivial)
    return Check(False, error=f"no way to reach the target in {edits} edit(s) and {steps} step(s)")


def _skills(sol: tuple, n: int, S: int, T: int, start: list[str], target: list[str]) -> tuple:
    out = []
    if T.bit_count() > S.bit_count():
        out.append("growth")
    elif T.bit_count() < S.bit_count():
        out.append("decay")
    if any(r in (0, n - 1) and c in (0, n - 1) for r, c in sol):
        out.append("corners")
    if any(((r in (0, n - 1)) != (c in (0, n - 1))) for r, c in sol):
        out.append("edges")
    if any(0 < r < n - 1 and 0 < c < n - 1 for r, c in sol):
        out.append("centre")
    return tuple(out)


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


def answer_text(c: Check) -> str:
    return "```\n" + c.text() + "\n```"


def sample_for(rng: random.Random, difficulty: str, focus: str, tries: int = 3000,
               config: dict | None = None) -> Check | None:
    size = (config or {}).get("size")
    for _ in range(tries):
        n = size or rng.choice([5, 5, 5, 4])
        if difficulty == "easy":
            steps = 1; edits = 1
        elif difficulty == "medium":
            steps = rng.choice([1, 2, 2]); edits = rng.choice([1, 2, 2])
            if steps == 1 and edits == 1:
                steps = 2
        else:
            steps = rng.choice([3, 3, 4]); edits = rng.choice([1, 2, 2])
        density = rng.choice([0.25, 0.3, 0.35, 0.4, 0.45])
        S = 0
        for i in range(n * n):
            if rng.random() < density:
                S |= 1 << i
        cells = rng.sample(range(n * n), edits)
        m = S
        for c in cells:
            m ^= 1 << c
        T = _sim(m, n, steps)
        if T == 0 or T == S:
            continue
        start = _mask_to_rows(S, n)
        target = _mask_to_rows(T, n)
        lines = [f"steps {steps}", f"edits {edits}", "start", *start, "target", *target]
        c = check(lines)
        if c.valid and c.difficulty == difficulty and focus in c.skills and not c.trivial:
            return c
    return None
