"""Ice Slide Maze: game #5 on the Qedrift engine.

Grid: '#' wall, '.' floor, 'P' player, 'o' exit. The whole floor is ice: the
player slides in a chosen direction until a wall stops them. They win by
stopping on the exit.

Checker: breadth-first search over stopping positions; returns the fewest-slide
proof. Difficulty = fewest slides: easy 2-3, medium 4-5, hard 6+.
Skills (from the proof): "long slides" (a slide of 3+ cells), "sharp turns"
(2+ direction changes).
"""
from __future__ import annotations

import random
import re
from collections import deque
from dataclasses import dataclass, field

LEVELS = ["easy", "medium", "hard"]
FOCI = ("long slides", "sharp turns")
SKILLS_FOR = {"easy": FOCI, "medium": FOCI, "hard": FOCI}
DIRS = {"u": (0, -1), "d": (0, 1), "l": (-1, 0), "r": (1, 0)}

SYSTEM = """You write ice slide mazes.
Characters: # wall, . floor, P player, o exit. The player slides in a direction until a wall stops them. They win by stopping on the exit.
The maze is a rectangle, fully enclosed by walls, with exactly one P and one o.
Reply with only the maze inside a ``` block, nothing else."""


# Options a game maker can set when creating a variant of this game.
CONFIG = {"size": {"label": "Maze size", "options": ["small", "medium", "large"], "default": "medium"}}
_SIZE_BAND = {"small": (6, 7), "medium": (8, 9), "large": (10, 12)}


def request_text(difficulty: str, focus: str, config: dict | None = None) -> str:
    size = (config or {}).get("size") or "medium"
    lo, hi = _SIZE_BAND.get(size, (7, 9))
    return f"Write a {difficulty} ice slide maze, {lo + 1}x{hi + 1} or similar. Skill to practise: {focus}."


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
    moves: str = ""
    slides: int = 0
    difficulty: str = ""
    skills: tuple = ()
    trivial: bool = False
    features_extra: dict = field(default_factory=dict)

    def features(self) -> dict:
        return {"moves": self.moves, "slides": self.slides, "difficulty": self.difficulty,
                "skills": list(self.skills), **self.features_extra}


def _parse(rows):
    if not rows or any(len(r) != len(rows[0]) for r in rows):
        return None, "rows must be the same length"
    w, h = len(rows[0]), len(rows)
    if not (4 <= w <= 10 and 4 <= h <= 10):
        return None, "maze must be 4 to 10 cells wide and high"
    if any(ch not in "#.Po" for r in rows for ch in r):
        return None, "use only # . P o"
    if any(ch != "#" for ch in rows[0] + rows[-1]):
        return None, "top and bottom rows must be walls"
    if any(r[0] != "#" or r[-1] != "#" for r in rows):
        return None, "left and right columns must be walls"
    ps = [(x, y) for y, r in enumerate(rows) for x, ch in enumerate(r) if ch == "P"]
    os_ = [(x, y) for y, r in enumerate(rows) for x, ch in enumerate(r) if ch == "o"]
    if len(ps) != 1:
        return None, "need exactly one P"
    if len(os_) != 1:
        return None, "need exactly one o"
    if ps[0] == os_[0]:
        return None, "P and o cannot be on the same cell"
    return (rows, ps[0], os_[0]), ""


def _slide(rows, x, y, d):
    dx, dy = DIRS[d]
    nx, ny = x + dx, y + dy
    if rows[ny][nx] == "#":
        return None
    while rows[ny][nx] != "#":
        x, y = nx, ny
        nx, ny = x + dx, y + dy
    return x, y


def solve_rows(rows):
    parsed, err = _parse(rows)
    if err:
        return None, err
    rows, start, goal = parsed
    prev = {start: None}
    q = deque([start])
    while q:
        x, y = q.popleft()
        if (x, y) == goal:
            moves = []
            cur = (x, y)
            while prev[cur] is not None:
                cur, d = prev[cur]
                moves.append(d)
            return "".join(reversed(moves)), ""
        for d in "udlr":
            nxt = _slide(rows, x, y, d)
            if nxt and nxt not in prev:
                prev[nxt] = ((x, y), d)
                q.append(nxt)
    return "", "the exit cannot be reached"


