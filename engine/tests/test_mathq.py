import random

from qedrift.mathq import SKILLS_FOR, check, extract, pretty, sample_for, score


def test_exact_answers():
    assert check("7 × 8").answer == 56
    assert check("(14 - 6) * 7").answer == 56
    assert check("3 + 4 × 5").answer == 23
    assert check("56 ÷ 8").answer == 7
    assert check("-5 + 12").answer == 7
    assert check("12 - 20").answer == -8


def test_rejects_bad_questions():
    assert not check("7 / 2").valid            # not exact
    assert not check("5 / 0").valid
    assert not check("12").valid               # no operation
    assert not check("2 + ").valid
    assert not check("(2 + 3").valid
    assert not check("import os").valid       # no eval, only digits and operators
    assert not check("1000 + 1").valid         # number too big


def test_difficulty_and_skills():
    assert check("7 + 8").difficulty == "easy"
    assert check("7 × 8").difficulty == "easy"
    assert check("12 × 13").difficulty == "medium"
    assert check("3 + 4 × 5").difficulty == "medium"
    assert check("(8 + 4) × (9 - 3)").difficulty == "hard"
    assert "order of operations" in check("3 + 4 × 5").skills
    assert "negative numbers" in check("12 - 20").skills
    assert "times tables" in check("56 ÷ 8").skills
    assert check("9 × 1").trivial


def test_score_and_extract():
    assert extract("```\n7 × 8 = ?\n```") == "7 × 8"
    assert score("```\n7 × 8\n```", "easy", "times tables")[0] == 1.0
    assert score("```\n7 / 2\n```", "easy", "times tables")[0] == 0.0
    assert score("3 + 4", "easy", "adding and subtracting")[0] == 1.0          # bare expression is fine
    assert score("here is one: 3 + 4", "easy", "adding and subtracting")[0] == 0.0  # prose is rejected
    assert pretty("12*3-4") == "12 × 3 − 4"


def test_generator_hits_every_combo():
    rng = random.Random(0)
    for diff, skills in SKILLS_FOR.items():
        for skill in skills:
            c = sample_for(rng, diff, skill)
            assert c is not None, (diff, skill)
            assert c.difficulty == diff and skill in c.skills
