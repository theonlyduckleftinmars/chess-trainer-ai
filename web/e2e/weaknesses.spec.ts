import { expect, test, type Page } from "@playwright/test";
import { answerApi, API_ORIGIN } from "./fakeApi";
import { expectLittleShift } from "./layoutShift";
import { expectNoViolations, watchForViolations } from "./policy";
import { expectReadable } from "./readable";
import { shellFits, shownControls, targetsOf } from "./shell";
import { answerAuth, seed, signInAs } from "./signedIn";
import {
  answerWeaknesses,
  noGoal,
  noReviewedGames,
  nothingFlagged,
  weaknesses,
  widest,
} from "./weaknessesData";

const TARGET = 44;
const SLOW_ANSWER_MS = 300;
const FONT_DELAY_MS = 600;
const WIDTHS = [320, 360, 375, 414, 639, 640, 768, 1024, 1280, 1920];

async function openWeaknesses(page: Page, data: unknown = weaknesses) {
  const asked: string[] = [];
  page.on("request", (request) => {
    if (request.url().startsWith(`${API_ORIGIN}/weaknesses`)) {
      asked.push(request.url().slice(API_ORIGIN.length));
    }
  });
  await answerWeaknesses(page, data);
  await answerAuth(page, signInAs("a"));
  await seed(page, "a");
  await page.goto("/weaknesses");
  await expect(page.getByRole("heading", { level: 1 })).toHaveText(
    "Your weak spots",
  );
  return asked;
}

test("the weak spots page loads, filters and links its examples under the content security policy", async ({
  page,
}) => {
  const violations = await watchForViolations(page);
  const response = await page.goto("/weaknesses");
  expect(response?.headers()["content-security-policy"]).toContain(
    "default-src 'self'",
  );
  const asked = await openWeaknesses(page);

  await expect(page.getByRole("table", { name: "By phase" })).toBeVisible();
  await expect(page.getByRole("table", { name: "By type" })).toBeVisible();
  await expect(
    page.getByText("Based on your 37 newest reviewed games."),
  ).toBeVisible();
  await expectReadable(page.locator("body"));

  await page.getByLabel("Site").selectOption("lichess");
  await expect(
    page.getByText(/None of your reviewed games match/),
  ).toBeVisible();
  expect(new URL(page.url()).searchParams.get("site")).toBe("lichess");
  expect(asked).toContain("/weaknesses?site=lichess");
  await page.getByLabel("Site").selectOption("");
  await expect(page.getByRole("table", { name: "By type" })).toBeVisible();
  await page.getByRole("link", { name: "Move 7" }).first().click();

  await expect(page).toHaveURL(
    /\/games\/00000000-0000-4000-8000-000000000002$/,
  );
  await expectNoViolations(page, violations);
});

for (const [state, data, text] of [
  ["populated", weaknesses, "Left a piece to be taken"],
  ["widest", widest, "Left a piece to be taken"],
  ["no goal", noGoal, "No goal set."],
  ["nothing flagged", nothingFlagged, "No moves were flagged"],
  ["no reviewed games", noReviewedGames, "You have no reviewed games yet"],
] as const) {
  for (const width of [320, 375, 1280]) {
    test(`the ${state} page is readable and every link, button and select is 44 pixels tall, top bar included, at ${width} pixels`, async ({
      page,
    }) => {
      await page.setViewportSize({ width, height: 900 });
      await openWeaknesses(page, data);

      await expect(page.getByText(text).first()).toBeVisible();
      await expectReadable(page.locator("body"));
      const targets = targetsOf(page, "a, button, select");
      for (const target of await targets.all()) {
        expect((await target.boundingBox())?.height).toBeGreaterThanOrEqual(
          TARGET,
        );
      }
    });
  }
}

for (const [state, answer, text, retry] of [
  [
    "429",
    { status: 429, data: null, error: "rate_limited" },
    "Try again in a minute.",
    false,
  ],
  [
    "503",
    { status: 503, data: null, error: "service_unavailable" },
    "The service is unavailable.",
    true,
  ],
  [
    "500",
    { status: 500, data: null, error: "internal_error" },
    "Something went wrong on our side.",
    true,
  ],
  [
    "401",
    { status: 401, data: null, error: "unauthorized" },
    "You are signed out",
    false,
  ],
] as const) {
  for (const width of [375, 1280]) {
    test(`a ${state} shows its state, asks once, and is readable with 44 pixel targets at ${width} pixels`, async ({
      page,
    }) => {
      await page.setViewportSize({ width, height: 900 });
      let asked = 0;
      await answerApi(page, {
        "GET /weaknesses": () => {
          asked += 1;
          return answer;
        },
        "GET /chess-accounts": { data: [] },
        "GET /goals": { data: [] },
      });
      await answerAuth(page, signInAs("a"));
      await seed(page, "a");
      await page.goto("/weaknesses");

      await expect(page.getByText(text).first()).toBeVisible();
      if (state !== "401") {
        await expect(page.getByRole("alert")).toContainText(
          "Request ID: req-e2e",
        );
        await expect(
          page.getByRole("button", { name: "Try again" }),
        ).toHaveCount(retry ? 1 : 0);
      }
      await page.waitForTimeout(1500);
      await page.evaluate(() => {
        document.dispatchEvent(
          new Event("visibilitychange", { bubbles: true }),
        );
      });
      await page.waitForTimeout(500);

      expect(asked).toBeLessThanOrEqual(2);
      if (state !== "401") expect(asked).toBe(1);
      await expect(page.getByRole("table")).toHaveCount(0);
      await expectReadable(page.locator("body"));
      const targets = targetsOf(page, "a, button, select");
      for (const target of await targets.all()) {
        expect((await target.boundingBox())?.height).toBeGreaterThanOrEqual(
          TARGET,
        );
      }
    });
  }
}