def check(rows_or_text) -> Check:
    rows = rows_or_text if isinstance(rows_or_text, list) else extract(rows_or_text)
    if not rows:
        return Check(False, error="no maze")
    rows = [str(r) for r in rows]
    moves, err = solve_rows(rows)
    if err:
        return Check(False, error=err)
    # measure the proof
    parsed, _ = _parse(rows)
    _, start, goal = parsed
    x, y = start
    lengths, changes = [], 0
    prev_d = None
    for d in moves:
        nx, ny = _slide(rows, x, y, d)
        lengths.append(abs(nx - x) + abs(ny - y))
        if prev_d and DIRS[prev_d][0] * DIRS[d][0] + DIRS[prev_d][1] * DIRS[d][1] == 0:
            changes += 1
        prev_d = d
        x, y = nx, ny
    slides = len(moves)
    skills = []
    if max(lengths) >= 3:
        skills.append("long slides")
    if changes >= 2:
        skills.append("sharp turns")
    diff = "easy" if slides <= 3 else "medium" if slides <= 5 else "hard"
    return Check(True, rows, "", moves, slides, diff, tuple(skills), trivial=(slides <= 1),
                 features_extra={"longest_slide": max(lengths), "turns": changes})


def score(text: str, difficulty: str, focus: str, config: dict | None = None) -> tuple[float, dict]:
    c = check(text)
    if not c.valid:
        return 0.0, {"stage": "invalid", "why": c.error}
    size = (config or {}).get("size")
    if size:
        lo, hi = _SIZE_BAND.get(size, (6, 12))
        big = max(len(c.rows), len(c.rows[0]))
        if not lo <= big <= hi:
            return 0.0, {"stage": "invalid", "why": f"maze must be {size} ({lo + 1}-{hi + 1} wide)"}
    r = 0.4
    gap = abs(LEVELS.index(c.difficulty) - LEVELS.index(difficulty))
    r += 0.3 if gap == 0 else 0.15 if gap == 1 else 0.0
    r += 0.2 if focus in c.skills else 0.0
    r += 0.1 if not c.trivial else 0.0
    return round(r, 4), {"stage": "valid", **c.features()}


def _random_maze(rng: random.Random, size: str | None = None) -> list[str]:
    lo, hi = _SIZE_BAND.get(size or "medium", (6, 9))
    if size is None:
        lo, hi = 6, 9
    w, h = rng.randint(lo, hi), rng.randint(lo, hi)
    g = [["." for _ in range(w)] for _ in range(h)]
    for x in range(w):
        g[0][x] = g[h - 1][x] = "#"
    for y in range(h):
        g[y][0] = g[y][w - 1] = "#"
    for y in range(1, h - 1):
        for x in range(1, w - 1):
            if rng.random() < rng.choice([0.12, 0.2, 0.28]):
                g[y][x] = "#"
    free = [(x, y) for y in range(1, h - 1) for x in range(1, w - 1) if g[y][x] == "."]
    if len(free) < 4:
        return []
    (px, py), (ox, oy) = rng.sample(free, 2)
    g[py][px] = "P"; g[oy][ox] = "o"
    return ["".join(r) for r in g]


def sample_for(rng: random.Random, difficulty: str, focus: str, tries: int = 3000,
               config: dict | None = None) -> Check | None:
    size = (config or {}).get("size")
    for _ in range(tries):
        rows = _random_maze(rng, size)
        if not rows:
            continue
        c = check(rows)
        if c.valid and c.difficulty == difficulty and focus in c.skills and not c.trivial:
            return c
    return None

def answer_text(c: Check) -> str:
    return "```\n" + "\n".join(c.rows) + "\n```"
