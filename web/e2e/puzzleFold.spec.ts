import { expect, test, type Page } from "@playwright/test";
import { openPuzzles } from "./puzzlesData";
import { barTop } from "./tabBarPages";

const FOLDS = [
  [375, 812],
  [390, 844],
] as const;
const FACES = [
  ["the fallback font", "error"],
  ["Archivo", "loaded"],
] as const;

async function openFirstScreen(
  page: Page,
  width: number,
  height: number,
  status: string,
) {
  if (status === "error") await page.route("**/*.woff2", (r) => r.abort());
  await openPuzzles(page, { width, height });
  const plate = page.getByRole("img", { name: /^Chess board\./ });
  await expect(plate).toBeVisible();
  await expect(page.locator("[data-tap]")).toHaveCount(64);
  await page.waitForFunction(
    (wanted) =>
      [...document.fonts].some(
        (face) => /^"?Archivo"?$/.test(face.family) && face.status === wanted,
      ),
    status,
  );
  await page.evaluate(() => document.fonts.ready);
  return plate;
}

for (const [face, status] of FACES) {
  for (const [width, height] of FOLDS) {
    test(`the whole board is above the tab bar on the first screen with ${face}, at ${width} by ${height}`, async ({
      page,
    }) => {
      const plate = await openFirstScreen(page, width, height, status);

      expect(await page.evaluate(() => scrollY)).toBe(0);
      const box = await plate.boundingBox();
      expect(box).not.toBeNull();
      expect(box!.y + box!.height).toBeLessThanOrEqual(await barTop(page));
    });
  }
}
