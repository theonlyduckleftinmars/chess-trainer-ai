import { expect, test, type Page } from "@playwright/test";
import { answerApi, gamesMeta } from "./fakeApi";
import { ACCOUNTS } from "./gamesData";
import { answerRepertoire } from "./repertoireData";
import { answerAuth, seed, signInAs } from "./signedIn";

const TARGET = 44;
const WIDTHS = [320, 375, 1280];

async function signIn(page: Page) {
  await answerAuth(page, signInAs("a"));
  await seed(page, "a");
}

const fitsTheScreen = (page: Page) =>
  page.evaluate(
    () => document.documentElement.scrollWidth <= window.innerWidth,
  );

for (const width of WIDTHS) {
  test(`the games first-use state is a title and one line under an ink rule, with no button but Sync, at ${width} pixels`, async ({
    page,
  }) => {
    await page.setViewportSize({ width, height: 800 });
    await answerApi(page, {
      "GET /chess-accounts": ACCOUNTS,
      "GET /goals": { data: [] },
      "GET /syncs/latest": { data: null },
      "GET /games": { data: [], meta: gamesMeta({ total: 0 }) },
    });
    await signIn(page);
    await page.goto("/games");

    const title = page.getByRole("heading", { level: 2, name: "No games yet" });
    await expect(title).toBeVisible();
    const empty = title.locator("..");
    await expect(
      empty.getByText(
        "Your rated games show up here after your first sync finishes.",
      ),
    ).toBeVisible();
    await expect(empty.getByRole("button")).toHaveCount(0);
    await expect(page.getByRole("button", { name: /^Sync/ })).toHaveCount(1);
    const rule = await empty.evaluate((node) => {
      const style = getComputedStyle(node);
      return {
        width: style.borderTopWidth,
        colour: style.borderTopColor,
        ink: getComputedStyle(document.body).color,
        radius: style.borderRadius,
        fill: style.backgroundColor,
      };
    });
    expect(rule.width).toBe("2px");
    expect(rule.colour).toBe(rule.ink);
    expect(rule.radius).toBe("0px");
    expect(rule.fill).toBe("rgba(0, 0, 0, 0)");
    expect(await fitsTheScreen(page)).toBe(true);
  });

  test(`Repertoire's empty filter state has a Show all openings button that clears the filters, at ${width} pixels`, async ({
    page,
  }) => {
    await page.setViewportSize({ width, height: 800 });
    await answerRepertoire(page);
    await signIn(page);
    await page.goto("/repertoire?site=lichess");

    const title = page.getByRole("heading", {
      level: 2,
      name: "No openings match these filters",
    });
    await expect(title).toBeVisible();
    const button = page.getByRole("button", { name: "Show all openings" });
    const box = await button.boundingBox();
    expect(box?.height).toBeGreaterThanOrEqual(TARGET);
    expect(box?.width).toBeGreaterThanOrEqual(TARGET);
    expect(await fitsTheScreen(page)).toBe(true);

    await button.click();

    await expect(page.getByRole("table", { name: "As White" })).toBeVisible();
    expect(new URL(page.url()).search).toBe("");
    await expect(page.getByLabel("Site")).toBeFocused();
    await expect(page.getByLabel("Site")).toHaveValue("");
  });
}
