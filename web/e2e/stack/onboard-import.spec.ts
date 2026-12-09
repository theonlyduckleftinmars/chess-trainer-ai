import { readFile } from "node:fs/promises";
import { expect, test, type Page } from "@playwright/test";
import { expectNoViolations, watchForViolations } from "../policy";
import {
  confirmEmail,
  heading,
  newAccount,
  signIn,
  signUp,
  submitSignIn,
} from "./account";

test.describe.configure({ timeout: 90_000 });

const PLAYER = "rook_roller";
const UNKNOWN_PLAYER = "nobody_here";
const IMPORTED =
  "Imported 100 games from rook_roller on chess.com. 6 skipped: no rating or not standard chess.";
const IMPORT_WAIT = { timeout: 30_000 };

type Exported = {
  chess_accounts: { site: string; username: string }[];
  rating_goals: {
    site: string;
    time_class: string;
    current_rating: number;
    goal_rating: number;
  }[];
  games: { site: string; external_id: string }[];
  sync_jobs: { site: string; status: string; imported_count: number }[];
};

async function signedUpAtWelcome(page: Page) {
  const account = newAccount();
  await signUp(page, account);
  await confirmEmail(page, account);
  await signIn(page, account);
  return account;
}

async function linkAndImport(page: Page, username: string) {
  await page.getByLabel("Username").fill(username);
  await page.getByRole("button", { name: "Link and import" }).click();
  await expect(
    page.getByRole("heading", { name: "Step 2 of 2: Set a goal" }),
  ).toBeVisible();
}

async function downloadedData(page: Page) {
  const download = page.waitForEvent("download");
  await page.getByRole("button", { name: "Download my data" }).click();
  const file = await download;
  expect(file.suggestedFilename()).toMatch(
    /^chess-coach-export-\d{4}-\d{2}-\d{2}\.json$/,
  );
  return readFile(await file.path(), "utf8");
}

test("onboard, import, set a goal, then change, download, unlink and delete in settings", async ({
  page,
}) => {
  const violations = await watchForViolations(page);
  const account = await signedUpAtWelcome(page);

  await linkAndImport(page, PLAYER);
  await expect(page.getByText(IMPORTED)).toBeVisible(IMPORT_WAIT);
  await expect(page.getByLabel("Site")).toHaveValue("chesscom");
  await expect(page.getByLabel("Time control")).toHaveValue("blitz");
  await expect(page.getByLabel("Rating now")).toHaveValue("952");
  await page.getByLabel("Time control").selectOption("rapid");
  await expect(page.getByLabel("Rating now")).toHaveValue("958");
  await page.getByLabel("Rating now").fill("1000");
  await page.getByLabel("Goal rating").fill("1100");
  await page.getByRole("button", { name: "Save and see my games" }).click();
  await expect(heading(page, "Your games")).toBeVisible();

  await page.getByRole("link", { name: "Settings" }).click();
  await expect(heading(page, "Settings")).toBeVisible();
  await expect(page.getByText(`chess.com: ${PLAYER}`)).toBeVisible();
  await expect(page.getByText("chess.com Rapid: 1000 to 1100")).toBeVisible();
  await page
    .getByRole("button", { name: "Change chess.com Rapid goal" })
    .click();
  await page.getByLabel("Goal rating").fill("1200");
  await page.getByRole("button", { name: "Save goal" }).click();
  await expect(page.getByText("chess.com Rapid: 1000 to 1200")).toBeVisible();
  await expect(
    page.getByText("Saved the chess.com Rapid goal: 1000 to 1200."),
  ).toBeVisible();

  const text = await downloadedData(page);
  const exported = JSON.parse(text) as Exported;
  expect(text).not.toContain(account.email);
  expect(exported.chess_accounts).toMatchObject([
    { site: "chesscom", username: PLAYER },
  ]);
  expect(exported.rating_goals).toMatchObject([
    {
      site: "chesscom",
      time_class: "rapid",
      current_rating: 1000,
      goal_rating: 1200,
    },
  ]);
  expect(exported.sync_jobs).toMatchObject([
    { site: "chesscom", status: "done", imported_count: 100 },
  ]);
  expect(exported.games).toHaveLength(100);
  expect(new Set(exported.games.map((game) => game.external_id)).size).toBe(
    100,
  );
  for (const game of exported.games) {
    expect(game.site).toBe("chesscom");
    expect(game.external_id).toMatch(/^(live|daily)-[0-9]+$/);
  }

  await page.getByRole("button", { name: "Unlink chess.com" }).click();
  const unlinkDialog = page.getByRole("dialog", { name: "Unlink chess.com?" });
  await expect(unlinkDialog).toContainText(PLAYER);
  await unlinkDialog.getByRole("button", { name: "Unlink" }).click();
  await expect(page.getByText("chess.com: not linked.")).toBeVisible();

  await page.getByRole("button", { name: "Delete my account" }).click();
  const deleteDialog = page.getByRole("dialog", {
    name: "Delete your account?",
  });
  await deleteDialog.getByLabel("Type DELETE to confirm").fill("DELETE");
  await deleteDialog.getByRole("button", { name: "Delete my account" }).click();
  await expect(
    heading(page, "Review your games against your own goal"),
  ).toBeVisible();
  await expect(
    page.getByText("Your account and data were deleted."),
  ).toBeVisible();

  await page.goto("/sign-in");
  await submitSignIn(page, account);
  await expect(page.getByRole("alert")).toHaveText("Wrong email or password.");
  await expectNoViolations(page, violations);
});

test("an unknown username can be changed to one that exists", async ({
  page,
}) => {
  const violations = await watchForViolations(page);
  await signedUpAtWelcome(page);

  await linkAndImport(page, UNKNOWN_PLAYER);
  await expect(page.getByRole("alert")).toContainText(
    "We couldn't find nobody_here on chess.com.",
    IMPORT_WAIT,
  );
  await page.getByRole("button", { name: "Change username" }).click();
  await expect(
    page.getByRole("heading", { name: "Step 1 of 2: Link your games" }),
  ).toBeVisible();

  await linkAndImport(page, PLAYER);
  await expect(page.getByText(IMPORTED)).toBeVisible(IMPORT_WAIT);
  await expect(page.getByRole("alert")).toHaveCount(0);
  await expectNoViolations(page, violations);
});

test("a double click on Link and import shows the running import, not an error", async ({
  page,
}) => {
  const violations = await watchForViolations(page);
  await signedUpAtWelcome(page);

  await page.getByLabel("Username").fill(PLAYER);
  await page.getByRole("button", { name: "Link and import" }).dblclick();

  await expect(page.getByText(IMPORTED)).toBeVisible(IMPORT_WAIT);
  await expect(page.getByRole("alert")).toHaveCount(0);
  await expectNoViolations(page, violations);
});
