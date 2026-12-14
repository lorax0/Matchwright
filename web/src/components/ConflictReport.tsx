import type { TFunction } from "i18next";
import { Trans, useTranslation } from "react-i18next";
import type { TestData } from "../lib/api";
import { Button, Tag } from "./ui";

const LISTS = [
  "tv_picks",
  "security_pairs",
  "security_groups",
  "home_forbidden",
  "home_required",
  "forbidden_match",
  "separated_matches",
  "hot_holidays",
] as const;
export type ListName = (typeof LISTS)[number];

export function kindLabel(list: ListName, t: TFunction): string {
  return t(`kinds.${list}`);
}

type Item = Record<string, any> & { id: string };

interface Found {
  list: ListName;
  item: Item;
}

const vs = (pair: string[]) => `${pair[0]} – ${pair[1]}`;

function teamsList(ts: string[], t: TFunction): string {
  return ts.length <= 1 ? ts.join("") : `${ts.slice(0, -1).join(", ")} ${t("common.and")} ${ts[ts.length - 1]}`;
}

function inRounds(rs: number[], t: TFunction): string {
  return t("describe.inRounds", { count: rs.length, list: [...rs].sort((a, b) => a - b).join(", ") });
}

export function describe({ list, item }: Found, t: TFunction): string {
  const teams = (ts: string[]) => teamsList(ts, t);
  switch (list) {
    case "tv_picks":
      return item.home
        ? t("describe.tvHost", { match: vs(item.teams), round: item.round, host: item.home })
        : t("describe.tvAny", { match: vs(item.teams), round: item.round });
    case "security_pairs":
      return t("describe.securityPair", { teams: teams(item.teams) });
    case "security_groups":
      return t("describe.securityGroup", { teams: teams(item.teams), max: item.max_home });
    case "home_forbidden":
      return t("describe.homeForbidden", { team: item.team, rounds: inRounds(item.rounds, t) });
    case "home_required":
      return t("describe.homeRequired", { team: item.team, rounds: inRounds(item.rounds, t) });
    case "forbidden_match":
      return t("describe.forbiddenMatch", { match: vs(item.teams), rounds: inRounds(item.rounds, t) });
    case "separated_matches":
      return t("describe.separated", { first: vs(item.matches[0]), second: vs(item.matches[1]), count: item.min_gap });
    case "hot_holidays":
      return t("describe.holiday", {
        name: item.name ?? t("describe.holidayDefault"),
        when: item.round ? t("describe.holidayRound", { round: item.round }) : item.date,
        teams: teams(item.clubs ?? []),
      });
  }
}

function scope({ list, item }: Found): { teams: string[]; rounds: number[] } {
  switch (list) {
    case "tv_picks":
      return { teams: item.teams, rounds: [item.round] };
    case "security_pairs":
    case "security_groups":
      return { teams: item.teams, rounds: [] };
    case "home_forbidden":
    case "home_required":
      return { teams: [item.team], rounds: item.rounds };
    case "forbidden_match":
      return { teams: item.teams, rounds: item.rounds };
    case "separated_matches":
      return { teams: [...item.matches[0], ...item.matches[1]], rounds: [] };
    case "hot_holidays":
      return { teams: item.clubs ?? [], rounds: item.round ? [item.round] : [] };
  }
}

export function findCondition(data: TestData, id: string): Found | undefined {
  for (const list of LISTS) {
    const item = ((data[list] as Item[] | undefined) ?? []).find((c) => typeof c === "object" && c.id === id);
    if (item) return { list, item };
  }
  return undefined;
}

export function withoutCondition(data: TestData, id: string): TestData {
  const out: TestData = { ...data };
  for (const list of LISTS) {
    const items = data[list] as Item[] | undefined;
    if (items) out[list] = items.filter((c) => typeof c !== "object" || c.id !== id);
  }
  return out;
}

interface Props {
  ids?: string[];
  data: TestData;
  onRemove?: (id: string) => void;
  busy?: boolean;
}

export default function ConflictReport({ ids, data, onRemove, busy }: Props) {
  const { t } = useTranslation();
  const box = "mt-4 rounded-xl border border-rose-200 bg-rose-50/60 p-4";
  if (!ids) {
    return (
      <div className={box}>
        <p className="text-sm text-rose-900">{t("conflict.unknown")}</p>
      </div>
    );
  }

  const found = ids.map((id) => ({ id, c: findCondition(data, id) }));
  const teams = new Set<string>();
  const rs = new Set<number>();
  for (const { c } of found) {
    if (!c) continue;
    const s = scope(c);
    s.teams.forEach((x) => teams.add(x));
    s.rounds.forEach((r) => rs.add(r));
  }
  const streak = (data.max_streak as number | undefined) ?? 3;
  const twoLegs = (data.legs ?? 1) === 2;

  return (
    <div className={box}>
      <h3 className="flex items-center gap-2 font-semibold text-rose-900">
        <svg viewBox="0 0 20 20" className="size-5 text-rose-600" fill="currentColor" aria-hidden="true">
          <path
            fillRule="evenodd"
            d="M8.5 2.9a1.7 1.7 0 0 1 3 0l6.3 11.4A1.7 1.7 0 0 1 16.3 17H3.7a1.7 1.7 0 0 1-1.5-2.6L8.5 2.9ZM10 7a1 1 0 0 0-1 1v3a1 1 0 1 0 2 0V8a1 1 0 0 0-1-1Zm0 8a1.1 1.1 0 1 0 0-2.2 1.1 1.1 0 0 0 0 2.2Z"
            clipRule="evenodd"
          />
        </svg>
        {t("conflict.title")}
      </h3>
      <p className="mt-1 text-sm text-rose-900">
        {ids.length === 1 ? (
          t("conflict.single")
        ) : (
          <Trans i18nKey="conflict.many" count={ids.length} components={{ b: <b /> }} />
        )}
      </p>
      <ol className="mt-3 space-y-2">
        {found.map(({ id, c }, k) => (
          <li
            key={id}
            className="flex items-center justify-between gap-3 rounded-lg bg-white p-3 shadow-xs ring-1 ring-rose-100"
          >
            <div className="flex min-w-0 items-start gap-3 text-sm">
              <span className="grid size-6 shrink-0 place-items-center rounded-full bg-rose-600 text-xs font-bold text-white">
                {k + 1}
              </span>
              <div>
                <div className="mb-0.5 flex items-center gap-1.5">
                  <Tag tone="rose">{c ? kindLabel(c.list, t) : t("conflict.constraint")}</Tag>
                  <b className="text-slate-900">{id}</b>
                </div>
                {c && <span className="text-slate-700">{describe(c, t)}</span>}
              </div>
            </div>
            {onRemove && c && (
              <Button size="sm" variant="danger" disabled={busy} onClick={() => onRemove(id)}>
                {t("conflict.remove")}
              </Button>
            )}
          </li>
        ))}
      </ol>
      {(rs.size > 0 || teams.size > 0) && (
        <p className="mt-3 text-xs text-slate-600">
          {rs.size > 0 &&
            `${t("conflict.rounds", { count: rs.size, list: [...rs].sort((a, b) => a - b).join(", ") })} `}
          {teams.size > 0 && t("conflict.teams", { list: [...teams].join(", ") })}
        </p>
      )}
      <p className="mt-2 text-xs text-slate-500">
        {t(twoLegs ? "conflict.rulesTwoLegs" : "conflict.rulesOneLeg", { streak })}
      </p>
    </div>
  );
}
