import { expect, test } from "vitest";
import { syncedGoalSchema } from "./endpoints";

const goal = {
  site: "lichess",
  time_class: "rapid",
  current_rating: 1512,
  goal_rating: 1700,
};

test("accepts a goal whose rating was synced, with an offset or Z timestamp", () => {
  for (const at of [
    "2026-12-11T20:37:55.123456+00:00",
    "2026-12-11T20:37:55Z",
  ]) {
    expect(
      syncedGoalSchema.parse({ ...goal, rating_synced_at: at })
        .rating_synced_at,
    ).toBe(at);
  }
});

test("accepts a goal that was never synced, null or missing", () => {
  expect(
    syncedGoalSchema.parse({ ...goal, rating_synced_at: null })
      .rating_synced_at,
  ).toBeNull();
  expect(syncedGoalSchema.parse(goal)).toEqual(goal);
});

test("refuses a synced-at that is not a timestamp", () => {
  expect(
    syncedGoalSchema.safeParse({ ...goal, rating_synced_at: "yesterday" })
      .success,
  ).toBe(false);
});
