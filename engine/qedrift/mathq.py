"""Quick Math: game #2 on the Qedrift engine.

The model writes an arithmetic expression; this checker proves it is valid and
computes the exact answer (it never trusts an answer the model writes). The
checker also measures difficulty and which skill the question practises, so
the same draft -> check -> pick loop and the same reward shape work here.

Difficulty points (0 = easy, 1-2 = medium, 3+ = hard):
  +1 per operator after the first, +1 brackets, +1 negative numbers,
  +1 any division, +1 multiplication with a number above 10,
  +1 a number above 20, +1 a number above 100.
"""
from __future__ import annotations

import random
import re
from dataclasses import dataclass, field
from fractions import Fraction

LEVELS = ["easy", "medium", "hard"]
SKILLS = ("adding and subtracting", "times tables", "order of operations", "negative numbers")
SKILLS_FOR = {"easy": ("adding and subtracting", "times tables"),
              "medium": SKILLS, "hard": SKILLS}
MAX_OPS, MAX_NUMBER, MAX_ANSWER = 5, 999, 9999

SYSTEM = """You write arithmetic questions for a quick mental-math game.
Use whole numbers, + - × ÷ and brackets. Division must come out exact. The answer must be a whole number.
Reply with only the expression inside a ``` block, without "= ?" and without the answer."""


# Options a game maker can set when creating a variant of this game.
CONFIG = {"max_number": {"label": "Numbers up to", "options": [20, 100, 1000], "default": 1000}}


def request_text(difficulty: str, skill: str, config: dict | None = None) -> str:
    cap = (config or {}).get("max_number") or 0
    lim = f" Use only numbers up to {cap}." if cap else ""
    return f"Write a {difficulty} question. Skill to practise: {skill}.{lim}"


class MathError(ValueError):
    pass


@dataclass
class Check:
    valid: bool
    expr: str = ""
    answer: int | None = None
    error: str = ""
    ops: int = 0
    kinds: set = field(default_factory=set)
    max_number: int = 0
    brackets: bool = False
    negative: bool = False
    mixed: bool = False          # mixes +/- with ×/÷ (order of operations matters)
    points: int = 0
    difficulty: str = ""
    skills: tuple = ()
    trivial: bool = False

    def features(self) -> dict:
        return {"ops": self.ops, "kinds": sorted(self.kinds), "max_number": self.max_number,
                "brackets": self.brackets, "negative": self.negative, "mixed": self.mixed,
                "points": self.points, "difficulty": self.difficulty, "skills": list(self.skills)}


# ---------- parsing (no eval: a tiny recursive-descent parser over Fractions) ----------
_TOKEN = re.compile(r"\s*(\d+|[-+*/()])")
_NORMAL = str.maketrans({"×": "*", "x": "*", "X": "*", "·": "*", "÷": "/", "−": "-", "–": "-"})


def _tokens(expr: str) -> list[str]:
    s = expr.translate(_NORMAL).strip().rstrip("=?").strip()
    out, i = [], 0
    while i < len(s):
        m = _TOKEN.match(s, i)
        if not m:
            raise MathError(f"unexpected character {s[i]!r}")
        out.append(m.group(1))
        i = m.end()
        while i < len(s) and s[i].isspace():
            i += 1
    if not out:
        raise MathError("empty expression")
    return out


class _Parser:
    def __init__(self, toks: list[str]):
        self.t, self.i = toks, 0
        self.ops, self.kinds, self.numbers = 0, set(), []
        self.brackets = self.negative = False
        self.levels: list[set] = [set()]   # operator kinds used at each bracket depth

    def peek(self):
        return self.t[self.i] if self.i < len(self.t) else None

    def take(self):
        tok = self.peek()
        self.i += 1
        return tok

    def expr(self) -> Fraction:
        v = self.term()
        while self.peek() in ("+", "-"):
            op = self.take()
            self._op(op)
            r = self.term()
            v = v + r if op == "+" else v - r
            if v < 0:
                self.negative = True
        return v

    def term(self) -> Fraction:
        v = self.unary()
        while self.peek() in ("*", "/"):
            op = self.take()
            self._op(op)
            r = self.unary()
            if op == "*":
                v = v * r
            else:
                if r == 0:
                    raise MathError("division by zero")
                if (v / r).denominator != 1:
                    raise MathError("division is not exact")
                v = v / r
        return v

    def unary(self) -> Fraction:
        if self.peek() == "-":
            self.take()
            self.negative = True
            return -self.atom()
        return self.atom()

    def atom(self) -> Fraction:
        tok = self.take()
        if tok is None:
            raise MathError("expression ends too early")
        if tok == "(":
            self.brackets = True
            self.levels.append(set())
            v = self.expr()
            if self.take() != ")":
                raise MathError("missing closing bracket")
            self.levels.pop()
            return v
        if tok.isdigit():
            n = int(tok)
            if n > MAX_NUMBER:
                raise MathError(f"number {n} is larger than {MAX_NUMBER}")
            self.numbers.append(n)
            return Fraction(n)
        raise MathError(f"unexpected {tok!r}")

    def _op(self, op: str):
        self.ops += 1
        self.kinds.add(op)
        self.levels[-1].add(op)


