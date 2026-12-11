import { expect, test } from "vitest";
import { aWeaknesses } from "@/test/weaknessesServer";
import { weaknessesSchema } from "./endpoints";

const parses = (value: unknown) => weaknessesSchema.safeParse(value).success;

test("the answer the API gives parses", () => {
  expect(parses(aWeaknesses())).toBe(true);
});

test("an answer with no reviewed games parses", () => {
  expect(parses({ games: 0, phases: [], types: [], goals: [] })).toBe(true);
});

const full = aWeaknesses();
const [type] = full.types;
const [example] = type.examples;

test.each([
  ["a missing games count", { ...full, games: undefined }],
  ["a negative games count", { ...full, games: -1 }],
  ["a fractional games count", { ...full, games: 1.5 }],
  [
    "a goals field that is one goal, not a list",
    { ...full, goals: full.goals[0] },
  ],
  ["a goal that is null", { ...full, goals: null }],
  [
    "an unknown phase",
    { ...full, phases: [{ ...full.phases[0], phase: "midgame" }] },
  ],
  [
    "a negative count of your moves",
    { ...full, phases: [{ ...full.phases[0], your_moves: -5 }] },
  ],
  [
    "a missing severity",
    {
      ...full,
      phases: [{ ...full.phases[0], flagged: { inaccuracy: 1, mistake: 2 } }],
    },
  ],
  ["an unknown type", { ...full, types: [{ ...type, type: "fork" }] }],
  [
    "a negative goal-tag count",
    { ...full, types: [{ ...type, rare_at_goal: -1 }] },
  ],
  [
    "a missing unknown-at-goal count",
    { ...full, types: [{ ...type, unknown_at_goal: undefined }] },
  ],
  [
    "four examples",
    {
      ...full,
      types: [{ ...type, examples: [example, example, example, example] }],
    },
  ],
  [
    "an example that is not a game ID",
    {
      ...full,
      types: [{ ...type, examples: [{ ...example, game_id: "abc" }] }],
    },
  ],
  [
    "an example at half-move 0",
    { ...full, types: [{ ...type, examples: [{ ...example, half_move: 0 }] }] },
  ],
])("%s is a bad response", (_, value) => {
  expect(parses(value)).toBe(false);
});
