"""Explaining infeasible inputs.

Every condition gets an assumption literal; CP-SAT returns a sufficient subset, which is then
shrunk by deletion until it is irreducible or time runs out.
"""

from __future__ import annotations

import time

from ortools.sat.python import cp_model

from matchwright.instance import Instance
from matchwright.scheduling.model import ScheduleModel


def _solve(model: ScheduleModel, ids: list[str], time_limit: float, workers: int):
    m = model.m
    m.clear_assumptions()
    m.add_assumptions([model.lits[c] for c in ids])
    solver = cp_model.CpSolver()
    solver.parameters.max_time_in_seconds = max(0.05, time_limit)
    solver.parameters.num_workers = workers
    status = solver.solve(m)
    core = None
    if status == cp_model.INFEASIBLE:
        idx = set(solver.sufficient_assumptions_for_infeasibility())
        core = [c for c in ids if model.lits[c].index in idx]
    return status, core


def find_conflict(inst: Instance, time_limit: float, workers: int = 1) -> list[str] | None:
    deadline = time.monotonic() + time_limit
    model = ScheduleModel(inst, explain=True)
    order = [c.id for c in inst.conditions()]
    ids = list(dict.fromkeys(c for c in order if c in model.lits))

    status, core = _solve(model, ids, deadline - time.monotonic(), workers)
    if status != cp_model.INFEASIBLE:
        return None
    current = core if core is not None else ids

    for cid in list(current):
        if cid not in current:
            continue
        left = deadline - time.monotonic()
        if left <= 0.05:
            break
        trial = [c for c in current if c != cid]
        status, core = _solve(model, trial, left, workers)
        if status == cp_model.INFEASIBLE:
            current = core if core is not None else trial
    return current
