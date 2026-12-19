"""The Qedrift engine, generic over any game that has a checker.

A game is one module with this contract (see docs/ADD_YOUR_GAME.md):

    LEVELS        list of difficulty names, easiest first
    SKILLS_FOR    {difficulty: tuple of skill names}
    SYSTEM        prompt that explains the format to the model
    request_text(difficulty, focus) -> str
    check(text_or_value) -> object with .valid, .error, .difficulty, .skills, .trivial, .features()
    answer_text(check) -> str            how the puzzle is written in an example / model reply
    score(text, difficulty, focus) -> (reward 0..1, info dict)     same shape for every game
    sample_for(rng, difficulty, focus) -> check or None            checker-backed generator (data + fallback)

The engine does the rest: read the player -> plan -> draft n puzzles in
parallel -> checker judges each -> keep the proven ones -> pick the one that
best fits the plan -> fill gaps from the generator. Every puzzle a player gets
has been proven valid by the checker.
"""
from __future__ import annotations

import inspect
import json
import os
import random
import time
from concurrent.futures import ThreadPoolExecutor
from dataclasses import asdict

from . import lightsout, minisudoku, mitosis, slidemaze, vialfall, wordladder
from .fireworks import GLM_FLASH, FireworksError, chat, rune
from .reader import Plan

GAMES = {"lights": lightsout, "sudoku": minisudoku, "maze": slidemaze, "ladder": wordladder, "mitosis": mitosis, "vialfall": vialfall}
# Measured per game (scripts/games_eval.py, 240 requests each): the combined
# SFT model wins on Word Ladders (94% valid / 50% on target vs 92/17 for the
# base model). The dedicated games3-v1 model wins on Mini Sudoku (54/29 vs
# 47/15 base; in the product loop it made 17/18 served puzzles vs 0/18 for
# base, 1.3s vs 4.6s) but is worse on Lights Out and Ice Slide Maze, so those
# two keep the base GLM 5.3 Flash. Override all with QD_GAME_DESIGNER.
COMBINED = "accounts/zax/models/glm-starter-sl-qedrift-combined-v2"
GAMES3 = "accounts/zax/models/glm-starter-sl-qedrift-games3-v1"
GAME_DESIGNERS = {"lights": GLM_FLASH, "sudoku": GAMES3, "maze": GLM_FLASH, "ladder": COMBINED, "mitosis": GLM_FLASH, "vialfall": GLM_FLASH}
# Variant designer (scripts/variants_eval.py + product loop, 126 + 42 requests):
# games4-v1 was trained on the variants. Single draw: Lights Out 6x6 100% valid
# / 43% on target (base 69/17), maze small 61/19 (base 6/0), maze large 31/11
# (base 0/0). Product loop: maze small 58% model-made in 1.9s (base 25% in
# 31s), maze large 75% in 1.9s (base 0% in 25s), Lights Out 6x6 78% in 1.5s
# (base 72% in 5.6s). It is worse on the default 5x5 Lights Out and default
# maze, so it is used ONLY for these variant configs.
GAMES4 = "accounts/zax/models/glm-starter-sl-qedrift-games4-v1"
VARIANT_DESIGNERS = {("lights", "size", 6): GAMES4, ("maze", "size", "small"): GAMES4, ("maze", "size", "large"): GAMES4}
GAME_DESIGNER = os.environ.get("QD_GAME_DESIGNER")  # None = use GAME_DESIGNERS


def _designer(game: str, config: dict) -> str:
    for k, v in config.items():
        if (game, k, v) in VARIANT_DESIGNERS:
            return VARIANT_DESIGNERS[(game, k, v)]
    return GAME_DESIGNERS[game]
SECONDS_OK = {"easy": 8, "medium": 14, "hard": 22}

QUESTIONS = {
    "frustrated": {"type": "noul", "instructions": "Is the player frustrated right now?"},
    "about_to_quit": {"type": "noul", "instructions": "Is the player likely to quit the game soon?"},
}


def _mod(game: str):
    if game not in GAMES:
        raise KeyError(f"unknown game {game!r}; known: {', '.join(GAMES)}")
    return GAMES[game]


def _log_text(game: str, log: dict) -> str:
    return (f"Puzzle game '{game}', one {log.get('difficulty')} puzzle practising {log.get('skill')}. "
            f"result: {'solved' if log.get('solved') else 'gave up' if log.get('gave_up') else 'unfinished'}. "
            f"time: {log.get('seconds', 0)} seconds. moves: {log.get('moves', 0)} (par {log.get('par', 0)}). "
            f"undos: {log.get('undos', 0)}, restarts: {log.get('restarts', 0)}. "
            f"wrong attempts: {log.get('wrong', 0)}.")


