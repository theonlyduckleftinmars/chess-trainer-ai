import { expect, test, type Page } from "@playwright/test";

async function openLanding(page: Page) {
  await page.goto("/");
  await expect(page.getByRole("heading", { level: 1 })).toBeVisible();
}

test("the page follows the system colour scheme", async ({ page }) => {
  const scheme = test.info().project.use.colorScheme;
  await openLanding(page);

  const { colorScheme, lightness } = await page.evaluate(() => {
    const context = document.createElement("canvas").getContext("2d");
    if (!context) throw new Error("no canvas to resolve colours with");
    context.fillStyle = getComputedStyle(document.body).backgroundColor;
    context.fillRect(0, 0, 1, 1);
    const [r, g, b] = context.getImageData(0, 0, 1, 1).data;
    return {
      colorScheme: getComputedStyle(document.documentElement).colorScheme,
      lightness: (r + g + b) / 3 / 255,
    };
  });

  expect(colorScheme).toBe(scheme);
  if (scheme === "dark") expect(lightness).toBeLessThan(0.2);
  else expect(lightness).toBeGreaterThan(0.8);
});
