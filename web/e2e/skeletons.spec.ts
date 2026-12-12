import { expect, test, type Locator, type Page } from "@playwright/test";
import reviewed from "../src/test/fixtures/reviewedGame.json" with { type: "json" };
import { answerApi, API_ORIGIN, gamesMeta } from "./fakeApi";
import { expectLittleShift } from "./layoutShift";
import { answerRepertoire } from "./repertoireData";
import { answerAuth, seed, signInAs } from "./signedIn";
import { answerWeaknesses } from "./weaknessesData";

const SIZES = [
  [320, 568],
  [375, 667],
  [1280, 720],
] as const;
const STAND_IN = '[role="status"] + [aria-hidden="true"]';

const gameId = (n: number) =>
  `00000000-0000-4000-8000-${String(n).padStart(12, "0")}`;
const aGame = (n: number, overrides: Record<string, unknown> = {}) => ({
  ...reviewed,
  id: gameId(n),
  external_id: `live-${n}`,
  ...overrides,
});
const NAJDORF = { eco: "B90", name: "Sicilian Defense: Najdorf Variation" };
const MIXED_GAMES = [
  aGame(1, { analysis_status: "none", counts: null }),
  aGame(2, { analysis_status: "none", counts: null, opening: NAJDORF }),
  aGame(3, { analysis_status: "queued", counts: null }),
  aGame(4, { analysis_status: "running", counts: null, opening: NAJDORF }),
  aGame(5, {
    analysis_status: "failed",
    analysis_error: "engine_failed",
    counts: null,
  }),
  aGame(6, { opening: NAJDORF }),
];

async function hold(page: Page, path: string) {
  let release = () => {};
  const gate = new Promise<void>((resolve) => (release = resolve));
  await page.route(
    (url) => url.origin === API_ORIGIN && url.pathname === path,
    async (route) => {
      await gate;
      await route.fallback();
    },
  );
  return release;
}

async function signIn(page: Page) {
  await answerAuth(page, signInAs("a"));
  await seed(page, "a");
}

const heights = (blocks: Locator) =>
  blocks.evaluateAll((nodes) =>
    nodes.map((node) => node.getBoundingClientRect().height),
  );

async function expectStaticAndSquare(standIn: Locator) {
  const { rounded, moving } = await standIn.evaluate((node) => ({
    rounded: [node, ...node.querySelectorAll("*")].filter(
      (element) => getComputedStyle(element).borderRadius !== "0px",
    ).length,
    moving: node.getAnimations({ subtree: true }).length,
  }));
  expect(rounded).toBe(0);
  expect(moving).toBe(0);
}

async function openGames(page: Page, games: unknown[]) {
  await answerApi(page, {
    "GET /chess-accounts": {
      data: [
        {
          site: "chesscom",
          username: "rook_roller",
          last_synced_at: "2026-12-08T10:00:00Z",
        },
      ],
    },
    "GET /goals": { data: [] },
    "GET /syncs/latest": { data: null },
    "GET /games": { data: games, meta: gamesMeta({ total: games.length }) },
  });
  await signIn(page);
  const release = await hold(page, "/games");
  await page.goto("/games");
  return release;
}

for (const [width, height] of SIZES) {
  test(`the games stand-in rows are static, square and no taller than a real row, at ${width} pixels`, async ({
    page,
  }) => {
    await page.setViewportSize({ width, height });
    const release = await openGames(page, MIXED_GAMES);

    await expect(page.getByText("Loading your games...")).toHaveAttribute(
      "role",
      "status",
    );
    const standIn = page.locator(STAND_IN);
    await expect(standIn).toBeVisible();
    const sketched = await heights(standIn.locator("> li"));
    expect(sketched).toHaveLength(3);
    await expectStaticAndSquare(standIn);

    release();
    const rows = page
      .getByRole("region", { name: "Games" })
      .locator("> ul > li");
    await expect(rows).toHaveCount(MIXED_GAMES.length);
    await expect(standIn).toHaveCount(0);
    const shortest = Math.min(...(await heights(rows)));
    for (const sketch of sketched) expect(sketch).toBeLessThanOrEqual(shortest);
  });

  test(`the weak spots stand-in tables are static, square and no taller than the real ones, at ${width} pixels`, async ({
    page,
  }) => {
    await page.setViewportSize({ width, height });
    await answerWeaknesses(page);
    await signIn(page);
    const release = await hold(page, "/weaknesses");
    await page.goto("/weaknesses");

    await expect(page.getByRole("status")).toHaveText(
      "Loading your weak spots...",
    );
    const standIn = page.locator(STAND_IN);
    await expect(standIn).toBeVisible();
    const sketched = await heights(standIn.locator("> *"));
    expect(sketched).toHaveLength(2);
    await expectStaticAndSquare(standIn);

    release();
    const tables = page.locator("section", { has: page.getByRole("table") });
    await expect(tables).toHaveCount(2);
    await expect(standIn).toHaveCount(0);
    const real = await heights(tables);
    sketched.forEach((sketch, index) =>
      expect(sketch).toBeLessThanOrEqual(real[index]),
    );
  });

  test(`the weak spots page moves by 0.1 at most when its answer replaces the stand-in tables, at ${width} pixels`, async ({
    page,
  }) => {
    await page.setViewportSize({ width, height });
    await answerWeaknesses(page);
    await signIn(page);
    const release = await hold(page, "/weaknesses");
    await page.goto("/weaknesses");
    await expect(page.locator(STAND_IN)).toBeVisible();

    release();

    await expect(page.getByRole("table", { name: "By type" })).toBeVisible();
    await expect(page.locator(STAND_IN)).toHaveCount(0);
    await expectLittleShift(page);
  });

  test(`the repertoire stand-in table is static, square and no taller than the real one, at ${width} pixels`, async ({
    page,
  }) => {
    await page.setViewportSize({ width, height });
    await answerRepertoire(page);
    await signIn(page);
    const release = await hold(page, "/repertoire");
    await page.goto("/repertoire");

    await expect(page.getByRole("status")).toHaveText(
      "Loading your repertoire...",
    );
    const standIn = page.locator(STAND_IN);
    await expect(standIn).toBeVisible();
    const sketched = await heights(standIn.locator("> *"));
    expect(sketched).toHaveLength(1);
    await expectStaticAndSquare(standIn);

    release();
    const table = page.locator("section", { has: page.getByRole("table") });
    await expect(table).toHaveCount(1);
    await expect(standIn).toHaveCount(0);
    expect(sketched[0]).toBeLessThanOrEqual((await heights(table))[0]);
  });

  test(`the repertoire page moves by 0.1 at most when its answer replaces the stand-in table, at ${width} pixels`, async ({
    page,
  }) => {
    await page.setViewportSize({ width, height });
    await answerRepertoire(page);
    await signIn(page);
    const release = await hold(page, "/repertoire");
    await page.goto("/repertoire");
    await expect(page.locator(STAND_IN)).toBeVisible();

    release();

    await expect(page.getByRole("table", { name: "As White" })).toBeVisible();
    await expect(page.locator(STAND_IN)).toHaveCount(0);
    await expectLittleShift(page);
  });
}
