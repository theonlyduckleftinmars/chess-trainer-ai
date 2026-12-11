import { expect, test, type Locator, type Page } from "@playwright/test";
import { answerRepertoire } from "./repertoireData";
import { answerAuth, seed, signInAs } from "./signedIn";

const CLEAR = "rgba(0, 0, 0, 0)";

async function openRepertoire(page: Page) {
  await answerRepertoire(page);
  await answerAuth(page, signInAs("a"));
  await seed(page, "a");
  await page.goto("/repertoire");
  const row = page.getByRole("row").filter({ hasText: "Sicilian Defense" });
  await expect(row).toBeVisible();
  return row;
}

const washOf = (row: Locator) =>
  row.evaluate((el) => getComputedStyle(el).backgroundColor);

test("a table row under the mouse takes the wash", async ({ page }) => {
  const row = await openRepertoire(page);
  expect(await page.evaluate(() => matchMedia("(hover: hover)").matches)).toBe(
    true,
  );

  await row.getByRole("cell").nth(1).hover();

  await expect.poll(() => washOf(row)).not.toBe(CLEAR);
});

test.describe("on a touch screen", () => {
  test.use({ hasTouch: true, isMobile: true });

  test("a tapped table row keeps no wash", async ({ page }) => {
    const row = await openRepertoire(page);
    expect(
      await page.evaluate(() => matchMedia("(hover: hover)").matches),
    ).toBe(false);

    await row.getByRole("cell").nth(1).tap();
    await page.waitForTimeout(400);

    expect(await washOf(row)).toBe(CLEAR);
  });
});
