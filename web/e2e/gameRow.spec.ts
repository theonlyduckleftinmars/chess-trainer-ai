import { expect, test, type Page } from "@playwright/test";
import reviewed from "../src/test/fixtures/reviewedGame.json" with { type: "json" };
import { answerApi, gamesMeta } from "./fakeApi";
import { COUNTS, countsOf, titleOf } from "./gameRow";
import { answerAuth, seed, signInAs } from "./signedIn";

const rows = (page: Page) =>
  page.getByRole("region", { name: "Games" }).getByRole("listitem");

async function openList(page: Page) {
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
    [`GET /games/${reviewed.id}`]: { data: reviewed },
  });
  await answerAuth(page, signInAs("a"));
  await seed(page, "a");
  await page.goto("/games");
}

test("a row's counts and title read the same on the list and on its review page", async ({
  page,
}) => {
  await openList(page);
  const first = rows(page).first();
  await expect(first).toContainText(COUNTS);

  const counts = await countsOf(first);
  const title = await titleOf(first);
  await first.getByRole("link").click();

  await expect(
    page.getByRole("heading", { level: 1, name: title }),
  ).toBeVisible();
  await page.getByRole("main").getByRole("link", { name: "Games" }).click();
  await expect(rows(page).first()).toContainText(counts);
});
