"""Schedule quality: break counting and the soft objectives, both in the model and on a finished schedule."""

from __future__ import annotations

from collections.abc import Callable
from typing import Any

from ortools.sat.python import cp_model

from matchwright.instance import Instance
from matchwright.result import Match

BREAKS_ONLY = frozenset({"breaks"})

Lit = Callable[[int, int], Any]


def quality_cost(m: cp_model.CpModel, inst: Instance, home: Lit, L: int, away: Lit | None = None):
    if not inst.objectives:
        return None
    if away is None:

        def away(i, r):
            return home(i, r).Not()

    brk = _break_vars(m, inst, home, away)
    total = sum(brk.values())
    if not inst.has_byes:
        m.add(total >= inst.legs * (inst.n - 2))

    q = inst.objectives
    penalty = []
    if "edge_breaks" in q:
        penalty += _edge_breaks(inst, brk)
    if "team_breaks" in q and inst.max_breaks_per_team is not None:
        penalty += _team_breaks(m, inst, brk)
    if "half_balance" in q:
        penalty += _half_balance(m, inst, home, L)
    return _big(inst) * sum(penalty) + total


def _break_vars(m: cp_model.CpModel, inst: Instance, home: Lit, away: Lit) -> dict:
    brk = {}
    for i in range(inst.n):
        for r in range(1, inst.num_rounds):
            b = m.new_bool_var(f"brk_{i}_{r}")
            m.add_bool_or([b, home(i, r).Not(), home(i, r + 1).Not()])
            m.add_bool_or([b, away(i, r).Not(), away(i, r + 1).Not()])
            brk[i, r] = b
    return brk


def _edge_breaks(inst: Instance, brk: dict) -> list:
    R = inst.num_rounds
    return [brk[i, r] for i in range(inst.n) for r in (1, R - 1)]


def _team_breaks(m: cp_model.CpModel, inst: Instance, brk: dict) -> list:
    R, out = inst.num_rounds, []
    for i in range(inst.n):
        e = m.new_int_var(0, R, f"team_breaks_{i}")
        m.add(e >= sum(brk[i, r] for r in range(1, R)) - inst.max_breaks_per_team)
        out.append(e)
    return out


def _half_rounds(inst: Instance, L: int):
    half = L // 2
    for leg in range(inst.legs):
        for lo, hi in ((1, half), (half + 1, L)):
            yield leg, lo, range(leg * L + lo, leg * L + hi + 1)


def _half_balance(m: cp_model.CpModel, inst: Instance, home: Lit, L: int) -> list:
    out = []
    for leg, lo, rounds in _half_rounds(inst, L):
        for i in range(inst.n):
            diff = 2 * sum(home(i, r) for r in rounds) - len(rounds)
            e = m.new_int_var(0, L, f"half_balance_{leg}_{lo}_{i}")
            m.add(e >= diff - 1)
            m.add(e >= -diff - 1)
            out.append(e)
    return out


def _big(inst: Instance) -> int:
    return inst.n * inst.num_rounds + 1


def schedule_cost(inst: Instance, matches: list[Match]) -> int:
    at_home = _venues(matches)
    R, q = inst.num_rounds, inst.objectives
    brk = {(t, r): _same_venue(at_home, t, r) for t in inst.teams for r in range(1, R)}
    pen = 0
    if "edge_breaks" in q:
        pen += sum(brk[t, r] for t in inst.teams for r in (1, R - 1))
    if "team_breaks" in q and inst.max_breaks_per_team is not None:
        pen += sum(max(0, sum(brk[t, r] for r in range(1, R)) - inst.max_breaks_per_team) for t in inst.teams)
    if "half_balance" in q:
        for _, _, rounds in _half_rounds(inst, inst.rounds_per_leg):
            for t in inst.teams:
                diff = 2 * sum(at_home.get((t, r), False) for r in rounds) - len(rounds)
                pen += max(0, abs(diff) - 1)
    return _big(inst) * pen + sum(brk.values())


def count_breaks(inst: Instance, matches: list[Match]) -> int:
    at_home = _venues(matches)
    return sum(_same_venue(at_home, t, r) for t in inst.teams for r in list(inst.rounds)[:-1])


def _venues(matches: list[Match]) -> dict[tuple[str, int], bool]:
    at_home: dict[tuple[str, int], bool] = {}
    for m in matches:
        at_home[m.home, m.round] = True
        at_home[m.away, m.round] = False
    return at_home


def _same_venue(at_home: dict[tuple[str, int], bool], team: str, r: int) -> bool:
    a, b = at_home.get((team, r)), at_home.get((team, r + 1))
    return a is not None and a == b
