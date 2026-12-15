# web: Matchwright operator app

A web app for the league scheduler, using the solver API from `../core`. Built with React, Vite,
TypeScript, Tailwind CSS v4 and i18next; the UI is available in Polish and English (switch in the header,
remembered in the browser, defaults to the browser language).

- load a bundled example (8–25 teams, infeasible cases, referees, holidays) or paste JSON;
- edit constraints in forms:
  - TV picks, with collision warnings;
  - security pairs and groups;
  - home-required and home-forbidden rounds;
  - forbidden and separated matches;
- marquee matches, holidays (St. Barbara's Day, Independence Day and Christmas presets), kick-off
  times, unlit stadiums and referees;
- solve and re-solve after every change;
- read the conflict report: each clashing constraint described in plain language, with
  "remove and re-solve" in one click;
- check the home/away matrix with breaks highlighted, the round list with kick-offs, sunset, holidays
  and referees, and the referee table;
- export to CSV and XLSX (schedule, coloured matrix, referees, constraints).

## Development

```bash
# terminal 1: API
cd ../core && uv pip install -e ".[api]" && uvicorn solver.api:app --port 8000

# terminal 2: frontend with hot reload; /api is proxied to :8000
npm install
npm run dev            # http://localhost:5173
```

## Single process

```bash
npm run build          # creates web/dist
cd ../core && uvicorn solver.api:app --port 8000   # the app is served at http://localhost:8000/
```

Or the whole stack in Docker from the repository root: `docker compose up --build -d`.

## Structure

```
src/App.tsx                         page layout, input state and solving
src/lib/api.ts                      API types and calls
src/lib/csv.ts, download.ts          CSV export and file downloads
src/i18n/                           i18next setup and the pl/en translations
src/components/ui.tsx               shared Tailwind components
src/components/Header.tsx           logo and language switch
src/components/ConflictReport.tsx   conflict report with "remove and re-solve"
src/components/editors/             TV picks, other constraints, extras (referees, holidays, kick-offs)
src/components/results/             result summary, home/away matrix, rounds, referee table
src/**/*.test.ts                    unit tests (Vitest)
```

`npm test` runs the unit tests (Vitest), `npm run check` type-checks and verifies formatting (Prettier), and
`npm run format` fixes formatting.

The input is kept as JSON text (visible under "JSON data (advanced)"). The forms only edit that text, so the app
accepts every input field, including fields the forms don't cover.
