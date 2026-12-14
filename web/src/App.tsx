import { useEffect, useMemo, useState } from "react";
import { useTranslation } from "react-i18next";
import { getExample, listExamples, solve, type Example, type SolveResult, type TestData } from "./lib/api";
import { LangSwitch, PitchIcon } from "./components/Header";
import { withoutCondition } from "./components/ConflictReport";
import ConditionsEditor from "./components/editors/ConditionsEditor";
import ExtrasEditor from "./components/editors/ExtrasEditor";
import TvPicksEditor, { type TvPick } from "./components/editors/TvPicksEditor";
import ResultView from "./components/results/ResultView";
import { Button, Card, ErrorText, Field, Spinner, Tag } from "./components/ui";

const SAMPLE: TestData = {
  teams: ["Legia", "Polonia", "Wisla", "Lech", "Rakow", "Jagiellonia", "Pogon", "Gornik"],
  legs: 1,
  tv_picks: [
    { id: "TV1", round: 3, teams: ["Legia", "Wisla"] },
    { id: "TV2", round: 5, teams: ["Lech", "Rakow"], home: "Lech" },
  ],
  security_pairs: [{ id: "B1", teams: ["Legia", "Polonia"] }],
  objectives: ["breaks"],
};

export default function App() {
  const { t, i18n } = useTranslation();
  const [examples, setExamples] = useState<Example[]>([]);
  const [text, setText] = useState(JSON.stringify(SAMPLE, null, 2));
  const [timeLimit, setTimeLimit] = useState("");
  const [loaded, setLoaded] = useState("sample");
  const [result, setResult] = useState<SolveResult | null>(null);
  const [solvedData, setSolvedData] = useState<TestData | null>(null);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const parsed = useMemo((): { data?: TestData; error?: string } => {
    try {
      const d = JSON.parse(text);
      if (!d || !Array.isArray(d.teams)) return { error: t("app.errTeams") };
      return { data: d };
    } catch (e) {
      return { error: t("app.errJson", { message: (e as Error).message }) };
    }
  }, [text, t]);

  function setField(field: string, value: unknown) {
    if (!parsed.data) return;
    const next: TestData = { ...parsed.data, [field]: value };
    const empty = value === "" || value === undefined || (Array.isArray(value) && value.length === 0);
    if (empty && field !== "tv_picks") delete next[field];
    setText(JSON.stringify(next, null, 2));
  }

  function setTvPicks(picks: TvPick[]) {
    setField("tv_picks", picks);
  }

  function removeAndRun(id: string) {
    if (!parsed.data) return;
    const data = withoutCondition(parsed.data, id);
    setText(JSON.stringify(data, null, 2));
    run(data);
  }

  useEffect(() => {
    listExamples()
      .then(setExamples)
      .catch(() => setExamples([]));
  }, []);

  async function loadExample(name: string) {
    if (!name) return;
    try {
      setText(JSON.stringify(await getExample(name), null, 2));
      setResult(null);
      setLoaded(name);
    } catch (e) {
      setError(String(e));
    }
  }

  async function run(override?: TestData) {
    setError(null);
    const data = override ?? parsed.data;
    if (!data) {
      setError(parsed.error ?? t("app.noData"));
      return;
    }
    setBusy(true);
    try {
      setResult(await solve(data, timeLimit ? Number(timeLimit) : undefined));
      setSolvedData(data);
    } catch (e) {
      setError(String(e));
    } finally {
      setBusy(false);
    }
  }

  const current = examples.find((ex) => ex.name === loaded);
  const description = current && (i18n.resolvedLanguage === "en" ? current.description_en : current.description);
  const conflict = result?.status === "INFEASIBLE_PROVEN" ? result.conflict : undefined;

  return (
    <div className="min-h-screen">
      <header className="bg-gradient-to-r from-pitch-900 via-pitch-800 to-pitch-700 text-white shadow-md">
        <div className="mx-auto flex max-w-screen-2xl items-center justify-between gap-4 px-6 py-4">
          <div className="flex items-center gap-3">
            <span className="grid size-11 place-items-center rounded-xl bg-white/10 ring-1 ring-white/20">
              <PitchIcon className="size-7" />
            </span>
            <div>
              <h1 className="text-xl font-bold tracking-tight">Matchwright</h1>
              <p className="text-sm text-pitch-100/90">{t("app.tagline")}</p>
            </div>
          </div>
          <LangSwitch />
        </div>
      </header>

      <main className="mx-auto grid max-w-screen-2xl gap-6 px-6 py-6 lg:grid-cols-[minmax(380px,5fr)_7fr]">
        <div className="min-w-0 space-y-4">
          <Card title={t("app.league")}>
            <Field label={t("app.example")}>
              <select onChange={(e) => loadExample(e.target.value)} value={current ? loaded : ""}>
                <option value="">{t("app.examplePlaceholder")}</option>
                {examples.map((ex) => (
                  <option key={ex.name} value={ex.name}>
                    {ex.name} · {t("common.teamsCount", { count: ex.teams })} ·{" "}
                    {t("common.legsCount", { count: ex.legs })}
                  </option>
                ))}
              </select>
            </Field>
            {description && <p className="mt-2 text-sm text-slate-600">{description}</p>}
            {parsed.data ? (
              <div className="mt-3 flex flex-wrap gap-1.5">
                <Tag tone="pitch">{t("common.teamsCount", { count: parsed.data.teams.length })}</Tag>
                <Tag tone="pitch">{t("common.legsCount", { count: parsed.data.legs ?? 1 })}</Tag>
                {parsed.data.allow_byes ? <Tag tone="pitch">{t("app.withByes")}</Tag> : null}
              </div>
            ) : (
              <ErrorText>{parsed.error}</ErrorText>
            )}
          </Card>

          {parsed.data && (
            <>
              <TvPicksEditor key={loaded} data={parsed.data} onChange={setTvPicks} conflict={conflict} />
              <ConditionsEditor key={`c-${loaded}`} data={parsed.data} onChange={setField} conflict={conflict} />
              <ExtrasEditor key={`e-${loaded}`} data={parsed.data} onChange={setField} />
            </>
          )}

          <details className="group rounded-2xl border border-slate-200 bg-white p-5 shadow-sm">
            <summary className="text-sm font-semibold text-slate-700">{t("app.json")}</summary>
            <textarea
              value={text}
              onChange={(e) => setText(e.target.value)}
              spellCheck={false}
              className="mt-3 h-96 w-full font-mono text-xs leading-relaxed"
            />
          </details>

          <div className="sticky bottom-4 z-10 flex items-end justify-between gap-3 rounded-2xl border border-slate-200 bg-white/90 p-4 shadow-lg backdrop-blur">
            <Field label={t("app.timeLimit")}>
              <input
                type="number"
                min={1}
                max={120}
                placeholder="auto"
                className="w-24"
                value={timeLimit}
                onChange={(e) => setTimeLimit(e.target.value)}
              />
            </Field>
            <Button variant="primary" size="lg" onClick={() => run()} disabled={busy}>
              {busy && <Spinner />}
              {busy ? t("app.solving") : result ? t("app.resolve") : t("app.solve")}
            </Button>
          </div>
          {error && <ErrorText>{error}</ErrorText>}
        </div>

        <div className="min-w-0">
          <div className="rounded-2xl border border-slate-200 bg-white p-6 shadow-sm lg:sticky lg:top-6">
            {!result && (
              <div className="flex flex-col items-center justify-center py-20 text-center">
                <span className="grid size-20 place-items-center rounded-full bg-pitch-50 text-pitch-600">
                  <PitchIcon className="size-11" />
                </span>
                <h2 className="mt-4 text-lg font-semibold text-slate-900">{t("app.emptyTitle")}</h2>
                <p className="mt-1 max-w-sm text-sm text-slate-500">{t("app.emptyText")}</p>
              </div>
            )}
            {result && solvedData && (
              <ResultView result={result} data={solvedData} onRemove={removeAndRun} busy={busy} />
            )}
          </div>
        </div>
      </main>

      <footer className="pb-8 text-center text-xs text-slate-400">
        Matchwright · OR-Tools CP-SAT · {t("app.footer")}
      </footer>
    </div>
  );
}