def _mistake_skill(mod, log: dict) -> str | None:
    counts = {}
    for m in (log.get("mistakes") or [])[:8]:
        c = mod.check(str(m))
        if c.valid:
            for s in c.skills:
                counts[s] = counts.get(s, 0) + 1
    return max(counts, key=counts.get) if counts else None


def plan_game(game: str, log: dict | None, ask=rune) -> Plan:
    mod = _mod(game)
    levels = list(mod.LEVELS)
    first_focus = mod.SKILLS_FOR[levels[0]][0]
    if not log:
        return Plan(levels[0], first_focus, "first puzzle: warm-up", {})
    diff = log.get("difficulty") if log.get("difficulty") in levels else levels[0]
    skill = log.get("skill") if log.get("skill") in mod.SKILLS_FOR[diff] else mod.SKILLS_FOR[diff][0]
    reading = {}
    try:
        ans, _, _ = ask(_log_text(game, log), QUESTIONS)
        reading = {"frustrated": round(ans["frustrated"]["noul"], 3), "about_to_quit": round(ans["about_to_quit"]["noul"], 3)}
    except Exception:
        pass
    seconds = float(log.get("seconds") or 0)
    solved = bool(log.get("solved"))
    too_easy = solved and seconds <= SECONDS_OK.get(diff, 12) and not log.get("wrong") and not log.get("undos")
    weak = _mistake_skill(mod, log)
    reading.update(solved=solved, seconds=round(seconds, 1), trouble=weak or "none", too_easy=too_easy)
    i = levels.index(diff)
    if (not solved) or reading.get("frustrated", 0) > 0.8 or reading.get("about_to_quit", 0) > 0.7:
        i, why = max(0, i - 1), "struggling: step down"
        skill = weak or skill
    elif too_easy:
        i, why = min(len(levels) - 1, i + 1), "too easy: step up"
        opts = [s for s in mod.SKILLS_FOR[levels[i]] if s != skill] or list(mod.SKILLS_FOR[levels[i]])
        skill = opts[(int(log.get("moves") or 0) + int(seconds)) % len(opts)]
    else:
        why = "about right: hold"
        skill = weak or skill
    if skill not in mod.SKILLS_FOR[levels[i]]:
        skill = mod.SKILLS_FOR[levels[i]][0]
    if weak:
        why += f", practise {weak}"
    return Plan(levels[i], skill, why, reading)


def normalize_config(game: str, config: dict | None) -> dict:
    """Keep only the options this game supports, with valid values (game variants)."""
    mod = _mod(game)
    spec = getattr(mod, "CONFIG", None) or {}
    if not config:
        return {}
    if not isinstance(config, dict):
        raise ValueError("config must be a JSON object")
    out = {}
    for k, v in config.items():
        if k not in spec:
            raise ValueError(f"{game} has no option {k!r}; known: {', '.join(spec) or 'none'}")
        if v in (None, "", 0):
            continue
        if v not in spec[k]["options"]:
            raise ValueError(f"{k} must be one of {spec[k]['options']}")
        out[k] = v
    return out


def _cfg_call(fn, *args, config=None, **kw):
    """Call a game function with the variant config when the game supports options."""
    if config and "config" in inspect.signature(fn).parameters:
        return fn(*args, config=config, **kw)
    return fn(*args, **kw)


def _draft(mod, model: str, plan: Plan, extra: dict, config: dict | None = None) -> dict:
    prompt = _cfg_call(mod.request_text, plan.difficulty, plan.focus, config=config)
    try:
        txt, _, _ = chat(model, [{"role": "system", "content": mod.SYSTEM},
                                 {"role": "user", "content": prompt}],
                         max_tokens=1500 if model == GLM_FLASH else 80, temperature=1.0, **extra)
    except FireworksError as e:
        return {"status": "api_error", "error": str(e)[:160]}
    c = mod.check(txt)
    if not c.valid:
        return {"status": "invalid", "error": c.error, "text": (mod.extract(txt) if hasattr(mod, "extract") else None)}
    r, _ = _cfg_call(mod.score, txt, plan.difficulty, plan.focus, config=config)
    return {"status": "valid", "reward": r, "difficulty": c.difficulty, "skills": list(c.skills),
            "features": c.features(), "answer_text": mod.answer_text(c)}


