from __future__ import annotations

import pytest

pytest.importorskip("fastapi")
from fastapi.testclient import TestClient

from matchwright.api import app

client = TestClient(app)
TEAMS = ["Legia", "Polonia", "Wisla", "Lech", "Rakow", "Jagiellonia", "Pogon", "Gornik"]


def test_health():
    assert client.get("/api/health").json() == {"status": "ok"}


def test_solve_feasible():
    data = {"teams": TEAMS, "legs": 1, "tv_picks": [{"id": "TV1", "round": 3, "teams": ["Legia", "Wisla"]}]}
    out = client.post("/api/solve", json={"data": data, "time_limit": 5}).json()
    assert out["status"] == "FEASIBLE"
    assert len(out["matches"]) == 28


def test_solve_conflict():
    data = {
        "teams": TEAMS,
        "legs": 1,
        "tv_picks": [
            {"id": "TV1", "round": 1, "teams": ["Legia", "Wisla"]},
            {"id": "TV2", "round": 1, "teams": ["Lech", "Rakow"]},
            {"id": "TV3", "round": 1, "teams": ["Jagiellonia", "Pogon"]},
            {"id": "TV4", "round": 5, "teams": ["Polonia", "Gornik"]},
            {"id": "TV5", "round": 2, "teams": ["Legia", "Lech"]},
        ],
    }
    out = client.post("/api/solve", json={"data": data, "time_limit": 5}).json()
    assert out["status"] == "INFEASIBLE_PROVEN"
    assert sorted(out["conflict"]) == ["TV1", "TV2", "TV3", "TV4"]


def test_invalid_input():
    out = client.post("/api/solve", json={"data": {"teams": TEAMS[:7]}}).json()
    assert out["status"] == "INVALID_INPUT"
    out = client.post("/api/solve", json={"data": {"tv_picks": []}}).json()
    assert out["status"] == "INVALID_INPUT"


def test_examples():
    items = client.get("/api/examples").json()
    assert items
    assert client.get(f"/api/examples/{items[0]['name']}").json()["teams"]
    assert client.get("/api/examples/..%2Fsecret").status_code in (400, 404)


def test_conflict_for_home_rules_and_security_pair():
    data = {
        "teams": TEAMS,
        "legs": 1,
        "home_required": [{"id": "N1", "team": "Legia", "rounds": [3]}, {"id": "N2", "team": "Polonia", "rounds": [3]}],
        "security_pairs": [{"id": "B1", "teams": ["Legia", "Polonia"]}],
    }
    out = client.post("/api/solve", json={"data": data, "time_limit": 5}).json()
    assert out["status"] == "INFEASIBLE_PROVEN"
    assert sorted(out["conflict"]) == ["B1", "N1", "N2"]


def test_bundled_examples_always_available():
    names = {it["name"] for it in client.get("/api/examples").json()}
    assert {"basic", "tv-clash", "league-16"} <= names
    data = client.get("/api/examples/security-clash").json()
    out = client.post("/api/solve", json={"data": data, "time_limit": 5}).json()
    assert out["status"] == "INFEASIBLE_PROVEN" and sorted(out["conflict"]) == ["B1", "N1", "N2"]


def test_export_xlsx():
    import io

    from openpyxl import load_workbook

    data = client.get("/api/examples/basic").json()
    out = client.post("/api/solve", json={"data": data, "time_limit": 5}).json()
    r = client.post("/api/export/xlsx", json={"data": data, "matches": out["matches"]})
    assert r.status_code == 200 and r.headers["content-type"].startswith("application/vnd.openxml")
    wb = load_workbook(io.BytesIO(r.content))
    assert wb.sheetnames == ["Terminarz", "Macierz dom-wyjazd", "Warunki"]
    assert wb["Terminarz"].max_row == 1 + len(out["matches"])
    matrix = wb["Macierz dom-wyjazd"]
    total = next(row for row in matrix.iter_rows(values_only=True) if row[0] == "Razem")[-1]
    assert total == out["penalties"]["breaks"]


def test_export_xlsx_in_english():
    import io

    from openpyxl import load_workbook

    data = client.get("/api/examples/basic").json()
    out = client.post("/api/solve", json={"data": data, "time_limit": 5}).json()
    r = client.post("/api/export/xlsx", json={"data": data, "matches": out["matches"], "lang": "en"})
    assert r.status_code == 200 and 'filename="schedule.xlsx"' in r.headers["content-disposition"]
    wb = load_workbook(io.BytesIO(r.content))
    assert wb.sheetnames == ["Schedule", "Home-away matrix", "Constraints"]
    assert [c.value for c in wb["Schedule"][1]][:5] == ["Round", "Home", "Away", "TV", "Notes"]
    matrix = wb["Home-away matrix"]
    assert matrix.freeze_panes == "B2"
    total = next(row for row in matrix.iter_rows(values_only=True) if row[0] == "Total")[-1]
    assert total == out["penalties"]["breaks"]
    texts = [row[2] for row in wb["Constraints"].iter_rows(min_row=2, values_only=True)]
    assert any("never host in the same round" in t for t in texts)
    assert (
        client.post("/api/export/xlsx", json={"data": data, "matches": out["matches"], "lang": "de"}).status_code == 422
    )
