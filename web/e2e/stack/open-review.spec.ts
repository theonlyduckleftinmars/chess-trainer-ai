import { rm, writeFile } from "node:fs/promises";
import { expect, test, type Page } from "@playwright/test";
import { COUNTS, countsOf, titleOf } from "../gameRow";
import { expectNoViolations, watchForViolations } from "../policy";
import { heading } from "./account";
import { forgetHumanMoves } from "./database";
import { leaveReviews } from "./redis";
import { linkAndImport, signedUpAtWelcome } from "./welcome";

test.describe.configure({ timeout: 150_000 });

const PLAYER = "rook_roller";
const GATE = process.env.SYNC_GATE ?? "";
const WAIT = { timeout: 30_000 };
const REVIEW_WAIT = { timeout: 100_000 };
const LIMIT_LINE =
  "You've reached today's review limit. Reviews start again tomorrow (UTC).";

const rows = (page: Page) =>
  page
    .getByRole("region", { name: "Games" })
    .getByRole("list")
    .first()
    .getByRole("listitem");
const board = (page: Page) => page.getByRole("img", { name: /^Chess board\./ });
const unreviewed = (page: Page) =>
  page.getByRole("button", { name: /^Review: /, disabled: false });

async function saveBlitzGoalWhileImporting(page: Page) {
  await page.getByLabel("Time control").selectOption("blitz");
  await page.getByLabel("Rating now").fill("950");
  await page.getByLabel("Goal rating").fill("1700");
  await page.getByRole("button", { name: "Save and see my games" }).click();
  await expect(heading(page, "Your games")).toBeVisible();
}

async function expectImportingList(page: Page) {
  await expect(page.getByText("Not imported yet")).toBeVisible();
  await expect(page.getByText("Importing... 0 games so far.")).toBeVisible();
  await expect(
    page.getByRole("button", { name: "Sync chess.com" }),
  ).toBeDisabled();
  await expect(page.getByText("No games yet.")).toBeVisible();
  await expect(
    page
      .getByRole("list", { name: "Review goals", exact: true })
      .getByRole("listitem"),
  ).toHaveText([/^chess\.com Blitz\s*950 to 1700/]);
}

async function expectReviewingList(page: Page) {
  await expect(page.getByText(/^Imported your newest 100 games\./)).toBeVisible(
    WAIT,
  );
  await expect(page.getByText("Imported just now")).toBeVisible();
  await expect(rows(page)).toHaveCount(7);
  await expect(rows(page).first()).toContainText(
    /Waiting for review|Reviewing…/,
  );
  await expect(rows(page).nth(1)).toContainText("Not reviewed");
  await expect(unreviewed(page)).toHaveCount(6);
}

const nextPage = (page: Page) =>
  page.getByRole("link", { name: "Go to next page" });
const previousPage = (page: Page) =>
  page.getByRole("link", { name: "Go to previous page" });

async function pageThroughTheGames(page: Page) {
  await expect(page.getByText("Page 1 of 15")).toBeVisible();
  const firstLink = rows(page).first().getByRole("link");
  const onPageOne = await firstLink.getAttribute("href");
  await nextPage(page).click();
  await expect(page).toHaveURL(/\/games\?page=2$/);
  await expect(page.getByText("Page 2 of 15")).toBeVisible();
  await expect(firstLink).not.toHaveAttribute("href", onPageOne ?? "");
  await expect(rows(page)).toHaveCount(7);
  await expect(firstLink).toBeFocused();
  await previousPage(page).click();
  await expect(page).toHaveURL(/\/games$/);
  await expect(page.getByText("Page 1 of 15")).toBeVisible();
  await expect(firstLink).toHaveAttribute("href", onPageOne ?? "");
  await expect(firstLink).toBeFocused();
}

const limitLine = (page: Page) =>
  page.getByRole("status").filter({ hasText: LIMIT_LINE });

async function hitTheDailyLimit(page: Page) {
  await unreviewed(page).first().click();
  await expect(limitLine(page)).toBeVisible();
  await expect(unreviewed(page)).toHaveCount(0);
  await expect(rows(page).nth(1).getByRole("link")).toBeFocused();
}

