import { expect, type Page } from "@playwright/test";
import { linkIn, waitForEmail } from "./mail";

export const SIGN_UP_EMAIL = /^Confirm your email for chrainer\.ai$/;

export type Account = { email: string; password: string };

export function newAccount(): Account {
  return {
    email: `flow-${crypto.randomUUID()}@example.com`,
    password: `pw-${crypto.randomUUID()}`,
  };
}

export function heading(page: Page, name: string) {
  return page.getByRole("heading", { level: 1, name });
}

export async function signUp(page: Page, account: Account) {
  await page.goto("/sign-up");
  await page.getByLabel("Email").fill(account.email);
  await page.getByLabel("Password").fill(account.password);
  const [response] = await Promise.all([
    page.waitForResponse(
      (candidate) =>
        candidate.request().method() === "POST" &&
        new URL(candidate.url()).pathname === "/auth/v1/signup",
    ),
    page.getByRole("button", { name: "Create account" }).click(),
  ]);
  expect(response.status()).toBe(200);
  await expect(heading(page, "Check your email")).toBeVisible();
}

export async function submitSignIn(page: Page, account: Account) {
  await page.getByLabel("Email").fill(account.email);
  await page.getByLabel("Password").fill(account.password);
  await page.getByRole("button", { name: "Sign in" }).click();
}

export async function expectWelcome(page: Page) {
  await expect(heading(page, "Welcome")).toBeVisible();
  await expect(page).toHaveURL("http://localhost:5173/welcome");
  await expect(
    page.getByRole("heading", { name: "Step 1 of 3: Link your games" }),
  ).toBeVisible();
}

export async function signIn(page: Page, account: Account) {
  await page.goto("/sign-in");
  await submitSignIn(page, account);
  await expectWelcome(page);
}

export async function openLink(page: Page, link: string, title: string) {
  await page.goto(link);
  await expect(heading(page, title)).toBeVisible();
  expect(page.url()).toBe("http://localhost:5173/auth/callback");
}

export async function confirmWithLink(page: Page, link: string) {
  await openLink(page, link, "Confirm your email");
  await page.getByRole("button", { name: "Confirm my email" }).click();
  await expect(
    page.getByText("Your email is confirmed. Sign in to continue."),
  ).toBeVisible();
}

export async function confirmEmail(page: Page, account: Account) {
  const mail = await waitForEmail(account.email, SIGN_UP_EMAIL);
  await confirmWithLink(page, linkIn(mail, "signup"));
}
