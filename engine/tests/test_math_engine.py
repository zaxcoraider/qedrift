import random

from qedrift.math_engine import MathLog, make_round, plan_math
from qedrift.mathq import check


def calm(*_):
    return {"frustrated": {"noul": 0.05}, "about_to_quit": {"noul": 0.02}}, {}, 0.0


def upset(*_):
    return {"frustrated": {"noul": 0.95}, "about_to_quit": {"noul": 0.8}}, {}, 0.0


def test_first_round_is_a_warm_up():
    p = plan_math(None)
    assert (p.difficulty, p.focus) == ("easy", "adding and subtracting")


def test_perfect_fast_round_steps_up():
    log = MathLog("easy", "adding and subtracting", 5, 5, 0, 0, 3.0, 4.0)
    p = plan_math(log, ask=calm)
    assert p.difficulty == "medium" and p.reading["too_easy"]


def test_struggling_steps_down_and_targets_the_mistake():
    log = MathLog("medium", "order of operations", 5, 2, 3, 0, 14.0, 22.0,
                  ["3 + 4 × 5: answered 35, correct 23", "6 + 2 × 3: answered 24, correct 12"])
    p = plan_math(log, ask=upset)
    assert p.difficulty == "easy"
    assert p.focus in ("adding and subtracting", "times tables")   # only skills that exist at easy


def test_hold_when_about_right():
    log = MathLog("medium", "times tables", 5, 4, 1, 0, 8.0, 12.0, ["12 × 13: answered 146, correct 156"])
    p = plan_math(log, ask=calm)
    assert p.difficulty == "medium" and p.focus == "times tables"


def test_round_without_model_is_all_on_target_and_checked():
    p = plan_math(MathLog("easy", "adding and subtracting", 5, 5, 0, 0, 3.0, 4.0), ask=calm)
    r = make_round(p, n=0, k=5, rng=random.Random(0))
    assert len(r["questions"]) == 5 and r["on_target"] == 5 and r["from_model"] == 0
    for q in r["questions"]:
        c = check(q["text"])
        assert c.valid and c.answer == q["answer"] and c.difficulty == p.difficulty
