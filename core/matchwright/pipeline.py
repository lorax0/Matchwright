"""From input JSON to result JSON: the pipeline shared by the CLI and the HTTP API."""

from __future__ import annotations

import logging
import time
from collections.abc import Callable
from typing import Any

from matchwright.instance import InvalidInput, parse_instance
from matchwright.io import result_to_dict
from matchwright.result import INFEASIBLE_PROVEN, UNKNOWN, SolveResult
from matchwright.scheduling.conflict import find_conflict
from matchwright.scheduling.strategy import solve
from matchwright.withdrawal import solve_withdrawal

log = logging.getLogger(__name__)

MALFORMED = (KeyError, TypeError, ValueError, AttributeError, IndexError)


def default_time_limit(n_teams: int, in_season: bool = False) -> float:
    if n_teams <= 8:
        return 8.0
    return 15.0 if in_season else 30.0


def run(
    data: dict[str, Any],
    time_limit: float | None = None,
    workers: int = 2,
    conflict: bool = True,
    on_update: Callable[[dict[str, Any]], None] | None = None,
) -> dict[str, Any]:
    """Solve one league. ``on_update`` receives every intermediate result."""
    started = time.monotonic()
    if isinstance(data, dict) and data.get("withdrawn"):
        limit = time_limit or default_time_limit(len(data.get("teams", [])), in_season=True)
        try:
            return solve_withdrawal(data, limit, workers, on_update)
        except (InvalidInput, *MALFORMED) as e:
            return {"status": "INVALID_INPUT", "reason": f"withdrawn: {e}"}
    try:
        inst = parse_instance(data)
    except InvalidInput as e:
        return {"status": "INVALID_INPUT", "reason": str(e)}
    except MALFORMED as e:
        return {"status": "INVALID_INPUT", "reason": f"malformed data: {type(e).__name__}: {e}"}

    deadline = started + (time_limit or default_time_limit(inst.n, inst.mode == "in_season"))

    def emit(res: SolveResult) -> None:
        if on_update:
            on_update(result_to_dict(res))

    try:
        res = solve(inst, deadline=deadline, workers=workers, on_improve=emit)
    except NotImplementedError as e:
        log.warning("not supported: %s", e)
        res = SolveResult(UNKNOWN)

    if res.status == INFEASIBLE_PROVEN and conflict:
        emit(res)
        left = deadline - time.monotonic() - 0.5
        res.conflict = find_conflict(inst, time_limit=max(0.5, left), workers=workers)
    out = result_to_dict(res)
    if inst.holiday_names and res.matches:
        out["holidays"] = [{"round": r, "name": name} for r, name in sorted(inst.holiday_names.items())]
    return out | {"_meta": {"time": round(time.monotonic() - started, 2), "optimal": res.optimal}}
