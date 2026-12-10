import { expect, test, type Page } from "@playwright/test";
import { APP_NAME } from "../src/lib/appName.ts";
import game from "../src/test/fixtures/reviewedGame.json" with { type: "json" };
import { answerApi } from "./fakeApi";
import { expectNoViolations, watchForViolations } from "./policy";
import { answerAuth, seed, signInAs } from "./signedIn";

const MAX_LAYOUT_SHIFT = 0.1;
const FONT_DELAY_MS = 600;

async function openLanding(page: Page) {
  await page.goto("/");
  await expect(page.getByRole("heading", { level: 1 })).toBeVisible();
}

async function openReview(page: Page) {
  await answerApi(page, { [`GET /games/${game.id}`]: { data: game } });
  await answerAuth(page, signInAs("a"));
  await seed(page, "a");
  await page.goto(`/games/${game.id}`);
  await expect(page.locator("svg.recharts-surface")).toBeVisible();
}

function layoutShift(page: Page) {
  return page.evaluate(
    () =>
      new Promise<number>((resolve) => {
        let total = 0;
        new PerformanceObserver((list) => {
          for (const entry of list.getEntries()) {
            const shift = entry as PerformanceEntry & {
              value: number;
              hadRecentInput: boolean;
            };
            if (!shift.hadRecentInput) total += shift.value;
          }
        }).observe({ type: "layout-shift", buffered: true });
        setTimeout(() => resolve(total), 200);
      }),
  );
}

function archivoLoaded(page: Page) {
  return page.waitForFunction(() =>
    [...document.fonts].some(
      (face) => /^"?Archivo"?$/.test(face.family) && face.status === "loaded",
    ),
  );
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

test("Archivo loads from the app's own files and swapping it in moves the page by 0.1 at most, on the landing page", async ({
  page,
}) => {
  const violations = await watchForViolations(page);
  const fonts: string[] = [];
  page.on("response", (response) => {
    if (response.url().endsWith(".woff2")) fonts.push(response.url());
  });
  await page.route("**/*.woff2", async (route) => {
    await new Promise((resolve) => setTimeout(resolve, FONT_DELAY_MS));
    await route.fallback();
  });

  await openLanding(page);
  await archivoLoaded(page);

  expect(await layoutShift(page)).toBeLessThanOrEqual(MAX_LAYOUT_SHIFT);
  expect(fonts).toHaveLength(1);
  expect(fonts[0]).toMatch(
    /^http:\/\/localhost:4173\/assets\/archivo-latin-var-/,
  );
  await expectNoViolations(page, violations);
});

test("swapping Archivo in moves the page by 0.1 at most, on the review page", async ({
  page,
}) => {
  await page.route("**/*.woff2", async (route) => {
    await new Promise((resolve) => setTimeout(resolve, FONT_DELAY_MS));
    await route.fallback();
  });

  await openReview(page);
  await archivoLoaded(page);

  expect(await layoutShift(page)).toBeLessThanOrEqual(MAX_LAYOUT_SHIFT);
});

test("the shipped stylesheet holds no rule that only a test file asked for", async ({
  page,
}) => {
  await page.goto("/");
  const href = await page
    .locator('link[rel="stylesheet"]')
    .getAttribute("href");
  const response = await page.request.get(new URL(href ?? "", page.url()).href);

  const css = await response.text();

  expect(css).toContain("--background");
  expect(css).not.toMatch(/--color-(?:white|black|[a-z]+-\d{2,3})\b/);
  expect(css).not.toContain("bg-\\[red\\]");
});

test("the page is named before any script runs", async ({ page }) => {
  const response = await page.request.get("/");

  const html = await response.text();

  expect(html).toContain(`<title>${APP_NAME}</title>`);
  expect(html).not.toContain("%APP_NAME%");
});
