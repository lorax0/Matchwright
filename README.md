# Matchwright

[![pipeline](https://gitlab.com/lorax0/matchwright/badges/main/pipeline.svg)](https://gitlab.com/lorax0/matchwright/-/pipelines)
[![license](https://img.shields.io/badge/license-MIT-blue.svg)](LICENSE)
![python](https://img.shields.io/badge/python-3.11%2B-blue.svg)

**Football league fixture scheduling with constraint programming.** Matchwright builds a full season
schedule that satisfies broadcasters, police and stadium constraints, and when no schedule exists it
*proves* it and names the smallest set of requirements that clash.

Built on Google OR-Tools CP-SAT, with a bilingual (Polish/English) web app for league operators
(React, Tailwind CSS, i18next, FastAPI).

```
16 teams · 30 rounds · TV picks, derby separation, closed stadiums, max 3 home games in a row
→ schedule with the provably minimal number of home/away breaks, in seconds
```

![Conflict explanation and one-click repair](docs/images/demo.gif)

## Highlights

- **Never a false "impossible".** A league is reported infeasible only with a solver proof. The report
  is an *irreducible* conflict: drop any one listed requirement and a schedule exists
  (e.g. *"TV pick Górnik–Piast in round 15"* vs *"Silesian clubs at home on St. Barbara's Day"*).
- **Optimal, not just valid.** Fewest home/away breaks with a proof of optimality for single round-robin
  leagues (6–10 s for 16 teams), and strong results for 24-team double round-robin leagues within 14 s.
- **Mid-season repair.** A stadium closes or a broadcaster wants a new match: the schedule is repaired
  with the fewest possible changes and played rounds stay untouched. A club withdrawing after round 10
  of 25 is rescheduled with 8 changes, proven minimal, in ~3 s.
- **Real-world extras.** Referee assignment with travel distances, marquee matches in prime rounds,
  local holidays at home, and kick-off times that respect sunset: in December the sun sets ~50 minutes
  earlier in Suwałki than in Zgorzelec, which matters for stadiums without floodlights.
- **Anytime and safe.** Every improved schedule is written atomically, so an interrupted run always
  leaves the latest valid result. The CLI image runs with no network, read-only, as a non-root user.

## Quick start

**Web app** (FastAPI backend + React frontend behind nginx):

```bash
docker compose up --build -d          # http://localhost:8081  (WEB_PORT=9000 to change)
```

Load one of the bundled examples (8 to 25 teams, an infeasible case, referees, holidays), edit TV picks
and constraints, solve, inspect the home/away matrix and export to XLSX.

**CLI:**

```bash
cd core
uv venv --python 3.12 .venv && source .venv/bin/activate
uv pip install -e ".[dev]"
matchwright --input examples/basic.json --output result.json
pytest && mypy
```

**Docker CLI image:**

```bash
docker build -t matchwright core
mkdir -p io && chmod 777 io && cp core/examples/basic.json io/data.json
docker run --rm --network none --cpus 2 -m 1g --read-only --tmpfs /tmp --user 10000 \
  -v "$PWD/io:/io" matchwright --input /io/data.json --output /io/result.json
```

## Screenshots

| Fewest breaks, proven optimal | Why there is no schedule |
|---|---|
| ![Home/away matrix of a 16-team league](docs/images/schedule.png) | ![Irreducible conflict between a TV pick and a holiday](docs/images/conflict.png) |

## How it works

```
JSON ─► validate ─► pick a method ─► CP-SAT model(s) ─► independent checker ─► atomic write
                          └─ infeasible ─► assumption literals ─► deletion-minimised conflict
```

| Problem | Approach |
|---|---|
| Any league, hard constraints | One CP-SAT model; the second half of the season mirrors the first, so only half the variables exist |
| Fewest breaks, single round-robin | **Level decomposition** from round-robin theory (≥ N−2 breaks, even count, at most two teams without breaks) into small subproblems; closing every level below the incumbent proves optimality |
| Fewest breaks, large leagues | Lighter pair/venue model plus a **cascade of per-team break caps** (k = 2, 3, …): tight caps fail in milliseconds, the first feasible one narrows the search |
| Other objectives | **Two-phase**: home/away pattern first, then match assignment, with conflict-driven pattern cuts |
| Mid-season changes | **Large Neighbourhood Search**: free only the rounds that break new rules, the recently changed ones and a few random ones; minimise moved matches |
| Odd number of teams | Explicit bye state: a bye interrupts a streak and is not a break |
| Club withdrawal | Dedicated model with any number of byes; played matches enter the constraints as constants |
| Referees, kick-offs | Joint model solved in three phases: schedule, then assignment, then joint polish with hints |
| No schedule exists | Each constraint gets an assumption literal; the CP-SAT core is shrunk by deletion to an irreducible set |

Objectives (fewest breaks, no breaks at the season edges, per-team limits, balanced halves) live only in
the objective function, never as hard constraints, so they can't cause a false infeasibility.

## Verification

A solver that claims proofs needs checks independent of itself:

1. **Independent checker**: every schedule from a helper model passes `check.py` before it's written.
2. **Reference model**: a second CP-SAT model written from scratch in a different formulation
   (round as an integer + AllDifferent) confirms infeasibility, optimality and conflict irreducibility.
3. **Fuzzing** (`core/scripts/fuzz.py`): random and extreme cases across every path, including about
   50 kinds of malformed input. Fuzzing found four real bugs, each fixed and pinned by a test.
4. **Automated tests**: over 100 for the solver (rules, integration from JSON through the API to XLSX, edge
   cases, performance regression thresholds for time and quality) and unit tests for the web app.
5. **Static checks**: ruff, mypy, TypeScript in strict mode and Prettier, also run as `pre-commit` hooks.
6. **CI** (`.gitlab-ci.yml`): all of the above, plus the hardened Docker image run on a sample.

## Repository layout

| Path | Contents |
|---|---|
| [`core/`](core/README.md) | `matchwright` Python package: solver (OR-Tools CP-SAT), CLI, FastAPI, tests, fuzzer, examples |
| [`web/`](web/README.md) | Operator app (React, Vite, TypeScript, Tailwind CSS, i18next) |
| `core/Dockerfile` | Hardened CLI image (default target) and the API image (`--target api`) |
| `docker-compose.yml` | Web app: API + frontend |
| `.pre-commit-config.yaml` | ruff, Prettier and basic file checks before every commit |

Input format, solver internals, how to add a constraint and benchmarks: [`core/README.md`](core/README.md).

Originally built in a team at a 2026 football scheduling hackathon.

## License

MIT, see [`LICENSE`](LICENSE).
