"""Per-team break caps for large leagues.

``CapModel`` is a lighter formulation (who meets whom, who hosts). ``CapSearch`` tries caps
k = 2, 3, ... on two threads; a fallback without a cap starts if nothing is found in time.
"""

from __future__ import annotations

import logging
import threading
from collections.abc import Callable
from itertools import combinations

from ortools.sat.python import cp_model

from matchwright.check import violations
from matchwright.instance import Instance
from matchwright.result import FEASIBLE, UNKNOWN, Match, SolveResult
from matchwright.scheduling.quality import BREAKS_ONLY, count_breaks

log = logging.getLogger(__name__)

MIN_TEAMS = 6
LEVELS_MAX_TEAMS = 16
FIRST_CAP = 2
FIRST_WITHIN_SHARE = 0.7
FIRST_WITHIN_MIN = 4.0
SAFETY_AT = 0.5

STATUS = {
    cp_model.OPTIMAL: "OPTIMAL",
    cp_model.FEASIBLE: "FEASIBLE",
    cp_model.INFEASIBLE: "INFEASIBLE",
    cp_model.UNKNOWN: "UNKNOWN",
}


def cap_apply(inst: Instance) -> bool:
    return (
        inst.objectives == BREAKS_ONLY
        and not inst.has_byes
        and inst.mode != "in_season"
        and inst.n >= MIN_TEAMS
        and (inst.n > LEVELS_MAX_TEAMS or inst.legs == 2)
    )


