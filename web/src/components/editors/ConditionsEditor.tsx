import { useState, type FormEvent } from "react";
import { useTranslation } from "react-i18next";
import type { TestData } from "../../lib/api";
import { describe, kindLabel, type ListName } from "../ConflictReport";
import { roundsOf } from "./TvPicksEditor";
import { Button, Card, Chip, ErrorText, Field, Muted, Row, Tag } from "../ui";

const KINDS = [
  "security_pairs",
  "security_groups",
  "home_required",
  "home_forbidden",
  "forbidden_match",
  "separated_matches",
] as const satisfies readonly ListName[];
type Kind = (typeof KINDS)[number];

const PREFIX: Record<Kind, string> = {
  security_pairs: "B",
  security_groups: "G",
  home_required: "N",
  home_forbidden: "Z",
  forbidden_match: "M",
  separated_matches: "R",
};

type Item = Record<string, any> & { id: string };

interface Props {
  data: TestData;
  onChange: (list: Kind, items: Item[]) => void;
  conflict?: string[];
}

export function parseRounds(text: string, max: number): number[] | null {
  const out = new Set<number>();
  for (const part of text.split(/[,\s]+/).filter(Boolean)) {
    const m = part.match(/^(\d+)(?:-(\d+))?$/);
    if (!m) return null;
    const a = Number(m[1]);
    const b = m[2] ? Number(m[2]) : a;
    if (a < 1 || b > max || a > b) return null;
    for (let r = a; r <= b; r++) out.add(r);
  }
  return out.size ? [...out].sort((x, y) => x - y) : null;
}

function items(data: TestData, kind: Kind): Item[] {
  return (data[kind] as Item[] | undefined) ?? [];
}

function nextId(data: TestData, kind: Kind): string {
  const used = new Set(KINDS.flatMap((k) => items(data, k).map((c) => c.id)));
  let k = items(data, kind).length + 1;
  while (used.has(`${PREFIX[kind]}${k}`)) k++;
  return `${PREFIX[kind]}${k}`;
}

function TeamSelect({
  teams,
  value,
  onChange,
  exclude = [],
}: {
  teams: string[];
  value: string;
  onChange: (v: string) => void;
  exclude?: string[];
}) {
  return (
    <select value={value} onChange={(e) => onChange(e.target.value)}>
      <option value="">—</option>
      {teams
        .filter((x) => x === value || !exclude.includes(x))
        .map((x) => (
          <option key={x} value={x}>
            {x}
          </option>
        ))}
    </select>
  );
}

