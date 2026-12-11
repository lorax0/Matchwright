"""Solver statuses and the result shared by every search strategy."""

from __future__ import annotations

from dataclasses import dataclass, field

FEASIBLE = "FEASIBLE"
INFEASIBLE_PROVEN = "INFEASIBLE_PROVEN"
UNKNOWN = "UNKNOWN"


@dataclass
class Match:
    round: int
    home: str
    away: str
    referee: str | None = None
    kickoff: str | None = None
    info: dict | None = None


@dataclass
class SolveResult:
    status: str
    matches: list[Match] = field(default_factory=list)
    breaks: int | None = None
    conflict: list[str] | None = None
    optimal: bool = False
    wall_time: float = 0.0
    changes: int | None = None
    extras: dict | None = None