async function expectTheLimitOnAnUnreviewedGame(page: Page) {
  await rows(page).nth(1).getByRole("link").click();
  await expect(limitLine(page)).toBeVisible();
  await expect(
    page.getByRole("button", { name: "Review this game" }),
  ).toBeDisabled();
  await expect(page.getByRole("alert")).toHaveCount(0);
}

const labelOf = async (page: Page) =>
  (await board(page).getAttribute("aria-label")) ?? "";

async function expectLabel(page: Page, label: string) {
  await expect(board(page)).toHaveAttribute("aria-label", label);
}

async function mistakesOpenOnTheFirst(page: Page) {
  const panel = page.getByRole("region", { name: "Moves to look at" });
  const rows = panel.getByRole("heading", { level: 3 }).getByRole("button");
  const count = await rows.count();
  expect(count).toBeGreaterThan(1);
  await expect(rows.first()).toHaveAttribute("aria-expanded", "true");
  const next = /Your next move, (\S+), was/.exec(await labelOf(page))?.[1];
  await expect(rows.first()).toContainText(`${next}`);
  await expect(page.locator("[data-piece]")).not.toHaveCount(0);
  await expect(page.locator("svg.recharts-surface")).toBeVisible();
  await expect(page.locator(".recharts-reference-dot")).toHaveCount(count);
  return { panel, count };
}

async function stepThroughMistakes(page: Page, count: number) {
  const panel = page.getByRole("region", { name: "Moves to look at" });
  const rows = panel.getByRole("heading", { level: 3 }).getByRole("button");
  expect(await rows.count()).toBe(count);
  const first = await labelOf(page);
  await rows.nth(1).click();
  await expect(rows.nth(1)).toHaveAttribute("aria-expanded", "true");
  expect(await labelOf(page)).not.toBe(first);
  await rows.first().click();
  await expect(rows.first()).toHaveAttribute("aria-expanded", "true");
  await expectLabel(page, first);
}

async function moveWithTheMoveListAndTheArrowKeys(page: Page) {
  const moves = page
    .getByRole("region", { name: "Moves", exact: true })
    .getByRole("button");
  await moves.nth(0).click();
  const afterOne = await labelOf(page);
  await moves.nth(1).click();
  const afterTwo = await labelOf(page);
  expect(afterOne).toMatch(/^Chess board\. After move 1:/);

  await page.getByRole("button", { name: "Go to the start" }).click();
  await expectLabel(page, "Chess board. Starting position.");
  await page.keyboard.press("ArrowRight");
  await expectLabel(page, afterOne);
  await page.keyboard.press("ArrowRight");
  await expectLabel(page, afterTwo);
  await page.keyboard.press("ArrowLeft");
  await expectLabel(page, afterOne);
}

async function moveWithTheGraphAndTheEndButtons(page: Page) {
  await page.getByRole("button", { name: "Go to the end" }).click();
  const end = await labelOf(page);
  await page.getByRole("button", { name: "Go to the start" }).click();
  const surface = page.locator("svg.recharts-surface");
  await surface.scrollIntoViewIfNeeded();
  const box = await surface.boundingBox();
  if (!box) throw new Error("the graph has no size");
  await page.mouse.click(box.x + box.width - 1, box.y + box.height / 2);
  await expectLabel(page, end);
  await page.mouse.click(box.x + 1, box.y + box.height / 2);
  await expectLabel(page, "Chess board. Starting position.");
}

async function flipTheBoard(page: Page) {
  const corner = () =>
    page.locator("[data-square]").first().getAttribute("data-square");
  const before = await corner();
  await page.getByRole("button", { name: "Flip" }).click();
  expect(await corner()).not.toBe(before);
  await page.getByRole("button", { name: "Flip" }).click();
  expect(await corner()).toBe(before);
}

