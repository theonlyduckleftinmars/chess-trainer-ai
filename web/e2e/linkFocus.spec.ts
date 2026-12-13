import { expect, test } from "@playwright/test";
import { answerApi, gamesMeta } from "./fakeApi";
import { answerAuth, seed, signInAs } from "./signedIn";

const SLOW_ANSWER_MS = 400;
const ACCOUNT = {
  site: "chesscom",
  username: "rook_roller",
  last_synced_at: null,
};
const QUEUED = {
  id: "00000000-0000-4000-8000-0000000000aa",
  site: "chesscom",
  status: "queued",
  imported_count: 0,
  skipped_count: 0,
  error_code: null,
};

for (const width of [375, 1280]) {
  test(`after Link and import the focus ends on the account's status line once its card shows, at ${width} pixels`, async ({
    page,
  }) => {
    await page.setViewportSize({ width, height: 800 });
    let linked = false;
    await answerApi(
      page,
      {
        "GET /chess-accounts": () => ({ data: linked ? [ACCOUNT] : [] }),
        "PUT /chess-accounts/chesscom": () => {
          linked = true;
          return { data: ACCOUNT };
        },
        "POST /syncs": { status: 202, data: QUEUED },
        "GET /syncs/latest": () => ({ data: linked ? QUEUED : null }),
        "GET /goals": { data: [] },
        "GET /games": { data: [], meta: gamesMeta({ total: 0 }) },
      },
      { delayMs: SLOW_ANSWER_MS },
    );
    await answerAuth(page, signInAs("a"));
    await seed(page, "a");
    await page.goto("/games");
    await page.getByLabel("Username").fill(ACCOUNT.username);

    await page.getByRole("button", { name: "Link and import" }).click();

    await expect(page.getByText("No games yet.")).toBeVisible();
    await expect(page.getByText("Waiting to start.")).toBeVisible();
    await expect(page.locator(":focus")).toContainText("Waiting to start.");
  });
}
