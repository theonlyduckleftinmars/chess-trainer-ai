import { expect, test } from "vitest";
import { GAMES_PER_PAGE, gamesQuery, STARTING_GOAL_GAMES } from "./endpoints";

test("the games list and the starting goal read different sizes under different cache keys", () => {
  const list = gamesQuery({}, 1);
  const starting = gamesQuery({}, 1, STARTING_GOAL_GAMES);

  expect(GAMES_PER_PAGE).toBe(7);
  expect(STARTING_GOAL_GAMES).toBe(20);
  expect(list.queryKey).toEqual(["games", {}, 1, GAMES_PER_PAGE]);
  expect(starting.queryKey).toEqual(["games", {}, 1, STARTING_GOAL_GAMES]);
  expect(list.queryKey).not.toEqual(starting.queryKey);
});
