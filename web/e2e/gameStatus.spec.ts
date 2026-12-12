import { expect, test, type Locator, type Page } from "@playwright/test";
import { answerApi, gamesMeta } from "./fakeApi";
import { ACCOUNTS, aGame, gameId, NAJDORF } from "./gamesData";
import { expectLittleShift } from "./layoutShift";
import { answerAuth, seed, signInAs } from "./signedIn";

const SIZES = [
  [320, 568],
  [375, 667],
  [1280, 720],
] as const;
const SAME_PX = 0.5;
const TEXT_LINE_PX = 24;
const POLL_WAIT_MS = 8000;
const STATUSES = [
  ["Not reviewed", { analysis_status: "none", counts: null }],
  ["Waiting for review", { analysis_status: "queued", counts: null }],
  ["Reviewing…", { analysis_status: "running", counts: null }],
  [
    "Review failed.",
    {
      analysis_status: "failed",
      analysis_error: "engine_failed",
      counts: null,
    },
  ],
] as const;
const REASON = "The review engine stopped partway. Try again.";
const FAILED = aGame(1, {
  analysis_status: "failed",
  analysis_error: "engine_failed",
  counts: null,
  opening: NAJDORF,
});
const TRY_AGAIN = /^Try again:/;

async function openGames(
  page: Page,
  width: number,
  height: number,
  answers: Parameters<typeof answerApi>[1],
) {
  await page.setViewportSize({ width, height });
  await answerApi(page, {
    "GET /chess-accounts": ACCOUNTS,
    "GET /goals": { data: [] },
    "GET /syncs/latest": { data: null },
    ...answers,
  });
  await answerAuth(page, signInAs("a"));
  await seed(page, "a");
  await page.goto("/games");
}

const rowWith = (page: Page, text: string) =>
  page.getByRole("listitem").filter({ hasText: text });

const rowOf = (region: Locator, index: number) =>
  region.getByRole("listitem").nth(index);

const box = async (locator: Locator) => {
  const found = await locator.boundingBox();
  if (!found) throw new Error("not on screen");
  return found;
};

async function expectStacked(parts: Locator[]) {
  const boxes = await Promise.all(parts.map(box));
  boxes.slice(1).forEach((below, index) => {
    const above = boxes[index];
    expect(below.y).toBeGreaterThanOrEqual(above.y + above.height - SAME_PX);
  });
}

for (const [width, height] of SIZES) {
  test(`the four statuses fill one slot of the same height on one line, and rows that differ only in status have the same height, at ${width} pixels`, async ({
    page,
  }) => {
    await openGames(page, width, height, {
      "GET /games": {
        data: STATUSES.map(([, overrides], index) =>
          aGame(index + 1, { ...overrides, opening: NAJDORF }),
        ),
        meta: gamesMeta({ total: STATUSES.length, reviewing: 2 }),
      },
    });
    const region = page.getByRole("region", { name: "Games" });

    const slots = STATUSES.map(([words]) =>
      region.getByText(words, { exact: true }),
    );
    const slotHeights = await Promise.all(
      slots.map(async (slot) => Math.round((await box(slot)).height)),
    );
    const lines = await Promise.all(
      slots.map((slot) =>
        slot.evaluate((node) => {
          const range = document.createRange();
          range.selectNodeContents(node);
          return range.getBoundingClientRect().height;
        }),
      ),
    );
    const plainRows = await Promise.all(
      [0, 1, 2].map(async (index) => (await box(rowOf(region, index))).height),
    );

    expect(new Set(slotHeights).size).toBe(1);
    lines.forEach((line) => expect(line).toBeLessThanOrEqual(TEXT_LINE_PX));
    expect(Math.max(...plainRows) - Math.min(...plainRows)).toBeLessThan(
      SAME_PX,
    );
  });

  test(`a failed row stacks its reason and a refused Try again without overlap, at ${width} pixels`, async ({
    page,
  }) => {
    await openGames(page, width, height, {
      "GET /games": { data: [FAILED], meta: gamesMeta() },
      [`POST /games/${gameId(1)}/analysis`]: {
        status: 500,
        data: null,
        error: "internal_error",
      },
    });
    const row = rowWith(page, "Review failed.");
    const slot = row.getByText("Review failed.", { exact: true });
    const reason = row.getByText(REASON);
    await expect(reason).toBeVisible();

    await row.getByRole("button", { name: TRY_AGAIN }).click();

    const alert = row.getByRole("alert");
    await expect(alert).toBeVisible();
    await expectStacked([slot, reason, alert]);
    expect(
      (await box(alert)).y + (await box(alert)).height,
    ).toBeLessThanOrEqual(
      (await box(row)).y + (await box(row)).height + SAME_PX,
    );
    expect(
      await page.evaluate(
        () => document.documentElement.scrollWidth <= window.innerWidth,
      ),
    ).toBe(true);
  });

  test(`a failed row stacks its reason and the review limit line without overlap, at ${width} pixels`, async ({
    page,
  }) => {
    await openGames(page, width, height, {
      "GET /games": { data: [FAILED], meta: gamesMeta() },
      [`POST /games/${gameId(1)}/analysis`]: {
        status: 429,
        data: null,
        error: "daily_review_limit_reached",
      },
    });
    const row = rowWith(page, "Review failed.");
    const reason = row.getByText(REASON);
    await row.getByRole("button", { name: TRY_AGAIN }).click();

    const limit = row.getByText(/review limit/);
    await expect(limit).toBeVisible();
    await expectStacked([
      row.getByText("Review failed.", { exact: true }),
      reason,
      limit,
    ]);
  });

  test(`a polled row going from Waiting to Reviewing to Failed moves the page by 0.1 at most, at ${width} pixels`, async ({
    page,
  }) => {
    let phase: "queued" | "running" | "failed" = "queued";
    const others = [2, 3, 4, 5, 6, 7, 8].map((n) =>
      aGame(n, n % 2 ? { opening: NAJDORF } : {}),
    );
    await openGames(page, width, height, {
      "GET /games": () => ({
        data: [
          aGame(1, {
            analysis_status: phase,
            analysis_error: phase === "failed" ? "engine_failed" : null,
            counts: null,
            opening: NAJDORF,
          }),
          ...others,
        ],
        meta: gamesMeta({
          total: 8,
          reviewing: phase === "failed" ? 0 : 1,
        }),
      }),
    });
    await expect(page.getByText("Waiting for review")).toBeVisible();
    const since = await page.evaluate(() => performance.now());

    phase = "running";
    await expect(page.getByText("Reviewing…")).toBeVisible({
      timeout: POLL_WAIT_MS,
    });
    phase = "failed";
    await expect(page.getByText(REASON)).toBeVisible({ timeout: POLL_WAIT_MS });
    await expect(
      page.getByText("Review failed.", { exact: true }),
    ).toBeVisible();

    await expectLittleShift(page, since);
  });
}
