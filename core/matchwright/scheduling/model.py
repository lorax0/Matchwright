"""Main CP-SAT model.

Variables cover the first leg only: ``x[i, j, r]`` (i hosts j in round r) and ``h[i, r]``
(i plays at home). The second leg mirrors the first. With an odd number of teams one team
rests every round, so playing away gets its own variable. In ``explain`` mode every condition
with an id is guarded by its own literal, which lets ``conflict`` find an infeasible subset.
"""

from __future__ import annotations

from itertools import combinations
from typing import Any

from ortools.sat.python import cp_model

from matchwright.instance import Instance
from matchwright.result import FEASIBLE, INFEASIBLE_PROVEN, UNKNOWN, Match, SolveResult
from matchwright.scheduling.quality import count_breaks, quality_cost


class ScheduleModel:
    def __init__(self, inst: Instance, explain: bool = False, objective: bool = True):
        if inst.mode == "in_season" and (inst.legs != 1 or not inst.previous):
            raise NotImplementedError("in_season mode needs a single leg and a previous_schedule")
        self.inst = inst
        self.explain = explain
        self.m = cp_model.CpModel()
        self.idx = {t: k for k, t in enumerate(inst.teams)}
        self.L = inst.rounds_per_leg
        self.lits: dict[str, cp_model.IntVar] = {}

        T, A = range(inst.n), range(1, self.L + 1)
        self.x = {(i, j, r): self.m.new_bool_var(f"x_{i}_{j}_{r}") for i in T for j in T if i != j for r in A}
        self.h = {(i, r): self.m.new_bool_var(f"h_{i}_{r}") for i in T for r in A}
        for i in T:
            for r in A:
                self.m.add(self.h[i, r] == sum(self.x[i, j, r] for j in T if j != i))
        self.byes = inst.has_byes
        self.a = {}
        if self.byes:
            self.a = {(i, r): self.m.new_bool_var(f"a_{i}_{r}") for i in T for r in A}
            for i in T:
                for r in A:
                    self.m.add(self.a[i, r] == sum(self.x[j, i, r] for j in T if j != i))

        self._add_round_robin()
        self._add_max_streak()
        self._add_conditions()
        self.cost: Any = None
        if inst.mode == "in_season":
            self._add_in_season(objective and not explain)
        elif objective and not explain:
            self._add_objective()

    def X(self, i: int, j: int, r: int):
        return self.x[i, j, r] if r <= self.L else self.x[j, i, r - self.L]

    def home(self, i: int, r: int):
        if r <= self.L:
            return self.h[i, r]
        return self.a[i, r - self.L] if self.byes else self.h[i, r - self.L].Not()

    def away(self, i: int, r: int):
        if not self.byes:
            return self.home(i, r).Not()
        return self.a[i, r] if r <= self.L else self.h[i, r - self.L]

    def meet(self, a: int, b: int, r: int):
        return self.X(a, b, r) + self.X(b, a, r)

    def _enf(self, cid: str) -> list:
        if not self.explain:
            return []
        if cid not in self.lits:
            self.lits[cid] = self.m.new_bool_var(f"on_{cid}")
        return [self.lits[cid]]

    def _add_round_robin(self) -> None:
        T, A = range(self.inst.n), range(1, self.L + 1)
        for i, j in combinations(T, 2):
            self.m.add_exactly_one([self.x[i, j, r] for r in A] + [self.x[j, i, r] for r in A])
        for i in T:
            for r in A:
                lits = [self.x[i, j, r] for j in T if j != i] + [self.x[j, i, r] for j in T if j != i]
                if self.byes:
                    self.m.add_at_most_one(lits)
                else:
                    self.m.add_exactly_one(lits)
        if self.byes:
            half = (self.inst.n - 1) // 2
            self.bye = {(i, r): self.m.new_bool_var(f"bye_{i}_{r}") for i in T for r in A}
            for i in T:
                for r in A:
                    self.m.add_exactly_one([self.h[i, r], self.a[i, r], self.bye[i, r]])
                self.m.add_exactly_one([self.bye[i, r] for r in A])
            for r in A:
                self.m.add_exactly_one([self.bye[i, r] for i in T])
                self.m.add(sum(self.h[i, r] for i in T) == half)
                self.m.add(sum(self.a[i, r] for i in T) == half)

    def _add_max_streak(self) -> None:
        k = self.inst.max_streak
        R = list(self.inst.rounds)
        for i in range(self.inst.n):
            for s in range(len(R) - k):
                window = [self.home(i, r) for r in R[s : s + k + 1]]
                self.m.add(sum(window) <= k)
                away = [self.away(i, r) for r in R[s : s + k + 1]]
                self.m.add(sum(away) <= k)

    def _add_conditions(self) -> None:
        inst = self.inst
        for p in inst.tv_picks:
            self._add_tv_pick(p)
        for s in inst.security_pairs:
            self._add_security_group(s.id, s.teams, 1)
        for g in inst.security_groups:
            self._add_security_group(g.id, g.teams, g.max_home)
        for z in inst.home_forbidden:
            self._add_home_fixed(z, at_home=False)
        for z in inst.home_required:
            self._add_home_fixed(z, at_home=True)
        for f in inst.forbidden_match:
            self._add_forbidden_match(f)
        for sep in inst.separated_matches:
            self._add_separated(sep)

    def _round_ok(self, r: int, cid: str) -> bool:
        if r in self.inst.rounds:
            return True
        self.m.add_bool_or([]).only_enforce_if(self._enf(cid))
        return False

    def _add_tv_pick(self, p) -> None:
        enf = self._enf(p.id)
        if not self._round_ok(p.round, p.id):
            return
        a, b = (self.idx[t] for t in p.teams)
        if p.home is None:
            self.m.add(self.meet(a, b, p.round) == 1).only_enforce_if(enf)
        else:
            h = self.idx[p.home]
            g = b if h == a else a
            self.m.add_bool_and([self.X(h, g, p.round)]).only_enforce_if(enf)

    def _add_security_group(self, cid: str, teams, max_home: int) -> None:
        enf = self._enf(cid)
        ids = [self.idx[t] for t in teams]
        for r in self.inst.rounds:
            self.m.add(sum(self.home(i, r) for i in ids) <= max_home).only_enforce_if(enf)

    def _add_home_fixed(self, z, at_home: bool) -> None:
        enf = self._enf(z.id)
        i = self.idx[z.team]
        for r in z.rounds:
            if self._round_ok(r, z.id):
                lit = self.home(i, r)
                self.m.add_bool_and([lit if at_home else lit.Not()]).only_enforce_if(enf)

    def _add_forbidden_match(self, f) -> None:
        enf = self._enf(f.id)
        a, b = (self.idx[t] for t in f.teams)
        for r in f.rounds:
            if r in self.inst.rounds:
                self.m.add(self.meet(a, b, r) == 0).only_enforce_if(enf)

    def _add_separated(self, s) -> None:
        enf = self._enf(s.id)
        (a, b), (c, d) = ((self.idx[u], self.idx[v]) for u, v in s.matches)
        R = self.inst.rounds
        for r1 in R:
            for r2 in R:
                if abs(r1 - r2) < s.min_gap:
                    self.m.add(self.meet(a, b, r1) + self.meet(c, d, r2) <= 1).only_enforce_if(enf)

    def _add_in_season(self, objective: bool) -> None:
        idx, played = self.idx, self.inst.played_rounds
        unchanged = []
        for r, h, a in self.inst.previous:
            if not 1 <= r <= self.L or h not in idx or a not in idx:
                continue
            lit = self.x[idx[h], idx[a], r]
            if r <= played:
                self.m.add(lit == 1)
            else:
                unchanged.append(lit)
                self.m.add_hint(lit, 1)
        if objective:
            cost = len(unchanged) - sum(unchanged)
            self.cost = cost
            self.m.minimize(cost)

    def changes(self, matches: list[Match]) -> int:
        new = {(m.round, m.home, m.away) for m in matches}
        return sum(1 for p in self.inst.previous if p not in new)

    def _add_objective(self) -> None:
        cost = quality_cost(self.m, self.inst, self.home, self.L, self.away)
        if cost is not None:
            self.cost = cost
            self.m.minimize(cost)

    def solve(self, time_limit: float = 8.0, workers: int = 2, first_solution: bool = False) -> SolveResult:
        solver = cp_model.CpSolver()
        solver.parameters.max_time_in_seconds = time_limit
        solver.parameters.num_workers = workers
        solver.parameters.stop_after_first_solution = first_solution
        status = solver.solve(self.m)

        if status in (cp_model.OPTIMAL, cp_model.FEASIBLE):
            matches = self.extract(solver)
            return SolveResult(
                FEASIBLE,
                matches,
                count_breaks(self.inst, matches),
                optimal=status == cp_model.OPTIMAL,
                wall_time=solver.wall_time,
            )
        if status == cp_model.INFEASIBLE:
            return SolveResult(INFEASIBLE_PROVEN, wall_time=solver.wall_time)
        return SolveResult(UNKNOWN, wall_time=solver.wall_time)

    def extract(self, solver: cp_model.CpSolver) -> list[Match]:
        teams = self.inst.teams
        matches = []
        for (i, j, r), v in self.x.items():
            if solver.boolean_value(v):
                matches.append(Match(r, teams[i], teams[j]))
                if self.inst.legs == 2:
                    matches.append(Match(r + self.L, teams[j], teams[i]))
        matches.sort(key=lambda m: (m.round, m.home))
        return matches


def solve_instance(inst: Instance, time_limit: float = 8.0, workers: int = 2) -> SolveResult:
    return ScheduleModel(inst).solve(time_limit=time_limit, workers=workers)
