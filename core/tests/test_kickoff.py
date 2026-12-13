import datetime as dt

import pytest

from matchwright.extras.config import extras_violations
from matchwright.extras.geo import CITY_COORDS
from matchwright.extras.kickoff import hhmm, minutes, sunset, utc_offset
from matchwright.instance import InvalidInput, parse_instance
from matchwright.pipeline import run
from matchwright.result import Match

T8 = ["Legia", "Wigry", "Lech", "Chrobry", "Jagiellonia", "Pogon", "Gornik", "Olimpia"]
TIMES = ["12:30", "15:00", "17:30", "20:00"]


def sun(city: str, day: str) -> int:
    return sunset(*CITY_COORDS[city], dt.date.fromisoformat(day))


def test_sunset_warsaw_matches_tables():
    assert abs(sun("warszawa", "2026-12-12") - minutes("15:24")) <= 3
    assert abs(sun("warszawa", "2026-06-21") - minutes("21:01")) <= 3


def test_east_west_same_time_zone_different_sunset():
    assert sun("zgorzelec", "2026-12-12") - sun("suwalki", "2026-12-12") > 40


def test_daylight_saving_time():
    assert utc_offset(dt.date(2026, 10, 24)) == 120
    assert utc_offset(dt.date(2026, 10, 25)) == 60
    assert utc_offset(dt.date(2026, 3, 29)) == 120


def test_unlit_east_gets_earlier_limit_than_west():
    data = {
        "teams": T8,
        "legs": 1,
        "allowed_times": ["12:30", "13:30", "15:00"],
        "unlit_stadiums": ["Wigry", "Lech"],
        "team_cities": {"Lech": "Zgorzelec"},
        "round_dates": {"7": "2026-12-12"},
    }
    ko = parse_instance(data).extras.kickoffs
    assert [hhmm(t) for t in ko.allowed("Wigry", 7)] == ["12:30"]
    assert [hhmm(t) for t in ko.allowed("Lech", 7)] == ["12:30", "13:30"]
    assert [hhmm(t) for t in ko.allowed("Legia", 7)] == ["12:30", "13:30", "15:00"]


@pytest.mark.parametrize(
    "bad, reason",
    [
        ({"unlit_stadiums": ["Wigry"]}, "needs allowed_times"),
        ({"allowed_times": ["15:00"]}, "need more than"),
        ({"allowed_times": TIMES, "unlit_stadiums": ["Barcelona"]}, "unknown team"),
        ({"allowed_times": TIMES, "latest_kickoff": {"Barcelona": {"1": "13:00"}}}, "unknown team"),
    ],
)
def test_bad_kickoff_data(bad, reason):
    with pytest.raises(InvalidInput, match=reason):
        parse_instance({"teams": T8, "legs": 1} | bad)


def test_checker_finds_kickoff_violations():
    inst = parse_instance(
        {
            "teams": T8,
            "legs": 1,
            "allowed_times": TIMES,
            "unlit_stadiums": ["Wigry"],
            "round_dates": {"1": "2026-12-12"},
        }
    )
    ms = [
        Match(1, "Wigry", "Legia", kickoff="15:00"),
        Match(1, "Lech", "Chrobry", kickoff="20:00"),
        Match(1, "Pogon", "Gornik", kickoff="20:00"),
        Match(1, "Jagiellonia", "Olimpia", kickoff="20:00"),
        Match(2, "Legia", "Wigry", kickoff="19:00"),
    ]
    v = " | ".join(extras_violations(inst, inst.extras, ms))
    assert "latest" in v and "3 matches at 20:00" in v and "no allowed time" in v


def test_schedule_respects_daylight_and_slots():
    d = {
        "teams": T8,
        "legs": 2,
        "objectives": ["breaks"],
        "allowed_times": TIMES,
        "unlit_stadiums": ["Wigry", "Chrobry", "Olimpia"],
        "season_start": "2026-09-05",
        "latest_kickoff": {"Legia": {"3": "15:00"}},
    }
    out = run(d, time_limit=10)
    assert out["status"] == "FEASIBLE"
    inst = parse_instance(d)
    ms = [Match(m["round"], m["home"], m["away"], kickoff=m["kickoff"]) for m in out["matches"]]
    assert extras_violations(inst, inst.extras, ms) == []
    for m in out["matches"]:
        if "sunset" in m:
            assert minutes(m["kickoff"]) + 120 <= minutes(m["sunset"])
        if m["home"] == "Legia" and m["round"] == 3:
            assert minutes(m["kickoff"]) <= minutes("15:00")
    assert out["penalties"]["min_daylight_margin"] >= 0
    assert out["penalties"]["breaks"] <= 20


def test_big_league_goes_through_light_model():
    teams = [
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
        "Wigry",
    ]
    d = {
        "teams": teams,
        "legs": 1,
        "objectives": ["breaks"],
        "allowed_times": TIMES,
        "unlit_stadiums": ["Wigry", "Stal", "Korona"],
        "team_cities": {"Wigry": "Suwalki", "Stal": "Mielec"},
        "season_start": "2026-10-10",
        "hot_clubs": ["Legia", "Lech", "Rakow"],
        "hot_rounds": [1, 8, 15],
    }
    out = run(d, time_limit=15)
    assert out["status"] == "FEASIBLE"
    inst = parse_instance(d)
    ms = [Match(m["round"], m["home"], m["away"], kickoff=m["kickoff"]) for m in out["matches"]]
    assert extras_violations(inst, inst.extras, ms) == []
    assert out["penalties"]["hot_matches"] == 3
    assert out["penalties"]["breaks"] <= 24
