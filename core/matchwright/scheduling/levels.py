"""Exact break minimisation for a single round robin.

The search splits the problem into sub-cases (B, k): at most B breaks in total and exactly k for
the worst team. Sub-cases are strict, so an infeasible one is a proof, and they are explored from
the cheapest up until every level below the best schedule is closed.
"""

from __future__ import annotations

import logging
import time
from collections.abc import Callable

from matchwright.instance import Instance
from matchwright.result import FEASIBLE, INFEASIBLE_PROVEN, UNKNOWN, SolveResult
from matchwright.scheduling.model import ScheduleModel
from matchwright.scheduling.quality import BREAKS_ONLY
from matchwright.scheduling.two_phase import improve_two_phase

log = logging.getLogger(__name__)

START_SLICE = 4.0
ASCEND_SLICE = 15.0
ASCEND_SHARE = 0.4
ASCEND_KMAX = 4
LEVEL_WORKERS = 4
LEVEL_SLICE = 4.0
K_START = 3


def levels_apply(inst: Instance) -> bool:
    return inst.legs == 1 and not inst.has_byes and inst.objectives == BREAKS_ONLY


def add_break_level(sm: ScheduleModel, max_total: int, max_per_team: int) -> None:
    m, n, R = sm.m, sm.inst.n, sm.inst.num_rounds
    brk = {}
    for i in range(n):
        for r in range(1, R):
            b = m.new_bool_var(f"lb_{i}_{r}")
            h1, h2 = sm.home(i, r), sm.home(i, r + 1)
            m.add_bool_or([b, h1, h2])
            m.add_bool_or([b, h1.Not(), h2.Not()])
            m.add_bool_or([b.Not(), h1, h2.Not()])
            m.add_bool_or([b.Not(), h1.Not(), h2])
            brk[i, r] = b
    m.add(sum(brk.values()) <= max_total)

    for r in range(1, R):
        sides = []
        for at_home in (True, False):
            lits = []
            for i in range(n):
                h = sm.home(i, r) if at_home else sm.home(i, r).Not()
                lits.append(_and(m, brk[i, r], h))
            sides.append(lits)
        m.add(sum(sides[0]) == sum(sides[1]))

    zero, excess, at_max = [], [], []
    for i in range(n):
        per_team = sum(brk[i, r] for r in range(1, R))
        z = m.new_bool_var(f"z_{i}")
        m.add(per_team == 0).only_enforce_if(z)
        m.add(per_team >= 1).only_enforce_if(z.Not())
        e = m.new_int_var(0, max(0, max_per_team - 1), f"e_{i}")
        m.add(e >= per_team - 1)
        m.add(per_team <= max_per_team)
        zero.append(z)
        excess.append(e)
        if max_per_team > 1:
            t = m.new_bool_var(f"max_{i}")
            m.add(per_team == max_per_team).only_enforce_if(t)
            at_max.append(t)
    m.add(sum(zero) <= 2)
    for at_home in (True, False):
        m.add(sum(_and(m, zero[i], sm.home(i, 1) if at_home else sm.home(i, 1).Not()) for i in range(n)) <= 1)
    m.add(sum(excess) <= max_total - n + sum(zero))
    if at_max:
        m.add_bool_or(at_max)


def _and(m, a, b):
    v = m.new_bool_var("")
    m.add_bool_and([a, b]).only_enforce_if(v)
    m.add_bool_or([a.Not(), b.Not(), v])
    return v


class LevelSearch:
    def __init__(self, inst: Instance, left: Callable[[], float], workers: int, on_improve):
        self.inst, self.left, self.workers, self.on_improve = inst, left, workers, on_improve
        self.best: SolveResult | None = None
        self.infeasible_upto: dict[int, int] = {}

    @property
    def bound(self) -> int:
        assert self.best is not None and self.best.breaks is not None
        return self.best.breaks

    def is_open(self, level: int, k: int) -> bool:
        return level < self.bound and self.infeasible_upto.get(k, -1) < level

    def all_closed(self) -> bool:
        n = self.inst.n
        return not any(self.is_open(level, k) for level in range(n - 2, self.bound, 2) for k in range(1, level - n + 4))

    def improve(self, res: SolveResult) -> None:
        self.best = res
        if self.on_improve:
            self.on_improve(res)

    def attempt(self, level: int, k: int, limit: float) -> str:
        sm = ScheduleModel(self.inst, objective=False)
        add_break_level(sm, level, k)
        t0 = time.monotonic()
        res = sm.solve(time_limit=min(limit, self.left()), workers=max(self.workers, LEVEL_WORKERS))
        log.debug(f"level {level} k {k}: {res.status} {res.breaks} {time.monotonic() - t0:.1f}s")
        if res.status == FEASIBLE and res.breaks is not None and res.breaks < self.bound:
            self.improve(res)
        elif res.status == INFEASIBLE_PROVEN:
            self.infeasible_upto[k] = max(self.infeasible_upto.get(k, -1), level)
        return res.status

    def ascend(self) -> None:
        n, end = self.inst.n, self.left() * ASCEND_SHARE
        level = n - 2
        while level < self.bound and self.left() > max(0.3, end):
            for k in range(1, min(ASCEND_KMAX, level - n + 3) + 1):
                if self.is_open(level, k) and self.left() > max(0.3, end):
                    status = self.attempt(level, k, min(ASCEND_SLICE, self.left() - end))
                    if status != INFEASIBLE_PROVEN:
                        break
            level += 2

    def sweep(self) -> None:
        n, p = self.inst.n, 0
        while self.left() > 0.3 and not self.all_closed():
            limit, kmax = LEVEL_SLICE * 2**p, K_START + 2 * p
            for level in range(n - 2, self.bound, 2):
                for k in range(1, min(kmax, level - n + 3) + 1):
                    if self.left() < 0.3:
                        break
                    if self.is_open(level, k):
                        self.attempt(level, k, limit)
            p += 1

    def solve(self) -> SolveResult:
        full = ScheduleModel(self.inst)
        start = full.solve(time_limit=max(0.5, min(self.left(), START_SLICE)), workers=self.workers)
        if start.status == UNKNOWN:
            return full.solve(time_limit=max(0.5, self.left()), workers=self.workers)
        if start.status != FEASIBLE or start.optimal:
            return start
        self.improve(start)
        log.debug(f"start: {start.breaks} breaks")

        self.ascend()
        if self.best is start and not self.all_closed():
            best = improve_two_phase(self.inst, start, self.left, self.workers, self.on_improve)
            best.optimal = False
            return best

        self.sweep()
        final = self.best
        assert final is not None
        final.optimal = self.all_closed()
        return final


def solve_levels(inst: Instance, left: Callable[[], float], workers: int, on_improve) -> SolveResult:
    return LevelSearch(inst, left, workers, on_improve).solve()
