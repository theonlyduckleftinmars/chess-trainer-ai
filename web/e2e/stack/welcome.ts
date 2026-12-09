import { expect, type Page } from "@playwright/test";
import { confirmEmail, newAccount, signIn, signUp } from "./account";
import { leaveReviews } from "./redis";

export async function signedUpAtWelcome(page: Page, reviews: number) {
  const account = newAccount();
  await signUp(page, account);
  await confirmEmail(page, account);
  await signIn(page, account);
  await leaveReviews(page, reviews);
  return account;
}

export async function linkAndImport(page: Page, username: string) {
  await page.getByLabel("Username").fill(username);
  await page.getByRole("button", { name: "Link and import" }).click();
  await expect(
    page.getByRole("heading", { name: "Step 2 of 2: Set a goal" }),
  ).toBeVisible();
}
