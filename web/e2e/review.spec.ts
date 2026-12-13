import { expect, test, type Page } from "@playwright/test";
import game from "../src/test/fixtures/reviewedGame.json" with { type: "json" };
import { answerApi } from "./fakeApi";
import { expectNoViolations, watchForViolations } from "./policy";
import { expectReadable } from "./readable";

const MIN_TARGET = 44;
const CONTROLS_GAP = 12;
const PANEL = "Moves to look at";
const PHONE_BELOW = 640;
const PATH = `/games/${game.id}`;
const TITLE = "Won as White, Blitz, 1436 vs 1506, Dec 7";
const FIRST_MISTAKE =
  "After move 4: your opponent played h6. Your next move, Nd5, was an inaccuracy.";

async function signInLocally(page: Page) {
  await page.addInitScript(() =>
    localStorage.setItem(
      "supabase.auth.token",
      JSON.stringify({
        access_token: "access",
        refresh_token: "refresh",
        token_type: "bearer",
        expires_in: 3600,
        expires_at: Math.floor(Date.now() / 1000) + 3600,
        user: {
          id: "00000000-0000-4000-8000-000000000001",
          aud: "authenticated",
          app_metadata: {},
          user_metadata: {},
          created_at: "2026-12-08T00:00:00Z",
          email: "someone@example.com",
        },
      }),
    ),
  );
}

const withHumanMoves = (
  index: number,
  humanMoves: { san: string; uci: string; pct: number }[],
) => ({
  ...game,
  human_rating: 1700,
  flagged: game.flagged.map((mistake, at) =>
    at === index ? { ...mistake, human_moves: humanMoves } : mistake,
  ),
});

const withTheLine = withHumanMoves(1, [
  { san: "d4", uci: "d2d4", pct: 41 },
  { san: "O-O", uci: "e1g1", pct: 22 },
]);

const withALongLine = withHumanMoves(0, [
  { san: "Qa1xb2+", uci: "d2d4", pct: 44 },
  { san: "bxa8=Q+", uci: "e1g1", pct: 33 },
  { san: "Rd1xd8#", uci: "a2a3", pct: 12 },
]);

const outdatedReview = { ...game, review_outdated: true, human_rating: null };

async function openReview(page: Page, answer: unknown = game) {
  await signInLocally(page);
  await answerApi(page, { [`GET ${PATH}`]: { data: answer } });
  await page.goto(PATH);
  await expect(page.getByRole("heading", { level: 1 })).toContainText(
    "Won as White",
  );
  await expectReadable(page.locator("body"));
}

async function graphPoint(page: Page, position: number) {
  const surface = page.locator("svg.recharts-surface");
  await surface.scrollIntoViewIfNeeded();
  const box = await surface.boundingBox();
  if (!box) throw new Error("the graph has no size");
  const plotLeft = (page.viewportSize()?.width ?? 0) < PHONE_BELOW ? 40 : 48;
  const plotWidth = box.width - plotLeft - 12;
  return [
    box.x + plotLeft + (position / (game.win_chances.length - 1)) * plotWidth,
    box.y + box.height / 2,
  ] as const;
}

const board = (page: Page) => page.getByRole("img", { name: /^Chess board\./ });

const boardKey = (page: Page) =>
  page.getByRole("region", { name: "Board key" });

const flagRow = (page: Page, move: RegExp) =>
  page.getByRole("heading", { level: 3 }).getByRole("button", { name: move });

async function expectNoSidewaysScroll(page: Page) {
  const widths = await page.evaluate(() => ({
    page: document.documentElement.scrollWidth,
    window: window.innerWidth,
  }));
  expect(widths.page).toBeLessThanOrEqual(widths.window);
}

async function expectPosition(page: Page, label: string) {
  await expect(board(page)).toHaveAttribute(
    "aria-label",
    `Chess board. ${label}`,
  );
}

