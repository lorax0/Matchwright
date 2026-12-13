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
