"""Seeded random leagues shaped like real large-league fixtures lists."""

from __future__ import annotations

import random

NAMES = [
    "Arka",
    "Bruk-Bet",
    "Chrobry",
    "Puszcza",
    "Odra",
    "Motor",
    "Stal",
    "GKS",
    "Znicz",
    "Resovia",
    "Wigry",
    "Olimpia",
    "Sandecja",
    "Warta",
    "Hutnik",
    "Unia",
    "Polonia",
    "Skra",
    "Kotwica",
    "Pogon",
    "Avia",
    "Lechia",
    "Gwardia",
    "Zawisza",
    "Wisla",
    "Piast",
]


def generate(n: int, legs: int, rnd: random.Random, picks: int = 15, pairs: int = 4, forbidden: int = 8) -> dict:
    teams = rnd.sample(NAMES, n)
    rounds = (n - 1 if n % 2 == 0 else n) * legs
    tv, busy, used = [], set(), set()
    while len(tv) < picks:
        a, b = rnd.sample(teams, 2)
        r = rnd.randint(1, rounds)
        if (r, a) in busy or (r, b) in busy or frozenset((a, b)) in used:
            continue
        busy |= {(r, a), (r, b)}
        used.add(frozenset((a, b)))
        pick = {"id": f"TV{100 + len(tv)}", "round": r, "teams": [a, b]}
        if rnd.random() < 0.4:
            pick["home"] = rnd.choice([a, b])
        tv.append(pick)
    pool = rnd.sample(teams, len(teams))
    return {
        "teams": teams,
        "legs": legs,
        "allow_byes": n % 2 == 1,
        "max_streak": 3,
        "objectives": ["breaks"],
        "tv_picks": tv,
        "security_pairs": [{"id": f"B{100 + i}", "teams": pool[2 * i : 2 * i + 2]} for i in range(pairs)],
        "security_groups": [{"id": "G100", "teams": rnd.sample(teams, 4), "max_home": 2}],
        "home_forbidden": [
            {"id": f"Z{100 + i}", "team": rnd.choice(teams), "rounds": [rnd.randint(1, rounds)]}
            for i in range(forbidden)
        ],
        "separated_matches": [{"id": "R100", "matches": [rnd.sample(teams, 2), rnd.sample(teams, 2)], "min_gap": 3}],
    }