test("a reviewed game loads with its board and graph, and every control works, under the content security policy", async ({
  page,
}) => {
  const violations = await watchForViolations(page);
  const errors: string[] = [];
  page.on("pageerror", (error) => errors.push(error.message));
  await openReview(page, withTheLine);

  await expect(page.getByRole("heading", { level: 1 })).toHaveText(TITLE);
  await expect(
    page.getByText("Judged against your goal of 1700 in chess.com Blitz"),
  ).toBeVisible();
  await expectPosition(page, FIRST_MISTAKE);
  await expect(page.locator("[data-piece]")).toHaveCount(32);
  await expect(page.locator("svg.recharts-surface")).toBeVisible();
  await expect(page.locator(".recharts-reference-dot")).toHaveCount(5);
  await expect(page.locator(".recharts-reference-dot text")).toHaveCount(0);
  await expect(page.locator(".recharts-reference-dot circle")).toHaveCount(
    game.flagged.filter((mistake) => mistake.severity !== "blunder").length,
  );
  await expect(page.locator(".recharts-reference-dot polygon")).toHaveCount(
    game.flagged.filter((mistake) => mistake.severity === "blunder").length,
  );
  await expect(page.locator("marker[id$='-d2-d4']")).toHaveCount(1);
  await expect(
    page.getByRole("link", { name: /^View on chess\.com/ }),
  ).toHaveAttribute("href", "https://www.chess.com/game/live/14");

  const mistakes = page.getByRole("region", { name: PANEL });
  await expect(mistakes).toContainText("5. Nd5");
  await expect(flagRow(page, /5\. Nd5/)).toHaveAttribute(
    "aria-expanded",
    "true",
  );

  await page.getByRole("button", { name: "Next move" }).click();
  await expectPosition(page, "After move 5: you played Nd5.");
  await page.getByRole("button", { name: "Previous move" }).click();
  await expectPosition(page, FIRST_MISTAKE);
  await flagRow(page, /8\. c4/).click();
  await expect(flagRow(page, /8\. c4/)).toHaveAttribute(
    "aria-expanded",
    "true",
  );
  await expect(flagRow(page, /5\. Nd5/)).toHaveAttribute(
    "aria-expanded",
    "false",
  );
  await expect(mistakes).toContainText(
    "Players near your goal (1700) most often play d4 (41%). Also O-O (22%).",
  );
  await expect(page.locator("marker[id$='-d2-d4']")).toHaveCount(1);
  await expect(page.locator("marker[id$='-h2-h4']")).toHaveCount(1);
  await expect(board(page)).toHaveAttribute(
    "aria-label",
    /A black arrow shows d4, the move players near your goal most often play\.$/,
  );
  await flagRow(page, /5\. Nd5/).click();
  await expect(flagRow(page, /5\. Nd5/)).toHaveAttribute(
    "aria-expanded",
    "true",
  );
  await page.getByRole("button", { name: "Go to the end" }).click();
  await expectPosition(page, "After move 35: you played Qexg6#.");
  await page.getByRole("button", { name: "Go to the start" }).click();
  await expectPosition(page, "Starting position.");
  await page.getByRole("button", { name: "Nf3", exact: true }).click();
  await expectPosition(page, "After move 2: you played Nf3.");

  await page.keyboard.press("ArrowRight");
  await expectPosition(page, "After move 2: your opponent played Nc6.");
  await page.keyboard.press("ArrowLeft");
  await expectPosition(page, "After move 2: you played Nf3.");
  await page.keyboard.press("Shift+ArrowRight");
  await expectPosition(page, "After move 2: you played Nf3.");

  const squares = () =>
    page.locator("[data-square]").first().getAttribute("data-square");
  expect(await squares()).toBe("a8");
  await page.getByRole("button", { name: "Flip" }).click();
  expect(await squares()).toBe("h1");
  await page.getByRole("button", { name: "Flip" }).click();
  expect(await squares()).toBe("a8");

  await page.mouse.click(...(await graphPoint(page, 59)));
  await expectPosition(page, "After move 30: you played f5.");
  await page.mouse.click(...(await graphPoint(page, 20)));
  await expectPosition(page, "After move 10: your opponent played c6.");
  const label = await board(page).getAttribute("aria-label");

  await expect(
    page.getByRole("status").filter({ hasText: /^After move/ }),
  ).toHaveText((label ?? "").replace("Chess board. ", ""));
  expect(errors).toEqual([]);
  await expectNoViolations(page, violations);
});

