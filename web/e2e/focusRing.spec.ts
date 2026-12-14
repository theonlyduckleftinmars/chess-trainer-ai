import { expect, test, type Locator, type Page } from "@playwright/test";
import game from "../src/test/fixtures/reviewedGame.json" with { type: "json" };
import { answerApi, gamesMeta } from "./fakeApi";
import { answerBotGames, detailWidest, typical } from "./botGamesData";
import { answerRepertoire } from "./repertoireData";
import { BAR, shownControls } from "./shell";
import { ALL_EDGES, expectFocusRing } from "./ringProbe";
import { answerAuth, seed, signInAs } from "./signedIn";
import { answerWeaknesses } from "./weaknessesData";

test("a keyboard-focused default button shows a ring apart from its fill", async ({
  page,
}) => {
  await page.goto("/sign-in");

  await expectFocusRing(page, page.getByRole("button", { name: "Sign in" }));
});

test("a keyboard-focused destructive button shows a ring apart from its fill", async ({
  page,
}) => {
  await answerApi(page, {
    "GET /chess-accounts": { data: [] },
    "GET /goals": { data: [] },
  });
  await answerAuth(page, signInAs("a"));
  await seed(page, "a");
  await page.goto("/settings");

  await expectFocusRing(
    page,
    page.getByRole("button", { name: "Delete my account" }),
  );
});

const REVIEW_WIDTHS = [375, 1280];

async function openReview(page: Page, width: number, data: unknown = game) {
  await page.setViewportSize({ width, height: 900 });
  await answerApi(page, { [`GET /games/${game.id}`]: { data } });
  await answerAuth(page, signInAs("a"));
  await seed(page, "a");
  await page.goto(`/games/${game.id}`);
  await expect(page.locator("svg.recharts-surface")).toBeVisible();
}

const moves = (page: Page) =>
  page.getByRole("region", { name: "Moves", exact: true });

for (const width of REVIEW_WIDTHS) {
  test(`the keyboard-focused current move shows a ring apart from its fill, on all four sides, at ${width} pixels`, async ({
    page,
  }) => {
    await openReview(page, width);

    await expectFocusRing(
      page,
      page.locator("button[aria-current='true']"),
      ALL_EDGES,
    );
  });

  test(`a keyboard-focused move shows a ring on all four sides wherever it sits in the list, at ${width} pixels`, async ({
    page,
  }) => {
    await openReview(page, width);

    for (const name of ["e4", "e5", /^Nd5/, "Nge7", "Qexg6#"]) {
      await expectFocusRing(
        page,
        moves(page).getByRole("button", { name, exact: true }),
        ALL_EDGES,
        undefined,
        { dismissTooltip: true },
      );
    }
  });

  test(`every keyboard-focused control under the board shows a ring on all four sides, at ${width} pixels`, async ({
    page,
  }) => {
    await openReview(page, width);

    for (const name of [
      "Go to the start",
      "Previous move",
      "Next move",
      "Go to the end",
      "Flip",
    ]) {
      await expectFocusRing(
        page,
        page.getByRole("button", { name }),
        ALL_EDGES,
      );
    }
  });

  test(`the flagged-move rows, the back link and the link to the original game show a ring on all four sides, at ${width} pixels`, async ({
    page,
  }) => {
    await openReview(page, width);

    for (const target of [
      page.getByRole("heading", { level: 3 }).getByRole("button").first(),
      page.getByRole("heading", { level: 3 }).getByRole("button").nth(1),
      page.locator("main").getByRole("link", { name: "Games" }),
      page.getByRole("link", { name: /^View on chess\.com/ }),
    ]) {
      await expectFocusRing(page, target, ALL_EDGES);
    }
  });

  test(`Explain shows a ring on all four sides, at ${width} pixels`, async ({
    page,
  }) => {
    await openReview(page, width, { ...game, llm_available: true });

    await expectFocusRing(
      page,
      page.getByRole("button", { name: "Explain in plain words" }),
      ALL_EDGES,
    );
  });

  test(`Review again shows a ring on all four sides, at ${width} pixels`, async ({
    page,
  }) => {
    await openReview(page, width, { ...game, review_outdated: true });

    await expectFocusRing(
      page,
      page.getByRole("button", { name: "Review again" }),
      ALL_EDGES,
    );
  });
}

const PAGE_WIDTHS = [375, 1280];

