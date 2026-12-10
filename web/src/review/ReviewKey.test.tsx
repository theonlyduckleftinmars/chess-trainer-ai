import { screen } from "@testing-library/react";
import { expect, test } from "vitest";
import {
  aGameWithoutReview,
  aReviewedGame,
  openReview,
  reviewBackend,
} from "@/test/reviewServer";
import { reviewedGame } from "@/test/reviewedGame";

const ROWS = [
  "Better move",
  "Players near your goal",
  "The move you played",
] as const;

const shown = () => ROWS.filter((row) => screen.queryByText(row) !== null);

const withLine = aReviewedGame({
  flagged: reviewedGame.flagged.map((mistake, index) =>
    index === 1
      ? { ...mistake, human_moves: [{ san: "d4", uci: "d2d4", pct: 41 }] }
      : mistake,
  ),
});

test("a game with a line for players near the goal prints all three key rows", async () => {
  reviewBackend(withLine);
  await openReview();

  expect(shown()).toEqual([...ROWS]);
});

test("a game with mistakes but no line prints no row for the goal arrow, at every position", async () => {
  reviewBackend();
  await openReview();

  expect(shown()).toEqual(["Better move", "The move you played"]);
});

test.each([
  ["has no review", aGameWithoutReview()],
  ["has no mistakes", aReviewedGame({ flagged: [] })],
  ["has no goal and no mistakes", aReviewedGame({ flagged: [], goal: null })],
])("a game that %s prints no key", async (_, game) => {
  reviewBackend(game);
  await openReview();

  expect(shown()).toEqual([]);
});
