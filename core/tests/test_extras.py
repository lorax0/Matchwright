import pytest

from matchwright.check import violations
from matchwright.extras.config import metrics, referee_violations
from matchwright.extras.geo import km
from matchwright.instance import InvalidInput, parse_instance
from matchwright.pipeline import run
from matchwright.result import Match

T8 = ["Legia", "Polonia", "Wisla", "Lech", "Rakow", "Jagiellonia", "Pogon", "Gornik"]
REFS = [
    {"id": f"S{k + 1}", "city": c} for k, c in enumerate(["Warszawa", "Krakow", "Lodz", "Wroclaw", "Gdansk", "Lublin"])
]


def data(**kw):
    return {"teams": T8, "legs": 1} | kw


def test_plain_data_has_no_extras():
    assert parse_instance(data(tv_picks=[{"id": "TV1", "round": 1, "teams": ["Legia", "Lech"]}])).extras is None


def test_distance_warszawa_krakow():
    assert 245 < km((52.23, 21.01), (50.06, 19.94)) < 260


@pytest.mark.parametrize(
    "bad, reason",
    [
        ({"hot_clubs": ["Barcelona"]}, "hot_clubs"),
        ({"hot_rounds": [99]}, "outside"),
        ({"referees": REFS[:3]}, "needs 4 referees"),
        ({"referees": [*REFS, {"id": "S9", "city": "Atlantyda"}]}, "unknown city"),
        ({"referees": REFS, "team_cities": {"Legia": "Atlantyda"}}, "unknown city"),
    ],
)
def test_bad_extras_are_invalid_input(bad, reason):
    with pytest.raises(InvalidInput, match=reason):
        parse_instance(data(**bad))


def test_unknown_club_needs_team_cities():
    with pytest.raises(InvalidInput, match="no city for Nowy"):
        parse_instance({"teams": [*T8[:7], "Nowy"], "legs": 1, "referees": REFS})
    inst = parse_instance(
        {
            "teams": [*T8[:7], "Nowy"],
            "legs": 1,
            "referees": REFS,
            "team_cities": {"Nowy": "Nowe Miasto"},
            "city_coords": {"Nowe Miasto": [52.1, 20.3]},
        }
    )
    assert inst.extras.team_city["Nowy"] == "nowe miasto"


def test_referee_checker_finds_violations():
    inst = parse_instance(data(referees=REFS, strict_referees=True))
    ms = [
        Match(1, "Legia", "Lech", "S1"),
        Match(1, "Wisla", "Rakow", "S3"),
        Match(1, "Pogon", "Gornik", "S3"),
        Match(1, "Polonia", "Jagiellonia", None),
    ]
    v = " | ".join(referee_violations(inst, inst.extras, ms))
    assert "own city" in v and "2 matches in round 1" in v and "no referee" in v


def test_joint_schedule_referees_and_hot_rounds():
    d = data(
        legs=2,
        objectives=["breaks"],
        strict_referees=True,
        referees=REFS,
        hot_clubs=["Legia", "Lech", "Wisla"],
        hot_rounds=[1, 4, 7],
        hot_holidays=[{"round": 10, "name": "Wielkanoc"}],
    )
    out = run(d, time_limit=12)
    assert out["status"] == "FEASIBLE"
    inst = parse_instance(d)
    ms = [Match(m["round"], m["home"], m["away"], m.get("referee")) for m in out["matches"]]
    assert violations(inst, ms) == []
    assert referee_violations(inst, inst.extras, ms) == []
    pen = out["penalties"]
    assert pen["hot_matches"] == 3
    assert pen == {**pen, **metrics(inst.extras, ms)}
    assert pen["referee_load"][1] - pen["referee_load"][0] <= 1


def test_holidays_put_hot_clubs_at_home():
    d = data(hot_clubs=["Legia", "Lech"], hot_holidays=[2, 5])
    out = run(d, time_limit=5)
    home = {(m["home"], m["round"]) for m in out["matches"]}
    assert all((c, r) in home for c in ("Legia", "Lech") for r in (2, 5))
    assert out["penalties"]["holiday_hot_away"] == 0