const mainControls = (page: Page) =>
  page.getByRole("main").locator("a, button:enabled, input, select");

const dialogControls = (page: Page) =>
  page.getByRole("dialog").locator("button:enabled, input");

async function expectEveryRing(page: Page, controls: Locator, count: number) {
  await expect(controls).toHaveCount(count);
  for (const control of await controls.all()) {
    await page.evaluate(() =>
      Promise.all([
        document.fonts.load("16px Onest"),
        document.fonts.load('16px "JetBrains Mono"'),
      ]),
    );
    await page.evaluate(() => (document.activeElement as HTMLElement).blur());
    await control.evaluate((el) => el.scrollIntoView({ block: "center" }));
    await expectFocusRing(page, control, ALL_EDGES);
  }
}

const savedAccount = {
  site: "chesscom",
  username: "rook_roller",
  last_synced_at: "2026-12-08T10:00:00Z",
};
const savedGoal = {
  site: "chesscom",
  time_class: "rapid",
  current_rating: 850,
  goal_rating: 1000,
};
const unknownUsernameSync = {
  id: "00000000-0000-4000-8000-0000000000ab",
  site: "chesscom",
  status: "failed",
  imported_count: 0,
  skipped_count: 0,
  error_code: "unknown_username",
};

async function signInWith(
  page: Page,
  answers: Parameters<typeof answerApi>[1],
) {
  await answerApi(page, answers);
  await answerAuth(page, signInAs("a"));
  await seed(page, "a");
}

for (const width of PAGE_WIDTHS) {
  for (const [name, path, count] of [
    ["sign-in", "/sign-in", 5],
    ["sign-up", "/sign-up", 4],
    ["forgot-password", "/forgot-password", 3],
    ["not-found", "/nowhere", 1],
    ["email confirmation", "/auth/callback#type=signup&token_hash=x", 1],
    ["password reset link", "/auth/callback#type=recovery&token_hash=x", 1],
    ["used link", "/auth/callback", 1],
  ] as const) {
    test(`every keyboard-focused control on the ${name} page shows a ring on all four sides, at ${width} pixels`, async ({
      page,
    }) => {
      await page.setViewportSize({ width, height: 800 });
      await page.goto(path);

      await expectEveryRing(page, mainControls(page), count);
    });
  }

  test(`every keyboard-focused control on the reset-password page shows a ring on all four sides, at ${width} pixels`, async ({
    page,
  }) => {
    await page.setViewportSize({ width, height: 800 });
    await signInWith(page, {});
    await page.goto("/reset-password");

    await expectEveryRing(page, mainControls(page), 3);
  });

  test(`every keyboard-focused control on the welcome page shows a ring on all four sides, in both steps, at ${width} pixels`, async ({
    page,
  }) => {
    await page.setViewportSize({ width, height: 800 });
    let linked: unknown[] = [];
    await signInWith(page, {
      "GET /chess-accounts": () => ({ data: linked }),
      "GET /goals": { data: [] },
      "GET /syncs/latest": { data: unknownUsernameSync },
      "GET /games": { data: [], meta: gamesMeta() },
    });
    await page.goto("/welcome");
    await expectEveryRing(page, mainControls(page), 5);

    linked = [savedAccount];
    await page.reload();
    await expect(
      page.getByRole("heading", { name: "Step 2 of 3: Set a goal" }),
    ).toBeVisible();
    await expectEveryRing(page, mainControls(page), 6);
  });

  test(`every keyboard-focused control and dialog button on the settings page shows a ring on all four sides, at ${width} pixels`, async ({
    page,
  }) => {
    await page.setViewportSize({ width, height: 800 });
    await signInWith(page, {
      "GET /chess-accounts": { data: [savedAccount] },
      "GET /goals": { data: [savedGoal] },
    });
    await page.goto("/settings");
    await expect(page.getByText("chess.com Rapid: 850 to 1000")).toBeVisible();
    await expect(
      page.getByRole("checkbox", {
        name: "Sync new games once a day on chess.com",
      }),
    ).toBeVisible();
    await expectEveryRing(page, mainControls(page), 15);

    await page.getByRole("button", { name: "Unlink chess.com" }).click();
    await expectEveryRing(page, dialogControls(page), 2);
    await page.keyboard.press("Escape");

    await page.getByRole("button", { name: "Delete my account" }).click();
    await page.getByLabel("Type DELETE to confirm").fill("DELETE");
    await expectEveryRing(page, dialogControls(page), 3);
  });
}

