"""Mid-season repair: large neighbourhood search over rounds.

Each step frees a few rounds (those broken by the new conditions, those already changed
and a few random ones) and pins the rest to the previous schedule.
"""

from __future__ import annotations

import logging
import random
import threading
from collections import defaultdict
from collections.abc import Callable

from ortools.sat.python import cp_model

from matchwright.check import violations
from matchwright.instance import Instance
from matchwright.result import FEASIBLE, Match, SolveResult
from matchwright.scheduling.model import ScheduleModel

log = logging.getLogger(__name__)

SLICE = 1.5
K_MIN, K_MAX = 2, 5
BYE_WEIGHT = 6.0
DROP = 0.5
THREADS = 2
GIVE_UP = 0.5
BIG_LEAGUE = 20

Key = tuple[int, str, str]


def conflict_rounds(inst: Instance) -> set[int]:
    venue: dict[tuple[str, int], str] = {}
    meet: dict[frozenset, list[int]] = defaultdict(list)
    for r, h, a in inst.previous:
        venue[h, r], venue[a, r] = "H", "A"
        meet[frozenset((h, a))].append(r)

    def at_home(team: str, r: int) -> bool:
        return venue.get((team, r)) == "H"

    out: set[int] = set()
    for p in inst.tv_picks:
        rounds = meet.get(frozenset(p.teams), [])
        if p.round not in rounds or (p.home is not None and not at_home(p.home, p.round)):
            out |= {p.round, *rounds}
    for z in inst.home_forbidden:
        out |= {r for r in z.rounds if at_home(z.team, r)}
    for z in inst.home_required:
        out |= {r for r in z.rounds if not at_home(z.team, r)}
    for f in inst.forbidden_match:
        out |= {r for r in f.rounds if r in meet.get(frozenset(f.teams), [])}

    groups: list[tuple[tuple[str, ...], int]] = [(s.teams, 1) for s in inst.security_pairs]
    groups += [(g.teams, g.max_home) for g in inst.security_groups]
    for members, limit in groups:
        for r in inst.rounds:
            if sum(at_home(t, r) for t in members) > limit:
                out.add(r)

    for s in inst.separated_matches:
        for r1 in meet.get(frozenset(s.matches[0]), []):
            for r2 in meet.get(frozenset(s.matches[1]), []):
                if abs(r1 - r2) < s.min_gap:
                    out |= {r1, r2}
    return {r for r in out if inst.played_rounds < r <= inst.rounds_per_leg}


