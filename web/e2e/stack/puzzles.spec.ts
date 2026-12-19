import { expect, test, type Page } from "@playwright/test";
import { expectNoViolations, watchForViolations } from "../policy";
import { storedUser } from "../signedIn";
import { MOVE_LIST_KEY } from "../storage";
import { heading } from "./account";
import { addReviewedGame, bestMoveAtThePuzzle } from "./database";
import { linkAndImport, signedUpAtWelcome } from "./welcome";

test.describe.configure({ timeout: 90_000 });

const PLAYER = "rook_roller";
const IMPORTED =
  "Imported 100 games from rook_roller on chess.com. 6 skipped: no rating or not standard chess.";
const WAIT = { timeout: 30_000 };
const LOSING_MOVE = "f3f4";

const yourMove = (page: Page) =>
  page.getByRole("combobox", { name: "Your move" });
const puzzleHeading = (page: Page) =>
  page.getByRole("heading", { level: 2, name: "Puzzle 1 of 1" });

async function play(page: Page, move: string) {
  await yourMove(page).selectOption(move);
  await page.getByRole("button", { name: "Play" }).click();
}

async function setAGoalAfterTheImport(page: Page) {
  await expect(page.getByText(IMPORTED)).toBeVisible(WAIT);
  await expect(page.getByLabel("Time control")).toHaveValue("blitz");
  await page.getByLabel("Goal rating").fill("1100");
  await page.getByRole("button", { name: "Save and see my games" }).click();
  await expect(heading(page, "Your games")).toBeVisible();
}

async function reviewedGameWithAFlaggedMove(page: Page) {
  await signedUpAtWelcome(page, 0);
  await linkAndImport(page, PLAYER);
  await setAGoalAfterTheImport(page);
  const user = await storedUser(page);
  if (user === null) throw new Error("Nobody is signed in on this page");
  addReviewedGame(user);
  return user;
}

async function openThePuzzleFromWeakSpots(page: Page) {
  await page.evaluate((key) => localStorage.setItem(key, "on"), MOVE_LIST_KEY);
  await page
    .getByRole("navigation", { name: "Main" })
    .getByRole("link", { name: "Weak spots" })
    .click();
  await expect(heading(page, "Your weak spots")).toBeVisible();
  await page.getByRole("link", { name: "Practice puzzles" }).click();
  await expect(page).toHaveURL(/\/puzzles$/);
  await expect(heading(page, "Practice puzzles")).toBeVisible();
  await expect(puzzleHeading(page)).toBeVisible(WAIT);
  await expect(
    page.getByText("0 to repeat, 1 new. From your newest reviewed game."),
  ).toBeVisible();
  await expect(page.getByText("Blunder in your game")).toBeVisible();
  await expect(yourMove(page)).toBeVisible();
}

async function missItWithAMoveTheEngineChecks(page: Page) {
  await play(page, LOSING_MOVE);
  await expect(
    page.getByRole("status").filter({ hasText: "Not quite." }),
  ).toContainText("Your opponent's best reply would be exf4.", WAIT);
  await expect(yourMove(page)).toBeFocused();
  await expect(
    page.getByRole("heading", { level: 3, name: "The answer" }),
  ).toHaveCount(0);
}

async function solveItWithTheEnginesMove(page: Page, best: string) {
  await play(page, best);
  await expect(page.getByText(/^Solved\./)).toBeVisible(WAIT);
  const answer = page.getByRole("heading", { level: 3, name: "The answer" });
  await expect(answer).toBeFocused();
  await expect(
    page.locator("p", { hasText: /^The better move:/ }),
  ).toContainText("(Nc3)");
  await expect(yourMove(page)).toHaveCount(0);
}

test("practice a puzzle: open it from Weak spots, miss it, solve it, and it is not served again today", async ({
  page,
}) => {
  const violations = await watchForViolations(page);
  const errors: string[] = [];
  page.on("pageerror", (error) => errors.push(error.message));
  const user = await reviewedGameWithAFlaggedMove(page);
  const best = bestMoveAtThePuzzle(user);
  expect(best).toBe("b1c3");

  await openThePuzzleFromWeakSpots(page);
  await missItWithAMoveTheEngineChecks(page);
  await solveItWithTheEnginesMove(page, best);

  await page.reload();
  await expect(heading(page, "Practice puzzles")).toBeVisible();
  await expect(
    page.getByRole("heading", { level: 2, name: "You're done for now" }),
  ).toBeVisible(WAIT);
  await expect(
    page.getByText(/^Your next puzzle comes back on /),
  ).toBeVisible();
  await expect(puzzleHeading(page)).toHaveCount(0);
  await expect(yourMove(page)).toHaveCount(0);
  expect(errors).toEqual([]);
  await expectNoViolations(page, violations);
});
