import { expect, test, type Page } from "@playwright/test";
import {
  answerBotGames,
  detail,
  detailFailed,
  detailQueued,
  detailRunning,
  detailWidest,
  goal,
  lost,
  missing,
  queued,
  running,
  won,
  widest,
} from "./botGamesData";
import { expectLittleShift } from "./layoutShift";
import { expectNoViolations, watchForViolations } from "./policy";
import { expectReadable } from "./readable";
import { answerAuth, seed, signInAs } from "./signedIn";

const TARGET = 44;
const SLOW_ANSWER_MS = 300;
const FONT_DELAY_MS = 600;
const POLL_WAIT_MS = 10_000;
const RETRY_WAIT_MS = 15_000;
const WIDTHS = [320, 360, 375, 414, 639, 640, 768, 1024, 1280, 1920];
const HEADER_CONTROLS = 6;

type Options = Parameters<typeof answerBotGames>[1];

async function openList(page: Page, options: Options = {}) {
  const calls = await answerBotGames(page, options);
  await answerAuth(page, signInAs("a"));
  await seed(page, "a");
  const response = await page.goto("/bot-games");
  await expect(page.getByRole("heading", { level: 1 })).toHaveText("Bot games");
  return { calls, response };
}

async function openGame(
  page: Page,
  shown: { id: string },
  options: Options = {},
) {
  const calls = await answerBotGames(page, { ...options, detail: shown });
  await answerAuth(page, signInAs("a"));
  await seed(page, "a");
  const response = await page.goto(`/bot-games/${shown.id}`);
  await expect(page.getByRole("button", { name: "Delete game" })).toBeVisible();
  return { calls, response };
}

async function expectTargetsTall(page: Page) {
  const targets = page.locator("header, main").locator("a, button, select");
  for (const target of await targets.all()) {
    expect((await target.boundingBox())?.height).toBeGreaterThanOrEqual(TARGET);
  }
}

const startButton = (page: Page) =>
  page.getByRole("button", { name: /^Start a bot game|^Starting/ });

test("the list, the start form and a game's board work under the content security policy", async ({
  page,
}) => {
  const violations = await watchForViolations(page);
  const errors: string[] = [];
  page.on("pageerror", (error) => errors.push(error.message));
  const { calls, response } = await openList(page, {
    extra: {
      "POST /bot-games": { status: 202, data: queued },
    },
  });
  expect(response?.headers()["content-security-policy"]).toContain(
    "default-src 'self'",
  );
  await expect(page.getByRole("list").getByRole("listitem")).toHaveCount(4);
  await expectReadable(page.locator("body"));

  await page.getByLabel("Your bot plays").selectOption("black");
  await startButton(page).click();
  await expect(page.getByText("Waiting for a turn to play")).toBeVisible();
  expect(calls.find((call) => call.key === "POST /bot-games")?.body).toEqual({
    site: "chesscom",
    time_class: "rapid",
    your_color: "black",
  });
  await expect(startButton(page)).toBeDisabled();

  await page.getByRole("link", { name: /^Your bot won as White/ }).click();
  await expect(page).toHaveURL(new RegExp(`/bot-games/${won.id}$`));
  const board = page.getByRole("img", { name: /^Chess board\./ });
  await expect(board).toHaveAttribute(
    "aria-label",
    "Chess board. Starting position.",
  );
  await page.keyboard.press("ArrowRight");
  await expect(board).toHaveAttribute(
    "aria-label",
    "Chess board. After move 1: your bot played e4.",
  );
  await page.getByRole("button", { name: "Go to the end" }).click();
  await expect(board).toHaveAttribute(
    "aria-label",
    /After move 35: your bot played /,
  );
  await expect(page.getByText("Your bot won by checkmate.")).toBeVisible();
  await expectReadable(page.locator("body"));
  expect(errors).toEqual([]);
  await expectNoViolations(page, violations);
});

