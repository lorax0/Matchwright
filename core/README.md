# core: the Matchwright solver

Schedules a football league with CP-SAT (Google OR-Tools). It reads a JSON file with teams and
constraints. It writes one of three things: a schedule; a proof that no schedule exists, with the
smallest set of conflicting constraints; or the reason the input was rejected.

- [Running](#running)
- [Input and output](#input-and-output)
- [Package layout](#package-layout)
- [Solving methods](#solving-methods)
- [Adding a constraint](#adding-a-constraint)
- [Development](#development)
- [Benchmarks](#benchmarks)

## Running

```bash
uv venv --python 3.12 .venv && source .venv/bin/activate
uv pip install -e ".[dev]"

matchwright --input examples/basic.json --output result.json
matchwright --input data.json --output result.json --time-limit 10 --verbose
uvicorn matchwright.api:app --port 8000      # HTTP API used by the web app
```

| Option | Meaning |
|---|---|
| `--input`, `--output` | input and result files (required) |
| `--time-limit` | budget in seconds; by default 8 s up to 8 teams, 15 s for a mid-season change and 30 s otherwise |
| `--workers` | CP-SAT threads (default 2) |
| `--no-conflict` | do not explain infeasible inputs |
| `-v`, `--verbose` | log search progress |

The solver writes every improved schedule immediately and atomically (to a temporary file, then
`os.replace`). An interrupted run therefore always leaves the latest valid result.

## Input and output

Every constraint carries an `id`, and that id is how conflicts are reported.

| Field | Meaning |
|---|---|
| `teams`, `legs` | team names; `"legs": 2` makes the second half mirror the first |
| `tv_picks` | `{"id": "TV1", "round": 3, "teams": ["Legia", "Lech"], "home": "Lech"}`: the match must be played in that round, optionally with that host |
| `security_pairs` | `{"id": "B1", "teams": ["Legia", "Polonia"]}`: never both at home in the same round |
| `security_groups` | `{"id": "G1", "teams": [...], "max_home": 2}`: at most `max_home` of the group at home per round |
| `max_streak` | maximum consecutive home or away games, default 3 |
| `home_forbidden`, `home_required` | `{"id": "Z1", "team": "Wisla", "rounds": [2, 3]}` |
| `forbidden_match` | `{"id": "F1", "teams": ["Legia", "Lech"], "rounds": [1, 2]}` |
| `separated_matches` | `{"id": "R1", "matches": [["Legia", "Lech"], ["Wisla", "Cracovia"]], "min_gap": 3}` |
| `allow_byes` | required for an odd number of teams; one team rests every round |
| `mode`, `previous_schedule`, `played_rounds`, `new_tv_picks` | mid-season change: `"mode": "in_season"` |
| `withdrawn` | a club withdraws after round `played_rounds` |
| `objectives` | what to optimise, see below |
| `max_breaks_per_team` | the per-team limit used by the `team_breaks` objective |

Objectives:

| Name | Goal |
|---|---|
| `breaks` | fewest breaks (a break is two consecutive games at the same venue) |
| `edge_breaks` | no breaks in the first or last round |
| `team_breaks` | at most `max_breaks_per_team` breaks per team |
| `half_balance` | home and away games balanced within each half of a leg |

Objectives are soft: they only enter the objective function, so they never make an input infeasible.
With several objectives, `edge_breaks`, `team_breaks` and `half_balance` come first and the total
number of breaks comes second.

The result has a `status`:
- `FEASIBLE` with `matches` and `penalties`;
- `INFEASIBLE_PROVEN` with `conflict`, the ids of an irreducible set of conflicting constraints;
- `INVALID_INPUT` with `reason`;
- `UNKNOWN` when time ran out before anything was found or proven.

### Referees, marquee matches, holidays and kick-off times

All of these fields are optional. Without them the solver takes the same path as for a plain league.

| Field | Meaning |
|---|---|
| `referees` | `[{"id": "S1", "city": "Warszawa", "unavailable_rounds": [3]}]` |
| `strict_referees` | `true`: equal load (±1) and no referee for the same team in consecutive rounds become hard rules instead of penalties |
| `team_cities` | `{"Legia": "Warszawa"}`; missing cities come from the club table in `extras/geo.py` |
| `city_coords` | `{"Nowe Miasto": [52.1, 20.3]}` for cities outside the table |
| `hot_clubs`, `hot_rounds` | crowd-pulling clubs and the rounds with the largest audience |
| `hot_holidays` | `8`, `{"round": 8, "name": "Easter"}` or `{"id": "BARB", "name": "Barbórka", "date": "2026-12-04", "clubs": ["Gornik", "Piast"], "hard": true}` |
| `allowed_times` | kick-off times, e.g. `["12:30", "15:00", "17:30", "20:00"]`; at most `max_same_kickoff` (default 2) games share a slot |
| `latest_kickoff` | `{"Gornik": {"6": "13:00"}}`: the latest kick-off for a host in a round |
| `unlit_stadiums` | clubs without floodlights; their home games must end before sunset |
| `season_start`, `round_interval_days`, `round_dates` | date of round 1 (default `2026-07-24`), days between rounds (7), explicit dates such as `{"20": "2027-02-27"}` |
| `match_minutes` | kick-off to final whistle, default 120 |
| `weights` | objective weights; defaults: `hot_match` 1000, `holiday_home` 500, `referee_balance` 300, `referee_repeat` 300, `breaks` 20, `referee_10km` 1, `kickoff_late` 1 |

With referees, every match gets a `referee`. `penalties` then also contains `hot_matches`,
`holiday_hot_away`, `referee_km`, `referee_km_max`, `referee_load` and `referee_stats`.

With kick-off times, every match gets `kickoff` and `date`, plus `sunset` at an unlit stadium.
`penalties` then also contains `unlit_home_matches` and `min_daylight_margin`, the smallest gap in
minutes between the final whistle and sunset.

**Holidays.** A holiday is given either by `round` or by `date`. A `date` maps to the nearest round,
counted from `season_start`. By default a holiday applies to the hot clubs; `clubs` overrides that
(for example, Silesian clubs on St. Barbara's Day).
- Without `hard`, every one of those clubs playing away adds a penalty.
- With `"hard": true`, the clubs must play at home. The holiday then becomes an ordinary
  `home_required` constraint under the holiday's id. Every method enforces it, the checker verifies
  it, and it can appear in `conflict`. For example, a broadcaster picking Górnik–Piast for that round
  gives `["BARB", "TV1"]`.

The result's `holidays` field lists the holiday rounds.

**Sunset by city.** Poland has a single time zone, but the sun sets earlier in the east. On 12
December it sets at 15:05 in Suwałki, 15:23 in Warsaw and 15:53 in Zgorzelec. `extras/kickoff.py`
computes sunset from the host's coordinates and the round's date (NOAA formula, with daylight saving
time). In the same round, an unlit game may therefore start at 13:30 in Zgorzelec but no later than
12:30 in Suwałki.

## Package layout

```
JSON ─► validate ─► instance ─► scheduling.strategy ─► method ─► check ─► io ─► JSON
                                        └── infeasible ──► scheduling.conflict
```

| Module | Responsibility |
|---|---|
| `cli.py`, `pipeline.py` | command line and the pipeline shared with the API: time budget, intermediate results, conflicts |
| `api.py`, `export.py` | FastAPI app for the web UI; Excel export in Polish or English |
| `validate.py`, `instance.py` | input validation (`InvalidInput`) and the typed `Instance` |
| `result.py`, `io.py` | statuses, `Match`, `SolveResult`; JSON output with atomic writes |
| `check.py` | independent checker of every hard rule |
| `withdrawal.py` | club withdrawal: a dedicated model that allows any number of byes |
| `scheduling/model.py` | main CP-SAT model, including the `explain` mode used for conflicts |
| `scheduling/quality.py` | breaks and soft objectives, in the model and on a finished schedule |
| `scheduling/strategy.py` | picks the method for an instance |
| `scheduling/levels.py` | exact break minimisation for a single round robin |
| `scheduling/hap.py`, `scheduling/two_phase.py` | two-phase method: home/away pattern first, then matches |
| `scheduling/cap.py` | per-team break caps for large leagues |
| `scheduling/repair.py` | mid-season repair by large neighbourhood search |
| `scheduling/conflict.py` | irreducible set of conflicting constraints |
| `extras/config.py` | parsing of the optional fields, metrics and the referee checker |
| `extras/model.py` | joint model of schedule, referees, kick-off times and marquee matches |
| `extras/kickoff.py`, `extras/geo.py` | kick-off times and sunset; club cities and distances |

### Main model

Variables exist only for the first leg:
- `x[i,j,r] = 1` when team i hosts j in round r;
- `h[i,r] = Σ_j x[i,j,r]`.

The second leg mirrors the first without new variables: `X(i,j,r+L) = x[j,i,r]` and
`home(i,r+L) = ¬h[i,r]`. Every constraint is written through `X()`, `home()` and `away()`, so it
works for one leg and for two.

| Constraint | Formulation |
|---|---|
| one game per round | exactly one per team (at most one with byes) |
| round robin | every pair meets exactly once per leg |
| TV pick | `X(a,b,r) + X(b,a,r) = 1`; with a host, `X(h,g,r) = 1` |
| security pair or group | `Σ home(t,r) ≤ max_home` (1 for a pair) |
| streak | in every window of `max_streak + 1` rounds, at most `max_streak` home and at most `max_streak` away |
| home forbidden or required | `home(t,r)` fixed to 0 or 1 |
| forbidden and separated matches | `meet(a,b,r) = 0`; `meet(p1,r1) + meet(p2,r2) ≤ 1` when `abs(r1 − r2) < min_gap` |
| byes | odd N: a separate away variable and explicit byes (one per round, one per team per leg) |
| mid-season | played rounds are fixed; the objective counts previous-schedule games that moved |

## Solving methods

`scheduling.strategy.solve` picks the method from what the input asks for:

| Case | Method |
|---|---|
| club withdrawal (`withdrawn`) | `withdrawal.py`, chosen in `pipeline.py` |
| mid-season change | `scheduling/repair.py` |
| referees, marquee matches, soft holidays or kick-off times | `extras/model.py` |
| `breaks` only, more than 16 teams or two legs | `scheduling/cap.py` |
| no objective | main model, first schedule found |
| `breaks` only, single leg | `scheduling/levels.py` |
| other objectives | main model, then `scheduling/two_phase.py` |

**Level decomposition** (`levels.py`). Sub-problem (B, k) asks for a schedule with at most B breaks
in which the team with the most breaks has exactly k.
- In a round robin, two teams with the same pattern can never meet, so at most two teams have no
  breaks.
- If z teams have no breaks, the total is (N − z) + Σ max(0, breaks_i − 1).

Stating these relations explicitly speeds CP-SAT up dramatically. They are exact, so an infeasible
sub-problem is a proof. The search starts from the lowest levels and small k. Optimality is proven
once every sub-problem below the incumbent is closed.

**Two-phase** (`two_phase.py`, `hap.py`).
1. A pattern-only model looks for a home/away pattern cheaper than the best known schedule.
2. The main model fits matches to that pattern.

When no matches fit, CP-SAT returns the part of the pattern responsible, and that part is excluded
from the next attempt.

**Per-team break caps** (`cap.py`). A lighter model uses "pair meets in round" and "team plays at
home" variables, which halves the number of match variables. It runs a cascade of caps k = 2, 3, …
on first-leg breaks per team:
- a cap that is too tight is rejected in a fraction of a second;
- the first feasible cap is optimised for the rest of the budget;
- if there is still no schedule halfway through, a fallback model without a cap starts.

**Mid-season repair** (`repair.py`). Each step is the main model with only a few rounds freed:
- rounds where the previous schedule breaks the new constraints;
- rounds already changed in the incumbent;
- a few random rounds.

All other rounds are fixed to the previous schedule. Two threads share the incumbent. When the whole
remaining season is free and the sub-problem finishes with a proof, the result is optimal.

**Referees, marquee matches and kick-off times** (`extras/model.py`). This is one joint model of the
schedule, kick-off times and referee assignment. Its variables are "referee s takes the game hosted by
i in round r" and "the game hosted by i in round r starts at time t". A referee's travel is the round
trip from their city to the host's stadium.

The joint model is several times larger than the schedule alone, so it is warm-started:
1. **Schedule with marquee matches and holidays (35% of the budget).** From 12 teams up, this step
   uses the light model from `cap.py`: the cap cascade first, then a `LightModel` with the same cap.
   That model adds marquee matches, holidays and a guarantee that kick-off times can be assigned. The
   guarantee is a Hall condition; a host's allowed times are always a prefix of the list, so checking
   prefixes is enough.
2. **Kick-off times and referees for the fixed schedule (15%).**
3. **The joint model**, with that solution as a hint.

**Club withdrawal** (`withdrawal.py`). Played rounds stay unchanged and the withdrawn club's future
games are cancelled. The remaining pairs are rescheduled after `played_rounds`, at most one game per
team per round and with any number of byes.
- Variables exist only for future games.
- Played games enter the constraints as constants, so streaks and security groups work across the
  boundary without special cases.
- A bye interrupts a streak.

The objective is to keep as many games as possible in the same round with the same host. For
example, with 16 teams over 25 rounds, a club withdrawing after round 10, a stadium closure and a new
TV request, the solver finds 8 changes and proves that minimal in about 3 s on 2 cores.

**Conflicts** (`conflict.py`). In `explain` mode every constraint with an id gets an assumption
literal.
1. CP-SAT returns a subset of the assumptions that is enough for infeasibility.
2. Constraints are dropped one at a time as long as the rest stays infeasible.

The result is irreducible: remove any one of its constraints and a schedule exists.

Every schedule from a helper model (`cap.py`, `repair.py`, `extras/model.py`) passes
`check.violations` before it is written.

## Adding a constraint

Example: "a team can't host in two given rounds".

1. **Input** (`validate.py`, `instance.py`): a frozen dataclass with an `id`, parsing, validation and
   an entry in `Instance.conditions()`, so that the constraint can appear in `conflict`.
2. **Model** (`scheduling/model.py`): an `_add_<name>` method called from `_add_conditions`. Guard
   every constraint with `.only_enforce_if(self._enf(id))`; conflict explanations then cover the new
   constraint automatically.
3. **Checker** (`check.py`): a function added to `violations` that returns messages of the form
   `"<rule> [<id>]: <description>"`.
4. **Helper models**: if the constraint depends only on the home/away pattern, add it to `hap.py`.
   For large leagues, also add it to `cap.py`. Without that, a helper model can return a schedule that
   `check.py` will reject.
5. **Tests**: a violating schedule in `tests/test_checker.py` and an instance the solver must satisfy
   in `tests/test_conditions.py`.
6. **Web app** (optional): a form in `web/src/components/editors/ConditionsEditor.tsx` and a
   description in `web/src/components/ConflictReport.tsx`.

## Development

```bash
pytest                                        # unit, integration and performance tests (~4 min)
ruff check . && ruff format --check .         # lint and formatting
mypy                                          # type checking
python scripts/fuzz.py --seeds 0 50 --jobs 4  # randomised end-to-end testing
```

| Test file | What it covers |
|---|---|
| `test_checker.py` | every hard rule on a schedule that breaks it; rejected inputs |
| `test_schedule.py`, `test_conditions.py` | basic leagues, every constraint, objectives, conflicts and their irreducibility |
| `test_strategies.py` | break caps and mid-season repair on seeded instances; repair reaches the full model's optimum |
| `test_extras.py`, `test_kickoff.py`, `test_holidays.py` | referees, marquee matches, kick-off times and floodlights, holidays |
| `test_withdrawal.py` | club withdrawal |
| `test_api.py` | HTTP API and Excel export |
| `test_performance.py` | time and quality regression thresholds |

`scripts/fuzz.py` generates random and extreme inputs for every path. It runs each through the CLI
and checks the result:
- schedules with the rule checker;
- infeasibility and conflict minimality with an independent CP-SAT model that uses a different
  formulation;
- optimality on small instances.

`matchwright.check.violations(inst, matches)` works on any schedule, including one loaded from a
result file.

## Benchmarks

Measured on 2 CPU cores:

| Case | Result |
|---|---|
| 16 teams, single leg, fewest breaks | 14 breaks, proven optimal in 6–10 s |
| 24 teams, single leg, 14 s | 34–38 breaks |
| 24 teams, two legs, 14 s | 76–88 breaks |
| Mid-season repair, 16 teams | always optimal |
| Mid-season repair, 25 teams | within 0–3 changes of the optimum |
| Club withdrawal, 16 teams, 25 rounds | 8 changes, proven minimal, ~3 s |
| 8 teams, two legs, 6 referees, marquee matches, 30 s | 18 breaks (the optimum without extras), every possible marquee match, 9–10 games per referee |
| 8 teams, two legs, kick-off times, 3 unlit stadiums, 20 s | 18 breaks, every game ends before sunset |
| 16 teams, single leg, kick-off times, 15 s | 18 breaks (optimum 14), every marquee match |
| 16 teams, two legs, 10 referees, 55 s | 46 breaks (optimum 28) |