function shellControls(page: Page) {
  return page
    .getByRole("banner")
    .or(page.getByRole("contentinfo"))
    .or(page.locator(BAR))
    .locator("a, button")
    .filter({ visible: true });
}

const SHELL_WIDTHS = [320, 375, 639, 640, 1023, 1024, 1280, 1920];

for (const width of SHELL_WIDTHS) {
  test(`every keyboard-focused link and button in the top bar and footer shows a ring on all four sides, signed in at ${width} pixels`, async ({
    page,
  }) => {
    await page.setViewportSize({ width, height: 800 });
    await answerApi(page, {
      "GET /chess-accounts": { data: [] },
      "GET /goals": { data: [] },
    });
    await answerAuth(page, signInAs("a"));
    await seed(page, "a");
    await page.goto("/settings");

    const controls = shellControls(page);
    await expect(controls).toHaveCount(shownControls(width));
    for (const control of await controls.all()) {
      await expectFocusRing(page, control, ALL_EDGES);
    }
  });
}

for (const width of [320, 1280]) {
  test(`every keyboard-focused filter, notice link, table scroll box and opening link on the repertoire page shows a ring on all four sides, at ${width} pixels`, async ({
    page,
  }) => {
    await page.setViewportSize({ width, height: 900 });
    await answerRepertoire(page);
    await answerAuth(page, signInAs("a"));
    await seed(page, "a");
    await page.goto("/repertoire");

    const controls = page
      .getByRole("main")
      .locator("select, a, [role='region']");
    await expect(controls).toHaveCount(6);
    for (const control of await controls.all()) {
      await page.evaluate(() => (document.activeElement as HTMLElement).blur());
      await expectFocusRing(page, control, ALL_EDGES);
    }
  });
}

for (const width of [320, 1280]) {
  test(`every keyboard-focused filter, goal link, table scroll box, practice link and example link on the weak spots page shows a ring on all four sides, at ${width} pixels`, async ({
    page,
  }) => {
    await page.setViewportSize({ width, height: 900 });
    await answerWeaknesses(page);
    await answerAuth(page, signInAs("a"));
    await seed(page, "a");
    await page.goto("/weaknesses");

    const controls = page
      .getByRole("main")
      .locator("select, a, [role='region']");
    await expect(controls).toHaveCount(18);
    for (const control of await controls.all()) {
      await page.evaluate(() => (document.activeElement as HTMLElement).blur());
      await expectFocusRing(page, control, ALL_EDGES);
    }
  });
}

for (const width of [320, 1280]) {
  test(`the keyboard-focused selects and button of the start form show a ring on all four sides, at ${width} pixels`, async ({
    page,
  }) => {
    await page.setViewportSize({ width, height: 900 });
    await answerBotGames(page);
    await answerAuth(page, signInAs("a"));
    await seed(page, "a");
    await page.goto("/bot-games");

    const form = page.getByRole("main").locator("select, button:enabled");
    await expect(form).toHaveCount(3);
    for (const control of await form.all()) {
      await expectFocusRing(page, control, ALL_EDGES);
    }
  });

  test(`every keyboard-focused control of a bot game, and its delete dialog, shows a ring on all four sides, at ${width} pixels`, async ({
    page,
  }) => {
    await page.setViewportSize({ width, height: 900 });
    await answerBotGames(page, { detail: detailWidest });
    await answerAuth(page, signInAs("a"));
    await seed(page, "a");
    await page.goto(`/bot-games/${detailWidest.id}`);
    await expect(page.getByRole("img", { name: /^Chess board/ })).toBeVisible();

    await expectFocusRing(
      page,
      page.getByRole("main").getByRole("link", { name: "Bot games" }),
      ALL_EDGES,
    );
    for (const name of ["Delete game", "Next move", "Go to the end", "Flip"]) {
      await expectFocusRing(
        page,
        page.getByRole("button", { name }),
        ALL_EDGES,
      );
    }
    await page.getByRole("button", { name: "Next move" }).click();
    await expectFocusRing(
      page,
      page.locator("button[aria-current='true']"),
      ALL_EDGES,
    );

    await page.getByRole("button", { name: "Delete game" }).click();
    await expectEveryRing(page, dialogControls(page), 2);
  });
}

