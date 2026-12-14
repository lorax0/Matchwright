import { useTranslation } from "react-i18next";
import type { RefereeStat } from "../../lib/api";

export default function RefereeTable({ stats, num }: { stats: RefereeStat[]; num: (n: number) => string }) {
  const { t } = useTranslation();
  const max = Math.max(...stats.map((s) => s.km));
  return (
    <div className="overflow-x-auto rounded-xl ring-1 ring-slate-200">
      <table className="w-full text-sm">
        <thead className="bg-slate-50 text-left text-xs font-semibold text-slate-500">
          <tr>
            <th className="px-4 py-2">{t("refs.referee")}</th>
            <th className="px-4 py-2">{t("refs.city")}</th>
            <th className="px-4 py-2">{t("refs.games")}</th>
            <th className="px-4 py-2">{t("refs.km")}</th>
            <th className="w-1/3 px-4 py-2" />
          </tr>
        </thead>
        <tbody>
          {stats.map((s) => (
            <tr key={s.id} className="border-t border-slate-100">
              <td className="px-4 py-2 font-semibold text-slate-900">{s.id}</td>
              <td className="px-4 py-2">{s.city}</td>
              <td className="px-4 py-2 tabular-nums">{s.matches}</td>
              <td className="px-4 py-2 tabular-nums">{num(s.km)}</td>
              <td className="px-4 py-2">
                <div className="h-2 rounded-full bg-slate-100">
                  <div
                    className="h-2 rounded-full bg-pitch-500"
                    style={{ width: `${max ? (100 * s.km) / max : 0}%` }}
                  />
                </div>
              </td>
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}
