"""Home-away pattern model: phase one of the two-phase method."""

from __future__ import annotations

from itertools import combinations

from ortools.sat.python import cp_model

from matchwright.instance import Instance
from matchwright.scheduling.quality import quality_cost


class HapModel:
    def __init__(self, inst: Instance):
        self.inst = inst
        self.m = cp_model.CpModel()
        self.L = L = inst.rounds_per_leg
        n, T, A = inst.n, range(inst.n), range(1, L + 1)
        idx = {t: k for k, t in enumerate(inst.teams)}
        self.h = {(i, r): self.m.new_bool_var(f"h_{i}_{r}") for i in T for r in A}
        m = self.m

        for r in A:
            m.add(sum(self.h[i, r] for i in T) == n // 2)
        self._add_meeting_conditions(idx)

        R = list(inst.rounds)
        k = inst.max_streak
        for i in T:
            for s in range(len(R) - k):
                window = [self.home(i, r) for r in R[s : s + k + 1]]
                m.add(sum(window) <= k)
                m.add(sum(window) >= 1)
        for p in inst.tv_picks:
            if p.round not in inst.rounds:
                m.add_bool_or([])
                continue
            a, b = (idx[t] for t in p.teams)
            if p.home is None:
                m.add(self.home(a, p.round) + self.home(b, p.round) == 1)
            else:
                hh = idx[p.home]
                g = b if hh == a else a
                m.add_bool_and([self.home(hh, p.round), self.home(g, p.round).Not()])
        groups: list[tuple[tuple[str, ...], int]] = [(s.teams, 1) for s in inst.security_pairs]
        groups += [(g.teams, g.max_home) for g in inst.security_groups]
        for teams, max_home in groups:
            ids = [idx[t] for t in teams]
            for r in R:
                m.add(sum(self.home(i, r) for i in ids) <= max_home)
        for z, at_home in [(z, False) for z in inst.home_forbidden] + [(z, True) for z in inst.home_required]:
            for r in z.rounds:
                if r not in inst.rounds:
                    m.add_bool_or([])
                    continue
                lit = self.home(idx[z.team], r)
                m.add_bool_and([lit if at_home else lit.Not()])

        self.cost = quality_cost(m, inst, self.home, L)
        if self.cost is not None:
            m.minimize(self.cost)

    def _autumn(self, r: int) -> int:
        return (r - 1) % self.L + 1

    def _add_meeting_conditions(self, idx: dict[str, int]) -> None:
        inst, m, L = self.inst, self.m, self.L
        T, A = range(inst.n), range(1, L + 1)
        tv_round: dict[frozenset, int] = {}
        busy: dict[int, set[int]] = {i: set() for i in T}
        for p in inst.tv_picks:
            if p.round in inst.rounds:
                a, b = (idx[t] for t in p.teams)
                r = self._autumn(p.round)
                tv_round[frozenset((a, b))] = r
                busy[a].add(r)
                busy[b].add(r)
        banned: dict[frozenset, set[int]] = {}
        for f in inst.forbidden_match:
            key = frozenset(idx[t] for t in f.teams)
            banned.setdefault(key, set()).update(self._autumn(r) for r in f.rounds if r in inst.rounds)

        self.can: dict[tuple[int, int, int], object] = {}
        for i, j in combinations(T, 2):
            key = frozenset((i, j))
            lits = []
            for r in A:
                if key in tv_round:
                    ok = r == tv_round[key]
                else:
                    ok = r not in busy[i] and r not in busy[j] and r not in banned.get(key, ())
                if not ok:
                    continue
                c = m.new_bool_var(f"can_{i}_{j}_{r}")
                m.add_bool_or([self.h[i, r], self.h[j, r]]).only_enforce_if(c)
                m.add_bool_or([self.h[i, r].Not(), self.h[j, r].Not()]).only_enforce_if(c)
                self.can[i, j, r] = c
                lits.append(c)
            m.add_bool_or(lits)

    def home(self, i: int, r: int):
        return self.h[i, r] if r <= self.L else self.h[i, r - self.L].Not()

    def bound_cost(self, below: int) -> None:
        self.m.add(self.cost <= below - 1)

    def add_nogood(self, fixed: dict[tuple[int, int], bool]) -> None:
        self.m.add_bool_or([self.h[k].Not() if v else self.h[k] for k, v in fixed.items()])

    def solve(self, time_limit: float, workers: int, hint: dict | None = None):
        self.m.clear_hints()
        for k, v in (hint or {}).items():
            self.m.add_hint(self.h[k], v)
        solver = cp_model.CpSolver()
        solver.parameters.max_time_in_seconds = max(0.05, time_limit)
        solver.parameters.num_workers = workers
        status = solver.solve(self.m)
        if status in (cp_model.OPTIMAL, cp_model.FEASIBLE):
            pattern = {k: solver.boolean_value(v) for k, v in self.h.items()}
            return status, pattern, int(solver.objective_value)
        return status, None, None
