from __future__ import annotations

import pytest

from matchwright.check import violations
from matchwright.instance import parse_instance
from matchwright.result import FEASIBLE, Match
from matchwright.scheduling.model import solve_instance

TEAMS = ["Legia", "Polonia", "Wisla", "Lech", "Rakow", "Jagiellonia", "Pogon", "Gornik"]


@pytest.fixture(scope="module")
def season():
    inst = parse_instance({"teams": TEAMS, "legs": 1})
    res = solve_instance(inst, time_limit=5)
    assert res.status == FEASIBLE
    return res.matches


def codes(inst_data: dict, matches: list[Match]) -> list[str]:
    return [v.split(":")[0] for v in violations(parse_instance(inst_data), matches)]


def first(matches, r):
    return next(m for m in matches if m.round == r)


def test_valid_schedule_has_no_violations(season):
    assert violations(parse_instance({"teams": TEAMS, "legs": 1}), season) == []


def test_team_twice_in_one_round(season):
    a, b = [m for m in season if m.round == 1][:2]
    broken = [m for m in season if m not in (b,)] + [Match(1, b.home, a.home)]
    assert "one_game_per_round" in codes({"teams": TEAMS}, broken)


def test_pair_never_meets(season):
    broken = season[1:]
    assert "round_robin" in codes({"teams": TEAMS}, broken)


def test_tv_pick_in_wrong_round_or_with_wrong_host(season):
    m = first(season, 3)
    other = 4 if m.round != 4 else 5
    data = {
        "teams": TEAMS,
        "tv_picks": [
            {"id": "TV1", "round": other, "teams": [m.home, m.away]},
            {"id": "TV2", "round": 3, "teams": [m.home, m.away], "home": m.away},
        ],
    }
    assert codes(data, season) == ["tv_pick [TV1]", "tv_pick [TV2]"]


def test_security_pair_both_at_home(season):
    r1 = [m for m in season if m.round == 1]
    data = {"teams": TEAMS, "security_pairs": [{"id": "B1", "teams": [r1[0].home, r1[1].home]}]}
    assert "security_pair [B1]" in codes(data, season)


def test_streak_limit(season):
    assert "max_streak" in codes({"teams": TEAMS, "max_streak": 1}, season)


def test_home_forbidden_and_required(season):
    m = first(season, 2)
    data = {
        "teams": TEAMS,
        "home_forbidden": [{"id": "Z1", "team": m.home, "rounds": [2]}],
        "home_required": [{"id": "Z2", "team": m.away, "rounds": [2]}],
    }
    assert codes(data, season) == ["home_forbidden [Z1]", "home_required [Z2]"]


def test_forbidden_match(season):
    m = first(season, 5)
    data = {"teams": TEAMS, "forbidden_match": [{"id": "F1", "teams": [m.away, m.home], "rounds": [5]}]}
    assert codes(data, season) == ["forbidden_match [F1]"]


def test_separated_matches(season):
    a, b = [m for m in season if m.round == 4][:2]
    data = {
        "teams": TEAMS,
        "separated_matches": [{"id": "R1", "matches": [[a.home, a.away], [b.home, b.away]], "min_gap": 2}],
    }
    assert codes(data, season) == ["separated_matches [R1]"]


def test_security_group(season):
    hosts = [m.home for m in season if m.round == 6][:3]
    data = {"teams": TEAMS, "security_groups": [{"id": "G1", "teams": hosts, "max_home": 2}]}
    assert "security_group [G1]" in codes(data, season)


def test_mirror_two_legs():
    ok = solve_instance(parse_instance({"teams": TEAMS, "legs": 2}), time_limit=5).matches
    assert violations(parse_instance({"teams": TEAMS, "legs": 2}), ok) == []
    swapped = [Match({8: 9, 9: 8}.get(m.round, m.round), m.home, m.away) for m in ok]
    assert "mirror" in codes({"teams": TEAMS, "legs": 2}, swapped)


def test_played_round_changed(season):
    data = {
        "teams": TEAMS,
        "mode": "in_season",
        "played_rounds": 2,
        "previous_schedule": [{"round": m.round, "home": m.home, "away": m.away} for m in season],
    }
    m = first(season, 1)
    flipped = [x for x in season if x != m] + [Match(1, m.away, m.home)]
    assert codes(data, season) == []
    assert "played_rounds" in codes(data, flipped)


def test_format_unknown_team(season):
    assert codes({"teams": TEAMS}, [*season, Match(1, "Unknown", TEAMS[0])]) == ["format"]


def test_unknown_team_in_condition_is_invalid_input():
    from matchwright.pipeline import run

    for cond in (
        {"tv_picks": [{"id": "TV1", "round": 1, "teams": ["Legia", "Barcelona"]}]},
        {"home_forbidden": [{"id": "Z1", "team": "Barcelona", "rounds": [1]}]},
        {"security_groups": [{"id": "G1", "teams": ["Legia", "Lech", "Barcelona"], "max_home": 1}]},
    ):
        out = run({"teams": TEAMS, "legs": 1} | cond, time_limit=2)
        assert out["status"] == "INVALID_INPUT" and "Barcelona" in out["reason"]


@pytest.mark.parametrize(
    "change",
    [
        {"legs": "2"},
        {"legs": True},
        {"max_streak": -1},
        {"max_streak": "3"},
        {"allow_byes": "yes"},
        {"mode": "cup"},
        {"tv_picks": {"id": "T"}},
        {"tv_picks": [{"id": "T", "round": 1.5, "teams": ["A", "B"]}]},
        {"home_forbidden": [{"id": "Z", "team": "A", "rounds": []}]},
        {"security_groups": [{"id": "G", "teams": ["A", "B"], "max_home": 1}]},
        {"separated_matches": [{"id": "R", "matches": [["A", "B"], ["B", "A"]], "min_gap": 2}]},
        {"objectives": ["fewest_breaks"]},
        {"objectives": "breaks"},
        {"objectives": ["team_breaks"]},
        {"strict_referees": "yes"},
        {"mode": "in_season", "played_rounds": 1},
        {"mode": "in_season", "legs": 2, "previous_schedule": []},
    ],
)
def test_invalid_input_is_rejected(change):
    from matchwright.pipeline import run

    data = {"teams": ["A", "B", "C", "D"], "legs": 1} | change
    assert run(data, time_limit=2)["status"] == "INVALID_INPUT"


def test_known_objectives_are_accepted():
    from matchwright.pipeline import run

    data = {
        "teams": ["A", "B", "C", "D"],
        "objectives": ["breaks", "edge_breaks", "team_breaks", "half_balance"],
        "max_breaks_per_team": 1,
    }
    assert run(data, time_limit=2)["status"] == "FEASIBLE"


def test_break_caps_prove_infeasibility():
    from matchwright.pipeline import run

    teams = ["A", "B", "C", "D", "E", "F", "G", "H"]
    data = {
        "teams": teams,
        "legs": 2,
        "objectives": ["breaks"],
        "home_forbidden": [{"id": "Z", "team": "A", "rounds": [4]}],
        "home_required": [{"id": "W", "team": "A", "rounds": [4]}],
    }
    assert run(data, time_limit=6)["status"] == "INFEASIBLE_PROVEN"
