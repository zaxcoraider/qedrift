"""Vialfall: game #8 on the Qedrift engine.

A liquid-pouring puzzle. Glass tubes hold up to 4 layers of coloured liquid
(1..5). A move pours the top run of one colour from a tube onto another tube
that is empty or has the same colour on top, as much as fits. Solved when every
tube is empty or holds one colour only.

Checker: exact — breadth-first search over tube states, with symmetry pruning
(only the first empty tube is tried as a destination; a uniform tube is never
poured into an empty tube). Returns the minimum number of moves and one
solution path. No solution = invalid.
Difficulty = number of colours: 3 easy, 4 medium, 5 hard.
Skills (from the starting tubes): stacking (a run of 3+ same colour already
stacked), scattered (a colour split across 3+ tubes), clean (no run of 3+).
"""
from __future__ import annotations

import random
import re
from collections import deque
from dataclasses import dataclass, field

LEVELS = ["easy", "medium", "hard"]
COLORS_FOR = {"easy": 3, "medium": 4, "hard": 5}
SKILLS_FOR = {
    "easy": ("stacking", "scattered"),
    "medium": ("stacking", "scattered", "clean"),
    "hard": ("stacking", "scattered", "clean"),
}
CAP = 4
MAX_STATES = 400_000

SYSTEM = """You write Vialfall puzzles.
A puzzle is a set of glass tubes. Each tube holds up to 4 layers of liquid, bottom to top, written as 4 numbers: 0 = empty slot, 1..5 = colours. Zeros are only at the top (right) of a line.
A move pours the top run of one colour from a tube onto another tube that is empty or has the same colour on top, as much as fits.
The puzzle is solved when every tube is empty or holds only one colour.
Every colour must appear exactly 4 times. Use 5 tubes for 3 colours, 6 tubes for 4 colours, 7 tubes for 5 colours (the last two tubes are empty).
Reply with only the puzzle inside a ``` block in this exact format, nothing else:
tubes
<4 numbers per tube, one tube per line>"""

CONFIG: dict = {}


def request_text(difficulty: str, focus: str, config: dict | None = None) -> str:
    c = COLORS_FOR[difficulty]
    return f"Write a {difficulty} Vialfall puzzle with {c} colours. Skill to practise: {focus}."


class VialfallError(ValueError):
    pass


_BLOCK = re.compile(r"```[a-z]*\n?(.*?)```", re.S)


def extract(text: str) -> list[str] | None:
    m = _BLOCK.findall(text or "")
    body = (m[-1] if m else (text or "")).strip()
    lines = [ln.strip() for ln in body.splitlines() if ln.strip()]
    if lines and lines[0].lower().replace(" ", "") == "tubes":
        lines = lines[1:]
    return lines or None


@dataclass
class Check:
    valid: bool
    error: str = ""
    tubes: tuple = ()             # tuple of tuples, bottom -> top, only non-zero
    colors: int = 0
    n: int = 0
    min_moves: int = 0
    solution: tuple = ()          # ((from, to), ...)
    difficulty: str = ""
    skills: tuple = ()
    trivial: bool = False

    def features(self) -> dict:
        return {"colors": self.colors, "tubes": self.n, "cap": CAP, "min_moves": self.min_moves,
                "solution": [list(m) for m in self.solution], "difficulty": self.difficulty,
                "skills": list(self.skills)}

    def text(self) -> str:
        rows = []
        for t in self.tubes:
            vals = list(t) + [0] * (CAP - len(t))
            rows.append(" ".join(map(str, vals)))
        return "\n".join(["tubes", *rows])


def _parse(lines_or_text) -> tuple[list[tuple], str]:
    lines = lines_or_text if isinstance(lines_or_text, list) else extract(lines_or_text)
    if not lines:
        return [], "no puzzle"
    tubes = []
    for ln in lines:
        parts = ln.split()
        if len(parts) != CAP or any(not p.isdigit() for p in parts):
            return [], f"each tube line needs {CAP} numbers (0 or a colour)"
        vals = [int(p) for p in parts]
        if any(v > 5 for v in vals):
            return [], "colours are 1 to 5"
        seen_zero = False
        for v in vals:
            if v == 0:
                seen_zero = True
            elif seen_zero:
                return [], "zeros are only allowed at the top of a tube"
        tubes.append(tuple(v for v in vals if v != 0))
    return tubes, ""


