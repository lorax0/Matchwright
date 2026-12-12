"""Two-phase improvement: find a cheaper home-away pattern, then fit the matches to it.

A pattern that admits no matches is cut off with a nogood built from the infeasible core.
"""

from __future__ import annotations

from collections.abc import Callable

from ortools.sat.python import cp_model

from matchwright.instance import Instance
from matchwright.result import FEASIBLE, Match, SolveResult
from matchwright.scheduling.hap import HapModel
from matchwright.scheduling.model import ScheduleModel
from matchwright.scheduling.quality import count_breaks, schedule_cost

HAP_SLICE = 1.0
MATCH_SLICE = 5.0

Pattern = dict[tuple[int, int], bool]


def improve_two_phase(
    inst: Instance, best: SolveResult, left: Callable[[], float], workers: int, on_improve
) -> SolveResult:
    hap = HapModel(inst)
    hap.bound_cost(schedule_cost(inst, best.matches))
    matcher = ScheduleModel(inst, explain=True)
    matcher.m.add_bool_and(list(matcher.lits.values()))
    hint = None

    while left() > 0.3:
        status, pattern, _ = hap.solve(min(HAP_SLICE, left()), workers, hint)
        if status == cp_model.INFEASIBLE:
            best.optimal = True
            break
        if pattern is None:
            continue
        hint = pattern
        matches, core = match_pattern(matcher, pattern, min(MATCH_SLICE, left()), workers)
        if matches is None:
            assert core is not None
            hap.add_nogood(core)
            continue
        best = SolveResult(FEASIBLE, matches, count_breaks(inst, matches), optimal=status == cp_model.OPTIMAL)
        if on_improve:
            on_improve(best)
        if best.optimal:
            break
        hap.bound_cost(schedule_cost(inst, matches))
    return best


def match_pattern(
    sm: ScheduleModel, pattern: Pattern, time_limit: float, workers: int
) -> tuple[list[Match] | None, Pattern | None]:
    position = {}
    for (i, r), at_home in pattern.items():
        lit = sm.h[i, r] if at_home else sm.h[i, r].Not()
        position[lit.index] = (i, r)
    sm.m.clear_assumptions()
    sm.m.add_assumptions([sm.h[k] if v else sm.h[k].Not() for k, v in pattern.items()])
    solver = cp_model.CpSolver()
    solver.parameters.max_time_in_seconds = max(0.05, time_limit)
    solver.parameters.num_workers = workers
    status = solver.solve(sm.m)
    if status in (cp_model.OPTIMAL, cp_model.FEASIBLE):
        return sm.extract(solver), None
    if status == cp_model.INFEASIBLE:
        core = [position[x] for x in solver.sufficient_assumptions_for_infeasibility() if x in position]
        if core:
            return None, {k: pattern[k] for k in core}
    return None, pattern
