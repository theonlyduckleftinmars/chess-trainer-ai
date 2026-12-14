import { screen, within } from "@testing-library/react";
import { expect, test } from "vitest";
import { severityShape } from "@/components/SeverityMark";
import { click } from "@/test/helpers";
import { PANEL, showMistake } from "@/test/reviewDom";
import {
  aGameWithoutReview,
  aReviewedGame,
  openReview,
  reviewBackend,
} from "@/test/reviewServer";
import { reviewedGame } from "@/test/reviewedGame";

const KEY = "Board key";

const key = () => screen.queryByRole("region", { name: KEY });

const items = () =>
  within(key() as HTMLElement)
    .getAllByRole("listitem")
    .map((item) => item.textContent);

const comesBefore = (first: Node, second: Node) =>
  Boolean(
    first.compareDocumentPosition(second) & Node.DOCUMENT_POSITION_FOLLOWING,
  );

const withLine = aReviewedGame({
  flagged: reviewedGame.flagged.map((mistake, index) =>
    index === 1
      ? { ...mistake, human_moves: [{ san: "d4", uci: "d2d4", pct: 41 }] }
      : mistake,
  ),
});

test("a game with a line for players near the goal lists the better move, that line, your move and every severity it has", async () => {
  reviewBackend(withLine);
  await openReview();

  expect(items()).toEqual([
    "Better move",
    "Players near your goal",
    "Your move",
    "??Blunder",
    "?Mistake",
    "?!Inaccuracy",
  ]);
});

test("a game with mistakes but no line has no row for the goal arrow, and stepping through its positions changes no row", async () => {
  reviewBackend();
  await openReview();
  const rows = [
    "Better move",
    "Your move",
    "??Blunder",
    "?Mistake",
    "?!Inaccuracy",
  ];

  expect(items()).toEqual(rows);
  click("Next move");
  expect(items()).toEqual(rows);
  showMistake(2);
  expect(items()).toEqual(rows);
  click("Go to the end");
  expect(items()).toEqual(rows);
  click("Go to the start");
  expect(items()).toEqual(rows);
});

test.each([
  ["has no review", aGameWithoutReview()],
  ["has no mistakes", aReviewedGame({ flagged: [] })],
  ["has no goal and no mistakes", aReviewedGame({ flagged: [], goal: null })],
])("a game that %s prints no key", async (_, game) => {
  reviewBackend(game);
  await openReview();

  expect(key()).toBeNull();
  expect(screen.queryByText("Better move")).toBeNull();
});

test("prints each severity once, as a shape, a mark and a word, with the worst first", async () => {
  reviewBackend();
  await openReview();

  const severities = within(key() as HTMLElement)
    .getAllByRole("listitem")
    .filter((item) => item.querySelector("svg[data-shape]"));
  expect(severities.map((item) => item.textContent)).toEqual([
    "??Blunder",
    "?Mistake",
    "?!Inaccuracy",
  ]);
  expect(
    severities.map((item) =>
      item.querySelector("svg[data-shape]")?.getAttribute("data-shape"),
    ),
  ).toEqual([
    severityShape.blunder,
    severityShape.mistake,
    severityShape.inaccuracy,
  ]);
});

test("a game lists only the severities it has, and stepping through its positions changes nothing", async () => {
  reviewBackend(
    aReviewedGame({
      flagged: reviewedGame.flagged.filter((m) => m.severity !== "mistake"),
    }),
  );
  await openReview();
  const rows = ["Better move", "Your move", "??Blunder", "?!Inaccuracy"];

  expect(items()).toEqual(rows);
  click("Next move");
  expect(items()).toEqual(rows);
  click("Go to the end");
  expect(items()).toEqual(rows);
  click("Go to the start");
  expect(items()).toEqual(rows);
});

test("a game with one severity prints only that one", async () => {
  reviewBackend(
    aReviewedGame({
      flagged: reviewedGame.flagged.filter((m) => m.severity === "blunder"),
    }),
  );
  await openReview();

  expect(items()).toEqual(["Better move", "Your move", "??Blunder"]);
});

test("the key is one labelled list, printed once and open to screen readers", async () => {
  reviewBackend(withLine);
  await openReview();

  expect(screen.getAllByRole("region", { name: KEY })).toHaveLength(1);
  expect(screen.getAllByText("Better move")).toHaveLength(1);
  expect(screen.getByRole("heading", { level: 2, name: KEY })).toBeDefined();
  expect(key()?.closest("[aria-hidden='true']")).toBeNull();
});

test("the key follows the moves to look at and comes before the chart and the move list, with the board and its controls first", async () => {
  reviewBackend();
  await openReview();
  const board = screen.getByRole("img", { name: /^Chess board\./ });
  const controls = screen.getByRole("button", { name: "Go to the start" });
  const flags = screen.getByRole("region", { name: PANEL });
  const chart = screen.getByRole("heading", { name: "Your winning chances" });
  const moves = screen.getByRole("region", { name: "Moves" });

  expect(comesBefore(board, controls)).toBe(true);
  expect(comesBefore(controls, flags)).toBe(true);
  expect(comesBefore(flags, key() as HTMLElement)).toBe(true);
  expect(comesBefore(key() as HTMLElement, chart)).toBe(true);
  expect(comesBefore(chart, moves)).toBe(true);
});
