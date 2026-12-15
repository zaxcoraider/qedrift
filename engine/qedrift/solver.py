"""Solver: proves a level can be won and measures how hard it is.

Search is over pushes (the player's free walking between pushes is folded
into a reachability check), which keeps it fast enough to judge thousands
of generated levels during training. It returns the fewest-pushes solution
and the full move string to replay it.
"""
from __future__ import annotations

from collections import deque
from dataclasses import dataclass, field

from .level import WALL, Level
from .rules import DIRS, is_dead_corner, offset, push_box, won

DEFAULT_LIMIT = 200_000


@dataclass
class Result:
    status: str                    # "solved" | "unsolvable" | "limit"
    pushes: int = 0
    moves: str = ""
    slides: int = 0                # pushes in the solution where a crate slid on ice
    explored: int = 0
    stats: dict = field(default_factory=dict)

    @property
    def solved(self) -> bool:
        return self.status == "solved"


def _reach(level: Level, start: int, boxes: frozenset) -> dict[int, tuple[int, str] | None]:
    """Cells the player can walk to without pushing, with back-pointers."""
    prev: dict[int, tuple[int, str] | None] = {start: None}
    q = deque([start])
    while q:
        i = q.popleft()
        for d in DIRS:
            n = i + offset(level, d)
            if n not in prev and level.tiles[n] != WALL and n not in boxes:
                prev[n] = (i, d)
                q.append(n)
    return prev


def _walk(prev, goal: int) -> str:
    path = []
    while prev[goal] is not None:
        goal, d = prev[goal]
        path.append(d)
    return "".join(reversed(path))


def solve(level: Level, limit: int = DEFAULT_LIMIT) -> Result:
    start_boxes = frozenset(level.boxes)
    if won(level, start_boxes):
        return Result("solved", explored=1)

    start_reach = _reach(level, level.player, start_boxes)
    start_key = (start_boxes, min(start_reach))
    # parent[key] = (parent_key, walk_moves, push_dir, slid)
    parent = {start_key: None}
    reach_cache = {start_key: (level.player, start_reach)}
    q = deque([start_key])
    explored = 0

    while q:
        key = q.popleft()
        explored += 1
        if explored > limit:
            return Result("limit", explored=explored)
        boxes, _ = key
        player, reach = reach_cache.pop(key)
        for b in boxes:
            for d in DIRS:
                off = offset(level, d)
                stand = b - off
                if stand not in reach:
                    continue
                end = push_box(level, b, off, boxes)
                if end is None:
                    continue
                if is_dead_corner(level, end):
                    continue
                nboxes = (boxes - {b}) | {end}
                new_player = b
                nreach = _reach(level, new_player, nboxes)
                nkey = (nboxes, min(nreach))
                if nkey in parent:
                    continue
                parent[nkey] = (key, _walk(reach, stand), d, (end - (b + off)) // off)
                if won(level, nboxes):
                    return _build(parent, nkey, explored)
                reach_cache[nkey] = (new_player, nreach)
                q.append(nkey)
    return Result("unsolvable", explored=explored)


def _build(parent, key, explored: int) -> Result:
    parts, pushes, slides = [], 0, 0
    while parent[key] is not None:
        key, walk, d, slid = parent[key]
        parts.append(walk + d)
        pushes += 1
        slides += 1 if slid else 0
    moves = "".join(reversed(parts))
    return Result("solved", pushes=pushes, moves=moves, slides=slides, explored=explored,
                  stats={"moves": len(moves)})


def difficulty(level: Level, res: Result) -> dict:
    """Simple, explainable difficulty features for training and adaptation."""
    return {
        "boxes": len(level.boxes),
        "pushes": res.pushes,
        "moves": len(res.moves),
        "ice_slides": res.slides,
        "explored": res.explored,
        "size": f"{level.w}x{level.h}",
    }
