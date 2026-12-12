import { expect, test, type Page } from "@playwright/test";
import { answerApi, gamesMeta } from "./fakeApi";
import { ACCOUNTS, aGame, gameId, NAJDORF } from "./gamesData";
import { expectLittleShift } from "./layoutShift";
import { answerAuth, seed, signInAs } from "./signedIn";

const SIZES = [
  [320, 568],
  [375, 667],
  [1280, 720],
] as const;
const POLL_WAIT_MS = 8000;
const REVIEW = "Press Review on a game to see its mistakes.";
const FINISHED =
  "A review just finished. Open the game to see the moves that cost you.";
const MISTAKES = { inaccuracy: 3, mistake: 1, blunder: 1 };

type Phase = "none" | "queued" | "running" | "done";

const rows = (phase: Phase) => [
  aGame(1, {
    analysis_status: phase,
    counts: phase === "done" ? MISTAKES : null,
    opening: NAJDORF,
  }),
  ...[2, 3, 4, 5, 6, 7, 8].map((n) =>
    aGame(n, {
      analysis_status: "none",
      counts: null,
      opening: n % 2 ? NAJDORF : null,
    }),
  ),
];

async function open(
  page: Page,
  width: number,
  height: number,
  phase: () => Phase,
  extra: Parameters<typeof answerApi>[1] = {},
) {
  await page.setViewportSize({ width, height });
  const reviewing = () => (["queued", "running"].includes(phase()) ? 1 : 0);
  await answerApi(page, {
    "GET /chess-accounts": ACCOUNTS,
    "GET /goals": { data: [] },
    "GET /syncs/latest": { data: null },
    "GET /games": () => ({
      data: rows(phase()),
      meta: gamesMeta({ total: 8, reviewing: reviewing() }),
    }),
    ...extra,
  });
  await answerAuth(page, signInAs("a"));
  await seed(page, "a");
}

for (const [width, height] of SIZES) {
  test(`the next step goes from Press Review to nothing to A review just finished with 0.1 of shift at most, at ${width} pixels`, async ({
    page,
  }) => {
    let phase: Phase = "none";
    await open(page, width, height, () => phase, {
      [`POST /games/${gameId(1)}/analysis`]: () => {
        phase = "queued";
        return {
          status: 202,
          data: { id: gameId(1), analysis_status: "queued" },
        };
      },
    });
    await page.goto("/games");
    const line = page.getByText(REVIEW);
    await expect(line).toBeVisible();
    const since = await page.evaluate(() => performance.now());

    await page
      .getByRole("button", { name: /^Review:/ })
      .first()
      .click();
    await expect(line).toHaveCount(0);
    await expect(page.getByText("Waiting for review")).toBeVisible();
    phase = "done";
    await expect(page.getByText(FINISHED)).toBeVisible({
      timeout: POLL_WAIT_MS,
    });

    await expectLittleShift(page, since);
  });

  test(`a review that finishes while the page is open shows A review just finished with 0.1 of shift at most, at ${width} pixels`, async ({
    page,
  }) => {
    let phase: Phase = "running";
    await open(page, width, height, () => phase);
    await page.goto("/games");
    await expect(page.getByText("Reviewing…")).toBeVisible();
    await expect(page.getByText(REVIEW)).toHaveCount(0);
    const since = await page.evaluate(() => performance.now());

    phase = "done";

    await expect(page.getByText(FINISHED)).toBeVisible({
      timeout: POLL_WAIT_MS,
    });
    await expectLittleShift(page, since);
  });
}
