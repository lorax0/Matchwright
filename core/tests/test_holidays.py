import pytest

from matchwright.check import violations
from matchwright.instance import InvalidInput, parse_instance
from matchwright.pipeline import run
from matchwright.result import Match

T = [
    "Legia",
    "Lech",
    "Gornik",
    "Piast",
    "Ruch",
    "GKS",
    "Rakow",
    "Pogon",
    "Jagiellonia",
    "Cracovia",
    "Wisla",
    "Widzew",
    "Motor",
    "Korona",
    "Zaglebie",
    "Stal",
]
SLASK = ["Gornik", "Piast", "Ruch", "GKS", "Rakow"]
BARB = {"id": "BARB", "name": "Barbórka", "date": "2026-12-04", "clubs": SLASK, "hard": True}


def league(**extra) -> dict:
    return {"teams": T, "legs": 1, "objectives": ["breaks"], "season_start": "2026-08-28"} | extra


def home_in(out: dict, r: int) -> set[str]:
    return {m["home"] for m in out["matches"] if m["round"] == r}


def test_date_maps_to_nearest_round():
    inst = parse_instance(league(hot_holidays=[BARB]))
    assert inst.holiday_names == {15: "Barbórka"}
    assert {(z.id, z.team, z.rounds) for z in inst.home_required} == {("BARB", c, (15,)) for c in SLASK}


def test_hard_holiday_is_plain_k14_and_keeps_quality():
    inst = parse_instance(league(hot_holidays=[BARB]))
    assert inst.extras is None
    out = run(league(hot_holidays=[BARB]), time_limit=20)
    assert out["status"] == "FEASIBLE"
    assert set(SLASK) <= home_in(out, 15)
    assert out["penalties"]["breaks"] == 14
    assert out["holidays"] == [{"round": 15, "name": "Barbórka"}]


def test_hard_holiday_in_conflict_report():
    tv = [{"id": "TV1", "round": 15, "teams": ["Gornik", "Piast"]}]
    out = run(league(hot_holidays=[BARB], tv_picks=tv), time_limit=20)
    assert out["status"] == "INFEASIBLE_PROVEN"
    assert sorted(out["conflict"]) == ["BARB", "TV1"]


def test_soft_holiday_uses_its_own_clubs():
    soft = {"name": "Barbórka", "round": 15, "clubs": SLASK}
    out = run(league(hot_holidays=[soft]), time_limit=20)
    assert out["status"] == "FEASIBLE"
    assert out["penalties"]["holiday_hot_away"] == 0
    assert set(SLASK) <= home_in(out, 15)


def test_soft_holiday_gives_way_to_tv_pick():
    soft = {"name": "Barbórka", "round": 15, "clubs": SLASK}
    tv = [{"id": "TV1", "round": 15, "teams": ["Gornik", "Piast"]}]
    out = run(league(hot_holidays=[soft], tv_picks=tv), time_limit=20)
    assert out["status"] == "FEASIBLE"
    assert out["penalties"]["holiday_hot_away"] == 1


def test_checker_reports_broken_hard_holiday():
    inst = parse_instance(
        {"teams": ["A", "B", "C", "D"], "hot_holidays": [{"id": "SW", "round": 1, "clubs": ["A", "B"], "hard": True}]}
    )
    ms = [
        Match(1, "A", "C"),
        Match(1, "D", "B"),
        Match(2, "A", "B"),
        Match(2, "C", "D"),
        Match(3, "A", "D"),
        Match(3, "B", "C"),
    ]
    assert any("[SW]" in v for v in violations(inst, ms))


@pytest.mark.parametrize(
    "holiday, reason",
    [
        ({"round": 1, "date": "2026-08-28"}, "exactly one"),
        ({"date": "2026-02-30"}, "YYYY-MM-DD"),
        ({"date": "2030-01-01"}, "outside the season"),
        ({"round": 1, "clubs": ["Barcelona"]}, "league teams"),
        ({"round": 1, "hard": True}, "needs 'clubs'"),
        ({"id": "TV1", "round": 1, "clubs": ["Legia"], "hard": True}, "duplicate id"),
    ],
)
def test_bad_holidays(holiday, reason):
    data = league(hot_holidays=[holiday], tv_picks=[{"id": "TV1", "round": 2, "teams": ["Legia", "Lech"]}])
    with pytest.raises(InvalidInput, match=reason):
        parse_instance(data)
