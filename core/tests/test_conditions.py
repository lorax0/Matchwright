from __future__ import annotations

from collections import Counter

import pytest

from matchwright.instance import parse_instance
from matchwright.pipeline import run
from matchwright.result import FEASIBLE, INFEASIBLE_PROVEN
from matchwright.scheduling.conflict import find_conflict
from matchwright.scheduling.model import solve_instance

TEAMS = ["Legia", "Polonia", "Wisla", "Lech", "Rakow", "Jagiellonia", "Pogon", "Gornik"]


def venue(matches):
    return {(m.home, m.round): 1 for m in matches} | {(m.away, m.round): 0 for m in matches}


def test_two_legs_mirror():
    inst = parse_instance(
        {
            "teams": TEAMS,
            "legs": 2,
            "tv_picks": [{"id": "TV1", "round": 10, "teams": ["Legia", "Wisla"], "home": "Legia"}],
            "security_pairs": [{"id": "B1", "teams": ["Legia", "Polonia"]}],
        }
    )
    res = solve_instance(inst, time_limit=5)
    assert res.status == FEASIBLE
    assert len(res.matches) == 56
    by_round = {}
    for m in res.matches:
        by_round.setdefault(m.round, set()).add((m.home, m.away))
    for r in range(1, 8):
        assert by_round[r + 7] == {(a, h) for h, a in by_round[r]}
    assert ("Wisla", "Legia") in by_round[3] or ("Legia", "Wisla") in by_round[10]
    v = venue(res.matches)
    assert all(v["Legia", r] + v["Polonia", r] == 1 for r in range(1, 15))


def test_extra_hard_conditions():
    inst = parse_instance(
        {
            "teams": TEAMS,
            "legs": 1,
            "max_streak": 2,
            "home_forbidden": [{"id": "Z1", "team": "Lech", "rounds": [4, 5]}],
            "home_required": [{"id": "N1", "team": "Legia", "rounds": [1]}],
            "forbidden_match": [{"id": "M1", "teams": ["Legia", "Polonia"], "rounds": [1, 2, 3]}],
            "separated_matches": [{"id": "R1", "matches": [["Legia", "Lech"], ["Polonia", "Wisla"]], "min_gap": 3}],
            "security_groups": [{"id": "G1", "teams": ["Rakow", "Pogon", "Gornik"], "max_home": 1}],
        }
    )
    res = solve_instance(inst, time_limit=5)
    assert res.status == FEASIBLE
    v = venue(res.matches)
    assert v["Lech", 4] == 0 and v["Lech", 5] == 0
    assert v["Legia", 1] == 1
    meet = {frozenset((m.home, m.away)): m.round for m in res.matches}
    assert meet[frozenset(("Legia", "Polonia"))] > 3
    assert abs(meet[frozenset(("Legia", "Lech"))] - meet[frozenset(("Polonia", "Wisla"))]) >= 3
    assert all(v["Rakow", r] + v["Pogon", r] + v["Gornik", r] <= 1 for r in range(1, 8))
    for t in TEAMS:
        seq = [v[t, r] for r in range(1, 8)]
        assert all(not (seq[r] == seq[r + 1] == seq[r + 2]) for r in range(5))


def test_quality_objective_reaches_lower_bound():
    inst = parse_instance({"teams": TEAMS, "legs": 1, "objectives": ["breaks", "edge_breaks"]})
    res = solve_instance(inst, time_limit=5)
    assert res.status == FEASIBLE
    assert res.breaks == len(TEAMS) - 2


def test_conflict_is_irreducible():
    data = {
        "teams": TEAMS,
        "legs": 1,
        "tv_picks": [
            {"id": "TV1", "round": 1, "teams": ["Legia", "Wisla"]},
            {"id": "TV2", "round": 1, "teams": ["Lech", "Rakow"]},
            {"id": "TV3", "round": 1, "teams": ["Jagiellonia", "Pogon"]},
            {"id": "TV4", "round": 5, "teams": ["Polonia", "Gornik"]},
            {"id": "TV5", "round": 4, "teams": ["Legia", "Lech"]},
        ],
        "security_pairs": [{"id": "B1", "teams": ["Wisla", "Rakow"]}],
    }
    inst = parse_instance(data)
    assert solve_instance(inst, time_limit=5).status == INFEASIBLE_PROVEN
    conflict = find_conflict(inst, time_limit=5)
    assert sorted(conflict) == ["TV1", "TV2", "TV3", "TV4"]
    assert Counter(conflict).most_common(1)[0][1] == 1


