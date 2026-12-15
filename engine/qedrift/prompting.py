"""Prompt for asking a model to write a Qedrift level, and parsing its answer."""
from __future__ import annotations

import re

SYSTEM = """You design levels for a box-pushing puzzle game with ice.
Characters: # wall, . floor, ~ ice, o target, P player, B box, * box already on a target, + player on a target, p player on ice, b box on ice.
Rules: the player pushes one box at a time and cannot pull. A pushed box moves one cell, then keeps sliding while it is on ice until a wall or another box stops it. The player never slides. Targets are never on ice.
A valid level: a rectangle at most 10x10, fully enclosed by walls, exactly one player, the same number of boxes and targets (1 to 3), and it must be solvable.
Reply with only the level inside a ``` block, nothing else."""


def request_text(difficulty: str, focus: str, boxes: int, size: int) -> str:
    return (f"Write a {difficulty} level, about {size}x{size}, with {boxes} box(es). "
            f"Skill to practise: {focus}.")


_BLOCK = re.compile(r"```[a-z]*\n(.*?)```", re.S)


def extract_level(text: str) -> list[str] | None:
    m = _BLOCK.findall(text or "")
    body = m[-1] if m else text
    rows = [r.rstrip() for r in body.strip("\n").split("\n") if r.strip()]
    return rows or None
