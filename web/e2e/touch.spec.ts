import { expect, test, type Locator } from "@playwright/test";
import reviewedGame from "../src/test/fixtures/reviewedGame.json" with { type: "json" };
import { answerApi, gamesMeta } from "./fakeApi";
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
  ["link", "Go to previous page"],
  ["link", "Go to next page"],
  ["link", /^Won as White/],
  ["link", "Change your goals"],
] as const;

for (const [where, width, height] of [
  ["a phone", 375, 800],
  ["a desktop", 1280, 900],
] as const) {
  test(`the Sync, Review and Try again buttons, the page links and the row and goal links on the game list are 44 pixels tall on ${where}`, async ({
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
        meta: gamesMeta({ page: 2, total: 60 }),
      },
    });
    await answerAuth(page, signInAs("a"));
    await seed(page, "a");
    await page.goto("/games?page=2");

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

async function expectTarget(target: Locator) {
  const box = await target.boundingBox();
  if (!box) throw new Error("the control has no size");
  expect(box.height).toBeGreaterThanOrEqual(TARGET);
}

const savedAccount = {
  site: "chesscom",
  username: "rook_roller",
  last_synced_at: "2026-12-08T10:00:00Z",
};

for (const width of [375, 1280]) {
  test(`Try again on the game list is at least 44 pixels tall, at ${width} pixels`, async ({
    page,
  }) => {
    await page.setViewportSize({ width, height: 800 });
    await answerApi(page, {
      "GET /chess-accounts": { status: 500, data: null, error: "internal" },
      "GET /goals": { data: [] },
    });
    await answerAuth(page, signInAs("a"));
    await seed(page, "a");
    await page.goto("/games");

    await expectTarget(page.getByRole("button", { name: "Try again" }));
  });

  test(`Link and import and its username field on the game list are at least 44 pixels tall, at ${width} pixels`, async ({
    page,
  }) => {
    await page.setViewportSize({ width, height: 800 });
    await answerApi(page, {
      "GET /chess-accounts": { data: [] },
      "GET /goals": { data: [] },
    });
    await answerAuth(page, signInAs("a"));
    await seed(page, "a");
    await page.goto("/games");

    await expectTarget(page.getByRole("button", { name: "Link and import" }));
    await expectTarget(page.getByLabel("Username"));
    const sites = page
      .locator("label")
      .filter({ has: page.getByRole("radio") });
    await expect(sites).toHaveCount(2);
    for (const site of await sites.all()) await expectTarget(site);
  });

  test(`a button, a text input and a row link on the sign-in page are at least 44 pixels tall, at ${width} pixels`, async ({
    page,
  }) => {
    await page.setViewportSize({ width, height: 800 });
    await page.goto("/sign-in");

    await expectTarget(page.getByRole("button", { name: "Sign in" }));
    await expectTarget(page.getByLabel("Email"));
    await expectTarget(
      page.getByRole("link", { name: "Forgot your password?" }),
    );
  });

  test(`a select, the form buttons, the daily sync box and both dialog buttons on the settings page are at least 44 pixels tall, at ${width} pixels`, async ({
    page,
  }) => {
    await page.setViewportSize({ width, height: 800 });
    await answerApi(page, {
      "GET /chess-accounts": { data: [savedAccount] },
      "GET /goals": { data: [] },
    });
    await answerAuth(page, signInAs("a"));
    await seed(page, "a");
    await page.goto("/settings");

    await expectTarget(page.getByLabel("Site"));
    await expectTarget(page.getByLabel("Time control"));
    await expectTarget(page.getByRole("button", { name: "Save goal" }));
    await expectTarget(page.getByRole("button", { name: "Unlink chess.com" }));
    await expectTarget(
      page.locator("label", { hasText: "Sync new games once a day" }),
    );
    await page.getByRole("button", { name: "Unlink chess.com" }).click();
    const dialog = page.getByRole("dialog");
    await expectTarget(dialog.getByRole("button", { name: "Cancel" }));
    await expectTarget(dialog.getByRole("button", { name: "Unlink" }));
  });
}

const COLUMN_EDGE = 24;

for (const [state, accounts, goals] of [
  ["no account and no goal", [], []],
  [
    "a linked account and a goal",
    [savedAccount],
    [
      {
        site: "chesscom",
        time_class: "rapid",
        current_rating: 850,
        goal_rating: 1000,
      },
    ],
  ],
] as const) {
  test(`every control on the settings page with ${state} fits the column, at 320 pixels`, async ({
    page,
  }) => {
    await page.setViewportSize({ width: 320, height: 640 });
    await answerApi(page, {
      "GET /chess-accounts": { data: accounts },
      "GET /goals": { data: goals },
    });
    await answerAuth(page, signInAs("a"));
    await seed(page, "a");
    await page.goto("/settings");
    await expect(page.getByRole("heading", { name: "Password" })).toBeVisible();

    const controls = await page
      .getByRole("main")
      .locator("a, button, input, select")
      .all();
    for (const control of controls) {
      const box = await control.boundingBox();
      const name = await control.evaluate((el) => el.outerHTML.slice(0, 80));
      if (!box) throw new Error(`${name} has no size`);
      expect(box.x, name).toBeGreaterThanOrEqual(COLUMN_EDGE);
      expect(box.x + box.width, name).toBeLessThanOrEqual(
        320 - COLUMN_EDGE + 0.5,
      );
    }
  });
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
  test(`every link, button, question and goal option on the landing page is at least 44 pixels tall at ${width} pixels`, async ({
    page,
  }) => {
    await page.emulateMedia({ reducedMotion: "reduce" });
    await page.setViewportSize({ width, height: 800 });
    await page.goto("/");
    await expect(page.getByRole("radio", { name: "1500" })).toBeChecked();

    const targets = page.locator("a, button, label, summary");
    await expect(targets).toHaveCount(22);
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
