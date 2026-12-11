import { expect, test } from "vitest";
import { mistakeTypes, phases } from "@/lib/vocab";
import { goalParts, per100, phaseNames, totalOf, typeNames } from "./labels";

const counts = (inaccuracy: number, mistake: number, blunder: number) => ({
  inaccuracy,
  mistake,
  blunder,
});

test("every phase and every type has a name", () => {
  expect(Object.keys(phaseNames).sort()).toEqual([...phases].sort());
  expect(Object.keys(typeNames).sort()).toEqual([...mistakeTypes].sort());
});

test("the total counts every severity", () => {
  expect(totalOf(counts(2, 3, 4))).toBe(9);
  expect(totalOf(counts(0, 0, 0))).toBe(0);
});

test.each([
  [counts(1, 2, 0), 100, "3.0"],
  [counts(9, 12, 5), 744, "3.5"],
  [counts(1, 0, 0), 3, "33.3"],
  [counts(0, 0, 0), 50, "0.0"],
])("%j in %i moves is %s per 100", (flagged, moves, rate) => {
  expect(per100(flagged, moves)).toBe(rate);
});

test("a phase with none of your moves has no rate, never a division by zero", () => {
  expect(per100(counts(0, 0, 0), 0)).toBeNull();
  expect(per100(counts(2, 0, 0), 0)).toBeNull();
});

test("the goal parts keep the order rare, also played, unknown and leave out zeros", () => {
  const row = {
    rare_at_goal: 8,
    also_at_goal: 0,
    unknown_at_goal: 3,
  };
  expect(goalParts(row as Parameters<typeof goalParts>[0])).toEqual([
    { word: "rare", count: 8 },
    { word: "unknown", count: 3 },
  ]);
});