def next_puzzle(game: str, log: dict | None = None, n: int = 10, k: int = 1,
                model: str | None = None, rng: random.Random | None = None, ask=rune,
                plan: Plan | None = None, batch: int = 4, config: dict | None = None) -> dict:
    """Read the player, draft up to n puzzles in progressive batches, checker
    proves each, keep the best k for the plan; stop drafting as soon as k
    proven on-target drafts exist; fill any gap from the checker-backed
    generator. Pass `plan` to skip the reading (e.g. a game maker asking for
    one level)."""
    mod = _mod(game)
    config = normalize_config(game, config)
    model = model or GAME_DESIGNER or _designer(game, config)
    extra = {"reasoning_effort": "low"} if model == GLM_FLASH else {}
    plan = plan or plan_game(game, log, ask=ask)
    t = time.perf_counter()
    rng = rng or random.Random()
    seen, picked, drafts = set(), [], []
    key_of = lambda f: json.dumps(f, sort_keys=True, default=str)

    def take(d):
        if d["status"] != "valid" or len(picked) >= k:
            return
        key = key_of(d["features"])
        if key in seen:
            return
        seen.add(key)
        picked.append({"answer_text": d["answer_text"], "features": d["features"], "source": "model",
                       "on_target": d["reward"] >= 0.999})

    done = 0
    while done < n and len(picked) < k:
        m = min(batch, n - done)
        with ThreadPoolExecutor(m) as ex:
            got = list(ex.map(lambda _: _draft(mod, model, plan, extra, config), range(m)))
        drafts += got
        for d in sorted((d for d in got if d["status"] == "valid" and d["reward"] >= 0.999),
                        key=lambda d: -d["reward"]):
            take(d)
        done += m
    tries = 0
    while len(picked) < k and tries < 40:
        tries += 1
        c = _cfg_call(mod.sample_for, rng, plan.difficulty, plan.focus, tries=40, config=config)
        if c is None:
            continue
        key = key_of(c.features())
        if key in seen:
            continue
        seen.add(key)
        picked.append({"answer_text": mod.answer_text(c), "features": c.features(), "source": "generator", "on_target": True})
    for d in sorted((d for d in drafts if d["status"] == "valid"), key=lambda d: -d["reward"]):
        take(d)
    tally = {s: sum(d["status"] == s for d in drafts) for s in {d["status"] for d in drafts}}
    return {"game": game, "plan": asdict(plan), "puzzles": picked, "candidates": len(drafts), "tally": tally,
            "drafts": [{k2: v for k2, v in d.items() if k2 != "answer_text"} | {"text": d.get("answer_text")} for d in drafts],
            "from_model": sum(p["source"] == "model" for p in picked), "on_target": sum(p["on_target"] for p in picked),
            "model": model.split("/")[-1], "config": config, "seconds": round(time.perf_counter() - t, 2)}


def game_info() -> list[dict]:
    """Machine-readable list of games + how to call the engine (for game makers)."""
    out = []
    names = {"lights": "Lights Out", "sudoku": "Mini Sudoku 4×4", "maze": "Ice Slide Maze", "ladder": "Word Ladders (beta)", "mitosis": "Mitosis Grid", "vialfall": "Vialfall"}
    for gid, mod in GAMES.items():
        out.append({"id": gid, "name": names[gid], "levels": list(mod.LEVELS),
                    "skills": {d: list(s) for d, s in mod.SKILLS_FOR.items()},
                    "config": getattr(mod, "CONFIG", None) or {},
                    "request": f"POST /api/next {{\"game\": \"{gid}\", \"log\": {{...}}}} or {{}} for the first puzzle",
                    "check": f"POST /api/check {{\"game\": \"{gid}\", \"level\": <puzzle>}}",
                    "format": mod.SYSTEM.splitlines()[1] if len(mod.SYSTEM.splitlines()) > 1 else mod.SYSTEM.splitlines()[0]})
    out.append({"id": "ice", "name": "Ice Push", "levels": ["easy", "medium", "hard"],
                "skills": {d: ["ice slides", "keeping crates out of corners", "pushing crates in the right order"] for d in ("easy", "medium", "hard")},
                "request": "POST /api/level {\"log\": {...}} or {}", "check": "POST /api/check {\"level\": [rows]}",
                "format": "box-pushing on ice: # wall . floor ~ ice o target P player B crate", "config": {}})
    out.append({"id": "math", "name": "Quick Math", "levels": ["easy", "medium", "hard"],
                "skills": {"easy": ["adding and subtracting", "times tables"], "medium": ["adding and subtracting", "times tables", "order of operations", "negative numbers"], "hard": ["adding and subtracting", "times tables", "order of operations", "negative numbers"]},
                "request": "POST /api/math {\"log\": {...}} or {}", "check": "POST /api/check {\"game\": \"math\", \"level\": \"3 + 4 × 5\"}",
                "format": "whole-number arithmetic expression with + - × ÷ and brackets; division must be exact",
                "config": {"max_number": {"label": "Numbers up to", "options": [20, 100, 1000], "default": 1000}}})
    return out
