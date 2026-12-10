import { expect, test } from "vitest";
import { aGame } from "@/test/fakeServer";
import {
  ago,
  countParts,
  countsText,
  dayOf,
  describeGame,
  gameParts,
  unit,
} from "./describe";
import type { Game } from "@/lib/endpoints";

const now = new Date("2026-12-08T12:00:00Z");

function game(overrides: Record<string, unknown> = {}) {
  return aGame(overrides) as Game;
}

test("describes a win as white the way the review page names it", () => {
  expect(describeGame(game(), now)).toBe(
    "Won as White, Rapid, 850 vs 872, Dec 7",
  );
});

test.each([
  [
    { result: "loss", user_color: "black", time_class: "blitz" },
    "Lost as Black, Blitz, 850 vs 872, Dec 7",
  ],
  [
    { result: "draw", time_class: "correspondence" },
    "Draw as White, Daily, 850 vs 872, Dec 7",
  ],
  [
    { site: "lichess", result: "draw", time_class: "correspondence" },
    "Draw as White, Correspondence, 850 vs 872, Dec 7",
  ],
  [
    { user_rating: 1500, opponent_rating: 1388 },
    "Won as White, Rapid, 1500 vs 1388, Dec 7",
  ],
])("describes %j", (overrides, text) => {
  expect(describeGame(game(overrides), now)).toBe(text);
});

test("splits a game into the parts a row shows", () => {
  expect(gameParts(game({ result: "draw", user_color: "black" }), now)).toEqual(
    {
      result: "Draw",
      side: "as Black",
      timeClass: "Rapid",
      ratings: "850 vs 872",
      day: "Dec 7",
    },
  );
});

test("lists only the severities that happened, in order", () => {
  expect(countParts({ inaccuracy: 3, mistake: 0, blunder: 1 })).toEqual([
    { severity: "inaccuracy", text: "3 inaccuracies" },
    { severity: "blunder", text: "1 blunder" },
  ]);
  expect(countParts({ inaccuracy: 0, mistake: 0, blunder: 0 })).toEqual([]);
});

test("adds the year to a date from another year", () => {
  expect(dayOf("2025-12-07T12:00:00Z", now)).toBe("Dec 7, 2025");
  expect(dayOf("2026-01-02T12:00:00Z", now)).toBe("Jan 2");
});

test.each([
  [{ inaccuracy: 0, mistake: 0, blunder: 0 }, "No mistakes"],
  [{ inaccuracy: 0, mistake: 2, blunder: 1 }, "2 mistakes, 1 blunder"],
  [{ inaccuracy: 1, mistake: 1, blunder: 0 }, "1 inaccuracy, 1 mistake"],
  [{ inaccuracy: 3, mistake: 0, blunder: 4 }, "3 inaccuracies, 4 blunders"],
])("counts %j as %s", (counts, text) => {
  expect(countsText(counts)).toBe(text);
});

test.each([
  ["2026-12-08T11:59:30Z", "just now"],
  ["2026-12-08T11:59:00Z", "1 min ago"],
  ["2026-12-08T11:58:00Z", "2 min ago"],
  ["2026-12-08T11:01:00Z", "59 min ago"],
  ["2026-12-08T11:00:00Z", "1 hour ago"],
  ["2026-12-08T09:00:00Z", "3 hours ago"],
  ["2026-12-07T13:00:00Z", "23 hours ago"],
  ["2026-12-07T12:00:00Z", "1 day ago"],
  ["2026-12-01T12:00:00Z", "7 days ago"],
])("says %s was %s", (iso, text) => {
  expect(ago(iso, now.getTime())).toBe(text);
});

test("says 1 for one and a plural for the rest", () => {
  expect(unit(1, "game")).toBe("1 game");
  expect(unit(0, "game")).toBe("0 games");
  expect(unit(2, "inaccuracy", "inaccuracies")).toBe("2 inaccuracies");
});
