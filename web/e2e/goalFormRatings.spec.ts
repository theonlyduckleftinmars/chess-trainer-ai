import { expect, test, type Page } from "@playwright/test";
import { answerApi } from "./fakeApi";
import { expectLittleShift } from "./layoutShift";
import { expectNoViolations, watchForViolations } from "./policy";
import { expectFocusRing } from "./ringProbe";
import { answerAuth, seed, signInAs } from "./signedIn";

const NOW = new Date("2026-12-11T20:00:30Z");
const FIVE_MINUTES_AGO = "2026-12-11T19:55:00Z";
const TARGET = 44;
const SAME_SPOT_PX = 0.5;
const WIDTHS = [320, 1280];

const lichessRapid = (syncedAt: string | null) => ({
  site: "lichess",
  time_class: "rapid",
  current_rating: 1512,
  goal_rating: 1700,
  rating_synced_at: syncedAt,
});
const chesscomRapid = (syncedAt: string | null) => ({
  site: "chesscom",
  time_class: "rapid",
  current_rating: 850,
  goal_rating: 1000,
  rating_synced_at: syncedAt,
});

async function openSettings(
  page: Page,
  width: number,
  goals: unknown[] | (() => unknown[]),
  more: Parameters<typeof answerApi>[1] = {},
) {
  const violations = await watchForViolations(page);
  await page.clock.setFixedTime(NOW);
  await page.setViewportSize({ width, height: 900 });
  await answerApi(page, {
    "GET /chess-accounts": { data: [] },
    "GET /goals": () => ({
      data: typeof goals === "function" ? goals() : goals,
    }),
    ...more,
  });
  await answerAuth(page, signInAs("a"));
  await seed(page, "a");
  await page.goto("/settings");
  await expect(page.getByRole("heading", { name: "Goals" })).toBeVisible();
  return violations;
}

async function heightOf(target: ReturnType<Page["locator"]>) {
  const box = await target.boundingBox();
  if (!box) throw new Error("nothing to measure");
  return box.height;
}

const noSideScroll = (page: Page) =>
  page.evaluate(
    () => document.documentElement.scrollWidth <= window.innerWidth,
  );

for (const width of WIDTHS) {
  test(`a synced rating shows as text with no field to edit, at ${width} pixels`, async ({
    page,
  }) => {
    const violations = await openSettings(page, width, [
      lichessRapid(FIVE_MINUTES_AGO),
    ]);

    await page
      .getByRole("button", { name: "Change Lichess Rapid goal" })
      .click();

    const note = page.getByText("Synced from Lichess 5 min ago");
    const text = note.locator("..");
    await expect(note).toBeVisible();
    await expect(text.getByText("1512", { exact: true })).toBeVisible();
    await expect(page.getByLabel("Rating now")).toHaveCount(0);
    expect(await heightOf(text)).toBeGreaterThanOrEqual(TARGET);
    expect(
      await heightOf(page.getByLabel("Goal rating")),
    ).toBeGreaterThanOrEqual(TARGET);
    expect(
      await heightOf(page.getByRole("button", { name: "Save goal" })),
    ).toBeGreaterThanOrEqual(TARGET);
    expect(await noSideScroll(page)).toBe(true);
    await expectFocusRing(page, page.getByLabel("Goal rating"));
    await expectFocusRing(
      page,
      page.getByRole("button", { name: "Save goal" }),
    );
    await expectNoViolations(page, violations);
  });

  test(`a goal that was never synced keeps its field, unlike a synced one, at ${width} pixels`, async ({
    page,
  }) => {
    const violations = await openSettings(page, width, [
      lichessRapid(null),
      chesscomRapid(FIVE_MINUTES_AGO),
    ]);

    await page
      .getByRole("button", { name: "Change Lichess Rapid goal" })
      .click();

    const field = page.getByLabel("Rating now");
    await expect(field).toHaveValue("1512");
    await expect(page.getByText(/^Synced from/)).toHaveCount(0);
    expect(await heightOf(field)).toBeGreaterThanOrEqual(TARGET);
    expect(await noSideScroll(page)).toBe(true);
    await expectFocusRing(page, field);

    await page
      .getByRole("button", { name: "Change chess.com Rapid goal" })
      .click();

    await expect(
      page.getByText("Synced from chess.com 5 min ago"),
    ).toBeVisible();
    await expect(page.getByLabel("Rating now")).toHaveCount(0);
    await expectNoViolations(page, violations);
  });

  test(`the goal form does not shift when a synced rating replaces its field on load, at ${width} pixels`, async ({
    page,
  }) => {
    await openSettings(page, width, [chesscomRapid(FIVE_MINUTES_AGO)]);

    await expect(
      page.getByText("Synced from chess.com 5 min ago"),
    ).toBeVisible();
    await expectLittleShift(page);
  });
}

test("the goal form is as tall with a synced rating as with a field, at 1280 pixels", async ({
  page,
}) => {
  await openSettings(page, 1280, [lichessRapid(FIVE_MINUTES_AGO)]);
  await page.getByLabel("Site").selectOption("lichess");
  await page.getByLabel("Time control").selectOption("blitz");
  const form = page.getByRole("region", { name: "Goals" }).locator("form");
  await expect(page.getByLabel("Rating now")).toBeVisible();
  const withField = await heightOf(form);

  await page.getByLabel("Time control").selectOption("rapid");

  await expect(page.getByText("Synced from Lichess 5 min ago")).toBeVisible();
  expect(Math.abs((await heightOf(form)) - withField)).toBeLessThanOrEqual(
    SAME_SPOT_PX,
  );
});

for (const width of WIDTHS) {
  test(`a new goal shows the rating the server stored, not the one typed, at ${width} pixels`, async ({
    page,
  }) => {
    let stored: unknown[] = [];
    const violations = await openSettings(page, width, () => stored, {
      "PUT /goals/lichess/bullet": () => {
        const saved = {
          ...lichessRapid(FIVE_MINUTES_AGO),
          time_class: "bullet",
        };
        stored = [saved];
        return { data: saved };
      },
    });
    await page.getByLabel("Site").selectOption("lichess");
    await page.getByLabel("Time control").selectOption("bullet");
    await page.getByLabel("Rating now").fill("1200");
    await page.getByLabel("Goal rating").fill("1700");

    await page.getByRole("button", { name: "Save goal" }).click();

    await expect(
      page.getByRole("status").filter({ hasText: "Saved" }),
    ).toHaveText(
      "Saved the Lichess Bullet goal: 1512 to 1700. Your Lichess rating is synced, so we used 1512 instead of 1200.",
    );
    await expect(page.getByText("Lichess Bullet: 1512 to 1700")).toBeVisible();
    expect(await noSideScroll(page)).toBe(true);
    await expectNoViolations(page, violations);
  });
}

test("a synced rating at or above the goal shows and saves with no complaint", async ({
  page,
}) => {
  const violations = await openSettings(page, 1280, [
    { ...lichessRapid(FIVE_MINUTES_AGO), current_rating: 1800 },
  ]);

  await page.getByRole("button", { name: "Change Lichess Rapid goal" }).click();

  await expect(page.getByText("Synced from Lichess 5 min ago")).toBeVisible();
  await expect(page.getByText("1800", { exact: true })).toBeVisible();
  await expect(page.getByLabel("Goal rating")).toHaveValue("1700");
  await expect(page.getByRole("alert")).toHaveCount(0);
  await expectNoViolations(page, violations);
});