class CapModel:
    def __init__(self, inst: Instance, cap: int | None = None, max_total: int | None = None, balance: bool = True):
        self.inst = inst
        self.L = inst.rounds_per_leg
        self.R = inst.num_rounds
        self.T = range(inst.n)
        self.idx = {t: i for i, t in enumerate(inst.teams)}
        self.m = cp_model.CpModel()
        autumn = range(1, self.L + 1)
        self.meet = {
            (i, j, r): self.m.new_bool_var(f"m_{i}_{j}_{r}") for i, j in combinations(self.T, 2) for r in autumn
        }
        self.h = {(i, r): self.m.new_bool_var(f"h_{i}_{r}") for i in self.T for r in autumn}

        self._add_round_robin()
        self._add_conditions()
        self._add_max_streak()
        breaks = self._add_breaks(balance)
        self._add_objective(breaks, cap, max_total)

    def pair(self, i: int, j: int, r: int):
        return self.meet[min(i, j), max(i, j), r]

    def home(self, i: int, r: int):
        return self.h[i, r] if r <= self.L else self.h[i, r - self.L].Not()

    def autumn(self, r: int) -> int:
        return r if r <= self.L else r - self.L

    def in_season(self, r: int) -> bool:
        if 1 <= r <= self.R:
            return True
        self.m.add_bool_or([])
        return False

    def _add_round_robin(self) -> None:
        m, h, autumn = self.m, self.h, range(1, self.L + 1)
        for i, j in combinations(self.T, 2):
            m.add_exactly_one([self.meet[i, j, r] for r in autumn])
            for r in autumn:
                m.add_bool_or([self.meet[i, j, r].Not(), h[i, r], h[j, r]])
                m.add_bool_or([self.meet[i, j, r].Not(), h[i, r].Not(), h[j, r].Not()])
        for i in self.T:
            for r in autumn:
                m.add_exactly_one([self.pair(i, j, r) for j in self.T if j != i])
        for r in autumn:
            m.add(sum(h[i, r] for i in self.T) == self.inst.n // 2)

    def _add_conditions(self) -> None:
        inst, m, idx = self.inst, self.m, self.idx
        for p in inst.tv_picks:
            if self.in_season(p.round):
                a, b = (idx[t] for t in p.teams)
                m.add(self.pair(a, b, self.autumn(p.round)) == 1)
                if p.home is not None:
                    m.add_bool_or([self.home(idx[p.home], p.round)])

        groups: list[tuple[tuple[str, ...], int]] = [(s.teams, 1) for s in inst.security_pairs]
        groups += [(g.teams, g.max_home) for g in inst.security_groups]
        for members, limit in groups:
            ids = [idx[t] for t in members]
            for r in range(1, self.R + 1):
                m.add(sum(self.home(i, r) for i in ids) <= limit)

        for fixed, at_home in ((inst.home_forbidden, False), (inst.home_required, True)):
            for z in fixed:
                for r in z.rounds:
                    if self.in_season(r):
                        lit = self.home(idx[z.team], r)
                        m.add_bool_or([lit if at_home else lit.Not()])

        for f in inst.forbidden_match:
            a, b = (idx[t] for t in f.teams)
            for r in f.rounds:
                if 1 <= r <= self.R:
                    m.add(self.pair(a, b, self.autumn(r)) == 0)

        for s in inst.separated_matches:
            (a, b), (c, d) = ((idx[u], idx[v]) for u, v in s.matches)
            for r1 in range(1, self.R + 1):
                for r2 in range(1, self.R + 1):
                    if abs(r1 - r2) < s.min_gap:
                        m.add(self.pair(a, b, self.autumn(r1)) + self.pair(c, d, self.autumn(r2)) <= 1)

    def _add_max_streak(self) -> None:
        k = self.inst.max_streak
        for i in self.T:
            for start in range(1, self.R - k + 1):
                window = [self.home(i, r) for r in range(start, start + k + 1)]
                self.m.add(sum(window) <= k)
                self.m.add(sum(window) >= 1)

    def _add_breaks(self, balance: bool) -> dict:
        m, brk = self.m, {}
        for i in self.T:
            for r in range(1, self.R):
                b = m.new_bool_var(f"b_{i}_{r}")
                h1, h2 = self.home(i, r), self.home(i, r + 1)
                m.add_bool_or([b, h1, h2])
                m.add_bool_or([b, h1.Not(), h2.Not()])
                m.add_bool_or([b.Not(), h1, h2.Not()])
                m.add_bool_or([b.Not(), h1.Not(), h2])
                brk[i, r] = b
        if balance:
            self._add_break_balance(brk)
        return brk

    def _add_break_balance(self, brk: dict) -> None:
        m = self.m
        for r in range(1, self.R):
            sides = []
            for at_home in (True, False):
                lits = []
                for i in self.T:
                    v = self.home(i, r) if at_home else self.home(i, r).Not()
                    x = m.new_bool_var("")
                    m.add_bool_and([brk[i, r], v]).only_enforce_if(x)
                    m.add_bool_or([brk[i, r].Not(), v.Not(), x])
                    lits.append(x)
                sides.append(lits)
            m.add(sum(sides[0]) == sum(sides[1]))

    def _add_objective(self, brk: dict, cap: int | None, max_total: int | None) -> None:
        m = self.m
        if cap is not None:
            for i in self.T:
                m.add(sum(brk[i, r] for r in range(1, self.L)) <= cap)
        total = sum(brk.values())
        m.add(total >= self.inst.legs * (self.inst.n - 2))
        if max_total is not None:
            m.add(total <= max_total)
        m.minimize(total)

    def extract(self, value: Callable) -> list[Match]:
        teams, out = self.inst.teams, []
        for (i, j, r), v in self.meet.items():
            if value(v):
                host, guest = (i, j) if value(self.h[i, r]) else (j, i)
                out.append(Match(r, teams[host], teams[guest]))
                if self.inst.legs == 2:
                    out.append(Match(r + self.L, teams[guest], teams[host]))
        return sorted(out, key=lambda x: (x.round, x.home))


class _Callback(cp_model.CpSolverSolutionCallback):
    def __init__(self, search: CapSearch, model: CapModel, tag: str):
        super().__init__()
        self.search, self.model, self.tag = search, model, tag
        self.found = False

    def on_solution_callback(self) -> None:
        self.found = True
        self.search.offer(self.model.extract(self.boolean_value), self.tag)


class CapSearch:
    def __init__(self, inst: Instance, left: Callable[[], float], on_improve: Callable[[SolveResult], None] | None):
        self.inst, self.left, self.on_improve = inst, left, on_improve
        self.lock = threading.Lock()
        self.best: SolveResult | None = None
        self.infeasible = False
        self.optimal = False
        self.safety_started = False
        self.solvers: list[cp_model.CpSolver] = []
        self.safety_thread = threading.Thread(target=self._safety, daemon=True)

    @property
    def done(self) -> bool:
        return self.infeasible or self.optimal

    def offer(self, matches: list[Match], tag: str) -> None:
        breaks = count_breaks(self.inst, matches)
        with self.lock:
            if self.best is not None and self.best.breaks is not None and breaks >= self.best.breaks:
                return
            bad = violations(self.inst, matches)
            if bad:
                log.warning(f"cap: rejected schedule ({tag}): {bad[:3]}")
                return
            self.best = SolveResult(FEASIBLE, matches, breaks)
            log.debug(f"{tag}: {breaks} breaks, {self.left():.1f}s left")
            if self.on_improve:
                self.on_improve(self.best)

    def run(
        self,
        model: CapModel,
        tag: str,
        seed: int,
        workers: int,
        first_within: float | None = None,
        first_only: bool = False,
    ) -> cp_model.CpSolverStatus:
        limit = self.left()
        solver = cp_model.CpSolver()
        solver.parameters.max_time_in_seconds = max(0.05, limit)
        solver.parameters.num_workers = workers
        solver.parameters.linearization_level = 0
        if workers >= 2:
            solver.parameters.subsolvers.extend(["no_lp", "quick_restart_no_lp"])
        solver.parameters.random_seed = seed
        solver.parameters.stop_after_first_solution = first_only
        cb = _Callback(self, model, tag)
        with self.lock:
            if self.done:
                return cp_model.UNKNOWN
            self.solvers.append(solver)
        timer = None
        if first_within is not None and first_within < limit:

            def stop_if_nothing_found() -> None:
                if not cb.found:
                    solver.stop_search()

            timer = threading.Timer(first_within, stop_if_nothing_found)
            timer.daemon = True
            timer.start()
        status = solver.solve(model.m, cb)
        if timer:
            timer.cancel()
        with self.lock:
            self.solvers.remove(solver)
        log.debug(f"{tag}: {STATUS.get(status, status)}, {self.left():.1f}s left")
        return status

    def finish(self, *, optimal: bool = False, infeasible: bool = False) -> None:
        with self.lock:
            self.optimal |= optimal
            self.infeasible |= infeasible
            for s in self.solvers:
                s.stop_search()

    def bound(self) -> int | None:
        return self.best.breaks - 2 if self.best and self.best.breaks is not None else None

    def _safety(self) -> None:
        status = self.run(CapModel(self.inst), "uncapped", seed=0, workers=1)
        if status == cp_model.INFEASIBLE:
            self.finish(infeasible=True)
        elif status == cp_model.OPTIMAL:
            self.finish(optimal=True)

    def _start_safety(self) -> None:
        with self.lock:
            if self.safety_started or self.best is not None or self.done:
                return
            self.safety_started = True
        self.safety_thread.start()

    def _has_any_schedule(self) -> bool:
        status = self.run(CapModel(self.inst), "uncapped", seed=0, workers=2, first_only=True)
        return status != cp_model.INFEASIBLE

    def cascade(self) -> None:
        L = self.inst.rounds_per_leg
        closed: set[int] = set()
        for cap in range(FIRST_CAP, L):
            if self.left() < 0.5 or self.done:
                break
            if cap in closed:
                continue
            if cap > FIRST_CAP + 1 and self.best is None and not self.safety_started and not self._has_any_schedule():
                self.finish(infeasible=True)
                break
            first = max(FIRST_WITHIN_MIN, FIRST_WITHIN_SHARE * self.left())
            status = self.run(
                CapModel(self.inst, cap, self.bound()), f"cap {cap}", seed=cap, workers=2, first_within=first
            )
            if status == cp_model.FEASIBLE:
                break
            if status in (cp_model.OPTIMAL, cp_model.INFEASIBLE):
                closed.add(cap)
                if cap == L - 1:
                    if self.best is None:
                        self.finish(infeasible=True)
                    else:
                        self.finish(optimal=True)

    def solve(self) -> SolveResult | None:
        watchdog = threading.Timer(SAFETY_AT * self.left(), self._start_safety)
        watchdog.daemon = True
        watchdog.start()
        self.cascade()
        watchdog.cancel()
        if self.safety_started:
            self.safety_thread.join()
        if self.infeasible and self.best is None:
            return None
        if self.best is None:
            return SolveResult(UNKNOWN)
        self.best.optimal = self.optimal
        return self.best


def solve_cap(
    inst: Instance, left: Callable[[], float], on_improve: Callable[[SolveResult], None] | None
) -> SolveResult | None:
    return CapSearch(inst, left, on_improve).solve()
