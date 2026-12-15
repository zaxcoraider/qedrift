import json
from pathlib import Path

import pytest

from qedrift import LevelError, parse, play, render, solve, won
from qedrift.rules import step

SHARED = json.loads((Path(__file__).parents[2] / "shared" / "levels.json").read_text())["levels"]


# ---------- level format ----------

def test_parse_and_render_roundtrip():
    rows = ["######", "#P~bo#", "#.o.B#", "######"]
    lv = parse(rows)
    assert render(lv) == "\n".join(rows)


@pytest.mark.parametrize("rows,msg", [
    (["#####", "#PBo#", "#.Bo#", "#P..#", "#####"], "exactly 1 player"),
    (["#####", "#P.o#", "#####"], "at least 1 box"),
    (["#####", "#PB.#", "#####"], "must match"),
    (["#####", "#PBo.", "#####"], "not enclosed"),
    (["#####", "#PBx#", "#####"], "unknown character"),
])
def test_invalid_levels(rows, msg):
    with pytest.raises(LevelError, match=msg):
        parse(rows)


# ---------- rules ----------

def test_push_on_floor_moves_one_cell():
    lv = parse(["#######", "#PB..o#", "#######"])
    s = step(lv, lv.player, lv.boxes, "r")
    assert s.pushed and s.slid == 0 and s.boxes == (lv.boxes[0] + 1,)


def test_crate_slides_across_ice_until_floor():
    lv = parse(["########", "#PB~~.o#", "########"])
    s = step(lv, lv.player, lv.boxes, "r")
    assert s.boxes == (5 + 8,) and s.slid == 2   # stops on the floor after the ice


def test_crate_slide_stops_at_wall_and_other_crate():
    lv = parse(["#######", "#PB~~~#", "#o..o.#", "#..B..#", "#######"])
    s = step(lv, lv.player, lv.boxes, "r")
    assert 5 + 7 in s.boxes                       # stopped by the wall, still on ice
    lv2 = parse(["########", "#PB~~B.#", "#.o..o.#", "########"])
    s2 = step(lv2, lv2.player, lv2.boxes, "r")
    assert 4 + 8 in s2.boxes                      # stopped by the second crate


def test_player_does_not_slide():
    lv = parse(["#######", "#P~~Bo#", "#######"])
    s = step(lv, lv.player, lv.boxes, "r")
    assert s.player == lv.player + 1 and not s.pushed


def test_blocked_moves():
    lv = parse(["#####", "#PBB#", "#oo.#", "#####"])
    assert step(lv, lv.player, lv.boxes, "r") is None   # two crates in a row
    assert step(lv, lv.player, lv.boxes, "u") is None   # wall


# ---------- solver ----------

@pytest.mark.parametrize("lv", SHARED, ids=[l["name"] for l in SHARED])
def test_shared_levels_are_solvable_and_replay(lv):
    level = parse(lv["rows"])
    res = solve(level)
    assert res.solved, lv["name"]
    _, boxes = play(level, res.moves)             # the proof replays under the real rules
    assert won(level, boxes)


def test_unsolvable_crate_in_corner():
    res = solve(parse(["#####", "#B..#", "#.P.#", "#..o#", "#####"]))
    assert res.status == "unsolvable"


def test_unsolvable_because_ice_slides_crate_into_corner():
    # Against the top wall the crate can only go sideways: right slides it across
    # the ice into the top-right corner, left jams it into the top-left corner.
    lv = parse(["#######", "#PB~~~#", "#.....#", "#o....#", "#######"])
    assert solve(lv).status == "unsolvable"


def test_solver_reports_limit():
    lv = parse(SHARED[-1]["rows"])
    assert solve(lv, limit=5).status == "limit"


def test_ice_slides_counted():
    res = solve(parse(["########", "#......#", "#.PB~~o#", "#......#", "########"]))
    assert res.solved and res.pushes == 1 and res.slides == 1


def test_check_endpoint_logic():
    from qedrift.server import handle_check
    ok = handle_check({"level": SHARED[0]["rows"]})
    assert ok["valid"] and ok["status"] == "solved" and ok["proof"]["pushes"] == 2
    bad = handle_check({"level": ["#####", "#PB.#", "#####"]})
    assert not bad["valid"] and "must match" in bad["error"]
    stuck = handle_check({"level": "#####\n#B..#\n#.P.#\n#..o#\n#####"})
    assert stuck["status"] == "unsolvable"


def test_rate_limit_and_daily_cap(monkeypatch):
    from qedrift import server
    monkeypatch.setattr(server, "PER_IP_PER_MIN", 3)
    server._hits.clear()
    assert [server.allow("1.2.3.4") for _ in range(4)] == [True, True, True, False]
    assert server.allow("5.6.7.8")
    monkeypatch.setattr(server, "DAILY_MODEL_LEVELS", 2)
    server._day.update(date="", count=0)
    assert [server.model_budget_left() for _ in range(3)] == [True, True, False]
