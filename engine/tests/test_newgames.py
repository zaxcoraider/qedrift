import random

from qedrift import lightsout as LO, minisudoku as SD, slidemaze as SM, wordladder as WL


def test_lightsout_solves_and_measures():
    # one tap on (0,0) of a 4x4: lights at (0,0),(0,1),(1,0) on
    rows = ["1100", "1000", "0000", "0000"]
    c = LO.check(rows)
    assert c.valid and c.min_taps == 1 and c.taps == ((0, 0),) and c.difficulty == "easy" and "corners" in c.skills
    assert LO.apply_taps(rows, c.taps) == ["0000"] * 4
    assert not LO.check(["0000"] * 4).valid                 # already solved
    assert not LO.check(["110", "000"]).valid                 # not a square 3x3..6x6
    assert LO.check(["110", "100", "000"]).valid              # 3x3 works for created variants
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


def test_next_puzzle_never_empty_and_progressive(monkeypatch):
    from qedrift import games_engine as GE
    from qedrift.reader import Plan
    # all model drafts fail -> the checker's generator still returns a proven puzzle
    monkeypatch.setattr(GE, "_draft", lambda *a, **k: {"status": "api_error", "error": "HTTP 429"})
    for g in GE.GAMES:
        mod = GE.GAMES[g]
        d, f = mod.LEVELS[0], mod.SKILLS_FOR[mod.LEVELS[0]][0]
        out = GE.next_puzzle(g, n=4, plan=Plan(d, f, "test", {}), rng=random.Random(1))
        assert out["puzzles"] and out["puzzles"][0]["source"] == "generator" and out["on_target"] == 1
    # an on-target draft in the first batch stops drafting early (4 drafts, not 10)
    calls = []

    def fake_draft(mod, model, plan, extra, config=None):
        calls.append(1)
        c = None
        for k in range(20):
            c = mod.sample_for(random.Random(len(calls) * 100 + k), plan.difficulty, plan.focus, tries=100)
            if c:
                break
        return {"status": "valid", "reward": 1.0, "difficulty": c.difficulty, "skills": list(c.skills),
                "features": c.features(), "answer_text": mod.answer_text(c)}

    monkeypatch.setattr(GE, "_draft", fake_draft)
    mod = GE.GAMES["lights"]
    out = GE.next_puzzle("lights", n=10, batch=4, plan=Plan("easy", "corners", "test", {}), rng=random.Random(2))
    assert out["puzzles"][0]["source"] == "model" and out["candidates"] == 4 and len(calls) == 4


def test_config_variants():
    from qedrift import games_engine as GE, math_engine as ME, mathq
    from qedrift.reader import Plan
    assert GE.normalize_config("lights", {"size": 6}) == {"size": 6}
    assert GE.normalize_config("lights", None) == {}
    assert GE.normalize_config("sudoku", {}) == {}
    for g, bad in (("lights", {"size": 9}), ("lights", {"foo": 1}), ("maze", {"size": "huge"})):
        try:
            GE.normalize_config(g, bad)
            assert False, (g, bad)
        except ValueError:
            pass
    out = GE.next_puzzle("lights", n=0, plan=Plan("medium", "corners", "t", {}), config={"size": 6}, rng=random.Random(1))
    assert out["puzzles"][0]["features"]["n"] == 6 and out["config"] == {"size": 6}
    out = GE.next_puzzle("maze", n=0, plan=Plan("easy", "long slides", "t", {}), config={"size": "large"}, rng=random.Random(1))
    rows = out["puzzles"][0]["answer_text"].strip("`\n").splitlines()
    assert max(len(r) for r in rows) >= 10 and len(rows) >= 10
    out = ME.make_round(Plan("medium", "times tables", "t", {}), n=0, k=5, config={"max_number": 20}, rng=random.Random(2))
    assert out["questions"] and all(mathq.check(q["text"]).max_number <= 20 for q in out["questions"])
    assert GE.game_info()[0]["config"]  # games advertise their options


def test_variant_designer_routing():
    from qedrift import games_engine as GE
    assert GE._designer("lights", {"size": 6}) == GE.GAMES4
    assert GE._designer("maze", {"size": "small"}) == GE.GAMES4
    assert GE._designer("maze", {"size": "large"}) == GE.GAMES4
    assert GE._designer("lights", {}) == GE.GAME_DESIGNERS["lights"]
    assert GE._designer("lights", {"size": 5}) == GE.GAME_DESIGNERS["lights"]
    assert GE._designer("maze", {"size": "medium"}) == GE.GAME_DESIGNERS["maze"]
    assert GE._designer("sudoku", {}) == GE.GAME_DESIGNERS["sudoku"]
