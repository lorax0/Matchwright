import { useState, type ReactNode } from "react";
import { useTranslation } from "react-i18next";
import type { SolveResult, TestData } from "../../lib/api";
import { downloadCsv, downloadXlsx } from "../../lib/download";
import ConflictReport from "../ConflictReport";
import { Button, ErrorText, cx } from "../ui";
import HomeAwayMatrix from "./HomeAwayMatrix";
import RefereeTable from "./RefereeTable";
import RoundsView from "./RoundsView";

const STATUS_STYLE: Record<string, string> = {
  FEASIBLE: "bg-pitch-50 text-pitch-800 ring-pitch-200",
  INFEASIBLE_PROVEN: "bg-rose-50 text-rose-800 ring-rose-200",
  UNKNOWN: "bg-amber-50 text-amber-800 ring-amber-200",
  INVALID_INPUT: "bg-amber-50 text-amber-800 ring-amber-200",
};

const DOT: Record<string, string> = {
  FEASIBLE: "bg-pitch-500",
  INFEASIBLE_PROVEN: "bg-rose-500",
  UNKNOWN: "bg-amber-500",
  INVALID_INPUT: "bg-amber-500",
};

interface ResultProps {
  result: SolveResult;
  data: TestData;
  onRemove: (id: string) => void;
  busy: boolean;
}

function Stat({ label, value, note }: { label: string; value: ReactNode; note?: string }) {
  return (
    <div className="rounded-xl bg-slate-50 p-3 ring-1 ring-slate-200/70">
      <div className="text-2xl font-bold tracking-tight text-slate-900 tabular-nums">{value}</div>
      <div className="text-xs font-medium text-slate-600">{label}</div>
      {note && <div className="mt-0.5 text-[11px] text-slate-400">{note}</div>}
    </div>
  );
}

type Tab = "matrix" | "rounds" | "referees";

export default function ResultView({ result, data, onRemove, busy }: ResultProps) {
  const { t, i18n } = useTranslation();
  const [tab, setTab] = useState<Tab>("matrix");
  const p = result.penalties;
  const hasRefs = !!p?.referee_stats;
  const view = tab === "referees" && !hasRefs ? "matrix" : tab;
  const num = (n: number) => n.toLocaleString(i18n.resolvedLanguage === "pl" ? "pl-PL" : "en-GB");
  const tabs: [Tab, string][] = [
    ["matrix", t("result.tabMatrix")],
    ["rounds", t("result.tabRounds")],
  ];
  if (hasRefs) tabs.push(["referees", t("result.tabReferees")]);

  return (
    <>
      <div
        className={cx(
          "flex flex-wrap items-center gap-x-3 gap-y-1 rounded-xl px-4 py-3 ring-1",
          STATUS_STYLE[result.status],
        )}
      >
        <span className={cx("size-2.5 rounded-full", DOT[result.status])} />
        <b>{t(`status.${result.status}`)}</b>
        {result._meta && (
          <span className="text-sm opacity-80">
            {result._meta.time.toFixed(1)} s{result._meta.optimal ? ` · ${t("result.optimal")}` : ""}
          </span>
        )}
      </div>

      {p && (
        <div className="mt-4 grid grid-cols-2 gap-3 sm:grid-cols-3 xl:grid-cols-4">
          {p.breaks !== undefined && <Stat label={t("result.breaks")} value={p.breaks} note={t("result.breaksNote")} />}
          {p.hot_matches !== undefined && <Stat label={t("result.hotMatches")} value={p.hot_matches} />}
          {p.holiday_hot_away !== undefined && <Stat label={t("result.holidayAway")} value={p.holiday_hot_away} />}
          {p.referee_km !== undefined && <Stat label={t("result.refereeKm")} value={`${num(p.referee_km)} km`} />}
          {p.min_daylight_margin !== undefined && (
            <Stat
              label={t("result.daylight")}
              value={`${p.min_daylight_margin} min`}
              note={t("result.unlitGames", { count: p.unlit_home_matches ?? 0 })}
            />
          )}
        </div>
      )}

      {result.reason && <ErrorText>{result.reason}</ErrorText>}
      {result.status === "INFEASIBLE_PROVEN" && (
        <ConflictReport ids={result.conflict} data={data} onRemove={onRemove} busy={busy} />
      )}
      {result.matches && (
        <>
          <div className="mt-6 mb-3 flex flex-wrap items-center justify-between gap-3">
            <div className="flex rounded-lg bg-slate-100 p-1" role="tablist">
              {tabs.map(([id, label]) => (
                <button
                  key={id}
                  role="tab"
                  aria-selected={view === id}
                  onClick={() => setTab(id)}
                  className={cx(
                    "rounded-md px-3 py-1.5 text-sm font-semibold transition",
                    view === id ? "bg-white text-slate-900 shadow-sm" : "text-slate-500 hover:text-slate-800",
                  )}
                >
                  {label}
                </button>
              ))}
            </div>
            <div className="flex gap-2">
              <Button size="sm" onClick={() => downloadCsv(result.matches!, t)}>
                CSV
              </Button>
              <Button size="sm" onClick={() => downloadXlsx(data, result.matches!, t)}>
                XLSX
              </Button>
            </div>
          </div>
          {view === "matrix" && <HomeAwayMatrix teams={data.teams} matches={result.matches} />}
          {view === "rounds" && (
            <RoundsView
              matches={result.matches}
              data={data}
              holidayRounds={result.holidays?.map((h) => [h.round, h.name] as [number, string])}
            />
          )}
          {view === "referees" && p?.referee_stats && <RefereeTable stats={p.referee_stats} num={num} />}
        </>
      )}
    </>
  );
}
