from __future__ import annotations

import random
import time
from collections import Counter

import pytest

from matchwright.check import violations
from matchwright.instance import parse_instance
from matchwright.pipeline import run
from matchwright.result import FEASIBLE, INFEASIBLE_PROVEN, Match
from matchwright.scheduling.cap import CapModel, cap_apply
from matchwright.scheduling.model import ScheduleModel
from matchwright.scheduling.quality import count_breaks
from matchwright.scheduling.repair import conflict_rounds, solve_repair
from tests.generators import generate

TEAMS = ["Legia", "Polonia", "Wisla", "Lech", "Rakow", "Jagiellonia", "Pogon", "Gornik", "Cracovia", "Piast"]


def matches_of(out: dict) -> list[Match]:
    return [Match(m["round"], m["home"], m["away"]) for m in out["matches"]]


def solve_cp(model: CapModel, seconds: float = 3.0) -> list[Match] | None:
    from ortools.sat.python import cp_model

    s = cp_model.CpSolver()
    s.parameters.max_time_in_seconds = seconds
    s.parameters.num_workers = 2
    if s.solve(model.m) not in (cp_model.OPTIMAL, cp_model.FEASIBLE):
        return None
    return model.extract(s.boolean_value)


def feasible(n: int, legs: int, **kw) -> dict:
    for seed in range(40):
        data = generate(n, legs, random.Random(seed), **kw)
        if solve_cp(CapModel(parse_instance(data), cap=2)) is not None:
            return data
    raise AssertionError("no feasible instance")


def test_break_caps_only_for_break_minimisation():
    base = {"teams": TEAMS, "legs": 2, "objectives": ["breaks"]}
    assert cap_apply(parse_instance(base))
    assert not cap_apply(parse_instance(base | {"legs": 1}))
    assert not cap_apply(parse_instance(base | {"objectives": ["breaks", "edge_breaks"]}))
    assert not cap_apply(parse_instance(base | {"teams": TEAMS[:9], "allow_byes": True}))


@pytest.mark.parametrize("legs", [1, 2])
def test_cap_model_respects_cap_and_rules(legs):
    data = feasible(10, legs, picks=6, pairs=2, forbidden=4)
    inst = parse_instance(data)
    ms = solve_cp(CapModel(inst, cap=2))
    assert violations(inst, ms) == []
    autumn = Counter()
    venue = {(m.home, m.round): "H" for m in ms} | {(m.away, m.round): "A" for m in ms}
    for t in inst.teams:
        for r in range(1, inst.rounds_per_leg):
            autumn[t] += venue[t, r] == venue[t, r + 1]
    assert max(autumn.values()) <= 2
    assert count_breaks(inst, ms) >= legs * (inst.n - 2)


def test_break_caps_give_valid_schedule():
    data = feasible(12, 2, picks=8, pairs=2, forbidden=4)
    out = run(data, time_limit=5)
    assert out["status"] == "FEASIBLE"
    inst = parse_instance(data)
    ms = matches_of(out)
    assert violations(inst, ms) == []
    assert out["penalties"]["breaks"] == count_breaks(inst, ms) <= 40


def test_break_caps_fall_back_to_main_model_when_infeasible():
    data = {
        "teams": TEAMS,
        "legs": 2,
        "objectives": ["breaks"],
        "tv_picks": [
            {"id": "TV1", "round": 1, "teams": ["Legia", "Wisla"]},
            {"id": "TV2", "round": 1, "teams": ["Legia", "Lech"]},
        ],
    }
    out = run(data, time_limit=5)
    assert out["status"] == INFEASIBLE_PROVEN


@pytest.fixture(scope="module")
def previous():
    data = feasible(10, 1, picks=6, pairs=2, forbidden=4)
    out = run(data, time_limit=4)
    assert out["status"] == "FEASIBLE"
    return data, matches_of(out)


def in_season(previous, closure=True):
    data, prev = previous
    tv_pairs = {frozenset(p["teams"]) for p in data["tv_picks"]}
    tv_slots = {(p["round"], t) for p in data["tv_picks"] for t in p["teams"]}
    later = sorted(
        (x for x in prev if x.round > 3 and frozenset((x.home, x.away)) not in tv_pairs),
        key=lambda x: (x.round, x.home),
    )
    for m in later:
        for r in range(4, 10):
            if r == m.round or (r, m.home) in tv_slots or (r, m.away) in tv_slots:
                continue
            d = dict(
                data,
                mode="in_season",
                played_rounds=3,
                previous_schedule=[{"round": x.round, "home": x.home, "away": x.away} for x in prev],
                new_tv_picks=[{"id": "TV99", "round": r, "teams": [m.home, m.away], "home": m.away}],
            )
            c = None
            if closure:
                c = next(x for x in reversed(later) if x != m and (x.round, x.home) not in tv_slots)
                d["home_forbidden"] = data["home_forbidden"] + [{"id": "Z99", "team": c.home, "rounds": [c.round]}]
            if ScheduleModel(parse_instance(d), objective=False).solve(time_limit=3).status == FEASIBLE:
                return d, m, r, c
    raise AssertionError("no feasible mid-season change")


def test_conflict_rounds_find_pick_and_closure(previous):
    d, m, r, c = in_season(previous)
    assert conflict_rounds(parse_instance(d)) == {m.round, r, c.round}


def test_nothing_to_repair_keeps_previous(previous):
    d, *_ = in_season(previous)
    d["new_tv_picks"], d["home_forbidden"] = [], previous[0]["home_forbidden"]
    res = solve_repair(parse_instance(d), lambda: 5.0, None)
    assert res.changes == 0 and res.optimal


def test_repair_matches_optimum_and_keeps_played_rounds(previous):
    d, *_ = in_season(previous)
    inst = parse_instance(d)
    deadline = time.monotonic() + 6
    res = solve_repair(inst, lambda: deadline - time.monotonic(), None)
    assert res.status == FEASIBLE and violations(inst, res.matches) == []
    played = {(r, h, a) for r, h, a in inst.previous if r <= 3}
    assert played <= {(x.round, x.home, x.away) for x in res.matches}
    full = ScheduleModel(inst).solve(time_limit=20, workers=4)
    assert full.optimal
    assert res.changes == ScheduleModel(inst).changes(full.matches)