ODD = ["Legia", "Lech", "Wisla", "Polonia", "Rakow", "Jagiellonia", "Pogon"]


def test_odd_teams_need_allow_byes():
    out = run({"teams": ODD, "legs": 1}, time_limit=5)
    assert out["status"] == "INVALID_INPUT" and "allow_byes" in out["reason"]


@pytest.mark.parametrize("legs", [1, 2])
def test_odd_teams_with_byes(legs):
    data = {
        "teams": ODD,
        "legs": legs,
        "allow_byes": True,
        "objectives": ["breaks"],
        "tv_picks": [{"id": "TV1", "round": 2, "teams": ["Legia", "Lech"], "home": "Lech"}],
        "security_pairs": [{"id": "B1", "teams": ["Legia", "Polonia"]}],
    }
    out = run(data, time_limit=8)
    assert out["status"] == "FEASIBLE"
    ms, n, L = out["matches"], len(ODD), len(ODD)
    assert {m["round"] for m in ms} == set(range(1, legs * L + 1))
    for r in range(1, legs * L + 1):
        playing = [t for m in ms if m["round"] == r for t in (m["home"], m["away"])]
        assert len(playing) == n - 1 == len(set(playing))
    pairs = Counter(frozenset((m["home"], m["away"])) for m in ms)
    assert set(pairs.values()) == {legs} and len(pairs) == n * (n - 1) // 2
    if legs == 2:
        first = {(m["round"], m["home"], m["away"]) for m in ms if m["round"] <= L}
        assert {(r + L, a, h) for r, h, a in first} == {
            (m["round"], m["home"], m["away"]) for m in ms if m["round"] > L
        }
    venue = {(t, m["round"]): t == m["home"] for m in ms for t in (m["home"], m["away"])}
    breaks = sum(
        1
        for t in ODD
        for r in range(1, legs * L)
        if (t, r) in venue and (t, r + 1) in venue and venue[t, r] == venue[t, r + 1]
    )
    assert out["penalties"]["breaks"] == breaks
    if legs == 1:
        assert breaks == 0


def _in_season_case():
    base = run({"teams": TEAMS, "legs": 1}, time_limit=5)
    prev = base["matches"]
    moved = next(m for m in prev if m["round"] == 2)
    data = {
        "teams": TEAMS,
        "legs": 1,
        "mode": "in_season",
        "previous_schedule": prev,
        "played_rounds": 1,
        "new_tv_picks": [{"id": "TV9", "round": 5, "teams": [moved["home"], moved["away"]]}],
    }
    return data, prev


def test_in_season_keeps_played_rounds_and_meets_new_pick():
    data, prev = _in_season_case()
    out = run(data, time_limit=8)
    assert out["status"] == "FEASIBLE"
    new = {(m["round"], m["home"], m["away"]) for m in out["matches"]}
    played = {(m["round"], m["home"], m["away"]) for m in prev if m["round"] == 1}
    assert played <= new
    pick = data["new_tv_picks"][0]
    assert any(r == 5 and {h, a} == set(pick["teams"]) for r, h, a in new)
    assert len(out["matches"]) == len(prev)
    changes = len({(m["round"], m["home"], m["away"]) for m in prev} - new)
    assert out["penalties"]["changes"] == changes
    assert 1 <= changes <= 12


def test_in_season_without_changes_needed_keeps_schedule():
    data, _ = _in_season_case()
    data["new_tv_picks"] = []
    out = run(data, time_limit=8)
    assert out["status"] == "FEASIBLE" and out["penalties"]["changes"] == 0


def test_default_time_limit():
    from matchwright.pipeline import default_time_limit

    assert default_time_limit(8) == 8.0
    assert default_time_limit(16) == 30.0
    assert default_time_limit(24, in_season=True) == 15.0