for (const [state, options, text] of [
  ["typical", {}, "Your bot won by checkmate."],
  ["widest", { list: widest }, "Draw after 75 moves without a capture"],
  ["empty", { list: [] }, "No bot games yet."],
  ["no goal", { goals: [] }, "Set a rating goal first"],
  ["running", { list: [running] }, "Playing. This takes a few seconds"],
] as const) {
  for (const width of [320, 375, 1280]) {
    test(`the ${state} list is readable and every link, button and select is 44 pixels tall, top bar included, at ${width} pixels`, async ({
      page,
    }) => {
      await page.setViewportSize({ width, height: 900 });
      await openList(page, options);

      await expect(page.getByText(text).first()).toBeVisible();
      await expectReadable(page.locator("body"));
      await expectTargetsTall(page);
    });
  }
}

for (const [state, shown, text] of [
  ["finished", detail, "Your bot won by checkmate."],
  ["widest", detailWidest, "Draw after 75 moves without a capture"],
  ["waiting", detailQueued, "Waiting for a turn to play."],
  ["playing", detailRunning, "Playing the game."],
  ["failed", detailFailed, "The game failed."],
] as const) {
  for (const width of [320, 375, 1280]) {
    test(`the ${state} game is readable and every link, button and select is 44 pixels tall, top bar included, at ${width} pixels`, async ({
      page,
    }) => {
      await page.setViewportSize({ width, height: 900 });
      await openGame(page, shown);

      await expect(page.getByText(text).first()).toBeVisible();
      await expectReadable(page.locator("body"));
      await expectTargetsTall(page);
    });
  }
}

for (const width of [320, 375, 1280]) {
  test(`the delete dialog is readable with 44 pixel buttons, and Cancel deletes nothing, at ${width} pixels`, async ({
    page,
  }) => {
    await page.setViewportSize({ width, height: 900 });
    const { calls } = await openGame(page, detail);

    await page.getByRole("button", { name: "Delete game" }).click();
    const dialog = page.getByRole("dialog", { name: "Delete this bot game?" });
    await expect(dialog).toBeVisible();
    await expectReadable(dialog);
    for (const button of await dialog.getByRole("button").all()) {
      expect((await button.boundingBox())?.height).toBeGreaterThanOrEqual(
        TARGET,
      );
    }
    await dialog.getByRole("button", { name: "Cancel" }).click();

    await expect(dialog).toBeHidden();
    expect(calls.some((call) => call.key.startsWith("DELETE"))).toBe(false);
  });
}

test("deleting a game asks first, then goes back to the list without it", async ({
  page,
}) => {
  let deleted = false;
  const { calls } = await openGame(page, detail, {
    extra: {
      "GET /bot-games": () => ({ data: deleted ? [lost] : [won, lost] }),
      [`DELETE /bot-games/${detail.id}`]: () => {
        deleted = true;
        return { data: null };
      },
    },
  });

  await page.getByRole("button", { name: "Delete game" }).click();
  await page
    .getByRole("dialog")
    .getByRole("button", { name: "Delete" })
    .click();

  await expect(page).toHaveURL(/\/bot-games$/);
  await expect(page.getByRole("list").getByRole("listitem")).toHaveCount(1);
  expect(
    calls.filter((call) => call.key === `DELETE /bot-games/${detail.id}`),
  ).toHaveLength(1);
});

for (const [state, answer, text, noButton] of [
  [
    "429 with Retry-After",
    {
      status: 429,
      data: null,
      error: "daily_bot_game_limit_reached",
      headers: { "retry-after": "3600" },
    },
    "You've reached today's limit of 5 bot games.",
    true,
  ],
  [
    "409",
    { status: 409, data: null, error: "bot_game_running" },
    "A bot game is already waiting or being played.",
    false,
  ],
  [
    "422",
    { status: 422, data: null, error: "goal_needed" },
    "Set a rating goal for that site and time control first.",
    false,
  ],
  [
    "503",
    { status: 503, data: null, error: "service_unavailable" },
    "The service is unavailable.",
    false,
  ],
] as const) {
  for (const width of [320, 375, 1280]) {
    test(`starting a game and getting a ${state} shows its state, asks once, and is readable with 44 pixel targets at ${width} pixels`, async ({
      page,
    }) => {
      await page.setViewportSize({ width, height: 900 });
      const { calls } = await openList(page, {
        extra: { "POST /bot-games": answer },
      });

      await startButton(page).click();

      await expect(page.getByText(text).first()).toBeVisible();
      if (state !== "429 with Retry-After") {
        await expect(page.getByRole("alert")).toContainText(
          "Request ID: req-e2e",
        );
      }
      if (noButton) {
        await expect(startButton(page)).toBeDisabled();
        await startButton(page).click({ force: true });
        await expect(page.getByRole("alert")).toHaveCount(0);
      } else {
        await expect(startButton(page)).toBeEnabled();
      }
      expect(
        calls.filter((call) => call.key === "POST /bot-games"),
      ).toHaveLength(1);
      await expectReadable(page.locator("body"));
      await expectTargetsTall(page);
    });
  }
}

