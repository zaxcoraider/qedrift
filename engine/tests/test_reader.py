from qedrift.reader import PlayLog, plan_next


def fake(frus, quit_, trouble):
    return lambda state, qs: ({"frustrated": {"noul": frus}, "about_to_quit": {"noul": quit_},
                               "main_trouble": {"choice": trouble}}, {}, 0.0)


def test_struggling_player_steps_down_and_practises_ice():
    log = PlayLog("medium", 18, 61, 142, undos=14, restarts=3, undos_after_slide=6)
    p = plan_next(log, ask=fake(0.99, 0.95, "ice"))
    assert p.difficulty == "easy" and p.focus == "ice slides"


def test_fast_clean_player_steps_up():
    log = PlayLog("easy", 12, 12, 14)
    p = plan_next(log, ask=fake(0.0, 0.0, "none"))
    assert p.difficulty == "medium" and p.reading["too_easy"]


def test_ok_player_holds():
    log = PlayLog("medium", 18, 30, 70, undos=3)
    assert plan_next(log, ask=fake(0.2, 0.1, "corners")).difficulty == "medium"


def test_log_text_mentions_key_facts():
    t = PlayLog("hard", 40, 90, 200, undos=5, dead_corners=2).to_text()
    assert "hard" in t and "undos: 5" in t and "dead corner: 2" in t


def test_no_ice_evidence_means_ice_is_not_offered():
    seen = {}
    def ask(state, qs):
        seen.update(qs)
        return {"frustrated": {"noul": 0.9}, "about_to_quit": {"noul": 0.9}, "main_trouble": {"choice": "order"}}, {}, 0
    plan_next(PlayLog("medium", 11, 4, 30, undos=2, restarts=1, solved=False, gave_up=True), ask=ask)
    assert "ice" not in seen["main_trouble"]["criteria"]
    assert "order" in seen["main_trouble"]["criteria"]


def test_clean_run_asks_no_trouble_question():
    seen = {}
    def ask(state, qs):
        seen.update(qs)
        return {"frustrated": {"noul": 0.0}, "about_to_quit": {"noul": 0.0}}, {}, 0
    p = plan_next(PlayLog("easy", 9, 9, 10), ask=ask)
    assert "main_trouble" not in seen and p.reading["trouble"] == "none"