for (const width of WIDTHS) {
  for (const [state, data] of [
    ["typical", weaknesses],
    ["widest", widest],
  ] as const) {
    test(`the ${state} page and its top bar never scroll sideways at ${width} pixels, and neither do the tables`, async ({
      page,
    }) => {
      await page.setViewportSize({ width, height: 900 });
      await openWeaknesses(page, data);
      await expect(page.getByRole("table", { name: "By type" })).toBeVisible();

      const fits = await page.evaluate(() => ({
        page: document.documentElement.scrollWidth <= window.innerWidth,
        tables: [
          ...document.querySelectorAll('[data-slot="table-container"]'),
        ].map((table) => table.scrollWidth <= table.clientWidth),
      }));
      expect(fits.page).toBe(true);
      expect(fits.tables).toEqual([true, true]);
      expect(await shellFits(page)).toEqual(
        Array(shownControls(width)).fill(true),
      );
    });
  }
}

for (const [width, height] of [
  [320, 568],
  [375, 667],
  [1280, 720],
] as const) {
  test(`the weak spots page moves by 0.1 at most when its answer and its font arrive after the first paint, at ${width} pixels`, async ({
    page,
  }) => {
    await page.setViewportSize({ width, height });
    await page.route("**/*.woff2", async (route) => {
      await new Promise((resolve) => setTimeout(resolve, FONT_DELAY_MS));
      await route.fallback();
    });
    await answerWeaknesses(page, weaknesses, { delayMs: SLOW_ANSWER_MS });
    await answerAuth(page, signInAs("a"));
    await seed(page, "a");
    await page.goto("/weaknesses");
    await expect(page.getByRole("table", { name: "By type" })).toBeVisible();
    await page.waitForFunction(() =>
      [...document.fonts].some(
        (face) => /^"?Archivo"?$/.test(face.family) && face.status === "loaded",
      ),
    );

    await expectLittleShift(page);
  });
}

test("a row washes under the pointer and stays readable", async ({ page }) => {
  await openWeaknesses(page);

  const row = page.getByRole("row", { name: /^Middlegame/ });
  const background = () =>
    row.evaluate((node) => getComputedStyle(node).backgroundColor);
  const before = await background();
  await row.hover();
  await expectReadable(page.locator("main"));

  expect(await background()).not.toBe(before);
});

test("each table's scroll box is a named region that the keyboard reaches before its links", async ({
  page,
}) => {
  await openWeaknesses(page);

  await page.getByRole("link", { name: "Change your goals" }).focus();
  await page.keyboard.press("Tab");
  await expect(page.getByRole("region", { name: "By phase" })).toBeFocused();
  for (const row of ["Opening", "Middlegame"]) {
    await page.keyboard.press("Tab");
    await expect(
      page.getByRole("link", { name: `Practice these: ${row}` }),
    ).toBeFocused();
  }
  await page.keyboard.press("Tab");
  await expect(page.getByRole("region", { name: "By type" })).toBeFocused();
  await page.keyboard.press("Tab");
  await expect(
    page.getByRole("link", { name: "Move 14" }).first(),
  ).toBeFocused();
});

for (const [name, row, query] of [
  ["a phase row", "Middlegame", "phase=middlegame"],
  ["a type row", "Missed a checkmate", "type=missed_mate"],
] as const) {
  test(`the practice link of ${name} opens the puzzles filtered to that row alone`, async ({
    page,
  }) => {
    await openWeaknesses(page);

    await page.getByRole("link", { name: `Practice these: ${row}` }).click();

    await expect(page).toHaveURL(new RegExp(`/puzzles\\?${query}$`));
    await expect(
      page.getByRole("heading", { level: 1, name: "Practice puzzles" }),
    ).toBeVisible();
  });
}
