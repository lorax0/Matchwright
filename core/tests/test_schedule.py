from __future__ import annotations

from collections import Counter
from itertools import combinations

from matchwright.instance import InvalidInput, parse_instance
from matchwright.result import FEASIBLE, INFEASIBLE_PROVEN
from matchwright.scheduling.model import solve_instance

TEAMS = ["Legia", "Polonia", "Wisla", "Lech", "Rakow", "Jagiellonia", "Pogon", "Gornik"]


def check_hard(inst, matches):
    R = list(inst.rounds)
    per_round = Counter()
    for m in matches:
        per_round[m.home, m.round] += 1
        per_round[m.away, m.round] += 1
    assert all(per_round[t, r] == 1 for t in inst.teams for r in R)
    pairs = Counter(frozenset((m.home, m.away)) for m in matches)
    assert set(pairs) == {frozenset(p) for p in combinations(inst.teams, 2)}
    assert all(c == 1 for c in pairs.values())
    for p in inst.tv_picks:
        ms = [m for m in matches if {m.home, m.away} == set(p.teams)]
        assert ms[0].round == p.round
        if p.home:
            assert ms[0].home == p.home
    home = {(m.home, m.round): 1 for m in matches} | {(m.away, m.round): 0 for m in matches}
    for s in inst.security_pairs:
        a, b = s.teams
        assert all(home[a, r] + home[b, r] <= 1 for r in R)
    k = inst.max_streak
    for t in inst.teams:
        for s in range(len(R) - k):
            w = sum(home[t, r] for r in R[s : s + k + 1])
            assert 1 <= w <= k


def test_card_example_feasible():
    inst = parse_instance(
        {
            "teams": TEAMS,
            "legs": 1,
            "tv_picks": [
                {"id": "TV1", "round": 3, "teams": ["Legia", "Wisla"]},
                {"id": "TV2", "round": 5, "teams": ["Lech", "Rakow"], "home": "Lech"},
            ],
            "security_pairs": [{"id": "B1", "teams": ["Legia", "Polonia"]}],
        }
    )
    res = solve_instance(inst, time_limit=5)
    assert res.status == FEASIBLE
    assert len(res.matches) == 28
    check_hard(inst, res.matches)


def test_card_puzzle_infeasible():
    inst = parse_instance(
        {
            "teams": TEAMS,
            "legs": 1,
            "tv_picks": [
                {"id": "TV1", "round": 1, "teams": ["Legia", "Wisla"]},
                {"id": "TV2", "round": 1, "teams": ["Lech", "Rakow"]},
                {"id": "TV3", "round": 1, "teams": ["Jagiellonia", "Pogon"]},
                {"id": "TV4", "round": 5, "teams": ["Polonia", "Gornik"]},
            ],
            "security_pairs": [],
        }
    )
    assert solve_instance(inst, time_limit=5).status == INFEASIBLE_PROVEN


def test_odd_teams_invalid():
    try:
        parse_instance({"teams": TEAMS[:7], "legs": 1})
    except InvalidInput:
        return
    raise AssertionError("expected InvalidInput")


def test_result_file_is_world_readable(tmp_path):
    import stat

    from matchwright.io import write_json_atomic

    out = tmp_path / "result.json"
    write_json_atomic(out, {"status": "UNKNOWN"})
    assert stat.S_IMODE(out.stat().st_mode) & 0o044 == 0o044
