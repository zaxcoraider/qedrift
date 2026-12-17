import random

from qedrift import lightsout as LO, minisudoku as SD, slidemaze as SM, wordladder as WL


def test_lightsout_solves_and_measures():
    # one tap on (0,0) of a 4x4: lights at (0,0),(0,1),(1,0) on
    rows = ["1100", "1000", "0000", "0000"]
    c = LO.check(rows)
    assert c.valid and c.min_taps == 1 and c.taps == ((0, 0),) and c.difficulty == "easy" and "corners" in c.skills
    assert LO.apply_taps(rows, c.taps) == ["0000"] * 4
    assert not LO.check(["0000"] * 4).valid                 # already solved
    assert not LO.check(["110", "000", "000"]).valid         # not 4x4/5x5
    assert LO.score("```\n1100\n1000\n0000\n0000\n```", "easy", "corners")[0] == 0.9   # 1 tap = trivial
    two = LO.apply_taps(["0000"] * 4, [(0, 0), (3, 3)])
    c2 = LO.check(two)
    assert c2.valid and c2.min_taps == 2 and LO.score("```\n" + "\n".join(two) + "\n```", "easy", "corners")[0] == 1.0


def test_lightsout_generator_all_levels():
    rng = random.Random(0)
    for d in LO.LEVELS:
        for f in LO.FOCI:
            c = LO.sample_for(rng, d, f)
            assert c and c.difficulty == d and f in c.skills, (d, f)


def test_sudoku_unique_solution_and_difficulty():
    rng = random.Random(1)
    for d in SD.LEVELS:
        for f in SD.SKILLS_FOR[d]:
            c = SD.sample_for(rng, d, f)
            assert c and c.difficulty == d and f in c.skills, (d, f)
            assert len(c.solution) == 4 and SD.check(c.rows).valid          # the puzzle really has one solution
            assert SD.check(c.solution).valid                                 # the proof grid is a valid Sudoku
            assert SD.score("```\n" + "\n".join(c.rows) + "\n```", d, f)[0] == 1.0
    assert not SD.check(["...."] * 4).valid                 # many solutions
    assert not SD.check(["11..", "....", "....", "...."]).valid
    full = SD.check(["1234", "3412", "2143", "4321"])
    assert full.valid and full.trivial
    # a grid with one changed cell is not a valid Sudoku
    assert not SD.check(["1234", "3412", "2143", "4322"]).valid


def test_slidemaze_rules():
    maze = ["######", "#P...#", "#....#", "#...o#", "######"]
    c = SM.check(maze)
    assert c.valid and c.moves and c.slides == len(c.moves)
    assert not SM.check(["#####", "#P.o#", "#####"]).valid   # too small
    assert not SM.check(["######", "#P..#", "#...o#", "######"]).valid  # not enclosed
    rng = random.Random(2)
    for d in SM.LEVELS:
        for f in SM.FOCI:
            c = SM.sample_for(rng, d, f)
            assert c and c.difficulty == d and f in c.skills, (d, f)


def test_wordladder():
    c = WL.check("```\ncold -> warm\n```")
    assert c.valid and c.steps == len(c.ladder) - 1
    for a, b in zip(c.ladder, c.ladder[1:]):
        assert sum(x != y for x, y in zip(a, b)) == 1 and a in WL.dictionary() and b in WL.dictionary()
    assert not WL.check("zzzz -> warm").valid
    assert not WL.check("cold -> cold").valid
    # proof prefers everyday words: five -> dive -> dine -> done (not ... -> dove -> ...)
    c = WL.check("five -> done")
    assert c.valid and c.ladder == ("five", "dive", "dine", "done")
    assert WL.score("```\nfive -> done\n```", "easy", "vowel steps")[0] == 1.0
    rng = random.Random(3)
    for d in WL.LEVELS:
        for f in WL.FOCI:
            c = WL.sample_for(rng, d, f)
            assert c and c.difficulty == d and f in c.skills and set(c.ladder) <= set(WL.COMMON), (d, f)
