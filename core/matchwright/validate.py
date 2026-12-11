"""Input validation: every rule an input must satisfy before anything is solved."""

from __future__ import annotations

from typing import Any, NoReturn, TypeGuard


class InvalidInput(Exception):
    pass


OBJECTIVES = frozenset({"breaks", "edge_breaks", "team_breaks", "half_balance"})
ID_FIELDS = (
    "tv_picks",
    "security_pairs",
    "home_forbidden",
    "home_required",
    "forbidden_match",
    "separated_matches",
    "security_groups",
)


def is_int(x: Any) -> TypeGuard[int]:
    return isinstance(x, int) and not isinstance(x, bool)


def is_name(x: Any) -> TypeGuard[str]:
    return isinstance(x, str) and x != ""


class _Check:
    def __init__(self, data: Any):
        if not isinstance(data, dict):
            raise InvalidInput("top level must be a JSON object")
        self.d = data
        self.ids: set[str] = set()

    def fail(self, msg: str) -> NoReturn:
        raise InvalidInput(msg)

    def league(self) -> None:
        d = self.d
        teams = d.get("teams")
        if not isinstance(teams, list) or len(teams) < 2:
            self.fail("'teams' must be a list of at least 2 team names")
        if not all(is_name(t) for t in teams):
            self.fail("team names must be non-empty strings")
        if len(set(teams)) != len(teams):
            self.fail("duplicate team names")
        self.teams = set(teams)
        legs = d.get("legs", 1)
        if not is_int(legs) or legs not in (1, 2):
            self.fail(f"'legs' must be 1 or 2, got {legs!r}")
        byes = d.get("allow_byes", False)
        if not isinstance(byes, bool):
            self.fail(f"'allow_byes' must be true or false, got {byes!r}")
        if len(teams) % 2 and not byes:
            self.fail(f"odd number of teams ({len(teams)}) without allow_byes")
        if d.get("mode") is not None and d["mode"] != "in_season":
            self.fail(f"unknown mode {d['mode']!r}")
        streak = d.get("max_streak", 3)
        if not is_int(streak) or streak < 1:
            self.fail(f"'max_streak' must be an integer >= 1, got {streak!r}")
        if "max_breaks_per_team" in d and (not is_int(d["max_breaks_per_team"]) or d["max_breaks_per_team"] < 0):
            self.fail(f"'max_breaks_per_team' must be an integer >= 0, got {d['max_breaks_per_team']!r}")
        objectives = d.get("objectives", [])
        if not isinstance(objectives, list) or not all(isinstance(o, str) for o in objectives):
            self.fail("'objectives' must be a list of names")
        unknown = sorted(set(objectives) - OBJECTIVES)
        if unknown:
            self.fail(f"unknown objective {unknown[0]!r}; expected one of {sorted(OBJECTIVES)}")
        if "team_breaks" in objectives and "max_breaks_per_team" not in d:
            self.fail("objective 'team_breaks' needs 'max_breaks_per_team'")
        if not isinstance(d.get("strict_referees", False), bool):
            self.fail("'strict_referees' must be true or false")
        self.legs, self.n = legs, len(teams)
        self.R = legs * (self.n if self.n % 2 else self.n - 1)

    def team(self, x: Any, where: str) -> None:
        if not is_name(x) or x not in self.teams:
            self.fail(f"{where}: unknown team {x!r}")

    def pair(self, x: Any, where: str) -> None:
        if not isinstance(x, list) or len(x) != 2:
            self.fail(f"{where}: expected a list of 2 teams, got {x!r}")
        self.team(x[0], where)
        self.team(x[1], where)
        if x[0] == x[1]:
            self.fail(f"{where}: a team cannot play itself ({x[0]!r})")

    def round_no(self, x: Any, where: str) -> None:
        if not is_int(x) or not 1 <= x <= self.R:
            self.fail(f"{where}: round must be an integer 1..{self.R}, got {x!r}")

    def rounds(self, x: Any, where: str) -> None:
        if not isinstance(x, list) or not x:
            self.fail(f"{where}: 'rounds' must be a non-empty list")
        for r in x:
            self.round_no(r, where)

    def items(self, name: str) -> list[tuple[dict, str]]:
        lst = self.d.get(name, [])
        if not isinstance(lst, list):
            self.fail(f"'{name}' must be a list")
        out = []
        for k, item in enumerate(lst):
            if not isinstance(item, dict):
                self.fail(f"{name}[{k}]: expected an object")
            i = item.get("id")
            if not is_name(i):
                self.fail(f"{name}[{k}]: 'id' must be a non-empty string")
            if i in self.ids:
                self.fail(f"duplicate id {i!r}")
            self.ids.add(i)
            out.append((item, f"{name}[{i}]"))
        return out

    def conditions(self) -> None:
        for name in ID_FIELDS:
            for item, where in self.items(name):
                getattr(self, name)(item, where)
        if "top_matches" in self.d:
            if not isinstance(self.d["top_matches"], list):
                self.fail("'top_matches' must be a list of pairs")
            for k, p in enumerate(self.d["top_matches"]):
                self.pair(p, f"top_matches[{k}]")

    def tv_picks(self, item: dict, where: str) -> None:
        self.round_no(item.get("round"), where)
        self.pair(item.get("teams"), where)
        home = item.get("home")
        if home is not None and home not in item["teams"]:
            self.fail(f"{where}: home {home!r} is not one of {item['teams']}")

    new_tv_picks = tv_picks

    def security_pairs(self, item: dict, where: str) -> None:
        self.pair(item.get("teams"), where)

    def home_forbidden(self, item: dict, where: str) -> None:
        self.team(item.get("team"), where)
        self.rounds(item.get("rounds"), where)

    home_required = home_forbidden

    def forbidden_match(self, item: dict, where: str) -> None:
        self.pair(item.get("teams"), where)
        self.rounds(item.get("rounds"), where)

    def separated_matches(self, item: dict, where: str) -> None:
        ms, gap = item.get("matches"), item.get("min_gap")
        if not isinstance(ms, list) or len(ms) != 2:
            self.fail(f"{where}: 'matches' must be a list of 2 matches")
        self.pair(ms[0], where)
        self.pair(ms[1], where)
        if not is_int(gap) or gap < 1:
            self.fail(f"{where}: 'min_gap' must be an integer >= 1, got {gap!r}")
        if set(ms[0]) == set(ms[1]):
            self.fail(f"{where}: both matches are the same pair")

    def security_groups(self, item: dict, where: str) -> None:
        ts, mh = item.get("teams"), item.get("max_home")
        if not isinstance(ts, list) or len(ts) < 3:
            self.fail(f"{where}: a group has at least 3 teams (a pair is security_pairs)")
        for t in ts:
            self.team(t, where)
        if len(set(ts)) != len(ts):
            self.fail(f"{where}: repeated team in group")
        if not is_int(mh) or mh < 0:
            self.fail(f"{where}: 'max_home' must be an integer >= 0, got {mh!r}")

    def in_season(self) -> None:
        if self.d.get("mode") != "in_season":
            return
        if self.legs != 1:
            self.fail("in_season: only a single round robin (legs 1) can be changed")
        played = self.d.get("played_rounds")
        if not is_int(played) or not 0 <= played < self.R:
            self.fail(f"in_season: 'played_rounds' must be an integer 0..{self.R - 1}, got {played!r}")
        prev = self.d.get("previous_schedule")
        if not isinstance(prev, list) or not prev:
            self.fail("in_season: 'previous_schedule' must be a non-empty list")
        for k, m in enumerate(prev):
            where = f"previous_schedule[{k}]"
            if not isinstance(m, dict):
                self.fail(f"{where}: expected an object")
            self.round_no(m.get("round"), where)
            self.pair([m.get("home"), m.get("away")], where)
        self.previous_follows_rules(prev)
        for item, where in self.items("new_tv_picks"):
            self.tv_picks(item, where)

    def previous_follows_rules(self, prev: list[dict]) -> None:
        from matchwright.check import violations
        from matchwright.instance import Instance, SecurityPair, TvPick
        from matchwright.result import Match

        d = self.d
        inst = Instance(
            teams=list(d["teams"]),
            legs=1,
            max_streak=d.get("max_streak", 3),
            tv_picks=[TvPick(p["id"], p["round"], tuple(p["teams"]), p.get("home")) for p in d.get("tv_picks", [])],
            security_pairs=[SecurityPair(s["id"], tuple(s["teams"])) for s in d.get("security_pairs", [])],
        )
        if violations(inst, [Match(m["round"], m["home"], m["away"]) for m in prev]):
            self.fail("in_season: previous_schedule breaks the original league rules")


def validate(data: Any) -> None:
    c = _Check(data)
    c.league()
    c.conditions()
    c.in_season()
