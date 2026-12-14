import json
import time
from pathlib import Path

from matchwright.pipeline import run

EXAMPLES = Path(__file__).resolve().parents[1] / "examples"
TEAMS16 = [f"T{i}" for i in range(16)]


def timed(data: dict, limit: float) -> tuple[dict, float]:
    t0 = time.monotonic()
    out = run(data, time_limit=limit)
    return out, time.monotonic() - t0


def check(what: str, was: float, now: float, limit: float) -> None:
    assert now <= limit, f"performance regression: {what}: was {was}, now {now:.2f} (limit {limit})"


def test_league16_optimum_with_proof():
    data = json.loads((EXAMPLES / "league-16.json").read_text())
    out, dt = timed(data, 20)
    check("16 teams, breaks", 14, out["penalties"]["breaks"], 14)
    assert out["_meta"]["optimal"], "performance regression: 16 teams no longer proves optimality"
    check("16 teams, time [s]", 6.3, dt, 15)


def test_conflict_is_fast():
    data = json.loads((EXAMPLES / "tv-clash.json").read_text())
    out, dt = timed(data, 10)
    assert out["status"] == "INFEASIBLE_PROVEN"
    check("conflict size", 4, len(out["conflict"]), 4)
    check("conflict time [s]", 0.4, dt, 3)


def test_league16_two_legs_quality():
    out, _ = timed({"teams": TEAMS16, "legs": 2, "objectives": ["breaks"]}, 8)
    assert out["status"] == "FEASIBLE"
    check("16 teams, two legs, 8 s, breaks", 48, out["penalties"]["breaks"], 58)


def test_withdrawal_optimum_is_fast():
    prev = run({"teams": TEAMS16[:8], "legs": 1, "objectives": ["breaks"]}, time_limit=5)["matches"]
    prev = [{k: m[k] for k in ("round", "home", "away")} for m in prev]
    moved = next(g for g in prev if g["round"] == 6 and "T7" not in (g["home"], g["away"]))
    data = {
        "teams": TEAMS16[:8],
        "legs": 1,
        "mode": "in_season",
        "played_rounds": 3,
        "previous_schedule": prev,
        "withdrawn": "T7",
        "new_tv_picks": [{"id": "TV9", "round": 4, "teams": [moved["home"], moved["away"]]}],
    }
    out, dt = timed(data, 10)
    assert out["status"] == "FEASIBLE" and out["_meta"]["optimal"]
    check("withdrawal, time [s]", 0.03, dt, 3)
