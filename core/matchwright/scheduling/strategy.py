"""Picks the search strategy for an instance and runs it."""

from __future__ import annotations

import time
from collections.abc import Callable

from matchwright.extras.model import solve_extras
from matchwright.instance import Instance
from matchwright.result import FEASIBLE, UNKNOWN, SolveResult
from matchwright.scheduling.cap import cap_apply, solve_cap
from matchwright.scheduling.levels import LEVEL_WORKERS, levels_apply, solve_levels
from matchwright.scheduling.model import ScheduleModel
from matchwright.scheduling.repair import solve_repair
from matchwright.scheduling.two_phase import improve_two_phase

DIRECT_SHARE_SMALL = 0.5
DIRECT_SHARE_LARGE = 0.15

OnImprove = Callable[[SolveResult], None] | None


def solve(inst: Instance, deadline: float, workers: int = 2, on_improve: OnImprove = None) -> SolveResult:
    def left() -> float:
        return deadline - time.monotonic()

    if inst.mode == "in_season":
        return solve_in_season(inst, left, workers, on_improve)
    if inst.extras is not None:
        return solve_extras(inst, inst.extras, left, workers, on_improve)
    if cap_apply(inst):
        return solve_breaks_large(inst, left, workers, on_improve)

    full = ScheduleModel(inst)
    if full.cost is None:
        return full.solve(time_limit=max(0.5, left()), workers=workers)
    if levels_apply(inst):
        return solve_levels(inst, left, workers, on_improve)
    if inst.has_byes:
        return full.solve(time_limit=max(0.5, left()), workers=workers)
    return solve_quality(inst, full, left, workers, on_improve)


def solve_breaks_large(inst: Instance, left: Callable[[], float], workers: int, on_improve: OnImprove) -> SolveResult:
    res = solve_cap(inst, left, on_improve)
    if res is not None:
        return res
    return ScheduleModel(inst).solve(time_limit=max(0.5, left()), workers=workers)


def solve_quality(
    inst: Instance, full: ScheduleModel, left: Callable[[], float], workers: int, on_improve: OnImprove
) -> SolveResult:
    share = DIRECT_SHARE_SMALL if inst.n <= 8 else DIRECT_SHARE_LARGE
    res = full.solve(time_limit=max(0.5, left() * share), workers=workers)
    if res.status == UNKNOWN:
        return full.solve(time_limit=max(0.5, left()), workers=workers)
    if res.status != FEASIBLE or res.optimal:
        return res
    if on_improve:
        on_improve(res)
    return improve_two_phase(inst, res, left, workers, on_improve)


def solve_in_season(inst: Instance, left: Callable[[], float], workers: int, on_improve: OnImprove) -> SolveResult:
    res = solve_repair(inst, left, on_improve)
    if res is not None:
        return res
    sm = ScheduleModel(inst)
    res = sm.solve(time_limit=max(0.5, left()), workers=max(workers, LEVEL_WORKERS))
    if res.status == FEASIBLE:
        res.breaks = None
        res.changes = sm.changes(res.matches)
    return res
