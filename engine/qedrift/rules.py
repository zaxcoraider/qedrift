"""Game rules. This file is the single source of truth: the solver and the
browser game must behave exactly like `step`."""
from __future__ import annotations

from dataclasses import dataclass

from .level import ICE, TARGET, WALL, Level

DIRS = {"u": (0, -1), "d": (0, 1), "l": (-1, 0), "r": (1, 0)}


@dataclass(frozen=True)
class Step:
    player: int
    boxes: tuple[int, ...]
    pushed: bool
    slid: int          # extra cells a pushed crate slid on ice


def offset(level: Level, d: str) -> int:
    dx, dy = DIRS[d]
    return dy * level.w + dx


def push_box(level: Level, box: int, off: int, boxes) -> int | None:
    """Where a crate at `box` ends up when pushed by `off`, or None if blocked.
    After the first cell it keeps sliding while it sits on ice and the next
    cell is free."""
    b = box + off
    if level.tiles[b] == WALL or b in boxes:
        return None
    while level.tiles[b] == ICE:
        nb = b + off
        if level.tiles[nb] == WALL or nb in boxes:
            break
        b = nb
    return b


def step(level: Level, player: int, boxes: tuple[int, ...], d: str) -> Step | None:
    off = offset(level, d)
    n = player + off
    if level.tiles[n] == WALL:
        return None
    if n not in boxes:
        return Step(n, boxes, False, 0)
    end = push_box(level, n, off, boxes)
    if end is None:
        return None
    new = tuple(sorted(end if b == n else b for b in boxes))
    return Step(n, new, True, abs(end - (n + off)) // abs(off))


def won(level: Level, boxes) -> bool:
    return all(level.tiles[b] == TARGET for b in boxes)


def is_dead_corner(level: Level, b: int) -> bool:
    """A crate in a wall corner that is not on a target can never move again."""
    if level.tiles[b] == TARGET:
        return False
    t, w = level.tiles, level.w
    vert = t[b - w] == WALL or t[b + w] == WALL
    horiz = t[b - 1] == WALL or t[b + 1] == WALL
    return vert and horiz


def play(level: Level, moves: str):
    """Replay a move string like 'rrul'. Returns (player, boxes). Raises on an illegal move."""
    p, bx = level.player, level.boxes
    for k, d in enumerate(moves):
        s = step(level, p, bx, d)
        if s is None:
            raise ValueError(f"move {k + 1} ({d}) is blocked")
        p, bx = s.player, s.boxes
    return p, bx