test("the daily limit still holds after leaving the page and coming back", async ({
  page,
}) => {
  await openList(page, {
    extra: {
      "POST /bot-games": {
        status: 429,
        data: null,
        error: "daily_bot_game_limit_reached",
        headers: { "retry-after": "3600" },
      },
    },
  });
  await startButton(page).click();
  await expect(startButton(page)).toBeDisabled();

  await page.getByRole("link", { name: "Settings" }).click();
  await expect(page).toHaveURL(/\/settings$/);
  await page.goBack();

  await expect(startButton(page)).toBeDisabled();
  await expect(
    page.getByText("You've reached today's limit of 5 bot games."),
  ).toBeVisible();
});

test("a game that is waiting is polled until it is done, and then polling stops", async ({
  page,
}) => {
  let asked = 0;
  await openList(page, {
    extra: {
      "GET /bot-games": () => {
        asked += 1;
        return {
          data: [
            asked === 1
              ? queued
              : asked === 2
                ? { ...running }
                : {
                    ...queued,
                    status: "done",
                    result: "draw",
                    ending: "stalemate",
                  },
          ],
        };
      },
    },
  });
  await expect(page.getByText("Waiting for a turn to play")).toBeVisible();
  await expect(startButton(page)).toBeDisabled();

  await expect(page.getByText("Draw by stalemate.")).toBeVisible({
    timeout: POLL_WAIT_MS,
  });
  await expect(startButton(page)).toBeEnabled();
  expect(asked).toBe(3);
  await page.waitForTimeout(4000);
  expect(asked).toBe(3);
});

test("a game being played is polled until its board can be watched, and then polling stops", async ({
  page,
}) => {
  let asked = 0;
  await openGame(page, detailRunning, {
    extra: {
      [`GET /bot-games/${detailRunning.id}`]: () => {
        asked += 1;
        return {
          data:
            asked === 1 ? detailRunning : { ...detail, id: detailRunning.id },
        };
      },
    },
  });
  await expect(page.getByText("Playing the game.")).toBeVisible();
  await expect(page.getByRole("img", { name: /^Chess board/ })).toHaveCount(0);

  await expect(page.getByRole("img", { name: /^Chess board/ })).toBeVisible({
    timeout: POLL_WAIT_MS,
  });
  expect(asked).toBe(2);
  await page.waitForTimeout(4000);
  expect(asked).toBe(2);
});

test("a list that fails is asked three times, then says so with its request ID and a Try again button", async ({
  page,
}) => {
  let asked = 0;
  await answerBotGames(page, {
    extra: {
      "GET /bot-games": () => {
        asked += 1;
        return { status: 503, data: null, error: "service_unavailable" };
      },
    },
  });
  await answerAuth(page, signInAs("a"));
  await seed(page, "a");
  await page.goto("/bot-games");

  const alert = page.getByRole("alert");
  await expect(alert).toContainText("The service is unavailable.", {
    timeout: RETRY_WAIT_MS,
  });
  await expect(alert).toContainText("Request ID: req-e2e");
  await expect(page.getByRole("button", { name: "Try again" })).toBeVisible();
  expect(asked).toBe(3);
  await expectReadable(page.locator("body"));
  await expectTargetsTall(page);
});