class RepairSearch:
    def __init__(self, inst: Instance, left: Callable[[], float], on_improve: Callable[[SolveResult], None] | None):
        self.inst, self.left, self.on_improve = inst, left, on_improve
        self.sm = ScheduleModel(inst)
        idx, played, L = self.sm.idx, inst.played_rounds, self.sm.L
        self.lits: dict[Key, cp_model.IntVar] = {
            (r, h, a): self.sm.x[idx[h], idx[a], r] for r, h, a in inst.previous if played < r <= L
        }
        self.free = list(range(played + 1, L + 1))
        self.core = conflict_rounds(inst) or set(self.free[:2])
        self.bye_round = self._bye_rounds()
        self.picked = {t for p in inst.tv_picks for t in p.teams}

        self.lock = threading.Lock()
        self.best: SolveResult | None = None
        self.k = K_MIN
        self.optimal = False
        self.give_up_at = left() * (1 - GIVE_UP)
        log.debug(f"core rounds {sorted(self.core)}, {len(self.free)} free rounds")

    def _bye_rounds(self) -> dict[str, int]:
        plays: dict[int, set[str]] = defaultdict(set)
        for r, h, a in self.inst.previous:
            plays[r] |= {h, a}
        return {t: r for r in self.free for t in set(self.inst.teams) - plays[r]}

    def changed(self, matches: list[Match]) -> tuple[set[int], set[str]]:
        new = {(m.round, m.home, m.away) for m in matches}
        lost = [key for key in self.lits if key not in new]
        return {r for r, _, _ in lost}, {t for _, h, a in lost for t in (h, a)}

    def neighbourhood(self, rnd: random.Random) -> set[int]:
        S = set(self.core)
        involved = {
            t for r, h, a in self.lits if r in self.core and (h in self.picked or a in self.picked) for t in (h, a)
        }
        if self.best is not None:
            rounds, teams = self.changed(self.best.matches)
            if rnd.random() < DROP:
                rounds = {r for r in rounds if rnd.random() < 0.5}
            S |= rounds
            involved |= teams
        favoured = {self.bye_round[t] for t in involved if t in self.bye_round}
        others = [r for r in self.free if r not in S]
        for _ in range(min(self.k, len(others))):
            weights = [BYE_WEIGHT if x in favoured else 1.0 for x in others]
            r = rnd.choices(others, weights=weights)[0]
            S.add(r)
            others.remove(r)
        return S

    def offer(self, matches: list[Match], tag: str) -> None:
        cost = self.sm.changes(matches)
        with self.lock:
            if self.best is not None and self.best.changes is not None and cost >= self.best.changes:
                return
            bad = violations(self.inst, matches)
            if bad:
                log.warning(f"repair: rejected schedule ({tag}): {bad[:3]}")
                return
            self.best = SolveResult(FEASIBLE, matches, changes=cost)
            log.debug(f"{tag}: {cost} changes, {self.left():.1f}s left")
            if self.on_improve:
                self.on_improve(self.best)

    def sub_model(self, S: set[int], best: SolveResult | None) -> cp_model.CpModel:
        m = self.sm.m.clone()
        for (r, _, _), lit in self.lits.items():
            if r not in S:
                m.add(lit == 1)
        if best is not None and best.changes is not None:
            m.add(self.sm.cost <= best.changes - 1)
            m.clear_hints()
            kept = {(x.round, x.home, x.away) for x in best.matches}
            for key, lit in self.lits.items():
                m.add_hint(lit, 1 if key in kept else 0)
        return m

    def step(self, rnd: random.Random, seed: int) -> None:
        with self.lock:
            S = self.neighbourhood(rnd)
            best = self.best
        solver = cp_model.CpSolver()
        solver.parameters.max_time_in_seconds = max(0.05, min(SLICE, self.left()))
        solver.parameters.num_workers = 1
        solver.parameters.random_seed = seed
        if self.inst.n >= BIG_LEAGUE and len(S) < len(self.free):
            solver.parameters.cp_model_presolve = False
        status = solver.solve(self.sub_model(S, best))
        if status in (cp_model.OPTIMAL, cp_model.FEASIBLE):
            self.offer(self.sm.extract(solver), f"S={len(S)}")
        closed = status in (cp_model.OPTIMAL, cp_model.INFEASIBLE)
        with self.lock:
            if closed and len(S) == len(self.free) and self.best is not None:
                self.optimal = True
            self.k = min(K_MAX, self.k + 1) if closed else max(K_MIN, self.k - 1)

    def worker(self, seed: int) -> None:
        rnd = random.Random(seed)
        while self.left() > 0.3 and not self.optimal:
            if self.best is None and self.left() < self.give_up_at:
                return
            self.step(rnd, seed)

    def solve(self) -> SolveResult | None:
        threads = [threading.Thread(target=self.worker, args=(seed,)) for seed in range(1, THREADS + 1)]
        for t in threads:
            t.start()
        for t in threads:
            t.join()
        if self.best is None:
            return None
        self.best.optimal = self.optimal
        return self.best


def solve_repair(
    inst: Instance, left: Callable[[], float], on_improve: Callable[[SolveResult], None] | None
) -> SolveResult | None:
    previous = [Match(r, h, a) for r, h, a in inst.previous]
    if not violations(inst, previous):
        res = SolveResult(FEASIBLE, previous, changes=0, optimal=True)
        if on_improve:
            on_improve(res)
        return res
    return RepairSearch(inst, left, on_improve).solve()
