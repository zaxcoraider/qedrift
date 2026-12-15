"""Random level maker: builds candidate rooms and keeps only levels the solver
proves solvable. Used to make training data with exact difficulty labels."""
from __future__ import annotations

import random

from .level import ICE, TARGET, WALL, FLOOR, Level, LevelError, parse, render
from .solver import difficulty, solve

FOCI = ("ice slides", "keeping crates out of corners", "pushing crates in the right order")


def _room(rng: random.Random, w: int, h: int, boxes: int) -> list[str] | None:
    g = [[WALL] * w for _ in range(h)]
    for y in range(1, h - 1):
        for x in range(1, w - 1):
            g[y][x] = FLOOR
    inner = [(x, y) for y in range(1, h - 1) for x in range(1, w - 1)]
    rng.shuffle(inner)
    # interior walls
    for x, y in inner[: rng.randint(0, len(inner) // 5)]:
        g[y][x] = WALL
    # ice patches: short straight runs
    for _ in range(rng.randint(0, 3)):
        x, y = rng.randint(1, w - 2), rng.randint(1, h - 2)
        dx, dy = rng.choice([(1, 0), (0, 1)])
        for k in range(rng.randint(2, 5)):
            cx, cy = x + dx * k, y + dy * k
            if 0 < cx < w - 1 and 0 < cy < h - 1 and g[cy][cx] == FLOOR:
                g[cy][cx] = ICE
    free = [(x, y) for x, y in inner if g[y][x] == FLOOR]
    ice_or_floor = [(x, y) for x, y in inner if g[y][x] in (FLOOR, ICE)]
    if len(free) < boxes + 1 or len(ice_or_floor) < 2 * boxes + 1:
        return None
    rng.shuffle(free)
    targets = free[:boxes]
    for x, y in targets:
        g[y][x] = TARGET
    rest = [c for c in ice_or_floor if c not in targets]
    rng.shuffle(rest)
    box_cells, (px, py) = rest[:boxes], rest[boxes]
    rows = [list(r) for r in g]
    for x, y in box_cells:
        rows[y][x] = "b" if g[y][x] == ICE else "B"
    rows[py][px] = "p" if g[py][px] == ICE else "P"
    return ["".join(r) for r in rows]


def label(level: Level, res) -> dict:
    d = difficulty(level, res)
    p = d["pushes"]
    d["difficulty"] = "easy" if p <= 3 else "medium" if p <= 7 else "hard"
    if d["ice_slides"] >= 1:
        d["focus"] = "ice slides"
    elif d["boxes"] >= 2:
        d["focus"] = "pushing crates in the right order"
    else:
        d["focus"] = "keeping crates out of corners"
    return d


def sample(rng: random.Random, tries: int = 200, limit: int = 60_000):
    """Return (rows, labels) for one solvable, non-trivial random level, or None."""
    for _ in range(tries):
        w, h = rng.randint(6, 10), rng.randint(6, 10)
        boxes = rng.choice([1, 1, 2, 2, 3])
        rows = _room(rng, w, h, boxes)
        if not rows:
            continue
        try:
            lv = parse(rows)
        except LevelError:
            continue
        res = solve(lv, limit=limit)
        if not res.solved or res.pushes < 2:
            continue
        return render(lv).split("\n"), {**label(lv, res), "size": max(w, h)}
    return None


def sample_for(rng: random.Random, difficulty: str, focus: str | None = None, tries: int = 400):
    """A solver-proven random level of the wanted difficulty (fallback / first level)."""
    best = None
    for _ in range(tries):
        s = sample(rng, tries=50)
        if not s:
            continue
        if s[1]["difficulty"] == difficulty:
            if focus is None or s[1]["focus"] == focus:
                return s
            best = best or s
    return best
