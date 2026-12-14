import type { TFunction } from "i18next";
import { currentLang } from "../i18n";
import { exportXlsx, type Match, type TestData } from "./api";
import { scheduleCsv } from "./csv";

function save(blob: Blob, name: string) {
  const url = URL.createObjectURL(blob);
  const a = Object.assign(document.createElement("a"), { href: url, download: name });
  a.click();
  URL.revokeObjectURL(url);
}

export async function downloadXlsx(data: TestData, matches: Match[], t: TFunction) {
  try {
    save(await exportXlsx(data, matches, currentLang()), `${t("export.file")}.xlsx`);
  } catch (e) {
    alert(t("export.xlsxFailed", { error: String(e) }));
  }
}

export function downloadCsv(matches: Match[], t: TFunction) {
  const csv = scheduleCsv(matches, t);
  save(new Blob(["\ufeff" + csv], { type: "text/csv;charset=utf-8" }), `${t("export.file")}.csv`);
}
