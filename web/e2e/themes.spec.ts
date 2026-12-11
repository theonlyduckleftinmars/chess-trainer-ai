import { expect, test, type Page } from "@playwright/test";
import { APP_NAME } from "../src/lib/appName.ts";
import game from "../src/test/fixtures/reviewedGame.json" with { type: "json" };
import { answerApi } from "./fakeApi";
import { expectNoViolations, watchForViolations } from "./policy";
import { answerAuth, seed, signInAs } from "./signedIn";

const MAX_LAYOUT_SHIFT = 0.1;
const FONT_DELAY_MS = 600;
const SLOW_ANSWER_MS = 300;
const NOW = new Date("2026-12-10T10:00:30Z");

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

function layoutShift(page: Page, since = 0) {
  return page.evaluate(
    (after) =>
      new Promise<{ total: number; steps: string[] }>((resolve) => {
        let total = 0;
        const steps: string[] = [];
        new PerformanceObserver((list) => {
          for (const entry of list.getEntries()) {
            const shift = entry as PerformanceEntry & {
              value: number;
              hadRecentInput: boolean;
              sources?: { node: Node | null }[];
            };
            if (shift.hadRecentInput || shift.startTime <= after) continue;
            total += shift.value;
            const moved = (shift.sources ?? [])
              .map((source) => source.node?.nodeName ?? "?")
              .join(" ");
            steps.push(
              `${shift.value.toFixed(3)} at ${Math.round(shift.startTime)} ms moved ${moved}`,
            );
          }
        }).observe({ type: "layout-shift", buffered: true });
        setTimeout(() => resolve({ total, steps }), 200);
      }),
    since,
  );
}

async function expectLittleShift(page: Page, since = 0) {
  const { total, steps } = await layoutShift(page, since);
  expect(total, steps.join("; ")).toBeLessThanOrEqual(MAX_LAYOUT_SHIFT);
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

  await expectLittleShift(page);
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

  await expectLittleShift(page);
});

for (const [width, height] of [
  [320, 568],
  [350, 667],
  [375, 667],
] as const) {
  for (const goals of [0, 1, 3]) {
    for (const imported of [false, true]) {
      test(`swapping Archivo in moves the games page by 0.1 at most with ${goals} goal${goals === 1 ? "" : "s"} and ${imported ? "an" : "no"} import line, at ${width} pixels`, async ({
        page,
      }) => {
        await page.setViewportSize({ width, height });
        await page.route("**/*.woff2", async (route) => {
          await new Promise((resolve) => setTimeout(resolve, FONT_DELAY_MS));
          await route.fallback();
        });

        await openGames(page, 0, { imported, goals });
        const shown = await page.evaluate(() => performance.now());
        await archivoLoaded(page);

        await expectLittleShift(page, shown);
      });
    }
  }
}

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

const IMPORT_LINE = {
  id: "00000000-0000-4000-8000-0000000000aa",
  site: "chesscom",
  status: "done",
  imported_count: 100,
  skipped_count: 6,
  error_code: null,
};

const GOALS = [
  {
    site: "chesscom",
    time_class: "rapid",
    current_rating: 850,
    goal_rating: 1000,
  },
  {
    site: "lichess",
    time_class: "blitz",
    current_rating: 900,
    goal_rating: 1100,
  },
  {
    site: "lichess",
    time_class: "correspondence",
    current_rating: 1200,
    goal_rating: 1400,
  },
];

async function openGames(
  page: Page,
  delayMs: number,
  { imported = false, goals = 1 }: { imported?: boolean; goals?: number } = {},
) {
  await page.clock.setFixedTime(NOW);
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
        data: GOALS.slice(0, goals),
      },
      "GET /syncs/latest": { data: imported ? IMPORT_LINE : null },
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

    await expectLittleShift(page);
  });

  test(`the games page moves by 0.1 at most when its answer arrives after the first paint, at ${width} pixels`, async ({
    page,
  }) => {
    await page.setViewportSize({ width, height });

    await openGames(page, SLOW_ANSWER_MS);

    await expectLittleShift(page);
  });

  for (const goals of [1, 3]) {
    test(`the games page moves by 0.1 at most with an import line and ${goals} goal${goals === 1 ? "" : "s"}, at ${width} pixels`, async ({
      page,
    }) => {
      await page.setViewportSize({ width, height });

      await openGames(page, SLOW_ANSWER_MS, { imported: true, goals });

      await expectLittleShift(page);
    });
  }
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
  { ...savedAccount, auto_sync_until: "2099-01-01T00:00:00Z" },
  {
    ...savedAccount,
    site: "lichess",
    username: "rook_roller_li",
    auto_sync_until: "2020-01-01T00:00:00Z",
  },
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
      "both accounts, one with the daily sync on and one that ended, and five goals",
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

      await expectLittleShift(page);
    });
  }
}
