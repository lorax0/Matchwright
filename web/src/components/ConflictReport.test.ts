import { describe, expect, it } from "vitest";
import type { TestData } from "../lib/api";
import { englishT } from "../test/i18n";
import { describe as describeCondition, findCondition, withoutCondition } from "./ConflictReport";

const pair = { id: "B1", teams: ["Legia", "Wisla"] };
const secondPick = { id: "TV2", round: 5, teams: ["Wisla", "Gornik"] };

const data: TestData = {
  teams: ["Legia", "Lech", "Wisla", "Gornik"],
  tv_picks: [{ id: "TV1", round: 3, teams: ["Legia", "Lech"], home: "Lech" }, secondPick],
  security_pairs: [pair],
  home_forbidden: [{ id: "Z1", team: "Gornik", rounds: [4, 2] }],
  separated_matches: [
    {
      id: "R1",
      matches: [
        ["Legia", "Lech"],
        ["Wisla", "Gornik"],
      ],
      min_gap: 1,
    },
  ],
  hot_holidays: [8, { id: "BARB", name: "Barbórka", round: 15, clubs: ["Gornik"] }],
};

describe("findCondition", () => {
  it("finds a constraint by id in any list", () => {
    expect(findCondition(data, "B1")).toEqual({ list: "security_pairs", item: pair });
    expect(findCondition(data, "BARB")?.list).toBe("hot_holidays");
  });

  it("returns undefined for an unknown id", () => {
    expect(findCondition(data, "nope")).toBeUndefined();
  });
});

describe("withoutCondition", () => {
  it("removes only the matching constraint", () => {
    const out = withoutCondition(data, "TV1");
    expect(out.tv_picks).toEqual([secondPick]);
    expect(out.security_pairs).toEqual(data.security_pairs);
  });

  it("keeps holidays given as a bare round number", () => {
    expect(withoutCondition(data, "BARB").hot_holidays).toEqual([8]);
  });

  it("does not modify the input", () => {
    withoutCondition(data, "TV1");
    expect(data.tv_picks).toHaveLength(2);
  });
});

describe("describe", async () => {
  const t = await englishT();
  const text = (id: string) => describeCondition(findCondition(data, id)!, t);

  it("describes TV picks with and without a host", () => {
    expect(text("TV1")).toBe("Legia – Lech in round 3, hosted by Lech");
    expect(text("TV2")).toBe("Wisla – Gornik in round 5 (either host)");
  });

  it("sorts rounds", () => {
    expect(text("Z1")).toBe("Gornik can't play at home in rounds 2, 4");
  });

  it("uses singular and plural forms", () => {
    expect(text("R1")).toBe("Legia – Lech and Wisla – Gornik must be at least 1 round apart");
  });

  it("describes holidays", () => {
    expect(text("BARB")).toBe("Barbórka (round 15): Gornik must play at home");
  });
});