def check(expr: str) -> Check:
    """Validate an expression and measure it. Never raises."""
    expr = (expr or "").strip()
    try:
        p = _Parser(_tokens(expr))
        value = p.expr()
        if p.peek() is not None:
            raise MathError(f"unexpected {p.peek()!r} after the expression")
    except MathError as e:
        return Check(False, expr, error=str(e))
    if p.ops == 0:
        return Check(False, expr, error="needs at least one operation")
    if p.ops > MAX_OPS:
        return Check(False, expr, error=f"more than {MAX_OPS} operations")
    if value.denominator != 1:
        return Check(False, expr, error="answer is not a whole number")
    ans = int(value)
    if abs(ans) > MAX_ANSWER:
        return Check(False, expr, error="answer is too large")
    if ans < 0:
        p.negative = True
    mx = max(p.numbers) if p.numbers else 0
    add, mul = p.kinds & {"+", "-"}, p.kinds & {"*", "/"}
    mixed = bool(add and mul)
    pts = ((p.ops - 1) + p.brackets + p.negative + ("/" in p.kinds)
           + ("*" in p.kinds and mx > 10) + (mx > 20) + (mx > 100))
    diff = "easy" if pts == 0 else "medium" if pts <= 2 else "hard"
    skills = []
    if add and not mul:
        skills.append("adding and subtracting")
    if mul:
        skills.append("times tables")
    if p.brackets or mixed:
        skills.append("order of operations")
    if p.negative:
        skills.append("negative numbers")
    small = [n for n in p.numbers if n <= 1]
    trivial = p.ops == 1 and (bool(small) or ans in p.numbers and "*" in p.kinds)
    return Check(True, expr, ans, "", p.ops, p.kinds, mx, p.brackets, p.negative, mixed,
                 pts, diff, tuple(skills), trivial)


def pretty(expr: str) -> str:
    """Display form: 12*3-4 -> 12 × 3 − 4."""
    toks = _tokens(expr)
    show = {"*": "×", "/": "÷", "-": "−"}
    out = []
    for k, tok in enumerate(toks):
        unary = tok == "-" and (k == 0 or toks[k - 1] in "+-*/(")
        if tok in "+-*/" and not unary:
            out.append(f" {show.get(tok, tok)} ")
        else:
            out.append(show.get(tok, tok) if tok == "-" else tok)
    return "".join(out).replace("( ", "(").replace(" )", ")")


# ---------- reward (same shape as the ice puzzle) ----------
_BLOCK = re.compile(r"```[a-z]*\n?(.*?)```", re.S)


def extract(text: str) -> str | None:
    m = _BLOCK.findall(text or "")
    body = (m[-1] if m else (text or "")).strip()
    lines = [ln.strip() for ln in body.splitlines() if ln.strip()]
    if not lines:
        return None
    return lines[0].split("=")[0].strip() or None


def score(text: str, difficulty: str, skill: str, config: dict | None = None) -> tuple[float, dict]:
    """0 broken, 0.4 valid, +0.3 right difficulty (0.15 one level off),
    +0.2 practises the skill, +0.1 not trivial. Max 1.0."""
    expr = extract(text)
    if not expr:
        return 0.0, {"stage": "no_question"}
    c = check(expr)
    if not c.valid:
        return 0.0, {"stage": "invalid", "why": c.error}
    cap = (config or {}).get("max_number")
    if cap and c.max_number > cap:
        return 0.0, {"stage": "invalid", "why": f"a number is above {cap}"}
    r = 0.4
    gap = abs(LEVELS.index(c.difficulty) - LEVELS.index(difficulty))
    r += 0.3 if gap == 0 else 0.15 if gap == 1 else 0.0
    r += 0.2 if skill in c.skills else 0.0
    r += 0.1 if not c.trivial else 0.0
    return round(r, 4), {"stage": "valid", "answer": c.answer, **c.features()}


# ---------- generator (training data + fallback) ----------
def _rand_expr(rng: random.Random) -> str:
    n_ops = rng.choice([1, 1, 1, 2, 2, 3, 4])
    big = rng.random()
    hi = 10 if big < .45 else 20 if big < .75 else 60 if big < .92 else 150
    ops = rng.choices(["+", "-", "*", "/"], weights=[4, 4, 3, 1.5], k=n_ops)
    nums = [rng.randint(1, hi) for _ in range(n_ops + 1)]
    for k, op in enumerate(ops):           # make divisions exact and keep products small
        if op == "*":
            nums[k + 1] = rng.randint(2, 12)
        if op == "/":
            d = rng.randint(2, 12)
            nums[k + 1] = d
            nums[k] = d * rng.randint(1, 12)
    parts = [str(nums[0])]
    for op, n in zip(ops, nums[1:]):
        parts += [op, str(n)]
    if n_ops >= 2 and rng.random() < .4:   # wrap one + or - in brackets
        idx = [i for i in range(1, len(parts), 2) if parts[i] in "+-"]
        if idx:
            i = rng.choice(idx)
            parts[i - 1] = "(" + parts[i - 1]
            parts[i + 1] = parts[i + 1] + ")"
    if rng.random() < .12:
        parts[0] = "-" + parts[0]
    return " ".join(parts)


def sample_for(rng: random.Random, difficulty: str, skill: str, tries: int = 4000,
               config: dict | None = None) -> Check | None:
    cap = (config or {}).get("max_number")
    for _ in range(tries):
        c = check(_rand_expr(rng))
        if cap and c.max_number > cap:
            continue
        if c.valid and c.difficulty == difficulty and skill in c.skills and not c.trivial:
            return c
    return None


def fix_skill(difficulty: str, skill: str) -> str:
    """Pick a skill that exists at this difficulty."""
    return skill if skill in SKILLS_FOR[difficulty] else SKILLS_FOR[difficulty][0]
