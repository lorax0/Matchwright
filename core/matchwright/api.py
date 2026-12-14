"""HTTP API for the operator app: ``uvicorn matchwright.api:app``.

Environment:
    MATCHWRIGHT_EXAMPLES  example directories separated by ``os.pathsep`` (default: ``core/examples``)
    MATCHWRIGHT_WEB_DIST  built frontend served at ``/`` when present (default: ``web/dist``)
"""

from __future__ import annotations

import json
import os
import re
from pathlib import Path
from typing import Any, Literal

from fastapi import FastAPI, HTTPException, Response
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field

from matchwright import __version__
from matchwright.export import to_xlsx
from matchwright.pipeline import run

ROOT = Path(__file__).resolve().parents[1]
EXAMPLE_DIRS = [Path(p) for p in os.environ.get("MATCHWRIGHT_EXAMPLES", str(ROOT / "examples")).split(os.pathsep) if p]
WEB_DIST = Path(os.environ.get("MATCHWRIGHT_WEB_DIST", ROOT.parent / "web" / "dist"))
MAX_TIME_LIMIT = 120.0
EXAMPLE_NAME = re.compile(r"[a-z0-9]+(?:-[a-z0-9]+)*")
EXAMPLE_FIELDS = ("name", "teams", "legs", "status", "description", "description_en")
XLSX = "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"
XLSX_FILE = {"pl": "terminarz", "en": "schedule"}

app = FastAPI(title="Matchwright", version=__version__)


class SolveRequest(BaseModel):
    data: dict[str, Any] = Field(description="league definition, see the README")
    time_limit: float | None = Field(None, gt=0, le=MAX_TIME_LIMIT, description="seconds; default depends on size")
    conflict: bool = Field(True, description="explain infeasible inputs")


class ExportRequest(BaseModel):
    data: dict[str, Any] = Field(description="league definition the schedule was built for")
    matches: list[dict[str, Any]] = Field(description="scheduled matches: round, home, away")
    lang: Literal["pl", "en"] = Field("pl", description="workbook language")


@app.get("/api/health")
def health() -> dict[str, str]:
    return {"status": "ok"}


@app.get("/api/examples")
def examples() -> list[dict[str, Any]]:
    out: list[dict[str, Any]] = []
    for root in EXAMPLE_DIRS:
        index = root / "index.json"
        if index.is_file():
            out += [{k: item.get(k) for k in EXAMPLE_FIELDS} for item in json.loads(index.read_text(encoding="utf-8"))]
    return out


@app.get("/api/examples/{name}")
def example(name: str) -> dict[str, Any]:
    if not EXAMPLE_NAME.fullmatch(name):
        raise HTTPException(400, "invalid example name")
    for root in EXAMPLE_DIRS:
        path = root / f"{name}.json"
        if path.is_file():
            return json.loads(path.read_text(encoding="utf-8"))
    raise HTTPException(404, f"no example named {name}")


@app.post("/api/solve")
def solve(req: SolveRequest) -> dict[str, Any]:
    return run(req.data, time_limit=req.time_limit, conflict=req.conflict)


@app.post("/api/export/xlsx")
def export_xlsx(req: ExportRequest) -> Response:
    try:
        body = to_xlsx(req.data, req.matches, req.lang)
    except (KeyError, TypeError, ValueError) as e:
        raise HTTPException(400, f"malformed data: {e!r}") from e
    disposition = f'attachment; filename="{XLSX_FILE[req.lang]}.xlsx"'
    return Response(body, media_type=XLSX, headers={"Content-Disposition": disposition})


if WEB_DIST.is_dir():
    app.mount("/", StaticFiles(directory=WEB_DIST, html=True), name="web")
