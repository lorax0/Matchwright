"""From input JSON to result JSON."""

from __future__ import annotations

import time
from collections.abc import Callable
from typing import Any

from matchwright.instance import InvalidInput, parse_instance
from matchwright.io import result_to_dict
from matchwright.scheduling.model import ScheduleModel

MALFORMED = (KeyError, TypeError, ValueError, AttributeError, IndexError)


def default_time_limit(n_teams: int) -> float:
    return 8.0 if n_teams <= 8 else 30.0


def run(
    data: dict[str, Any],
    time_limit: float | None = None,
    workers: int = 2,
    conflict: bool = True,
    on_update: Callable[[dict[str, Any]], None] | None = None,
) -> dict[str, Any]:
    """Solve one league."""
    started = time.monotonic()
    try:
        inst = parse_instance(data)
    except InvalidInput as e:
        return {"status": "INVALID_INPUT", "reason": str(e)}
    except MALFORMED as e:
        return {"status": "INVALID_INPUT", "reason": f"malformed data: {type(e).__name__}: {e}"}

    res = ScheduleModel(inst).solve(time_limit=time_limit or default_time_limit(inst.n), workers=workers)
    out = result_to_dict(res)
    if on_update:
        on_update(out)
    return out | {"_meta": {"time": round(time.monotonic() - started, 2), "optimal": res.optimal}}