export default function ConditionsEditor({ data, onChange, conflict }: Props) {
  const { t } = useTranslation();
  const teams = data.teams;
  const R = roundsOf(data);
  const [kind, setKind] = useState<Kind>("security_pairs");
  const [a, setA] = useState("");
  const [b, setB] = useState("");
  const [c, setC] = useState("");
  const [d, setD] = useState("");
  const [group, setGroup] = useState<string[]>([]);
  const [num, setNum] = useState(1);
  const [rounds, setRounds] = useState("");
  const [error, setError] = useState<string | null>(null);

  const inConflict = new Set(conflict ?? []);
  const all = KINDS.flatMap((k) => items(data, k).map((item) => ({ list: k, item })));

  function reset() {
    setA("");
    setB("");
    setC("");
    setD("");
    setGroup([]);
    setRounds("");
    setError(null);
  }

  function add(e: FormEvent) {
    e.preventDefault();
    const fail = (msg: string) => setError(msg);
    const pair = (x: string, y: string, what = t("cond.bothTeams")) =>
      !x || !y ? t("cond.errPick", { what }) : x === y ? t("common.errSelf") : null;
    const rs = parseRounds(rounds, R);
    const roundsErr = t("cond.errRounds", { max: R });
    const id = nextId(data, kind);
    let item: Item;
    switch (kind) {
      case "security_pairs": {
        const err = pair(a, b);
        if (err) return fail(err);
        item = { id, teams: [a, b] };
        break;
      }
      case "security_groups":
        if (group.length < 2) return fail(t("cond.errGroup"));
        if (num < 0 || num >= group.length) return fail(t("cond.errLimit", { max: group.length - 1 }));
        item = { id, teams: group, max_home: num };
        break;
      case "home_required":
      case "home_forbidden":
        if (!a) return fail(t("cond.errTeam"));
        if (!rs) return fail(roundsErr);
        item = { id, team: a, rounds: rs };
        break;
      case "forbidden_match": {
        const err = pair(a, b);
        if (err) return fail(err);
        if (!rs) return fail(roundsErr);
        item = { id, teams: [a, b], rounds: rs };
        break;
      }
      case "separated_matches": {
        const err = pair(a, b, t("cond.firstMatch")) ?? pair(c, d, t("cond.secondMatch"));
        if (err) return fail(err);
        if ([a, b].sort().join() === [c, d].sort().join()) return fail(t("cond.errSame"));
        if (num < 1 || num >= R) return fail(t("cond.errGap", { max: R - 1 }));
        item = {
          id,
          matches: [
            [a, b],
            [c, d],
          ],
          min_gap: num,
        };
        break;
      }
    }
    onChange(kind, [...items(data, kind), item]);
    reset();
  }

  return (
    <Card title={t("cond.title")} count={all.length}>
      {all.length === 0 && <Muted>{t("cond.empty")}</Muted>}
      {all.length > 0 && (
        <ul className="space-y-0.5">
          {all.map(({ list, item }) => (
            <Row
              key={item.id}
              highlight={inConflict.has(item.id)}
              removeLabel={t("cond.remove")}
              onRemove={() =>
                onChange(
                  list,
                  items(data, list).filter((x) => x.id !== item.id),
                )
              }
            >
              <Tag>{kindLabel(list, t)}</Tag> <b className="text-slate-900">{item.id}</b>
              <span className="text-slate-600">: {describe({ list, item }, t)}</span>
            </Row>
          ))}
        </ul>
      )}

      <form className="mt-4 flex flex-wrap items-end gap-2 border-t border-slate-100 pt-4" onSubmit={add}>
        <Field label={t("cond.kind")}>
          <select
            value={kind}
            onChange={(e) => {
              setKind(e.target.value as Kind);
              reset();
              setNum(1);
            }}
          >
            {KINDS.map((k) => (
              <option key={k} value={k}>
                {kindLabel(k, t)}
              </option>
            ))}
          </select>
        </Field>

        {(kind === "security_pairs" || kind === "forbidden_match" || kind === "separated_matches") && (
          <>
            <Field label={kind === "separated_matches" ? t("cond.match1") : t("common.team")}>
              <TeamSelect teams={teams} value={a} onChange={setA} exclude={[b]} />
            </Field>
            <Field label={kind === "security_pairs" ? t("common.and") : t("common.vs")}>
              <TeamSelect teams={teams} value={b} onChange={setB} exclude={[a]} />
            </Field>
          </>
        )}
        {kind === "separated_matches" && (
          <>
            <Field label={t("cond.match2")}>
              <TeamSelect teams={teams} value={c} onChange={setC} exclude={[d]} />
            </Field>
            <Field label={t("common.vs")}>
              <TeamSelect teams={teams} value={d} onChange={setD} exclude={[c]} />
            </Field>
            <Field label={t("cond.gap")}>
              <input
                type="number"
                min={1}
                max={R - 1}
                value={num}
                className="w-16"
                onChange={(e) => setNum(Number(e.target.value))}
              />
            </Field>
          </>
        )}
        {(kind === "home_required" || kind === "home_forbidden") && (
          <Field label={t("common.team")}>
            <TeamSelect teams={teams} value={a} onChange={setA} />
          </Field>
        )}
        {(kind === "home_required" || kind === "home_forbidden" || kind === "forbidden_match") && (
          <Field label={t("cond.rounds")}>
            <input
              type="text"
              className="w-32"
              placeholder={t("cond.roundsPlaceholder")}
              value={rounds}
              onChange={(e) => setRounds(e.target.value)}
            />
          </Field>
        )}
        {kind === "security_groups" && (
          <>
            <div className="flex w-full flex-wrap gap-1.5">
              {teams.map((x) => (
                <Chip
                  key={x}
                  on={group.includes(x)}
                  onToggle={() => setGroup(group.includes(x) ? group.filter((y) => y !== x) : [...group, x])}
                >
                  {x}
                </Chip>
              ))}
            </div>
            <Field label={t("cond.maxHosts")}>
              <input
                type="number"
                min={0}
                value={num}
                className="w-16"
                onChange={(e) => setNum(Number(e.target.value))}
              />
            </Field>
          </>
        )}
        <Button type="submit">+ {t("common.add")}</Button>
      </form>
      {error && <ErrorText>{error}</ErrorText>}
    </Card>
  );
}
