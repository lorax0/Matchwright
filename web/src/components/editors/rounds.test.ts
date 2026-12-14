import { describe, expect, it } from "vitest";
import { parseRounds } from "./ConditionsEditor";
import { roundsOf } from "./TvPicksEditor";

describe("parseRounds", () => {
  it("accepts lists and ranges", () => {
    expect(parseRounds("1, 3-5 9", 10)).toEqual([1, 3, 4, 5, 9]);
  });

  it("removes duplicates and sorts", () => {
    expect(parseRounds("5 2 2-3", 10)).toEqual([2, 3, 5]);
  });

  it.each(["", "0", "11", "4-2", "x", "1;2"])("rejects %j", (text) => {
    expect(parseRounds(text, 10)).toBeNull();
  });
});

describe("roundsOf", () => {
  it("counts rounds for even and odd leagues", () => {
    expect(roundsOf({ teams: ["A", "B", "C", "D"] })).toBe(3);
    expect(roundsOf({ teams: ["A", "B", "C", "D"], legs: 2 })).toBe(6);
    expect(roundsOf({ teams: ["A", "B", "C"] })).toBe(3);
  });
});
