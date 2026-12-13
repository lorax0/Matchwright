"""League definition parsed from JSON into typed, immutable conditions."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any

from matchwright.validate import InvalidInput, validate

DEFAULT_MAX_STREAK = 3


@dataclass(frozen=True)
class TvPick:
    id: str
    round: int
    teams: tuple[str, str]
    home: str | None = None


@dataclass(frozen=True)
class SecurityPair:
    id: str
    teams: tuple[str, str]


@dataclass(frozen=True)
class TeamRounds:
    id: str
    team: str
    rounds: tuple[int, ...]


@dataclass(frozen=True)
class ForbiddenMatch:
    id: str
    teams: tuple[str, str]
    rounds: tuple[int, ...]


@dataclass(frozen=True)
class SeparatedMatches:
    id: str
    matches: tuple[tuple[str, str], tuple[str, str]]
    min_gap: int


@dataclass(frozen=True)
class SecurityGroup:
    id: str
    teams: tuple[str, ...]
    max_home: int


@dataclass
class Instance:
    teams: list[str]
    legs: int = 1
    tv_picks: list[TvPick] = field(default_factory=list)
    security_pairs: list[SecurityPair] = field(default_factory=list)
    home_forbidden: list[TeamRounds] = field(default_factory=list)
    home_required: list[TeamRounds] = field(default_factory=list)
    forbidden_match: list[ForbiddenMatch] = field(default_factory=list)
    separated_matches: list[SeparatedMatches] = field(default_factory=list)
    security_groups: list[SecurityGroup] = field(default_factory=list)
    max_streak: int = DEFAULT_MAX_STREAK
    max_breaks_per_team: int | None = None
    allow_byes: bool = False
    mode: str | None = None
    previous: list[tuple[int, str, str]] = field(default_factory=list)
    played_rounds: int = 0
    objectives: frozenset[str] = frozenset()
    strict_referees: bool = False
    raw: dict[str, Any] = field(default_factory=dict, repr=False)
    extras: Any = None
    holiday_names: dict[int, str] = field(default_factory=dict)

    @property
    def n(self) -> int:
        return len(self.teams)

    @property
    def rounds_per_leg(self) -> int:
        return self.n if self.has_byes else self.n - 1

    @property
    def has_byes(self) -> bool:
        return self.n % 2 == 1

    @property
    def num_rounds(self) -> int:
        return self.legs * self.rounds_per_leg

    @property
    def rounds(self) -> range:
        return range(1, self.num_rounds + 1)

    def conditions(self) -> list[Any]:
        return [
            *self.tv_picks,
            *self.security_pairs,
            *self.security_groups,
            *self.home_forbidden,
            *self.home_required,
            *self.forbidden_match,
            *self.separated_matches,
        ]


def _pair(x: Any) -> tuple[str, str]:
    return (str(x[0]), str(x[1]))


def _rounds(x: Any) -> tuple[int, ...]:
    return tuple(int(r) for r in x)


def parse_instance(data: dict[str, Any]) -> Instance:
    validate(data)
    teams = _parse_teams(data)
    legs = int(data.get("legs", 1))
    if legs not in (1, 2):
        raise InvalidInput(f"legs must be 1 or 2, got {legs}")
    previous, played_rounds = _parse_previous(data, teams)
    inst = Instance(
        teams=teams,
        legs=legs,
        max_streak=int(data.get("max_streak", DEFAULT_MAX_STREAK)),
        max_breaks_per_team=(int(data["max_breaks_per_team"]) if data.get("max_breaks_per_team") is not None else None),
        allow_byes=bool(data.get("allow_byes", False)),
        mode=data.get("mode"),
        previous=previous,
        played_rounds=played_rounds,
        objectives=frozenset(data.get("objectives", [])),
        strict_referees=bool(data.get("strict_referees", False)),
        raw=data,
        **_parse_conditions(data),
    )
    _check_teams(inst)
    from matchwright.extras.config import parse_extras

    ex = parse_extras(inst)
    inst.extras = ex if ex is not None and ex.active else None
    inst.holiday_names = ex.holiday_names if ex is not None else {}
    return inst


def _parse_teams(data: dict[str, Any]) -> list[str]:
    teams = [str(t) for t in data["teams"]]
    if len(teams) % 2 == 1 and not data.get("allow_byes", False):
        raise InvalidInput(f"odd number of teams ({len(teams)}) without allow_byes")
    if len(set(teams)) != len(teams):
        raise InvalidInput("duplicate team names")
    return teams


def _parse_previous(data: dict[str, Any], teams: list[str]) -> tuple[list[tuple[int, str, str]], int]:
    if data.get("mode") != "in_season":
        return [], 0
    known, previous = set(teams), []
    for m in data.get("previous_schedule") or []:
        r, h, a = int(m["round"]), str(m["home"]), str(m["away"])
        if h not in known or a not in known:
            raise InvalidInput(f"previous_schedule: unknown team in {h}-{a}")
        previous.append((r, h, a))
    return previous, int(data.get("played_rounds", 0))


def _parse_conditions(data: dict[str, Any]) -> dict[str, Any]:
    picks = [*data.get("tv_picks", []), *data.get("new_tv_picks", [])]
    return {
        "tv_picks": [
            TvPick(
                str(p["id"]), int(p["round"]), _pair(p["teams"]), str(p["home"]) if p.get("home") is not None else None
            )
            for p in picks
        ],
        "security_pairs": [SecurityPair(str(s["id"]), _pair(s["teams"])) for s in data.get("security_pairs", [])],
        "home_forbidden": [
            TeamRounds(str(z["id"]), str(z["team"]), _rounds(z["rounds"])) for z in data.get("home_forbidden", [])
        ],
        "home_required": [
            TeamRounds(str(z["id"]), str(z["team"]), _rounds(z["rounds"])) for z in data.get("home_required", [])
        ],
        "forbidden_match": [
            ForbiddenMatch(str(f["id"]), _pair(f["teams"]), _rounds(f["rounds"]))
            for f in data.get("forbidden_match", [])
        ],
        "separated_matches": [
            SeparatedMatches(str(s["id"]), (_pair(s["matches"][0]), _pair(s["matches"][1])), int(s["min_gap"]))
            for s in data.get("separated_matches", [])
        ],
        "security_groups": [
            SecurityGroup(str(g["id"]), tuple(str(t) for t in g["teams"]), int(g["max_home"]))
            for g in data.get("security_groups", [])
        ],
    }


def _check_teams(inst: Instance) -> None:
    known = set(inst.teams)
    named = [(p.id, p.teams + ((p.home,) if p.home else ())) for p in inst.tv_picks]
    named += [(s.id, s.teams) for s in inst.security_pairs + inst.forbidden_match]
    named += [(g.id, g.teams) for g in inst.security_groups]
    named += [(z.id, (z.team,)) for z in inst.home_forbidden + inst.home_required]
    named += [(s.id, s.matches[0] + s.matches[1]) for s in inst.separated_matches]
    for cid, teams in named:
        unknown = [t for t in teams if t not in known]
        if unknown:
            raise InvalidInput(f"{cid}: unknown team {unknown[0]}")
