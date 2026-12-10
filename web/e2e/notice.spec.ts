import { expect, test, type Locator } from "@playwright/test";
import { answerApi } from "./fakeApi";
import { answerAuth, seed, signInAs } from "./signedIn";

const account = {
  site: "chesscom",
  username: "rook_roller",
  last_synced_at: "2026-12-08T10:00:00Z",
};
const failedSync = {
  id: "00000000-0000-4000-8000-0000000000ab",
  site: "chesscom",
  status: "failed",
  imported_count: 0,
  skipped_count: 0,
  error_code: "unknown_username",
};

function boxesAround(alert: Locator) {
  return alert.evaluate((element) => {
    let boxes = 0;
    for (
      let at: Element | null = element;
      at && at.localName !== "main";
      at = at.parentElement
    ) {
      if (parseFloat(getComputedStyle(at).borderTopWidth) > 0) boxes += 1;
    }
    return boxes;
  });
}

for (const width of [375, 1280]) {
  test(`a failed sync on the game list is shown in one box, at ${width} pixels`, async ({
    page,
  }) => {
    await page.setViewportSize({ width, height: 800 });
    await answerApi(page, {
      "GET /chess-accounts": { data: [account] },
      "GET /goals": { data: [] },
      "GET /syncs/latest": { data: failedSync },
      "GET /games": { data: [], meta: { next_cursor: null } },
    });
    await answerAuth(page, signInAs("a"));
    await seed(page, "a");
    await page.goto("/games");

    const alert = page.getByRole("alert");
    await expect(alert).toBeVisible();
    expect(await boxesAround(alert)).toBe(1);
  });

  test(`a refused sync start on the game list is shown in one box, at ${width} pixels`, async ({
    page,
  }) => {
    await page.setViewportSize({ width, height: 800 });
    await answerApi(page, {
      "GET /chess-accounts": { data: [account] },
      "GET /goals": { data: [] },
      "GET /syncs/latest": { data: null },
      "GET /games": { data: [], meta: { next_cursor: null } },
      "POST /syncs": { status: 429, data: null, error: "rate_limited" },
    });
    await answerAuth(page, signInAs("a"));
    await seed(page, "a");
    await page.goto("/games");

    await page.getByRole("button", { name: "Sync chess.com" }).click();

    const alert = page.getByRole("alert");
    await expect(alert).toBeVisible();
    expect(await boxesAround(alert)).toBe(1);
  });
}