def _solved(state) -> bool:
    return all(len(t) == 0 or len(set(t)) == 1 for t in state)


def _neighbors(state):
    n = len(state)
    first_empty = next((i for i, t in enumerate(state) if not t), None)
    out = []
    for i, src in enumerate(state):
        if not src:
            continue
        top = src[-1]
        run = 1
        while run < len(src) and src[-1 - run] == top:
            run += 1
        uniform = run == len(src)
        for j, dst in enumerate(state):
            if i == j or len(dst) == CAP:
                continue
            if not dst:
                if j != first_empty:
                    continue
                if uniform:
                    continue          # pouring a pure tube into an empty one never helps
            elif dst[-1] != top:
                continue
            k = min(run, CAP - len(dst))
            if k <= 0:
                continue
            new = list(state)
            new[i] = src[:-k]
            new[j] = dst + (top,) * k
            out.append((tuple(new), (i, j)))
    return out


def _bfs(start):
    if _solved(start):
        return 0, []
    seen = {start: None}           # state -> (parent, move)
    q = deque([start])
    while q and len(seen) < MAX_STATES:
        cur = q.popleft()
        for nxt, mv in _neighbors(cur):
            if nxt in seen:
                continue
            seen[nxt] = (cur, mv)
            if _solved(nxt):
                path = []
                s = nxt
                while seen[s] is not None:
                    parent, m = seen[s]
                    path.append(m)
                    s = parent
                path.reverse()
                return len(path), path
            q.append(nxt)
    return None, []


def _skills(tubes) -> tuple:
    stacking = any(
        any(t[i] == t[i + 1] == t[i + 2] for i in range(len(t) - 2)) for t in tubes)
    where = {}
    for idx, t in enumerate(tubes):
        for c in set(t):
            where[c] = where.get(c, 0) + 1
    scattered = any(v >= 3 for v in where.values())
    out = []
    if stacking:
        out.append("stacking")
    if scattered:
        out.append("scattered")
    if not stacking:
        out.append("clean")
    return tuple(out)


def check(lines_or_text) -> Check:
    tubes, err = _parse(lines_or_text)
    if err:
        return Check(False, error=err)
    n = len(tubes)
    if n < 4 or n > 8:
        return Check(False, error="use 4 to 8 tubes")
    counts: dict[int, int] = {}
    for t in tubes:
        for c in t:
            counts[c] = counts.get(c, 0) + 1
    colors = len(counts)
    if colors < 2 or colors > 5:
        return Check(False, error="use 2 to 5 colours")
    if any(v != CAP for v in counts.values()):
        return Check(False, error=f"every colour must appear exactly {CAP} times")
    if _solved(tubes):
        return Check(False, error="already solved")
    moves, path = _bfs(tuple(tubes))
    if moves is None:
        return Check(False, error="no solution exists")
    diff = "easy" if colors <= 3 else "medium" if colors == 4 else "hard"
    return Check(True, "", tuple(tubes), colors, n, moves, tuple(path), diff, _skills(tubes),
                 trivial=moves <= 3)


def score(text: str, difficulty: str, focus: str, config: dict | None = None) -> tuple[float, dict]:
    c = check(text)
    if not c.valid:
        return 0.0, {"stage": "invalid", "why": c.error}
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
    colors = COLORS_FOR[difficulty]
    for _ in range(tries):
        pool = [c for c in range(1, colors + 1) for _ in range(CAP)]
        rng.shuffle(pool)
        tubes = [tuple(pool[i * CAP:(i + 1) * CAP]) for i in range(colors)] + [(), ()]
        c = check([" ".join(map(str, list(t) + [0] * (CAP - len(t)))) for t in tubes])
        if c.valid and c.difficulty == difficulty and focus in c.skills and not c.trivial:
            return c
    return None
