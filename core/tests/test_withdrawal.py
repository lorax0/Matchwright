from itertools import combinations

from matchwright.pipeline import run

TEAMS = ["A", "B", "C", "D", "E", "F", "G", "H"]


def previous_schedule() -> list[dict]:
    out = run({"teams": TEAMS, "legs": 1, "objectives": ["breaks"]}, time_limit=5)
    return [{k: m[k] for k in ("round", "home", "away")} for m in out["matches"]]


PREVIOUS = previous_schedule()


def data(**extra) -> dict:
    return {
        "teams": TEAMS,
        "legs": 1,
        "mode": "in_season",
        "played_rounds": 3,
        "max_streak": 3,
        "previous_schedule": PREVIOUS,
        "withdrawn": "H",
    } | extra


def test_withdrawal_keeps_played_and_drops_future_games_of_the_club():
    d = data()
    out = run(d, time_limit=10)
    assert out["status"] == "FEASIBLE"
    ms = out["matches"]
    played = [g for g in d["previous_schedule"] if g["round"] <= 3]
    assert all(g in ms for g in played)
    assert not any("H" in (m["home"], m["away"]) for m in ms if m["round"] > 3)
    pairs = {frozenset((m["home"], m["away"])) for m in ms}
    assert len(pairs) == len(ms) == 28 - 4
    assert {frozenset(p) for p in combinations("ABCDEFG", 2)} <= pairs
    assert out["penalties"]["changes"] == 0
    for r in range(1, 8):
        teams = [t for m in ms if m["round"] == r for t in (m["home"], m["away"])]
        assert len(teams) == len(set(teams))


def test_withdrawal_with_new_pick_changes_few_games():
    d = data()
    future = next(g for g in d["previous_schedule"] if g["round"] == 6 and "H" not in (g["home"], g["away"]))
    d["new_tv_picks"] = [{"id": "TV9", "round": 4, "teams": [future["home"], future["away"]], "home": future["away"]}]
    out = run(d, time_limit=10)
    assert out["status"] == "FEASIBLE" and out["_meta"]["optimal"]
    m = next(m for m in out["matches"] if {m["home"], m["away"]} == {future["home"], future["away"]})
    assert (m["round"], m["home"]) == (4, future["away"])
    assert 1 <= out["penalties"]["changes"] <= 6


def test_pick_with_withdrawn_club_is_invalid():
    d = data(new_tv_picks=[{"id": "TV9", "round": 5, "teams": ["H", "A"]}])
    out = run(d, time_limit=5)
    assert out["status"] == "INVALID_INPUT" and "TV9" in out["reason"]


def test_unknown_withdrawn_club_is_invalid():
    assert run(data(withdrawn="Z"), time_limit=5)["status"] == "INVALID_INPUT"
