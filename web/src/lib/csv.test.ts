import { describe, expect, it } from "vitest";
import { englishT } from "../test/i18n";
import { scheduleCsv } from "./csv";

describe("scheduleCsv", async () => {
  const t = await englishT();

  it("writes one line per match", () => {
    const csv = scheduleCsv(
      [
        { round: 1, home: "Legia", away: "Lech" },
        { round: 2, home: "Lech", away: "Legia" },
      ],
      t,
    );
    expect(csv).toBe('round,home,away\n1,"Legia","Lech"\n2,"Lech","Legia"');
  });

  it("adds kick-off and referee columns when present", () => {
    const csv = scheduleCsv(
      [{ round: 1, home: "A", away: "B", date: "2026-07-24", kickoff: "18:00", referee: "S1" }],
      t,
    );
    expect(csv.split("\n")).toEqual(["round,home,away,date,kickoff,referee", '1,"A","B",2026-07-24,18:00,"S1"']);
  });

  it("escapes quotes", () => {
    expect(scheduleCsv([{ round: 1, home: 'Club "A"', away: "B" }], t)).toContain('"Club ""A"""');
  });
});
