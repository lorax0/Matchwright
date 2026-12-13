"""Joint model of the schedule, referee assignment, kick-off times and marquee matches.

It is warm-started in phases: a schedule with marquee matches first, then referees and kick-off
times for that fixed schedule, then the joint model with that solution as a hint.
"""

from __future__ import annotations

import math
import threading
import time
from collections.abc import Callable
from dataclasses import replace
from itertools import combinations

from ortools.sat.python import cp_model

from matchwright.check import violations
from matchwright.extras.config import Extras, add_match_info, extras_violations, metrics
from matchwright.extras.kickoff import hhmm
from matchwright.instance import Instance
from matchwright.result import FEASIBLE, INFEASIBLE_PROVEN, UNKNOWN, Match, SolveResult
from matchwright.scheduling.cap import CapModel, solve_cap
from matchwright.scheduling.model import ScheduleModel
from matchwright.scheduling.quality import BREAKS_ONLY, count_breaks, quality_cost

PHASE1_SHARE = 0.35
PHASE2_SHARE = 0.15
LIGHT_MIN_TEAMS = 12
LIGHT_CAP_SHARE = 0.4
MIN_WORKERS = 4


class ExtrasModel:
    def __init__(self, inst: Instance, ex: Extras, referees: bool = True):
        self.inst, self.ex = inst, ex
        self.sm = ScheduleModel(inst, objective=False)
        self.m = self.sm.m
        self.w = ex.weights
        self.T = range(inst.n)
        self.rounds = range(1, inst.num_rounds + 1)
        self.z: dict[tuple[int, int, int], cp_model.IntVar] = {}
        self.k: dict[tuple[int, int, int], cp_model.IntVar] = {}
        self.terms: list = []

        self._add_breaks()
        self._add_hits()
        self._add_holidays()
        if ex.kickoffs:
            self._add_kickoffs()
        if referees and ex.referees:
            self._add_referees()
            self._add_distance()
            self._add_balance()
            self._add_no_repeat()
        if self.terms:
            self.m.minimize(sum(self.terms))

    def _add_breaks(self) -> None:
        sm = self.sm
        cost = quality_cost(self.m, self.inst, sm.home, sm.L, sm.away)
        if cost is not None:
            self.terms.append(self.w["breaks"] * cost)

    def _hot(self) -> list[int]:
        return [self.sm.idx[c] for c in self.ex.hot_clubs]

    def _add_hits(self) -> None:
        hot = self._hot()
        hits = [self.sm.X(a, b, r) for r in self.ex.hot_rounds for a in hot for b in hot if a != b]
        if hits:
            self.terms.append(-self.w["hot_match"] * sum(hits))

    def _add_holidays(self) -> None:
        idx = self.sm.idx
        away = [self.sm.home(idx[c], h.round).Not() for h in self.ex.holidays for c in self.ex.holiday_clubs(h)]
        if away:
            self.terms.append(self.w["holiday_home"] * sum(away))

    def _add_kickoffs(self) -> None:
        m, ko, teams = self.m, self.ex.kickoffs, self.inst.teams
        assert ko is not None
        for i in self.T:
            for r in self.rounds:
                allowed = ko.allowed(teams[i], r)
                for t in allowed:
                    self.k[i, r, t] = m.new_bool_var(f"k_{i}_{r}_{t}")
                m.add(sum(self.k[i, r, t] for t in allowed) == self.sm.home(i, r))
        for r in self.rounds:
            for t in ko.times:
                m.add(sum(self.k.get((i, r, t), 0) for i in self.T) <= ko.max_same)
        slot = {t: n for n, t in enumerate(ko.times)}
        self.terms.append(-self.w["kickoff_late"] * sum(slot[t] * k for (_, _, t), k in self.k.items()))

    def _add_referees(self) -> None:
        m, sm, refs = self.m, self.sm, self.ex.referees
        city = {i: self.ex.team_city[self.inst.teams[i]] for i in self.T}
        for s, ref in enumerate(refs):
            for i in self.T:
                for r in self.rounds:
                    if r not in ref.unavailable and city[i] != ref.city_key:
                        self.z[s, i, r] = m.new_bool_var(f"z_{s}_{i}_{r}")

        for i in self.T:
            for r in self.rounds:
                m.add(sum(self.z.get((s, i, r), 0) for s in range(len(refs))) == sm.home(i, r))
        for s in range(len(refs)):
            for r in self.rounds:
                m.add_at_most_one(self.z[s, i, r] for i in self.T if (s, i, r) in self.z)

        for s, ref in enumerate(refs):
            for guest in (j for j in self.T if city[j] == ref.city_key):
                for (s2, host, r), z in self.z.items():
                    if s2 == s and host != guest:
                        m.add_bool_or([z.Not(), sm.X(host, guest, r).Not()])

    def _add_distance(self) -> None:
        refs, teams = self.ex.referees, self.inst.teams
        self.terms.append(
            self.w["referee_10km"] * sum((self.ex.dist(refs[s], teams[i]) // 10) * z for (s, i, _), z in self.z.items())
        )

    def _add_balance(self) -> None:
        m, top = self.m, len(self.rounds)
        hi, lo = m.new_int_var(0, top, "load_hi"), m.new_int_var(0, top, "load_lo")
        for s in range(len(self.ex.referees)):
            load = sum(z for (s2, _, _), z in self.z.items() if s2 == s)
            m.add(hi >= load)
            m.add(lo <= load)
        if self.inst.strict_referees:
            m.add(hi - lo <= 1)
        else:
            over = m.new_int_var(0, top, "load_over")
            m.add(over >= hi - lo - 1)
            self.terms.append(self.w["referee_balance"] * over)

    def _add_no_repeat(self) -> None:
        m, sm = self.m, self.sm
        y: dict[tuple[int, int, int], cp_model.IntVar] = {}
        for (s, host, r), z in self.z.items():
            for t in self.T:
                if (s, t, r) not in y:
                    y[s, t, r] = m.new_bool_var("")
                if t == host:
                    m.add_implication(z, y[s, t, r])
                else:
                    m.add_bool_or([z.Not(), sm.X(host, t, r).Not(), y[s, t, r]])

        hard = self.inst.strict_referees
        repeats = []
        for (s, t, r), now in y.items():
            nxt = y.get((s, t, r + 1))
            if nxt is None:
                continue
            if hard:
                m.add_bool_or([now.Not(), nxt.Not()])
            else:
                rep = m.new_bool_var("")
                m.add_bool_or([now.Not(), nxt.Not(), rep])
                repeats.append(rep)
        if repeats:
            self.terms.append(self.w["referee_repeat"] * sum(repeats))

    def fix_schedule(self, values: dict) -> None:
        for k, var in self.sm.x.items():
            self.m.add(var == int(values["x", k]))

    def add_hints(self, values: dict) -> None:
        for (kind, k), val in values.items():
            var = {"x": self.sm.x, "z": self.z, "k": self.k}[kind].get(k)
            if var is not None:
                self.m.add_hint(var, val)

    def values_of(self, value: Callable) -> dict:
        out = {("x", k): value(v) for k, v in self.sm.x.items()}
        out |= {("z", k): value(v) for k, v in self.z.items()}
        out |= {("k", k): value(v) for k, v in self.k.items()}
        return out

    def extract(self, value: Callable) -> list[Match]:
        teams, L = self.inst.teams, self.sm.L
        referee = {(i, r): self.ex.referees[s].id for (s, i, r), z in self.z.items() if value(z)}
        kickoff = {(i, r): hhmm(t) for (i, r, t), k in self.k.items() if value(k)}
        out = []
        for (i, j, r), v in self.sm.x.items():
            if value(v):
                out.append(Match(r, teams[i], teams[j], referee.get((i, r)), kickoff.get((i, r))))
                if self.inst.legs == 2:
                    out.append(Match(r + L, teams[j], teams[i], referee.get((j, r + L)), kickoff.get((j, r + L))))
        add_match_info(self.ex, out)
        return sorted(out, key=lambda x: (x.round, x.home))


class ExtrasSearch:
    def __init__(
        self,
        inst: Instance,
        ex: Extras,
        left: Callable[[], float],
        workers: int,
        on_improve: Callable[[SolveResult], None] | None,
    ):
        self.inst, self.ex, self.left, self.on_improve = inst, ex, left, on_improve
        self.workers = max(workers, MIN_WORKERS)
        self.lock = threading.Lock()
        self.best: SolveResult | None = None
        self.best_objective = math.inf

    def check(self, model: ExtrasModel, matches: list[Match]) -> list[str]:
        return violations(self.inst, matches) + extras_violations(
            self.inst, self.ex, matches, with_referees=bool(model.z)
        )

    def offer(self, matches: list[Match], objective: float) -> None:
        with self.lock:
            if objective >= self.best_objective:
                return
            self.best_objective = objective
            self.best = SolveResult(
                FEASIBLE, matches, count_breaks(self.inst, matches), extras=metrics(self.ex, matches)
            )
            best = self.best
        if self.on_improve:
            self.on_improve(best)

    def run(self, model: ExtrasModel, seconds: float, publish: bool = True) -> tuple[cp_model.CpSolverStatus, dict]:
        values: dict = {}
        search = self

        class Callback(cp_model.CpSolverSolutionCallback):
            def on_solution_callback(self) -> None:
                matches = model.extract(self.boolean_value)
                if search.check(model, matches):
                    return
                values.clear()
                values.update(model.values_of(self.boolean_value))
                if publish:
                    search.offer(matches, self.objective_value)

        solver = cp_model.CpSolver()
        solver.parameters.max_time_in_seconds = max(0.5, seconds)
        solver.parameters.num_workers = self.workers
        status = solver.solve(model.m, Callback())
        return status, values

    def result(self, status: cp_model.CpSolverStatus) -> SolveResult:
        if self.best is not None:
            self.best.optimal = status == cp_model.OPTIMAL
            return self.best
        if status == cp_model.INFEASIBLE:
            return SolveResult(INFEASIBLE_PROVEN)
        return SolveResult(UNKNOWN)

    def light_schedule(self, seconds: float) -> dict:
        inst = self.inst
        if inst.n < LIGHT_MIN_TEAMS or inst.has_byes or inst.mode == "in_season":
            return {}
        start = time.monotonic()
        cap_end, end = start + LIGHT_CAP_SHARE * seconds, start + seconds
        base = solve_cap(replace(inst, objectives=BREAKS_ONLY), lambda: cap_end - time.monotonic(), None)
        if base is None or not base.matches:
            return {}
        light = LightModel(inst, self.ex, cap=max_autumn_breaks(inst, base.matches))
        light.hint(base.matches)
        solver = cp_model.CpSolver()
        solver.parameters.max_time_in_seconds = max(0.5, end - time.monotonic())
        solver.parameters.num_workers = self.workers
        solver.parameters.linearization_level = 0
        if solver.solve(light.m) not in (cp_model.OPTIMAL, cp_model.FEASIBLE):
            return {}
        return x_values(inst, light.extract(solver.boolean_value))

    def solve(self) -> SolveResult:
        total = self.left()
        schedule = self.light_schedule(PHASE1_SHARE * total)
        if not schedule:
            status, schedule = self.run(
                ExtrasModel(self.inst, self.ex, referees=False), PHASE1_SHARE * total, publish=False
            )
            if not schedule:
                if status == cp_model.INFEASIBLE:
                    return SolveResult(INFEASIBLE_PROVEN)
                return self.result(self.run(ExtrasModel(self.inst, self.ex), self.left())[0])

        fixed = ExtrasModel(self.inst, self.ex)
        fixed.fix_schedule(schedule)
        status, start = self.run(fixed, PHASE2_SHARE * total)
        if not start:
            return self.result(self.run(ExtrasModel(self.inst, self.ex), self.left())[0])

        joint = ExtrasModel(self.inst, self.ex)
        joint.add_hints(start)
        status, _ = self.run(joint, self.left())
        return self.result(status)


class LightModel(CapModel):
    def __init__(self, inst: Instance, ex: Extras, cap: int):
        self.ex = ex
        super().__init__(inst, cap)

    def _add_objective(self, brk: dict, cap: int | None, max_total: int | None) -> None:
        m, ex, w = self.m, self.ex, self.ex.weights
        for i in self.T:
            m.add(sum(brk[i, r] for r in range(1, self.L)) <= cap)
        hot = [self.idx[c] for c in ex.hot_clubs]
        hits = [
            self.pair(a, b, self.autumn(r)) for r in ex.hot_rounds for a, b in combinations(hot, 2) if 1 <= r <= self.R
        ]
        away = [self.home(self.idx[c], h.round).Not() for h in ex.holidays for c in ex.holiday_clubs(h)]
        if ex.kickoffs:
            self._add_kickoff_capacity()
        m.minimize(w["breaks"] * sum(brk.values()) - w["hot_match"] * sum(hits) + w["holiday_home"] * sum(away))

    def _add_kickoff_capacity(self) -> None:
        ko, teams = self.ex.kickoffs, self.inst.teams
        assert ko is not None
        for r in range(1, self.R + 1):
            slots = {i: len(ko.allowed(teams[i], r)) for i in self.T}
            for p in range(len(ko.times)):
                tight = [self.home(i, r) for i in self.T if slots[i] <= p]
                if tight:
                    self.m.add(sum(tight) <= ko.max_same * p)

    def hint(self, matches: list[Match]) -> None:
        for m in matches:
            if m.round <= self.L:
                i, j = self.idx[m.home], self.idx[m.away]
                self.m.add_hint(self.pair(i, j, m.round), 1)
                self.m.add_hint(self.h[i, m.round], 1)
                self.m.add_hint(self.h[j, m.round], 0)


def max_autumn_breaks(inst: Instance, matches: list[Match]) -> int:
    L, out = inst.rounds_per_leg, 0
    home = {(t, m.round): t == m.home for m in matches for t in (m.home, m.away)}
    for t in inst.teams:
        out = max(out, sum(home[t, r] == home[t, r + 1] for r in range(1, L)))
    return out


def x_values(inst: Instance, matches: list[Match]) -> dict:
    idx, L = {t: i for i, t in enumerate(inst.teams)}, inst.rounds_per_leg
    played = {(idx[m.home], idx[m.away], m.round) for m in matches if m.round <= L}
    return {
        ("x", (i, j, r)): int((i, j, r) in played)
        for i in range(inst.n)
        for j in range(inst.n)
        if i != j
        for r in range(1, L + 1)
    }


def solve_extras(
    inst: Instance,
    ex: Extras,
    left: Callable[[], float],
    workers: int,
    on_improve: Callable[[SolveResult], None] | None,
) -> SolveResult:
    return ExtrasSearch(inst, ex, left, workers, on_improve).solve()
