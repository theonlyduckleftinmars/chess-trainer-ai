import { screen } from "@testing-library/react";
import { expect, test } from "vitest";
import { shapes } from "@/games/Counts";
import { click } from "@/test/helpers";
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

const severityKey = () =>
  screen
    .queryByRole("heading", { name: "Winning chances" })
    ?.parentElement?.querySelector("ul[aria-hidden='true']") ?? null;

const severityItems = () =>
  [...(severityKey()?.querySelectorAll("li") ?? [])].map(
    (item) => item.textContent,
  );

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

test("a game with mistakes but no line prints no row for the goal arrow, and stepping through its positions changes no row", async () => {
  reviewBackend();
  await openReview();
  const rows = ["Better move", "The move you played"];

  expect(shown()).toEqual(rows);
  click("Next move");
  expect(shown()).toEqual(rows);
  click("Next mistake");
  expect(shown()).toEqual(rows);
  click("Go to the end");
  expect(shown()).toEqual(rows);
  click("Go to the start");
  expect(shown()).toEqual(rows);
});

test.each([
  ["has no review", aGameWithoutReview()],
  ["has no mistakes", aReviewedGame({ flagged: [] })],
  ["has no goal and no mistakes", aReviewedGame({ flagged: [], goal: null })],
])("a game that %s prints no key", async (_, game) => {
  reviewBackend(game);
  await openReview();

  expect(shown()).toEqual([]);
  expect(severityKey()).toBeNull();
});

test("the graph's block prints the three severities once, as a shape, a mark and a word, outside the graph's image and hidden from screen readers", async () => {
  reviewBackend();
  await openReview();

  expect(severityItems()).toEqual(["?!Inaccuracy", "?Mistake", "??Blunder"]);
  const key = severityKey();
  expect(document.querySelectorAll("ul[aria-hidden='true']")).toHaveLength(1);
  expect(key?.closest("[role=img]")).toBeNull();
  expect(
    screen.getByRole("img", { name: /^Your winning chances/ }).contains(key),
  ).toBe(false);
  const drawn = [...(key?.querySelectorAll("li > span:first-child") ?? [])];
  expect(drawn.map((shape) => shape.className)).toEqual([
    expect.stringContaining(shapes.inaccuracy),
    expect.stringContaining(shapes.mistake),
    expect.stringContaining(shapes.blunder),
  ]);
});

test("a game lists only the severities it has, and stepping through its positions changes nothing", async () => {
  reviewBackend(
    aReviewedGame({
      flagged: reviewedGame.flagged.filter((m) => m.severity !== "mistake"),
    }),
  );
  await openReview();
  const items = ["?!Inaccuracy", "??Blunder"];

  expect(severityItems()).toEqual(items);
  click("Next move");
  expect(severityItems()).toEqual(items);
  click("Next mistake");
  expect(severityItems()).toEqual(items);
  click("Go to the end");
  expect(severityItems()).toEqual(items);
  click("Go to the start");
  expect(severityItems()).toEqual(items);
});

test("a game with one severity prints only that one", async () => {
  reviewBackend(
    aReviewedGame({
      flagged: reviewedGame.flagged.filter((m) => m.severity === "blunder"),
    }),
  );
  await openReview();

  expect(severityItems()).toEqual(["??Blunder"]);
});