test("the graph line is drawn whole at once, not drawn in by an animation", async ({
  page,
}) => {
  await openReview(page);

  const line = page.locator("svg.recharts-surface path.recharts-line-curve");
  await expect(line).toBeVisible();
  await page.waitForTimeout(500);
  expect(await line.getAttribute("stroke-dasharray")).toBeNull();
});

test("the board and the graph take no focus and no arrow keys of their own", async ({
  page,
}) => {
  await openReview(page);

  await expect(page.locator("[inert] [data-piece]")).toHaveCount(32);
  await expect(
    page.locator("[role=application], [role=graphics-document]"),
  ).toHaveCount(0);
  await expect(
    page.getByRole("img", { name: /^Your winning chances/ }),
  ).toBeVisible();
  const reached = new Set<string>();
  for (let press = 0; press < 150; press++) {
    await page.keyboard.press("Tab");
    reached.add(
      await page.evaluate(() => {
        const active = document.activeElement;
        if (active?.closest("[inert]")) return "inert";
        if (active?.closest("[aria-label^='Your winning chances']")) {
          return "graph";
        }
        return active?.tagName ?? "none";
      }),
    );
  }
  expect(reached).not.toContain("inert");
  expect(reached).not.toContain("graph");
});

test("a reduced-motion preference stops the pieces from sliding, and without it they slide", async ({
  page,
}) => {
  async function slides(reduce: boolean) {
    await page.emulateMedia({
      reducedMotion: reduce ? "reduce" : "no-preference",
    });
    await page.goto(PATH);
    await expectPosition(page, FIRST_MISTAKE);
    await page.evaluate(() => {
      const seen = { slid: false };
      (window as unknown as { seen: typeof seen }).seen = seen;
      new MutationObserver(() => {
        if (document.querySelector("[data-piece][style*='transition']")) {
          seen.slid = true;
        }
      }).observe(document.body, {
        subtree: true,
        attributes: true,
        childList: true,
      });
    });
    await page.getByRole("button", { name: "Next move" }).click();
    await expectPosition(page, "After move 5: you played Nd5.");
    await page.waitForTimeout(600);
    await expect(page.locator("#chessboard-piece-wN-d5")).toBeVisible();
    return page.evaluate(
      () => (window as unknown as { seen: { slid: boolean } }).seen.slid,
    );
  }
  await signInLocally(page);
  await answerApi(page, { [`GET ${PATH}`]: { data: game } });

  expect(await slides(false)).toBe(true);
  expect(await slides(true)).toBe(false);
});

test("a game with no review, a review in progress and a failed review load under the content security policy", async ({
  page,
}) => {
  const violations = await watchForViolations(page);
  const unreviewed = {
    ...game,
    analysis_status: "none",
    counts: null,
    win_chances: [],
    flagged: [],
  };
  await signInLocally(page);
  let answer: unknown = unreviewed;
  const calls = await answerApi(page, {
    [`GET ${PATH}`]: () => ({ data: answer }),
    [`POST ${PATH}/analysis`]: () => {
      answer = { ...unreviewed, analysis_status: "running" };
      return {
        status: 202,
        data: { id: game.id, analysis_status: "queued" },
      };
    },
  });

  await page.goto(PATH);
  await expect(page.getByRole("heading", { level: 1 })).toHaveText(TITLE);
  await expect(page.locator("[data-piece]")).toHaveCount(32);
  await expect(page.locator("svg.recharts-surface")).toHaveCount(0);
  await page.getByRole("button", { name: "Review this game" }).click();
  await expect(page.getByText("Waiting for review")).toBeVisible();
  answer = {
    ...unreviewed,
    analysis_status: "failed",
    analysis_error: "engine_failed",
  };
  await page.reload();
  await expect(page.getByRole("alert")).toContainText(
    "Review failed. The review engine stopped partway.",
  );
  await expect(page.getByRole("button", { name: "Try again" })).toBeVisible();
  await expectReadable(page.locator("body"));
  expect(calls.map((call) => call.key)).toContain(`POST ${PATH}/analysis`);

  await page.goto("/games/not-a-game");
  await expect(page.getByRole("heading", { level: 1 })).toHaveText(
    "Game not found",
  );
  await expectReadable(page.locator("body"));
  await expectNoViolations(page, violations);
});

