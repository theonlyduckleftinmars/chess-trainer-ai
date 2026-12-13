import { screen } from "@testing-library/react";
import { expect, test } from "vitest";
import type { FlaggedMove } from "@/lib/endpoints";
import { click } from "@/test/helpers";
import {
  arrowSquares,
  boardLabel,
  humanLine,
  openRows,
  showMistake,
} from "@/test/reviewDom";
import { aReviewedGame, openReview, reviewBackend } from "@/test/reviewServer";
import { reviewedGame } from "@/test/reviewedGame";

const THIRD = 2;
const ARROW_SENTENCE =
  "A black arrow shows O-O, the move players near your goal most often play.";
const near = [
  { san: "O-O", uci: "e1g1", pct: 41 },
  { san: "Nxe5", uci: "f3e5", pct: 22 },
  { san: "d3", uci: "d2d3", pct: 12 },
];

function withHumanMoves(
  human_moves: FlaggedMove["human_moves"],
  overrides: Parameters<typeof aReviewedGame>[0] = {},
) {
  return aReviewedGame({
    human_rating: 1500,
    flagged: reviewedGame.flagged.map((mistake, index) =>
      index === THIRD ? { ...mistake, human_moves } : mistake,
    ),
    ...overrides,
  });
}

async function openThirdMistake(game: ReturnType<typeof withHumanMoves>) {
  reviewBackend(game);
  await openReview();
  showMistake(THIRD);
  expect(openRows()).toEqual(["?!Inaccuracy9. Ba460% \u2192 53%\u2212"]);
}

test("shows the line under the explanation, and a second arrow for the top move, named on the board", async () => {
  await openThirdMistake(withHumanMoves(near));

  expect(humanLine()?.textContent).toBe(
    "Players near your goal (1500) most often play O-O (41%). Also Nxe5 (22%), d3 (12%).",
  );
  expect(humanLine()?.previousElementSibling?.textContent).toBe(
    "Better was 9. d4.",
  );
  expect(arrowSquares()).toEqual(["e1-g1", "d2-d4"]);
  expect(boardLabel()).toContain(
    `Your next move, Ba4, was an inaccuracy. ${ARROW_SENTENCE}`,
  );
});

test.each([
  ["the better move", [{ san: "d4", uci: "d2d4", pct: 50 }]],
  ["the move played", [{ san: "Ba4", uci: "b3a4", pct: 50 }]],
])(
  "still says it, but draws no second arrow, when it is %s",
  async (_, moves) => {
    await openThirdMistake(withHumanMoves(moves));

    expect(humanLine()?.textContent).toBe(
      `Players near your goal (1500) most often play ${moves[0].san} (50%).`,
    );
    expect(arrowSquares()).toEqual(["d2-d4"]);
    expect(boardLabel()).not.toContain("black arrow");
  },
);

test.each([
  ["has no moves", null],
  ["has an empty list", []],
])("shows no line and no second arrow when the move %s", async (_, moves) => {
  await openThirdMistake(withHumanMoves(moves));

  expect(humanLine()).toBeNull();
  expect(arrowSquares()).toEqual(["d2-d4"]);
  expect(boardLabel()).not.toContain("black arrow");
});

test("shows no line, and no arrow, when the game has no goal", async () => {
  await openThirdMistake(
    withHumanMoves(null, { goal: null, human_rating: null }),
  );

  expect(humanLine()).toBeNull();
  expect(arrowSquares()).toEqual(["d2-d4"]);
  expect(screen.getByText(/^No goal set for/)).toBeDefined();
});

test("shows nothing of it at the position after the move", async () => {
  await openThirdMistake(withHumanMoves(near));

  click("Next move");

  expect(arrowSquares()).toEqual([]);
  expect(boardLabel()).not.toContain("black arrow");
});
