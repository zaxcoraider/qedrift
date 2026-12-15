from qedrift.reward import score


def block(rows):
    return "```\n" + "\n".join(rows) + "\n```"


def test_broken_scores_zero():
    assert score("no level here at all", "easy", "ice slides")[0] == 0.0
    assert score(block(["#####", "#PB.#", "#####"]), "easy", "ice slides")[0] == 0.0


def test_unsolvable_scores_low():
    r, info = score(block(["#####", "#B..#", "#.P.#", "#..o#", "#####"]), "easy", "keeping crates out of corners")
    assert r == 0.1 and info["stage"] == "unsolvable"


def test_solvable_easy_on_target_scores_high():
    # 2 pushes, floor only, easy band (2-3), corners focus -> full marks
    r, info = score(block(["#######", "#.....#", "#.PB.o#", "#.....#", "#######"]), "easy", "keeping crates out of corners")
    assert info["pushes"] == 2 and r == 1.0


def test_ice_focus_needs_a_slide():
    floor = block(["#######", "#.....#", "#.PB.o#", "#.....#", "#######"])
    assert score(floor, "easy", "ice slides")[0] < 1.0


def test_wrong_difficulty_loses_points():
    lvl = block(["#######", "#.....#", "#.PB.o#", "#.....#", "#######"])
    assert score(lvl, "hard", "keeping crates out of corners")[0] < score(lvl, "easy", "keeping crates out of corners")[0]