test("a review made before the line offers Review again, which starts it and waits, under the content security policy", async ({
  page,
}) => {
  const violations = await watchForViolations(page);
  await signInLocally(page);
  let answer: unknown = outdatedReview;
  const calls = await answerApi(page, {
    [`GET ${PATH}`]: () => ({ data: answer }),
    [`POST ${PATH}/analysis`]: () => {
      answer = { ...outdatedReview, analysis_status: "running" };
      return {
        status: 202,
        data: { id: game.id, analysis_status: "queued" },
      };
    },
  });

  await page.goto(PATH);
  await expect(
    page.getByText(
      "Review this game again to add what players near your goal would play.",
    ),
  ).toBeVisible();
  await expect(page.getByText(/Players near your goal \(/)).toHaveCount(0);
  await page.getByRole("button", { name: "Review again" }).click();
  await expect(page.getByText("Waiting for review")).toBeVisible();
  await expectReadable(page.locator("body"));
  await expect(page.getByRole("button", { name: "Review again" })).toHaveCount(
    0,
  );
  expect(calls.map((call) => call.key)).toContain(`POST ${PATH}/analysis`);
  await expectNoViolations(page, violations);
});

test("another account's game or a game that is not there says game not found", async ({
  page,
}) => {
  const violations = await watchForViolations(page);
  await signInLocally(page);
  await answerApi(page, {
    [`GET ${PATH}`]: { status: 404, data: null, error: "not_found" },
  });

  await page.goto(PATH);

  await expect(page.getByRole("heading", { level: 1 })).toHaveText(
    "Game not found",
  );
  await expect(
    page.getByRole("link", { name: "Go to your games" }),
  ).toBeVisible();
  await expect(page.locator("[data-piece]")).toHaveCount(0);
  await expectNoViolations(page, violations);
});

for (const width of [320, 1280]) {
  test(`the board key lists the better move, your move and each severity once, outside the graph's image and open to readers, at ${width} pixels`, async ({
    page,
  }) => {
    await page.setViewportSize({ width, height: 900 });
    await openReview(page);

    const graph = page.getByRole("img", { name: /^Your winning chances/ });
    const key = boardKey(page);
    await expect(key).toHaveCount(1);
    await expect(key.getByRole("listitem")).toHaveText([
      "Better move",
      "Your move",
      "??Blunder",
      "?Mistake",
      "?!Inaccuracy",
    ]);
    await expect(graph.getByRole("list")).toHaveCount(0);
    await expect(
      key.locator("[aria-hidden='true'] svg[data-shape]"),
    ).toHaveCount(3);
    const graphBox = await graph.boundingBox();
    const keyBox = await key.boundingBox();
    if (!graphBox || !keyBox) throw new Error("the page has no size");
    expect(keyBox.y + keyBox.height).toBeLessThanOrEqual(graphBox.y + 1);
    expect(keyBox.x + keyBox.width).toBeLessThanOrEqual(width);
    await expectReadable(key);
    await expectNoSidewaysScroll(page);
  });
}

test.describe("on a phone", () => {
  test.use({ viewport: { width: 375, height: 800 }, hasTouch: true });

  test("the board fits the width, the parts come in order, and the controls are easy to tap", async ({
    page,
  }) => {
    await openReview(page);
    await expect(page.locator("svg.recharts-surface")).toBeVisible();

    await expectNoSidewaysScroll(page);
    const boardBox = await board(page).boundingBox();
    expect(boardBox?.width).toBeLessThanOrEqual(375 - 2 * 24 + 1);
    expect(boardBox?.width).toBeGreaterThan(300);

    const top = async (locator: ReturnType<Page["locator"]>) =>
      (await locator.boundingBox())?.y ?? Number.NaN;
    const tops = [
      await top(board(page)),
      await top(page.getByRole("button", { name: "Next move" })),
      await top(page.getByRole("region", { name: PANEL })),
      await top(boardKey(page)),
      await top(page.getByRole("heading", { name: "Your winning chances" })),
      await top(page.getByRole("region", { name: "Moves", exact: true })),
    ];
    expect(tops).toEqual([...tops].sort((a, b) => a - b));
    expect(new Set(tops).size).toBe(6);
    await expect(boardKey(page)).toHaveCount(1);

    for (const name of [
      "Go to the start",
      "Previous move",
      "Next move",
      "Go to the end",
      "Flip",
    ]) {
      const box = await page.getByRole("button", { name }).boundingBox();
      expect(box?.width, name).toBeGreaterThanOrEqual(44);
      expect(box?.height, name).toBeGreaterThanOrEqual(44);
    }
    for (const row of await page
      .getByRole("heading", { level: 3 })
      .getByRole("button")
      .all()) {
      const box = await row.boundingBox();
      expect(box?.width, await row.innerText()).toBeGreaterThanOrEqual(44);
      expect(box?.height, await row.innerText()).toBeGreaterThanOrEqual(56);
    }

    await page.getByRole("button", { name: "Next move" }).tap();
    await expectPosition(page, "After move 5: you played Nd5.");

    const [x, y] = await graphPoint(page, 40);
    await page.touchscreen.tap(x, y);
    await expectPosition(page, "After move 20: your opponent played Kh7.");
    const [x2, y2] = await graphPoint(page, 10);
    await page.touchscreen.tap(x2, y2);
    await expectPosition(page, "After move 5: your opponent played a6.");

    for (const [near, label] of [
      [11, "After move 6: you played Ba4."],
      [12, "After move 6: your opponent played b5."],
      [10, "After move 5: your opponent played a6."],
      [9, "After move 5: you played Nd5."],
      [8, FIRST_MISTAKE],
    ] as const) {
      const [nx, ny] = await graphPoint(page, near);
      await page.touchscreen.tap(nx, ny);
      await expectPosition(page, label);
    }
  });
});

test.describe("on the narrowest phone", () => {
  test.use({ viewport: { width: 320, height: 800 }, hasTouch: true });

  test("a line of three long moves does not scroll sideways", async ({
    page,
  }) => {
    await openReview(page, withALongLine);
    await expect(page.getByRole("region", { name: PANEL })).toContainText(
      "Players near your goal (1700) most often play Qa1xb2+ (44%). Also bxa8=Q+ (33%), Rd1xd8# (12%).",
    );
    await expect(page.locator("svg.recharts-surface")).toBeVisible();

    await expectNoSidewaysScroll(page);
  });

  test("Review again is easy to tap and does not scroll sideways", async ({
    page,
  }) => {
    await openReview(page, outdatedReview);
    const button = page.getByRole("button", { name: "Review again" });
    await expect(button).toBeVisible();
    await expect(page.locator("svg.recharts-surface")).toBeVisible();

    expect((await button.boundingBox())?.height).toBeGreaterThanOrEqual(44);
    await expectNoSidewaysScroll(page);
  });
});

for (const width of [320, 375, 768, 1280]) {
  test(`every move button is at least 44 pixels wide and tall, at ${width} pixels`, async ({
    page,
  }) => {
    await page.setViewportSize({ width, height: 900 });
    await openReview(page, withTheLine);

    const buttons = page
      .getByRole("region", { name: "Moves", exact: true })
      .getByRole("button");
    await expect(buttons).toHaveCount(game.moves.length);
    for (const button of await buttons.all()) {
      const box = await button.boundingBox();
      if (!box) throw new Error("a move button has no size");
      expect(box.width, await button.innerText()).toBeGreaterThanOrEqual(
        MIN_TARGET,
      );
      expect(box.height, await button.innerText()).toBeGreaterThanOrEqual(
        MIN_TARGET,
      );
    }
  });
}

const withALineAndReviewAgain = { ...withALongLine, review_outdated: true };

for (const [state, answer] of [
  ["a plain review", game],
  ["a line for the mistake", withALongLine],
  ["Review again", outdatedReview],
  ["a line and Review again", withALineAndReviewAgain],
] as const) {
  for (const width of [375, 768, 1024, 1280]) {
    test(`the buttons sit ${CONTROLS_GAP} pixels under the board and its key with ${state}, at ${width} pixels`, async ({
      page,
    }) => {
      await page.setViewportSize({ width, height: 900 });
      await openReview(page, answer);

      const boardBox = await board(page).boundingBox();
      const buttonBox = await page
        .getByRole("button", { name: "Go to the start" })
        .boundingBox();
      if (!boardBox || !buttonBox) throw new Error("the page has no size");
      expect(
        Math.abs(buttonBox.y - (boardBox.y + boardBox.height) - CONTROLS_GAP),
      ).toBeLessThanOrEqual(1);
    });
  }
}

test.describe("on a wide screen", () => {
  test.use({ viewport: { width: 1280, height: 900 } });

  test("the mistake sits beside the board and the graph spans below", async ({
    page,
  }) => {
    await openReview(page);

    const boardBox = await board(page).boundingBox();
    const panel = await page.getByRole("region", { name: PANEL }).boundingBox();
    const graph = await page
      .getByRole("heading", { name: "Your winning chances" })
      .boundingBox();
    expect(panel?.x).toBeGreaterThan(
      (boardBox?.x ?? 0) + (boardBox?.width ?? 0),
    );
    expect(graph?.y).toBeGreaterThan(
      (boardBox?.y ?? 0) + (boardBox?.height ?? 0),
    );
  });
});

test.describe("the board's size", () => {
  test.use({ viewport: { width: 1280, height: 900 } });

  test("is 600 pixels on a 1280 pixel screen, while other pages keep their width", async ({
    page,
  }) => {
    await openReview(page);

    const boardBox = await board(page).boundingBox();
    expect(boardBox?.width).toBeGreaterThanOrEqual(592);
    expect(boardBox?.width).toBeLessThanOrEqual(600);
    const band = page.locator("header > div");
    expect((await band.boundingBox())?.width).toBe(1120);

    await answerApi(page, {
      "GET /chess-accounts": { data: [] },
      "GET /goals": { data: [] },
    });
    await page.goto("/settings");
    await expect(page.getByRole("heading", { level: 1 })).toHaveText(
      "Settings",
    );
    const main = await page.locator("main").boundingBox();
    expect(main?.width).toBe(624);
    expect((await band.boundingBox())?.width).toBe(1120);
  });

  for (const width of [1440, 1920]) {
    test(`is never more than 600 pixels, at ${width} pixels, with the frame at its 1280 pixel limit`, async ({
      page,
    }) => {
      await page.setViewportSize({ width, height: 900 });
      await openReview(page);

      const boardBox = await board(page).boundingBox();
      expect(boardBox?.width).toBeGreaterThanOrEqual(592);
      expect(boardBox?.width).toBeLessThanOrEqual(600);
      expect((await page.locator("header > div").boundingBox())?.width).toBe(
        1280,
      );
    });
  }

  for (const width of [320, 375, 600, 767, 768, 900, 1024, 1100, 1280, 1920]) {
    test(`the review page does not scroll sideways at ${width} pixels`, async ({
      page,
    }) => {
      await page.setViewportSize({ width, height: 900 });
      await openReview(page);
      await expect(page.locator("svg.recharts-surface")).toBeVisible();

      await expectNoSidewaysScroll(page);
    });
  }
});
