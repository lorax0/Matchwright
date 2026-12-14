import { useState, type FormEvent, type ReactNode } from "react";
import type { TFunction } from "i18next";
import { useTranslation } from "react-i18next";
import type { TestData } from "../../lib/api";
import { parseRounds } from "./ConditionsEditor";
import { roundsOf } from "./TvPicksEditor";
import { Button, Chip, ErrorText, Field, Muted, Row } from "../ui";

export interface Referee {
  id: string;
  city: string;
  unavailable_rounds?: number[];
}

export type Holiday =
  number | { id?: string; round?: number; date?: string; name?: string; clubs?: string[]; hard?: boolean };

const PRESETS: { key: string; date: string; clubs: RegExp | null; hard: boolean }[] = [
  {
    key: "barborka",
    date: "-12-04",
    clubs: /gornik|górnik|piast|ruch|gks|rakow|raków|podbeskidzie|odra wodz|polonia bytom/i,
    hard: true,
  },
  { key: "independence", date: "-11-11", clubs: null, hard: false },
  { key: "christmas", date: "-12-26", clubs: null, hard: false },
];

const CITIES = [
  "Warszawa",
  "Kraków",
  "Poznań",
  "Wrocław",
  "Gdańsk",
  "Gdynia",
  "Łódź",
  "Szczecin",
  "Białystok",
  "Lublin",
  "Katowice",
  "Zabrze",
  "Chorzów",
  "Gliwice",
  "Częstochowa",
  "Kielce",
  "Radom",
  "Płock",
  "Rzeszów",
  "Mielec",
  "Lubin",
  "Bielsko-Biała",
  "Bydgoszcz",
  "Toruń",
  "Olsztyn",
  "Opole",
  "Suwałki",
  "Zgorzelec",
  "Przemyśl",
  "Zamość",
  "Jelenia Góra",
];

const DEFAULT_TIMES = ["12:30", "15:00", "17:30", "20:00"];

interface Props {
  data: TestData;
  onChange: (field: string, value: unknown) => void;
}

export const holidayRound = (h: Holiday) => (typeof h === "number" ? h : h.round);
export const holidayName = (h: Holiday) => (typeof h === "number" ? "" : (h.name ?? ""));
const holidayKey = (h: Holiday) => (typeof h === "number" ? `r${h}` : `${h.round ?? h.date}-${h.name ?? ""}`);

function holidayText(h: Holiday, t: TFunction): string {
  if (typeof h === "number") return t("extras.roundN", { round: h });
  const when = h.round ? t("extras.roundN", { round: h.round }) : t("extras.dateNearest", { date: h.date });
  const who = h.clubs?.length ? ` · ${h.clubs.join(", ")}` : ` · ${t("extras.hotClubsLower")}`;
  return `${h.name ? `${h.name} · ` : ""}${when}${who}${h.hard ? ` · ${t("extras.mustHome")}` : ""}`;
}

function Section({ title, children }: { title: string; children: ReactNode }) {
  return (
    <div className="border-t border-slate-100 pt-4">
      <h3 className="mb-2 text-sm font-semibold text-slate-800">{title}</h3>
      {children}
    </div>
  );
}

