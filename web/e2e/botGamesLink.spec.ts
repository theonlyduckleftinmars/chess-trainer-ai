import { expect, test, type Page } from "@playwright/test";
import { answerBotGames } from "./botGamesData";
import { gamesMeta } from "./fakeApi";
import { answerAuth, seed, signInAs } from "./signedIn";

const TARGET = 44;
const WIDTHS = [320, 375, 1280];
const SLACK_PX = 2;

async function openGames(page: Page, width: number) {
  await page.setViewportSize({ width, height: 800 });
  await answerBotGames(page, {
    extra: {
      "GET /chess-accounts": {
        data: [
          {
            site: "chesscom",
            username: "rook_roller",
            last_synced_at: "2026-12-08T10:00:00Z",
          },
        ],
      },
      "GET /syncs/latest": { data: null },
      "GET /games": { data: [], meta: gamesMeta({ total: 0 }) },
    },
  });
  await answerAuth(page, signInAs("a"));
  await seed(page, "a");
  await page.goto("/games");
  const link = page.getByRole("link", { name: "Watch bot games" });
  await expect(link).toBeVisible();
  return link;
}

test("the Watch bot games link on the games page opens the Bot games page", async ({
  page,
}) => {
  const link = await openGames(page, 375);

  await link.click();

  await expect(page).toHaveURL(/\/bot-games$/);
  await expect(page.getByRole("heading", { level: 1 })).toHaveText("Bot games");
});

for (const width of WIDTHS) {
  test(`the Watch bot games link is 44 pixels tall at ${width} pixels`, async ({
    page,
  }) => {
    const link = await openGames(page, width);

    expect((await link.boundingBox())?.height).toBeGreaterThanOrEqual(TARGET);
  });
}

test("the games page with the Watch bot games link never scrolls sideways at 320 pixels", async ({
  page,
}) => {
  const link = await openGames(page, 320);

  const box = await link.boundingBox();
  expect(box && box.x >= 0 && box.x + box.width <= 320).toBe(true);
  expect(
    await page.evaluate(
      () => document.documentElement.scrollWidth <= window.innerWidth,
    ),
  ).toBe(true);
});

for (const width of [320, 1280]) {
  test(`the Watch bot games link is no wider than its text at ${width} pixels`, async ({
    page,
  }) => {
    const link = await openGames(page, width);

    const box = await link.boundingBox();
    const text = await link.evaluate((element) => {
      const range = document.createRange();
      range.selectNodeContents(element);
      return range.getBoundingClientRect().width;
    });
    expect(text).toBeGreaterThan(0);
    expect(box?.width).toBeLessThanOrEqual(text + SLACK_PX);
  });
}
