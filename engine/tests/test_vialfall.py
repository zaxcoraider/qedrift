import random

from qedrift import vialfall as VF


def _apply(state, mv):
    i, j = mv
    src, dst = list(state[i]), list(state[j])
    top = src[-1]
    run = 1
    while run < len(src) and src[-1 - run] == top:
        run += 1
    k = min(run, VF.CAP - len(dst))
    new = list(state)
    new[i] = tuple(src[:-k])
    new[j] = tuple(dst + [top] * k)
    return tuple(new)


def test_vialfall_checker_and_solution():
    rng = random.Random(1)
    c = VF.sample_for(rng, "easy", "stacking")
    assert c and c.valid and c.min_moves > 0 and len(c.solution) == c.min_moves
    assert VF.check(VF.answer_text(c)).valid
    s = c.tubes
    for mv in c.solution:
        s = _apply(s, mv)
    assert VF._solved(s)                                   # the solution really solves it
    assert VF.score(VF.answer_text(c), "easy", "stacking")[0] == 1.0


def test_vialfall_rejects_bad_puzzles():
    assert not VF.check("hello").valid
    assert not VF.check("```\ntubes\n1 1 1 1\n2 2 2 2\n0 0 0 0\n0 0 0 0\n```").valid   # already solved
    assert not VF.check("```\ntubes\n1 2 1 2\n1 2 1 1\n0 0 0 0\n0 0 0 0\n```").valid   # counts wrong (5 and 3)
    assert not VF.check("```\ntubes\n1 0 1 1\n2 2 2 2\n0 0 0 0\n0 0 0 0\n```").valid   # zero not at top
    assert not VF.check("```\ntubes\n1 2 1\n2 1 2\n0 0 0\n0 0 0\n```").valid           # 3 per tube
    assert not VF.check("```\ntubes\n6 6 6 6\n1 1 1 1\n0 0 0 0\n0 0 0 0\n```").valid   # colour > 5
    assert VF.score("nope", "easy", "stacking")[0] == 0.0


def test_vialfall_generator_all_levels():
    rng = random.Random(2)
    for d in VF.LEVELS:
        for f in VF.SKILLS_FOR[d]:
            c = VF.sample_for(rng, d, f, tries=3000)
            assert c and c.difficulty == d and f in c.skills, (d, f)
            assert c.valid and c.min_moves >= 1 and len(c.solution) == c.min_moves
            assert VF.score(VF.answer_text(c), d, f)[0] == 1.0
            assert c.colors == VF.COLORS_FOR[d]
            assert VF.check(VF.answer_text(c)).valid
