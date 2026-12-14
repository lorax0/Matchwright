import type { TFunction } from "i18next";
import type { Match } from "./api";

const quote = (s: string) => `"${s.replace(/"/g, '""')}"`;

export function scheduleCsv(matches: Match[], t: TFunction): string {
  const withReferees = matches.some((m) => m.referee);
  const withKickoffs = matches.some((m) => m.kickoff);
  const col = (k: string) => t(`export.${k}`);
  const header = [
    col("round"),
    col("home"),
    col("away"),
    ...(withKickoffs ? [col("date"), col("kickoff")] : []),
    ...(withReferees ? [col("referee")] : []),
  ];
  const rows = matches.map((m) =>
    [
      String(m.round),
      quote(m.home),
      quote(m.away),
      ...(withKickoffs ? [m.date ?? "", m.kickoff ?? ""] : []),
      ...(withReferees ? [quote(m.referee ?? "")] : []),
    ].join(","),
  );
  return [header.join(","), ...rows].join("\n");
}
