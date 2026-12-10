import { expect, test } from "@playwright/test";
import reviewedGame from "../src/test/fixtures/reviewedGame.json" with { type: "json" };
import { answerApi } from "./fakeApi";
import { answerAuth, seed, signInAs } from "./signedIn";

const TARGET = 44;

function game(n: number, overrides: Record<string, unknown> = {}) {
  return {
    id: `00000000-0000-4000-8000-${String(n).padStart(12, "0")}`,
    site: "chesscom",
    external_id: `live-${n}`,
    played_at: `2026-12-0${n}T12:00:00Z`,
    time_class: "rapid",
    user_color: "white",
    result: "win",
    user_rating: 850,
    opponent_rating: 872,
    analysis_status: "none",
    analysis_error: null,
    counts: null,
    opening: null,
    ...overrides,
  };
}

const controls = [
  ["button", "Sync chess.com"],
  ["button", /^Review: /],
  ["button", /^Try again: /],
  ["button", "Show more"],
  ["link", /^Won as White/],
  ["link", "Change your goals"],
] as const;

for (const [where, width, height] of [
  ["a phone", 375, 800],
  ["a desktop", 1280, 900],
] as const) {
  test(`the Sync, Review, Try again and Show more buttons and the row and goal links on the game list are 44 pixels tall on ${where}`, async ({
    page,
  }) => {
    await page.setViewportSize({ width, height });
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
      "GET /goals": {
        data: [
          {
            site: "chesscom",
            time_class: "rapid",
            current_rating: 850,
            goal_rating: 1000,
          },
        ],
      },
      "GET /syncs/latest": { data: null },
      "GET /games": {
        data: [
          game(3),
          game(2, {
            analysis_status: "failed",
            analysis_error: "engine_failed",
          }),
        ],
        meta: { next_cursor: "next" },
      },
    });
    await answerAuth(page, signInAs("a"));
    await seed(page, "a");
    await page.goto("/games");

    for (const [role, name] of controls) {
      const box = await page.getByRole(role, { name }).first().boundingBox();
      if (!box) throw new Error(`no ${name} ${role}`);
      expect(box.height, `${name} ${role}`).toBeGreaterThanOrEqual(TARGET);
    }
  });
}

const unreviewedGame = { counts: null, win_chances: [], flagged: [] };

for (const [where, width, height] of [
  ["a phone", 375, 800],
  ["a desktop", 1280, 900],
] as const) {
  for (const [status, button, overrides] of [
    [
      "a none",
      "Review this game",
      { analysis_status: "none", ...unreviewedGame },
    ],
    [
      "a failed",
      "Try again",
      {
        analysis_status: "failed",
        analysis_error: "engine_failed",
        ...unreviewedGame,
      },
    ],
    [
      "an outdated",
      "Review again",
      { review_outdated: true, human_rating: null },
    ],
  ] as const) {
    test(`the ${button} button on ${status} game suits ${where}`, async ({
      page,
    }) => {
      await page.setViewportSize({ width, height });
      await answerApi(page, {
        "GET /chess-accounts": { data: [] },
        "GET /goals": { data: [] },
        [`GET /games/${reviewedGame.id}`]: {
          data: { ...reviewedGame, ...overrides },
        },
      });
      await answerAuth(page, signInAs("a"));
      await seed(page, "a");
      await page.goto(`/games/${reviewedGame.id}`);

      const box = await page
        .getByRole("button", { name: button })
        .boundingBox();
      if (!box) throw new Error(`no ${button} button`);
      expect(box.height).toBeGreaterThanOrEqual(TARGET);
    });
  }
}

for (const [where, width, height] of [
  ["a phone", 375, 800],
  ["a desktop", 1280, 900],
] as const) {
  test(`the link on a game that is not there suits ${where}`, async ({
    page,
  }) => {
    await page.setViewportSize({ width, height });
    await answerApi(page, {
      "GET /chess-accounts": { data: [] },
      "GET /goals": { data: [] },
      [`GET /games/${reviewedGame.id}`]: {
        status: 404,
        data: null,
        error: "not_found",
      },
    });
    await answerAuth(page, signInAs("a"));
    await seed(page, "a");
    await page.goto(`/games/${reviewedGame.id}`);

    const box = await page
      .getByRole("link", { name: "Go to your games" })
      .boundingBox();
    if (!box) throw new Error("no Go to your games link");
    expect(box.height).toBeGreaterThanOrEqual(TARGET);
  });
}

for (const width of [375, 1280]) {
  test(`every link, button and goal option on the landing page is at least 44 pixels tall at ${width} pixels`, async ({
    page,
  }) => {
    await page.setViewportSize({ width, height: 800 });
    await page.goto("/");
    await expect(page.getByRole("radio", { name: "1500" })).toBeChecked();

    const targets = page.locator("a, button, label");
    await expect(targets).toHaveCount(11);
    for (const target of await targets.all()) {
      const box = await target.boundingBox();
      if (!box) throw new Error("a control has no box");
      expect(
        box.height,
        (await target.innerText()) || "a control",
      ).toBeGreaterThanOrEqual(TARGET);
    }
  });
}
