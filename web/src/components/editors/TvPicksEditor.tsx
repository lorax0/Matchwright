import { useState, type FormEvent } from "react";
import { useTranslation } from "react-i18next";
import type { TestData } from "../../lib/api";
import { Button, Card, ErrorText, Field, IconButton, Muted, cx } from "../ui";

export interface TvPick {
  id: string;
  round: number;
  teams: [string, string];
  home?: string;
}

interface Props {
  data: TestData;
  onChange: (picks: TvPick[]) => void;
  conflict?: string[];
}

export function roundsOf(data: TestData): number {
  const n = data.teams.length;
  return (data.legs ?? 1) * (n % 2 === 0 ? n - 1 : n);
}

function nextId(picks: TvPick[]): string {
  const used = new Set(picks.map((p) => p.id));
  let k = picks.length + 1;
  while (used.has(`TV${k}`)) k++;
  return `TV${k}`;
}

export default function TvPicksEditor({ data, onChange, conflict }: Props) {
  const { t } = useTranslation();
  const picks = ((data.tv_picks as TvPick[] | undefined) ?? []).slice();
  const teams = data.teams;
  const R = roundsOf(data);
  const [round, setRound] = useState(1);
  const [a, setA] = useState("");
  const [b, setB] = useState("");
  const [home, setHome] = useState("");
  const [error, setError] = useState<string | null>(null);

  function add(e: FormEvent) {
    e.preventDefault();
    if (!a || !b) return setError(t("tv.errBoth"));
    if (a === b) return setError(t("common.errSelf"));
    if (round < 1 || round > R) return setError(t("tv.errRound", { max: R }));
    const busy = picks.find((p) => p.round === round && (p.teams.includes(a) || p.teams.includes(b)));
    if (busy) return setError(t("tv.errBusy", { id: busy.id, match: busy.teams.join("–"), round }));
    const pick: TvPick = { id: nextId(picks), round, teams: [a, b] };
    if (home) pick.home = home;
    onChange([...picks, pick]);
    setError(null);
    setA("");
    setB("");
    setHome("");
  }

  function update(id: string, patch: Partial<TvPick>) {
    onChange(
      picks.map((p) => {
        if (p.id !== id) return p;
        const next = { ...p, ...patch };
        if (!next.home) delete next.home;
        return next;
      }),
    );
  }

  const sorted = picks.sort((x, y) => x.round - y.round || x.id.localeCompare(y.id));
  const inConflict = new Set(conflict ?? []);

  return (
    <Card title={t("tv.title")} count={picks.length}>
      {sorted.length === 0 && <Muted>{t("tv.empty")}</Muted>}
      {sorted.length > 0 && (
        <div className="-mx-1 overflow-x-auto">
          <table className="w-full text-sm">
            <thead>
              <tr className="text-left text-xs font-medium text-slate-500">
                <th className="px-1 pb-1">Id</th>
                <th className="px-1 pb-1">{t("common.round")}</th>
                <th className="px-1 pb-1">{t("tv.match")}</th>
                <th className="px-1 pb-1">{t("tv.host")}</th>
                <th />
              </tr>
            </thead>
            <tbody>
              {sorted.map((p) => (
                <tr key={p.id} className={cx("border-t border-slate-100", inConflict.has(p.id) && "bg-rose-50")}>
                  <td className="px-1 py-1.5 font-semibold text-slate-900">{p.id}</td>
                  <td className="px-1 py-1.5">
                    <input
                      type="number"
                      min={1}
                      max={R}
                      value={p.round}
                      className="w-16"
                      onChange={(e) => update(p.id, { round: Number(e.target.value) })}
                    />
                  </td>
                  <td className="px-1 py-1.5 whitespace-nowrap">{p.teams.join(" – ")}</td>
                  <td className="px-1 py-1.5">
                    <select value={p.home ?? ""} onChange={(e) => update(p.id, { home: e.target.value || undefined })}>
                      <option value="">{t("tv.either")}</option>
                      <option value={p.teams[0]}>{p.teams[0]}</option>
                      <option value={p.teams[1]}>{p.teams[1]}</option>
                    </select>
                  </td>
                  <td className="px-1 py-1.5 text-right">
                    <IconButton label={t("tv.remove")} onClick={() => onChange(picks.filter((q) => q.id !== p.id))} />
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}

      <form className="mt-4 flex flex-wrap items-end gap-2 border-t border-slate-100 pt-4" onSubmit={add}>
        <Field label={t("common.round")}>
          <input
            type="number"
            min={1}
            max={R}
            value={round}
            className="w-16"
            onChange={(e) => setRound(Number(e.target.value))}
          />
        </Field>
        <Field label={t("common.team")}>
          <select
            value={a}
            onChange={(e) => {
              setA(e.target.value);
              setHome("");
            }}
          >
            <option value="">—</option>
            {teams.map((x) => (
              <option key={x} value={x}>
                {x}
              </option>
            ))}
          </select>
        </Field>
        <Field label={t("common.vs")}>
          <select
            value={b}
            onChange={(e) => {
              setB(e.target.value);
              setHome("");
            }}
          >
            <option value="">—</option>
            {teams
              .filter((x) => x !== a)
              .map((x) => (
                <option key={x} value={x}>
                  {x}
                </option>
              ))}
          </select>
        </Field>
        <Field label={t("tv.host")}>
          <select value={home} onChange={(e) => setHome(e.target.value)} disabled={!a || !b}>
            <option value="">{t("tv.either")}</option>
            {a && <option value={a}>{a}</option>}
            {b && <option value={b}>{b}</option>}
          </select>
        </Field>
        <Button type="submit">+ {t("common.add")}</Button>
      </form>
      {error && <ErrorText>{error}</ErrorText>}
    </Card>
  );
}
