import { expect, it } from "vitest";
import en from "./locales/en.json";
import pl from "./locales/pl.json";

const base = (key: string) => key.replace(/_(zero|one|two|few|many|other)$/, "");

function keys(obj: object, prefix = ""): string[] {
  return Object.entries(obj).flatMap(([k, v]) =>
    typeof v === "object" && v !== null ? keys(v, `${prefix}${k}.`) : [`${prefix}${k}`],
  );
}

it("Polish and English translations have the same keys", () => {
  const set = (o: object) => [...new Set(keys(o).map(base))].sort();
  expect(set(pl)).toEqual(set(en));
});
