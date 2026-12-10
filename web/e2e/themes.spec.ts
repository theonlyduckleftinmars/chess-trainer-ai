import { expect, test, type Page } from "@playwright/test";
import { APP_NAME } from "../src/lib/appName.ts";
import game from "../src/test/fixtures/reviewedGame.json" with { type: "json" };
import { answerApi } from "./fakeApi";
import { expectNoViolations, watchForViolations } from "./policy";
import { answerAuth, seed, signInAs } from "./signedIn";

const MAX_LAYOUT_SHIFT = 0.1;
const FONT_DELAY_MS = 600;
const SLOW_ANSWER_MS = 300;

async function openLanding(page: Page) {
  await page.goto("/");
  await expect(page.getByRole("heading", { level: 1 })).toBeVisible();
}

async function openReview(page: Page, delayMs = 0) {
  await answerApi(
    page,
    { [`GET /games/${game.id}`]: { data: game } },
    { delayMs },
  );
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

function aGame(n: number) {
  return {
    id: `00000000-0000-4000-8000-${String(n).padStart(12, "0")}`,
    site: "chesscom",
    external_id: `live-${n}`,
    played_at: `2026-11-${String(30 - n).padStart(2, "0")}T12:00:00Z`,
    time_class: "rapid",
    user_color: "white",
    result: "win",
    user_rating: 850,
    opponent_rating: 872,
    analysis_status: "none",
    analysis_error: null,
    counts: null,
    opening: null,
  };
}

async function openGames(page: Page, delayMs: number) {
  await answerApi(
    page,
    {
      "GET /chess-accounts": {
        data: [
          {
            site: "chesscom",
            username: "rook_roller",
            last_synced_at: "2026-12-08T10:00:00Z",
          },
        ],
      },
      "GET /goals": {
        data: [
          {
            site: "chesscom",
            time_class: "rapid",
            current_rating: 850,
            goal_rating: 1000,
          },
        ],
      },
      "GET /syncs/latest": { data: null },
      "GET /games": {
        data: Array.from({ length: 20 }, (_, n) => aGame(n + 1)),
        meta: { next_cursor: null },
      },
    },
    { delayMs },
  );
  await answerAuth(page, signInAs("a"));
  await seed(page, "a");
  await page.goto("/games");
  await expect(
    page.getByRole("button", { name: /^Review: / }).first(),
  ).toBeVisible();
}

for (const [width, height] of [
  [320, 568],
  [375, 667],
  [1280, 720],
] as const) {
  test(`the review page moves by 0.1 at most when its answer arrives after the first paint, at ${width} pixels`, async ({
    page,
  }) => {
    await page.setViewportSize({ width, height });

    await openReview(page, SLOW_ANSWER_MS);

    expect(await layoutShift(page)).toBeLessThanOrEqual(MAX_LAYOUT_SHIFT);
  });

  test(`the games page moves by 0.1 at most when its answer arrives after the first paint, at ${width} pixels`, async ({
    page,
  }) => {
    await page.setViewportSize({ width, height });

    await openGames(page, SLOW_ANSWER_MS);

    expect(await layoutShift(page)).toBeLessThanOrEqual(MAX_LAYOUT_SHIFT);
  });
}

const savedAccount = {
  site: "chesscom",
  username: "rook_roller",
  last_synced_at: "2026-12-08T10:00:00Z",
};
const savedGoal = {
  site: "chesscom",
  time_class: "rapid",
  current_rating: 850,
  goal_rating: 1000,
};

const bothAccounts = [
  savedAccount,
  { ...savedAccount, site: "lichess", username: "rook_roller_li" },
];
const fiveGoals = [
  "bullet",
  "blitz",
  "rapid",
  "classical",
  "correspondence",
].map((timeClass) => ({ ...savedGoal, time_class: timeClass }));

for (const [width, height] of [
  [320, 568],
  [375, 667],
  [768, 1024],
  [1280, 720],
] as const) {
  for (const [state, accounts, goals, loaded] of [
    [
      "a linked account and a goal",
      [savedAccount],
      [savedGoal],
      "chess.com Rapid: 850 to 1000",
    ],
    ["no account and no goal", [], [], "No goals yet. Add one below."],
    [
      "both accounts and five goals",
      bothAccounts,
      fiveGoals,
      "chess.com Rapid: 850 to 1000",
    ],
  ] as const) {
    test(`the settings page with ${state} moves by 0.1 at most when its answers arrive after the first paint, at ${width} pixels`, async ({
      page,
    }) => {
      await page.setViewportSize({ width, height });
      await answerApi(
        page,
        {
          "GET /chess-accounts": { data: accounts },
          "GET /goals": { data: goals },
        },
        { delayMs: SLOW_ANSWER_MS },
      );
      await answerAuth(page, signInAs("a"));
      await seed(page, "a");
      await page.goto("/settings");
      await expect(page.getByText(loaded)).toBeVisible();

      expect(await layoutShift(page)).toBeLessThanOrEqual(MAX_LAYOUT_SHIFT);
    });
  }
}
