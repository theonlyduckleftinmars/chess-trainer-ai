import { screen } from "@testing-library/react";
import { expect, test } from "vitest";
import {
  aGameWithoutReview,
  aReviewedGame,
  openReview,
  reviewBackend,
} from "@/test/reviewServer";

const opening = { eco: "C78", name: "Ruy Lopez: Morphy Defense" };
const MEANING =
  "Named lines are the opening moves that have a name in Lichess's list of openings.";

test.each([
  [{ ply: 13, by: "user" }, "You left the named lines on move 7."],
  [{ ply: 14, by: "user" }, "You left the named lines on move 7."],
  [
    { ply: 12, by: "opponent" },
    "Your opponent left the named lines on move 6.",
  ],
  [{ ply: 13, by: null }, "The named line ended on move 6."],
  [{ ply: 14, by: null }, "The named line ended on move 7."],
  [null, "The game ended inside the named lines."],
])("the exit %j reads %s", async (bookExit, text) => {
  reviewBackend(aReviewedGame({ opening, book_exit: bookExit as never }));
  await openReview();

  const line = screen.getByText(/^Opening:/);
  expect(line.textContent).toBe(`Opening: Ruy Lopez: Morphy Defense. ${text}`);
  expect(screen.getByText(MEANING)).toBeDefined();
  expect(document.body.textContent).not.toContain("C78");
});

test("a game with no opening yet shows nothing about openings", async () => {
  reviewBackend(aReviewedGame({ opening: null, book_exit: null }));
  await openReview();

  expect(screen.queryByText(/^Opening:/)).toBeNull();
  expect(screen.queryByText(MEANING)).toBeNull();
});

test("the opening shows before the game is reviewed", async () => {
  reviewBackend(
    aGameWithoutReview({ opening, book_exit: { ply: 13, by: "user" } }),
  );
  await openReview();

  expect(screen.getByText(/^Opening:/)).toBeDefined();
});
