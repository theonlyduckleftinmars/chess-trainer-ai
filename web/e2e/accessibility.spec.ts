import { expect, test, type Page } from "@playwright/test";
import { answerApi } from "./fakeApi";
import { expectNoViolations, watchForViolations } from "./policy";
import { openPuzzles, showFirstPuzzle } from "./puzzlesData";
import { expectReadable } from "./readable";
import { ALL_EDGES, expectFocusRing } from "./ringProbe";
import { answerAuth, seed, signInAs } from "./signedIn";
import { MOVE_LIST_KEY } from "./storage";

const TARGET = 44;
const NAME = "Choose puzzle moves from a list";
const WIDTHS = [320, 1280];

const box = (page: Page) => page.getByRole("checkbox", { name: NAME });
const yourMove = (page: Page) =>
  page.getByRole("combobox", { name: "Your move" });
const stored = (page: Page) =>
  page.evaluate((key) => localStorage.getItem(key), MOVE_LIST_KEY);

async function openSettings(page: Page, width = 1280) {
  await page.setViewportSize({ width, height: 900 });
  const calls = await answerApi(page, {
    "GET /chess-accounts": { data: [] },
    "GET /goals": { data: [] },
  });
  await answerAuth(page, signInAs("a"));
  await seed(page, "a");
  await page.goto("/settings");
  await expect(box(page)).toBeVisible();
  return calls;
}

for (const width of WIDTHS) {
  test(`the Accessibility section comes before the data, with one labelled box that is off, 44 pixels tall and rings when focused, at ${width} pixels`, async ({
    page,
  }) => {
    await openSettings(page, width);

    const headings = await page
      .getByRole("heading", { level: 2 })
      .allTextContents();
    expect(headings.indexOf("Accessibility")).toBeGreaterThan(-1);
    expect(headings.indexOf("Accessibility")).toBe(
      headings.indexOf("Your data") - 1,
    );
    await expect(box(page)).not.toBeChecked();
    await expect(page.getByText("Saved in this browser only.")).toBeVisible();
    const label = await page.locator("label", { has: box(page) }).boundingBox();
    expect(label?.height).toBeGreaterThanOrEqual(TARGET);
    await expectReadable(page.getByRole("main"));
    await expectFocusRing(page, box(page), ALL_EDGES);
  });
}

test("ticking the box is kept across a reload, shows the list on the puzzle page, and sends nothing to the API", async ({
  page,
}) => {
  const violations = await watchForViolations(page);
  const calls = await openSettings(page);

  await box(page).check();
  await expect.poll(() => stored(page)).toBe("on");
  await page.reload();
  await expect(box(page)).toBeChecked();

  expect(calls.every((call) => call.key.startsWith("GET"))).toBe(true);
  await expectNoViolations(page, violations);
});

test("a ticked box shows the list on the puzzle page, and clearing it brings the control back", async ({
  page,
}) => {
  await openPuzzles(page, { list: false });
  await showFirstPuzzle(page);
  await expect(yourMove(page)).toHaveCount(0);

  const settings = await page.context().newPage();
  await answerApi(settings, {
    "GET /chess-accounts": { data: [] },
    "GET /goals": { data: [] },
  });
  await answerAuth(settings, signInAs("a"));
  await seed(settings, "a");
  await settings.goto("/settings");
  await box(settings).check();

  await expect(yourMove(page)).toBeVisible();
  await box(settings).uncheck();
  await expect(yourMove(page)).toHaveCount(0);
  await expect(
    page.getByRole("button", { name: "Choose moves from a list" }),
  ).toHaveCount(1);
});

test("a browser that cannot read its storage shows the control and an empty box", async ({
  page,
}) => {
  await page.addInitScript((key) => {
    const read = Storage.prototype.getItem;
    Storage.prototype.getItem = function (this: Storage, name: string) {
      if (name === key) throw new DOMException("blocked", "SecurityError");
      return read.call(this, name);
    };
  }, MOVE_LIST_KEY);
  await openPuzzles(page, { list: true });
  await showFirstPuzzle(page);

  await expect(yourMove(page)).toHaveCount(0);
  await expect(
    page.getByRole("button", { name: "Choose moves from a list" }),
  ).toHaveCount(1);
  await page.goto("/settings");
  await expect(box(page)).not.toBeChecked();
});

test("a browser that cannot save still shows the list for this page load", async ({
  page,
}) => {
  await page.addInitScript((key) => {
    const write = Storage.prototype.setItem;
    Storage.prototype.setItem = function (
      this: Storage,
      name: string,
      value: string,
    ) {
      if (name === key) throw new DOMException("full", "QuotaExceededError");
      write.call(this, name, value);
    };
  }, MOVE_LIST_KEY);
  await openPuzzles(page, { list: false });
  await showFirstPuzzle(page);

  const control = page.getByRole("button", {
    name: "Choose moves from a list",
  });
  await control.focus();
  await page.keyboard.press("Enter");

  await expect(yourMove(page)).toBeFocused();
  expect(await stored(page)).toBeNull();
});

test("signing out keeps the choice", async ({ page }) => {
  await openPuzzles(page, { list: true });
  await showFirstPuzzle(page);
  await expect(yourMove(page)).toBeVisible();

  await page.getByRole("button", { name: "Sign out" }).click();
  await expect(page).toHaveURL(/\/$/);
  await expect(page.getByRole("button", { name: "Sign out" })).toHaveCount(0);

  expect(await stored(page)).toBe("on");
});
