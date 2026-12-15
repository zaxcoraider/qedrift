"""Level format: parse, validate and render Qedrift levels.

A level is a rectangle of text rows. Characters:

    #  wall               .  floor (a space also counts as floor)
    ~  ice                o  target
    P  player             +  player on a target    p  player on ice
    B  box                *  box on a target       b  box on ice

Targets are never ice. Crates slide across ice; the player does not.
"""
from __future__ import annotations

from dataclasses import dataclass

WALL, FLOOR, ICE, TARGET = "#", ".", "~", "o"

_TILE = {"#": WALL, ".": FLOOR, " ": FLOOR, "~": ICE, "o": TARGET,
         "P": FLOOR, "+": TARGET, "p": ICE, "B": FLOOR, "*": TARGET, "b": ICE}
_PLAYER = set("P+p")
_BOX = set("B*b")

MAX_SIDE = 12
MAX_BOXES = 4


class LevelError(ValueError):
    """The text is not a valid Qedrift level."""


@dataclass(frozen=True)
class Level:
    w: int
    h: int
    tiles: tuple[str, ...]      # one of WALL/FLOOR/ICE/TARGET per cell, row-major
    player: int                 # cell index
    boxes: tuple[int, ...]      # cell indices, sorted

    @property
    def targets(self) -> tuple[int, ...]:
        return tuple(i for i, t in enumerate(self.tiles) if t == TARGET)


def parse(text: str | list[str]) -> Level:
    rows = text if isinstance(text, list) else text.strip("\n").split("\n")
    rows = [r.rstrip("\r") for r in rows]
    if not rows or not any(rows):
        raise LevelError("empty level")
    h, w = len(rows), max(len(r) for r in rows)
    if w > MAX_SIDE or h > MAX_SIDE:
        raise LevelError(f"too big: {w}x{h}, max {MAX_SIDE}x{MAX_SIDE}")

    tiles, boxes, players = [], [], []
    for y, row in enumerate(rows):
        for x in range(w):
            c = row[x] if x < len(row) else "#"   # pad short rows with wall
            if c not in _TILE:
                raise LevelError(f"unknown character {c!r} at row {y + 1}, column {x + 1}")
            i = y * w + x
            tiles.append(_TILE[c])
            if c in _PLAYER:
                players.append(i)
            if c in _BOX:
                boxes.append(i)

    if len(players) != 1:
        raise LevelError(f"need exactly 1 player, found {len(players)}")
    n_targets = tiles.count(TARGET)
    if not boxes:
        raise LevelError("need at least 1 box")
    if len(boxes) > MAX_BOXES:
        raise LevelError(f"too many boxes: {len(boxes)}, max {MAX_BOXES}")
    if len(boxes) != n_targets:
        raise LevelError(f"boxes ({len(boxes)}) and targets ({n_targets}) must match")

    level = Level(w, h, tuple(tiles), players[0], tuple(sorted(boxes)))
    _check_enclosed(level)
    return level


def _check_enclosed(level: Level) -> None:
    """Every cell the player could ever walk on must be inside walls."""
    seen, stack = {level.player}, [level.player]
    while stack:
        i = stack.pop()
        x, y = i % level.w, i // level.w
        if x in (0, level.w - 1) or y in (0, level.h - 1):
            raise LevelError("level is not enclosed by walls")
        for n in (i - 1, i + 1, i - level.w, i + level.w):
            if level.tiles[n] != WALL and n not in seen:
                seen.add(n)
                stack.append(n)


def render(level: Level, player: int | None = None, boxes: tuple[int, ...] | None = None) -> str:
    player = level.player if player is None else player
    boxset = set(level.boxes if boxes is None else boxes)
    out = []
    for i, t in enumerate(level.tiles):
        if i == player:
            c = {"o": "+", "~": "p"}.get(t, "P")
        elif i in boxset:
            c = {"o": "*", "~": "b"}.get(t, "B")
        else:
            c = t
        out.append(c)
    return "\n".join("".join(out[y * level.w:(y + 1) * level.w]) for y in range(level.h))
