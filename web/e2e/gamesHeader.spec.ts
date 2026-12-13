import { expect, test } from "@playwright/test";
import reviewed from "../src/test/fixtures/reviewedGame.json" with { type: "json" };
import { answerApi, gamesMeta } from "./fakeApi";
import { answerAuth, seed, signInAs } from "./signedIn";

const TITLE_TO_CONTENT_PX = 32;
const SAME_SPOT_PX = 0.5;

for (const width of [320, 375, 1280]) {
  test(`the games heading sits 32 pixels above the content, with no link between, at ${width} pixels`, async ({
    page,
  }) => {
    await page.setViewportSize({ width, height: 800 });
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
      "GET /games": { data: [reviewed], meta: gamesMeta() },
    });
    await answerAuth(page, signInAs("a"));
    await seed(page, "a");
    await page.goto("/games");

    const heading = page.getByRole("heading", { level: 1 });
    await expect(page.getByRole("button", { name: /^Sync/ })).toBeVisible();

    const next = await heading.evaluate((node) => {
      const after = node.nextElementSibling;
      return {
        gap:
          (after?.getBoundingClientRect().top ?? 0) -
          node.getBoundingClientRect().bottom,
        isLink: after?.matches("a") ?? false,
      };
    });
    expect(next.isLink).toBe(false);
    expect(Math.abs(next.gap - TITLE_TO_CONTENT_PX)).toBeLessThanOrEqual(
      SAME_SPOT_PX,
    );
  });
}