test("a game that is not there says so with a way back", async ({ page }) => {
  await answerBotGames(page, {
    extra: { [`GET /bot-games/${lost.id}`]: missing },
  });
  await answerAuth(page, signInAs("a"));
  await seed(page, "a");
  await page.goto(`/bot-games/${lost.id}`);

  await expect(
    page.getByRole("heading", { level: 1, name: "Bot game not found" }),
  ).toBeVisible();
  await expect(
    page.getByRole("link", { name: "Go to your bot games" }),
  ).toBeVisible();
  await expectReadable(page.locator("body"));
  await expectTargetsTall(page);
});

for (const width of WIDTHS) {
  test(`the list and a game, and the top bar above them, never scroll sideways at ${width} pixels`, async ({
    page,
  }) => {
    await page.setViewportSize({ width, height: 900 });
    await openList(page, { list: widest });
    const fits = () =>
      page.evaluate(() => ({
        page: document.documentElement.scrollWidth <= window.innerWidth,
        header: [...document.querySelectorAll("header a, header button")].map(
          (control) => {
            const box = control.getBoundingClientRect();
            return box.left >= 0 && box.right <= window.innerWidth;
          },
        ),
      }));

    expect((await fits()).page).toBe(true);
    expect((await fits()).header).toEqual(Array(HEADER_CONTROLS).fill(true));
    await page
      .getByRole("link", { name: /^Your bot won as White/ })
      .first()
      .click();
    await expect(page.getByRole("img", { name: /^Chess board/ })).toBeVisible();
    expect((await fits()).page).toBe(true);
    expect((await fits()).header).toEqual(Array(HEADER_CONTROLS).fill(true));
  });

  test(`the widest game never scrolls sideways at ${width} pixels`, async ({
    page,
  }) => {
    await page.setViewportSize({ width, height: 900 });
    await openGame(page, detailWidest);
    await expect(page.getByRole("img", { name: /^Chess board/ })).toBeVisible();

    expect(
      await page.evaluate(
        () => document.documentElement.scrollWidth <= window.innerWidth,
      ),
    ).toBe(true);
  });
}

for (const [width, height] of [
  [320, 568],
  [375, 667],
  [1280, 720],
] as const) {
  test(`the list moves by 0.1 at most when its answers and its font arrive after the first paint, at ${width} pixels`, async ({
    page,
  }) => {
    await page.setViewportSize({ width, height });
    await page.route("**/*.woff2", async (route) => {
      await new Promise((resolve) => setTimeout(resolve, FONT_DELAY_MS));
      await route.fallback();
    });
    await answerBotGames(page, { list: widest, delayMs: SLOW_ANSWER_MS });
    await answerAuth(page, signInAs("a"));
    await seed(page, "a");
    await page.goto("/bot-games");
    await expect(startButton(page)).toBeVisible();
    await page.waitForFunction(() =>
      [...document.fonts].some(
        (face) => /^"?Archivo"?$/.test(face.family) && face.status === "loaded",
      ),
    );

    await expectLittleShift(page);
  });

  test(`a game moves by 0.1 at most when its answer, its board and its font arrive after the first paint, at ${width} pixels`, async ({
    page,
  }) => {
    await page.setViewportSize({ width, height });
    await page.route("**/*.woff2", async (route) => {
      await new Promise((resolve) => setTimeout(resolve, FONT_DELAY_MS));
      await route.fallback();
    });
    await answerBotGames(page, {
      detail: detailWidest,
      delayMs: SLOW_ANSWER_MS,
    });
    await answerAuth(page, signInAs("a"));
    await seed(page, "a");
    await page.goto(`/bot-games/${detailWidest.id}`);
    await expect(page.getByRole("img", { name: /^Chess board/ })).toBeVisible();
    await page.waitForFunction(() =>
      [...document.fonts].some(
        (face) => /^"?Archivo"?$/.test(face.family) && face.status === "loaded",
      ),
    );

    await expectLittleShift(page);
  });
}

test("the goal the form offers is the user's own, and nothing is sent before Start", async ({
  page,
}) => {
  const { calls } = await openList(page);

  await expect(page.getByLabel("Goal")).toHaveText(
    `chess.com Rapid: ${goal.current_rating} to ${goal.goal_rating}`,
  );
  expect(calls.filter((call) => call.key.startsWith("POST"))).toEqual([]);
});
