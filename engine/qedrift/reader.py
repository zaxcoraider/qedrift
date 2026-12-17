"""Player reader: turns a play log into a plan for the next level.

Rune gives calibrated-ish probabilities for the soft questions (frustrated,
about to quit, what they struggle with). Plain facts handle "too easy",
which Rune under-reads. The planner combines both into a level request.
"""
from __future__ import annotations

from dataclasses import dataclass, field

from .fireworks import rune

LEVELS = ["easy", "medium", "hard"]
FOCUS = {"ice": "ice slides", "corners": "keeping crates out of corners",
         "order": "pushing crates in the right order"}

QUESTIONS = {
    "frustrated": {"type": "noul", "instructions": "Is the player frustrated right now?"},
    "about_to_quit": {"type": "noul", "instructions": "Is the player likely to quit the game soon?"},
    "main_trouble": {"type": "choice", "instructions": "What is the player mainly struggling with?",
                     "criteria": {"ice": "crates sliding on ice further than expected",
                                  "corners": "pushing crates into corners where they get stuck",
                                  "order": "pushing crates in the wrong order",
                                  "none": "no clear struggle"}},
}


@dataclass
class PlayLog:
    difficulty: str            # difficulty of the level just played
    par_moves: int             # solver's move count
    moves: int
    seconds: float
    undos: int = 0
    restarts: int = 0
    undos_after_slide: int = 0
    dead_corners: int = 0
    longest_pause: float = 0
    solved: bool = True
    gave_up: bool = False
    recent: list[str] = field(default_factory=list)   # last few actions, plain words

    def to_text(self) -> str:
        return (f"Puzzle game play log (one level, {self.difficulty} difficulty, solver par {self.par_moves} moves).\n"
                f"result: {'solved' if self.solved else 'gave up' if self.gave_up else 'unfinished'}. "
                f"time on level: {self.seconds:.0f} seconds. moves: {self.moves}. undos: {self.undos} "
                f"({self.undos_after_slide} right after a crate slid on ice). restarts: {self.restarts}. "
                f"crates pushed into a dead corner: {self.dead_corners}. longest pause: {self.longest_pause:.0f} seconds.\n"
                f"last actions: {', '.join(self.recent[-10:]) or 'none'}")


def too_easy(log: PlayLog) -> bool:
    return (log.solved and log.undos == 0 and log.restarts == 0
            and log.moves <= log.par_moves * 1.3 and log.seconds <= 8 + log.par_moves * 2)


@dataclass
class Plan:
    difficulty: str
    focus: str
    reason: str
    reading: dict


def _questions(log: PlayLog) -> dict:
    """Only offer a trouble the log has evidence for, so Rune can't guess one."""
    crit = dict(QUESTIONS["main_trouble"]["criteria"])
    if log.undos_after_slide == 0 and not any("slid" in a for a in log.recent):
        crit.pop("ice")
    if log.dead_corners == 0:
        crit.pop("corners")
    if log.undos + log.restarts == 0 and log.solved:
        crit.pop("order")
    qs = {k: v for k, v in QUESTIONS.items() if k != "main_trouble"}
    if len(crit) > 1:
        qs["main_trouble"] = {**QUESTIONS["main_trouble"], "criteria": crit}
    return qs


def plan_next(log: PlayLog, ask=rune) -> Plan:
    frus = quit_ = None
    trouble = "none"
    reading = {"too_easy": too_easy(log)}
    try:
        ans, _, _ = ask(log.to_text(), _questions(log))
        ans.setdefault("main_trouble", {"choice": "none"})
        frus = ans["frustrated"]["noul"]
        quit_ = ans["about_to_quit"]["noul"]
        trouble = ans["main_trouble"]["choice"]
        reading.update(frustrated=round(frus, 3), about_to_quit=round(quit_, 3), trouble=trouble)
    except Exception:
        # Rune unavailable (e.g. no credit or network): plan from plain facts only,
        # so the game keeps serving proven levels instead of failing.
        reading["facts_only"] = True
    i = LEVELS.index(log.difficulty)
    struggling = (not log.solved) or (quit_ is not None and quit_ > 0.7) or (frus is not None and frus > 0.8)
    if struggling:
        i, why = max(0, i - 1), "struggling: step down"
    elif reading["too_easy"]:
        i, why = min(2, i + 1), "too easy: step up"
    else:
        why = "about right: hold"
    # no clear trouble: rotate skills so play stays varied
    focus = FOCUS.get(trouble) or ["ice slides", "keeping crates out of corners",
                                   "pushing crates in the right order"][log.moves % 3]
    if trouble != "none":
        why += f", practise {focus}"
    return Plan(LEVELS[i], focus, why, reading)