for (const width of [320, 1280]) {
  test(`the top bar's Sign in link shows a ring on all four sides when signed out, at ${width} pixels`, async ({
    page,
  }) => {
    await page.setViewportSize({ width, height: 800 });
    await page.goto("/forgot-password");

    const controls = shellControls(page);
    await expect(controls).toHaveCount(2);
    for (const control of await controls.all()) {
      await expectFocusRing(page, control, ALL_EDGES);
    }
  });
}

for (const width of [375, 1280]) {
  test(`every keyboard-focused bot game row shows a ring on all four sides, at ${width} pixels`, async ({
    page,
  }) => {
    await page.setViewportSize({ width, height: 900 });
    await answerBotGames(page);
    await answerAuth(page, signInAs("a"));
    await seed(page, "a");
    await page.goto("/bot-games");

    const rows = page.getByRole("list").getByRole("listitem");
    await expect(rows).toHaveCount(typical.length);
    for (const row of await rows.all()) {
      await expectFocusRing(page, row.getByRole("link"), ALL_EDGES, row);
    }
  });
}

const GAME = {
  id: "00000000-0000-4000-8000-000000000001",
  site: "chesscom",
  external_id: "live-1",
  played_at: "2026-12-07T12:00:00Z",
  time_class: "rapid",
  user_color: "white",
  result: "win",
  user_rating: 850,
  opponent_rating: 872,
  analysis_status: "none",
  analysis_error: null,
  counts: null,
  opening: { eco: "C60", name: "Ruy Lopez: Cozio Defense" },
};

async function openGames(
  page: Page,
  width: number,
  meta: ReturnType<typeof gamesMeta> = gamesMeta(),
  address = "/games",
) {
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
      data: [GAME, { ...GAME, id: GAME.id.replace(/1$/, "2") }],
      meta,
    },
  });
  await answerAuth(page, signInAs("a"));
  await seed(page, "a");
  await page.goto(address);
}

for (const width of [375, 1280]) {
  test(`a keyboard-focused game row shows a ring on all four sides, at ${width} pixels`, async ({
    page,
  }) => {
    await openGames(page, width);

    const row = page
      .getByRole("listitem")
      .filter({ has: page.getByRole("link", { name: /^Won as White/ }) })
      .first();

    await expectFocusRing(page, row.getByRole("link"), ALL_EDGES, row);
  });

  test(`the keyboard-focused Previous and Next page links show a ring on all four sides, at ${width} pixels`, async ({
    page,
  }) => {
    await openGames(
      page,
      width,
      gamesMeta({ page: 2, total: 60 }),
      "/games?page=2",
    );

    for (const name of ["Go to previous page", "Go to next page"]) {
      await expectFocusRing(page, page.getByRole("link", { name }), ALL_EDGES);
    }
  });

  test(`the keyboard-focused Change link in the goal strip shows a ring on all four sides, at ${width} pixels`, async ({
    page,
  }) => {
    await openGames(page, width);

    await expectFocusRing(
      page,
      page.getByRole("link", { name: "Change your goals" }),
      ALL_EDGES,
    );
  });
}

for (const width of [375, 1280]) {
  test(`every keyboard-focused link, button, question and goal option on the landing page shows a ring on all four sides at ${width} pixels`, async ({
    page,
  }) => {
    await page.emulateMedia({ reducedMotion: "reduce" });
    await page.setViewportSize({ width, height: 800 });
    await page.goto("/");
    await page.evaluate(() =>
      Promise.all([
        document.fonts.load("16px Onest"),
        document.fonts.load('16px "JetBrains Mono"'),
      ]),
    );

    const main = page.getByRole("main");
    const links = main.getByRole("link");
    await expect(links).toHaveCount(7);
    const buttons = main.locator("form").getByRole("button");
    await expect(buttons).toHaveCount(3);
    const questions = main.locator("summary");
    await expect(questions).toHaveCount(6);
    for (const control of [
      ...(await links.all()),
      ...(await buttons.all()),
      ...(await questions.all()),
    ]) {
      await expectFocusRing(page, control, ALL_EDGES);
    }

    const options = main.getByRole("radio");
    await expect(options).toHaveCount(3);
    for (const option of await options.all()) {
      const id = await option.getAttribute("id");
      await expectFocusRing(
        page,
        option,
        ALL_EDGES,
        main.locator(`label[for="${id}"]`),
      );
    }
  });
}
