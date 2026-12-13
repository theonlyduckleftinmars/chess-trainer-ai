import { expect, test, type Page } from "@playwright/test";
import reviewed from "../src/test/fixtures/reviewedGame.json" with { type: "json" };
import { answerApi, gamesMeta } from "./fakeApi";
import { aBatch, aBlackPuzzle, aPuzzle, solved } from "./puzzlesData";
import { answerAuth, seed, signInAs } from "./signedIn";
import { MOVE_LIST_KEY } from "./storage";

const nav = (page: Page, name: string) =>
  page
    .getByRole("navigation", { name: "Main" })
    .getByRole("link", { name, exact: true });

test("the games home does not read the puzzles, so a solved puzzle is not shown again after Games", async ({
  page,
}) => {
  await page.setViewportSize({ width: 1280, height: 900 });
  await page.addInitScript(
    (key) => localStorage.setItem(key, "on"),
    MOVE_LIST_KEY,
  );
  const sets = [
    aBatch([aPuzzle(), aBlackPuzzle(), aPuzzle({ half_move: 9 })], {
      due: 0,
      new: 3,
    }),
    aBatch([aPuzzle({ half_move: 11 })], { due: 0, new: 1 }),
  ];
  let read = 0;
  const calls = await answerApi(page, {
    "GET /puzzles": () => ({ data: sets[Math.min(read++, sets.length - 1)] }),
    "POST /puzzles/attempts": { data: solved },
    "GET /chess-accounts": {
      data: [
        {
          site: "chesscom",
          username: "rook_roller",
          last_synced_at: "2026-12-08T10:00:00Z",
        },
      ],
    },
    "GET /goals": { data: [] },
    "GET /syncs/latest": { data: null },
    "GET /games": { data: [reviewed], meta: gamesMeta() },
  });
  const puzzleReads = () =>
    calls.filter((call) => call.key === "GET /puzzles").length;
  await answerAuth(page, signInAs("a"));
  await seed(page, "a");

  await page.goto("/games");
  const card = page.getByRole("region", { name: "Puzzles from your games" });
  await expect(card.getByRole("link", { name: "Start puzzles" })).toBeVisible();
  await expect(card).not.toContainText("to repeat");
  expect(puzzleReads()).toBe(0);

  await nav(page, "Puzzles").click();
  await expect(
    page.getByRole("heading", { level: 2, name: "Puzzle 1 of 3" }),
  ).toBeVisible();
  expect(puzzleReads()).toBe(1);
  await page.getByRole("combobox", { name: "Your move" }).selectOption("d2d3");
  await page.getByRole("button", { name: "Play" }).click();
  await expect(
    page.getByRole("heading", { level: 3, name: "The answer" }),
  ).toBeVisible();

  await nav(page, "Games").click();
  await expect(card.getByRole("link", { name: "Start puzzles" })).toBeVisible();
  expect(puzzleReads()).toBe(1);

  await nav(page, "Puzzles").click();
  await expect(
    page.getByRole("heading", { level: 2, name: "Puzzle 1 of 1" }),
  ).toBeVisible();
  expect(puzzleReads()).toBe(2);
});
