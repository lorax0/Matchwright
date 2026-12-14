import { useMemo } from "react";
import { useTranslation } from "react-i18next";
import type { Match, TestData } from "../../lib/api";
import { holidayName, holidayRound, type Holiday } from "../editors/ExtrasEditor";
import { Tag, cx } from "../ui";

export default function RoundsView({
  matches,
  data,
  holidayRounds,
}: {
  matches: Match[];
  data: TestData;
  holidayRounds?: [number, string][];
}) {
  const { t } = useTranslation();
  const teams = data.teams;
  const hot = new Set((data.hot_clubs as string[] | undefined) ?? []);
  const hotRounds = new Set((data.hot_rounds as number[] | undefined) ?? []);
  const holidays = new Map<number, string>(
    holidayRounds ??
      ((data.hot_holidays as Holiday[] | undefined) ?? [])
        .filter((h) => holidayRound(h) !== undefined)
        .map((h) => [holidayRound(h)!, holidayName(h)] as [number, string]),
  );
  const byRound = useMemo(() => {
    const g = new Map<number, Match[]>();
    for (const m of matches) g.set(m.round, [...(g.get(m.round) ?? []), m]);
    return [...g.entries()].sort((a, b) => a[0] - b[0]);
  }, [matches]);
  return (
    <div className="grid gap-3 sm:grid-cols-2 2xl:grid-cols-3">
      {byRound.map(([r, ms]) => (
        <div key={r} className="rounded-xl p-3 ring-1 ring-slate-200">
          <div className="mb-2 flex items-center justify-between gap-2">
            <h4 className="text-sm font-bold text-slate-900">
              {t("common.round")} {r}
            </h4>
            {ms[0]?.date && <span className="text-xs text-slate-400 tabular-nums">{ms[0].date}</span>}
          </div>
          {(hotRounds.has(r) || holidays.has(r)) && (
            <div className="mb-2 flex flex-wrap gap-1">
              {hotRounds.has(r) && <Tag tone="amber">{t("rounds.prime")}</Tag>}
              {holidays.has(r) && <Tag tone="sky">{holidays.get(r) || t("rounds.holiday")}</Tag>}
            </div>
          )}
          <ul className="space-y-1 text-sm">
            {ms.map((m) => (
              <li
                key={`${m.home}-${m.away}`}
                className={cx(
                  "flex flex-wrap items-baseline gap-x-1.5",
                  hot.has(m.home) && hot.has(m.away) && "font-semibold text-amber-800",
                )}
              >
                {m.kickoff && <span className="w-11 shrink-0 text-xs text-slate-400 tabular-nums">{m.kickoff}</span>}
                <span>
                  {m.home} – {m.away}
                </span>
                {m.referee && <span className="text-xs text-slate-400">· {m.referee}</span>}
                {m.sunset && (
                  <span className="text-xs text-slate-400" title={t("rounds.unlit")}>
                    · ☀ {m.sunset}
                  </span>
                )}
              </li>
            ))}
            {teams
              .filter((team) => !ms.some((m) => m.home === team || m.away === team))
              .map((team) => (
                <li key={`bye-${team}`} className="text-xs text-slate-400">
                  {t("rounds.bye", { team })}
                </li>
              ))}
          </ul>
        </div>
      ))}
    </div>
  );
}
