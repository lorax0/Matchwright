"""A club withdrawing mid-season: reschedule the remaining games with as few changes as possible."""

from __future__ import annotations

import threading
import time
from collections.abc import Callable
from typing import Any

from ortools.sat.python import cp_model

from matchwright.validate import InvalidInput, is_int, validate

Game = tuple[int, str, str]


class Withdrawal:
    def __init__(self, data: dict[str, Any]):
        validate(data)
        self.data = data
        self.club = data["withdrawn"]
        self.teams = list(data["teams"])
        if self.club not in self.teams:
            raise InvalidInput(f"withdrawn: unknown team {self.club}")
        if data.get("mode") != "in_season" or not data.get("previous_schedule"):
            raise InvalidInput("withdrawn: needs mode in_season and previous_schedule")
        if data.get("legs", 1) != 1:
            raise InvalidInput("withdrawn: only one leg (the pairs of a single round robin)")
        self.played = data.get("played_rounds", 0)
        if not is_int(self.played) or self.played < 0:
            raise InvalidInput("withdrawn: played_rounds must be an integer >= 0")
        prev = [(int(g["round"]), g["home"], g["away"]) for g in data["previous_schedule"]]
        self.R = max(r for r, _, _ in prev)
        self.fixed = [g for g in prev if g[0] <= self.played]
        self.future = [g for g in prev if g[0] > self.played and self.club not in g[1:]]
        self.rounds = range(self.played + 1, self.R + 1)
        self.active = [t for t in self.teams if t != self.club]
        self.picks = list(data.get("tv_picks", [])) + list(data.get("new_tv_picks", []))

    def build(self) -> None:
        m = self.m = cp_model.CpModel()
        self.x: dict[tuple[str, str, int], cp_model.IntVar] = {}
        for _, a, b in self.future:
            for r in self.rounds:
                for h, g in ((a, b), (b, a)):
                    self.x[h, g, r] = m.new_bool_var(f"x_{h}_{g}_{r}")
            m.add_exactly_one(self.x[h, g, r] for r in self.rounds for h, g in ((a, b), (b, a)))

        self.home_lits: dict[tuple[str, int], list] = {}
        self.away_lits: dict[tuple[str, int], list] = {}
        for (h, g, r), v in self.x.items():
            self.home_lits.setdefault((h, r), []).append(v)
            self.away_lits.setdefault((g, r), []).append(v)
        for t in self.active:
            for r in self.rounds:
                m.add(sum(self.home_lits.get((t, r), [])) + sum(self.away_lits.get((t, r), [])) <= 1)

        self._add_picks()
        self._add_forbidden()
        self._add_security()
        self._add_separated()
        self._add_streaks()
        prev = {frozenset((h, g)): (r, h, g) for r, h, g in self.future}
        self.kept = [self.x[h, g, r] for r, h, g in prev.values()]
        m.maximize(sum(self.kept))

    def home(self, t: str, r: int):
        if r <= self.played:
            return int(any(gr == r and h == t for gr, h, _ in self.fixed))
        return sum(self.home_lits.get((t, r), []))

    def away(self, t: str, r: int):
        if r <= self.played:
            return int(any(gr == r and g == t for gr, _, g in self.fixed))
        return sum(self.away_lits.get((t, r), []))

    def meet(self, a: str, b: str, r: int):
        if r <= self.played:
            return int(any(gr == r and {h, g} == {a, b} for gr, h, g in self.fixed))
        return self.x.get((a, b, r), 0) + self.x.get((b, a, r), 0)

    def _add_picks(self) -> None:
        for p in self.picks:
            a, b = p["teams"]
            r = int(p["round"])
            if self.club in (a, b) and r > self.played:
                raise InvalidInput(f"{p['id']}: match of the withdrawn club {self.club}")
            self.m.add(self.meet(a, b, r) == 1)
            if p.get("home"):
                guest = b if p["home"] == a else a
                self.m.add(
                    self.x.get((p["home"], guest, r), 0) == 1 if r > self.played else self.home(p["home"], r) == 1
                )

    def _add_forbidden(self) -> None:
        for z in self.data.get("home_forbidden", []):
            for r in z["rounds"]:
                if z["team"] != self.club and r in self.rounds:
                    self.m.add(self.home(z["team"], r) == 0)

    def _add_security(self) -> None:
        groups = [(p["teams"], 1) for p in self.data.get("security_pairs", [])]
        groups += [(g["teams"], int(g.get("max_home", 1))) for g in self.data.get("security_groups", [])]
        for members, limit in groups:
            for r in self.rounds:
                self.m.add(sum(self.home(t, r) for t in members if t != self.club) <= limit)

    def _add_separated(self) -> None:
        for s in self.data.get("separated_matches", []):
            (a, b), (c, d) = s["matches"]
            for r1 in range(1, self.R + 1):
                for r2 in range(1, self.R + 1):
                    if abs(r1 - r2) < int(s["min_gap"]) and (r1 in self.rounds or r2 in self.rounds):
                        self.m.add(self.meet(a, b, r1) + self.meet(c, d, r2) <= 1)

    def _add_streaks(self) -> None:
        k = int(self.data.get("max_streak", 3))
        for t in self.active:
            for start in range(max(1, self.played - k + 1), self.R - k + 1):
                window = range(start, start + k + 1)
                self.m.add(sum(self.home(t, r) for r in window) <= k)
                self.m.add(sum(self.away(t, r) for r in window) <= k)

    def extract(self, value: Callable) -> list[Game]:
        new = [(r, h, g) for (h, g, r), v in self.x.items() if value(v)]
        return sorted(self.fixed + new)

    def changes(self, games: list[Game]) -> int:
        old = {frozenset((h, g)): (r, h) for r, h, g in self.future}
        return sum(old[frozenset((h, g))] != (r, h) for r, h, g in games if r > self.played)


def solve_withdrawal(
    data: dict[str, Any], time_limit: float, workers: int, on_improve: Callable[[dict], None] | None = None
) -> dict:
    w = Withdrawal(data)
    w.build()
    best: dict = {}
    lock = threading.Lock()
    start = time.monotonic()

    class Callback(cp_model.CpSolverSolutionCallback):
        def on_solution_callback(self) -> None:
            games = w.extract(self.boolean_value)
            out = {
                "status": "FEASIBLE",
                "matches": [{"round": r, "home": h, "away": g} for r, h, g in games],
                "penalties": {"changes": w.changes(games)},
            }
            with lock:
                best.clear()
                best.update(out)
            if on_improve:
                on_improve(out)

    solver = cp_model.CpSolver()
    solver.parameters.max_time_in_seconds = time_limit
    solver.parameters.num_workers = workers
    status = solver.solve(w.m, Callback())
    elapsed = round(time.monotonic() - start, 2)
    if best:
        best["_meta"] = {"time": elapsed, "optimal": status == cp_model.OPTIMAL}
        return best
    if status == cp_model.INFEASIBLE:
        return {"status": "INFEASIBLE_PROVEN"}
    return {"status": "UNKNOWN"}
