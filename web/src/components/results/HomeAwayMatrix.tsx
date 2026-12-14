import { useMemo } from "react";
import { useTranslation } from "react-i18next";
import type { Match } from "../../lib/api";
import { cx } from "../ui";

function Swatch({ className }: { className: string }) {
  return <i className={cx("matrix-cell inline-block h-3.5 min-w-3.5 rounded-sm align-middle", className)} />;
}

export default function HomeAwayMatrix({ teams, matches }: { teams: string[]; matches: Match[] }) {
  const { t } = useTranslation();
  const rounds = useMemo(() => [...new Set(matches.map((m) => m.round))].sort((a, b) => a - b), [matches]);
  const venue = useMemo(() => {
    const v = new Map<string, { home: boolean; opp: string }>();
    for (const m of matches) {
      v.set(`${m.home}|${m.round}`, { home: true, opp: m.away });
      v.set(`${m.away}|${m.round}`, { home: false, opp: m.home });
    }
    return v;
  }, [matches]);
  const H = t("matrix.homeShort"),
    A = t("matrix.awayShort");
  const hasByes = matches.length < (teams.length * rounds.length) / 2;

  return (
    <div>
      <div className="overflow-x-auto rounded-xl ring-1 ring-slate-200">
        <table className="border-collapse">
          <thead>
            <tr className="bg-slate-50">
              <th className="sticky left-0 z-10 bg-slate-50" />
              {rounds.map((r) => (
                <th key={r} className="px-0.5 py-1.5 text-[11px] font-semibold text-slate-500">
                  {r}
                </th>
              ))}
            </tr>
          </thead>
          <tbody>
            {teams.map((team) => (
              <tr key={team}>
                <th className="sticky left-0 z-10 bg-white px-3 text-left text-sm font-semibold whitespace-nowrap text-slate-700">
                  {team}
                </th>
                {rounds.map((r, k) => {
                  const cell = venue.get(`${team}|${r}`);
                  const prev = k > 0 ? venue.get(`${team}|${rounds[k - 1]}`) : undefined;
                  const isBreak = cell && prev && cell.home === prev.home;
                  return (
                    <td
                      key={r}
                      className={cx("matrix-cell", cell ? (cell.home ? "H" : "A") : "P", isBreak && "break")}
                      title={
                        cell ? t(cell.home ? "matrix.homeVs" : "matrix.awayAt", { team: cell.opp }) : t("matrix.bye")
                      }
                    >
                      {cell ? (cell.home ? H : A) : "–"}
                    </td>
                  );
                })}
              </tr>
            ))}
          </tbody>
        </table>
      </div>
      <div className="mt-3 flex flex-wrap gap-4 text-xs text-slate-500">
        <span className="flex items-center gap-1.5">
          <Swatch className="H" /> {t("matrix.home")}
        </span>
        <span className="flex items-center gap-1.5">
          <Swatch className="A" /> {t("matrix.away")}
        </span>
        {hasByes && (
          <span className="flex items-center gap-1.5">
            <Swatch className="P ring-1 ring-slate-200" /> {t("matrix.byeLegend")}
          </span>
        )}
        <span className="flex items-center gap-1.5">
          <Swatch className="H break" /> {t("matrix.break")}
        </span>
      </div>
    </div>
  );
}
