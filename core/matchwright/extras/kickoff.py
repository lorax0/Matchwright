"""Kick-off times, including the latest start before sunset at stadiums without floodlights."""

from __future__ import annotations

import datetime as dt
import math
from typing import Any

from matchwright.instance import Instance, InvalidInput
from matchwright.result import Match

DEFAULT_SEASON_START = "2026-07-24"
DEFAULT_MATCH_MINUTES = 120
DEFAULT_MAX_SAME = 2
SUN_ZENITH = 90.833


def minutes(hhmm: str) -> int:
    h, m = str(hhmm).split(":")
    return int(h) * 60 + int(m)


def hhmm(total: int) -> str:
    return f"{total // 60:02d}:{total % 60:02d}"


def _last_sunday(year: int, month: int) -> dt.date:
    day = dt.date(year, month, 31)
    return day - dt.timedelta(days=(day.weekday() + 1) % 7)


def utc_offset(day: dt.date) -> int:
    return 120 if _last_sunday(day.year, 3) <= day < _last_sunday(day.year, 10) else 60


def sunset(lat: float, lon: float, day: dt.date) -> int:
    g = 2 * math.pi / 365 * (day.timetuple().tm_yday - 1)
    eq_time = 229.18 * (
        0.000075
        + 0.001868 * math.cos(g)
        - 0.032077 * math.sin(g)
        - 0.014615 * math.cos(2 * g)
        - 0.040849 * math.sin(2 * g)
    )
    decl = (
        0.006918
        - 0.399912 * math.cos(g)
        + 0.070257 * math.sin(g)
        - 0.006758 * math.cos(2 * g)
        + 0.000907 * math.sin(2 * g)
        - 0.002697 * math.cos(3 * g)
        + 0.00148 * math.sin(3 * g)
    )
    lat_r = math.radians(lat)
    cos_h = math.cos(math.radians(SUN_ZENITH)) / (math.cos(lat_r) * math.cos(decl)) - math.tan(lat_r) * math.tan(decl)
    hour_angle = math.degrees(math.acos(max(-1.0, min(1.0, cos_h))))
    return round(720 - 4 * (lon - hour_angle) - eq_time) + utc_offset(day)


class Kickoffs:
    def __init__(
        self,
        times: list[int],
        max_same: int,
        latest: dict[tuple[str, int], int],
        sunsets: dict[tuple[str, int], int],
        dates: dict[int, dt.date],
        match_minutes: int,
    ):
        self.times = times
        self.max_same = max_same
        self.latest = latest
        self.sunsets = sunsets
        self.dates = dates
        self.match_minutes = match_minutes

    def allowed(self, host: str, r: int) -> list[int]:
        limit = self.latest.get((host, r))
        return [t for t in self.times if limit is None or t <= limit]


def parse_kickoffs(inst: Instance, data: dict[str, Any], team_city, coords) -> Kickoffs | None:
    if not data.get("allowed_times"):
        if data.get("unlit_stadiums"):
            raise InvalidInput("unlit_stadiums: needs allowed_times")
        return None
    times = sorted({minutes(t) for t in data["allowed_times"]})
    max_same = int(data.get("max_same_kickoff", DEFAULT_MAX_SAME))
    per_round = inst.n // 2
    if len(times) * max_same < per_round:
        raise InvalidInput(
            f"allowed_times: {per_round} matches per round need more than {len(times)} times x {max_same}"
        )

    dates = round_dates(inst, data)
    match_minutes = int(data.get("match_minutes", DEFAULT_MATCH_MINUTES))
    latest: dict[tuple[str, int], int] = {}
    for team, rounds in (data.get("latest_kickoff") or {}).items():
        if team not in inst.teams:
            raise InvalidInput(f"latest_kickoff: unknown team {team}")
        for r, t in rounds.items():
            latest[team, int(r)] = minutes(t)

    sunsets: dict[tuple[str, int], int] = {}
    for team in data.get("unlit_stadiums") or []:
        if team not in inst.teams:
            raise InvalidInput(f"unlit_stadiums: unknown team {team}")
        lat, lon = coords[team_city(team)]
        for r in inst.rounds:
            sunsets[team, r] = sunset(lat, lon, dates[r])
            limit = sunsets[team, r] - match_minutes
            latest[team, r] = min(latest.get((team, r), limit), limit)
    return Kickoffs(times, max_same, latest, sunsets, dates, match_minutes)


def round_dates(inst: Instance, data: dict[str, Any]) -> dict[int, dt.date]:
    start = dt.date.fromisoformat(str(data.get("season_start", DEFAULT_SEASON_START)))
    step = int(data.get("round_interval_days", 7))
    dates = {r: start + dt.timedelta(days=step * (r - 1)) for r in inst.rounds}
    for r, day in (data.get("round_dates") or {}).items():
        if int(r) in dates:
            dates[int(r)] = dt.date.fromisoformat(str(day))
    return dates


def kickoff_violations(inst: Instance, ko: Kickoffs, matches: list[Match]) -> list[str]:
    out = []
    count: dict[tuple[int, str], int] = {}
    for m in matches:
        if m.kickoff is None or minutes(m.kickoff) not in ko.times:
            out.append(f"kickoff: {m.home}-{m.away} (round {m.round}) has no allowed time")
            continue
        limit = ko.latest.get((m.home, m.round))
        if limit is not None and minutes(m.kickoff) > limit:
            out.append(f"kickoff: {m.home}-{m.away} at {m.kickoff}, latest {hhmm(limit)} (round {m.round})")
        count[m.round, m.kickoff] = count.get((m.round, m.kickoff), 0) + 1
    out += [f"kickoff: round {r} has {k} matches at {t}" for (r, t), k in count.items() if k > ko.max_same]
    return out


def kickoff_metrics(ko: Kickoffs, matches: list[Match]) -> dict:
    unlit = [m for m in matches if (m.home, m.round) in ko.sunsets and m.kickoff]
    out: dict = {"unlit_home_matches": len(unlit)}
    if unlit:
        out["min_daylight_margin"] = min(
            ko.sunsets[m.home, m.round] - minutes(m.kickoff or "") - ko.match_minutes for m in unlit
        )
    return out


def match_info(ko: Kickoffs, m: Match) -> dict:
    info = {"date": ko.dates[m.round].isoformat()}
    if (m.home, m.round) in ko.sunsets:
        info["sunset"] = hhmm(ko.sunsets[m.home, m.round])
    return info
