"""Randomised end-to-end testing of the solver against an independent CP-SAT oracle.

Every case is generated from a seed, solved by the CLI in a subprocess, and checked:
schedules by the rule checker, infeasibility and conflict minimality by a separate model,
and small instances for optimality.

    python scripts/fuzz.py --seeds 0 50 --jobs 4 --time 8
"""

from __future__ import annotations

import argparse
import json
import random
import subprocess
import sys
import tempfile
import time
from concurrent.futures import ThreadPoolExecutor
from itertools import combinations
from pathlib import Path

from ortools.sat.python import cp_model

from matchwright.check import violations
from matchwright.extras.config import extras_violations
from matchwright.instance import InvalidInput, parse_instance
from matchwright.result import Match
from matchwright.validate import validate as validate_input

CORE = Path(__file__).resolve().parents[1]


def input_problem(d: dict) -> str | None:
    try:
        validate_input(d)
    except (InvalidInput, KeyError, TypeError, ValueError, AttributeError, IndexError) as e:
        return str(e)
    return None


def schedule_errors(d: dict, res: dict) -> list[str]:
    inst = parse_instance(d)
    return violations(inst, [Match(m["round"], m["home"], m["away"]) for m in res.get("matches") or []])


CATEGORIES = ["base", "odd", "in_season", "withdrawn", "extras", "invalid"]
NAMES = [
    "Legia",
    "Lech",
    "Wisla",
    "Cracovia",
    "Jagiellonia",
    "Pogon",
    "Gornik",
    "Rakow",
    "Slask",
    "Zaglebie",
    "Piast",
    "Korona",
    "Widzew",
    "Motor",
    "Stal",
    "Arka",
    "Radomiak",
    "Puszcza",
    "Odra",
    "Resovia",
    "Wigry",
    "Miedz",
    "Warta",
    "Znicz",
    "Termalica",
    "Polonia",
]


def conditions(rng: random.Random, teams: list[str], R: int, density: float) -> dict:
    def k(base: float) -> int:
        return int(rng.random() * base * density + 0.5)

    def pair() -> list[str]:
        return rng.sample(teams, 2)

    def rounds(m: int = 3) -> list[int]:
        return sorted(rng.sample(range(1, R + 1), rng.randint(1, min(m, R))))

    d: dict = {
        "tv_picks": [],
        "security_pairs": [],
        "home_forbidden": [],
        "home_required": [],
        "forbidden_match": [],
        "separated_matches": [],
        "security_groups": [],
    }
    used = set()
    for i in range(k(R / 2)):
        p = pair()
        if frozenset(p) in used:
            continue
        used.add(frozenset(p))
        tv = {"id": f"TV{i}", "round": rng.randint(1, R), "teams": p}
        if rng.random() < 0.7:
            tv["home"] = rng.choice(p)
        d["tv_picks"].append(tv)
    for i in range(k(len(teams) / 4)):
        d["security_pairs"].append({"id": f"B{i}", "teams": pair()})
    for i in range(k(2)):
        size = rng.randint(3, min(5, len(teams))) if len(teams) >= 3 else 2
        g = rng.sample(teams, size)
        d["security_groups"].append({"id": f"G{i}", "teams": g, "max_home": rng.randint(1, size - 1)})
    for i in range(k(3)):
        d["home_forbidden"].append({"id": f"Z{i}", "team": rng.choice(teams), "rounds": rounds()})
    for i in range(k(2)):
        d["home_required"].append({"id": f"W{i}", "team": rng.choice(teams), "rounds": rounds(2)})
    for i in range(k(2)):
        d["forbidden_match"].append({"id": f"F{i}", "teams": pair(), "rounds": rounds()})
    for i in range(k(1.5)):
        d["separated_matches"].append(
            {"id": f"R{i}", "matches": [pair(), pair()], "min_gap": rng.randint(1, max(1, min(6, R - 1)))}
        )
    return {key: v for key, v in d.items() if v or rng.random() < 0.3}


def objectives(rng: random.Random) -> list[str]:
    pool = ["breaks", "breaks", "edge_breaks", "team_breaks", "half_balance"]
    return sorted(set(rng.sample(pool, rng.choice([0, 0, 1, 1, 2, 3]))))


