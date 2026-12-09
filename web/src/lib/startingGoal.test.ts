import { expect, test } from "vitest";
import type { Game } from "@/lib/endpoints";
import { aGame } from "@/test/fakeServer";
import { mostPlayedTimeClass, newestRating } from "./startingGoal";

function games(...overrides: Record<string, unknown>[]) {
  return overrides.map((o) => aGame(o) as Game);
}

test("picks the time control with the most games among the newest 20 on that site", () => {
  const list = games(
    { time_class: "blitz" },
    { time_class: "rapid" },
    { time_class: "rapid" },
    { time_class: "bullet", site: "lichess" },
    { time_class: "bullet", site: "lichess" },
    { time_class: "bullet", site: "lichess" },
  );

  expect(mostPlayedTimeClass(list, "chesscom")).toBe("rapid");
  expect(mostPlayedTimeClass(list, "lichess")).toBe("bullet");
});

test("breaks a tie toward the time control played most recently", () => {
  const list = games(
    { time_class: "blitz" },
    { time_class: "rapid" },
    { time_class: "rapid" },
    { time_class: "blitz" },
  );

  expect(mostPlayedTimeClass(list, "chesscom")).toBe("blitz");
});

test("has no pick without games on that site", () => {
  expect(mostPlayedTimeClass([], "chesscom")).toBeUndefined();
  expect(
    mostPlayedTimeClass(games({ site: "lichess" }), "chesscom"),
  ).toBeUndefined();
});

test("takes the rating of the newest game for that site and time control", () => {
  const list = games(
    { time_class: "blitz", user_rating: 700 },
    { time_class: "rapid", user_rating: 880 },
    { time_class: "rapid", user_rating: 850 },
    { time_class: "rapid", site: "lichess", user_rating: 1200 },
  );

  expect(newestRating(list, "chesscom", "rapid")).toBe(880);
  expect(newestRating(list, "chesscom", "blitz")).toBe(700);
  expect(newestRating(list, "lichess", "rapid")).toBe(1200);
  expect(newestRating(list, "chesscom", "bullet")).toBeUndefined();
});
