export type Status = "FEASIBLE" | "INFEASIBLE_PROVEN" | "UNKNOWN" | "INVALID_INPUT";

export interface Match {
  round: number;
  home: string;
  away: string;
  referee?: string;
  kickoff?: string;
  date?: string;
  sunset?: string;
}

export interface RefereeStat {
  id: string;
  city: string;
  matches: number;
  km: number;
}

export interface SolveResult {
  status: Status;
  matches?: Match[];
  penalties?: {
    breaks?: number;
    hot_matches?: number;
    holiday_hot_away?: number;
    referee_km?: number;
    referee_km_max?: number;
    referee_load?: [number, number];
    referee_stats?: RefereeStat[];
    unlit_home_matches?: number;
    min_daylight_margin?: number;
  };
  conflict?: string[];
  reason?: string;
  holidays?: { round: number; name: string }[];
  _meta?: { time: number; optimal: boolean };
}

export interface Example {
  name: string;
  teams: number;
  legs: number;
  status: string;
  description: string;
  description_en: string;
}

export interface TestData {
  teams: string[];
  legs?: number;
  [key: string]: unknown;
}

async function request<T>(path: string, init?: RequestInit): Promise<T> {
  const r = await fetch(path, init);
  if (!r.ok) throw new Error(`${r.status} ${r.statusText}: ${await r.text()}`);
  return r.json() as Promise<T>;
}

export const listExamples = () => request<Example[]>("/api/examples");

export const getExample = (name: string) => request<TestData>(`/api/examples/${name}`);

export const solve = (data: TestData, timeLimit?: number) =>
  request<SolveResult>("/api/solve", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ data, time_limit: timeLimit }),
  });

export async function exportXlsx(data: TestData, matches: Match[], lang: "pl" | "en"): Promise<Blob> {
  const r = await fetch("/api/export/xlsx", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ data, matches, lang }),
  });
  if (!r.ok) throw new Error(`${r.status} ${r.statusText}: ${await r.text()}`);
  return r.blob();
}
