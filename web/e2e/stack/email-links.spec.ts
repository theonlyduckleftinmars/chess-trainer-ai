import { expect, test, type Browser, type Page } from "@playwright/test";
import { answerApi } from "../fakeApi";
import { expectNoViolations, watchForViolations } from "../policy";
import { backdateSignUpEmail } from "./database";
import { linkIn, waitForEmail, waitForEmails, type Mail } from "./mail";

const SIGN_UP_EMAIL = /^Confirm your email for Chess Coach$/;
const RESET_EMAIL = /^Choose a new password for Chess Coach$/;
const SESSION_KEY = "supabase.auth.token";

const NO_ACCOUNT_YET = {
  "GET /chess-accounts": { data: [] },
  "GET /goals": { data: [] },
};

type Account = { email: string; password: string };

function newAccount(): Account {
  return {
    email: `flow-${crypto.randomUUID()}@example.com`,
    password: `pw-${crypto.randomUUID()}`,
  };
}

async function freshPage(
  browser: Browser,
  baseURL: string | undefined,
  violations: string[],
) {
  const page = await (await browser.newContext({ baseURL })).newPage();
  await watchForViolations(page, violations);
  await answerApi(page, NO_ACCOUNT_YET);
  return page;
}

async function padBeforeSessionWrites(page: Page) {
  await page.addInitScript((key) => {
    const { setItem, removeItem } = Storage.prototype;
    function pad(storage: Storage) {
      for (let i = 0; i < 2; i++) {
        setItem.call(
          storage,
          `padding-${i}`,
          "x".repeat(200_000) + crypto.randomUUID(),
        );
      }
    }
    Storage.prototype.setItem = function (this: Storage, name, value) {
      if (name === key) pad(this);
      setItem.call(this, name, value);
    };
    Storage.prototype.removeItem = function (this: Storage, name) {
      if (name === key) pad(this);
      removeItem.call(this, name);
    };
  }, SESSION_KEY);
}

async function twoTabs(
  browser: Browser,
  baseURL: string | undefined,
  violations: string[],
) {
  const context = await browser.newContext({ baseURL });
  const first = await context.newPage();
  const second = await context.newPage();
  await watchForViolations(first, violations);
  await watchForViolations(second, violations);
  await padBeforeSessionWrites(second);
  return { first, second };
}

function heading(page: Page, name: string) {
  return page.getByRole("heading", { level: 1, name });
}