export default function ExtrasEditor({ data, onChange }: Props) {
  const { t } = useTranslation();
  const R = roundsOf(data);
  const hot = (data.hot_clubs as string[] | undefined) ?? [];
  const hotRounds = (data.hot_rounds as number[] | undefined) ?? [];
  const holidays = (data.hot_holidays as Holiday[] | undefined) ?? [];
  const refs = (data.referees as Referee[] | undefined) ?? [];
  const times = (data.allowed_times as string[] | undefined) ?? [];
  const unlit = (data.unlit_stadiums as string[] | undefined) ?? [];

  const [roundsText, setRoundsText] = useState(hotRounds.join(", "));
  const [hRound, setHRound] = useState(1);
  const [hName, setHName] = useState("");
  const [hDate, setHDate] = useState("");
  const [hClubs, setHClubs] = useState<string[]>([]);
  const [hHard, setHHard] = useState(false);
  const [city, setCity] = useState("");
  const [off, setOff] = useState("");
  const [timesText, setTimesText] = useState(times.join(", "));
  const [error, setError] = useState<string | null>(null);

  const toggle = (list: string[], x: string) => (list.includes(x) ? list.filter((y) => y !== x) : [...list, x]);

  function toggleUnlit(team: string) {
    const next = toggle(unlit, team);
    onChange("unlit_stadiums", next);
    if (next.length && !times.length) {
      onChange("allowed_times", DEFAULT_TIMES);
      setTimesText(DEFAULT_TIMES.join(", "));
    }
  }

  function saveTimes() {
    const ts = timesText.split(/[,\s]+/).filter(Boolean);
    if (ts.some((x) => !/^([01]?\d|2[0-3]):[0-5]\d$/.test(x))) return setError(t("extras.errTimes"));
    setError(null);
    onChange("allowed_times", ts.map((x) => x.padStart(5, "0")).sort());
  }

  function saveRounds() {
    if (!roundsText.trim()) return onChange("hot_rounds", []);
    const rs = parseRounds(roundsText, R);
    if (!rs) return setError(t("extras.errHotRounds", { max: R }));
    setError(null);
    onChange("hot_rounds", rs);
  }

  function addHoliday(e: FormEvent) {
    e.preventDefault();
    if (!hDate && (hRound < 1 || hRound > R)) return setError(t("extras.errHoliday", { max: R }));
    if (hHard && !hClubs.length) return setError(t("extras.errHolidayClubs"));
    const name = hName.trim();
    const used = new Set(holidays.map((h) => (typeof h === "number" ? "" : h.id)));
    let id = name.replace(/\s+/g, "_").toUpperCase() || "SW";
    for (let k = 2; used.has(id); k++) id = `${id.replace(/_\d+$/, "")}_${k}`;
    const h: Holiday = {
      ...(hHard ? { id } : {}),
      ...(hDate ? { date: hDate } : { round: hRound }),
      ...(name ? { name } : {}),
      ...(hClubs.length ? { clubs: hClubs } : {}),
      ...(hHard ? { hard: true } : {}),
    };
    if (holidays.some((x) => holidayKey(x) === holidayKey(h))) return setError(t("extras.errHolidayDup"));
    setError(null);
    onChange("hot_holidays", [...holidays, h]);
    setHName("");
    setHClubs([]);
    setHHard(false);
  }

  function usePreset(key: string) {
    const p = PRESETS.find((x) => x.key === key);
    if (!p) return;
    const start = (data.season_start as string | undefined) ?? "2026-07-24";
    const year = Number(start.slice(0, 4)) + (p.date < start.slice(4) ? 1 : 0);
    setHName(t(`holidays.${p.key}`));
    setHDate(`${year}${p.date}`);
    setHClubs(p.clubs ? data.teams.filter((team) => p.clubs!.test(team)) : []);
    setHHard(p.hard);
  }

  function addReferee(e: FormEvent) {
    e.preventDefault();
    if (!city.trim()) return setError(t("extras.errCity"));
    let rs: number[] = [];
    if (off.trim()) {
      const p = parseRounds(off, R);
      if (!p) return setError(t("extras.errOff", { max: R }));
      rs = p;
    }
    const used = new Set(refs.map((r) => r.id));
    let k = refs.length + 1;
    while (used.has(`S${k}`)) k++;
    setError(null);
    onChange("referees", [
      ...refs,
      { id: `S${k}`, city: city.trim(), ...(rs.length ? { unavailable_rounds: rs } : {}) },
    ]);
    setCity("");
    setOff("");
  }

  const sampleSize = Math.floor(data.teams.length / 2) + 2;
  function sampleReferees() {
    onChange(
      "referees",
      CITIES.slice(0, sampleSize).map((c, k) => ({ id: `S${k + 1}`, city: c })),
    );
  }

  const active = hot.length + refs.length + holidays.length + times.length > 0;

  return (
    <details className="group rounded-2xl border border-slate-200 bg-white shadow-sm" open={active}>
      <summary className="flex items-center justify-between gap-3 p-5">
        <div>
          <h2 className="text-base font-semibold text-slate-900">{t("extras.title")}</h2>
          <p className="mt-0.5 text-sm text-slate-500">{t("extras.intro")}</p>
        </div>
        <svg
          viewBox="0 0 20 20"
          className="size-5 shrink-0 text-slate-400 transition group-open:rotate-180"
          fill="currentColor"
          aria-hidden="true"
        >
          <path
            fillRule="evenodd"
            d="M5.2 7.2a1 1 0 0 1 1.4 0L10 10.6l3.4-3.4a1 1 0 1 1 1.4 1.4l-4.1 4.1a1 1 0 0 1-1.4 0L5.2 8.6a1 1 0 0 1 0-1.4Z"
            clipRule="evenodd"
          />
        </svg>
      </summary>

      <div className="space-y-4 px-5 pb-5">
        <Section title={t("extras.hotClubs")}>
          <div className="flex flex-wrap gap-1.5">
            {data.teams.map((team) => (
              <Chip key={team} on={hot.includes(team)} onToggle={() => onChange("hot_clubs", toggle(hot, team))}>
                {team}
              </Chip>
            ))}
          </div>
        </Section>

        <Section title={t("extras.hotRounds")}>
          <div className="flex flex-wrap gap-2">
            <input
              className="w-48"
              placeholder={t("extras.hotRoundsPlaceholder", { max: R })}
              value={roundsText}
              onChange={(e) => setRoundsText(e.target.value)}
              onBlur={saveRounds}
            />
            <Button onClick={saveRounds}>{t("common.save")}</Button>
          </div>
        </Section>

        <Section title={t("extras.holidays")}>
          {holidays.length > 0 && (
            <ul className="mb-3 space-y-0.5">
              {holidays.map((h) => (
                <Row
                  key={holidayKey(h)}
                  removeLabel={t("common.remove")}
                  onRemove={() =>
                    onChange(
                      "hot_holidays",
                      holidays.filter((x) => holidayKey(x) !== holidayKey(h)),
                    )
                  }
                >
                  {holidayText(h, t)}
                </Row>
              ))}
            </ul>
          )}
          <form onSubmit={addHoliday} className="space-y-3 rounded-xl bg-slate-50 p-3">
            <div className="flex flex-wrap items-end gap-2">
              <Field label={t("extras.preset")}>
                <select value="" onChange={(e) => usePreset(e.target.value)}>
                  <option value="">{t("extras.presetPlaceholder")}</option>
                  {PRESETS.map((p) => (
                    <option key={p.key} value={p.key}>
                      {t(`holidays.${p.key}`)}
                    </option>
                  ))}
                </select>
              </Field>
              <Field label={t("extras.name")}>
                <input className="w-44" value={hName} onChange={(e) => setHName(e.target.value)} />
              </Field>
              <Field label={t("common.round")}>
                <input
                  type="number"
                  min={1}
                  max={R}
                  value={hRound}
                  className="w-16"
                  disabled={!!hDate}
                  onChange={(e) => setHRound(Number(e.target.value))}
                />
              </Field>
              <Field label={t("extras.orDate")}>
                <input type="date" value={hDate} onChange={(e) => setHDate(e.target.value)} />
              </Field>
            </div>
            <div className="flex flex-wrap gap-1.5">
              {data.teams.map((team) => (
                <Chip key={team} on={hClubs.includes(team)} onToggle={() => setHClubs(toggle(hClubs, team))}>
                  {team}
                </Chip>
              ))}
            </div>
            <div className="flex flex-wrap items-center justify-between gap-2">
              <label className="flex items-center gap-2 text-sm text-slate-700">
                <input type="checkbox" checked={hHard} onChange={(e) => setHHard(e.target.checked)} />
                {t("extras.hard")}
              </label>
              <Button type="submit">{t("extras.addHoliday")}</Button>
            </div>
            <Muted className="text-xs">{t("extras.holidayHint")}</Muted>
          </form>
        </Section>

        <Section title={t("extras.kickoffs")}>
          <Muted className="mb-2 text-xs">{t("extras.kickoffsHint")}</Muted>
          <div className="mb-2 flex flex-wrap items-end gap-2">
            <Field label={t("extras.times")}>
              <input
                className="w-56"
                placeholder={DEFAULT_TIMES.join(", ")}
                value={timesText}
                onChange={(e) => setTimesText(e.target.value)}
                onBlur={saveTimes}
              />
            </Field>
            <Field label={t("extras.seasonStart")}>
              <input
                type="date"
                value={(data.season_start as string | undefined) ?? ""}
                onChange={(e) => onChange("season_start", e.target.value)}
              />
            </Field>
          </div>
          <p className="mb-1 text-xs font-medium text-slate-500">{t("extras.unlit")}</p>
          <div className="flex flex-wrap gap-1.5">
            {data.teams.map((team) => (
              <Chip key={team} on={unlit.includes(team)} onToggle={() => toggleUnlit(team)}>
                {team}
              </Chip>
            ))}
          </div>
        </Section>

        <Section title={t("extras.referees")}>
          {refs.length > 0 && (
            <ul className="mb-3 space-y-0.5">
              {refs.map((r) => (
                <Row
                  key={r.id}
                  removeLabel={t("common.remove")}
                  onRemove={() =>
                    onChange(
                      "referees",
                      refs.filter((x) => x.id !== r.id),
                    )
                  }
                >
                  <b className="text-slate-900">{r.id}</b> · {r.city}
                  {r.unavailable_rounds?.length
                    ? ` · ${t("extras.unavailable")}: ${r.unavailable_rounds.join(", ")}`
                    : ""}
                </Row>
              ))}
            </ul>
          )}
          <form className="flex flex-wrap items-end gap-2" onSubmit={addReferee}>
            <Field label={t("extras.city")}>
              <input list="city-list" className="w-40" value={city} onChange={(e) => setCity(e.target.value)} />
            </Field>
            <datalist id="city-list">
              {CITIES.map((c) => (
                <option key={c} value={c} />
              ))}
            </datalist>
            <Field label={t("extras.unavailableIn")}>
              <input
                className="w-36"
                placeholder={t("cond.roundsPlaceholder")}
                value={off}
                onChange={(e) => setOff(e.target.value)}
              />
            </Field>
            <Button type="submit">{t("extras.addReferee")}</Button>
            {refs.length === 0 && (
              <Button variant="ghost" onClick={sampleReferees}>
                {t("extras.sampleReferees", { count: sampleSize })}
              </Button>
            )}
          </form>
        </Section>
        {error && <ErrorText>{error}</ErrorText>}
      </div>
    </details>
  );
}
