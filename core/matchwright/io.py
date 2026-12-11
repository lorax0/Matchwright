"""Reading input and writing results atomically."""

from __future__ import annotations

import json
import os
import tempfile
from pathlib import Path
from typing import Any

from matchwright.result import SolveResult


def read_json(path: str | Path) -> dict[str, Any]:
    with open(path, encoding="utf-8") as f:
        return json.load(f)


def result_to_dict(res: SolveResult) -> dict[str, Any]:
    out: dict[str, Any] = {"status": res.status}
    if res.status == "FEASIBLE":
        out["matches"] = [
            {"round": int(m.round), "home": m.home, "away": m.away}
            | ({"referee": m.referee} if m.referee else {})
            | ({"kickoff": m.kickoff} if m.kickoff else {})
            | (m.info or {})
            for m in res.matches
        ]
        penalties = {}
        if res.breaks is not None:
            penalties["breaks"] = res.breaks
        if res.changes is not None:
            penalties["changes"] = res.changes
        if res.extras:
            penalties |= res.extras
        if penalties:
            out["penalties"] = penalties
    elif res.status == "INFEASIBLE_PROVEN" and res.conflict is not None:
        out["conflict"] = list(res.conflict)
    return out


def write_json_atomic(path: str | Path, data: dict[str, Any]) -> None:
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, tmp = tempfile.mkstemp(prefix=f".{path.name}.", suffix=".tmp", dir=path.parent)
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as f:
            json.dump(data, f, ensure_ascii=False)
            f.flush()
            os.fsync(f.fileno())
        os.chmod(tmp, 0o644)
        os.replace(tmp, path)
    except BaseException:
        if os.path.exists(tmp):
            os.unlink(tmp)
        raise