async function useTheReviewPage(page: Page, title: string) {
  await expect(heading(page, title)).toBeVisible();
  await expect(
    page.getByText(/^Judged against your goal of 1700 in /),
  ).toBeVisible();
  await expect(
    page.getByRole("link", { name: /^View on chess\.com/ }),
  ).toHaveAttribute(
    "href",
    /^https:\/\/www\.chess\.com\/game\/(live|daily)\/[0-9]+$/,
  );
  const { count } = await mistakesOpenOnTheFirst(page);
  await stepThroughMistakes(page, count);
  await moveWithTheMoveListAndTheArrowKeys(page);
  await moveWithTheGraphAndTheEndButtons(page);
  await flipTheBoard(page);
}

async function openTheRepertoireAndAnOpeningsGames(page: Page) {
  await page
    .getByRole("navigation", { name: "Main" })
    .getByRole("link", { name: "Repertoire" })
    .click();
  await expect(heading(page, "Your repertoire")).toBeVisible();
  const table = page.getByRole("table", { name: "As White" });
  await expect(table).toBeVisible(WAIT);
  const row = table.getByRole("row").last();
  const [opening, games] = await row.getByRole("cell").allInnerTexts();
  expect(Number(games)).toBeGreaterThan(0);

  await row.getByRole("link").click();

  await expect(heading(page, "Your games")).toBeVisible();
  await expect(
    page.getByText(`Filtered by: ${opening}, playing White`),
  ).toBeVisible(WAIT);
  await expect(rows(page).first()).toBeVisible(WAIT);
  const more = nextPage(page);
  let seen = await rows(page).count();
  while ((await more.count()) > 0 && (await more.getAttribute("href"))) {
    await expect(rows(page).filter({ hasNotText: opening })).toHaveCount(0);
    await more.click();
    await expect(rows(page).first().getByRole("link")).toBeFocused();
    seen += await rows(page).count();
  }
  await expect(rows(page).filter({ hasNotText: opening })).toHaveCount(0);
  expect(seen).toBe(Number(games));
}

test("open a review: import, wait for one review, then use the game list and the review page", async ({
  page,
}) => {
  const violations = await watchForViolations(page);
  const errors: string[] = [];
  page.on("pageerror", (error) => errors.push(error.message));
  await writeFile(GATE, "");
  try {
    await signedUpAtWelcome(page, 1);
    await linkAndImport(page, PLAYER);
    await saveBlitzGoalWhileImporting(page);
    await expectImportingList(page);
  } finally {
    await rm(GATE, { force: true });
  }

  await expectReviewingList(page);
  await pageThroughTheGames(page);
  await hitTheDailyLimit(page);

  const first = rows(page).first();
  await expect(first).toContainText(COUNTS, REVIEW_WAIT);
  const counts = await countsOf(first);
  const title = await titleOf(first);
  await first.getByRole("link").click();
  await useTheReviewPage(page, title);

  await page.getByRole("main").getByRole("link", { name: "Games" }).click();
  await expect(rows(page).first()).toContainText(counts);
  await expectTheLimitOnAnUnreviewedGame(page);
  await openTheRepertoireAndAnOpeningsGames(page);
  expect(errors).toEqual([]);
  await expectNoViolations(page, violations);
});

test("a review without its line offers Review again, which queues it and finishes with the button gone", async ({
  page,
}) => {
  const violations = await watchForViolations(page);
  await signedUpAtWelcome(page, 1);
  await linkAndImport(page, PLAYER);
  await saveBlitzGoalWhileImporting(page);
  await expect(rows(page).first()).toContainText(COUNTS, REVIEW_WAIT);
  await rows(page).first().getByRole("link").click();
  const mistakes = page.getByRole("region", { name: "Moves to look at" });
  await expect(mistakes).toBeVisible();
  const again = page.getByRole("button", { name: "Review again" });
  await expect(again).toHaveCount(0);

  forgetHumanMoves(page.url().split("/").pop() ?? "");
  await leaveReviews(page, 1);
  await page.reload();
  await expect(again).toBeVisible();
  await again.click();

  await expect(page.getByText("Waiting for review")).toBeVisible();
  await expect(mistakes).toBeVisible(REVIEW_WAIT);
  await expect(again).toHaveCount(0);
  await expectNoViolations(page, violations);
});
