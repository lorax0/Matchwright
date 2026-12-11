"""Command line entry point: ``matchwright --input data.json --output result.json``."""

from __future__ import annotations

import argparse
import logging
import sys
import time

from matchwright.io import read_json, write_json_atomic
from matchwright.pipeline import run


def main(argv: list[str] | None = None) -> int:
    started = time.monotonic()
    parser = argparse.ArgumentParser(prog="matchwright", description="Football league schedule optimizer")
    parser.add_argument("--input", required=True, help="league definition (JSON)")
    parser.add_argument("--output", required=True, help="where to write the result (JSON)")
    parser.add_argument(
        "--time-limit", type=float, default=None, help="total time budget in seconds (default depends on league size)"
    )
    parser.add_argument("--workers", type=int, default=2, help="CP-SAT worker threads")
    parser.add_argument("--no-conflict", action="store_true", help="skip explaining infeasible inputs")
    parser.add_argument("-v", "--verbose", action="store_true", help="log search progress")
    args = parser.parse_args(argv)
    logging.basicConfig(level=logging.DEBUG if args.verbose else logging.WARNING, format="  [%(name)s] %(message)s")

    def on_update(out: dict) -> None:
        write_json_atomic(args.output, out)
        print(f"  {out['status']} {_scores(out)} t={time.monotonic() - started:.1f}s", file=sys.stderr)

    out = run(
        read_json(args.input),
        time_limit=args.time_limit,
        workers=args.workers,
        conflict=not args.no_conflict,
        on_update=on_update,
    )
    meta = out.pop("_meta", {})
    write_json_atomic(args.output, out)
    print(
        f"{out['status']} {_scores(out)} conflict={out.get('conflict')} "
        f"optimal={meta.get('optimal')} time={time.monotonic() - started:.2f}s",
        file=sys.stderr,
    )
    return 0


def _scores(out: dict) -> str:
    penalties = out.get("penalties", {})
    text = f"breaks={penalties.get('breaks')}"
    if "changes" in penalties:
        text += f" changes={penalties['changes']}"
    return text