def gen_base(rng: random.Random) -> dict:
    n = rng.choice([2, 4, 4, 6, 6, 8, 8, 8, 10, 12, 16, 20])
    legs = rng.choice([1, 1, 2])
    teams = rng.sample(NAMES, n)
    R = legs * (n - 1)
    d = {"teams": teams, "legs": legs, "max_streak": rng.choice([3, 3, 3, 2, 4, 1]), "objectives": objectives(rng)}
    d |= conditions(rng, teams, R, rng.choice([0.1, 0.4, 0.8, 1.5]))
    if "team_breaks" in d["objectives"] or rng.random() < 0.1:
        d["max_breaks_per_team"] = rng.randint(0, 3)
    return d


def gen_odd(rng: random.Random) -> dict:
    n = rng.choice([3, 5, 7, 7, 9, 11])
    legs = rng.choice([1, 2])
    teams = rng.sample(NAMES, n)
    d = {
        "teams": teams,
        "legs": legs,
        "allow_byes": rng.random() < 0.85,
        "max_streak": rng.choice([3, 2, 1]),
        "objectives": rng.choice([[], ["breaks"]]),
    }
    d |= conditions(rng, teams, legs * n, rng.choice([0.1, 0.5, 1.0]))
    return d


def previous_schedule(teams: list[str], legs: int, byes: bool, seed: int) -> list[dict] | None:
    sol = Oracle({"teams": teams, "legs": legs, "allow_byes": byes, "max_streak": 3}).solve(5, seed=seed)
    return None if sol is None else [{"round": r, "home": h, "away": a} for r, h, a in sol]


