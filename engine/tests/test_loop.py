"""Tests for the full make_level path (progressive batches, pick, fallback) with
fake model output — no network, no cost."""
import random

import qedrift.engine as E
from qedrift.generate import sample_for
from qedrift.reader import Plan, PlayLog, plan_next, too_easy


def fake_rows(plan, rng, on_target=True, n=1):
    """Real solver-proven levels that fit (or don't fit) the plan."""
    out = []
    for _ in range(n):
        s = sample_for(rng, plan.difficulty, plan.focus if on_target else None, tries=200)
        out.append(s[0])
    return out


def make_fake(levels_per_call, calls):
    def fake_one(model, plan, extra):
        calls.append(extra.get("temperature"))
        rows = levels_per_call(plan, len(calls))
        if rows is None:
            return E.Candidate(None, "unsolvable")
        return E.Candidate(rows, "solvable", 5, "rrrrr")
    return fake_one


def test_stops_after_first_batch_when_it_hits(monkeypatch):
    rng = random.Random(1)
    calls = []
    plan = Plan("easy", "keeping crates out of corners", "t", {})
    monkeypatch.setattr(E, "_one", make_fake(lambda p, i: fake_rows(p, random.Random(1))[0], calls))
    out = E.make_level(plan, n=8, batch=4)
    assert len(calls) == 4 and out["batches"] == 1
    assert out["source"] == "trained-model" and out["on_target"] is True and out["reward"] >= 0.999
    assert calls[0] == 0.7                           # cooler first batch


def test_asks_second_batch_when_first_misses(monkeypatch):
    calls = []
    plan = Plan("medium", "ice slides", "t", {})
    # first batch: proven but off-target (wrong skill); second batch: on target
    def levels(p, i):
        return fake_rows(p, random.Random(i), on_target=(i > 4))[0]
    monkeypatch.setattr(E, "_one", make_fake(levels, calls))
    out = E.make_level(plan, n=8, batch=4)
    assert len(calls) == 8 and out["batches"] == 2 and out["on_target"] is True
    assert calls[-1] == 1.0                          # warmer later batch


def test_falls_back_to_proven_pool_when_model_gives_nothing(monkeypatch):
    calls = []
    monkeypatch.setattr(E, "_one", make_fake(lambda p, i: None, calls))
    plan = Plan("hard", "ice slides", "t", {})
    out = E.make_level(plan, n=8, batch=4)
    assert len(calls) == 8                           # tried two full batches first
    assert out["source"] == "solver-generator" and out["on_target"] is True
    assert out["proof"]["moves"]                     # proof ships with the fallback too


def test_no_model_calls_for_first_level():
    plan = Plan("easy", "keeping crates out of corners", "first level", {})
    out = E.make_level(plan, n=0)
    assert out["source"] == "solver-generator" and out["candidates"] == 0 and out["level"]


def test_pool_covers_every_difficulty_and_skill():
    from qedrift.engine import pool_levels
    for d in ("easy", "medium", "hard"):
        for f in ("ice slides", "keeping crates out of corners", "pushing crates in the right order"):
            picks = pool_levels(d, f)
            assert len(picks) >= 3, (d, f)
            assert all(p["reward"] >= 0.999 for p in picks)


# ---------- reader edge cases ----------

def calm(*_):
    return {"frustrated": {"noul": 0.1}, "about_to_quit": {"noul": 0.05},
            "main_trouble": {"choice": "none"}}, {}, 0.0


def test_too_easy_boundaries():
    base = dict(difficulty="easy", par_moves=10, moves=12, seconds=20, undos=0, restarts=0, solved=True)
    assert too_easy(PlayLog(**base))
    assert not too_easy(PlayLog(**{**base, "undos": 1}))
    assert not too_easy(PlayLog(**{**base, "moves": 14}))        # more than 1.3x par
    assert not too_easy(PlayLog(**{**base, "seconds": 29}))      # slower than 8 + 2*par
    assert not too_easy(PlayLog(**{**base, "solved": False}))    # unsolved is never "too easy"


def test_plan_never_goes_below_easy_or_above_hard():
    hard_stuck = PlayLog("hard", 20, 60, 200, undos=12, restarts=4, solved=False, gave_up=True)
    p = plan_next(hard_stuck, ask=calm)
    assert p.difficulty == "medium"
    easy_stuck = PlayLog("easy", 4, 20, 90, undos=9, solved=False, gave_up=True)
    assert plan_next(easy_stuck, ask=calm).difficulty == "easy"
    easy_fast = PlayLog("easy", 4, 5, 10, solved=True)
    p2 = plan_next(easy_fast, ask=calm)
    assert p2.difficulty == "medium"
    assert p2.focus in ("ice slides", "keeping crates out of corners", "pushing crates in the right order")