async function signUp(page: Page, account: Account) {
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

async function submitSignIn(page: Page, account: Account) {
  await page.getByLabel("Email").fill(account.email);
  await page.getByLabel("Password").fill(account.password);
  await page.getByRole("button", { name: "Sign in" }).click();
}

async function expectWelcome(page: Page) {
  await expect(heading(page, "Welcome")).toBeVisible();
  await expect(page).toHaveURL("http://localhost:5173/welcome");
  await expect(
    page.getByRole("heading", { name: "Step 1 of 2: Link your games" }),
  ).toBeVisible();
}

async function signIn(page: Page, account: Account) {
  await page.goto("/sign-in");
  await submitSignIn(page, account);
  await expectWelcome(page);
}

async function openLink(page: Page, link: string, title: string) {
  await page.goto(link);
  await expect(heading(page, title)).toBeVisible();
  expect(page.url()).toBe("http://localhost:5173/auth/callback");
}

async function confirmWithLink(page: Page, link: string) {
  await openLink(page, link, "Confirm your email");
  await page.getByRole("button", { name: "Confirm my email" }).click();
  await expect(
    page.getByText("Your email is confirmed. Sign in to continue."),
  ).toBeVisible();
}

async function confirmEmail(page: Page, account: Account) {
  const mail = await waitForEmail(account.email, SIGN_UP_EMAIL);
  await confirmWithLink(page, linkIn(mail, "signup"));
}

function linkOtherThan(mails: Mail[], known: string) {
  const link = mails
    .map((mail) => linkIn(mail, "signup"))
    .find((candidate) => candidate !== known);
  if (link === undefined) throw new Error("No sign-up email holds a new link");
  return link;
}

async function requestReset(page: Page, account: Account) {
  await page.goto("/forgot-password");
  await page.getByLabel("Email").fill(account.email);
  await page.getByRole("button", { name: "Email me a link" }).click();
  await expect(
    page.getByText("If that email has an account, we sent a link."),
  ).toBeVisible();
}

async function chooseNewPassword(
  page: Page,
  account: Account,
  password: string,
) {
  const mail = await waitForEmail(account.email, RESET_EMAIL);
  expect(mail.text).toContain("one hour");
  expect(mail.text).toContain("ignore this email");
  await openLink(page, linkIn(mail, "recovery"), "Reset your password");
  await page.getByRole("button", { name: "Choose a new password" }).click();
  await expect(heading(page, "Choose a new password")).toBeVisible();
  await expect(page.getByText(account.email)).toBeVisible();
  await page.getByLabel("New password").fill(password);
  await page.getByRole("button", { name: "Show password" }).click();
  await expect(page.getByLabel("New password")).toHaveValue(password);
  await page.getByRole("button", { name: "Save new password" }).click();
  await expect(heading(page, "Your games")).toBeVisible();
  await expect(page.getByText("Password changed")).toBeVisible();
  await page.reload();
  await expect(heading(page, "Your games")).toBeVisible();
  await expect(page.getByText("Password changed")).toHaveCount(0);
}

async function openResetPage(page: Page, account: Account) {
  const mail = await waitForEmail(account.email, RESET_EMAIL);
  await openLink(page, linkIn(mail, "recovery"), "Reset your password");
  await page.getByRole("button", { name: "Choose a new password" }).click();
  await expect(heading(page, "Choose a new password")).toBeVisible();
  await expect(page.getByText(account.email)).toBeVisible();
}

async function readyToReset(page: Page, account: Account) {
  await signUp(page, account);
  await confirmEmail(page, account);
  await requestReset(page, account);
}

async function refusedSignIn(page: Page, account: Account) {
  await page.goto("/sign-in");
  await submitSignIn(page, account);
  await expect(page.getByRole("alert")).toHaveText("Wrong email or password.");
}

function storedSession(page: Page) {
  return page.evaluate((key) => localStorage.getItem(key), SESSION_KEY);
}

async function signedInEmail(page: Page) {
  const stored = await storedSession(page);
  return (JSON.parse(stored ?? "null") as { user: { email: string } } | null)
    ?.user.email;
}

test("sign up, confirm the email, then sign in", async ({
  browser,
  baseURL,
}) => {
  const violations: string[] = [];
  const page = await freshPage(browser, baseURL, violations);
  const account = newAccount();
  await signUp(page, account);
  const mail = await waitForEmail(account.email, SIGN_UP_EMAIL);
  expect(mail.text).toContain("one hour");
  expect(mail.text).toContain("ignore this email");

  const response = await page.goto(linkIn(mail, "signup"));

  expect(response?.headers()["content-security-policy"]).toContain(
    `connect-src 'self' ${process.env.SUPABASE_API_URL}`,
  );
  await expect(heading(page, "Confirm your email")).toBeVisible();
  expect(page.url()).toBe("http://localhost:5173/auth/callback");
  await page.getByRole("button", { name: "Confirm my email" }).click();
  await expect(
    page.getByText("Your email is confirmed. Sign in to continue."),
  ).toBeVisible();
  expect(await storedSession(page)).toBeNull();
  await expect(page.getByRole("button", { name: "Sign out" })).toHaveCount(0);

  await page.getByRole("main").getByRole("link", { name: "Sign in" }).click();
  await submitSignIn(page, account);
  await expectWelcome(page);
  await expectNoViolations(page, violations);
});

test("confirm in a fresh browser", async ({ browser, baseURL }) => {
  const violations: string[] = [];
  const first = await freshPage(browser, baseURL, violations);
  const second = await freshPage(browser, baseURL, violations);
  const account = newAccount();
  await signUp(first, account);

  await confirmEmail(second, account);
  await signIn(second, account);

  expect(await storedSession(first)).toBeNull();
  await expectNoViolations(second, violations);
});

test("confirming another account's link while signed in keeps you signed in as yourself", async ({
  browser,
  baseURL,
}) => {
  const violations: string[] = [];
  const mine = await freshPage(browser, baseURL, violations);
  const theirs = await freshPage(browser, baseURL, violations);
  const me = newAccount();
  const them = newAccount();
  await signUp(mine, me);
  await confirmEmail(mine, me);
  await signIn(mine, me);
  await signUp(theirs, them);

  await confirmEmail(mine, them);

  expect(await signedInEmail(mine)).toBe(me.email);
  await mine.goto("/games");
  await expect(heading(mine, "Your games")).toBeVisible();
  await expect(mine.getByRole("button", { name: "Sign out" })).toBeVisible();
  await signIn(theirs, them);
  await expectNoViolations(mine, violations);
});

test("an address signed up twice keeps the first password until a reset", async ({
  browser,
  baseURL,
}) => {
  const violations: string[] = [];
  const first = await freshPage(browser, baseURL, violations);
  const second = await freshPage(browser, baseURL, violations);
  const reset = await freshPage(browser, baseURL, violations);
  const firstPerson = newAccount();
  const secondPerson = { ...newAccount(), email: firstPerson.email };
  await signUp(first, firstPerson);
  const firstLink = linkIn(
    await waitForEmail(firstPerson.email, SIGN_UP_EMAIL),
    "signup",
  );
  backdateSignUpEmail(firstPerson.email);
  await signUp(second, secondPerson);
  const secondLink = linkOtherThan(
    await waitForEmails(firstPerson.email, SIGN_UP_EMAIL, 2),
    firstLink,
  );

  await confirmWithLink(second, secondLink);

  await refusedSignIn(second, secondPerson);
  await requestReset(second, secondPerson);
  const newPassword = `pw-${crypto.randomUUID()}`;
  await chooseNewPassword(reset, secondPerson, newPassword);
  await refusedSignIn(first, firstPerson);
  await signIn(first, { ...secondPerson, password: newPassword });
  await expectNoViolations(first, violations);
});

test("reset the password in a fresh browser, then sign in with the new one", async ({
  browser,
  baseURL,
}) => {
  const violations: string[] = [];
  const asking = await freshPage(browser, baseURL, violations);
  const opening = await freshPage(browser, baseURL, violations);
  const account = newAccount();
  await signUp(asking, account);
  await confirmEmail(asking, account);
  await requestReset(asking, account);
  const newPassword = `pw-${crypto.randomUUID()}`;

  await chooseNewPassword(opening, account, newPassword);

  expect(await signedInEmail(opening)).toBe(account.email);
  await opening.getByRole("button", { name: "Sign out" }).click();
  await refusedSignIn(opening, account);
  await signIn(opening, { ...account, password: newPassword });
  await expectNoViolations(opening, violations);
});

test("a sign-up link opened a second time says it was already used", async ({
  browser,
  baseURL,
}) => {
  const violations: string[] = [];
  const page = await freshPage(browser, baseURL, violations);
  const again = await freshPage(browser, baseURL, violations);
  const account = newAccount();
  await signUp(page, account);
  const link = linkIn(
    await waitForEmail(account.email, SIGN_UP_EMAIL),
    "signup",
  );
  await confirmEmail(page, account);

  await openLink(again, link, "Confirm your email");
  await again.getByRole("button", { name: "Confirm my email" }).click();

  await expect(again.getByRole("alert")).toHaveText(
    "This link has expired or was already used.",
  );
  await expect(
    again.getByRole("main").getByRole("link", { name: "Sign in" }),
  ).toBeVisible();
  await again.getByLabel("Email").fill(account.email);
  await again.getByRole("button", { name: "Send a new link" }).click();
  await expect(
    again.getByText("If that email needs confirming, we sent a link."),
  ).toBeVisible();
  await expectNoViolations(again, violations);
});

test("a reset link opened a second time offers a new one", async ({
  browser,
  baseURL,
}) => {
  const violations: string[] = [];
  const page = await freshPage(browser, baseURL, violations);
  const account = newAccount();
  await signUp(page, account);
  await confirmEmail(page, account);
  await requestReset(page, account);
  const link = linkIn(
    await waitForEmail(account.email, RESET_EMAIL),
    "recovery",
  );
  await chooseNewPassword(page, account, `pw-${crypto.randomUUID()}`);

  await openLink(page, link, "Reset your password");
  await page.getByRole("button", { name: "Choose a new password" }).click();

  await expect(page.getByRole("alert")).toHaveText(
    "This link has expired or was already used.",
  );
  await page.getByRole("link", { name: "Send a new link" }).click();
  await expect(heading(page, "Forgot your password?")).toBeVisible();
  await expectNoViolations(page, violations);
});

test("a reset page follows another tab that opens a different account's reset link", async ({
  browser,
  baseURL,
}) => {
  const violations: string[] = [];
  const { first: tabOne, second: tabTwo } = await twoTabs(
    browser,
    baseURL,
    violations,
  );
  const one = newAccount();
  const two = newAccount();
  await readyToReset(tabOne, one);
  await readyToReset(tabOne, two);
  await openResetPage(tabOne, one);
  await tabOne.getByLabel("New password").fill(`typed-for-${one.email}`);

  await openResetPage(tabTwo, two);

  await expect(tabOne.getByText(two.email)).toBeVisible();
  await expect(tabOne.getByText(one.email)).toHaveCount(0);
  await expect(tabOne.getByLabel("New password")).toHaveValue("");
  const newPassword = `pw-${crypto.randomUUID()}`;
  await tabOne.getByLabel("New password").fill(newPassword);
  await tabOne.getByRole("button", { name: "Save new password" }).click();
  await expect(heading(tabOne, "Your games")).toBeVisible();
  const afterwards = await freshPage(browser, baseURL, violations);
  await signIn(afterwards, { ...two, password: newPassword });
  const untouched = await freshPage(browser, baseURL, violations);
  await signIn(untouched, one);
  await expectNoViolations(tabOne, violations);
});

test("a reset page sends a visitor who signed out in another tab to forgot-password", async ({
  browser,
  baseURL,
}) => {
  const violations: string[] = [];
  const { first: tabOne, second: tabTwo } = await twoTabs(
    browser,
    baseURL,
    violations,
  );
  const account = newAccount();
  await readyToReset(tabOne, account);
  await openResetPage(tabOne, account);
  await tabOne.getByLabel("New password").fill(`pw-${crypto.randomUUID()}`);
  await tabTwo.goto("/games");
  await expect(heading(tabTwo, "Your games")).toBeVisible();

  await tabTwo.getByRole("button", { name: "Sign out" }).click();

  await expect(heading(tabOne, "Forgot your password?")).toBeVisible();
  expect(await storedSession(tabOne)).toBeNull();
  await expectNoViolations(tabOne, violations);
});