def gen_in_season(rng: random.Random) -> dict:
    n = rng.choice([4, 6, 8, 8, 10, 12, 16, 7, 9])
    legs = rng.choice([1, 1, 2])
    byes = n % 2 == 1
    teams = rng.sample(NAMES, n)
    prev = previous_schedule(teams, legs, byes, rng.randint(0, 999))
    R = legs * (n if byes else n - 1)
    played = rng.choice([0, 1, R // 3, R // 2, R - 2, R - 1, R])
    d = {
        "teams": teams,
        "legs": legs,
        "allow_byes": byes,
        "max_streak": 3,
        "mode": "in_season",
        "previous_schedule": prev,
        "played_rounds": played,
    }
    new = []
    for i in range(rng.choice([0, 1, 1, 2, 3])):
        p = rng.sample(teams, 2)
        r = rng.randint(min(played + 1, R), R)
        pick = {"id": f"TV9{i}", "round": r, "teams": p}
        if rng.random() < 0.6:
            pick["home"] = rng.choice(p)
        new.append(pick)
    d["new_tv_picks"] = new
    if rng.random() < 0.5:
        d["home_forbidden"] = [{"id": "Z99", "team": rng.choice(teams), "rounds": [rng.randint(min(played + 1, R), R)]}]
    return d


def gen_withdrawn(rng: random.Random) -> dict:
    d = gen_in_season(rng)
    d["withdrawn"] = rng.choice(d["teams"])
    return d


def gen_extras(rng: random.Random) -> dict:
    n = rng.choice([4, 6, 8, 8, 10, 12, 16])
    legs = rng.choice([1, 2])
    teams = rng.sample(NAMES, n)
    R = legs * (n - 1)
    d = {"teams": teams, "legs": legs, "objectives": rng.choice([["breaks"], []])}
    if rng.random() < 0.5:
        d["strict_referees"] = True
    d |= conditions(rng, teams, R, rng.choice([0.1, 0.4]))
    if rng.random() < 0.7:
        d["hot_clubs"] = rng.sample(teams, rng.randint(2, min(4, n)))
        d["hot_rounds"] = sorted(rng.sample(range(1, R + 1), rng.randint(1, min(4, R))))
    if rng.random() < 0.4:
        d["hot_holidays"] = [rng.randint(1, R), {"round": rng.randint(1, R), "name": "Holiday"}]
    if rng.random() < 0.6:
        cities = [
            "Warszawa",
            "Krakow",
            "Poznan",
            "Gdansk",
            "Suwalki",
            "Zgorzelec",
            "Lublin",
            "Wroclaw",
            "Szczecin",
            "Rzeszow",
            "Bialystok",
            "Katowice",
        ]
        need = n // 2 + rng.choice([-1, 0, 1, 2, 4])
        d["referees"] = [
            {
                "id": f"S{i}",
                "city": rng.choice(cities),
                **({"unavailable_rounds": [rng.randint(1, R)]} if rng.random() < 0.3 else {}),
            }
            for i in range(max(1, need))
        ]
    if rng.random() < 0.6:
        d["allowed_times"] = rng.choice(
            [["12:30", "15:00", "17:30", "20:00"], ["13:00", "15:30"], ["12:00", "18:00", "20:30"]]
        )
        d["unlit_stadiums"] = rng.sample(teams, rng.randint(0, n // 2))
        d["season_start"] = rng.choice(["2026-07-24", "2026-10-31", "2026-11-28", "2027-02-20"])
        if rng.random() < 0.3:
            d["max_same_kickoff"] = rng.choice([1, 2, 3])
    d["team_cities"] = {t: rng.choice(["Warszawa", "Krakow", "Suwalki", "Zgorzelec", "Gdansk"]) for t in teams}
    return d


def gen_invalid(rng: random.Random) -> dict:
    d = gen_base(rng) if rng.random() < 0.7 else gen_odd(rng)
    teams, R = d["teams"], 2 * len(d["teams"])
    mutations = [
        lambda: d.update(teams=[]),
        lambda: d.update(teams=[teams[0]]),
        lambda: d.update(teams=[*teams, teams[0]]),
        lambda: d.update(teams=[*teams[:-1], ""]),
        lambda: d.update(teams=[*teams[:-1], 42]),
        lambda: d.update(teams=[*teams[:-1], "Łódź Widzew 1910 ✓"]),
        lambda: d.pop("teams"),
        lambda: d.update(legs=3),
        lambda: d.update(legs=0),
        lambda: d.update(legs="2"),
        lambda: d.update(legs=True),
        lambda: d.update(legs=1.0),
        lambda: d.update(max_streak=0),
        lambda: d.update(max_streak=-1),
        lambda: d.update(max_streak="3"),
        lambda: d.update(max_streak=None),
        lambda: d.update(allow_byes="yes"),
        lambda: d.update(objectives="breaks"),
        lambda: d.update(objectives=["fewest_breaks"]),
        lambda: d.update(objectives=[5]),
        lambda: d.update(mode="in_season"),
        lambda: d.update(mode="cup"),
        lambda: d.update(tv_picks=[{"id": "T", "round": R + 5, "teams": teams[:2]}]),
        lambda: d.update(tv_picks=[{"id": "T", "round": 0, "teams": teams[:2]}]),
        lambda: d.update(tv_picks=[{"id": "T", "round": 1.5, "teams": teams[:2]}]),
        lambda: d.update(tv_picks=[{"id": "T", "round": "1", "teams": teams[:2]}]),
        lambda: d.update(tv_picks=[{"id": "T", "round": 1, "teams": [teams[0], teams[0]]}]),
        lambda: d.update(tv_picks=[{"id": "T", "round": 1, "teams": teams[:3]}]),
        lambda: d.update(tv_picks=[{"id": "T", "round": 1, "teams": teams[:2], "home": "Nobody"}]),
        lambda: d.update(tv_picks=[{"round": 1, "teams": teams[:2]}]),
        lambda: d.update(
            tv_picks=[{"id": "T", "round": 1, "teams": teams[:2]}, {"id": "T", "round": 2, "teams": teams[1:3]}]
        ),
        lambda: d.update(tv_picks={"id": "T"}),
        lambda: d.update(security_pairs=[{"id": "B", "teams": [teams[0]]}]),
        lambda: d.update(security_pairs=[{"id": "B", "teams": [teams[0], "Nobody"]}]),
        lambda: d.update(security_groups=[{"id": "G", "teams": teams[:3], "max_home": 0}]),
        lambda: d.update(security_groups=[{"id": "G", "teams": teams[:3], "max_home": 5}]),
        lambda: d.update(security_groups=[{"id": "G", "teams": teams[:3]}]),
        lambda: d.update(security_groups=[{"id": "G", "teams": [], "max_home": 1}]),
        lambda: d.update(home_forbidden=[{"id": "Z", "team": teams[0], "rounds": []}]),
        lambda: d.update(home_forbidden=[{"id": "Z", "team": teams[0], "rounds": [R + 9]}]),
        lambda: d.update(home_forbidden=[{"id": "Z", "team": teams[0], "rounds": [1, 1]}]),
        lambda: d.update(home_required=[{"id": "W", "team": "Nobody", "rounds": [1]}]),
        lambda: d.update(forbidden_match=[{"id": "F", "teams": teams[:2], "rounds": [-1]}]),
        lambda: d.update(separated_matches=[{"id": "R", "matches": [teams[:2], teams[2:4]], "min_gap": 0}]),
        lambda: d.update(separated_matches=[{"id": "R", "matches": [teams[:2], teams[:2]], "min_gap": 2}]),
        lambda: d.update(separated_matches=[{"id": "R", "matches": [teams[:2]], "min_gap": 2}]),
        lambda: d.update(max_breaks_per_team=-1),
        lambda: d.update(unknown_field={"x": 1}),
        lambda: d.update(schema_version="9.9"),
    ]
    rng.choice(mutations)()
    return d


GENERATORS = {
    "base": gen_base,
    "odd": gen_odd,
    "in_season": gen_in_season,
    "withdrawn": gen_withdrawn,
    "extras": gen_extras,
    "invalid": gen_invalid,
}


class Oracle:
    def __init__(self, d: dict, drop: frozenset = frozenset()):
        self.d, self.drop = d, drop
        self.teams = [str(t) for t in d["teams"]]
        n = len(self.teams)
        self.legs = int(d.get("legs", 1))
        self.L = n if n % 2 else n - 1
        self.R = self.legs * self.L
        self.k = int(d.get("max_streak", 3))
        m = self.m = cp_model.CpModel()
        self.pairs = [frozenset(p) for p in combinations(self.teams, 2)]
        self.rd = {p: m.new_int_var(1, self.L, "") for p in self.pairs}
        self.host = {p: m.new_bool_var("") for p in self.pairs}
        for t in self.teams:
            m.add_all_different([self.rd[p] for p in self.pairs if t in p])
        self.at = {}
        for p in self.pairs:
            for r in range(1, self.L + 1):
                b = m.new_bool_var("")
                m.add(self.rd[p] == r).only_enforce_if(b)
                m.add(self.rd[p] != r).only_enforce_if(~b)
                self.at[p, r] = b
        self._home = {}
        for t in self.teams:
            for r in range(1, self.R + 1):
                self._home[t, r] = self._venue(t, r, True)
                self._home[t, r, "a"] = self._venue(t, r, False)
        self._rules()

    def first(self, p: frozenset) -> str:
        return min(p)

    def meet(self, a: str, b: str, r: int):
        p = frozenset((a, b))
        return self.at[p, r if r <= self.L else r - self.L]

    def hosts(self, t: str, p: frozenset, r: int):
        first_home = self.host[p] if t == self.first(p) else ~self.host[p]
        return first_home if r <= self.L else ~first_home

    def _venue(self, t: str, r: int, home: bool):
        m, lits = self.m, []
        for p in self.pairs:
            if t in p:
                v = m.new_bool_var("")
                h = self.hosts(t, p, r)
                m.add_bool_and([self.meet(*p, r), h if home else ~h]).only_enforce_if(v)
                m.add_bool_or([~self.meet(*p, r), ~h if home else h, v])
                lits.append(v)
        return sum(lits)

    def home(self, t, r):
        return self._home[t, r]

    def away(self, t, r):
        return self._home[t, r, "a"]

    def on(self, c: dict) -> bool:
        return c.get("id") not in self.drop

    def _rules(self) -> None:
        d, m = self.d, self.m
        for c in list(d.get("tv_picks", [])) + list(d.get("new_tv_picks", [])):
            if self.on(c):
                a, b = c["teams"]
                m.add_bool_or([self.meet(a, b, c["round"])])
                if c.get("home"):
                    m.add_bool_or([self.hosts(c["home"], frozenset((a, b)), c["round"])])
        for c in d.get("security_pairs", []):
            if self.on(c):
                for r in range(1, self.R + 1):
                    m.add(sum(self.home(t, r) for t in c["teams"]) <= 1)
        for c in d.get("security_groups", []):
            if self.on(c):
                for r in range(1, self.R + 1):
                    m.add(sum(self.home(t, r) for t in c["teams"]) <= c["max_home"])
        for c in d.get("home_forbidden", []):
            if self.on(c):
                for r in c["rounds"]:
                    m.add(self.home(c["team"], r) == 0)
        for c in d.get("home_required", []):
            if self.on(c):
                for r in c["rounds"]:
                    m.add(self.home(c["team"], r) == 1)
        for c in d.get("forbidden_match", []):
            if self.on(c):
                for r in c["rounds"]:
                    m.add_bool_or([~self.meet(*c["teams"], r)])
        for c in d.get("separated_matches", []):
            if self.on(c):
                (a, b), (x, y) = c["matches"]
                for r1 in range(1, self.R + 1):
                    for r2 in range(1, self.R + 1):
                        if abs(r1 - r2) < c["min_gap"]:
                            m.add_bool_or([~self.meet(a, b, r1), ~self.meet(x, y, r2)])
        for t in self.teams:
            for s in range(1, self.R - self.k + 1):
                w = range(s, s + self.k + 1)
                m.add(sum(self.home(t, r) for r in w) <= self.k)
                m.add(sum(self.away(t, r) for r in w) <= self.k)
        if d.get("mode") == "in_season":
            for g in d["previous_schedule"]:
                if g["round"] <= d.get("played_rounds", 0):
                    p = frozenset((g["home"], g["away"]))
                    m.add_bool_or([self.meet(g["home"], g["away"], g["round"])])
                    m.add_bool_or([self.hosts(g["home"], p, g["round"])])

    def breaks(self):
        out = []
        for t in self.teams:
            for r in range(2, self.R + 1):
                for v in (self.home, self.away):
                    b = self.m.new_bool_var("")
                    self.m.add(v(t, r) + v(t, r - 1) <= 1 + b)
                    out.append(b)
        return sum(out)

    def changes(self):
        out = []
        for g in self.d["previous_schedule"]:
            p = frozenset((g["home"], g["away"]))
            kept = self.m.new_bool_var("")
            self.m.add_bool_and(
                [self.meet(g["home"], g["away"], g["round"]), self.hosts(g["home"], p, g["round"])]
            ).only_enforce_if(kept)
            out.append(~kept)
        return sum(out)

    def solve(self, seconds: float, objective=None, seed: int = 0):
        if objective is not None:
            self.m.minimize(objective)
        s = cp_model.CpSolver()
        s.parameters.max_time_in_seconds = seconds
        s.parameters.num_workers = 4
        s.parameters.random_seed = seed
        st = s.solve(self.m)
        if st == cp_model.INFEASIBLE:
            return "INFEASIBLE"
        if st not in (cp_model.OPTIMAL, cp_model.FEASIBLE):
            return None
        self.status, self.value = st, (s.objective_value if objective is not None else None)
        out = []
        for p in self.pairs:
            r = s.value(self.rd[p])
            a = self.first(p)
            b = next(iter(p - {a}))
            h, g = (a, b) if s.boolean_value(self.host[p]) else (b, a)
            out.append((r, h, g))
            if self.legs == 2:
                out.append((r + self.L, g, h))
        return sorted(out)


def run_solver(d: dict, limit: float, tmp: Path) -> tuple[dict | None, float, str]:
    inp, out = tmp / "in.json", tmp / "out.json"
    inp.write_text(json.dumps(d, ensure_ascii=False))
    t0 = time.monotonic()
    p = subprocess.run(
        [sys.executable, "-m", "matchwright", "--input", str(inp), "--output", str(out), "--time-limit", str(limit)],
        cwd=CORE,
        capture_output=True,
        text=True,
        timeout=limit + 60,
        check=False,
    )
    dt = time.monotonic() - t0
    err = p.stderr if (p.returncode or "Traceback" in p.stderr) else ""
    try:
        res = json.loads(out.read_text())
    except (OSError, ValueError):
        res = None
    return res, dt, err


def ids(d: dict) -> list[str]:
    keys = [
        "tv_picks",
        "new_tv_picks",
        "security_pairs",
        "security_groups",
        "home_forbidden",
        "home_required",
        "forbidden_match",
        "separated_matches",
    ]
    return [c["id"] for k in keys for c in d.get(k, []) if isinstance(c, dict) and "id" in c]


def check_case(seed: int, cat: str, limit: float, keep: Path | None) -> list[str]:
    rng = random.Random(seed * 7919 + CATEGORIES.index(cat))
    d = GENERATORS[cat](rng)
    if cat in ("in_season", "withdrawn") and d.get("previous_schedule") is None:
        return []
    tag = f"{cat}#{seed} n={len(d.get('teams', []) or [])} legs={d.get('legs')}"
    with tempfile.TemporaryDirectory() as tmp:
        res, dt, err = run_solver(d, limit, Path(tmp))
    if keep:
        (keep / f"{cat}_{seed}.input.json").write_text(json.dumps(d, ensure_ascii=False, indent=1))
        if res:
            (keep / f"{cat}_{seed}.result.json").write_text(json.dumps(res, ensure_ascii=False))
    out: list[str] = []
    if err:
        return [f"BUG {tag}: crash: {err.strip().splitlines()[-1][:200]}"]
    if res is None:
        return [f"BUG {tag}: no result file"]
    if dt > limit + 3:
        out.append(f"BUG {tag}: took {dt:.1f}s with a limit of {limit}s")
    st = res.get("status")

    if cat == "withdrawn":
        return out + check_withdrawn(tag, d, res)
    extras = cat == "extras"
    problem = input_problem(d)
    if d.get("mode") == "in_season" and d.get("legs") == 2:
        return out + ([] if st == "INVALID_INPUT" else [f"BUG {tag}: two legs accepted mid-season: {st}"])
    if not extras and problem:
        if st != "INVALID_INPUT":
            out.append(f"BUG {tag}: invalid input ({problem}) solved as {st}")
        return out
    if st == "INVALID_INPUT":
        if not extras:
            out.append(f"BUG {tag}: valid input rejected: {res.get('reason')}")
        return out

    if st == "FEASIBLE":
        errors = schedule_errors(d, res)
        if errors and not extras:
            out.append(f"BUG {tag}: schedule breaks rules: {errors[:2]}")
        if extras:
            out += check_extras(tag, d, res)
        if not extras and len(d["teams"]) <= 10:
            out += check_optimum(tag, d, res)
        return out
    if extras:
        if st == "INFEASIBLE_PROVEN" and not any(k in d for k in ("referees", "allowed_times")):
            sol = Oracle(d).solve(20)
            if isinstance(sol, list):
                out.append(f"BUG {tag}: false infeasibility (extras without referees or kick-offs)")
        return out

    if d.get("mode") == "in_season" and not d.get("previous_schedule"):
        return out
    sol = Oracle(d).solve(30)
    if st == "INFEASIBLE_PROVEN":
        if isinstance(sol, list):
            found = {"matches": [{"round": r, "home": h, "away": a} for r, h, a in sol]}
            ok = not schedule_errors(d, found)
            out.append(f"BUG {tag}: false infeasibility (oracle found a schedule, checker ok: {ok})")
        elif sol is None:
            out.append(f"WEAK {tag}: oracle could not confirm infeasibility in 30 s")
        if res.get("conflict"):
            out += check_conflict(tag, d, res["conflict"])
    elif st == "UNKNOWN":
        out.append(f"WEAK {tag}: UNKNOWN; oracle: {'schedule' if isinstance(sol, list) else sol}")
    return out


def check_conflict(tag: str, d: dict, conflict: list[str]) -> list[str]:
    all_ids = ids(d)
    if not set(conflict) <= set(all_ids):
        return [f"BUG {tag}: conflict has unknown ids {conflict}"]
    if len(d["teams"]) > 10:
        return []
    rest = frozenset(all_ids) - set(conflict)
    alone = Oracle(d, rest).solve(60)
    if isinstance(alone, list):
        return [f"BUG {tag}: conflict {conflict} alone is feasible"]
    if alone is None:
        return [f"WEAK {tag}: oracle could not decide conflict {conflict} in 60 s"]
    for c in conflict:
        without = Oracle(d, rest | {c}).solve(60)
        if without == "INFEASIBLE":
            return [f"BUG {tag}: conflict {conflict} is reducible: infeasible without {c}"]
        if without is None:
            return [f"WEAK {tag}: oracle could not decide conflict without {c} in 60 s"]
    return []


def check_optimum(tag: str, d: dict, res: dict) -> list[str]:
    meta_opt = res.get("_meta", {}).get("optimal")
    pen = res.get("penalties") or {}
    goals = set(d.get("objectives", []))
    if d.get("mode") == "in_season" and "changes" in pen:
        o = Oracle(d)
        if (
            isinstance(o.solve(30, o.changes()), list)
            and o.status == cp_model.OPTIMAL
            and pen["changes"] > o.value + 1e-6
        ):
            return [f"WEAK {tag}: {pen['changes']} changes, optimum {int(o.value)}"]
    elif goals == {"breaks"} and "breaks" in pen:
        o = Oracle(d)
        if (
            isinstance(o.solve(30, o.breaks()), list)
            and o.status == cp_model.OPTIMAL
            and pen["breaks"] > o.value + 1e-6
        ):
            return [
                f"WEAK {tag}: {pen['breaks']} breaks, optimum {int(o.value)}"
                + (" (solver claimed optimality)" if meta_opt else "")
            ]
    return []


def check_extras(tag: str, d: dict, res: dict) -> list[str]:
    out = []
    inst = parse_instance(d)
    ms = [Match(m["round"], m["home"], m["away"], m.get("referee"), m.get("kickoff")) for m in res["matches"]]
    errors = schedule_errors(d, res)
    if errors:
        out.append(f"BUG {tag}: schedule with extras breaks rules: {errors[:2]}")
    bad = extras_violations(inst, inst.extras, ms) if inst.extras else []
    if bad:
        out.append(f"BUG {tag}: extras broken: {bad[:2]}")
    return out


def check_withdrawn(tag: str, d: dict, res: dict) -> list[str]:
    st, club, played = res.get("status"), d["withdrawn"], d["played_rounds"]
    future_pick = any(club in p["teams"] and p["round"] > played for p in d.get("new_tv_picks", []))
    last = max(g["round"] for g in d["previous_schedule"])
    expect_invalid = d["legs"] != 1 or future_pick or played >= last
    if expect_invalid != (st == "INVALID_INPUT"):
        return [
            (
                f"BUG {tag}: withdrawal: {st} {res.get('reason', '')}, expected "
                f"{'INVALID_INPUT' if expect_invalid else 'a schedule'}"
            )
        ]
    if st != "FEASIBLE":
        return [f"WEAK {tag}: withdrawal: {st}"] if st == "UNKNOWN" else []
    old = {
        frozenset((g["home"], g["away"])): (g["round"], g["home"])
        for g in d["previous_schedule"]
        if g["round"] <= played or club not in (g["home"], g["away"])
    }
    new, seen = {}, set()
    out = []
    for g in res["matches"]:
        key = frozenset((g["home"], g["away"]))
        if key in new or key not in old:
            return [f"BUG {tag}: withdrawal: unknown or repeated pair {g}"]
        if g["round"] <= played and old[key] != (g["round"], g["home"]):
            out.append(f"BUG {tag}: withdrawal: played match changed {g}")
        for t in (g["home"], g["away"]):
            if (t, g["round"]) in seen:
                out.append(f"BUG {tag}: withdrawal: {t} twice in round {g['round']}")
            seen.add((t, g["round"]))
        new[key] = (g["round"], g["home"])
    if new.keys() != old.keys():
        out.append(f"BUG {tag}: withdrawal: {len(old.keys() - new.keys())} pairs missing")
    R = max(g["round"] for g in d["previous_schedule"])
    k = d.get("max_streak", 3)
    for t in d["teams"]:
        v = ["-"] * (R + 1)
        for g in res["matches"]:
            if t in (g["home"], g["away"]):
                v[g["round"]] = "H" if g["home"] == t else "A"
        s = "".join(v[1:])
        if "H" * (k + 1) in s or "A" * (k + 1) in s:
            out.append(f"BUG {tag}: withdrawal: streak for {t}: {s}")
    return out


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--seeds", type=int, nargs=2, default=[0, 50])
    ap.add_argument("--only", default=",".join(CATEGORIES))
    ap.add_argument("--jobs", type=int, default=4)
    ap.add_argument("--time", type=float, default=8)
    ap.add_argument("--keep", type=Path, help="save inputs and results to this directory")
    args = ap.parse_args()
    if args.keep:
        args.keep.mkdir(parents=True, exist_ok=True)
    cases = [(s, c) for s in range(*args.seeds) for c in args.only.split(",")]
    issues: list[str] = []
    with ThreadPoolExecutor(args.jobs) as ex:
        for found in ex.map(lambda sc: safe(sc, args), cases):
            for line in found:
                print(line, flush=True)
            issues += found
    bugs = sum(i.startswith("BUG") for i in issues)
    print(f"\n{len(cases)} cases, {bugs} BUG, {len(issues) - bugs} WEAK")
    return 1 if bugs else 0


def safe(sc, args) -> list[str]:
    seed, cat = sc
    try:
        return check_case(seed, cat, args.time, args.keep)
    except Exception as e:
        return [f"BUG {cat}#{seed}: fuzzer: {type(e).__name__}: {e}"]


if __name__ == "__main__":
    sys.exit(main())
