import random

from qedrift import mitosis as MI


def _rows(mask, n):
    return ["".join("1" if (mask >> (r * n + c)) & 1 else "0" for c in range(n)) for r in range(n)]


def _puzzle(n, S, T, steps, edits):
    return "```\n" + "\n".join([f"steps {steps}", f"edits {edits}", "start", *_rows(S, n), "target", *_rows(T, n)]) + "\n```"


def test_mitosis_known_solution():
    # 5x5: a blinker that is disturbed by one extra cell at (1,1); flipping that
    # cell (an interior cell) restores the blinker, which becomes a vertical blinker.
    S = 0
    for r, c in [(2, 1), (2, 2), (2, 3), (1, 1)]:
        S |= 1 << (r * 5 + c)
    T = MI._sim(S ^ (1 << (1 * 5 + 1)), 5, 1)
    assert T != S and MI._sim(S, 5, 1) != T          # needs the flip
    c = MI.check(_puzzle(5, S, T, 1, 1))
    assert c.valid and c.min_edits == 1 and c.solution == ((1, 1),) and c.steps == 1
    assert c.difficulty == "easy" and "centre" in c.skills and not c.trivial
    assert MI.answer_text(c) == _puzzle(5, S, T, 1, 1)
    assert MI.check(MI.answer_text(c)).valid
    # two flips needed -> medium
    S3 = 0
    for r, c2 in [(2, 1), (2, 2), (2, 3), (1, 1), (3, 2)]:
        S3 |= 1 << (r * 5 + c2)
    T3 = MI._sim(S3 ^ (1 << (1 * 5 + 1)) ^ (1 << (3 * 5 + 2)), 5, 1)
    c3 = MI.check(_puzzle(5, S3, T3, 1, 2))
    assert c3.valid and c3.min_edits == 2 and c3.difficulty == "medium"
    assert set(c3.solution) == {(1, 1), (3, 2)}


def test_mitosis_rejects_bad_puzzles():
    S = 1
    assert not MI.check("```\nsteps 1\nedits 1\nstart\n0000\ntarget\n0000\n```").valid   # same board
    assert not MI.check(_puzzle(4, S, 1 << 5, 1, 1)).valid                              # unreachable
    assert not MI.check("```\nsteps 5\nedits 1\nstart\n00000\n00000\n00000\n00000\n00000\ntarget\n00000\n00000\n00000\n00000\n00001\n```").valid
    assert not MI.check("```\nsteps 1\nedits 3\nstart\n0000\n0000\n0000\n0000\ntarget\n0000\n0000\n0000\n0000\n```").valid
    assert not MI.check("hello").valid
    assert not MI.check("```\nsteps 1\nedits 1\nstart\n0000\ntarget\n00000\n```").valid  # size mismatch
    assert MI.score("nope", "easy", "growth")[0] == 0.0


def test_mitosis_generator_all_levels():
    rng = random.Random(2)
    for d in MI.LEVELS:
        for f in MI.SKILLS_FOR[d]:
            c = MI.sample_for(rng, d, f, tries=3000)
            assert c and c.difficulty == d and f in c.skills, (d, f)
            assert c.valid and c.min_edits <= c.edits
            assert MI.check(MI.answer_text(c)).valid
            assert MI.score(MI.answer_text(c), d, f)[0] == 1.0
            other = [s for s in MI.SKILLS_FOR[d] if s != f][0]
            if other not in c.skills:
                assert MI.score(MI.answer_text(c), d, other)[0] == 0.8


def test_mitosis_config_size():
    rng = random.Random(3)
    c = MI.sample_for(rng, "easy", "growth", tries=3000, config={"size": 6})
    assert c and c.n == 6
    assert MI.score(MI.answer_text(c), "easy", "growth", config={"size": 4})[0] == 0.0
    assert MI.request_text("easy", "growth", config={"size": 6}).endswith("6x6 board. Skill to practise: growth.")
