"""Optional inputs (referees, marquee clubs and rounds, holidays), their metrics and an independent checker."""

from __future__ import annotations

import datetime as dt
from dataclasses import dataclass, field
from typing import Any

from matchwright.extras.geo import CITY_COORDS, CLUB_CITIES, city_key, km
from matchwright.extras.kickoff import (
    Kickoffs,
    kickoff_metrics,
    kickoff_violations,
    match_info,
    parse_kickoffs,
    round_dates,
)
from matchwright.instance import Instance, InvalidInput, TeamRounds
from matchwright.result import Match

FIELDS = ("referees", "hot_clubs", "hot_rounds", "hot_holidays", "allowed_times", "unlit_stadiums")

DEFAULT_WEIGHTS = {
    "hot_match": 1000,
    "holiday_home": 500,
    "referee_balance": 300,
    "referee_repeat": 300,
    "breaks": 20,
    "referee_10km": 1,
    "kickoff_late": 1,
}


@dataclass(frozen=True)
class Referee:
    id: str
    city: str
    unavailable: frozenset[int] = frozenset()

    @property
    def city_key(self) -> str:
        return city_key(self.city)


@dataclass(frozen=True)
class Holiday:
    round: int
    name: str
    clubs: tuple[str, ...]


@dataclass
class Extras:
    referees: list[Referee] = field(default_factory=list)
    team_city: dict[str, str] = field(default_factory=dict)
    coords: dict[str, tuple[float, float]] = field(default_factory=dict)
    hot_clubs: list[str] = field(default_factory=list)
    hot_rounds: list[int] = field(default_factory=list)
    holidays: list[Holiday] = field(default_factory=list)
    holiday_names: dict[int, str] = field(default_factory=dict)
    weights: dict[str, int] = field(default_factory=dict)
    kickoffs: Kickoffs | None = None

    def dist(self, ref: Referee, host: str) -> int:
        return round(2 * km(self.coords[ref.city_key], self.coords[self.team_city[host]]))

    def is_hit(self, m: Match) -> bool:
        return m.home in self.hot_clubs and m.away in self.hot_clubs

    def holiday_clubs(self, h: Holiday) -> tuple[str, ...]:
        return h.clubs or tuple(self.hot_clubs)

    @property
    def active(self) -> bool:
        soft_holidays = any(self.holiday_clubs(h) for h in self.holidays)
        hits = bool(self.hot_clubs and self.hot_rounds)
        return bool(self.referees or hits or soft_holidays or self.kickoffs)


def parse_extras(inst: Instance) -> Extras | None:
    data = inst.raw
    if not any(data.get(f) for f in FIELDS):
        return None
    ex = Extras(weights=DEFAULT_WEIGHTS | {k: int(v) for k, v in (data.get("weights") or {}).items()})
    ex.coords = dict(CITY_COORDS) | {
        city_key(c): (float(p[0]), float(p[1])) for c, p in (data.get("city_coords") or {}).items()
    }
    _parse_hot(inst, data, ex)
    if inst.mode == "in_season" and (data.get("referees") or data.get("allowed_times")):
        raise InvalidInput("referees and allowed_times: not supported in in_season mode")
    given = {str(t): city_key(c) for t, c in (data.get("team_cities") or {}).items()}

    def city_of(team: str) -> str:
        if team not in ex.team_city:
            ex.team_city[team] = _team_city(team, given, ex)
        return ex.team_city[team]

    if data.get("referees"):
        for team in inst.teams:
            city_of(team)
        _parse_referees(inst, data, ex)
    ex.kickoffs = parse_kickoffs(inst, data, city_of, ex.coords)
    return ex


def _round(inst: Instance, r: Any, what: str) -> int:
    r = int(r)
    if not 1 <= r <= inst.num_rounds:
        raise InvalidInput(f"{what}: round {r} outside 1..{inst.num_rounds}")
    return r


def _parse_hot(inst: Instance, data: dict, ex: Extras) -> None:
    for club in data.get("hot_clubs") or []:
        if str(club) not in inst.teams:
            raise InvalidInput(f"hot_clubs: unknown team {club}")
        ex.hot_clubs.append(str(club))
    ex.hot_rounds = sorted({_round(inst, r, "hot_rounds") for r in data.get("hot_rounds") or []})
    holidays = data.get("hot_holidays") or []
    if not isinstance(holidays, list):
        raise InvalidInput("hot_holidays must be a list")
    taken = {c.id for c in inst.conditions()}
    for k, h in enumerate(holidays):
        _parse_holiday(inst, data, ex, h, f"hot_holidays[{k}]", taken)


def _parse_holiday(inst: Instance, data: dict, ex: Extras, h: Any, where: str, taken: set[str]) -> None:
    if isinstance(h, (int, str)) and not isinstance(h, bool):
        h = {"round": h}
    if not isinstance(h, dict):
        raise InvalidInput(f"{where}: expected a round number or an object")
    if ("round" in h) == ("date" in h):
        raise InvalidInput(f"{where}: give exactly one of 'round' and 'date'")
    r = _round(inst, h["round"], where) if "round" in h else _date_round(inst, data, h["date"], where)
    name = str(h.get("name", ""))
    clubs = h.get("clubs", [])
    if not isinstance(clubs, list) or any(c not in inst.teams for c in clubs):
        raise InvalidInput(f"{where}: 'clubs' must be a list of league teams")
    ex.holiday_names[r] = name
    if not h.get("hard", False):
        ex.holidays.append(Holiday(r, name, tuple(clubs)))
        return
    hid = str(h.get("id") or name or f"SW{r}")
    if not clubs:
        raise InvalidInput(f"{where}: a hard holiday needs 'clubs'")
    if hid in taken:
        raise InvalidInput(f"{where}: duplicate id {hid!r}")
    taken.add(hid)
    inst.home_required.extend(TeamRounds(hid, c, (r,)) for c in clubs)


