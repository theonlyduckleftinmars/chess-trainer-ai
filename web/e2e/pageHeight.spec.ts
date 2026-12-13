import { expect, test } from "@playwright/test";
import { answerApi, gamesMeta } from "./fakeApi";
import { answerAuth, seed, signInAs } from "./signedIn";

for (const [width, bar] of [
  [375, 56],
  [639, 56],
  [640, 72],
  [1280, 72],
] as const) {
  test(`a page is at least as tall as the screen less the ${bar} pixel top bar, at ${width} pixels`, async ({
    page,
  }) => {
    const height = 700;
    await page.setViewportSize({ width, height });
    await answerApi(page, {
      "GET /chess-accounts": { data: [] },
      "GET /goals": { data: [] },
      "GET /syncs/latest": { data: null },
      "GET /games": { data: [], meta: gamesMeta() },
    });
    await answerAuth(page, signInAs("a"));
    await seed(page, "a");
    await page.goto("/games");
    await expect(page.getByRole("heading", { level: 1 })).toBeVisible();

    const sizes = await page.evaluate(() => {
      const band = document.querySelector("header")?.firstElementChild;
      const main = document.querySelector("main");
      if (!band || !main) throw new Error("no page");
      return {
        band: parseFloat(getComputedStyle(band).minHeight),
        main: parseFloat(getComputedStyle(main).minHeight),
      };
    });

    expect(sizes.band).toBe(bar);
    expect(sizes.main).toBe(height - bar);
  });
}