def _date_round(inst: Instance, data: dict, day: Any, where: str) -> int:
    try:
        target = dt.date.fromisoformat(str(day))
    except ValueError:
        raise InvalidInput(f"{where}: date must be YYYY-MM-DD, got {day!r}") from None
    dates = round_dates(inst, data)
    r = min(dates, key=lambda q: (abs((dates[q] - target).days), q))
    if abs((dates[r] - target).days) > 7:
        raise InvalidInput(f"{where}: {target} is outside the season")
    return r


def _team_city(team: str, given: dict[str, str], ex: Extras) -> str:
    city = given.get(team) or city_key(CLUB_CITIES.get(city_key(team), ""))
    if not city:
        raise InvalidInput(f"team_cities: no city for {team}")
    if city not in ex.coords:
        raise InvalidInput(f"city_coords: unknown city {city} ({team})")
    return city


def _parse_referees(inst: Instance, data: dict, ex: Extras) -> None:
    for s in data["referees"]:
        unavailable = frozenset(_round(inst, r, str(s["id"])) for r in s.get("unavailable_rounds", []))
        ref = Referee(str(s["id"]), str(s["city"]), unavailable)
        if any(r.id == ref.id for r in ex.referees):
            raise InvalidInput(f"referees: duplicate id {ref.id}")
        if ref.city_key not in ex.coords:
            raise InvalidInput(f"{ref.id}: unknown city {ref.city}")
        ex.referees.append(ref)
    per_round = inst.n // 2
    for r in inst.rounds:
        available = sum(1 for s in ex.referees if r not in s.unavailable)
        if available < per_round:
            raise InvalidInput(f"referees: round {r} needs {per_round} referees, {available} available")


def metrics(ex: Extras, matches: list[Match]) -> dict:
    out: dict = {}
    if ex.hot_rounds and ex.hot_clubs:
        out["hot_matches"] = sum(1 for m in matches if m.round in ex.hot_rounds and ex.is_hit(m))
    if any(ex.holiday_clubs(h) for h in ex.holidays):
        home = {(m.home, m.round) for m in matches}
        out["holiday_hot_away"] = sum(1 for h in ex.holidays for c in ex.holiday_clubs(h) if (c, h.round) not in home)
    if ex.referees:
        by_id = {s.id: s for s in ex.referees}
        dist = {s.id: 0 for s in ex.referees}
        count = {s.id: 0 for s in ex.referees}
        for m in matches:
            if m.referee:
                dist[m.referee] += ex.dist(by_id[m.referee], m.home)
                count[m.referee] += 1
        out["referee_km"] = sum(dist.values())
        out["referee_km_max"] = max(dist.values())
        out["referee_load"] = [min(count.values()), max(count.values())]
        out["referee_stats"] = [
            {"id": s.id, "city": s.city, "matches": count[s.id], "km": dist[s.id]} for s in ex.referees
        ]
    if ex.kickoffs:
        out |= kickoff_metrics(ex.kickoffs, matches)
    return out


def add_match_info(ex: Extras, matches: list[Match]) -> None:
    if ex.kickoffs:
        for m in matches:
            m.info = match_info(ex.kickoffs, m)


def extras_violations(inst: Instance, ex: Extras, matches: list[Match], with_referees: bool = True) -> list[str]:
    out = referee_violations(inst, ex, matches) if ex.referees and with_referees else []
    if ex.kickoffs:
        out += kickoff_violations(inst, ex.kickoffs, matches)
    return out


def referee_violations(inst: Instance, ex: Extras, matches: list[Match]) -> list[str]:
    out = []
    by_id = {s.id: s for s in ex.referees}
    busy: dict[tuple[str, int], int] = {}
    ref_of_team: dict[tuple[str, int], str] = {}
    for m in matches:
        s = by_id.get(m.referee or "")
        if s is None:
            out.append(f"referee: {m.home}-{m.away} (round {m.round}) has no referee")
            continue
        if m.round in s.unavailable:
            out.append(f"referee [{s.id}]: unavailable in round {m.round}")
        if s.city_key in (ex.team_city[m.home], ex.team_city[m.away]):
            out.append(f"referee [{s.id}]: match of a team from their own city ({m.home}-{m.away})")
        busy[s.id, m.round] = busy.get((s.id, m.round), 0) + 1
        ref_of_team[m.home, m.round] = ref_of_team[m.away, m.round] = s.id
    out += [f"referee [{s}]: {k} matches in round {r}" for (s, r), k in busy.items() if k > 1]

    if inst.strict_referees:
        load = [sum(1 for m in matches if m.referee == s.id) for s in ex.referees]
        if max(load) - min(load) > 1:
            out.append(f"referee_balance: from {min(load)} to {max(load)} matches per referee")
        for (team, r), sid in ref_of_team.items():
            if ref_of_team.get((team, r + 1)) == sid:
                out.append(f"referee_repeat [{sid}]: {team} in rounds {r} and {r + 1}")
    return out
